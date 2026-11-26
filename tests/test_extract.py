from datetime import date

from app.chat import Message
from app.extract import validate_items

TODAY = date(2026, 12, 1)
MSGS = [
    Message("김민수", "제가 내일까지 자료조사 해올게요"),
    Message("이서연", "그럼 저는   금요일까지 PPT 만들게요"),
]


def item(**kw):
    base = {"task": "자료조사", "assignee": "김민수", "due": "2026-12-02", "evidence": "내일까지 자료조사 해올게요"}
    base.update(kw)
    return base


def test_valid_item_is_accepted():
    result = validate_items([item()], MSGS, TODAY)
    assert [t.task for t in result.todos] == ["자료조사"]
    assert result.todos[0].due == date(2026, 12, 2)
    assert result.todos[0].evidence == "내일까지 자료조사 해올게요"
    assert sum(result.discarded.values()) == 0


def test_evidence_not_in_chat_is_discarded_as_no_evidence():
    result = validate_items([item(evidence="제가 보고서도 쓸게요")], MSGS, TODAY)
    assert result.todos == []
    assert result.discarded["no_evidence"] == 1


def test_empty_or_missing_evidence_is_discarded_as_no_evidence():
    result = validate_items([item(evidence=""), item(evidence=None)], MSGS, TODAY)
    assert result.todos == []
    assert result.discarded["no_evidence"] == 2


def test_evidence_matches_even_if_whitespace_differs():
    result = validate_items([item(task="PPT", assignee="이서연", evidence="금요일까지 PPT 만들게요")], MSGS, TODAY)
    assert len(result.todos) == 1


def test_bad_shapes_are_discarded_as_invalid_format():
    bad = ["just a string", item(task=""), item(task="   "), item(task=None), item(task="x" * 201), {"evidence": "자료조사"}]
    result = validate_items(bad, MSGS, TODAY)
    assert result.todos == []
    assert result.discarded["invalid_format"] == 6


def test_duplicate_task_for_same_assignee_is_kept_once():
    result = validate_items([item(), item(task=" 자료조사 ")], MSGS, TODAY)
    assert len(result.todos) == 1
    assert result.discarded["duplicate"] == 1


def test_unknown_assignee_becomes_unassigned():
    result = validate_items([item(assignee="홍길동")], MSGS, TODAY)
    assert result.todos[0].assignee is None


def test_bad_llm_due_is_recomputed_from_evidence():
    result = validate_items([item(due="next friday"), item(task="PPT", assignee="이서연", due=None, evidence="금요일까지 PPT 만들게요")], MSGS, TODAY)
    assert result.todos[0].due == date(2026, 12, 2)  # "내일까지" in evidence
    assert result.todos[1].due == date(2026, 12, 4)  # "금요일까지"


def test_non_list_input_is_treated_as_empty():
    result = validate_items(None, MSGS, TODAY)
    assert result.todos == []
