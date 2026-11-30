"""Ask the PawPal+ planner from the terminal.

    python agent_cli.py "Feed Mochi breakfast at 7:40"              # demo household, asks before applying
    python agent_cli.py --provider offline --date 2026-11-01 --yes "Move Luna's breakfast to 8:30"
    python agent_cli.py --empty "I got a puppy named Biscuit, walk him at 7am daily"

The demo household is the same one main.py uses (Mochi the dog, Luna the cat, 90 minutes).
Runs are logged to logs/agent_runs.jsonl.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from agent import PlannerAgent, approve
from demo_data import build_demo_owner
from llm import ProviderError, get_provider
from pawpal_system import Owner, Scheduler


def print_result(result, verbose: bool) -> None:
    """Pretty-print an AgentResult."""
    print(f"\nPlanner: {result.provider}")
    print(f"Status:  {result.status}   self-check score: {result.confidence:.2f}   "
          f"revisions: {result.revisions}   steps: {len(result.steps)}")
    print(f"Summary: {result.summary}")
    if verbose and result.steps:
        print("\nSteps")
        for s in result.steps:
            print(f"  {s.n}. {'ok ' if s.ok else 'ERR'} {s.tool}({json.dumps(s.arguments)})")
            print(f"       -> {s.result[:200]}")
    if result.changes:
        print("\nProposed changes")
        for c in result.changes:
            name = f"{c.pet}: {c.description}" if c.description else c.pet
            print(f"  [{c.kind}] {name} -- {c.detail}")
    for issue in result.issues:
        print(f"  PROBLEM  {issue}")
    for note in result.notes:
        print(f"  note     {note}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Ask the PawPal+ planning agent.")
    parser.add_argument("request", help="What you want scheduled, in plain English")
    parser.add_argument("--provider", choices=["openai", "offline"], help="Default: openai if OPENAI_API_KEY is set")
    parser.add_argument("--date", type=date.fromisoformat, default=None, help="Plan date, YYYY-MM-DD (default today)")
    parser.add_argument("--minutes", type=int, default=90, help="Owner's time budget (default 90)")
    parser.add_argument("--empty", action="store_true", help="Start with an owner who has no pets")
    parser.add_argument("--yes", action="store_true", help="Approve without asking")
    parser.add_argument("-v", "--verbose", action="store_true", help="Show every tool call")
    args = parser.parse_args(argv)

    day = args.date or date.today()
    owner = Owner("Jordan", available_minutes=args.minutes) if args.empty else build_demo_owner(day, args.minutes)
    try:
        provider = get_provider(args.provider)
    except ProviderError as e:
        print(f"Can't start the planner: {e}", file=sys.stderr)
        return 2

    result = PlannerAgent(provider).run(owner, args.request, day)
    print_result(result, args.verbose)
    if not result.can_approve:
        return 0 if result.status in ("no_changes", "refused") else 1

    if result.issues and args.yes:
        print(f"\nApplying despite {len(result.issues)} unresolved problem(s) because --yes was given.")
    answer = "y" if args.yes else input("\nApply these changes? [y/N] ").strip().lower()
    if answer != "y":
        print("Discarded. Nothing was changed.")
        return 0
    approve(owner, result)
    print("\nApplied. Updated plan:")
    print(Scheduler(owner).build_daily_plan(day).explain())
    return 0


if __name__ == "__main__":
    sys.exit(main())
