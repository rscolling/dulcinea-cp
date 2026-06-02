"""Sanctions & Red-Flag Screening agent (deterministic V1).

Classifying an active OIG exclusion as a HARD_STOP is a *rule*, not a judgment
call — so screening is deterministic here, and that is the architecturally
correct realization of the deterministic-vs-LLM split. Reports findings AND
clean results explicitly; never down-classifies a hard-stop; never treats an
unreachable mandatory source as clean.

Data allowlist: provider identity + the screening sources only. No credentials,
no privileges. (Spec: ../../agents/sanctions-screening.md.)
"""

from __future__ import annotations

from typing import Any

# Severity vocabulary (../../agents/sanctions-screening.md): HARD_STOP buries
# nothing; RED_FLAG_REVIEW the committee weighs; ADVISORY is minor/resolved.


def run_screening(provider_identity: dict[str, Any], sources: dict[str, Any]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    hard_stops: list[str] = []
    red_flags: list[str] = []
    advisory: list[str] = []
    blocking: list[str] = []

    # NPDB — mandatory query. Unreachable is UNABLE_TO_SCREEN (blocking), never clean.
    npdb = sources.get("npdb", {})
    if not npdb.get("reachable", True):
        results["npdb"] = "UNABLE_TO_SCREEN"
        blocking.append("npdb")
    elif npdb.get("report"):
        results["npdb"] = {"report": npdb["report"]}
        red_flags.append("npdb_report")
    else:
        results["npdb"] = "NO_REPORT"

    # OIG/LEIE exclusion — an active exclusion is a HARD_STOP.
    oig = sources.get("oig_leie", {})
    if not oig.get("reachable", True):
        results["oig_exclusion"] = "UNABLE_TO_SCREEN"
        blocking.append("oig_leie")
    elif oig.get("excluded"):
        results["oig_exclusion"] = {"excluded": True, **oig.get("details", {})}
        hard_stops.append("oig_exclusion")
    else:
        results["oig_exclusion"] = "NONE"

    # State license actions — revocation is a HARD_STOP; lesser actions are review.
    state_actions = sources.get("state_actions", []) or []
    results["state_license_actions"] = state_actions or "NONE"
    for a in state_actions:
        kind = str(a.get("action", "")).lower()
        if "revoc" in kind or "surrender" in kind:
            hard_stops.append("state_license_revocation")
        else:
            red_flags.append("state_license_action")

    # Malpractice history — claims/settlements are red flags for the committee.
    malpractice = sources.get("malpractice", []) or []
    results["malpractice_history"] = malpractice or "NONE"
    if malpractice:
        red_flags.append("malpractice")

    return {
        "screening_results": results,
        "hard_stops": hard_stops,
        "red_flags": red_flags,
        "advisory": advisory,
        "screening_complete": "BLOCKED" if blocking else "YES",
        "blocking": blocking,
    }
