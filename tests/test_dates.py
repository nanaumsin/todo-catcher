from datetime import date

import pytest

from app.dates import parse_due

TUE = date(2026, 12, 1)  # 2026-12-01 is a Tuesday


@pytest.mark.parametrize(
    "text, expected",
    [
        ("오늘까지 올려주세요", date(2026, 12, 1)),
        ("어제까지 했어야 했는데", date(2026, 11, 30)),
        ("그저께 마감이었던 것", date(2026, 11, 29)),
        ("내일까지 자료조사 해올게요", date(2026, 12, 2)),
        ("모레까지 PPT 초안", date(2026, 12, 3)),
        ("내일모레까지 할게요", date(2026, 12, 3)),
        ("금요일까지 대본 써올게", date(2026, 12, 4)),
        ("화요일까지", date(2026, 12, 1)),  # same weekday -> today
        ("다음 주 월요일까지 발표 연습", date(2026, 12, 7)),
        ("담주 금요일 회의 전까지", date(2026, 12, 11)),
        ("12/9까지 제출", date(2026, 12, 9)),
        ("12월 15일까지 최종본", date(2026, 12, 15)),
        ("1/3까지", date(2027, 1, 3)),  # already passed this year -> next year
    ],
)
def test_parse_due_korean_expressions(text, expected):
    assert parse_due(text, TUE) == expected


@pytest.mark.parametrize("text", ["2/30까지", "13/1까지", "알아서 해주세요", ""])
def test_parse_due_returns_none_when_no_valid_date(text):
    assert parse_due(text, TUE) is None


from app.dates import Todo, sort_todos, urgency


@pytest.mark.parametrize(
    "due, expected",
    [
        (date(2026, 11, 30), "overdue"),
        (date(2026, 12, 1), "today"),
        (date(2026, 12, 4), "soon"),  # within 3 days
        (date(2026, 12, 5), "later"),
        (None, "no_due"),
    ],
)
def test_urgency_levels(due, expected):
    assert urgency(due, TUE) == expected


def test_sort_puts_overdue_first_no_due_last_and_done_at_the_end():
    todos = [
        Todo(task="no due", due=None),
        Todo(task="later", due=date(2026, 12, 20)),
        Todo(task="done overdue", due=date(2026, 11, 1), done=True),
        Todo(task="soon b", due=date(2026, 12, 3)),
        Todo(task="overdue", due=date(2026, 11, 29)),
        Todo(task="soon a", due=date(2026, 12, 2)),
        Todo(task="today", due=date(2026, 12, 1)),
    ]
    assert [t.task for t in sort_todos(todos, TUE)] == [
        "overdue",
        "today",
        "soon a",
        "soon b",
        "later",
        "no due",
        "done overdue",
    ]
