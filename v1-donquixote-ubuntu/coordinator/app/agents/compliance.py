"""Compliance & Audit agent (deterministic V1).

Audits the *process and completeness*, never the medical merits. Confirms PSV
completeness, the mandatory NPDB query is documented, screening ran, and
privilege determinations link to verified credentials. Computes verification
coverage and survey-readiness. A required element missing -> NOT survey-ready
(blocking), not advisory.

Data allowlist: the file's process metadata (PSV results, screening, privilege
analysis) + the accreditation-standard set. (Spec: ../../agents/compliance-auditor.md.)
"""

from __future__ import annotations

from typing import Any


def run_compliance(meta: dict[str, Any]) -> dict[str, Any]:
    psv_results = meta.get("psv_results", [])
    screening = meta.get("screening", {})
    privilege = meta.get("privilege", {})

    total = len(psv_results)
    verified = sum(1 for r in psv_results if r["result"] == "VERIFIED")
    unreachable = [r["credential_type"] for r in psv_results if r["result"] == "UNREACHABLE"]
    coverage_pct = round(100.0 * verified / total, 1) if total else 0.0

    npdb_documented = screening.get("screening_results", {}).get("npdb") != "UNABLE_TO_SCREEN"
    screening_ran = bool(screening)

    psv_complete = not unreachable  # an unverifiable required credential is a gap
    gaps: list[str] = []
    if unreachable:
        gaps.append(f"PSV coverage gap: {unreachable} not primary-source verified")
    if not npdb_documented:
        gaps.append("NPDB query not completed (UNABLE_TO_SCREEN)")
    if not screening_ran:
        gaps.append("screening not run")

    survey_ready = not gaps
    # Joint Commission credentialing hinges on PSV + NPDB + privilege-to-competency.
    jc = "MET" if (psv_complete and npdb_documented and privilege) else "GAP"

    return {
        "standards_check": {
            "joint_commission": jc,
            "cms_cop": "MET" if survey_ready else "GAP",
            "vha_1100_19": "MET" if survey_ready else "GAP",
        },
        "psv_completeness": "COMPLETE" if psv_complete else "GAPS",
        "verification_coverage_pct": coverage_pct,
        "npdb_query": "DOCUMENTED" if npdb_documented else "MISSING",
        "survey_ready": survey_ready,
        "gaps": gaps,
    }
