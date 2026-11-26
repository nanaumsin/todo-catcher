import json
from datetime import date

import pytest

from app.llm import LLMClient
from app.web import create_app

CHAT = "김민수: 제가 내일까지 자료조사 해올게요\n이서연: 저는 어제까지 회의록 올릴게요\n박지훈: 좋아요"


def make_app(tmp_path, llm=None, version="abc123"):
    return create_app(
        {
            "TESTING": True,
            "DATA_DIR": str(tmp_path),
            "SECRET_KEY": "test",
            "LLM": llm or LLMClient(api_key=""),
            "TODAY": lambda: date(2026, 12, 1),
            "APP_VERSION": version,
        }
    )


def signup(c, name="minsu", pw="pw-12345678"):
    return c.post("/signup", data={"username": name, "password": pw}, follow_redirects=True)


def login(c, name="minsu", pw="pw-12345678"):
    return c.post("/login", data={"username": name, "password": pw}, follow_redirects=True)


def new_board(c, title="캡스톤 회의", chat=CHAT):
    return c.post("/boards", data={"title": title, "chat": chat}, follow_redirects=True)


@pytest.fixture
def app(tmp_path):
    return make_app(tmp_path)


def test_board_pages_require_login(app):
    resp = app.test_client().get("/boards")
    assert resp.status_code == 302 and "/login" in resp.headers["Location"]


def test_signup_then_create_board_extracts_and_sorts_todos(app):
    c = app.test_client()
    signup(c)
    page = new_board(c).get_data(as_text=True)
    assert "자료조사" in page and "회의록" in page
    # overdue (어제) comes before tomorrow's task
    assert page.index("회의록") < page.index("자료조사")
    assert "규칙 기반" in page  # no key -> fallback is visible to the user


def test_duplicate_username_is_rejected(app):
    c = app.test_client()
    signup(c)
    c.post("/logout")
    resp = signup(c)
    assert "이미 있는 아이디" in resp.get_data(as_text=True)


def test_wrong_password_does_not_log_in(app):
    c = app.test_client()
    signup(c)
    c.post("/logout")
    resp = login(c, pw="wrong-password")
    assert "아이디 또는 비밀번호" in resp.get_data(as_text=True)
    assert c.get("/boards").status_code == 302


def test_other_users_board_and_todos_are_404(app):
    a, b = app.test_client(), app.test_client()
    signup(a, "alice")
    new_board(a)
    signup(b, "bob")
    assert b.get("/boards/1").status_code == 404
    assert b.post("/boards/1/todos/1/toggle").status_code == 404
    assert "캡스톤 회의" not in b.get("/boards").get_data(as_text=True)


def test_toggle_marks_todo_done(app):
    c = app.test_client()
    signup(c)
    new_board(c)
    c.post("/boards/1/todos/1/toggle")
    assert "done" in c.get("/boards/1").get_data(as_text=True)


def test_health_reports_db_llm_schema_and_version(app):
    data = app.test_client().get("/health").get_json()
    assert data == {"status": "ok", "db": "ok", "llm": "disabled", "schema": 1, "version": "abc123"}


def test_ops_counts_llm_calls_failures_discards_and_fallbacks(tmp_path):
    replies = ["not json", json.dumps({"todos": [{"task": "x", "assignee": None, "due": None, "evidence": "없는 문장"}]})]

    def post(url, headers=None, json=None, timeout=None):
        return {"choices": [{"message": {"content": replies.pop(0)}}]}

    app = make_app(tmp_path, llm=LLMClient(api_key="k", post=post))
    c = app.test_client()
    signup(c)
    new_board(c)
    stats = c.get("/ops.json").get_json()
    assert stats == {"llm_calls": 2, "llm_failures": 1, "discarded": 1, "fallbacks": 1, "boards": 1, "todos": 2}


def test_accounts_and_boards_survive_a_new_app_on_the_same_data_dir(tmp_path):
    c = make_app(tmp_path).test_client()
    signup(c)
    new_board(c)
    c2 = make_app(tmp_path, version="new-commit").test_client()  # "redeploy"
    login(c2)
    assert "캡스톤 회의" in c2.get("/boards").get_data(as_text=True)


def test_empty_chat_is_rejected_with_message(app):
    c = app.test_client()
    signup(c)
    resp = new_board(c, chat="   ")
    assert "대화 내용을 붙여넣어" in resp.get_data(as_text=True)
