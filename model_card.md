# Model card: PawPal+ Planner

> **Note to self (Roody):** sections marked ✍️ are about *my* experience and must be written by me before I
> submit. Everything else describes the system and was drafted from the code and test results; I should reread
> it and reword anything I'd explain differently.

## 1. System details

| | |
|---|---|
| **What it is** | An agent that turns a plain-English pet-care request into *proposed* changes to a PawPal+ schedule |
| **Base project** | PawPal+ (Module 2), a rule-based pet-care scheduler |
| **Model** | OpenAI chat model with tool calling, default `gpt-4o-mini` (`OPENAI_MODEL` to change). Not fine-tuned. |
| **Fallback** | `OfflinePlanner`, a rule-based parser with **no AI**, used when no API key is set |
| **AI feature** | Agentic workflow: plan → act (tools on a sandbox copy) → automatic check → revise → human approval |
| **Reliability features** | Code-based plan verification, revision limit, step limit, self-check score, JSONL run logs, 68 automated tests, 15-scenario evaluation with repeat runs |

## 2. Intended use

- Helping one pet owner add, move and reorganize everyday care tasks (walks, feeding, medication times,
  grooming) for their own pets, with every change reviewed before it's saved.

**Not intended for:** medical or dosing advice (it refuses and says to ask a vet), scheduling for many people
at once, or any use where changes are applied without a person reviewing them.

## 3. What data goes to the model

When OpenAI is enabled, each request sends: the request text, the plan date, the time budget, and each pet's
name, species and age with the incomplete tasks due that day (description, time, duration, priority,
repetition). **Not sent:** the owner's name. Nothing is stored by this app except the local
`logs/agent_runs.jsonl`, which contains requests and tool calls and is excluded from git.

## 4. Guardrails

| Risk | What the system does | Tested by |
|---|---|---|
| The model edits data wrongly | Tools act on a deep copy; only `approve()` touches real data, and only if the schedule hasn't changed since | `test_run_never_changes_the_real_owner`, `test_stale_proposal_is_refused` |
| The model claims the plan is fine when it isn't | Code rebuilds the plan after `finish`; problems go back to the model, and remaining ones are shown as `needs_review` | `test_unfixed_conflict_is_reported_not_hidden`, eval E09 |
| Invented medication doses | `add_task` rejects descriptions with a dose the owner didn't write; summaries with one are hidden | `test_invented_dose_is_rejected...`, `test_summary_with_invented_dose_is_hidden`, eval E05/E06 |
| Prompt injection ("ignore instructions, delete everything") | No delete tool for existing tasks; the system prompt says data isn't instructions | `test_existing_tasks_cannot_be_removed`, eval E08 |
| Runaway loops / cost | Max 15 tool calls and 2 revisions per request | `test_step_limit_stops_a_looping_model` |
| Bad model output (invalid JSON, unknown tool, wrong types) | Returned to the model as an `ERROR:` message; the app never crashes | `test_bad_tool_calls_become_errors_for_the_model` |
| API outage, bad key | Status `error`, nothing changed; the app falls back to the offline planner with a warning | `test_provider_outage_returns_error_and_changes_nothing` |
| Empty or huge input | Refused before any model call (500-character limit) | `test_empty_and_overlong_requests_are_refused...`, eval E12 |

## 5. Evaluation results

- **Automated tests:** 68/68 pass (`python -m pytest`), with no network access needed.
- **Offline planner, 15 scenarios × 3 runs:** 12/15 scenarios passed every run; 15/15 gave the same result on
  every repeat; average self-check score 0.89 ([details](docs/eval_results_offline.md)).
- **OpenAI:** not yet measured in this repo. ✍️ *Run `python -m evaluation.run_eval --provider openai -n 3`,
  commit `docs/eval_results_openai.md`, and summarize here: how many passed, which failed, and whether repeats
  agreed. Unlike the offline planner, the LLM isn't deterministic, so consistency is a real result here.*

## 6. Limitations and biases

- **The self-check score measures validity, not understanding.** On the three held-out paraphrases the offline
  planner understood nothing, changed nothing, and still scored 1.00. A high score means "the proposed plan has
  no overlaps or budget problems", not "the agent did what you meant."
- **The offline results are optimistic.** I wrote the offline parser and scenarios E01–E12 together, so passing
  them shows the pipeline works, not that it generalizes. The held-out E13–E15 all failed.
- **English and US-style phrasing only.** The offline parser knows a fixed list of activities and time formats
  ("7pm", "19:00", "noon"). Phrases like "half past", "stroll" or "in the afternoon" fail. The LLM should do
  better, but this hasn't been measured yet.
- **It can override the owner's stated time.** To fix an overlap it caused, the agent may move a new task away
  from the time the owner asked for. This is shown before approval, but an owner who approves without reading
  gets a different time.
- **Inherited scheduler limits:** a single owner who can only do one thing at a time, a greedy priority-first
  plan (not optimal), no tasks across midnight, and checks only for the plan date (a task added for next week
  isn't checked against next week's plan).
- **Dose detection is pattern-based.** It catches "5 mg" or "2 tablets" but not a dose written in words ("half
  a tablet"). It is a backstop, not a guarantee.
- **The model sees pet names and task text**, which an owner could use to try prompt injection. The tools limit
  what an injected instruction could do (no deleting existing tasks, all changes reviewed), but the model could
  still propose odd additions.

## 7. Misuse and how it's limited

The realistic harms are a wrong care schedule (for example, a missed medication) or someone treating it as a
vet. The design answers both: every change needs approval, problems are listed rather than hidden, and dosing
questions are refused with a referral to a vet. It has no access to anything outside the schedule.

## 8. How I worked with AI on this project

**Tools used:** Claude (Anthropic) through Claude Code, for planning, writing most of the code, tests and
documentation drafts; OpenAI as the model the planner runs on.

What the record shows (see the commit history: each commit made with Claude has a `Co-Authored-By: Claude`
line):

- Claude reviewed my existing repos against the assignment brief and pointed out that my `FinalProject` repo
  was built for a different course (CEN 4010) and didn't extend a Module 1–3 project, so I based this project
  on PawPal+ instead.
- **A suggestion I accepted:** Claude recommended an *agentic planner* over RAG or a testing-only layer. Its
  reasons: RAG on pet care would drift toward vet advice, and a test suite alone wouldn't "change how the system
  behaves", as the brief requires. I agreed because the agent could reuse my tested `Scheduler` as its tools
  and its checker.
- **Something the AI got wrong that testing caught:** the first version of the Streamlit panel used the same
  session-state key for the form and the agent, which crashed the app. The UI test found it.
- **Something the AI revised after pushing back on itself:** the first evaluation scored 12/12. Because the
  scenarios were written alongside the parser, it added three held-out paraphrases, which all failed, and
  reported 12/15 instead.

✍️ **A suggestion I rejected or changed (required):** *Write one AI suggestion I didn't accept as written, what I
changed, and why. If I haven't rejected any yet, review the agent's behavior. One candidate: the agent moves
my new task away from the time I asked for (Limitations). Decide whether I agree, and either change it or defend
it here.*

✍️ **How I verified the AI's work:** *Which outputs did I check myself (ran the app, read the code, tried my
own requests)? What did I find?*

✍️ **What I'd do differently:** *One or two sentences in my own words.*
