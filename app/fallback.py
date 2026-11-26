"""Rule-based todo extraction. Used when the LLM is off, down, or returns garbage."""
from __future__ import annotations

import re
from datetime import date

from app.chat import Message, members
from app.dates import Todo, parse_due

MAX_TASK_LEN = 200

# "I will do it" -> the speaker owns the task
_SELF = re.compile(r"(할게|해올게|해 올게|하겠|맡을게|맡겠|만들게|쓸게|써올게|정리할게|준비할게|올릴게)")
# "please do it" -> someone else (mentioned, or nobody yet)
_REQUEST = re.compile(r"(해\s*주세요|해줘|해주실|부탁|까지|담당|TODO|todo|할 일)")
_MENTION = re.compile(r"@(\S+)")


def fallback_extract(messages: list[Message], today: date) -> list[Todo]:
    team = members(messages)
    todos: list[Todo] = []
    for msg in messages:
        text = msg.text.strip()
        is_self = bool(_SELF.search(text))
        if not is_self and not _REQUEST.search(text):
            continue

        mentioned = [name for name in _MENTION.findall(text) if name in team]
        if mentioned:
            assignee = mentioned[0]
        elif is_self:
            assignee = msg.speaker
        else:
            assignee = None

        task = re.sub(r"\s+", " ", _MENTION.sub("", text)).strip()[:MAX_TASK_LEN]
        todos.append(Todo(task=task, assignee=assignee, due=parse_due(text, today), evidence=text, source="rule"))
    return todos
