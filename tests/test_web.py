import json
import os
import re
import stat
from datetime import date, datetime, timezone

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


def token(c, page="/login"):
    html = c.get(page).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def signup(c, name="minsu", pw="pw-12345678"):
    return c.post("/signup", data={"username": name, "password": pw, "csrf_token": token(c, "/signup")}, follow_redirects=True)


def login(c, name="minsu", pw="pw-12345678"):
    return c.post("/login", data={"username": name, "password": pw, "csrf_token": token(c)}, follow_redirects=True)


def new_board(c, title="캡스톤 회의", chat=CHAT):
    return c.post("/boards", data={"title": title, "chat": chat, "csrf_token": token(c, "/boards")}, follow_redirects=True)


def logout(c):
    return c.post("/logout", data={"csrf_token": token(c, "/boards")})


def toggle(c, board_id=1, todo_id=1):
    return c.post(f"/boards/{board_id}/todos/{todo_id}/toggle", data={"csrf_token": token(c, "/boards")})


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
    logout(c)
    resp = signup(c)
    assert "이미 있는 아이디" in resp.get_data(as_text=True)


def test_wrong_password_does_not_log_in(app):
    c = app.test_client()
    signup(c)
    logout(c)
    resp = login(c, pw="wrong-password")
    assert "아이디 또는 비밀번호" in resp.get_data(as_text=True)
    assert c.get("/boards").status_code == 302


def test_other_users_board_and_todos_are_404(app):
    a, b = app.test_client(), app.test_client()
    signup(a, "alice")
    new_board(a)
    signup(b, "bob")
    assert b.get("/boards/1").status_code == 404
    assert toggle(b).status_code == 404
    assert "캡스톤 회의" not in b.get("/boards").get_data(as_text=True)


def test_toggle_marks_todo_done(app):
    c = app.test_client()
    signup(c)
    new_board(c)
    toggle(c)
    assert "done" in c.get("/boards/1").get_data(as_text=True)


def test_health_reports_db_llm_schema_and_version(app):
    data = app.test_client().get("/health").get_json()
    assert data == {"status": "ok", "db": "ok", "llm": "disabled", "schema": 2, "version": "abc123"}


def test_ops_counts_llm_calls_failures_discards_and_fallbacks(tmp_path):
    replies = ["not json", json.dumps({"todos": [{"task": "x", "assignee": None, "due": None, "evidence": "없는 문장"}]})]

    def post(url, headers=None, json=None, timeout=None):
        return {"choices": [{"message": {"content": replies.pop(0)}}]}

    app = make_app(tmp_path, llm=LLMClient(api_key="k", post=post))
    c = app.test_client()
    signup(c)
    new_board(c)
    stats = c.get("/ops.json").get_json()
    assert stats["last_llm_error"].startswith("JSONDecodeError")
    del stats["last_llm_error"]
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


# --- review S1/S5: CSRF token on every POST, SameSite cookie
def test_post_without_csrf_token_is_rejected(app):
    c = app.test_client()
    signup(c)
    assert c.post("/boards", data={"title": "x", "chat": CHAT}).status_code == 400
    assert c.post("/login", data={"username": "minsu", "password": "pw-12345678"}).status_code == 400
    assert c.post("/boards/1/todos/1/toggle", data={"csrf_token": "wrong"}).status_code == 400


def test_session_cookie_is_samesite_lax(app):
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"


# --- review S8/D2: one secret key per volume, private file, regenerated if empty
def test_secret_key_file_is_shared_private_and_never_empty(tmp_path):
    a = create_app({"DATA_DIR": str(tmp_path), "LLM": LLMClient(api_key="")})
    b = create_app({"DATA_DIR": str(tmp_path), "LLM": LLMClient(api_key="")})
    key_file = tmp_path / "secret_key"
    assert a.secret_key == b.secret_key and len(a.secret_key) >= 32
    assert stat.S_IMODE(os.stat(key_file).st_mode) == 0o600
    key_file.write_text("")
    c = create_app({"DATA_DIR": str(tmp_path), "LLM": LLMClient(api_key="")})
    assert len(c.secret_key) >= 32


# --- review C4/S3: unreadable or huge chats are refused with a message
def test_chat_with_no_recognisable_messages_shows_a_message(app):
    c = app.test_client()
    signup(c)
    resp = new_board(c, chat="그냥 메모 한 줄")
    assert "대화 형식을 알아볼 수 없어요" in resp.get_data(as_text=True)
    assert c.get("/boards/1").status_code == 404


def test_too_long_chat_is_refused_before_calling_llm(app):
    c = app.test_client()
    signup(c)
    resp = new_board(c, chat="김민수: 할게요\n" * 3000)
    assert "너무 길어요" in resp.get_data(as_text=True)


# --- review C8: "today" is the Korean date, not the server's UTC date
def test_korea_today_uses_kst():
    from app.web import korea_today

    assert korea_today(datetime(2026, 12, 1, 16, 30, tzinfo=timezone.utc)) == date(2026, 12, 2)
    assert korea_today(datetime(2026, 12, 1, 14, 0, tzinfo=timezone.utc)) == date(2026, 12, 1)


# --- provider switch: any OpenAI-compatible API, key in LLM_API_KEY (FACTCHAT_API_KEY still accepted)
def test_llm_key_is_read_from_llm_api_key(tmp_path, monkeypatch):
    monkeypatch.delenv("FACTCHAT_API_KEY", raising=False)
    monkeypatch.setenv("LLM_API_KEY", "k-test")
    app = create_app({"DATA_DIR": str(tmp_path), "APP_VERSION": "v"})
    assert app.test_client().get("/health").get_json()["llm"] == "enabled"


def test_old_factchat_key_name_still_works(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("FACTCHAT_API_KEY", "k-test")
    app = create_app({"DATA_DIR": str(tmp_path), "APP_VERSION": "v"})
    assert app.test_client().get("/health").get_json()["llm"] == "enabled"


def test_default_provider_is_gemini_openai_compatible_endpoint():
    from app.llm import DEFAULT_BASE_URL

    assert DEFAULT_BASE_URL == "https://generativelanguage.googleapis.com/v1beta/openai"


def test_last_llm_error_survives_restart_and_is_none_before_any_failure(tmp_path):
    def post(url, headers=None, json=None, timeout=None):
        raise TimeoutError("read timed out")

    c = make_app(tmp_path).test_client()
    signup(c)
    assert c.get("/ops.json").get_json()["last_llm_error"] is None
    c2 = make_app(tmp_path, llm=LLMClient(api_key="k", post=post)).test_client()
    login(c2)
    new_board(c2)
    c3 = make_app(tmp_path).test_client()
    login(c3)
    assert c3.get("/ops.json").get_json()["last_llm_error"] == "TimeoutError: read timed out"
    assert "TimeoutError: read timed out" in c3.get("/ops").get_data(as_text=True)
