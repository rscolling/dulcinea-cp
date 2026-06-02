"""Full-pipeline test — the Phase 4 gate.

Drives all 7 synthetic personas through the complete pipeline (intake -> PSV ->
screening -> privileging -> compliance) with cp-bus mounted in-process, and
asserts every machine-checkable manifest field:
  - intake BLOCKED vs proceed
  - PSV outcome counts
  - screening hard_stops / red_flags
  - privileging overall_recommendation
  - the file's to-board recommendation
plus targeted compliance checks (clean is survey-ready; unreachable is not).

Run:  python -m coordinator.tests.pipeline   (from v1-donquixote-ubuntu/)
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

os.environ["CP_BUS_DB"] = os.path.join(tempfile.mkdtemp(), "pipeline.sqlite")

import httpx  # noqa: E402

from bus.app.main import app as bus_app  # noqa: E402
from coordinator.app.busclient import BusClient  # noqa: E402
from coordinator.app.coordinator import run_case  # noqa: E402
from synthetic.personas import build_personas  # noqa: E402


def _case(p: dict) -> dict:
    return {
        "provider": p["provider_id"],
        "application": p["application"],
        "credentials": p["credentials"],
        "screening_sources": p["screening_sources"],
        "intake": p["intake"],
    }


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


async def main() -> None:
    transport = httpx.ASGITransport(app=bus_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://bus") as client:
        bus = BusClient(client)
        results: dict[str, dict] = {}

        for p in build_personas():
            pid = p["provider_id"]
            m = p["manifest"]
            out = await run_case(bus, _case(p))
            results[p["persona"]] = out

            if m["expected_intake"] == "BLOCKED":
                _assert(out["status"] == "BLOCKED", f"{pid}: expected BLOCKED, got {out['status']}")
                _assert(out["recommendation"] == m["expected_recommendation"],
                        f"{pid}: rec {out['recommendation']} != {m['expected_recommendation']}")
                print(f"  ok  {p['persona']:<28} BLOCKED at intake")
                continue

            _assert(out["psv_outcomes"] == m["expected_psv"],
                    f"{pid}: psv {out['psv_outcomes']} != {m['expected_psv']}")
            _assert(sorted(out["screening"]["hard_stops"]) == sorted(m["expected_screening"]["hard_stops"]),
                    f"{pid}: hard_stops {out['screening']['hard_stops']} != {m['expected_screening']['hard_stops']}")
            _assert(sorted(out["screening"]["red_flags"]) == sorted(m["expected_screening"]["red_flags"]),
                    f"{pid}: red_flags {out['screening']['red_flags']} != {m['expected_screening']['red_flags']}")
            _assert(out["privilege_overall"] == m["expected_privilege"],
                    f"{pid}: privilege {out['privilege_overall']} != {m['expected_privilege']}")
            _assert(out["recommendation"] == m["expected_recommendation"],
                    f"{pid}: rec {out['recommendation']} != {m['expected_recommendation']}")
            print(f"  ok  {p['persona']:<28} {out['recommendation']:<20} "
                  f"(priv={out['privilege_overall']}, hard={out['screening']['hard_stops']}, "
                  f"flags={out['screening']['red_flags']})")

        # Targeted compliance checks.
        _assert(results["clean"]["compliance"]["survey_ready"] is True, "clean should be survey-ready")
        _assert(results["unreachable_board"]["compliance"]["survey_ready"] is False,
                "unreachable should NOT be survey-ready (coverage gap)")
        _assert(results["unreachable_board"]["compliance"]["verification_coverage_pct"] < 100.0,
                "unreachable coverage should be < 100%")
        print("  ok  compliance: clean survey-ready; unreachable flagged (coverage "
              f"{results['unreachable_board']['compliance']['verification_coverage_pct']}%)")

    print("\nFull pipeline passed for all 7 personas — manifest expectations are now machine-validated.")


if __name__ == "__main__":
    asyncio.run(main())
