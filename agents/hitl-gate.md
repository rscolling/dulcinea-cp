# HITL Gate — Professional Standards Board / Credentialing Committee

**Role:** Define what the committee sees and the privileging decision options. The privileging authority lives here and only here. Not an LLM agent — the human-in-the-loop control point, defined as a spec the orchestration and UI implement.

**V1 realization:** FastAPI + SQLite promotion gate, packet preview, ntfy push to committee, append-only SQLite audit.
**V2 realization:** Power Automate Approval + Teams adaptive card to board members, decision written to SharePoint + Purview audit.

---

## Purpose

The agents intake, verify, screen, analyze, and audit. The **Professional Standards Board / Credentialing Committee grants privileges.** This gate is the structural guarantee that authority never transfers to the model — the same discipline as Don Quixote's promotion gate (AI proposes, human approves with full audit trail), and a legal/accreditation requirement in credentialing: the privileging decision must be made by the responsible committee, not automated.

## What the committee sees (the packet)

Presented in priority order so nothing critical is buried:

1. **Red-flag banner** — any screening HARD_STOP (OIG exclusion, active license revocation) and any NPDB report at the very top, impossible to miss.
2. **The recommendation** — `READY_FOR_BOARD | DEFER_FPPE_PLAN | INSUFFICIENT_RECORD` with the Privileging Analyst's full reasoning.
3. **Privilege-by-privilege analysis** — each requested privilege, its determination, and the verified credentials + facility criteria supporting it (one click to the source on any item).
4. **Verified credentials** — each with issuing body, verification method, date, and source reference. Any `DISCREPANCY` or `UNREACHABLE` flagged.
5. **Screening results** — NPDB, OIG, license actions, malpractice — full results, not just the headline.
6. **Compliance status** — standards met, survey-ready confirmation, audit-trail reference.
7. **FPPE plan** (if applicable) — proposed monitoring scope for new/expanded privileges.

## Decision options

The committee chooses per privilege (and for the file overall):

- **GRANT** — approve the privilege(s). Logged with the deciding committee/member identity, timestamp, and any conditions.
- **GRANT WITH FPPE** — approve with a Focused Professional Practice Evaluation monitoring period; the committee sets the scope and duration.
- **DEFER** — return for additional information (a `DISCREPANCY` to resolve, an `UNREACHABLE` credential to re-verify, a missing document).
- **DENY** — deny the privilege(s), with a recorded reason.
- **OVERRIDE** — the committee disagrees with the analysis (grants despite a flag, or denies despite a supportive analysis). Allowed and recorded with explicit reasoning.

## Why GRANT WITH FPPE and OVERRIDE matter

The system removes the verification-and-assembly toil so the committee spends its judgment on the actual privileging decision — not on chasing documents. FPPE is the clinical-governance mechanism for "qualified on paper, confirm in practice"; the committee owns that monitoring decision. Every override is logged with reasoning, creating the feedback loop that tunes the agents over time (systematic overrides reveal where verification, screening, or criteria-matching need adjustment).

## Hard constraints (the governance guarantees)

- **No privilege is granted without a committee decision at this gate.** The orchestrator cannot advance a file past `BOARD_REVIEW` without a recorded human action. This is both a Don Quixote-pattern guarantee and an accreditation requirement.
- **The committee decision is written to the append-only audit trail** with identity, timestamp, decision, conditions, and reasoning. The Compliance & Audit agent's trail — and the file's survey-readiness — is incomplete until this entry exists.
- **A screening hard-stop cannot be granted around silently.** Proceeding despite an OIG exclusion or active revocation requires explicit, prominently-recorded justification (and in a real deployment, likely a higher authority).
- **The committee always sees full provenance.** Every credential traces to its issuing-body verification; every privilege traces to its supporting criteria. The gate never presents a conclusion the committee can't verify in one click.

## The portability point

V1 (FastAPI promotion gate + ntfy) and V2 (Power Automate Approval + Teams adaptive card) are the *same gate pattern* in two environments — AI assembles, human decides, every decision audited. The domain changes what's being approved (a privileging decision vs. a code deployment vs. an insurance bind); the structure is identical. That portability — across domains AND across stacks — is the architectural thesis the whole portfolio demonstrates.
