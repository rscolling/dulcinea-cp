"""Application Intake agent (deterministic V1).

Builds the credential checklist and flags missing-required items / work-history
gaps. Never marks anything verified (that's PSV). If a required credential is
missing the data needed to verify it, the file is BLOCKED.

Data allowlist: the application + uploaded documents (credentials) + declared
intake gaps. Nothing else. (Spec: ../../agents/application-intake.md.)
Claude reasoning over varied document formats is the documented drop-in.
"""

from __future__ import annotations

from typing import Any


def run_intake(
    application: dict[str, Any],
    credentials: list[dict[str, Any]],
    intake_gaps: dict[str, Any] | None = None,
) -> dict[str, Any]:
    intake_gaps = intake_gaps or {}
    missing_required = list(intake_gaps.get("missing_required", []))
    work_history_gaps = list(intake_gaps.get("work_history_gaps", []))

    # The checklist is the credentials carried into the file, all UNVERIFIED.
    checklist = [
        {"type": c["type"], "claimed_value": c["claimed_value"],
         "issuing_body": c["issuing_body"], "verification_status": "UNVERIFIED"}
        for c in credentials
    ]

    return {
        "checklist_size": len(checklist),
        "missing_required": missing_required,
        "work_history_gaps": work_history_gaps,
        "blocked": bool(missing_required),
        "ready_for_psv": "BLOCKED" if missing_required else "YES",
    }
