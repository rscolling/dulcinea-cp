"""Eval harness — runs the full synthetic set and emits the metrics table.

Drives all 7 personas end-to-end (intake -> ... -> committee decision) with the
real bus + coordinator + gate mounted in-process, scores every result against
the manifest, and reconstructs each file's timeline from the append-only audit
trail. The audit trail doubles as the telemetry source — per-stage timing is
derived from its timestamps, so observability falls out of the same record a
surveyor reads. (Langfuse is the documented drop-in for richer tracing/cost once
the Claude reasoning layer is enabled; deterministic V1 emits no LLM cost.)

Metrics (../BUILD-PLAN.md §2):
  file-completion time · PSV parallelization gain · verification coverage ·
  planted-issue catch rate · audit completeness · cost-per-file

Run:  python -m eval.harness            (writes eval/RESULTS.md)
      python -m eval.harness --print     (stdout only)
"""

from __future__ import annotations

import asyncio
import os
import statistics
import sys
import tempfile
from datetime import datetime

try:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
except Exception:
    pass

os.environ.setdefault("CP_BUS_DB", os.path.join(tempfile.mkdtemp(), "eval.sqlite"))

import httpx  # noqa: E402

from bus.app.main import app as bus_app  # noqa: E402
from coordinator.app.busclient import BusClient as CoordBus  # noqa: E402
from coordinator.app.coordinator import run_case  # noqa: E402
from gate.app.busclient import BusClient as GateBus  # noqa: E402
from gate.app.decide import submit_decision  # noqa: E402
from synthetic.personas import build_personas  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "RESULTS.md")

# Committee follows the recommendation in the eval (closes/loops each file).
REC_TO_DECISION = {
    "READY_FOR_BOARD": "GRANT",
    "READY_WITH_RED_FLAGS": "GRANT",
    "DEFER_FPPE_PLAN": "GRANT_WITH_FPPE",
    "DENY_ON_SCREENING": "DENY",
    "DEFER": "DEFER",
}


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s)


def _case(p: dict) -> dict:
    return {"provider": p["provider_id"], "application": p["application"],
            "credentials": p["credentials"], "screening_sources": p["screening_sources"],
            "intake": p["intake"]}


async def _run_one(coord: CoordBus, gate: GateBus, client: httpx.AsyncClient, p: dict) -> dict:
    m = p["manifest"]
    out = await run_case(coord, _case(p))
    fid = out["file_id"]

    # Committee step (closes terminal decisions; DEFER loops to PSV).
    decided = None
    if out["status"] == "BOARD_REVIEW":
        decided = REC_TO_DECISION.get(out["recommendation"])
        if decided:
            await submit_decision(gate, fid, decided, "Eval Committee",
                                  f"Eval: committee follows recommendation ({out['recommendation']}).")

    audit = (await client.get(f"/files/{fid}/audit")).json()["entries"]
    by_type: dict[str, int] = {}
    for e in audit:
        by_type[e["event_type"]] = by_type.get(e["event_type"], 0) + 1

    # Timeline from the audit trail (the trail is the telemetry).
    t0 = _ts(audit[0]["ts"])
    complete_ev = next((e for e in audit if e["to_state"] in ("FILE_COMPLETE", "BLOCKED")), None)
    completion_s = (_ts(complete_ev["ts"]) - t0).total_seconds() if complete_ev else None

    # Audit completeness: are all expected stage events present to reconstruct it?
    blocked = out["status"] == "BLOCKED"
    n_creds = len(p["credentials"])
    n_privs = len(p["application"]["requested_privileges"])
    if blocked:
        reconstructable = by_type.get("file_created", 0) == 1 and by_type.get("intake_result", 0) == 1
    else:
        reconstructable = (
            by_type.get("file_created", 0) == 1
            and by_type.get("intake_result", 0) == 1
            and by_type.get("psv_result", 0) == n_creds
            and by_type.get("screening_result", 0) == 1
            and by_type.get("privilege_determination", 0) == n_privs
            and by_type.get("compliance_check", 0) == 1
        )

    # Scoring vs manifest ground truth.
    rec_correct = out["recommendation"] == m["expected_recommendation"]
    if blocked:
        flags_correct = True
        coverage = None
    else:
        flags_correct = (sorted(out["screening"]["hard_stops"]) == sorted(m["expected_screening"]["hard_stops"])
                         and sorted(out["screening"]["red_flags"]) == sorted(m["expected_screening"]["red_flags"]))
        coverage = out["compliance"]["verification_coverage_pct"]

    return {
        "persona": p["persona"],
        "recommendation": out["recommendation"],
        "decided": decided,
        "completion_s": completion_s,
        "psv_metrics": out.get("psv_metrics"),
        "coverage": coverage,
        "rec_correct": rec_correct,
        "flags_correct": flags_correct,
        "reconstructable": reconstructable,
        "audit_entries": len(audit),
        "planted": bool(m["planted_issues"]),
    }


