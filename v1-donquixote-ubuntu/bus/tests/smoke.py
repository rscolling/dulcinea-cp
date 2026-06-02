"""cp-bus smoke test — no server needed; drives the FastAPI app in-process.

Walks a file through the full happy-path lifecycle and asserts the three
load-bearing invariants:
  1. illegal transitions are rejected (server-enforced state machine)
  2. the privileging decision requires a recorded committee actor (HITL gate)
  3. the audit trail is physically append-only (UPDATE/DELETE raise)

Run:  python -m bus.tests.smoke      (from v1-donquixote-ubuntu/)
"""

from __future__ import annotations

import os
import sqlite3
import tempfile

# Use a throwaway DB before importing the app (db.py reads CP_BUS_DB at import).
_tmp = tempfile.mkdtemp()
os.environ["CP_BUS_DB"] = os.path.join(_tmp, "smoke.sqlite")

from fastapi.testclient import TestClient  # noqa: E402

from bus.app.db import DB_PATH  # noqa: E402
from bus.app.main import app  # noqa: E402

client = TestClient(app)


def _ok(label: str) -> None:
    print(f"  ok  {label}")


def main() -> None:
    # --- create -------------------------------------------------------------
    r = client.post("/files", json={"provider": "SYNTH-001", "requested_privileges": ["EGD", "Colonoscopy"]})
    assert r.status_code == 200, r.text
    fid = r.json()["id"]
    assert r.json()["status"] == "RECEIVED"
    _ok("file created in RECEIVED")

    # --- illegal jump rejected ---------------------------------------------
    r = client.post(f"/files/{fid}/transition", json={"to_state": "APPROVED", "actor": "cp-coordinator"})
    assert r.status_code == 409, r.text
    assert r.json()["error"] == "illegal_transition"
    _ok("illegal RECEIVED->APPROVED rejected")

    # --- happy path to FILE_COMPLETE ---------------------------------------
    for nxt in ["INTAKE", "PSV", "SCREENING", "PRIVILEGING", "FILE_COMPLETE"]:
        r = client.post(f"/files/{fid}/transition", json={"to_state": nxt, "actor": "cp-coordinator"})
        assert r.status_code == 200, r.text
        assert r.json()["status"] == nxt
    assert client.get(f"/files/{fid}").json()["file_complete_on"] is not None
    _ok("walked RECEIVED -> FILE_COMPLETE; file_complete_on stamped")

    # --- record a specialist result (non-transition audit event) -----------
    r = client.post(
        f"/files/{fid}/audit",
        json={
            "actor": "cp-psv-worker",
            "event_type": "psv_result",
            "payload": {"credential": "state_license", "result": "VERIFIED", "source": "NC Medical Board"},
        },
    )
    assert r.status_code == 200, r.text
    _ok("psv_result appended to audit")

    # --- enter BOARD_REVIEW -------------------------------------------------
    r = client.post(f"/files/{fid}/transition", json={"to_state": "BOARD_REVIEW", "actor": "cp-coordinator"})
    assert r.status_code == 200, r.text

    # --- HITL gate: an agent cannot grant ----------------------------------
    r = client.post(f"/files/{fid}/transition", json={"to_state": "APPROVED", "actor": "cp-coordinator", "payload": {"decided_by": "x", "reasoning": "y"}})
    assert r.status_code == 403 and r.json()["error"] == "committee_required", r.text
    _ok("agent blocked from granting (committee_required)")

    # --- HITL gate: committee decision missing reasoning -------------------
    r = client.post(f"/files/{fid}/transition", json={"to_state": "APPROVED", "actor": "committee", "payload": {"decided_by": "Dr. Quesada"}})
    assert r.status_code == 422 and r.json()["error"] == "decision_incomplete", r.text
    _ok("incomplete committee decision rejected")

    # --- HITL gate: valid committee decision + auto-close ------------------
    r = client.post(
        f"/files/{fid}/transition",
        json={"to_state": "APPROVED", "actor": "committee", "payload": {"decided_by": "Dr. Quesada", "reasoning": "All credentials verified; privileges supported."}},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "CLOSED", f"expected auto-close, got {r.json()['status']}"
    _ok("committee APPROVED -> auto-closed to CLOSED")

    # --- audit completeness + ordering -------------------------------------
    audit = client.get(f"/files/{fid}/audit").json()
    seqs = [e["seq"] for e in audit["entries"]]
    assert seqs == list(range(1, len(seqs) + 1)), f"seq gap: {seqs}"
    types = [e["event_type"] for e in audit["entries"]]
    assert "committee_decision" in types and types[-1] == "transition", types
    _ok(f"audit gap-free and ordered ({audit['count']} entries)")

    # --- append-only enforced at storage layer -----------------------------
    conn = sqlite3.connect(DB_PATH)
    for sql in (
        "UPDATE audit_entries SET actor='tamper' WHERE file_id=? AND seq=1",
        "DELETE FROM audit_entries WHERE file_id=? AND seq=1",
    ):
        try:
            conn.execute(sql, (fid,))
            raise AssertionError(f"append-only NOT enforced: {sql}")
        except sqlite3.IntegrityError as e:
            assert "append-only" in str(e), str(e)
    conn.close()
    _ok("audit_entries UPDATE/DELETE blocked by trigger")

    # --- packet reconstruction ---------------------------------------------
    packet = client.get(f"/files/{fid}/packet").json()
    assert packet["verified_credentials"] and packet["committee_decision"]
    _ok("packet reconstructs verified credentials + committee decision")

    print("\nAll smoke checks passed.")


if __name__ == "__main__":
    main()
