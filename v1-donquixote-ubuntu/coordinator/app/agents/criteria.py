"""Facility delineation-of-privileges criteria (synthetic).

Maps each requestable privilege to the credentials that must be PRIMARY-SOURCE
VERIFIED to support it. The Privileging Analyst matches verified credentials
against these criteria; it never invents a criterion (a requested privilege not
covered here is a gap routed to the committee).

In the full design this is a ChromaDB knowledge collection the analyst retrieves
from; the deterministic map here is the V1 realization, and the retrieval client
is the documented drop-in (same pattern as stub verifiers -> real issuing-body
APIs, and rules -> Claude reasoning).
"""

from __future__ import annotations

from typing import Any

# Each requirement: a credential `type` plus an optional `match` predicate over
# the credential's claimed_value. `contains:` does a case-insensitive substring
# test; a plain key does an equality test.
FACILITY_CRITERIA: dict[str, list[dict[str, Any]]] = {
    "Internal Medicine — Admit": [
        {"type": "medical_degree"},
        {"type": "residency", "match": {"program_contains": "Internal Medicine"}},
        {"type": "state_license", "match": {"status": "active"}},
        {"type": "board_certification", "match": {"board_contains": "Internal Medicine"}},
    ],
    "EGD": [
        {"type": "fellowship", "match": {"program_contains": "Gastro"}},
        {"type": "board_certification", "match": {"board_contains": "Gastroenterology"}},
    ],
    "Colonoscopy": [
        {"type": "fellowship", "match": {"program_contains": "Gastro"}},
        {"type": "board_certification", "match": {"board_contains": "Gastroenterology"}},
    ],
    # Advanced procedure: requires advanced-endoscopy training that the baseline
    # provider does not have -> a privilege gap that routes to FPPE.
    "ERCP": [
        {"type": "fellowship", "match": {"program_contains": "Advanced Endoscopy"}},
    ],
}


def requirement_matches(match: dict[str, Any] | None, claimed: dict[str, Any]) -> bool:
    """Does a credential's claimed_value satisfy a requirement's match predicate?"""
    if not match:
        return True
    for key, expected in match.items():
        if key.endswith("_contains"):
            field = key[: -len("_contains")]
            if expected.lower() not in str(claimed.get(field, "")).lower():
                return False
        else:
            if claimed.get(key) != expected:
                return False
    return True
