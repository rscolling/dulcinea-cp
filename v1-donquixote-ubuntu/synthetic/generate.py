"""Generate the synthetic persona files + aggregate manifest.

Writes one JSON per persona to `personas/` and a combined ground-truth
`manifest.json`. Deterministic — re-running produces byte-identical output.

Run:  python -m synthetic.generate            (from v1-donquixote-ubuntu/)
      python -m synthetic.generate --check     (verify on disk matches, no write)
"""

from __future__ import annotations

import json
import os
import sys

from synthetic.personas import build_personas

HERE = os.path.dirname(os.path.abspath(__file__))
PERSONA_DIR = os.path.join(HERE, "personas")
MANIFEST_PATH = os.path.join(HERE, "manifest.json")


def _persona_json(p: dict) -> str:
    return json.dumps(p, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def _manifest(personas: list[dict]) -> str:
    manifest = {
        "synthetic": True,
        "note": "Ground truth for eval scoring. No real PII, NPDB, or facility data.",
        "count": len(personas),
        "personas": [
            {"provider_id": p["provider_id"], "file": f"personas/{p['provider_id']}.json", **p["manifest"]}
            for p in personas
        ],
    }
    return json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def generate(check: bool = False) -> int:
    personas = build_personas()
    os.makedirs(PERSONA_DIR, exist_ok=True)

    expected: dict[str, str] = {MANIFEST_PATH: _manifest(personas)}
    for p in personas:
        expected[os.path.join(PERSONA_DIR, f"{p['provider_id']}.json")] = _persona_json(p)

    if check:
        drift = []
        for path, content in expected.items():
            on_disk = open(path, encoding="utf-8").read() if os.path.exists(path) else None
            if on_disk != content:
                drift.append(os.path.relpath(path, HERE))
        if drift:
            print("DRIFT — regenerate:", drift)
            return 1
        print(f"OK — {len(personas)} personas + manifest match disk.")
        return 0

    for path, content in expected.items():
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
    print(f"Wrote {len(personas)} personas to {os.path.relpath(PERSONA_DIR, HERE)}/ and manifest.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(generate(check="--check" in sys.argv))
