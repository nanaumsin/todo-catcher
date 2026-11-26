"""Validate what the LLM returned. Never trust it: only checked items survive."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from app.chat import Message, members
from app.dates import Todo, parse_due

MAX_TASK_LEN = 200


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


def validate_items(raw, messages: list[Message], today: date) -> ValidationResult:
    result = ValidationResult()
    if not isinstance(raw, list):
        return result

    team = members(messages)
    corpus = [normalize(m.text) for m in messages]
    seen: set[tuple[str, str | None]] = set()

    for entry in raw:
        if not isinstance(entry, dict):
            result.discarded["invalid_format"] += 1
            continue
        task = entry.get("task")
        if not isinstance(task, str) or not task.strip() or len(task.strip()) > MAX_TASK_LEN:
            result.discarded["invalid_format"] += 1
            continue
        task = normalize(task)

        evidence = entry.get("evidence")
        evidence = normalize(evidence) if isinstance(evidence, str) else ""
        if not evidence or not any(evidence in text for text in corpus):
            result.discarded["no_evidence"] += 1
            continue

        assignee = entry.get("assignee")
        assignee = assignee.strip() if isinstance(assignee, str) and assignee.strip() in team else None

        key = (task.lower(), assignee)
        if key in seen:
            result.discarded["duplicate"] += 1
            continue
        seen.add(key)

        due = _parse_iso(entry.get("due")) or parse_due(evidence, today)
        result.todos.append(Todo(task=task, assignee=assignee, due=due, evidence=evidence, source="llm"))

    return result
