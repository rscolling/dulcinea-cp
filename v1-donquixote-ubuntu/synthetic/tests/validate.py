"""Validate the synthetic personas against their own manifests.

Two kinds of check:
  1. Internal consistency — screening sources agree with the manifest's expected
     hard-stops / red-flags; JSON round-trips; required structure present.
  2. Live PSV — each persona's credential checklist is run through the REAL
     coordinator fan-out (coordinator.app), and the actual VERIFIED/DISCREPANCY/
     UNREACHABLE counts must equal the manifest's expected_psv. This proves the
     synthetic data drives the production verification path, not just a fixture.

Run:  python -m synthetic.tests.validate   (from v1-donquixote-ubuntu/)
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import Counter

# Personas carry unicode (em dash, arrows); don't let a legacy console codepage
# crash the test. Harmless on UTF-8 platforms (the server).
try:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
except Exception:
    pass

from coordinator.app.coordinator import run_psv_fanout
from synthetic.personas import build_personas


def _ok(label: str) -> None:
    print(f"  ok  {label}")


def _check_consistency(p: dict) -> None:
    pid = p["provider_id"]
    # JSON round-trips (no non-serializable values snuck in).
    json.loads(json.dumps(p))

    m = p["manifest"]
    scr = p["screening_sources"]
    hard = m["expected_screening"]["hard_stops"]
    flags = m["expected_screening"]["red_flags"]

    # OIG exclusion <-> declared hard-stop.
    excluded = scr["oig_leie"].get("excluded", False)
    assert excluded == ("oig_exclusion" in hard), f"{pid}: OIG exclusion/manifest mismatch"

    # NPDB report <-> declared red-flag.
    has_npdb = scr["npdb"].get("report") is not None
    assert has_npdb == ("npdb_report" in flags), f"{pid}: NPDB report/manifest mismatch"

    # Blocked persona must actually declare an intake gap.
    if m["expected_intake"] == "BLOCKED":
        assert p["intake"]["missing_required"], f"{pid}: BLOCKED but no missing_required"

    # Every credential carries an issuing body (routing target for PSV).
    for c in p["credentials"]:
        assert c.get("issuing_body"), f"{pid}: credential without issuing_body"


async def _check_psv(p: dict) -> None:
    pid = p["provider_id"]
    results, _, _ = await run_psv_fanout(p["credentials"], max_concurrency=20)
    counts = Counter(r["result"] for r in results)
    actual = {k: counts.get(k, 0) for k in ("VERIFIED", "DISCREPANCY", "UNREACHABLE")}
    assert actual == p["manifest"]["expected_psv"], (
        f"{pid}: PSV {actual} != manifest {p['manifest']['expected_psv']}")


async def main() -> None:
    personas = build_personas()
    ids = [p["provider_id"] for p in personas]
    assert len(ids) == len(set(ids)), "duplicate provider_id"
    _ok(f"{len(personas)} personas, unique ids: {[p['persona'] for p in personas]}")

    for p in personas:
        _check_consistency(p)
    _ok("internal consistency: screening<->manifest, intake gaps, routing targets")

    # Run all personas' fan-outs concurrently for speed.
    await asyncio.gather(*(_check_psv(p) for p in personas))
    _ok("live PSV fan-out outcomes match manifest for every persona")

    # Coverage summary.
    archetypes = {p["persona"]: p["manifest"]["planted_issues"] for p in personas}
    print("\nGround-truth coverage:")
    for name, issues in archetypes.items():
        tag = issues[0] if issues else "no planted issue (clean baseline)"
        print(f"  - {name}: {tag}")
    print("\nSynthetic data validated.")


if __name__ == "__main__":
    asyncio.run(main())
