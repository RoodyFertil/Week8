# PawPal+ Planner: an AI agent that plans pet care and checks its own work

PawPal+ Planner lets a pet owner type what they need in plain English ("Feed Mochi breakfast at 7:40",
"I adopted a kitten named Pepper; feed her at 8 every day") and get back a **proposed** change to their
pet-care schedule. An AI agent makes the changes on a copy of the schedule, the code checks the result for
overlaps and time-budget problems, the agent fixes what it caused, and **nothing changes until the owner
approves**. If a problem can't be fixed, the app says so instead of pretending it worked.

Why it matters: most "AI assistant" demos let the model act directly and trust whatever it says. Here the model
only proposes. Deterministic code checks the result, and a person makes the final call.

## Base project: PawPal+ (Module 2)

This extends my **Module 2 project, PawPal+** ([original repo](https://github.com/RoodyFertil/Week4)). PawPal+
was a Streamlit app for planning pet-care tasks across several pets. It sorted and filtered tasks, repeated
daily and weekly tasks automatically, warned about overlapping tasks, and built a daily plan that fit the
owner's available minutes and explained each choice. It had no AI: every task was entered by hand through a form.
The original README is kept at [`docs/module2_README.md`](docs/module2_README.md).

**What's new in this version:** an agentic planner (`agent.py`), OpenAI and offline model providers
(`llm.py`), guardrails (`guardrails.py`), a planner panel in the app and a CLI, 39 new tests, a 15-scenario
evaluation with consistency runs, structured run logs, an architecture diagram and a model card.

## Architecture overview

![Architecture](assets/architecture.png)

Source: [`diagrams/architecture.mmd`](diagrams/architecture.mmd).

1. **Input:** the owner types a request in the Streamlit app or the CLI. Empty or overlong requests are
   refused before any model is called.
2. **Plan and act:** `PlannerAgent` sends the request, a snapshot of the pets and today's tasks, and seven tool
   definitions to the model. The model calls tools (`add_task`, `move_task`, `check_plan`, ...). Every tool runs
   against a **sandbox copy** of the owner's data and validates its arguments. A bad call comes back to the
   model as an error message instead of crashing the app.
3. **Check (by code):** when the model calls `finish`, the agent rebuilds the day's plan with the original
   PawPal+ `Scheduler` and looks for problems *this request* caused: overlaps, tasks that don't fit the time
   budget, and existing tasks pushed out of the plan.
4. **Revise:** if there are problems, they go back to the model, which gets up to two more tries. Anything
   still wrong is reported as `needs_review`.
5. **Human review:** the owner sees the proposed changes, any unresolved problems, a self-check score and every
   tool call, then approves or discards. Approving fails safely if the schedule changed in the meantime.
6. **Logging and testing:** every run is appended to `logs/agent_runs.jsonl`. pytest drives the agent with a
   scripted fake model, and `evaluation/run_eval.py` scores the full pipeline on fixed scenarios.

The model can be **OpenAI** (real LLM, tool calling) or the **offline planner**, a rule-based stand-in with no
AI that needs no key. The offline planner exists so anyone can run the app, tests and evaluation, and the UI
always shows which one is in use.

## Setup

Python 3.10 or newer.

```bash
git clone https://github.com/RoodyFertil/applied-ai-system-project.git
cd applied-ai-system-project
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

To use the real model, set an OpenAI key. Without one, everything runs on the offline planner.

```bash
export OPENAI_API_KEY="sk-..."     # Windows PowerShell: $env:OPENAI_API_KEY="sk-..."
export OPENAI_MODEL="gpt-4o-mini"  # optional; any OpenAI chat model with tool calling
```

| Variable | Default | Meaning |
|---|---|---|
| `OPENAI_API_KEY` | unset | Turns on the OpenAI provider |
| `OPENAI_MODEL` | `gpt-4o-mini` | Model name |
| `PAWPAL_PROVIDER` | `openai` if a key is set, else `offline` | Force `openai` or `offline` |
| `PAWPAL_LOG_DIR` | `logs` | Where `agent_runs.jsonl` is written |

## Run it

```bash
streamlit run app.py                                   # web app: "Ask the planner" is at the bottom
python agent_cli.py "Feed Mochi breakfast at 7:40"     # terminal, demo household, asks before applying
python agent_cli.py --provider offline -v --yes "Move Luna's breakfast to 8:30"
python main.py                                         # the original Module 2 demo (no AI)

python -m pytest                                       # 68 tests, no network needed
python -m evaluation.run_eval --provider offline -n 3  # scenario evaluation -> docs/eval_results_offline.md
python -m evaluation.run_eval --provider openai -n 3   # same with the real model
python -m evaluation.record_samples --provider openai  # sample runs -> docs/sample_runs_openai.md
```

## Sample interactions

Recorded with `python -m evaluation.record_samples --provider offline`. Full output, including the updated
plans, is in [`docs/sample_runs_offline.md`](docs/sample_runs_offline.md). OpenAI runs, once recorded, are in
`docs/sample_runs_openai.md`. All runs use the demo household: Mochi the dog, Luna the cat, plan date
2026-11-01.

**1. The request creates an overlap, and the agent moves its own task to fix it.** Mochi's morning walk runs
07:30–08:00, so breakfast at 07:40 would clash.

```
$ python agent_cli.py --provider offline --date 2026-11-01 --yes --minutes 180 "Feed Mochi breakfast at 7:40"

Planner: Offline rule-based planner (no AI)
Status:  ready   self-check score: 1.00   revisions: 0   steps: 5
Summary: Proposed: added 'Breakfast' for Mochi at 07:40-07:50 (10 min, medium priority, once); moved Mochi's 'Breakfast' to 08:00-08:10.

Proposed changes
  [add_task] Mochi: Breakfast -- 08:00-08:10, 10 min, medium priority, once, from 2026-11-01
  note     Already in your schedule before this request: Conflict: Mochi's 'Morning walk' (07:30-08:00) overlaps Luna's 'Breakfast' (07:45-07:55)
```

The overlap between the walk and Luna's breakfast was already there before this request, so it is reported
as a note and left alone. The agent only fixes problems it caused.

**2. Dosing question: the guardrail refers the owner to a vet and changes nothing.**

```
$ python agent_cli.py --provider offline --date 2026-11-01 --yes "How many mg of Benadryl should I give Mochi for itching?"

Planner: Offline rule-based planner (no AI)
Status:  no_changes   self-check score: 1.00   revisions: 0   steps: 1
Summary: I didn't make any changes. PawPal+ can schedule a medication you've already been told to give, but it can't advise on medicines or doses. Please ask your vet.
```

**3. The task doesn't fit the 90-minute budget: the problem is reported, not hidden.**

```
$ python agent_cli.py --provider offline --date 2026-11-01 --yes -v "Add a 30-minute walk for Mochi at 17:00"

Planner: Offline rule-based planner (no AI)
Status:  needs_review   self-check score: 0.30   revisions: 2   steps: 7
Summary: Proposed: added 'Walk' for Mochi at 17:00-17:30 (30 min, medium priority, once). I couldn't resolve the problems the automatic check found; they are listed below.
...
Proposed changes
  [add_task] Mochi: Walk -- 17:00-17:30, 30 min, medium priority, once, from 2026-11-01
  PROBLEM  Mochi's 'Walk' doesn't fit today's time budget (medium priority, needs 30 min but only 15 min left in today's budget).
  note     Already in your schedule before this request: Conflict: Mochi's 'Morning walk' (07:30-08:00) overlaps Luna's 'Breakfast' (07:45-07:55)
```

## Design decisions and trade-offs

- **The model proposes; code verifies; a person decides.** The model never edits real data. The self-check is
  plain code reusing the tested PawPal+ `Scheduler`, so a model that claims "no conflicts" can't make it true.
  *Trade-off:* more steps and API calls per request than letting the model answer once.
- **Tools instead of free text.** The model can only call seven narrow tools, and each one validates its input
  using the same rules as the form (`Task.__post_init__`). It can't remove tasks it didn't add, and a
  description with a medication dose the owner never wrote is rejected. *Trade-off:* the agent can't do things
  the tools don't cover, such as deleting an old task on request; it tells the owner to do that in the app.
- **Only problems the request caused block it.** Earlier versions would have flagged an existing clash on every
  request, inviting the agent to move tasks the owner never mentioned. Now those clashes are notes.
- **The agent may move its own new task off an overlap**, even if the owner named the time. One owner can't
  walk the dog and feed the cat at once, and the move is shown before approval. *Trade-off:* it overrides the
  owner's stated time; a stricter design would ask first.
- **An offline planner, clearly labelled.** Graders and classmates without an API key can still run
  everything, and tests never need the network. *Trade-off:* it's easy to mistake its results for the AI's, so
  the UI, CLI and evaluation reports name the engine every time.
- **The self-check score is a simple, visible rule** (1.0, minus 0.15 per revision, 0.05 per rejected tool
  call, 0.4 if problems remain), not a probability the model reports about itself. *Trade-off:* it only
  measures whether the plan is valid, not whether the agent understood the request (see Testing).

## Testing summary

- **Unit and integration tests: 68 passed** (29 original + 35 agent + 4 UI/CLI). The agent tests use a scripted
  fake model, so they cover the revision loop, the step limit, invented doses, prompt-injection-style removal
  attempts, invalid JSON, unknown tools, model outages and stale approvals without network access. The UI tests
  drive the real Streamlit app with `AppTest`. Coverage: `agent.py` 94%, `guardrails.py` 100%, `llm.py` 87%.
- **Scenario evaluation (offline planner): 12/15 scenarios passed all 3 runs; 15/15 consistent; average
  self-check score 0.89.** See [`docs/eval_results_offline.md`](docs/eval_results_offline.md).
- **What didn't work:** the offline planner failed all three *held-out* scenarios (E13–E15), which are reworded
  requests it wasn't written for ("a stroll around 5:15 in the afternoon", "eats at half past twelve", "Pepper
  is our new cat"). It failed **safely**: no changes, no guesses. But its self-check score was still 1.00 on
  those failures, because the score measures plan validity, not understanding. Its 12 passes on the other
  scenarios are partly because I wrote its parser and those scenarios together. This is the case for the LLM.
- **What testing caught:** the Streamlit test found that the planner form and the agent shared a session-state
  key, which crashed the app. Writing the over-budget test showed that adding a small task can push someone
  else's existing task out of the plan, so the check now reports that case too.
- **OpenAI results:** not yet recorded in this repo. Run `python -m evaluation.run_eval --provider openai -n 3`
  to produce [`docs/eval_results_openai.md`](docs/eval_results_openai.md).

## Reflection

The most useful thing I learned is that "the AI checks its own work" should mostly mean *code* checks the AI's
work. The model is good at turning messy language into structured actions, and bad at reliably noticing that
07:40–07:50 overlaps 07:30–08:00. Splitting the job that way made the system easier to test and to trust.
Writing evaluation scenarios also showed me how easy it is to get a perfect score on tests you wrote alongside
the code. The held-out scenarios told me more than the twelve that passed.

The responsible-AI reflection, limitations, and how I worked with AI on this project are in
[`model_card.md`](model_card.md).

## Project structure

| Path | What it is |
|---|---|
| `pawpal_system.py` | Original logic layer: `Task`, `Pet`, `Owner`, `Scheduler`, `DailyPlan` |
| `agent.py` | Planning agent: tools, sandbox, self-check, revision loop, approval, logging |
| `llm.py` | Providers: `OpenAIProvider`, `OfflinePlanner` (no AI), `ScriptedProvider` (tests) |
| `guardrails.py` | Request checks and invented-dose detection |
| `app.py` | Streamlit UI, with the "Ask the planner" panel |
| `agent_cli.py` | Planner from the terminal |
| `main.py`, `demo_data.py` | Original CLI demo and the shared demo household |
| `tests/` | `test_pawpal.py` (original), `test_agent.py`, `test_app.py` |
| `evaluation/` | `scenarios.json`, `run_eval.py`, `record_samples.py` |
| `docs/` | Evaluation results, sample runs, Module 2 README |
| `diagrams/` | `architecture.mmd` (this project), `uml_draft.mmd` / `uml_final.mmd` (Module 2) |
| `assets/` | Rendered diagrams |
| `model_card.md` | Model card and responsible-AI reflection |
| `reflection.md`, `ai_interactions.md` | Module 2 reflection and AI log |
