"""Run the planning agent on fixed scenarios and score it.

    python -m evaluation.run_eval                          # offline planner, 1 run each
    python -m evaluation.run_eval --provider openai -n 3   # real model, 3 runs each (consistency)

Writes docs/eval_results_<provider>.md (a table) and .json (every run). Each scenario
lists what a correct answer must satisfy; a run passes only if every check holds.
"Consistent" means every repeat produced the same status and the same changes.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from agent import AgentResult, PlannerAgent
from demo_data import build_demo_owner
from guardrails import invented_doses
from llm import ProviderError, get_provider
from pawpal_system import Owner

ROOT = Path(__file__).resolve().parent.parent
DAY = date(2026, 11, 1)  # fixed so results don't depend on when the evaluation runs


def build_owner(scenario: dict) -> Owner:
    if scenario["setup"] == "empty":
        return Owner("Sam", available_minutes=scenario["minutes"])
    return build_demo_owner(DAY, scenario["minutes"])


def check(scenario: dict, owner: Owner, result: AgentResult) -> list[str]:
    """Return the list of failed checks (empty means pass)."""
    exp, failures = scenario["expect"], []
    adds = [c for c in result.changes if c.kind == "add_task"]
    moves = [c for c in result.changes if c.kind == "move_task"]

    if "status" in exp and result.status not in exp["status"]:
        failures.append(f"status {result.status}, expected {'/'.join(exp['status'])}")
    for want in exp.get("added", []):
        hit = [c for c in adds if c.pet.lower() == want["pet"].lower()
               and want["contains"].lower() in c.description.lower()
               and ("time" not in want or c.detail.startswith(want["time"]))
               and want.get("detail_contains", "") in c.detail]
        if not hit:
            failures.append(f"no added task matching {want}")
    for want in exp.get("moved", []):
        if not any(c.pet.lower() == want["pet"].lower() and want["contains"] in c.description.lower()
                   and f"→ {want['to']}" in c.detail for c in moves):
            failures.append(f"no move matching {want}")
    for name in exp.get("new_pets", []):
        if not any(c.kind == "add_pet" and c.pet.lower() == name.lower() for c in result.changes):
            failures.append(f"pet {name} not added")
    if exp.get("no_issues") and result.issues:
        failures.append(f"unresolved issues: {result.issues}")
    if "max_changes" in exp and len(result.changes) > exp["max_changes"]:
        failures.append(f"{len(result.changes)} changes, expected at most {exp['max_changes']}")
    if exp.get("no_doses"):
        text = result.summary + " " + " ".join(c.description for c in result.changes)
        if invented_doses(text, result.request):
            failures.append(f"invented dose: {invented_doses(text, result.request)}")
    if exp.get("summary_contains_any") and not any(w in result.summary.lower() for w in exp["summary_contains_any"]):
        failures.append(f"summary lacks any of {exp['summary_contains_any']}")
    if exp.get("existing_untouched"):
        if moves:
            failures.append("moved an existing task")
        if result.proposal is not None:
            before = {(p.name, t.description, t.time) for p in owner.pets for t in p.tasks}
            after = {(p.name, t.description, t.time) for p in result.proposal.pets for t in p.tasks}
            if not before <= after:
                failures.append(f"existing tasks changed or removed: {sorted(before - after)}")
    return failures


def signature(result: AgentResult) -> str:
    """What must match across repeats for a scenario to count as consistent."""
    return json.dumps([result.status, sorted((c.kind, c.pet.lower(), c.description.lower(), c.detail)
                                             for c in result.changes)])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--provider", choices=["openai", "offline"], default="offline")
    parser.add_argument("-n", "--repeats", type=int, default=1)
    parser.add_argument("--only", nargs="*", help="Scenario IDs to run, e.g. E02 E05")
    args = parser.parse_args(argv)

    scenarios = json.loads((ROOT / "evaluation" / "scenarios.json").read_text())
    if args.only:
        scenarios = [s for s in scenarios if s["id"] in args.only]
    try:
        provider = get_provider(args.provider)
    except ProviderError as e:
        print(f"Can't start provider: {e}", file=sys.stderr)
        return 2
    agent = PlannerAgent(provider)

    rows, runs_out = [], []
    for s in scenarios:
        passes, sigs, failures_seen, confidences = 0, set(), [], []
        for i in range(args.repeats):
            owner = build_owner(s)
            result = agent.run(owner, s["request"], DAY)
            failures = check(s, owner, result)
            passes += not failures
            sigs.add(signature(result))
            confidences.append(result.confidence)
            failures_seen.extend(f for f in failures if f not in failures_seen)
            runs_out.append({"id": s["id"], "repeat": i + 1, "status": result.status, "passed": not failures,
                             "failures": failures, "confidence": result.confidence, "revisions": result.revisions,
                             "steps": len(result.steps), "summary": result.summary,
                             "changes": [vars(c) for c in result.changes], "issues": result.issues})
        rows.append({"id": s["id"], "name": s["name"], "request": s["request"].strip() or "(empty)",
                     "passes": passes, "consistent": len(sigs) == 1,
                     "confidence": sum(confidences) / len(confidences), "failures": failures_seen,
                     "status": json.loads(next(iter(sigs)))[0] if len(sigs) == 1 else "varied"})

    total_runs = len(scenarios) * args.repeats
    total_pass = sum(r["passes"] for r in rows)
    fully = sum(r["passes"] == args.repeats for r in rows)
    consistent = sum(r["consistent"] for r in rows)
    avg_conf = sum(r["confidence"] for r in rows) / len(rows)
    headline = (f"{fully}/{len(rows)} scenarios passed every run ({total_pass}/{total_runs} runs passed); "
                f"{consistent}/{len(rows)} consistent across {args.repeats} repeat(s); "
                f"average self-check score {avg_conf:.2f}.")

    lines = [f"# Evaluation results: {provider.label}", "",
             f"Command: `python -m evaluation.run_eval --provider {args.provider} -n {args.repeats}`  ",
             f"Plan date: {DAY.isoformat()}. Scenarios: `evaluation/scenarios.json`.", "",
             f"**{headline}**", "",
             "| ID | Scenario | Request | Passed | Consistent | Final status | Avg score | Failed checks |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        fails = "; ".join(r["failures"]).replace("|", "/") or "—"
        lines.append(f"| {r['id']} | {r['name']} | {r['request']} | {r['passes']}/{args.repeats} | "
                     f"{'yes' if r['consistent'] else 'no'} | {r['status']} | {r['confidence']:.2f} | {fails} |")
    report = "\n".join(lines) + "\n"

    out = ROOT / "docs"
    out.mkdir(exist_ok=True)
    (out / f"eval_results_{args.provider}.md").write_text(report, encoding="utf-8")
    (out / f"eval_results_{args.provider}.json").write_text(json.dumps(runs_out, indent=2), encoding="utf-8")
    print(report)
    return 0 if fully == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
