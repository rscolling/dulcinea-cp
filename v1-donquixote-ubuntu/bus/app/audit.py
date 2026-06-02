"""Append-only audit writer.

Every state transition and every specialist result is one ordered row per file.
`seq` is per-file monotonic and allocated inside the caller's transaction so the
ordering is gap-free and race-free even under the parallel PSV fan-out.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Optional


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def next_seq(conn: sqlite3.Connection, file_id: str) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(seq), 0) AS m FROM audit_entries WHERE file_id = ?",
        (file_id,),
    ).fetchone()
    return int(row["m"]) + 1


def append(
    conn: sqlite3.Connection,
    *,
    file_id: str,
    actor: str,
    event_type: str,
    from_state: Optional[str] = None,
    to_state: Optional[str] = None,
    payload: Optional[dict[str, Any]] = None,
    references_seq: Optional[int] = None,
) -> int:
    """Insert one audit row within the caller's transaction. Returns the seq."""
    seq = next_seq(conn, file_id)
    conn.execute(
        """
        INSERT INTO audit_entries
            (file_id, seq, ts, actor, event_type, from_state, to_state, payload, references_seq)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            file_id,
            seq,
            _now(),
            actor,
            event_type,
            from_state,
            to_state,
            json.dumps(payload or {}),
            references_seq,
        ),
    )
    return seq


def list_for_file(conn: sqlite3.Connection, file_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM audit_entries WHERE file_id = ? ORDER BY seq ASC",
        (file_id,),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        out.append(
            {
                "file_id": r["file_id"],
                "seq": r["seq"],
                "ts": r["ts"],
                "actor": r["actor"],
                "event_type": r["event_type"],
                "from_state": r["from_state"],
                "to_state": r["to_state"],
                "payload": json.loads(r["payload"]),
                "references_seq": r["references_seq"],
            }
        )
    return out
