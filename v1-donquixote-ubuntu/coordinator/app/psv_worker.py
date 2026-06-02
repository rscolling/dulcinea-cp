"""Primary-Source-Verification worker — the data-isolation boundary.

A worker verifies exactly ONE credential. Isolation is enforced by construction:
`verify_one` receives a single credential dict and nothing else — it has no
reference to the rest of the provider's file or to sibling credentials. In V1
this maps to one asyncio task per credential; in V2, one Power Automate branch.
(Spec: ../agents/primary-source-verification.md.)
"""

from __future__ import annotations

import time
from typing import Any

from .verifiers import query_issuing_body


async def verify_one(credential: dict[str, Any]) -> dict[str, Any]:
    """Verify a single credential against its issuing body.

    The worker sees only `credential`. The `_source` block is consumed by the
    simulated query and never returned — the result carries only what a real
    primary-source verification would expose (source + method + date).
    """
    started = time.monotonic()
    result = await query_issuing_body(credential)
    result["_elapsed"] = round(time.monotonic() - started, 4)
    return result
