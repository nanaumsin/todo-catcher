from datetime import date

import pytest

from app.dates import parse_due

TUE = date(2026, 12, 1)  # 2026-12-01 is a Tuesday


@pytest.mark.parametrize(
    "text, expected",
    [
        ("오늘까지 올려주세요", date(2026, 12, 1)),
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
