"""SQLite connection helpers and the Phase 1 case-attempt ledger."""

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS case_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id TEXT NOT NULL,
    scenario_id TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('scam', 'legitimate', 'unsure')),
    is_correct INTEGER CHECK (is_correct IN (0, 1)),
    score INTEGER NOT NULL CHECK (score >= 0),
    clues_found INTEGER NOT NULL DEFAULT 0 CHECK (clues_found >= 0),
    clues_total INTEGER NOT NULL DEFAULT 0 CHECK (clues_total >= 0),
    created_at TEXT NOT NULL DEFAULT (STRFTIME('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_case_attempts_player
    ON case_attempts (player_id, created_at);
"""


def get_connection(database_path: str) -> sqlite3.Connection:
    """Open a SQLite connection, creating the database folder when needed."""
    Path(database_path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db(database_path: str) -> None:
    """Create the database schema if it does not exist yet."""
    connection = get_connection(database_path)
    try:
        connection.executescript(SCHEMA)
        connection.commit()
    finally:
        connection.close()


def database_is_ready(database_path: str) -> bool:
    """Return True when the expected table exists and can be queried."""
    connection = None
    try:
        connection = get_connection(database_path)
        row = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'case_attempts'"
        ).fetchone()
        return row is not None
    except sqlite3.Error:
        return False
    finally:
        if connection is not None:
            connection.close()
