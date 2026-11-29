from datetime import date

from app.chat import Message
from app.fallback import fallback_extract

TODAY = date(2026, 12, 1)


def test_self_commitment_is_assigned_to_the_speaker_with_due_date():
    todos = fallback_extract([Message("김민수", "제가 내일까지 자료조사 해올게요")], TODAY)
    assert len(todos) == 1
    assert todos[0].assignee == "김민수"
    assert todos[0].due == date(2026, 12, 2)
    assert todos[0].source == "rule"
    assert todos[0].evidence == "제가 내일까지 자료조사 해올게요"


def test_mention_assigns_to_the_mentioned_member():
    msgs = [Message("이서연", "안녕하세요"), Message("김민수", "@이서연 금요일까지 PPT 부탁해요")]
    todos = fallback_extract(msgs, TODAY)
    assert [(t.assignee, t.due) for t in todos] == [("이서연", date(2026, 12, 4))]


def test_request_without_mention_is_unassigned():
    todos = fallback_extract([Message("김민수", "누가 12/9까지 보고서 정리해주세요")], TODAY)
    assert todos[0].assignee is None
    assert todos[0].due == date(2026, 12, 9)


def test_small_talk_is_not_a_todo():
    msgs = [Message("김민수", "좋아요"), Message("이서연", "ㅋㅋㅋ 오늘 날씨 좋네요"), Message("박지훈", "수고하셨습니다")]
    assert fallback_extract(msgs, TODAY) == []


def test_long_message_task_is_truncated_to_200_chars():
    todos = fallback_extract([Message("김민수", "제가 할게요 " + "가" * 500)], TODAY)
    assert len(todos[0].task) <= 200


# --- review C1/C7
def test_mention_with_honorific_or_comma_is_recognised():
    msgs = [Message("이서연", "안녕하세요"), Message("김민수", "@이서연님 금요일까지 PPT 해주세요"), Message("박지훈", "@이서연, 자료도 부탁해요")]
    assert [t.assignee for t in fallback_extract(msgs, TODAY)] == ["이서연", "이서연"]


def test_self_commitment_prefers_speaker_over_mention():
    msgs = [Message("이서연", "누가 할래요?"), Message("김민수", "@이서연 제가 할게요")]
    assert fallback_extract(msgs, TODAY)[0].assignee == "김민수"


def test_due_is_relative_to_the_message_day():
    msgs = [Message("김민수", "제가 내일까지 할게요", date(2026, 11, 26))]
    assert fallback_extract(msgs, TODAY)[0].due == date(2026, 11, 27)
