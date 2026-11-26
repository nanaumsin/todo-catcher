"""Korean due-date parsing and urgency rules. Pure: `today` is always passed in."""
from __future__ import annotations

import re
from datetime import date, timedelta

WEEKDAYS = {"월": 0, "화": 1, "수": 2, "목": 3, "금": 4, "토": 5, "일": 6}

_MONTH_DAY = re.compile(r"(?<!\d)(\d{1,2})\s*(?:/|월|\.)\s*(\d{1,2})(?!\d)")
_WEEKDAY = re.compile(r"(다음\s*주|담주|이번\s*주)?\s*([월화수목금토일])요일")


def parse_due(text: str, today: date) -> date | None:
    """Return the due date written in `text`, or None if there is none."""
    if not text:
        return None
    if "오늘" in text:
        return today
    if "모레" in text:  # includes 내일모레
        return today + timedelta(days=2)
    if "내일" in text:
        return today + timedelta(days=1)

    m = _MONTH_DAY.search(text)
    if m:
        month, day = int(m.group(1)), int(m.group(2))
        try:
            due = date(today.year, month, day)
        except ValueError:
            return None
        if due < today:
            try:
                due = date(today.year + 1, month, day)
            except ValueError:
                return None
        return due

    m = _WEEKDAY.search(text)
    if m:
        prefix, wd = m.group(1), WEEKDAYS[m.group(2)]
        this_monday = today - timedelta(days=today.weekday())
        if prefix and prefix.replace(" ", "") in ("다음주", "담주"):
            return this_monday + timedelta(days=7 + wd)
        if prefix:  # 이번 주
            return this_monday + timedelta(days=wd)
        return today + timedelta(days=(wd - today.weekday()) % 7)

    return None
