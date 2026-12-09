"""Data access: the only file that knows tickets live in a SQLite database."""

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    requester   TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    priority    TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open',
    created_at  TEXT NOT NULL,
    ai_priority TEXT,
    ai_category TEXT,
    ai_summary  TEXT,
    ai_model    TEXT
)
"""


class TicketRepository:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._query(SCHEMA)

    def _query(self, sql: str, params: tuple = ()) -> list[dict]:
        # closing() releases the file; "with conn" commits, or rolls back on error.
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            with conn:
                return [dict(row) for row in conn.execute(sql, params).fetchall()]

    def list(self, status: str | None = None) -> list[dict]:
        if status is None:
            return self._query("SELECT * FROM tickets ORDER BY id")
        # The "?" placeholder keeps user input out of the SQL text (no injection).
        return self._query("SELECT * FROM tickets WHERE status = ? ORDER BY id", (status,))

    def get(self, ticket_id: int) -> dict | None:
        rows = self._query("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
        return rows[0] if rows else None

    def add(
        self,
        title: str,
        requester: str,
        priority: str,
        created_at: datetime,
        status: str = "open",
        description: str = "",
    ) -> dict:
        sql = """INSERT INTO tickets (title, requester, description, priority, status, created_at)
                 VALUES (?, ?, ?, ?, ?, ?) RETURNING *"""
        params = (title, requester, description, priority, status, created_at.isoformat())
        return self._query(sql, params)[0]

    def set_status(self, ticket_id: int, status: str) -> dict | None:
        rows = self._query("UPDATE tickets SET status = ? WHERE id = ? RETURNING *", (status, ticket_id))
        return rows[0] if rows else None

    def set_suggestion(self, ticket_id: int, priority: str, category: str, summary: str, model: str) -> dict:
        sql = """UPDATE tickets SET ai_priority = ?, ai_category = ?, ai_summary = ?, ai_model = ?
                 WHERE id = ? RETURNING *"""
        return self._query(sql, (priority, category, summary, model, ticket_id))[0]

    def count(self) -> int:
        return self._query("SELECT COUNT(*) AS n FROM tickets")[0]["n"]

    def clear(self) -> None:
        self._query("DELETE FROM tickets")
        self._query("DELETE FROM sqlite_sequence WHERE name = 'tickets'")  # ids restart at 1
