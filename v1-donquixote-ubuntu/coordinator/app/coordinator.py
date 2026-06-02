"""Credentialing Coordinator — the parallel PSV fan-out (Phase 2 spike).

Walks a file RECEIVED -> INTAKE -> PSV, fans out one isolated worker per
credential CONCURRENTLY, writes each result to the bus audit, records the
parallelization metric, and advances to SCREENING only once every task returns.

The headline number: sequential-equivalent time (sum of per-task durations) vs.
parallel actual time (wall-clock of the task group). That ratio is the
weeks->hours compression the whole project is built to demonstrate.
(Spec: ../agents/orchestrator.md, ../BUILD-PLAN.md §7.)
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any, Optional

import httpx

from .agents.compliance import run_compliance
from .agents.intake import run_intake
from .agents.privileging import run_privileging
from .agents.screening import run_screening
from .busclient import BusClient
from .psv_worker import verify_one

# Cap on concurrent issuing-body queries. High enough that a typical file
# (8-15 credentials) runs fully parallel; bounded so a pathological N can't
# exhaust connections. None = unbounded.
DEFAULT_MAX_CONCURRENCY = 20

# Best-effort committee notification (the gate is the UI; the coordinator fires
# the alert at the moment a file becomes board-ready). Both optional.
CP_NTFY_URL = os.environ.get("CP_NTFY_URL")            # e.g. http://ntfy/dulcinea-cp
CP_NTFY_TOKEN = os.environ.get("CP_NTFY_TOKEN")        # bearer token if ntfy enforces auth
CP_GATE_URL = os.environ.get("CP_GATE_PUBLIC_URL", "http://localhost:8122")


async def _notify_board(provider: str, file_id: str, recommendation: str, banner: Optional[str]) -> None:
    if not CP_NTFY_URL:
        return
    lines = [f"Provider {provider} ready for committee review", f"Recommendation: {recommendation}"]
    if banner:
        lines.append(banner)
    lines.append(f"{CP_GATE_URL}/files/{file_id}")
    headers = {"Title": "C&P Board Review", "Tags": "stethoscope"}
    if CP_NTFY_TOKEN:
        headers["Authorization"] = f"Bearer {CP_NTFY_TOKEN}"
    try:
        async with httpx.AsyncClient(timeout=5.0) as c:
            await c.post(CP_NTFY_URL, content="\n".join(lines).encode("utf-8"), headers=headers)
    except Exception:
        pass  # notifications never block or fail the pipeline


async def run_psv_fanout(
    checklist: list[dict[str, Any]],
    max_concurrency: Optional[int] = DEFAULT_MAX_CONCURRENCY,
) -> tuple[list[dict], list[float], float]:
    """Verify every credential concurrently. Returns (results, durations, wall_s)."""
    sem = asyncio.Semaphore(max_concurrency) if max_concurrency else None

    async def worker(cred: dict[str, Any]) -> dict[str, Any]:
        # Each worker is handed ONE credential — data isolation by construction.
        if sem is None:
            return await verify_one(cred)
        async with sem:
            return await verify_one(cred)

    started = time.monotonic()
    results = await asyncio.gather(*(worker(c) for c in checklist))
    wall = time.monotonic() - started

    durations = [r.pop("_elapsed") for r in results]
    return results, durations, wall


def _summarize(results: list[dict]) -> dict[str, int]:
    counts = {"VERIFIED": 0, "DISCREPANCY": 0, "UNREACHABLE": 0}
    for r in results:
        counts[r["result"]] = counts.get(r["result"], 0) + 1
    return counts


async def run_credentialing(
    bus: BusClient,
    provider: str,
    checklist: list[dict[str, Any]],
    requested_privileges: list[str],
    max_concurrency: Optional[int] = DEFAULT_MAX_CONCURRENCY,
) -> dict[str, Any]:
    """Drive one file from RECEIVED through the PSV fan-out to SCREENING."""
    file = await bus.create_file(provider, requested_privileges)
    fid = file["id"]

    # Intake is stubbed in the spike — the checklist arrives ready-made.
    await bus.transition(
        fid, "INTAKE", "cp-coordinator",
        reason="intake (stub checklist)",
        payload={"checklist_size": len(checklist)},
    )
    await bus.transition(
        fid, "PSV", "cp-coordinator", reason=f"fan out {len(checklist)} PSV tasks"
    )

    # The fan-out.
    results, durations, wall = await run_psv_fanout(checklist, max_concurrency)

    # Write each verification to the append-only audit, with provenance.
    for r in results:
        await bus.append_audit(fid, "cp-psv-worker", "psv_result", payload=r)

    seq_equiv = sum(durations)
    metrics = {
        "credentials": len(checklist),
        "parallel_actual_s": round(wall, 3),
        "sequential_equiv_s": round(seq_equiv, 3),
        "speedup_x": round(seq_equiv / wall, 2) if wall else None,
        "slowest_task_s": round(max(durations), 3) if durations else 0,
    }
    outcomes = _summarize(results)

    # Advance only after every task returned. Metrics ride in the audit trail.
    await bus.transition(
        fid, "SCREENING", "cp-coordinator",
        reason="PSV complete — all credentials returned",
        payload={"psv_metrics": metrics, "outcomes": outcomes},
    )

    return {"file_id": fid, "metrics": metrics, "outcomes": outcomes, "results": results}


def _banner(hard_stops: list[str], red_flags: list[str]) -> Optional[str]:
    if hard_stops:
        return "HARD STOP — " + ", ".join(hard_stops) + " (committee decision required)"
    if red_flags:
        return "RED FLAG — " + ", ".join(red_flags) + " (committee review)"
    return None


def recommend(screening: dict[str, Any], privilege: dict[str, Any]) -> tuple[str, Optional[str]]:
    """The file's recommendation TO the board (the committee still decides)."""
    hard = screening.get("hard_stops", [])
    flags = screening.get("red_flags", [])
    overall = privilege.get("overall_recommendation")
    banner = _banner(hard, flags)
    if hard:
        return "DENY_ON_SCREENING", banner
    if overall == "INSUFFICIENT_RECORD":
        return "DEFER", banner
    if overall == "DEFER_FPPE_PLAN":
        return "DEFER_FPPE_PLAN", banner
    if flags:
        return "READY_WITH_RED_FLAGS", banner
    return "READY_FOR_BOARD", None


