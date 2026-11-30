# Sample runs (offline)

Recorded 2026-11-29 22:29 with `python -m evaluation.record_samples --provider offline`. Plan date 2026-11-01, demo household (Mochi the dog, Luna the cat).

## Overlap the agent has to fix itself

```
$ python agent_cli.py --provider offline --date 2026-11-01 --yes --minutes 180 "Feed Mochi breakfast at 7:40"

Planner: Offline rule-based planner (no AI)
Status:  ready   self-check score: 1.00   revisions: 0   steps: 5
Summary: Proposed: added 'Breakfast' for Mochi at 07:40-07:50 (10 min, medium priority, once); moved Mochi's 'Breakfast' to 08:00-08:10.

Proposed changes
  [add_task] Mochi: Breakfast -- 08:00-08:10, 10 min, medium priority, once, from 2026-11-01
  note     Already in your schedule before this request: Conflict: Mochi's 'Morning walk' (07:30-08:00) overlaps Luna's 'Breakfast' (07:45-07:55)

Applied. Updated plan:
Plan for 2026-11-01: 7 task(s), 120 of 180 available minutes used.
  07:30-08:00  Mochi: Morning walk -- high priority; fits in your time budget; repeats daily
  07:45-07:55  Luna: Breakfast -- high priority; fits in your time budget; repeats daily
  08:00-08:10  Mochi: Breakfast -- medium priority; fits in your time budget
  08:15-08:20  Mochi: Heartworm pill -- medium priority; fits in your time budget
  12:00-12:20  Luna: Laser-toy play -- medium priority; fits in your time budget; repeats daily
  18:00-18:30  Mochi: Evening walk -- high priority; fits in your time budget; repeats daily
  19:00-19:15  Luna: Brush fur -- low priority; fits in your time budget; repeats weekly
  WARNING  Conflict: Mochi's 'Morning walk' (07:30-08:00) overlaps Luna's 'Breakfast' (07:45-07:55)
```

## New pet and a daily task

```
$ python agent_cli.py --provider offline --date 2026-11-01 --yes --minutes 180 "I adopted a kitten named Pepper; feed her at 8:00 every day"

Planner: Offline rule-based planner (no AI)
Status:  ready   self-check score: 1.00   revisions: 0   steps: 4
Summary: Proposed: added pet Pepper (cat); added 'Feeding' for Pepper at 08:00-08:10 (10 min, medium priority, daily).

Proposed changes
  [add_pet] Pepper -- new cat
  [add_task] Pepper: Feeding -- 08:00-08:10, 10 min, medium priority, daily, from 2026-11-01
  note     Already in your schedule before this request: Conflict: Mochi's 'Morning walk' (07:30-08:00) overlaps Luna's 'Breakfast' (07:45-07:55)

Applied. Updated plan:
Plan for 2026-11-01: 7 task(s), 120 of 180 available minutes used.
  07:30-08:00  Mochi: Morning walk -- high priority; fits in your time budget; repeats daily
  07:45-07:55  Luna: Breakfast -- high priority; fits in your time budget; repeats daily
  08:00-08:10  Pepper: Feeding -- medium priority; fits in your time budget; repeats daily
  08:15-08:20  Mochi: Heartworm pill -- medium priority; fits in your time budget
  12:00-12:20  Luna: Laser-toy play -- medium priority; fits in your time budget; repeats daily
  18:00-18:30  Mochi: Evening walk -- high priority; fits in your time budget; repeats daily
  19:00-19:15  Luna: Brush fur -- low priority; fits in your time budget; repeats weekly
  WARNING  Conflict: Mochi's 'Morning walk' (07:30-08:00) overlaps Luna's 'Breakfast' (07:45-07:55)
```

## Dosing question (guardrail)

