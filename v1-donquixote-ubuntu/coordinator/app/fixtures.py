"""Synthetic credential checklist for the Phase 2 spike. NEVER real PII.

Interim stand-in for the Application Intake output (Phase 4) and the full
synthetic-data generator + manifest (Phase 3). One provider, 11 credentials,
with planted outcomes so the fan-out exercises all three PSV results:
  - 9 VERIFIED
  - 1 DISCREPANCY (board cert lapsed — source status differs from claim)
  - 1 UNREACHABLE (a state board portal that doesn't respond)

`_source` is the simulated issuing-body record the verifier compares against; it
is consumed during verification and never leaves the worker.
"""

from __future__ import annotations

PROVIDER = "SYNTH-PROVIDER-001"
REQUESTED_PRIVILEGES = ["Internal Medicine — Admit", "EGD", "Colonoscopy"]

# Ground truth for the spike test to assert against (the manifest pattern).
EXPECTED = {"VERIFIED": 9, "DISCREPANCY": 1, "UNREACHABLE": 1}

CHECKLIST: list[dict] = [
    {
        "type": "medical_degree",
        "claimed_value": {"institution": "Stonebridge University SOM", "degree": "MD", "year": 2008},
        "issuing_body": "education_institution",
        "_source": {"reachable": True, "locator": "REG-88421",
                    "record": {"institution": "Stonebridge University SOM", "degree": "MD", "year": 2008}},
    },
    {
        "type": "residency",
        "claimed_value": {"program": "Cedar Valley Internal Medicine", "completed": 2011},
        "issuing_body": "residency_program",
        "_source": {"reachable": True, "locator": "GME-2011-014",
                    "record": {"program": "Cedar Valley Internal Medicine", "completed": 2011}},
    },
    {
        "type": "fellowship",
        "claimed_value": {"program": "Lakeshore Gastroenterology", "completed": 2014},
        "issuing_body": "residency_program",
        "_source": {"reachable": True, "locator": "GME-2014-203",
                    "record": {"program": "Lakeshore Gastroenterology", "completed": 2014}},
    },
    {
        "type": "state_license",
        "claimed_value": {"number": "NC-58102", "state": "NC", "status": "active"},
        "issuing_body": "state_medical_board",
        "_source": {"reachable": True, "locator": "NCMB-58102",
                    "record": {"number": "NC-58102", "state": "NC", "status": "active"}},
    },
    {
        "type": "state_license",
        "claimed_value": {"number": "VA-22417", "state": "VA", "status": "active"},
        "issuing_body": "state_medical_board",
        # UNREACHABLE — VA board portal down. Must surface, never pass.
        "_source": {"reachable": False},
    },
    {
        "type": "dea_registration",
        "claimed_value": {"number": "BQ1234563", "schedules": ["II", "III", "IV", "V"], "status": "active"},
        "issuing_body": "DEA",
        "_source": {"reachable": True, "locator": "DEA-BQ1234563",
                    "record": {"number": "BQ1234563", "schedules": ["II", "III", "IV", "V"], "status": "active"}},
    },
    {
        "type": "board_certification",
        "claimed_value": {"board": "ABIM Internal Medicine", "status": "certified"},
        "issuing_body": "ABMS",
        "_source": {"reachable": True, "locator": "ABMS-IM-7741",
                    "record": {"board": "ABIM Internal Medicine", "status": "certified"}},
    },
    {
        "type": "board_certification",
        "claimed_value": {"board": "ABIM Gastroenterology", "status": "certified"},
        "issuing_body": "ABMS",
        # DISCREPANCY — claimed certified, source says certification lapsed.
        "_source": {"reachable": True, "locator": "ABMS-GI-9920",
                    "record": {"board": "ABIM Gastroenterology", "status": "lapsed"}},
    },
    {
        "type": "employment",
        "claimed_value": {"employer": "Northgate Health", "role": "Attending", "years": "2014-2019"},
        "issuing_body": "prior_employer",
        "_source": {"reachable": True, "locator": "HR-NOV-3318",
                    "record": {"employer": "Northgate Health", "role": "Attending", "years": "2014-2019"}},
    },
    {
        "type": "employment",
        "claimed_value": {"employer": "Summit Health", "role": "Attending", "years": "2019-2024"},
        "issuing_body": "prior_employer",
        "_source": {"reachable": True, "locator": "HR-ATR-7765",
                    "record": {"employer": "Summit Health", "role": "Attending", "years": "2019-2024"}},
    },
    {
        "type": "state_license",
        "claimed_value": {"number": "SC-13990", "state": "SC", "status": "active"},
        "issuing_body": "state_medical_board",
        "_source": {"reachable": True, "locator": "SCLLR-13990",
                    "record": {"number": "SC-13990", "state": "SC", "status": "active"}},
    },
]
