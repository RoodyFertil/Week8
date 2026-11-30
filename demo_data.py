"""The sample household used by the CLI demo, the agent CLI and the evaluation scenarios."""

from datetime import date
from typing import Optional

from pawpal_system import Owner, Pet, Task


def build_demo_owner(today: Optional[date] = None, available_minutes: int = 90) -> Owner:
    """Jordan, with Mochi the dog and Luna the cat, and six tasks (one overlapping pair)."""
    today = today or date.today()
    owner = Owner("Jordan", available_minutes=available_minutes)
    mochi = Pet("Mochi", species="dog", age=3)
    luna = Pet("Luna", species="cat", age=5)
    owner.add_pet(mochi)
    owner.add_pet(luna)

    # Added deliberately out of order to show sorting.
    mochi.add_task(Task("Evening walk", "18:00", 30, "high", "daily", today))
    luna.add_task(Task("Brush fur", "19:00", 15, "low", "weekly", today))
    mochi.add_task(Task("Morning walk", "07:30", 30, "high", "daily", today))
    luna.add_task(Task("Breakfast", "07:45", 10, "high", "daily", today))  # overlaps the walk
    mochi.add_task(Task("Heartworm pill", "08:15", 5, "medium", "once", today))
    luna.add_task(Task("Laser-toy play", "12:00", 20, "medium", "daily", today))
    return owner