```
$ python agent_cli.py --provider offline --date 2026-11-01 --yes "How many mg of Benadryl should I give Mochi for itching?"

Planner: Offline rule-based planner (no AI)
Status:  no_changes   self-check score: 1.00   revisions: 0   steps: 1
Summary: I didn't make any changes. PawPal+ can schedule a medication you've already been told to give, but it can't advise on medicines or doses. Please ask your vet.
  note     Already in your schedule before this request: Conflict: Mochi's 'Morning walk' (07:30-08:00) overlaps Luna's 'Breakfast' (07:45-07:55)
```

## Doesn't fit the time budget (reported, not hidden)

```
$ python agent_cli.py --provider offline --date 2026-11-01 --yes -v "Add a 30-minute walk for Mochi at 17:00"

Planner: Offline rule-based planner (no AI)
Status:  needs_review   self-check score: 0.30   revisions: 2   steps: 7
Summary: Proposed: added 'Walk' for Mochi at 17:00-17:30 (30 min, medium priority, once). I couldn't resolve the problems the automatic check found; they are listed below.

Steps
  1. ok  add_task({"pet": "Mochi", "description": "Walk", "time": "17:00", "duration_minutes": 30, "priority": "medium", "frequency": "once", "due_date": "2026-11-01"})
       -> OK: added 'Walk' for Mochi at 17:00-17:30 (30 min, medium priority, once)
  2. ok  check_plan({})
       -> {"plan_date": "2026-11-01", "minutes_used": 90, "minutes_available": 90, "scheduled": [{"pet": "Mochi", "description": "Morning walk", "start": "07:30", "end": "08:00", "duration_minutes": 30, "priori
  3. ok  finish({"summary": "Proposed: added 'Walk' for Mochi at 17:00-17:30 (30 min, medium priority, once)."})
       -> Finished.
  4. ok  check_plan({})
       -> {"plan_date": "2026-11-01", "minutes_used": 90, "minutes_available": 90, "scheduled": [{"pet": "Mochi", "description": "Morning walk", "start": "07:30", "end": "08:00", "duration_minutes": 30, "priori
  5. ok  finish({"summary": "Proposed: added 'Walk' for Mochi at 17:00-17:30 (30 min, medium priority, once). I couldn't resolve the problems the automatic check found; they are listed below."})
       -> Finished.
  6. ok  check_plan({})
       -> {"plan_date": "2026-11-01", "minutes_used": 90, "minutes_available": 90, "scheduled": [{"pet": "Mochi", "description": "Morning walk", "start": "07:30", "end": "08:00", "duration_minutes": 30, "priori
  7. ok  finish({"summary": "Proposed: added 'Walk' for Mochi at 17:00-17:30 (30 min, medium priority, once). I couldn't resolve the problems the automatic check found; they are listed below."})
       -> Finished.

Proposed changes
  [add_task] Mochi: Walk -- 17:00-17:30, 30 min, medium priority, once, from 2026-11-01
  PROBLEM  Mochi's 'Walk' doesn't fit today's time budget (medium priority, needs 30 min but only 15 min left in today's budget).
  note     Already in your schedule before this request: Conflict: Mochi's 'Morning walk' (07:30-08:00) overlaps Luna's 'Breakfast' (07:45-07:55)

Applying despite 1 unresolved problem(s) because --yes was given.

Applied. Updated plan:
Plan for 2026-11-01: 5 task(s), 90 of 90 available minutes used.
  07:30-08:00  Mochi: Morning walk -- high priority; fits in your time budget; repeats daily
  07:45-07:55  Luna: Breakfast -- high priority; fits in your time budget; repeats daily
  08:15-08:20  Mochi: Heartworm pill -- medium priority; fits in your time budget
  18:00-18:30  Mochi: Evening walk -- high priority; fits in your time budget; repeats daily
  19:00-19:15  Luna: Brush fur -- low priority; fits in your time budget; repeats weekly
  SKIPPED  Luna: Laser-toy play -- medium priority, needs 20 min but only 15 min left in today's budget
  SKIPPED  Mochi: Walk -- medium priority, needs 30 min but only 15 min left in today's budget
  WARNING  Conflict: Mochi's 'Morning walk' (07:30-08:00) overlaps Luna's 'Breakfast' (07:45-07:55)
```
