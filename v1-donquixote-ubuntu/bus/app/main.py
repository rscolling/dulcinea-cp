"""cp-bus — the credentialing-file lifecycle service (FastAPI + SQLite).

The spine of V1. Owns the file's state and the append-only audit trail. Two
invariants are enforced here, not left to callers:

  1. HITL gate — a file can only leave BOARD_REVIEW to a decision recorded by the
     committee (actor='committee') with decided_by + reasoning. No agent can grant.
  2. Auto-close — once a decision is recorded, the file auto-advances to CLOSED;
     it is never left stuck in a decided-but-open state.

See ../BUILD-PLAN.md §5.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from . import audit
from .db import get_conn, init_db
from .models import (
    AUTO_CLOSE_FROM,
    AuditAppendRequest,
    AuditEventType,
    CreateFileRequest,
    FileStatus,
    TERMINAL_DECISIONS,
    TransitionRequest,
    VALID_TRANSITIONS,
    can_transition,
)

app = FastAPI(title="cp-bus", version="0.1.0")

# Idempotent (CREATE IF NOT EXISTS); runs under uvicorn and TestClient alike.
init_db()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _err(status: int, error: str, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": error, "detail": detail})


def _row_to_file(r) -> dict:
    return {
        "id": r["id"],
        "provider": r["provider"],
        "status": r["status"],
        "requested_privileges": json.loads(r["requested_privileges"]),
        "recommendation": r["recommendation"],
        "red_flag_banner": r["red_flag_banner"],
        "received_on": r["received_on"],
        "file_complete_on": r["file_complete_on"],
        "updated_at": r["updated_at"],
    }


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "cp-bus"}


@app.post("/files")
def create_file(req: CreateFileRequest):
    file_id = str(uuid.uuid4())
    now = _now()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO files (id, provider, status, requested_privileges, received_on, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                file_id,
                req.provider,
                FileStatus.RECEIVED.value,
                json.dumps(req.requested_privileges),
                now,
                now,
            ),
        )
        audit.append(
            conn,
            file_id=file_id,
            actor=req.actor,
            event_type=AuditEventType.FILE_CREATED.value,
            to_state=FileStatus.RECEIVED.value,
            payload={
                "provider": req.provider,
                "requested_privileges": req.requested_privileges,
            },
        )
        row = conn.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
    return _row_to_file(row)


@app.get("/files")
def list_files():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM files ORDER BY received_on DESC").fetchall()
    return [_row_to_file(r) for r in rows]


@app.get("/files/{file_id}")
def get_file(file_id: str):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
    if row is None:
        return _err(404, "not_found", f"no file {file_id}")
    return _row_to_file(row)


@app.post("/files/{file_id}/transition")
def transition(file_id: str, req: TransitionRequest):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
        if row is None:
            return _err(404, "not_found", f"no file {file_id}")

        src = FileStatus(row["status"])
        dst = req.to_state

        # 1. Server-enforced transition graph — no out-of-order jumps.
        if not can_transition(src, dst):
            allowed = sorted(s.value for s in VALID_TRANSITIONS.get(src, set()))
            return _err(
                409,
                "illegal_transition",
                f"{src.value} -> {dst.value} not allowed; valid: {allowed or 'none (terminal)'}",
            )

        # 2. HITL gate — ANY exit from BOARD_REVIEW is a committee action (grant,
        #    deny, defer-FPPE, or DEFER-to-rework). It requires a recorded committee
        #    identity + reasoning. An agent can never move a file out of board review.
        from_board = src == FileStatus.BOARD_REVIEW
        if from_board:
            if req.actor != "committee":
                return _err(
                    403,
                    "committee_required",
                    f"leaving BOARD_REVIEW requires actor='committee'; got '{req.actor}'. "
                    "The privileging decision is the committee's, not the model's.",
                )
            missing = [k for k in ("decided_by", "reasoning") if not req.payload.get(k)]
            if missing:
                return _err(
                    422,
                    "decision_incomplete",
                    f"committee decision must record {missing}",
                )

        now = _now()
        is_decision = dst in TERMINAL_DECISIONS
        is_complete = dst == FileStatus.FILE_COMPLETE

        conn.execute(
            """
            UPDATE files
               SET status = ?,
                   updated_at = ?,
                   recommendation = COALESCE(?, recommendation),
                   red_flag_banner = COALESCE(?, red_flag_banner),
                   file_complete_on = CASE WHEN ? THEN ? ELSE file_complete_on END
             WHERE id = ?
            """,
            (
                dst.value,
                now,
                req.payload.get("recommendation"),
                req.payload.get("red_flag_banner"),
                1 if is_complete else 0,
                now,
                file_id,
            ),
        )

        # A committee action (any board exit) is a committee_decision — or an
        # override when the committee disagrees with the system recommendation.
        if from_board:
            event_type = (
                AuditEventType.OVERRIDE.value
                if req.payload.get("override")
                else AuditEventType.COMMITTEE_DECISION.value
            )
        else:
            event_type = AuditEventType.TRANSITION.value

        audit.append(
            conn,
            file_id=file_id,
            actor=req.actor,
            event_type=event_type,
            from_state=src.value,
            to_state=dst.value,
            payload={**req.payload, **({"reason": req.reason} if req.reason else {})},
        )

        # 3. Auto-close — a decided file is never left open.
        if dst in AUTO_CLOSE_FROM and can_transition(dst, FileStatus.CLOSED):
            conn.execute(
                "UPDATE files SET status = ?, updated_at = ? WHERE id = ?",
                (FileStatus.CLOSED.value, now, file_id),
            )
            audit.append(
                conn,
                file_id=file_id,
                actor="cp-bus",
                event_type=AuditEventType.TRANSITION.value,
                from_state=dst.value,
                to_state=FileStatus.CLOSED.value,
                payload={"reason": "auto-close after recorded decision"},
            )

        row = conn.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
    return _row_to_file(row)


@app.post("/files/{file_id}/audit")
def append_audit(file_id: str, req: AuditAppendRequest):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
        if row is None:
            return _err(404, "not_found", f"no file {file_id}")
        seq = audit.append(
            conn,
            file_id=file_id,
            actor=req.actor,
            event_type=req.event_type.value,
            payload=req.payload,
            references_seq=req.references_seq,
        )
    return {"file_id": file_id, "seq": seq}


@app.get("/files/{file_id}/audit")
def get_audit(file_id: str):
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM files WHERE id = ?", (file_id,)).fetchone()
        if row is None:
            return _err(404, "not_found", f"no file {file_id}")
        entries = audit.list_for_file(conn, file_id)
    return {"file_id": file_id, "count": len(entries), "entries": entries}


@app.get("/files/{file_id}/packet")
def get_packet(file_id: str):
    """Reconstruct the committee packet's raw materials from the audit trail.

    Full priority-ordered assembly is the orchestrator's job (later phase); the
    bus exposes the source-of-truth grouping so the packet is always traceable
    back to recorded events.
    """
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
        if row is None:
            return _err(404, "not_found", f"no file {file_id}")
        entries = audit.list_for_file(conn, file_id)

    by_type: dict[str, list] = {}
    for e in entries:
        by_type.setdefault(e["event_type"], []).append(e)

    return {
        "file": _row_to_file(row),
        "red_flag_banner": row["red_flag_banner"],
        "recommendation": row["recommendation"],
        "verified_credentials": by_type.get(AuditEventType.PSV_RESULT.value, []),
        "screening_results": by_type.get(AuditEventType.SCREENING_RESULT.value, []),
        "privilege_analysis": by_type.get(
            AuditEventType.PRIVILEGE_DETERMINATION.value, []
        ),
        "compliance": by_type.get(AuditEventType.COMPLIANCE_CHECK.value, []),
        "committee_decision": by_type.get(AuditEventType.COMMITTEE_DECISION.value, [])
        + by_type.get(AuditEventType.OVERRIDE.value, []),
        "audit_entry_count": len(entries),
    }
