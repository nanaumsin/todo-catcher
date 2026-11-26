"""Korean due-date parsing and urgency rules. Pure: `today` is always passed in."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

WEEKDAYS = {"월": 0, "화": 1, "수": 2, "목": 3, "금": 4, "토": 5, "일": 6}

_UNIT = r"(?:분|장|점|%|개|명|쪽|페이지|시간|초|배|판)"
_TOKEN = re.compile(
    r"(?P<iso>(?<!\d)\d{4}-\d{1,2}-\d{1,2}(?!\d))"
    r"|(?P<md>(?<![\d.v])(?P<m>\d{1,2})\s*(?:/|월\s*|\.\s*)(?P<d>\d{1,2})(?:\s*일)?(?![\d.])(?!\s*" + _UNIT + r"))"
    r"|(?P<wd>(?P<prefix>다음\s*주|담주|이번\s*주)?\s*(?P<day>[월화수목금토일])요일)"
    r"|(?P<rel>오늘|내일\s*모레|모레|내일|그저께|그제|어제)"
)
_DEADLINE_AFTER = re.compile(r"\s*(?:전\s*)?(?:까지|마감)")
_REL_DAYS = {"오늘": 0, "내일": 1, "모레": 2, "내일모레": 2, "어제": -1, "그제": -2, "그저께": -2}


def _resolve(m: re.Match, today: date) -> date | None:
    if m.group("iso"):
        try:
            return date(*map(int, m.group("iso").split("-")))
        except ValueError:
            return None
    if m.group("md"):
        month, day = int(m.group("m")), int(m.group("d"))
        try:
            due = date(today.year, month, day)
            return due if due >= today else date(today.year + 1, month, day)
        except ValueError:
            return None
    if m.group("wd"):
        prefix, wd = m.group("prefix"), WEEKDAYS[m.group("day")]
        this_monday = today - timedelta(days=today.weekday())
        if prefix and prefix.replace(" ", "") in ("다음주", "담주"):
            return this_monday + timedelta(days=7 + wd)
        if prefix:  # 이번 주
            return this_monday + timedelta(days=wd)
        return today + timedelta(days=(wd - today.weekday()) % 7)
    return today + timedelta(days=_REL_DAYS[m.group("rel").replace(" ", "")])


def parse_due(text: str, today: date) -> date | None:
    """Return the due date written in `text`, or None if there is none.

    Several date words can appear in one sentence ("오늘 회의 내용 내일까지 올릴게요").
    The one followed by 까지/마감 is the deadline; otherwise the last valid one wins.
    """
    if not text:
        return None
    found: list[tuple[date, bool]] = []
    for m in _TOKEN.finditer(text):
        due = _resolve(m, today)
        if due is not None:
            found.append((due, bool(_DEADLINE_AFTER.match(text, m.end()))))
    if not found:
        return None
    attached = [d for d, is_deadline in found if is_deadline]
    return attached[0] if attached else found[-1][0]


URGENCY_ORDER = {"overdue": 0, "today": 1, "soon": 2, "later": 3, "no_due": 4}
SOON_DAYS = 3


@dataclass
class Todo:
    task: str
    assignee: str | None = None
    due: date | None = None
    evidence: str = ""
    source: str = "llm"  # "llm" or "rule"
    done: bool = False
    id: int | None = None


def urgency(due: date | None, today: date) -> str:
    if due is None:
        return "no_due"
    delta = (due - today).days
    if delta < 0:
        return "overdue"
    if delta == 0:
        return "today"
    if delta <= SOON_DAYS:
        return "soon"
    return "later"


def sort_todos(todos: list[Todo], today: date) -> list[Todo]:
    return sorted(
        todos,
        key=lambda t: (t.done, URGENCY_ORDER[urgency(t.due, today)], t.due or date.max, t.task),
    )
