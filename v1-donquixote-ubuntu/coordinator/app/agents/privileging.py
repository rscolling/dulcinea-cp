"""Privileging Analyst (deterministic V1; Opus is the documented drop-in).

The genuine judgment step: match VERIFIED credentials + facility criteria to the
requested privileges. Builds ONLY on verified foundations — a DISCREPANCY or
UNREACHABLE credential cannot support a privilege. Respects screening hard-stops
(no privilege analysis overrides a hard-stop). Recommends; never grants.

Per requested privilege the determination is:
  SUPPORTED   — every required credential is present and VERIFIED
  INSUFFICIENT — a required credential exists in the file but is NOT verified
                 (DISCREPANCY / UNREACHABLE) — supportive record is contradicted
                 or unconfirmed
  DEFER_FPPE  — a required credential type is entirely ABSENT (a new/expanded
                privilege with no supporting training) -> focused evaluation

Data allowlist: PSV results (verified + their failures, to reason about gaps),
a screening summary (hard_stops/red_flags only — not raw sources), the requested
privileges, and the facility criteria. (Spec: ../../agents/privileging-analyst.md.)
"""

from __future__ import annotations

from typing import Any

from .criteria import FACILITY_CRITERIA, requirement_matches


def _support_for(requirement: dict[str, Any], psv_results: list[dict[str, Any]]) -> str:
    """SUPPORTED | UNVERIFIED | ABSENT for a single criterion requirement."""
    typed = [
        r for r in psv_results
        if r["credential_type"] == requirement["type"]
        and requirement_matches(requirement.get("match"), r.get("claimed_value", {}))
    ]
    if not typed:
        return "ABSENT"
    if any(r["result"] == "VERIFIED" for r in typed):
        return "SUPPORTED"
    return "UNVERIFIED"  # type is present but DISCREPANCY/UNREACHABLE


def _determine(privilege: str, psv_results: list[dict[str, Any]]) -> dict[str, Any]:
    criteria = FACILITY_CRITERIA.get(privilege)
    if criteria is None:
        # Never invent a criterion — an uncovered privilege is a committee gap.
        return {"requested_privilege": privilege, "determination": "INSUFFICIENT",
                "gaps": "no facility criterion on file for this privilege",
                "supporting_credentials": []}

    supports, missing = [], []
    has_unverified = has_absent = False
    for req in criteria:
        s = _support_for(req, psv_results)
        if s == "SUPPORTED":
            supports.append(req["type"])
        elif s == "UNVERIFIED":
            has_unverified = True
            missing.append(f"{req['type']}: present but not primary-source verified")
        else:
            has_absent = True
            missing.append(f"{req['type']}: no verified credential on file")

    if has_unverified:
        determination = "INSUFFICIENT"
    elif has_absent:
        determination = "DEFER_FPPE"
    else:
        determination = "SUPPORTED"

    out = {"requested_privilege": privilege, "determination": determination,
           "supporting_credentials": supports}
    if missing:
        out["gaps"] = missing
    if determination == "DEFER_FPPE":
        out["fppe_scope"] = f"focused evaluation for {privilege} (no verified prior training)"
    return out


def run_privileging(
    psv_results: list[dict[str, Any]],
    screening_summary: dict[str, Any],
    requested_privileges: list[str],
    _criteria: Any = None,  # criteria are module-level; arg kept for signature parity
) -> dict[str, Any]:
    hard_stop = bool(screening_summary.get("hard_stops"))
    per_privilege = [_determine(p, psv_results) for p in requested_privileges]

    if hard_stop:
        overall = "DEFER_TO_COMMITTEE"
    elif any(d["determination"] == "INSUFFICIENT" for d in per_privilege):
        overall = "INSUFFICIENT_RECORD"
    elif any(d["determination"] == "DEFER_FPPE" for d in per_privilege):
        overall = "DEFER_FPPE_PLAN"
    else:
        overall = "READY_FOR_BOARD"

    return {
        "per_privilege": per_privilege,
        "overall_recommendation": overall,
        "screening_hard_stop_present": hard_stop,
    }
