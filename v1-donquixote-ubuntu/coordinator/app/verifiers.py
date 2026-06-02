"""Stub issuing-body verifiers (Phase 2 spike).

Each verifier simulates querying ONE issuing body: it waits a per-body latency
(real verifications are slow — that latency is exactly why the parallel fan-out
matters) and then returns a structured result by comparing the *claimed* value
against the issuing body's *source record* (the `_source` block on the synthetic
credential). The comparison is the simulation of primary-source verification —
the verifier never just echoes the claim.

In a real deployment each function is swapped for the issuing body's actual API
or RPA portal driver; the return shape (../agents/primary-source-verification.md)
stays identical, so nothing downstream changes.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

# Per-issuing-body latency (seconds). Portals are slow; APIs are fast. This
# spread is what makes the parallelization gain real and measurable.
ISSUING_BODY_LATENCY: dict[str, float] = {
    "ABMS": 0.4,
    "DEA": 0.5,
    "state_medical_board": 1.6,      # portal lookup — the slow ones
    "education_institution": 1.8,
    "residency_program": 1.5,
    "prior_employer": 2.0,
}
DEFAULT_LATENCY = 1.0

# How each body is queried (survey-defensible: method travels with the result).
SOURCE_METHOD: dict[str, str] = {
    "ABMS": "API",
    "DEA": "API",
    "state_medical_board": "portal lookup",
    "education_institution": "direct contact",
    "residency_program": "direct contact",
    "prior_employer": "direct contact",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _matches(claimed: dict[str, Any], record: dict[str, Any]) -> tuple[bool, dict]:
    """A claim is VERIFIED only if every claimed field equals the source record."""
    diff: dict[str, Any] = {}
    for k, v in claimed.items():
        if record.get(k) != v:
            diff[k] = {"claimed": v, "source": record.get(k)}
    return (not diff), diff


async def query_issuing_body(credential: dict[str, Any]) -> dict[str, Any]:
    """Simulate a primary-source query for one credential and return the result."""
    body = credential["issuing_body"]
    method = SOURCE_METHOD.get(body, "API")
    await asyncio.sleep(ISSUING_BODY_LATENCY.get(body, DEFAULT_LATENCY))

    base = {
        "credential_type": credential["type"],
        "claimed_value": credential["claimed_value"],
        "issuing_body": body,
        "verification_method": method,
        "verification_date": _now(),
    }

    source = credential.get("_source")
    # UNREACHABLE — no confirmation obtained. Never rounded up to VERIFIED.
    if not source or not source.get("reachable", True):
        return {
            **base,
            "result": "UNREACHABLE",
            "detail": f"{body} did not respond ({method})",
            "source_reference": f"{body}: no response",
        }

    record = source.get("record", {})
    locator = source.get("locator", "-")
    ok, diff = _matches(credential["claimed_value"], record)
    if ok:
        return {
            **base,
            "result": "VERIFIED",
            "confirmed_details": record,
            "source_reference": f"{body} record {locator}",
        }
    return {
        **base,
        "result": "DISCREPANCY",
        "discrepancy": diff,
        "source_reference": f"{body} record {locator}",
    }