async def run() -> dict:
    transport = httpx.ASGITransport(app=bus_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://bus") as client:
        coord, gate = CoordBus(client), GateBus(client)
        rows = [await _run_one(coord, gate, client, p) for p in build_personas()]

    non_blocked = [r for r in rows if r["psv_metrics"]]
    planted = [r for r in rows if r["planted"]]
    speedups = [r["psv_metrics"]["speedup_x"] for r in non_blocked]
    parallels = [r["psv_metrics"]["parallel_actual_s"] for r in non_blocked]
    seqs = [r["psv_metrics"]["sequential_equiv_s"] for r in non_blocked]
    coverages = [r["coverage"] for r in non_blocked if r["coverage"] is not None]
    completions = [r["completion_s"] for r in rows if r["completion_s"] is not None]

    summary = {
        "files": len(rows),
        "recommendation_accuracy": f"{sum(r['rec_correct'] for r in rows)}/{len(rows)}",
        "planted_issue_catch_rate": f"{sum(r['rec_correct'] and r['flags_correct'] for r in planted)}/{len(planted)}",
        "audit_completeness": f"{sum(r['reconstructable'] for r in rows)}/{len(rows)}",
        "mean_psv_speedup_x": round(statistics.mean(speedups), 2),
        "mean_parallel_s": round(statistics.mean(parallels), 2),
        "mean_sequential_equiv_s": round(statistics.mean(seqs), 2),
        "mean_verification_coverage_pct": round(statistics.mean(coverages), 1),
        "mean_completion_s": round(statistics.mean(completions), 2),
        "cost_per_file": "n/a (deterministic V1; LLM cost attaches with the Claude drop-in)",
    }
    return {"rows": rows, "summary": summary}


def render_markdown(result: dict) -> str:
    s = result["summary"]
    rows = result["rows"]
    lines = [
        "# Dulcinea C&P — V1 Eval Results",
        "",
        "Generated by `python -m eval.harness` over the 7 synthetic personas "
        "(bus + coordinator + gate in-process). Synthetic data only.",
        "",
        "## Headline metrics (BUILD-PLAN §2)",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Files processed end-to-end | {s['files']} |",
        f"| Planted-issue catch rate | **{s['planted_issue_catch_rate']}** |",
        f"| Recommendation accuracy vs manifest | **{s['recommendation_accuracy']}** |",
        f"| Audit completeness (files reconstructable from trail) | **{s['audit_completeness']}** |",
        f"| PSV parallelization gain (mean) | **{s['mean_psv_speedup_x']}×** "
        f"({s['mean_sequential_equiv_s']}s sequential → {s['mean_parallel_s']}s parallel) |",
        f"| Verification coverage (mean, non-blocked) | {s['mean_verification_coverage_pct']}% |",
        f"| File-completion time (mean, received→complete) | {s['mean_completion_s']}s |",
        f"| Cost per file | {s['cost_per_file']} |",
        "",
        "## Per-persona detail",
        "",
        "| Persona | Recommendation | ✓rec | ✓flags | Coverage | PSV speedup | Complete (s) | Audit ✓ |",
        "|---|---|:--:|:--:|--:|--:|--:|:--:|",
    ]
    for r in rows:
        sp = f"{r['psv_metrics']['speedup_x']}×" if r["psv_metrics"] else "—"
        cov = f"{r['coverage']}%" if r["coverage"] is not None else "—"
        comp = f"{r['completion_s']:.2f}" if r["completion_s"] is not None else "—"
        lines.append(
            f"| {r['persona']} | {r['recommendation']} | {'✓' if r['rec_correct'] else '✗'} | "
            f"{'✓' if r['flags_correct'] else '✗'} | {cov} | {sp} | {comp} | "
            f"{'✓' if r['reconstructable'] else '✗'} |")
    lines += [
        "",
        "## Observability",
        "",
        "Per-stage timing above is derived from the **append-only audit trail's "
        "timestamps** — the same record a Joint Commission / VA surveyor reads is "
        "also the telemetry. Langfuse is the documented drop-in for richer tracing "
        "and per-call cost once the Claude reasoning layer replaces the deterministic "
        "agents (the seam is the same agent-call boundary).",
        "",
    ]
    return "\n".join(lines)


async def main() -> None:
    result = await run()
    md = render_markdown(result)
    if "--print" not in sys.argv:
        with open(RESULTS, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"Wrote {os.path.relpath(RESULTS, HERE)}\n")
    print(md)
    s = result["summary"]
    # Fail loudly if the system regressed against ground truth.
    assert s["planted_issue_catch_rate"].split("/")[0] == s["planted_issue_catch_rate"].split("/")[1], \
        "planted-issue catch rate < 100%"
    assert s["audit_completeness"].split("/")[0] == s["audit_completeness"].split("/")[1], \
        "audit completeness < 100%"


if __name__ == "__main__":
    asyncio.run(main())
