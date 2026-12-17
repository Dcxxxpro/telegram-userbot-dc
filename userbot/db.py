"""Local SQLite storage only. No Redis/Mongo/external database, ever."""
from __future__ import annotations

import sqlite3
import threading
import time


class Database:
    def __init__(self, path: str = "userbot.db"):
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        with self._lock, self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS afk (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    reason TEXT NOT NULL,
                    since INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS pm_approved (
                    user_id INTEGER PRIMARY KEY
                );
                CREATE TABLE IF NOT EXISTS pm_warns (
                    user_id INTEGER PRIMARY KEY,
                    warns INTEGER NOT NULL DEFAULT 0,
                    last_warn INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS error_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint TEXT NOT NULL,
                    command TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    count INTEGER NOT NULL DEFAULT 1,
                    last_seen INTEGER NOT NULL
                );
                """
            )

    # --- AFK ---------------------------------------------------------------
    def set_afk(self, reason: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO afk (id, reason, since) VALUES (1, ?, ?)",
                (reason, int(time.time())),
            )

    def clear_afk(self) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM afk WHERE id = 1")
            return cur.rowcount > 0

    def get_afk(self) -> tuple[str, int] | None:
        with self._lock:
            row = self._conn.execute("SELECT reason, since FROM afk WHERE id = 1").fetchone()
        return (row[0], row[1]) if row else None

    # --- PM permit ----------------------------------------------------------
    def is_approved(self, user_id: int) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM pm_approved WHERE user_id = ?", (user_id,)
            ).fetchone()
        return row is not None

    def approve(self, user_id: int) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO pm_approved (user_id) VALUES (?)", (user_id,)
            )
            self._conn.execute("DELETE FROM pm_warns WHERE user_id = ?", (user_id,))

    def disapprove(self, user_id: int) -> None:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM pm_approved WHERE user_id = ?", (user_id,))

    def add_warn(self, user_id: int) -> int:
        """Increment warn count, but at most once per 30 seconds per user."""
        now = int(time.time())
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT warns, last_warn FROM pm_warns WHERE user_id = ?", (user_id,)
            ).fetchone()
            if row and now - row[1] < 30:
                return int(row[0])
            warns = (int(row[0]) + 1) if row else 1
            self._conn.execute(
                "INSERT OR REPLACE INTO pm_warns (user_id, warns, last_warn) VALUES (?, ?, ?)",
                (user_id, warns, now),
            )
            return warns

    # --- Sanitized error log (no message contents, no secrets) -------------
    def record_error(self, fingerprint: str, command: str, summary: str) -> int:
        """Store/merge an error by fingerprint. Returns total count."""
        now = int(time.time())
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT id, count FROM error_log WHERE fingerprint = ?",
                (fingerprint,),
            ).fetchone()
            if row:
                count = int(row[1]) + 1
                self._conn.execute(
                    "UPDATE error_log SET count = ?, last_seen = ?, summary = ? WHERE id = ?",
                    (count, now, summary, row[0]),
                )
                return count
            self._conn.execute(
                "INSERT INTO error_log (fingerprint, command, summary, count, last_seen) "
                "VALUES (?, ?, ?, 1, ?)",
                (fingerprint, command, summary, now),
            )
            # Keep only the newest 100 distinct errors.
            self._conn.execute(
                "DELETE FROM error_log WHERE id NOT IN "
                "(SELECT id FROM error_log ORDER BY last_seen DESC LIMIT 100)"
            )
            return 1

    def recent_errors(self, limit: int = 10) -> list[tuple]:
        with self._lock:
            return self._conn.execute(
                "SELECT fingerprint, command, summary, count, last_seen "
                "FROM error_log ORDER BY last_seen DESC LIMIT ?",
                (limit,),
            ).fetchall()
