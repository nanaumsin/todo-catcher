"""SQLite storage. The file lives in DATA_DIR (a Docker volume in production)."""
from __future__ import annotations

import sqlite3
from datetime import date

from app.dates import Todo

SCHEMA_VERSION = 2  # 2: notes table (last LLM error)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    pw_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS boards (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    chat TEXT NOT NULL,
    meeting_date TEXT NOT NULL,
    used_fallback INTEGER NOT NULL DEFAULT 0,
    fallback_reason TEXT,
    discarded INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS todos (
    id INTEGER PRIMARY KEY,
    board_id INTEGER NOT NULL REFERENCES boards(id),
    task TEXT NOT NULL,
    assignee TEXT,
    due TEXT,
    evidence TEXT NOT NULL,
    source TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS stats (
    key TEXT PRIMARY KEY,
    value INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS notes (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""

STAT_KEYS = ("llm_calls", "llm_failures", "discarded", "fallbacks")


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init(path: str) -> None:
    with connect(path) as conn:
        conn.executescript(SCHEMA)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        for key in STAT_KEYS:
            conn.execute("INSERT OR IGNORE INTO stats(key, value) VALUES (?, 0)", (key,))


def schema_version(conn) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def add_stats(conn, **deltas: int) -> None:
    for key, delta in deltas.items():
        conn.execute("UPDATE stats SET value = value + ? WHERE key = ?", (delta, key))


def set_note(conn, key: str, value: str | None) -> None:
    conn.execute("INSERT INTO notes(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))


def get_note(conn, key: str) -> str | None:
    row = conn.execute("SELECT value FROM notes WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def get_stats(conn) -> dict:
    stats = {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM stats")}
    stats["boards"] = conn.execute("SELECT COUNT(*) FROM boards").fetchone()[0]
    stats["todos"] = conn.execute("SELECT COUNT(*) FROM todos").fetchone()[0]
    return {k: stats.get(k, 0) for k in (*STAT_KEYS, "boards", "todos")}


def row_to_todo(row) -> Todo:
    return Todo(
        id=row["id"],
        task=row["task"],
        assignee=row["assignee"],
        due=date.fromisoformat(row["due"]) if row["due"] else None,
        evidence=row["evidence"],
        source=row["source"],
        done=bool(row["done"]),
    )
