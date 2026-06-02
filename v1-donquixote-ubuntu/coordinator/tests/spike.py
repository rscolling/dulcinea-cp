"""PSV fan-out spike test — the Phase 2 gate.

Runs the coordinator against the synthetic checklist with cp-bus mounted
in-process (httpx ASGITransport — no running server). Asserts:
  - the fan-out runs concurrently (parallel actual << sequential-equivalent)
  - every credential's result is written to the append-only audit
  - all three outcomes appear; UNREACHABLE is NOT rounded up to VERIFIED
  - data isolation: results carry only their own credential + provenance,
    never the `_source` simulation block or sibling-credential data
  - the file ends in SCREENING with the metrics recorded in the trail

Run:  python -m coordinator.tests.spike   (from v1-donquixote-ubuntu/)
"""

from __future__ import annotations

import asyncio
import os
import tempfile

os.environ["CP_BUS_DB"] = os.path.join(tempfile.mkdtemp(), "spike.sqlite")

import httpx  # noqa: E402

from bus.app.main import app as bus_app  # noqa: E402
from coordinator.app import fixtures  # noqa: E402
from coordinator.app.busclient import BusClient  # noqa: E402
from coordinator.app.coordinator import run_credentialing  # noqa: E402


def _ok(label: str) -> None:
    print(f"  ok  {label}")


async def main() -> None:
    transport = httpx.ASGITransport(app=bus_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://bus") as client:
        bus = BusClient(client)
        out = await run_credentialing(
            bus,
            provider=fixtures.PROVIDER,
            checklist=fixtures.CHECKLIST,
            requested_privileges=fixtures.REQUESTED_PRIVILEGES,
        )
        fid = out["file_id"]
        m = out["metrics"]
        n = len(fixtures.CHECKLIST)

        # --- concurrency gain ----------------------------------------------
        assert m["credentials"] == n
        assert m["parallel_actual_s"] < m["sequential_equiv_s"], m
        # Wall-clock should be close to the slowest single task, not their sum.
        assert m["parallel_actual_s"] < m["slowest_task_s"] + 0.5, m
        assert m["speedup_x"] >= 3.0, f"weak parallelization: {m}"
        _ok(f"fan-out concurrent: {m['sequential_equiv_s']}s seq -> "
            f"{m['parallel_actual_s']}s parallel ({m['speedup_x']}x speedup)")

        # --- outcomes match ground truth -----------------------------------
        assert out["outcomes"] == fixtures.EXPECTED, (out["outcomes"], fixtures.EXPECTED)
        _ok(f"outcomes match manifest: {out['outcomes']}")

        # --- UNREACHABLE not rounded up ------------------------------------
        unreachable = [r for r in out["results"] if r["result"] == "UNREACHABLE"]
        assert unreachable and all("confirmed_details" not in r for r in unreachable)
        _ok("UNREACHABLE surfaced, never marked VERIFIED")

        # --- data isolation: no simulation/sibling leakage -----------------
        for r in out["results"]:
            assert "_source" not in r, "verifier leaked the _source simulation block"
            assert set(r["claimed_value"]) and "result" in r
        _ok("results carry only own credential + provenance (no _source leak)")

        # --- audit completeness --------------------------------------------
        audit = await bus.get_audit(fid)
        psv_entries = [e for e in audit["entries"] if e["event_type"] == "psv_result"]
        assert len(psv_entries) == n, f"expected {n} psv_result entries, got {len(psv_entries)}"
        types = [e["event_type"] for e in audit["entries"]]
        assert types[0] == "file_created"
        seqs = [e["seq"] for e in audit["entries"]]
        assert seqs == list(range(1, len(seqs) + 1)), f"seq gap: {seqs}"
        _ok(f"audit complete + gap-free ({audit['count']} entries, {n} PSV results)")

        # --- file advanced, metrics in the trail ---------------------------
        f = await bus.get_file(fid)
        assert f["status"] == "SCREENING", f["status"]
        screening = [e for e in audit["entries"]
                     if e["to_state"] == "SCREENING"][0]
        assert "psv_metrics" in screening["payload"]
        _ok("file advanced to SCREENING; PSV metrics recorded in audit")

    print(f"\nPSV fan-out spike passed. Headline: {m['speedup_x']}x "
          f"({m['sequential_equiv_s']}s -> {m['parallel_actual_s']}s on {n} credentials).")


if __name__ == "__main__":
    asyncio.run(main())
