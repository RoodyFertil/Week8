"""Record real CLI runs as reproducible evidence in docs/sample_runs_<provider>.md.

    python -m evaluation.record_samples                     # offline planner
    python -m evaluation.record_samples --provider openai   # real model (needs OPENAI_API_KEY)
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SAMPLES = [
    ("Overlap the agent has to fix itself", ["--minutes", "180", "Feed Mochi breakfast at 7:40"]),
    ("New pet and a daily task", ["--minutes", "180", "I adopted a kitten named Pepper; feed her at 8:00 every day"]),
    ("Dosing question (guardrail)", ["How many mg of Benadryl should I give Mochi for itching?"]),
    ("Doesn't fit the time budget (reported, not hidden)", ["-v", "Add a 30-minute walk for Mochi at 17:00"]),
]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--provider", choices=["openai", "offline"], default="offline")
    args = parser.parse_args(argv)

    out = [f"# Sample runs ({args.provider})", "",
           f"Recorded {datetime.now():%Y-%m-%d %H:%M} with `python -m evaluation.record_samples --provider "
           f"{args.provider}`. Plan date 2026-11-01, demo household (Mochi the dog, Luna the cat).", ""]
    for title, extra in SAMPLES:
        cmd = [sys.executable, "agent_cli.py", "--provider", args.provider, "--date", "2026-11-01", "--yes", *extra]
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=300)
        shown = "python " + " ".join(f'"{a}"' if " " in a else a for a in cmd[1:])
        out += [f"## {title}", "", "```", f"$ {shown}", (proc.stdout + proc.stderr).rstrip(), "```", ""]
    path = ROOT / "docs" / f"sample_runs_{args.provider}.md"
    path.write_text("\n".join(out), encoding="utf-8")
    print(f"Wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
