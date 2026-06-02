"""HITL gate end-to-end test — the Phase 5 gate.

Bus mounted in-process (ASGI). Drives a case to BOARD_REVIEW via the coordinator,
then exercises the committee gate:
  - GRANT  -> file auto-closes to CLOSED; a committee_decision is on the trail
  - an agent CANNOT move a file out of BOARD_REVIEW (bus rejects)
  - OVERRIDE -> logged as an `override` event
  - DEFER  -> file returns to PSV (rework), not closed
  - a decision with no reasoning is refused before it reaches the bus

Run:  python -m gate.tests.gate_test   (from v1-donquixote-ubuntu/)
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile

try:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
except Exception:
    pass

os.environ["CP_BUS_DB"] = os.path.join(tempfile.mkdtemp(), "gate.sqlite")

import httpx  # noqa: E402

from bus.app.main import app as bus_app  # noqa: E402
from coordinator.app.busclient import BusClient as CoordBus, BusError as CoordBusError  # noqa: E402
from coordinator.app.coordinator import run_case  # noqa: E402
from gate.app.busclient import BusClient as GateBus  # noqa: E402
from gate.app.decide import DecisionError, submit_decision  # noqa: E402
from gate.app.render import render_packet  # noqa: E402
from synthetic.personas import build_personas  # noqa: E402


def _ok(label: str) -> None:
    print(f"  ok  {label}")


def _case(persona_name: str) -> dict:
    p = next(x for x in build_personas() if x["persona"] == persona_name)
    return {"provider": p["provider_id"], "application": p["application"],
            "credentials": p["credentials"], "screening_sources": p["screening_sources"],
            "intake": p["intake"]}


async def _audit_types(client: httpx.AsyncClient, fid: str) -> list[str]:
    a = (await client.get(f"/files/{fid}/audit")).json()
    return [e["event_type"] for e in a["entries"]]


async def main() -> None:
    transport = httpx.ASGITransport(app=bus_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://bus") as client:
        coord = CoordBus(client)
        gate = GateBus(client)

        # --- GRANT -> auto-close --------------------------------------------
        out = await run_case(coord, _case("clean"))
        fid = out["file_id"]
        assert out["status"] == "BOARD_REVIEW", out["status"]
        # The packet renders without error and shows a decision form.
        assert "Committee decision" in render_packet(await gate.get_packet(fid))
        res = await submit_decision(gate, fid, "GRANT", "Dr. Quesada",
                                    "All credentials verified; privileges supported.")
        assert res["status"] == "CLOSED", f"expected auto-close, got {res['status']}"
        types = await _audit_types(client, fid)
        assert "committee_decision" in types and types[-1] == "transition"
        _ok("GRANT recorded by committee -> file auto-closed to CLOSED")

        # --- an agent cannot decide ----------------------------------------
        out2 = await run_case(coord, _case("npdb_report"))
        fid2 = out2["file_id"]
        try:
            await coord.transition(fid2, "APPROVED", "cp-coordinator", reason="sneak", payload={})
            raise AssertionError("agent was allowed to grant!")
        except CoordBusError as e:
            assert "committee_required" in str(e) or "403" in str(e)
        _ok("agent blocked from leaving BOARD_REVIEW (committee_required)")

        # --- OVERRIDE logged ------------------------------------------------
        # Committee DENIES despite a READY-with-flags recommendation = override.
        res2 = await submit_decision(gate, fid2, "DENY", "Dr. Quesada",
                                     "NPDB pattern unacceptable for this role.", override=True)
        assert res2["status"] == "CLOSED"
        assert "override" in await _audit_types(client, fid2)
        _ok("committee OVERRIDE logged as an override event")

        # --- DEFER -> rework (back to PSV, not closed) ----------------------
        out3 = await run_case(coord, _case("expired_license_discrepancy"))
        fid3 = out3["file_id"]
        res3 = await submit_decision(gate, fid3, "DEFER", "Dr. Quesada",
                                     "Resolve the lapsed GI certification, then resubmit.")
        assert res3["status"] == "PSV", f"DEFER should return to PSV, got {res3['status']}"
        assert "committee_decision" in await _audit_types(client, fid3)
        _ok("DEFER returned file to PSV for rework (not closed)")

        # --- reasoning required --------------------------------------------
        out4 = await run_case(coord, _case("privilege_gap_fppe"))
        try:
            await submit_decision(gate, out4["file_id"], "GRANT_WITH_FPPE", "Dr. Q", "")
            raise AssertionError("decision without reasoning accepted!")
        except DecisionError:
            pass
        _ok("decision without reasoning refused before the bus")

    print("\nHITL gate passed — committee authority enforced, decisions audited, rework loop works.")


if __name__ == "__main__":
    asyncio.run(main())
