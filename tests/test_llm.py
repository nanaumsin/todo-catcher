import json
from datetime import date

import pytest

from app.llm import LLMClient, extract_todos

TODAY = date(2026, 12, 1)
CHAT = "김민수: 제가 내일까지 자료조사 해올게요\n이서연: 저는 금요일까지 PPT 만들게요\n박지훈: 좋아요"
GOOD = json.dumps(
    {
        "todos": [
            {"task": "자료조사", "assignee": "김민수", "due": "2026-12-02", "evidence": "제가 내일까지 자료조사 해올게요"},
            {"task": "PPT 제작", "assignee": "이서연", "due": "2026-12-04", "evidence": "저는 금요일까지 PPT 만들게요"},
        ]
    },
    ensure_ascii=False,
)


class FakePost:
    """Returns prepared replies instead of calling the network."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, url, headers=None, json=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return {"choices": [{"message": {"content": reply}}]}


def client(*replies, api_key="test-key"):
    post = FakePost(*replies)
    return LLMClient(api_key=api_key, post=post, base_url="https://llm.test/v1", model="test-model"), post


def test_good_reply_is_used_and_validated():
    llm, post = client(GOOD)
    result = extract_todos(CHAT, TODAY, llm)
    assert len(post.calls) == 1
    assert result.used_fallback is False
    assert [(t.task, t.assignee, t.source) for t in result.todos] == [("자료조사", "김민수", "llm"), ("PPT 제작", "이서연", "llm")]
    assert result.llm_calls == 1 and result.llm_failures == 0


def test_request_goes_to_chat_completions_with_bearer_key():
    llm, post = client(GOOD)
    extract_todos(CHAT, TODAY, llm)
    call = post.calls[0]
    assert call["url"] == "https://llm.test/v1/chat/completions"
    assert call["headers"]["Authorization"] == "Bearer test-key"
    assert call["json"]["model"] == "test-model"
    assert "2026-12-01" in json.dumps(call["json"], ensure_ascii=False)  # today is in the prompt


def test_retries_exactly_once_when_reply_is_not_json():
    llm, post = client("sorry, here you go", GOOD)
    result = extract_todos(CHAT, TODAY, llm)
    assert len(post.calls) == 2
    assert result.used_fallback is False
    assert len(result.todos) == 2
    assert result.llm_failures == 1


def test_falls_back_to_rules_after_two_bad_replies():
    llm, post = client("not JSON", "still not JSON")
    result = extract_todos(CHAT, TODAY, llm)
    assert len(post.calls) == 2
    assert result.used_fallback is True
    assert result.fallback_reason == "bad_reply"
    assert {t.source for t in result.todos} == {"rule"}
    assert len(result.todos) == 2


def test_network_error_or_timeout_falls_back():
    llm, post = client(TimeoutError("timed out"), ConnectionError("down"))
    result = extract_todos(CHAT, TODAY, llm)
    assert result.used_fallback is True
    assert result.llm_failures == 2


def test_no_api_key_never_calls_network_and_falls_back():
    llm, post = client(GOOD, api_key="")
    result = extract_todos(CHAT, TODAY, llm)
    assert post.calls == []
    assert result.used_fallback is True
    assert result.fallback_reason == "no_key"
    assert len(result.todos) == 2


def test_code_fenced_json_is_accepted():
    llm, _ = client("```json\n" + GOOD + "\n```")
    result = extract_todos(CHAT, TODAY, llm)
    assert result.used_fallback is False and len(result.todos) == 2


def test_discarded_items_are_counted_and_all_discarded_means_fallback():
    bad = json.dumps({"todos": [{"task": "보고서", "assignee": "김민수", "due": None, "evidence": "지어낸 문장"}]})
    llm, _ = client(bad)
    result = extract_todos(CHAT, TODAY, llm)
    assert result.discarded["no_evidence"] == 1
    assert result.used_fallback is True
    assert result.fallback_reason == "all_discarded"


def test_empty_chat_returns_nothing_without_calling_llm():
    llm, post = client(GOOD)
    result = extract_todos("   ", TODAY, llm)
    assert result.todos == [] and post.calls == []


def test_api_key_is_not_in_repr():
    llm, _ = client(GOOD, api_key="sk-secret-123")
    assert "sk-secret-123" not in repr(llm)


# --- real-model run (Gemini): failures must be diagnosable, slow thinking must be bounded
def test_each_failed_attempt_is_recorded_with_its_reason():
    llm, _ = client(TimeoutError("read timed out"), "not json")
    result = extract_todos(CHAT, TODAY, llm)
    assert result.errors[0] == "TimeoutError: read timed out"
    assert result.errors[1].startswith("JSONDecodeError")


def test_api_key_never_appears_in_recorded_errors():
    llm, _ = client(RuntimeError("401 for key sk-secret-123"), RuntimeError("again sk-secret-123"), api_key="sk-secret-123")
    result = extract_todos(CHAT, TODAY, llm)
    assert all("sk-secret-123" not in e for e in result.errors)
    assert "***" in result.errors[0]


def test_empty_content_is_a_failed_attempt_not_a_crash():
    llm, _ = client(None, GOOD)
    result = extract_todos(CHAT, TODAY, llm)
    assert result.llm_failures == 1 and "empty" in result.errors[0]
    assert result.used_fallback is False


def test_reasoning_effort_is_sent_only_when_configured():
    post = FakePost(GOOD, GOOD)
    extract_todos(CHAT, TODAY, LLMClient(api_key="k", post=post, base_url="https://x", model="m", reasoning_effort="low"))
    extract_todos(CHAT, TODAY, LLMClient(api_key="k", post=post, base_url="https://x", model="m"))
    assert post.calls[0]["json"]["reasoning_effort"] == "low"
    assert "reasoning_effort" not in post.calls[1]["json"]
