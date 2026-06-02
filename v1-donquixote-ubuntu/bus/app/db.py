"""SQLite persistence for the credentialing-file bus.

Two tables: `files` (current state) and `audit_entries` (append-only history).
Append-only is enforced at the storage layer with triggers that raise on any
UPDATE or DELETE of an audit row — not just by convention in the app code. A
surveyor must be able to trust that the trail was never rewritten.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from typing import Iterator

DB_PATH = os.environ.get("CP_BUS_DB", "cp_bus.sqlite")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    id                   TEXT PRIMARY KEY,
    provider             TEXT NOT NULL,
    status               TEXT NOT NULL,
    requested_privileges TEXT NOT NULL DEFAULT '[]',   -- json array
    recommendation       TEXT,
    red_flag_banner      TEXT,
    received_on          TEXT NOT NULL,
    file_complete_on     TEXT,
    updated_at           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_entries (
    file_id        TEXT NOT NULL,
    seq            INTEGER NOT NULL,
    ts             TEXT NOT NULL,
    actor          TEXT NOT NULL,
    event_type     TEXT NOT NULL,
    from_state     TEXT,
    to_state       TEXT,
    payload        TEXT NOT NULL DEFAULT '{}',          -- json
    references_seq INTEGER,
    PRIMARY KEY (file_id, seq),
    FOREIGN KEY (file_id) REFERENCES files (id)
);

CREATE INDEX IF NOT EXISTS idx_audit_file ON audit_entries (file_id, seq);

-- Append-only integrity: the audit trail can be inserted to and read, never
-- mutated or deleted. Corrections are new rows that reference the prior seq.
CREATE TRIGGER IF NOT EXISTS audit_no_update
BEFORE UPDATE ON audit_entries
BEGIN
    SELECT RAISE(ABORT, 'audit_entries is append-only: UPDATE is forbidden');
END;

CREATE TRIGGER IF NOT EXISTS audit_no_delete
BEFORE DELETE ON audit_entries
BEGIN
    SELECT RAISE(ABORT, 'audit_entries is append-only: DELETE is forbidden');
END;
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(_SCHEMA)
        conn.commit()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """One connection per operation; commits on clean exit, rolls back on error."""
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
