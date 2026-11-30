"""Model providers for the planning agent.

Every provider answers the same question: "given the conversation so far and the tools
available, what's the next assistant turn?" The agent loop in agent.py doesn't care
which one it talks to.

- OpenAIProvider   a real LLM (OpenAI Chat Completions with tool calling).
- OfflinePlanner   a rule-based stand-in so the app, tests and evaluation run with no
                   API key. It is NOT AI: it parses simple requests with regular
                   expressions. It exists so anyone can reproduce the pipeline.
- ScriptedProvider replays a fixed list of turns. Used by the tests.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from guardrails import DOSE_RE, VET_NOTE

DEFAULT_OPENAI_MODEL = "gpt-4o-mini"


class ProviderError(RuntimeError):
    """The model could not be reached or returned something unusable."""


@dataclass
class ToolCall:
    """One tool the model wants to run, with its parsed JSON arguments."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class Turn:
    """One assistant turn: optional text plus zero or more tool calls."""

    content: Optional[str] = None
    tool_calls: list[ToolCall] = field(default_factory=list)

    def as_message(self) -> dict:
        """This turn in OpenAI chat format, so it can be appended to the conversation."""
        msg: dict[str, Any] = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            msg["tool_calls"] = [{
                "id": c.id, "type": "function",
                "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
            } for c in self.tool_calls]
        return msg


class Provider:
    """Interface every provider implements."""

    name = "base"

    @property
    def label(self) -> str:
        """Human-readable name shown in the UI and logs."""
        return self.name

    def complete(self, messages: list[dict], tools: list[dict]) -> Turn:  # pragma: no cover
        """Return the next assistant turn."""
        raise NotImplementedError


# --- OpenAI -----------------------------------------------------------------

