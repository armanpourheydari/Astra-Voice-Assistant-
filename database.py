from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator


class Database:
    def __init__(self, db_path: str = "data/assistant.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_database()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_database(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    event_time TEXT NOT NULL,
                    event_type TEXT DEFAULT 'reminder',
                    reminder_minutes INTEGER DEFAULT 15,
                    is_alarm INTEGER DEFAULT 0,
                    notified INTEGER DEFAULT 0,
                    repeat_type TEXT DEFAULT 'none',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS chat_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS usage_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    command TEXT NOT NULL,
                    command_type TEXT,
                    execution_time REAL,
                    success INTEGER,
                    timestamp TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS user_habits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    command TEXT NOT NULL,
                    hour INTEGER,
                    day_of_week INTEGER,
                    frequency INTEGER DEFAULT 1,
                    last_used TEXT
                );

                CREATE TABLE IF NOT EXISTS learned_commands (
                    phrase TEXT PRIMARY KEY,
                    action TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    def add_event(
        self,
        title: str,
        event_time: str,
        event_type: str = "reminder",
        reminder_minutes: int = 15,
        is_alarm: bool = False,
        repeat_type: str = "none",
    ) -> int:
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO events (title, event_time, event_type, reminder_minutes, is_alarm, repeat_type)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (title, event_time, event_type, reminder_minutes, int(is_alarm), repeat_type),
            )
            return int(cursor.lastrowid)

    def get_events(self, date: str | None = None, check_upcoming: bool = True) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if date:
                rows = conn.execute(
                    """
                    SELECT * FROM events
                    WHERE DATE(event_time) = DATE(?) AND notified = 0
                    ORDER BY event_time
                    """,
                    (date,),
                ).fetchall()
            elif check_upcoming:
                rows = conn.execute(
                    """
                    SELECT * FROM events
                    WHERE datetime(event_time) >= datetime('now', 'localtime') AND notified = 0
                    ORDER BY event_time
                    """
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM events ORDER BY event_time").fetchall()
            return [dict(row) for row in rows]

    def get_due_events(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM events
                WHERE datetime(event_time, printf('-%d minutes', reminder_minutes)) <= datetime('now', 'localtime')
                  AND notified = 0
                ORDER BY event_time
                """
            ).fetchall()
            return [dict(row) for row in rows]

    def mark_event_notified(self, event_id: int) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE events SET notified = 1 WHERE id = ?", (event_id,))

    def delete_event(self, event_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM events WHERE id = ?", (event_id,))

    def add_chat_message(self, session_id: str, role: str, content: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO chat_history (session_id, role, content) VALUES (?, ?, ?)",
                (session_id, role, content),
            )

    def get_chat_history(self, session_id: str, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT role, content, timestamp FROM chat_history
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id, limit),
            ).fetchall()
            return list(reversed([dict(row) for row in rows]))

    def log_command(self, command: str, command_type: str, execution_time: float, success: bool) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO usage_stats (command, command_type, execution_time, success)
                VALUES (?, ?, ?, ?)
                """,
                (command, command_type, execution_time, int(success)),
            )
        now = datetime.now()
        self.log_habit(command, now.hour, now.weekday())

    def get_command_stats(self) -> dict[str, dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT command_type, COUNT(*) AS count, AVG(execution_time) AS avg_time,
                       SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) AS success_count
                FROM usage_stats
                GROUP BY command_type
                ORDER BY count DESC
                """
            ).fetchall()
            return {
                row["command_type"] or "unknown": {
                    "count": row["count"],
                    "avg_time": row["avg_time"] or 0,
                    "success_count": row["success_count"] or 0,
                }
                for row in rows
            }

    def clear_command_stats(self) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM usage_stats")

    def log_habit(self, command: str, hour: int, day_of_week: int) -> None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id FROM user_habits WHERE command = ? AND hour = ? AND day_of_week = ?",
                (command, hour, day_of_week),
            ).fetchone()
            if row:
                conn.execute(
                    "UPDATE user_habits SET frequency = frequency + 1, last_used = CURRENT_TIMESTAMP WHERE id = ?",
                    (row["id"],),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO user_habits (command, hour, day_of_week, frequency, last_used)
                    VALUES (?, ?, ?, 1, CURRENT_TIMESTAMP)
                    """,
                    (command, hour, day_of_week),
                )

    def get_suggestions(self) -> list[dict[str, Any]]:
        now = datetime.now()
        lower_hour = max(0, now.hour - 1)
        upper_hour = min(23, now.hour + 1)
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT command, frequency, hour
                FROM user_habits
                WHERE day_of_week = ? AND frequency > 2 AND hour BETWEEN ? AND ?
                ORDER BY frequency DESC
                LIMIT 4
                """,
                (now.weekday(), lower_hour, upper_hour),
            ).fetchall()
            return [dict(row) for row in rows]

    def learn_command(self, phrase: str, action: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO learned_commands (phrase, action) VALUES (?, ?)",
                (phrase.strip().lower(), action.strip()),
            )

    def get_learned_command(self, phrase: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT action FROM learned_commands WHERE phrase = ?",
                (phrase.strip().lower(),),
            ).fetchone()
            return str(row["action"]) if row else None

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            if not row:
                return default
            try:
                return json.loads(row["value"])
            except json.JSONDecodeError:
                return row["value"]

    def set_setting(self, key: str, value: Any) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, json.dumps(value, ensure_ascii=False)),
            )
