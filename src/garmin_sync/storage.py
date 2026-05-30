"""SQLite storage for Garmin daily data."""

from __future__ import annotations

import json
import sqlite3

from garmin_sync.config import DB_PATH


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = _get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS daily_data (
            date TEXT PRIMARY KEY,
            data_json TEXT NOT NULL,
            synced_at TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.commit()
    conn.close()


def save(date_str: str, data: dict) -> None:
    init_db()
    conn = _get_conn()
    conn.execute(
        """INSERT OR REPLACE INTO daily_data (date, data_json, synced_at)
           VALUES (?, ?, datetime('now'))""",
        (date_str, json.dumps(data)),
    )
    conn.commit()
    conn.close()


def load(date_str: str) -> dict | None:
    init_db()
    conn = _get_conn()
    row = conn.execute(
        "SELECT data_json FROM daily_data WHERE date = ?", (date_str,)
    ).fetchone()
    conn.close()
    return json.loads(row["data_json"]) if row else None


def load_range(start: str, end: str) -> list[dict]:
    init_db()
    conn = _get_conn()
    rows = conn.execute(
        "SELECT data_json FROM daily_data WHERE date BETWEEN ? AND ? ORDER BY date",
        (start, end),
    ).fetchall()
    conn.close()
    return [json.loads(r["data_json"]) for r in rows]


def date_range() -> dict:
    """Return earliest/latest stored date and the total day count."""
    init_db()
    conn = _get_conn()
    row = conn.execute(
        "SELECT MIN(date) AS min_date, MAX(date) AS max_date, COUNT(*) AS total_days "
        "FROM daily_data"
    ).fetchone()
    conn.close()
    return {
        "earliest_date": row["min_date"],
        "latest_date": row["max_date"],
        "total_days": row["total_days"],
    }