class OpenAIProvider(Provider):
    """Calls OpenAI Chat Completions with tool calling. Needs OPENAI_API_KEY."""

    name = "openai"

    def __init__(self, model: Optional[str] = None, client: Any = None, timeout: float = 30.0) -> None:
        """Use `client` if given (tests pass a fake); otherwise build a real OpenAI client."""
        self.model = model or os.environ.get("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL
        if client is None:
            if not os.environ.get("OPENAI_API_KEY"):
                raise ProviderError("OPENAI_API_KEY is not set")
            try:
                from openai import OpenAI
            except ImportError as e:  # pragma: no cover - openai is in requirements.txt
                raise ProviderError("The openai package is not installed: pip install openai") from e
            client = OpenAI(timeout=timeout, max_retries=2)
        self.client = client

    @property
    def label(self) -> str:
        """e.g. 'OpenAI (gpt-4o-mini)'."""
        return f"OpenAI ({self.model})"

    def complete(self, messages: list[dict], tools: list[dict]) -> Turn:
        """Send the conversation; convert the reply into a Turn. Any failure becomes ProviderError."""
        try:
            resp = self.client.chat.completions.create(
                model=self.model, messages=messages, tools=tools, tool_choice="auto",
            )
            msg = resp.choices[0].message
        except Exception as e:  # network, auth, rate limit, bad model name...
            raise ProviderError(f"OpenAI call failed: {type(e).__name__}: {e}") from e
        calls = []
        for tc in getattr(msg, "tool_calls", None) or []:
            raw = tc.function.arguments or "{}"
            try:
                args = json.loads(raw)
                if not isinstance(args, dict):
                    raise ValueError("arguments must be a JSON object")
            except ValueError:
                args = {"__invalid_json__": raw}  # the agent reports this back to the model
            calls.append(ToolCall(tc.id, tc.function.name, args))
        return Turn(msg.content, calls)


# --- Scripted (tests) ---------------------------------------------------------

class ScriptedProvider(Provider):
    """Replays prepared turns in order; raises if the agent asks for more than were scripted."""

    name = "scripted"

    def __init__(self, turns: list[Turn]) -> None:
        """`turns` are returned one per complete() call."""
        self.turns = list(turns)
        self.calls: list[list[dict]] = []  # the messages seen on each call, for assertions

    def complete(self, messages: list[dict], tools: list[dict]) -> Turn:
        """Return the next scripted turn."""
        self.calls.append([dict(m) for m in messages])
        if not self.turns:
            raise ProviderError("ScriptedProvider ran out of turns")
        return self.turns.pop(0)


# --- Offline rule-based planner -----------------------------------------------

ACTIVITIES = [  # (keywords, description, default minutes, default time)
    (("breakfast",), "Breakfast", 10, "07:00"),
    (("lunch",), "Lunch", 10, "12:00"),
    (("dinner", "supper"), "Dinner", 10, "18:00"),
    (("feed", "feeding", "food", "meal"), "Feeding", 10, "08:00"),
    (("pill", "pills", "meds", "medication", "medicine", "insulin", "tablet", "drops"), "Medication", 5, "09:00"),
    (("walk", "walks"), "Walk", 30, "07:00"),
    (("brush", "groom", "grooming"), "Grooming", 15, "19:00"),
    (("bath", "bathe"), "Bath", 30, "10:00"),
    (("play", "playtime", "fetch"), "Play", 20, "16:00"),
    (("litter",), "Clean litter box", 10, "20:00"),
    (("vet",), "Vet visit", 60, "10:00"),
    (("train", "training"), "Training", 15, "17:00"),
]
MED_WORDS = ACTIVITIES[4][0]
STOPWORDS = {"her", "his", "their", "the", "a", "an", "give", "and", "to", "of", "my", "its", "daily", "every"}
SPECIES = {"dog": "dog", "puppy": "dog", "cat": "cat", "kitten": "cat"}

TIME_RE = re.compile(
    r"\b(?:at|@|by|around|to)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?(?![\w:])"
    r"|\b(\d{1,2}):(\d{2})\s*(am|pm|a\.m\.|p\.m\.)?"
    r"|\b(\d{1,2})\s*(am|pm|a\.m\.|p\.m\.)",
    re.IGNORECASE,
)
DURATION_RE = re.compile(r"\b(\d+)\s*-?\s*(min|mins|minute|minutes|hour|hours|hr|hrs)\b", re.IGNORECASE)
NEW_PET_RE = re.compile(
    r"\b(?:new|adopted|got|have)\s+(?:a\s+)?(?:new\s+)?(\w+)?\s*(?:named|called)\s+([A-Za-z][\w-]*)",
    re.IGNORECASE,
)
CLAUSE_SPLIT_RE = re.compile(
    r"[.;\n!]+|,?\s+(?:and\s+)?then\s+|,\s*and\s+|,\s+(?=(?:feed|walk|give|brush|groom|play|bathe|move|add|take|clean|schedule)\b)"
    r"|\s+and\s+(?=(?:feed|walk|give|brush|groom|play|bathe|move|add|take|clean|schedule)\b)",
    re.IGNORECASE,
)


def _parse_time(clause: str) -> Optional[str]:
    """First clock time in a clause as 'HH:MM', or None. Understands 7:30, 7pm, 19:00, noon."""
    low = clause.lower()
    if "noon" in low:
        return "12:00"
    match = None
    for m in TIME_RE.finditer(clause):
        match = m  # keep the LAST time: in "move X from 7 to 8:30" the target comes last
        if "move" not in low and "reschedule" not in low:
            break
    if not match:
        if "evening" in low or "tonight" in low:
            return "18:00"
        if "morning" in low:
            return "08:00"
        return None
    g = match.groups()
    hour, minute, ampm = (g[0], g[1], g[2]) if g[0] else (g[3], g[4], g[5]) if g[3] else (g[6], None, g[7])
    hour, minute = int(hour), int(minute or 0)
    ampm = (ampm or "").replace(".", "").lower()
    if ampm == "pm" and hour < 12:
        hour += 12
    elif ampm == "am" and hour == 12:
        hour = 0
    elif not ampm and "evening" in low and hour < 12:
        hour += 12
    if not (0 <= hour < 24 and 0 <= minute < 60):
        return None
    return f"{hour:02d}:{minute:02d}"


def _parse_duration(clause: str, default: int) -> int:
    """Minutes mentioned in a clause ('20 minutes', '1 hour', 'half an hour'), else `default`."""
    if "half an hour" in clause.lower():
        return 30
    m = DURATION_RE.search(clause)
    if not m:
        return default
    n = int(m.group(1))
    return n * 60 if m.group(2).lower().startswith(("hour", "hr")) else n


def _parse_frequency(clause: str) -> str:
    """'daily', 'weekly' or 'once'."""
    low = clause.lower()
    if re.search(r"\b(daily|every\s+(day|morning|evening|night)|each\s+day)\b", low):
        return "daily"
    if re.search(r"\b(weekly|every\s+week|once\s+a\s+week|every\s+(mon|tues|wednes|thurs|fri|satur|sun)day)\b", low):
        return "weekly"
    return "once"


def _parse_priority(clause: str, is_med: bool) -> str:
    """'high', 'medium' or 'low'. Medication defaults to high (and the summary says so)."""
    low = clause.lower()
    if re.search(r"\b(urgent|important|high[\s-]priority|must|essential)\b", low):
        return "high"
    if re.search(r"\b(low[\s-]priority|optional|if there'?s time)\b", low):
        return "low"
    if re.search(r"\bmedium[\s-]priority\b", low):
        return "medium"
    return "high" if is_med else "medium"


def _find_activity(clause: str):
    """(description, default minutes, default time, is_medication) for the clause's activity, or None."""
    words = re.findall(r"[a-z]+", clause.lower())
    for keywords, description, minutes, default_time in ACTIVITIES:
        for i, word in enumerate(words):
            if word in keywords:
                if keywords is MED_WORDS:
                    # Keep the owner's own words ("thyroid pill"), plus a dose only if they wrote one.
                    prev = words[i - 1] if i > 0 and words[i - 1] not in STOPWORDS else ""
                    description = f"{prev} {word}".strip().capitalize()
                    dose = DOSE_RE.search(clause)
                    if dose:
                        description += f" ({dose.group(0)})"
                return description, minutes, default_time, keywords is MED_WORDS
    return None


def _context(messages: list[dict]) -> tuple[str, dict]:
    """Pull the owner's request text and the JSON data snapshot out of the first user message."""
    first = next(m for m in messages if m["role"] == "user")["content"]
    request = first.split("Request:", 1)[1].split("\nPlan date:", 1)[0].strip()
    data = json.loads(first.split("Current data (JSON):", 1)[1])
    return request, data


class OfflinePlanner(Provider):
    """Rule-based stand-in for the LLM. Same tools, same loop, no network, fully deterministic.

    It handles requests like "Add a 20-minute walk for Mochi at 7:30 every day" or
    "Move Luna's breakfast to 8:30". Anything it can't parse is reported, not guessed.
    """

    name = "offline"
    MAX_FIX_MOVES = 6

    @property
    def label(self) -> str:
        """Shown in the UI so nobody mistakes this for an LLM."""
        return "Offline rule-based planner (no AI)"

    def complete(self, messages: list[dict], tools: list[dict]) -> Turn:
        """Decide the next step from the conversation so far (stateless, so one instance can be reused)."""
        request, data = _context(messages)
        assistant_turns = [m for m in messages if m["role"] == "assistant"]
        n = len(assistant_turns)

        if n == 0:
            calls, notes = self.plan_actions(request, data)
            if not calls:
                return self._finish(messages, notes, n)
            return Turn("Applying the requested changes.", [ToolCall(f"call_{n}_{i}", name, args)
                                                             for i, (name, args) in enumerate(calls)])

        last_calls = [c["function"]["name"] for c in assistant_turns[-1].get("tool_calls", [])]
        if "check_plan" in last_calls:
            fix = self._next_fix(messages)
            if fix:
                return Turn("Resolving an overlap I caused.", [ToolCall(f"call_{n}_0", "move_task", fix)])
            return self._finish(messages, self.plan_actions(request, data)[1], n)
        return Turn(None, [ToolCall(f"call_{n}_0", "check_plan", {})])

    # -- parsing -----------------------------------------------------------------

    def plan_actions(self, request: str, data: dict) -> tuple[list[tuple[str, dict]], list[str]]:
        """Turn the request into tool calls, plus notes about anything it couldn't do."""
        pets = [p["name"] for p in data["pets"]]
        tasks = {p["name"]: [t["description"] for t in p["tasks"]] for p in data["pets"]}
        plan_date = data["plan_date"]
        calls: list[tuple[str, dict]] = []
        notes: list[str] = []
        last_pet: Optional[str] = pets[0] if len(pets) == 1 else None

        for clause in [c.strip() for c in CLAUSE_SPLIT_RE.split(request) if c and c.strip()]:
            low = clause.lower()

            if re.search(r"\b(dose|dosage|mg|how much|how many|overdose)\b", low) and (
                    "?" in clause or re.match(r"(how|what|should|can|is)\b", low)):
                notes.append(VET_NOTE)
                continue
            if "?" in clause or re.match(r"(how|what|why|should|can i|is it)\b", low):
                notes.append(f"I can only add or move tasks, so I skipped the question: \"{clause}\".")
                continue
            if re.search(r"\b(delete|remove|cancel|clear|ignore)\b", low):
                notes.append("I can't delete or cancel existing tasks; use 'Edit, complete or delete a task' "
                             f"instead. Skipped: \"{clause}\".")
                continue

            new_pet = NEW_PET_RE.search(clause)
            if new_pet:
                name = new_pet.group(2).capitalize()
                species = SPECIES.get((new_pet.group(1) or "").lower(), "other")
                if name.lower() not in [p.lower() for p in pets]:
                    calls.append(("add_pet", {"name": name, "species": species, "age": 0}))
                    pets.append(name)
                    tasks[name] = []
                last_pet = name

            pet = next((p for p in pets if re.search(rf"\b{re.escape(p)}\b", clause, re.IGNORECASE)), None)
            if pet:
                last_pet = pet
            elif re.search(r"\b(her|him|them|it)\b", low) or len(pets) == 1:
                pet = last_pet

            if re.search(r"\b(move|reschedule|push|shift)\b", low) or re.search(r"\bchange\b.*\bto\b", low):
                target = None
                for t in tasks.get(pet, []) if pet else []:
                    if any(w in low for w in re.findall(r"[a-z]+", t.lower()) if len(w) > 3):
                        target = t
                        break
                new_time = _parse_time(clause)
                if pet and target and new_time:
                    calls.append(("move_task", {"pet": pet, "description": target, "new_time": new_time}))
                else:
                    notes.append(f"I couldn't tell which task to move or to what time in: \"{clause}\".")
                continue

            activity = _find_activity(clause)
            if not activity:
                if not new_pet:
                    notes.append(f"I didn't recognise a pet-care task in: \"{clause}\".")
                continue
            if not pet:
                notes.append(f"I couldn't tell which pet \"{clause}\" is for.")
                continue
            description, default_minutes, default_time, is_med = activity
            time = _parse_time(clause)
            if time is None:
                notes.append(f"No time given for {pet}'s {description.lower()}, so I used {default_time}.")
                time = default_time
            calls.append(("add_task", {
                "pet": pet, "description": description, "time": time,
                "duration_minutes": _parse_duration(clause, default_minutes),
                "priority": _parse_priority(clause, is_med),
                "frequency": _parse_frequency(clause), "due_date": plan_date,
            }))
            tasks.setdefault(pet, []).append(description)
        return calls, notes

    # -- self-correction ------------------------------------------------------------

    @staticmethod
    def _mine(messages: list[dict]) -> set[tuple[str, str]]:
        """(pet, description) of every task this run successfully added or moved."""
        results = {m["tool_call_id"]: m["content"] for m in messages if m["role"] == "tool"}
        mine = set()
        for m in messages:
            for c in m.get("tool_calls", []) if m["role"] == "assistant" else []:
                if c["function"]["name"] in ("add_task", "move_task") and results.get(c["id"], "").startswith("OK"):
                    args = json.loads(c["function"]["arguments"])
                    mine.add((args["pet"].lower(), args["description"].lower()))
        return mine

    def _next_fix(self, messages: list[dict]) -> Optional[dict]:
        """If a task this run touched overlaps another, move it to start when the other ends."""
        moves = sum(1 for m in messages if m["role"] == "assistant"
                    for c in m.get("tool_calls", []) if c["function"]["name"] == "move_task")
        if moves >= self.MAX_FIX_MOVES:
            return None
        report = json.loads(messages[-1]["content"])
        mine = self._mine(messages)
        for conflict in report.get("conflicts", []):
            a, b = conflict["a"], conflict["b"]
            key = lambda t: (t["pet"].lower(), t["description"].lower())  # noqa: E731
            if key(b) in mine:
                mover, other = b, a
            elif key(a) in mine:
                mover, other = a, b
            else:
                continue  # a clash between the owner's own tasks: report it, don't touch it
            if other["end"] >= "23:00":
                return None
            return {"pet": mover["pet"], "description": mover["description"], "new_time": other["end"]}
        return None

    def _finish(self, messages: list[dict], notes: list[str], n: int) -> Turn:
        """Call finish with a summary built from the successful tool results."""
        done = [m["content"][4:] for m in messages if m["role"] == "tool" and m["content"].startswith("OK: ")]
        failed = [m["content"] for m in messages if m["role"] == "tool" and m["content"].startswith("ERROR")]
        parts = []
        if done:
            parts.append("Proposed: " + "; ".join(done) + ".")
        else:
            parts.append("I didn't make any changes.")
        parts.extend(failed)
        if any(m["role"] == "user" and m["content"].startswith("Automatic check found problems") for m in messages):
            parts.append("I couldn't resolve the problems the automatic check found; they are listed below.")
        parts.extend(notes)
        return Turn(None, [ToolCall(f"call_{n}_0", "finish", {"summary": " ".join(parts)})])


def get_provider(name: Optional[str] = None) -> Provider:
    """Pick a provider: explicit name, else $PAWPAL_PROVIDER, else OpenAI if a key is set, else offline."""
    name = (name or os.environ.get("PAWPAL_PROVIDER") or
            ("openai" if os.environ.get("OPENAI_API_KEY") else "offline")).lower()
    if name == "openai":
        return OpenAIProvider()
    if name == "offline":
        return OfflinePlanner()
    raise ProviderError(f"Unknown provider {name!r}; use 'openai' or 'offline'")