async def run_case(
    bus: BusClient,
    case: dict[str, Any],
    max_concurrency: Optional[int] = DEFAULT_MAX_CONCURRENCY,
) -> dict[str, Any]:
    """Full pipeline: intake -> PSV -> screening -> privileging -> compliance.

    Stops at FILE_COMPLETE with the packet assembled (the HITL committee gate is
    Phase 5). Each specialist receives only its data-allowlisted slice.
    """
    provider = case["provider"]
    application = case["application"]
    credentials = case["credentials"]
    sources = case.get("screening_sources", {})
    requested = application.get("requested_privileges", [])

    file = await bus.create_file(provider, requested)
    fid = file["id"]

    # --- INTAKE (sees application + documents only) ------------------------
    intake = run_intake(application, credentials, case.get("intake"))
    await bus.transition(
        fid, "INTAKE", "cp-coordinator", reason="intake",
        payload={"checklist_size": intake["checklist_size"]},
    )
    await bus.append_audit(fid, "cp-intake", "intake_result", payload=intake)
    if intake["blocked"]:
        await bus.transition(
            fid, "BLOCKED", "cp-coordinator",
            reason="required credential(s) missing at intake",
            payload={"missing_required": intake["missing_required"]},
        )
        return {"file_id": fid, "status": "BLOCKED",
                "recommendation": "BLOCKED_AT_INTAKE",
                "intake": intake, "privilege_overall": "BLOCKED"}

    # --- PSV fan-out -------------------------------------------------------
    await bus.transition(fid, "PSV", "cp-coordinator", reason=f"fan out {len(credentials)} PSV tasks")
    results, durations, wall = await run_psv_fanout(credentials, max_concurrency)
    for r in results:
        await bus.append_audit(fid, "cp-psv-worker", "psv_result", payload=r)
    psv_metrics = {
        "credentials": len(credentials),
        "parallel_actual_s": round(wall, 3),
        "sequential_equiv_s": round(sum(durations), 3),
        "speedup_x": round(sum(durations) / wall, 2) if wall else None,
    }
    outcomes = _summarize(results)
    await bus.transition(fid, "SCREENING", "cp-coordinator",
                         reason="PSV complete", payload={"psv_metrics": psv_metrics, "outcomes": outcomes})

    # --- SCREENING (sees provider identity + screening sources only) -------
    screening = run_screening({"provider": provider}, sources)
    await bus.append_audit(fid, "cp-screening", "screening_result", payload=screening)
    await bus.transition(fid, "PRIVILEGING", "cp-coordinator", reason="screening complete",
                         payload={"hard_stops": screening["hard_stops"], "red_flags": screening["red_flags"]})

    # --- PRIVILEGING (verified creds + screening summary + criteria) -------
    screening_summary = {"hard_stops": screening["hard_stops"], "red_flags": screening["red_flags"]}
    privilege = run_privileging(results, screening_summary, requested)
    for d in privilege["per_privilege"]:
        await bus.append_audit(fid, "cp-privileging", "privilege_determination", payload=d)

    # --- recommendation + FILE_COMPLETE ------------------------------------
    recommendation, banner = recommend(screening, privilege)
    await bus.transition(
        fid, "FILE_COMPLETE", "cp-coordinator", reason="committee packet assembled",
        payload={"recommendation": recommendation, "red_flag_banner": banner},
    )

    # --- COMPLIANCE (process metadata) — runs throughout, finalized here ----
    compliance = run_compliance({"psv_results": results, "screening": screening, "privilege": privilege})
    await bus.append_audit(fid, "cp-compliance", "compliance_check", payload=compliance)

    # --- hand to the committee (HITL gate) ---------------------------------
    # Every non-blocked file goes to the board — even a hard-stop file (the
    # committee decides; the recommendation just makes the flag impossible to miss).
    await bus.transition(fid, "BOARD_REVIEW", "cp-coordinator", reason="committee packet ready")
    await _notify_board(provider, fid, recommendation, banner)

    return {
        "file_id": fid,
        "status": "BOARD_REVIEW",
        "recommendation": recommendation,
        "red_flag_banner": banner,
        "intake": intake,
        "psv_outcomes": outcomes,
        "psv_metrics": psv_metrics,
        "screening": {"hard_stops": screening["hard_stops"], "red_flags": screening["red_flags"]},
        "privilege_overall": privilege["overall_recommendation"],
        "privilege_analysis": privilege["per_privilege"],
        "compliance": compliance,
    }
