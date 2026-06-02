"""Drive every synthetic persona through a RUNNING cp-coordinator over HTTP.

Stdlib only (urllib) so it runs anywhere. Loads each persona, POSTs it to
/case, and compares the returned recommendation to the manifest's expectation.

Run (on the server):  CP_COORD=http://localhost:8121 python3 scripts/drive_http.py
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request

BASE = os.environ.get("CP_COORD", "http://localhost:8121")
HERE = os.path.dirname(os.path.abspath(__file__))
SYN = os.path.join(HERE, "..", "synthetic")


def _post(path: str, payload: dict) -> dict:
    req = urllib.request.Request(
        BASE + path, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main() -> int:
    manifest = json.load(open(os.path.join(SYN, "manifest.json"), encoding="utf-8"))
    expected = {p["provider_id"]: p for p in manifest["personas"]}

    pdir = os.path.join(SYN, "personas")
    ok = True
    for fn in sorted(os.listdir(pdir)):
        p = json.load(open(os.path.join(pdir, fn), encoding="utf-8"))
        case = {
            "provider": p["provider_id"],
            "application": p["application"],
            "credentials": p["credentials"],
            "screening_sources": p["screening_sources"],
            "intake": p["intake"],
        }
        out = _post("/case", case)
        want = expected[p["provider_id"]]["expected_recommendation"]
        got = out.get("recommendation")
        mark = "ok " if got == want else "XX "
        ok = ok and (got == want)
        print(f"  {mark} {p['persona']:<28} -> {str(got):<20} (want {want})")

    print("\nHTTP pipeline: ALL MATCH" if ok else "\nHTTP pipeline: MISMATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
