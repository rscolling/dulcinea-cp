"""Credentialing-file state machine + request/response models.

The state machine is the spine of V1: transitions are server-enforced here so an
agent can never advance a file out of order, and the privileging decision can
never bypass the human committee gate. Mirrors the Don Quixote message-bus
pattern (VALID_TRANSITIONS), re-derived natively so this repo stands alone.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class FileStatus(str, Enum):
    """Lifecycle states of a provider credentialing file."""

    RECEIVED = "RECEIVED"
    INTAKE = "INTAKE"
    PSV = "PSV"  # parallel primary-source verification fan-out
    SCREENING = "SCREENING"
    PRIVILEGING = "PRIVILEGING"
    FILE_COMPLETE = "FILE_COMPLETE"
    BOARD_REVIEW = "BOARD_REVIEW"  # HITL gate — committee decision required
    APPROVED = "APPROVED"
    DENIED = "DENIED"
    DEFERRED_FPPE = "DEFERRED_FPPE"
    CLOSED = "CLOSED"
    BLOCKED = "BLOCKED"  # intake gap / UNABLE_TO_SCREEN — holds without advancing


# Server-enforced transition graph. A transition not listed here is rejected.
# Reference: ../../DESIGN.md and ../BUILD-PLAN.md §5.
VALID_TRANSITIONS: dict[FileStatus, set[FileStatus]] = {
    FileStatus.RECEIVED: {FileStatus.INTAKE},
    FileStatus.INTAKE: {FileStatus.PSV, FileStatus.BLOCKED},
    FileStatus.PSV: {FileStatus.SCREENING},
    FileStatus.SCREENING: {FileStatus.PRIVILEGING, FileStatus.BLOCKED},
    FileStatus.PRIVILEGING: {FileStatus.FILE_COMPLETE},
    FileStatus.FILE_COMPLETE: {FileStatus.BOARD_REVIEW},
    FileStatus.BOARD_REVIEW: {
        FileStatus.APPROVED,
        FileStatus.DENIED,
        FileStatus.DEFERRED_FPPE,
        # Committee DEFER = return for rework (resolve a discrepancy, re-verify an
        # unreachable credential). The file goes back to PSV with the reason recorded.
        FileStatus.PSV,
    },
    FileStatus.APPROVED: {FileStatus.CLOSED},
    FileStatus.DENIED: {FileStatus.CLOSED},
    FileStatus.DEFERRED_FPPE: {FileStatus.CLOSED},
    # A blocked file resumes at the step that blocked it once the gap is resolved.
    FileStatus.BLOCKED: {FileStatus.INTAKE, FileStatus.SCREENING},
    FileStatus.CLOSED: set(),
}

# The privileging decision — the only transitions that require a recorded human
# (committee) actor. This is the HITL guarantee enforced at the bus layer: no
# file leaves BOARD_REVIEW without a committee identity + reasoning on record.
TERMINAL_DECISIONS: set[FileStatus] = {
    FileStatus.APPROVED,
    FileStatus.DENIED,
    FileStatus.DEFERRED_FPPE,
}

# After a terminal decision is recorded, the file auto-advances to CLOSED — it is
# never left stuck in a decided-but-open state (the auto-close invariant).
AUTO_CLOSE_FROM: set[FileStatus] = set(TERMINAL_DECISIONS)


def can_transition(src: FileStatus, dst: FileStatus) -> bool:
    return dst in VALID_TRANSITIONS.get(src, set())


# --- Audit event vocabulary -------------------------------------------------

class AuditEventType(str, Enum):
    FILE_CREATED = "file_created"
    TRANSITION = "transition"
    INTAKE_RESULT = "intake_result"
    PSV_RESULT = "psv_result"
    SCREENING_RESULT = "screening_result"
    PRIVILEGE_DETERMINATION = "privilege_determination"
    COMPLIANCE_CHECK = "compliance_check"
    COMMITTEE_DECISION = "committee_decision"
    OVERRIDE = "override"
    CORRECTION = "correction"


# --- API models -------------------------------------------------------------

class CreateFileRequest(BaseModel):
    provider: str = Field(..., description="Synthetic provider id — never real PII")
    requested_privileges: list[str] = Field(default_factory=list)
    actor: str = Field(default="system")


class TransitionRequest(BaseModel):
    to_state: FileStatus
    actor: str = Field(..., description="Agent name, or 'committee' for the HITL gate")
    reason: Optional[str] = None
    # For committee decisions: must carry decided_by + reasoning (HITL enforcement).
    payload: dict[str, Any] = Field(default_factory=dict)


class AuditAppendRequest(BaseModel):
    """Append a non-transition event (PSV result, screening result, etc.)."""

    actor: str
    event_type: AuditEventType
    payload: dict[str, Any] = Field(default_factory=dict)
    references_seq: Optional[int] = Field(
        default=None,
        description="Seq of the entry this corrects; corrections are new rows, never edits",
    )


class FileView(BaseModel):
    id: str
    provider: str
    status: FileStatus
    requested_privileges: list[str]
    recommendation: Optional[str] = None
    red_flag_banner: Optional[str] = None
    received_on: str
    file_complete_on: Optional[str] = None
    updated_at: str


class AuditEntryView(BaseModel):
    file_id: str
    seq: int
    ts: str
    actor: str
    event_type: str
    from_state: Optional[str] = None
    to_state: Optional[str] = None
    payload: dict[str, Any]
    references_seq: Optional[int] = None
