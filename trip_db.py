"""
SQLite persistence layer for AI Travel Planner.
Stores trips and conversation messages on disk (trips.db) so chats are not
constrained by Flask's ~4 KB browser cookie limit and persist across sessions.
"""

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Optional

DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trips.db")


@contextmanager
def _get_connection(db_path: str = DEFAULT_DB_PATH):
    """Open a SQLite connection with foreign keys enabled and always close it on exit."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def init_db(db_path: str = DEFAULT_DB_PATH) -> None:
    """Create the trips and messages tables if they do not already exist."""
    with _get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS trips (
                id          TEXT PRIMARY KEY,
                title       TEXT NOT NULL,
                destination TEXT,
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                trip_id         TEXT NOT NULL,
                role            TEXT NOT NULL,
                content         TEXT NOT NULL,
                weather_summary TEXT,
                created_at      TEXT NOT NULL,
                FOREIGN KEY (trip_id) REFERENCES trips(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_trip_id ON messages(trip_id, id)"
        )


def upsert_trip(
    trip_id: str,
    title: Optional[str] = None,
    destination: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH,
) -> None:
    """Create a trip row or update its title/destination and updated_at timestamp."""
    now = _utc_now_iso()
    with _get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id, title, destination FROM trips WHERE id = ?",
            (trip_id,),
        ).fetchone()

        if existing is None:
            conn.execute(
                """
                INSERT INTO trips (id, title, destination, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (trip_id, title or "New Trip", destination, now, now),
            )
        else:
            new_title = title if title else existing["title"]
            new_dest = destination if destination else existing["destination"]
            conn.execute(
                """
                UPDATE trips
                SET title = ?, destination = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_title, new_dest, now, trip_id),
            )


def add_message(
    trip_id: str,
    role: str,
    content: str,
    weather_summary: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH,
) -> None:
    """Append a user or assistant message to a saved trip."""
    now = _utc_now_iso()
    with _get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO messages (trip_id, role, content, weather_summary, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (trip_id, role, content, weather_summary, now),
        )
        conn.execute(
            "UPDATE trips SET updated_at = ? WHERE id = ?",
            (now, trip_id),
        )


def get_trip(trip_id: str, db_path: str = DEFAULT_DB_PATH) -> Optional[dict]:
    """Return metadata for a single trip, or None if not found."""
    with _get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, title, destination, created_at, updated_at FROM trips WHERE id = ?",
            (trip_id,),
        ).fetchone()
    return dict(row) if row else None


def get_trip_messages(trip_id: str, db_path: str = DEFAULT_DB_PATH) -> list[dict]:
    """Return all messages for a trip in chronological order."""
    with _get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT role, content, weather_summary, created_at
            FROM messages
            WHERE trip_id = ?
            ORDER BY id ASC
            """,
            (trip_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def list_trips(limit: int = 25, db_path: str = DEFAULT_DB_PATH) -> list[dict]:
    """Return recent trips that contain at least one message, newest first."""
    with _get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT t.id, t.title, t.destination, t.created_at, t.updated_at,
                   COUNT(m.id) AS message_count
            FROM trips t
            INNER JOIN messages m ON m.trip_id = t.id
            GROUP BY t.id
            ORDER BY t.updated_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def delete_trip(trip_id: str, db_path: str = DEFAULT_DB_PATH) -> bool:
    """Delete a trip and its messages. Returns True if a row was deleted."""
    with _get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM trips WHERE id = ?", (trip_id,))
        return cursor.rowcount > 0
