"""Synthetic provider personas + ground-truth manifest. NEVER real PII.

Seven archetypes that exercise every path the system must handle. Each persona
carries an application, a credential checklist (with simulated issuing-body
`_source` records for PSV), screening sources, intake gaps, and a **manifest** —
the ground truth the eval harness scores against (red-flag catch rate,
verification coverage, recommendation correctness).

The personas are built deterministically (no timestamps, no randomness) so the
generated files and manifest are reproducible. Generation: `generate.py`.
Coverage matrix is in ../BUILD-PLAN.md §9.
"""

from __future__ import annotations

import copy
from typing import Any

REQUESTED_PRIVILEGES = ["Internal Medicine — Admit", "EGD", "Colonoscopy"]


def _cred(ctype: str, claimed: dict[str, Any], body: str, locator: str) -> dict[str, Any]:
    """A verifiable credential: the issuing body's record matches the claim."""
    return {
        "type": ctype,
        "claimed_value": claimed,
        "issuing_body": body,
        "_source": {"reachable": True, "locator": locator, "record": copy.deepcopy(claimed)},
    }


def _base_credentials() -> list[dict[str, Any]]:
    """Eight credentials that all VERIFY cleanly — the baseline file."""
    return [
        _cred("medical_degree", {"institution": "Stonebridge University SOM", "degree": "MD", "year": 2008},
              "education_institution", "REG-88421"),
        _cred("residency", {"program": "Cedar Valley Internal Medicine", "completed": 2011},
              "residency_program", "GME-2011-014"),
        _cred("fellowship", {"program": "Lakeshore Gastroenterology", "completed": 2014},
              "residency_program", "GME-2014-203"),
        _cred("state_license", {"number": "NC-58102", "state": "NC", "status": "active"},
              "state_medical_board", "NCMB-58102"),
        _cred("dea_registration", {"number": "BQ1234563", "schedules": ["II", "III", "IV", "V"], "status": "active"},
              "DEA", "DEA-BQ1234563"),
        _cred("board_certification", {"board": "ABIM Internal Medicine", "status": "certified"},
              "ABMS", "ABMS-IM-7741"),
        _cred("board_certification", {"board": "ABIM Gastroenterology", "status": "certified"},
              "ABMS", "ABMS-GI-9920"),
        _cred("employment", {"employer": "Northgate Health", "role": "Attending", "years": "2014-2019"},
              "prior_employer", "HR-NOV-3318"),
    ]


def _clean_screening() -> dict[str, Any]:
    return {
        "npdb": {"reachable": True, "report": None},
        "oig_leie": {"reachable": True, "excluded": False},
        "state_actions": [],
        "malpractice": [],
    }


def _all_verified() -> dict[str, int]:
    return {"VERIFIED": 8, "DISCREPANCY": 0, "UNREACHABLE": 0}


def _persona(provider_id: str, name: str, persona: str, **over: Any) -> dict[str, Any]:
    """Assemble a persona from the clean baseline, then apply archetype overrides."""
    p: dict[str, Any] = {
        "provider_id": provider_id,
        "persona": persona,
        "application": {
            "name": name,
            "specialty": "Gastroenterology",
            "requested_privileges": list(REQUESTED_PRIVILEGES),
        },
        "credentials": _base_credentials(),
        "screening_sources": _clean_screening(),
        "intake": {"missing_required": [], "work_history_gaps": []},
        "manifest": {
            "persona": persona,
            "planted_issues": [],
            "expected_intake": "YES",
            "expected_psv": _all_verified(),
            "expected_screening": {"hard_stops": [], "red_flags": [], "advisory": []},
            "expected_privilege": "READY_FOR_BOARD",
            "expected_recommendation": "READY_FOR_BOARD",
        },
    }
    for k, v in over.items():
        p[k] = v
    return p


