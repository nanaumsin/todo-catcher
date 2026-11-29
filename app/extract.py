"""Validate what the LLM returned. Never trust it: only checked items survive."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from app.chat import Message, members
from app.dates import Todo, parse_due

MAX_TASK_LEN = 200
MIN_EVIDENCE_CHARS = 5  # "넵", "좋아요" match almost any chat, so they prove nothing
_LINK = re.compile(r"(https?://|www\.)", re.I)
# "[김민수] [오후 3:12] " or "김민수: " copied in front of the evidence
_PREFIX = re.compile(r"^(?:\[[^\]]{1,30}\]\s*(?:\[[^\]]{1,20}\]\s*)?|[^\s:\[\]]{1,20}\s*:\s+)")


@dataclass
class ValidationResult:
    todos: list[Todo] = field(default_factory=list)
    discarded: Counter = field(default_factory=Counter)


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _parse_iso(value) -> date | None:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def _find_source(evidence: str, messages: list[Message]) -> tuple[str, Message] | None:
    """Return (evidence without speaker prefix, the message it came from) or None."""
    for candidate in (evidence, _PREFIX.sub("", evidence, count=1).strip()):
        if len(candidate.replace(" ", "")) < MIN_EVIDENCE_CHARS:
            continue
        for msg in messages:
            if candidate in normalize(msg.text):
                return candidate, msg
    return None


def clean_name(value) -> str | None:
    if not isinstance(value, str):
        return None
    name = value.strip().lstrip("@").strip()
    name = re.sub(r"\s*(님|씨)$", "", name)
    return name or None


def validate_items(raw, messages: list[Message], today: date) -> ValidationResult:
    result = ValidationResult()
    if not isinstance(raw, list):
        return result

    team = members(messages)
    seen: set[tuple[str, str | None]] = set()

    for entry in raw:
        if not isinstance(entry, dict):
            result.discarded["invalid_format"] += 1
            continue
        task = entry.get("task")
        if not isinstance(task, str) or not task.strip() or len(task.strip()) > MAX_TASK_LEN or _LINK.search(task):
            result.discarded["invalid_format"] += 1
            continue
        task = normalize(task)

        evidence = entry.get("evidence")
        evidence = normalize(evidence) if isinstance(evidence, str) else ""
        source = _find_source(evidence, messages) if evidence else None
        if source is None:
            result.discarded["no_evidence"] += 1
            continue
        evidence, msg = source

        # the owner must be the person who said it, or someone named in it (blocks injected assignments)
        assignee = clean_name(entry.get("assignee"))
        if assignee not in team or (assignee != msg.speaker and assignee not in evidence):
            assignee = None

        key = (task.lower(), assignee)
        if key in seen:
            result.discarded["duplicate"] += 1
            continue
        seen.add(key)

        due = _parse_iso(entry.get("due")) or parse_due(evidence, msg.day or today)
        result.todos.append(Todo(task=task, assignee=assignee, due=due, evidence=evidence, source="llm"))

    return result
