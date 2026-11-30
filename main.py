"""CLI demo for PawPal+: exercises the logic layer in the terminal before the UI."""

from datetime import date

from demo_data import build_demo_owner
from pawpal_system import Scheduler


def print_entries(title, entries):
    """Print (pet, task) pairs as an aligned table."""
    print(f"\n{title}")
    print("-" * len(title))
    if not entries:
        print("  (none)")
    for pet, task in entries:
        status = "done" if task.completed else "todo"
        print(
            f"  {task.time}-{task.end_time}  {pet.name:<6} {task.description:<18} "
            f"{task.priority:<6} {task.frequency:<6} {task.due_date}  [{status}]"
        )


def main():
    today = date.today()
    owner = build_demo_owner(today)
    mochi = owner.get_pet("Mochi")
    scheduler = Scheduler(owner)

    print_entries("All tasks (as entered)", scheduler.get_all_tasks())
    print_entries("Today's Schedule (sorted by time)", scheduler.sort_by_time(scheduler.get_all_tasks()))
    print_entries("Filter: Luna's tasks only", scheduler.sort_by_time(scheduler.filter_tasks(pet_name="Luna")))

    print("\nConflict check")
    print("--------------")
    for warning in scheduler.detect_conflicts(scheduler.tasks_due(today)) or ["  No conflicts."]:
        print(f"  {warning}")

    print("\nDaily plan (90-minute budget)")
    print("-----------------------------")
    print(scheduler.build_daily_plan(today).explain())

    morning_walk = mochi.tasks[1]
    next_walk = scheduler.mark_task_complete("Mochi", morning_walk)
    print(f"\nMarked '{morning_walk.description}' complete -> next one auto-created for {next_walk.due_date}")
    print_entries("Filter: completed tasks", scheduler.filter_tasks(completed=True))
    print_entries("Filter: Mochi's incomplete tasks", scheduler.sort_by_time(
        scheduler.filter_tasks(pet_name="Mochi", completed=False)))


if __name__ == "__main__":
    main()