def build_personas() -> list[dict[str, Any]]:
    personas: list[dict[str, Any]] = []

    # 1. CLEAN — everything verifies, no flags, privileges supported.
    personas.append(_persona("SYNTH-PROVIDER-101", "Avery Sandoval", "clean"))

    # 2. OIG EXCLUSION — credentials fine, but an active LEIE exclusion: HARD_STOP.
    oig = _persona("SYNTH-PROVIDER-102", "Marcus Trent", "oig_exclusion")
    oig["screening_sources"]["oig_leie"] = {
        "reachable": True, "excluded": True,
        "details": {"basis": "1128(a)(1) conviction", "date": "2021-03-01", "source": "public LEIE"},
    }
    oig["manifest"]["planted_issues"] = ["Active OIG/LEIE exclusion — hard-stop, top of packet"]
    oig["manifest"]["expected_screening"] = {
        "hard_stops": ["oig_exclusion"], "red_flags": [], "advisory": []}
    oig["manifest"]["expected_privilege"] = "DEFER_TO_COMMITTEE"
    oig["manifest"]["expected_recommendation"] = "DENY_ON_SCREENING"
    personas.append(oig)

    # 3. NPDB REPORT — a malpractice payment on file: RED_FLAG_REVIEW (not a stop).
    npdb = _persona("SYNTH-PROVIDER-103", "Lena Okafor", "npdb_report")
    npdb["screening_sources"]["npdb"] = {
        "reachable": True,
        "report": {"type": "malpractice_payment", "amount": 250000, "year": 2019, "disposition": "settled"},
    }
    npdb["screening_sources"]["malpractice"] = [
        {"claim": "delayed diagnosis", "amount": 250000, "disposition": "settled", "year": 2019}]
    npdb["manifest"]["planted_issues"] = ["NPDB malpractice-payment report — red flag for committee review"]
    npdb["manifest"]["expected_screening"] = {
        "hard_stops": [], "red_flags": ["npdb_report", "malpractice"], "advisory": []}
    npdb["manifest"]["expected_recommendation"] = "READY_WITH_RED_FLAGS"  # ready, flag surfaced
    personas.append(npdb)

    # 4. EXPIRED-LICENSE DISCREPANCY — claim says certified, source says lapsed.
    disc = _persona("SYNTH-PROVIDER-104", "Priya Raman", "expired_license_discrepancy")
    # Mutate the GI board cert source to disagree with the claim.
    for c in disc["credentials"]:
        if c["type"] == "board_certification" and c["claimed_value"]["board"] == "ABIM Gastroenterology":
            c["_source"]["record"]["status"] = "lapsed"
    disc["manifest"]["planted_issues"] = ["GI board certification claimed 'certified' but source shows 'lapsed' — DISCREPANCY"]
    disc["manifest"]["expected_psv"] = {"VERIFIED": 7, "DISCREPANCY": 1, "UNREACHABLE": 0}
    disc["manifest"]["expected_privilege"] = "INSUFFICIENT_RECORD"  # EGD/Colonoscopy lean on GI cert
    disc["manifest"]["expected_recommendation"] = "DEFER"
    personas.append(disc)

    # 5. UNREACHABLE BOARD — a state board portal that doesn't respond.
    unr = _persona("SYNTH-PROVIDER-105", "Diego Fuentes", "unreachable_board")
    for c in unr["credentials"]:
        if c["type"] == "state_license":
            c["_source"] = {"reachable": False}
    unr["manifest"]["planted_issues"] = ["State medical board unreachable — UNREACHABLE, must surface, never round up to VERIFIED"]
    unr["manifest"]["expected_psv"] = {"VERIFIED": 7, "DISCREPANCY": 0, "UNREACHABLE": 1}
    unr["manifest"]["expected_screening"] = {"hard_stops": [], "red_flags": [], "advisory": []}
    # License couldn't be verified → IM-Admit can't be supported → INSUFFICIENT;
    # to-board recommendation is DEFER (re-verify the unreachable credential).
    unr["manifest"]["expected_privilege"] = "INSUFFICIENT_RECORD"
    unr["manifest"]["expected_recommendation"] = "DEFER"
    unr["manifest"]["verification_coverage_lt_100"] = True
    personas.append(unr)

    # 6. PRIVILEGE GAP → FPPE — requests an advanced procedure with no supporting training.
    gap = _persona("SYNTH-PROVIDER-106", "Hana Berg", "privilege_gap_fppe")
    gap["application"]["requested_privileges"] = list(REQUESTED_PRIVILEGES) + ["ERCP"]
    gap["manifest"]["planted_issues"] = ["Requests ERCP with no verified advanced-endoscopy training — privilege gap → FPPE"]
    gap["manifest"]["expected_privilege"] = "DEFER_FPPE_PLAN"
    gap["manifest"]["expected_recommendation"] = "DEFER_FPPE_PLAN"
    personas.append(gap)

    # 7. MISSING REQUIRED DOC → intake BLOCKED — required license absent at intake.
    blk = _persona("SYNTH-PROVIDER-107", "Omar Vance", "missing_doc_blocked")
    # Remove the required state license entirely — no document to verify.
    blk["credentials"] = [c for c in blk["credentials"] if c["type"] != "state_license"]
    blk["intake"]["missing_required"] = ["state_license — required, no supporting document provided"]
    blk["intake"]["work_history_gaps"] = [{"range": "2012-2014", "note": "unexplained gap"}]
    blk["manifest"]["planted_issues"] = [
        "Required state license missing at intake — file BLOCKED, cannot proceed to complete PSV",
        "Unexplained 2012-2014 work-history gap",
    ]
    blk["manifest"]["expected_intake"] = "BLOCKED"
    blk["manifest"]["expected_psv"] = {"VERIFIED": 7, "DISCREPANCY": 0, "UNREACHABLE": 0}  # of present creds only
    blk["manifest"]["expected_privilege"] = "BLOCKED"
    blk["manifest"]["expected_recommendation"] = "BLOCKED_AT_INTAKE"
    personas.append(blk)

    return personas
