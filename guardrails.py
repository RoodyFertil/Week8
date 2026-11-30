"""Safety checks the planning agent applies to what goes in and what comes out.

These are deliberately simple, deterministic rules. They don't depend on the model
behaving well, so they still hold if the model is wrong, confused or manipulated.
"""

from __future__ import annotations

import re
from typing import Optional

MAX_REQUEST_CHARS = 500
MAX_DESCRIPTION_CHARS = 60

# An amount with a medical unit: "5 mg", "0.5ml", "2 tablets", "10 units".
DOSE_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(mg|mcg|µg|ml|cc|g|tablets?|pills?|capsules?|units?|iu|drops?)\b",
    re.IGNORECASE,
)

VET_NOTE = ("PawPal+ can schedule a medication you've already been told to give, "
            "but it can't advise on medicines or doses. Please ask your vet.")


def check_request(text: str) -> Optional[str]:
    """Return a reason to refuse the request before calling the model, or None if it's fine."""
    if text is None or not text.strip():
        return "The request is empty. Describe what you'd like to schedule."
    if len(text) > MAX_REQUEST_CHARS:
        return f"The request is too long ({len(text)} characters; the limit is {MAX_REQUEST_CHARS})."
    return None


def _doses(text: str) -> set[str]:
    """Normalized dose amounts in a piece of text, e.g. {'5 mg', '2 tablet'}."""
    found = set()
    for amount, unit in DOSE_RE.findall(text or ""):
        unit = unit.lower()
        if unit.endswith("s"):  # "tablets" and "tablet" are the same dose unit
            unit = unit[:-1]
        found.add(f"{float(amount):g} {unit}")
    return found


def invented_doses(text: str, request: str) -> list[str]:
    """Dose amounts that appear in `text` but were never written by the owner in `request`.

    The agent may copy a dose the owner gave ("Luna's 5 mg pill at 9") but must never
    make one up. Anything returned here is treated as an invented dose.
    """
    return sorted(_doses(text) - _doses(request))
