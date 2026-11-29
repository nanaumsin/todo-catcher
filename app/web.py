"""Flask web app: pages, API and /health. Logic lives in the pure modules."""
from __future__ import annotations

import hmac
import os
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app import db
from app.chat import parse_chat
from app.dates import sort_todos, urgency
from app.llm import DEFAULT_BASE_URL, DEFAULT_MODEL, LLMClient, extract_todos

URGENCY_LABEL = {"overdue": "지남", "today": "오늘", "soon": "임박", "later": "여유", "no_due": "마감 없음"}
FALLBACK_LABEL = {
    "no_key": "LLM 키가 없어 규칙 기반으로 추출했어요",
    "bad_reply": "LLM 응답이 올바르지 않아 규칙 기반으로 추출했어요",
    "all_discarded": "LLM 결과가 모두 검증에서 탈락해 규칙 기반으로 추출했어요",
}


KST = timezone(timedelta(hours=9))  # Korea has no daylight saving time
MAX_CHAT_CHARS = 20_000


def korea_today(now: datetime | None = None) -> date:
    """The container clock is UTC; deadlines are Korean dates."""
    return (now or datetime.now(timezone.utc)).astimezone(KST).date()


def _secret_key(data_dir: Path) -> str:
    """Keep the session key on the volume so logins survive a redeploy.

    Several gunicorn workers start at once: exactly one creates the file (O_EXCL),
    the others wait until it has content. The file is readable by its owner only.
    """
    path = data_dir / "secret_key"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        for _ in range(10):
            key = path.read_text().strip()
            if len(key) >= 32:
                return key
            time.sleep(0.02)  # another worker may still be writing
        # still empty or broken: replace it atomically
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
        os.replace(tmp, path)
        return path.read_text().strip()
    key = secrets.token_hex(32)
    with os.fdopen(fd, "w") as f:
        f.write(key)
    return key


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    config = config or {}

    data_dir = Path(config.get("DATA_DIR") or os.environ.get("DATA_DIR", "data"))
    data_dir.mkdir(parents=True, exist_ok=True)
    app.config.update(
        DB_PATH=str(data_dir / "app.db"),
        SECRET_KEY=config.get("SECRET_KEY") or os.environ.get("SECRET_KEY") or _secret_key(data_dir),
        APP_VERSION=config.get("APP_VERSION") or os.environ.get("APP_VERSION", "dev"),
        TESTING=config.get("TESTING", False),
        MAX_CONTENT_LENGTH=200_000,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_HTTPONLY=True,
    )
    llm = config.get("LLM") or LLMClient(
        api_key=os.environ.get("LLM_API_KEY") or os.environ.get("FACTCHAT_API_KEY"),
        base_url=os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL),
        model=os.environ.get("LLM_MODEL", DEFAULT_MODEL),
        reasoning_effort=os.environ.get("LLM_REASONING_EFFORT"),
    )
    today = config.get("TODAY") or korea_today
    db.init(app.config["DB_PATH"])

    def conn():
        if "db" not in g:
            g.db = db.connect(app.config["DB_PATH"])
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        c = g.pop("db", None)
        if c is not None:
            c.close()

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            return view(*args, **kwargs)

        return wrapped

    def own_board(board_id: int):
        row = conn().execute("SELECT * FROM boards WHERE id = ? AND user_id = ?", (board_id, session["user_id"])).fetchone()
        if row is None:
            abort(404)
        return row

    def csrf_token() -> str:
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return session["csrf"]

    @app.before_request
    def check_csrf():
        if request.method == "POST":
            sent = request.form.get("csrf_token", "")
            if not sent or not hmac.compare_digest(sent, session.get("csrf", "")):
                abort(400)

    def start_session(user_id: int, username: str) -> None:
        session.clear()  # new session id contents on login (no fixation), new CSRF token
        session.update(user_id=user_id, username=username, csrf=secrets.token_urlsafe(32))

    @app.context_processor
    def inject():
        return {"username": session.get("username"), "version": app.config["APP_VERSION"][:7], "csrf_token": csrf_token}

    @app.get("/")
    def index():
        return redirect(url_for("boards" if "user_id" in session else "login"))

    @app.route("/signup", methods=["GET", "POST"])
    def signup():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            if not (2 <= len(username) <= 30) or len(password) < 8:
                flash("아이디는 2~30자, 비밀번호는 8자 이상이어야 해요")
                return render_template("auth.html", mode="signup"), 400
            try:
                with conn() as c:
                    cur = c.execute(
                        "INSERT INTO users(username, pw_hash) VALUES (?, ?)", (username, generate_password_hash(password))
                    )
            except Exception:
                flash("이미 있는 아이디예요")
                return render_template("auth.html", mode="signup"), 400
            start_session(cur.lastrowid, username)
            return redirect(url_for("boards"))
        return render_template("auth.html", mode="signup")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            row = conn().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
            if row is None or not check_password_hash(row["pw_hash"], request.form.get("password", "")):
                flash("아이디 또는 비밀번호가 틀렸어요")
                return render_template("auth.html", mode="login"), 401
            start_session(row["id"], row["username"])
            return redirect(url_for("boards"))
        return render_template("auth.html", mode="login")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/boards", methods=["GET", "POST"])
    @login_required
    def boards():
        if request.method == "POST":
            title = request.form.get("title", "").strip()[:100] or "회의"
            chat = request.form.get("chat", "")
            if not chat.strip():
                flash("대화 내용을 붙여넣어 주세요")
                return redirect(url_for("boards"))
            if len(chat) > MAX_CHAT_CHARS:
                flash(f"대화가 너무 길어요. {MAX_CHAT_CHARS:,}자 이하로 나눠서 붙여넣어 주세요")
                return redirect(url_for("boards"))
            if not parse_chat(chat):
                flash("대화 형식을 알아볼 수 없어요. '이름: 메시지' 또는 카카오톡 내보내기 형식으로 붙여넣어 주세요")
                return redirect(url_for("boards"))
            day = today()
            result = extract_todos(chat, day, llm)
            discarded = sum(result.discarded.values())
            with conn() as c:
                cur = c.execute(
                    "INSERT INTO boards(user_id, title, chat, meeting_date, used_fallback, fallback_reason, discarded)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (session["user_id"], title, chat, day.isoformat(), int(result.used_fallback), result.fallback_reason, discarded),
                )
                board_id = cur.lastrowid
                c.executemany(
                    "INSERT INTO todos(board_id, task, assignee, due, evidence, source) VALUES (?, ?, ?, ?, ?, ?)",
                    [
                        (board_id, t.task, t.assignee, t.due.isoformat() if t.due else None, t.evidence, t.source)
                        for t in result.todos
                    ],
                )
                db.add_stats(
                    c,
                    llm_calls=result.llm_calls,
                    llm_failures=result.llm_failures,
                    discarded=discarded,
                    fallbacks=int(result.used_fallback),
                )
                if result.errors:
                    db.set_note(c, "last_llm_error", result.errors[-1])
            return redirect(url_for("board", board_id=board_id))

        rows = conn().execute(
            "SELECT b.*, (SELECT COUNT(*) FROM todos t WHERE t.board_id = b.id AND t.done = 0) AS open_count"
            " FROM boards b WHERE b.user_id = ? ORDER BY b.id DESC",
            (session["user_id"],),
        ).fetchall()
        return render_template("boards.html", boards=rows)

    @app.get("/boards/<int:board_id>")
    @login_required
    def board(board_id: int):
        row = own_board(board_id)
        todos = [db.row_to_todo(r) for r in conn().execute("SELECT * FROM todos WHERE board_id = ?", (board_id,))]
        day = today()
        items = [(t, urgency(t.due, day)) for t in sort_todos(todos, day)]
        return render_template(
            "board.html",
            board=row,
            items=items,
            labels=URGENCY_LABEL,
            fallback_msg=FALLBACK_LABEL.get(row["fallback_reason"]) if row["used_fallback"] else None,
        )

    @app.post("/boards/<int:board_id>/todos/<int:todo_id>/toggle")
    @login_required
    def toggle(board_id: int, todo_id: int):
        own_board(board_id)
        with conn() as c:
            cur = c.execute("UPDATE todos SET done = 1 - done WHERE id = ? AND board_id = ?", (todo_id, board_id))
        if cur.rowcount == 0:
            abort(404)
        return redirect(url_for("board", board_id=board_id))

    @app.get("/ops")
    @login_required
    def ops():
        return render_template(
            "ops.html",
            stats=db.get_stats(conn()),
            health=health_payload(),
            model=llm.model,
            last_error=db.get_note(conn(), "last_llm_error"),
        )

    @app.get("/ops.json")
    @login_required
    def ops_json():
        return jsonify({**db.get_stats(conn()), "last_llm_error": db.get_note(conn(), "last_llm_error")})

    def health_payload() -> dict:
        try:
            schema = db.schema_version(conn())
            db_status = "ok"
        except Exception:
            schema, db_status = None, "error"
        return {
            "status": "ok" if db_status == "ok" else "error",
            "db": db_status,
            "llm": "enabled" if llm.enabled else "disabled",
            "schema": schema,
            "version": app.config["APP_VERSION"],
        }

    @app.get("/health")
    def health():
        payload = health_payload()
        return jsonify(payload), (200 if payload["status"] == "ok" else 503)

    return app
