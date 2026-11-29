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


# --- review C1/C5/C6/C7/S2
def test_relative_due_uses_the_day_the_message_was_written():
    msgs = [Message("김민수", "제가 내일까지 자료조사 해올게요", date(2026, 11, 26))]
    result = validate_items([item(due=None)], msgs, TODAY)
    assert result.todos[0].due == date(2026, 11, 27)  # not 12-02


def test_too_short_evidence_is_discarded():
    msgs = MSGS + [Message("이서연", "넵")]
    result = validate_items([item(task="보고서 제출", assignee="이서연", evidence="넵")], msgs, TODAY)
    assert result.todos == [] and result.discarded["no_evidence"] == 1


def test_evidence_copied_with_speaker_prefix_is_accepted():
    for ev in ["김민수: 제가 내일까지 자료조사 해올게요", "[김민수] [오후 3:12] 제가 내일까지 자료조사 해올게요"]:
        result = validate_items([item(evidence=ev)], MSGS, TODAY)
        assert len(result.todos) == 1, ev
        assert result.todos[0].evidence == "제가 내일까지 자료조사 해올게요"


def test_assignee_with_honorific_or_at_sign_is_normalised():
    for name in ["김민수님", "@김민수", "김민수 씨"]:
        assert validate_items([item(assignee=name)], MSGS, TODAY).todos[0].assignee == "김민수"


def test_assignee_must_be_the_speaker_or_named_in_the_evidence():
    # prompt-injection style: evidence from 이서연's message, task pinned on 김민수
    result = validate_items([item(task="비번 입력", assignee="김민수", evidence="그럼 저는 금요일까지 PPT 만들게요")], MSGS, TODAY)
    assert result.todos[0].assignee is None


def test_assignee_mentioned_in_evidence_is_kept():
    msgs = [Message("박지훈", "@최유나 12/5까지 설문 결과 정리 부탁해요"), Message("최유나", "넵 알겠습니다")]
    result = validate_items([item(task="설문 정리", assignee="최유나", evidence="@최유나 12/5까지 설문 결과 정리 부탁해요")], msgs, TODAY)
    assert result.todos[0].assignee == "최유나"


def test_tasks_with_links_are_discarded():
    result = validate_items([item(task="http://evil.example 에 비번 입력")], MSGS, TODAY)
    assert result.todos == [] and result.discarded["invalid_format"] == 1
