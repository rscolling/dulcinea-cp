# Provider Credentialing & Privileging — Multi-Agent System Design

**System name:** Dulcinea (working name — the ideal Don Quixote serves; here, the ideal of "the provider is verified and ready to serve patients")
**Domain:** Healthcare provider credentialing & privileging (C&P)
**Applies to:** hospital medical staff offices, health systems, and federal health credentialing
**Pattern:** Orchestrator + Sub-Agents (Pattern 5) + parallel Primary-Source Verification (Research/Synthesis, Pattern 4) + HITL-gated committee decision (Pattern 6)

---

## Business problem

A medical provider **cannot see patients or bill** until they are credentialed and privileged. This is a recurring, high-stakes bottleneck:

- **Credentialing** = verifying the provider's qualifications: education, training, licensure, board certification, work history, malpractice history, references, DEA registration. Each must be **primary-source verified (PSV)** — confirmed directly with the issuing body, not taken on the applicant's word.
- **Privileging** = granting permission to perform specific procedures/services at the facility, based on verified credentials, training, and demonstrated competency.

**Why it bottlenecks:** the verification work is enormously manual — chasing documents, querying dozens of separate issuing bodies (state medical boards, ABMS, the National Practitioner Data Bank, DEA, education institutions, prior employers), screening for red flags, assembling a complete file, then routing it to a credentialing committee / Professional Standards Board. Delays of weeks to months are routine. **Every delayed day is a provider not seeing patients** — an access bottleneck, lost clinical capacity, and lost revenue. And it recurs: re-credentialing every 2–3 years, plus continuous monitoring (OPPE/FPPE in VHA terms).

Provider-onboarding bottlenecks like this are well-documented across hospital medical staff offices and federal health systems — the motivation for the system.

### Regulatory frame (why governance is the whole game here)

- **Joint Commission** standards for credentialing & privileging
- **NCQA** credentialing standards (for health-plan-side credentialing)
- **CMS** Conditions of Participation
- **VHA Handbook 1100.19** — VA credentialing & privileging policy; Professional Standards Board review; OPPE (Ongoing Professional Practice Evaluation) and FPPE (Focused Professional Practice Evaluation)
- **NPDB** query is mandatory; primary-source verification is mandatory

The audit trail isn't a nice-to-have — it's what gets surveyed by accreditors. A system that can't produce a defensible audit trail is useless here.

---

## Architecture

```
Provider application + uploaded documents (synthetic)
        │
        ▼
┌──────────────────────────────────────────────────────────────┐
│  ORCHESTRATOR (Credentialing Coordinator)                      │
│  - Creates the credentialing file, manages lifecycle           │
│  - Fans out PSV tasks in PARALLEL, gathers results             │
│  - Assembles the committee packet                              │
│  RECEIVED → INTAKE → PSV(parallel) → SCREENING → PRIVILEGING   │
│           → FILE_COMPLETE → BOARD_REVIEW → APPROVED/DENIED      │
└──────────────────────────────────────────────────────────────┘
        │           │  │  │  │            │            │
        ▼           ▼  ▼  ▼  ▼            ▼            ▼
   [Application  [Primary-Source     [Sanctions   [Privileging
    Intake]       Verification ×N]    & Red-Flag]   Analyst]
                  (parallel: board,        │            │
                   ABMS, NPDB, DEA,        │            │
                   education, employers)    │            │
        │           │  │  │  │            │            │
        └───────────┴──┴──┴──┴────────────┴────────────┘
                          │
                          ▼
                  [Compliance & Audit] — builds the
                  survey-defensible audit trail
                          │
                          ▼
                  🛑 HITL GATE — Professional Standards Board /
                  Credentialing Committee
                  approve privileges / deny / defer for FPPE
```

The parallel PSV fan-out is the key architectural feature: a provider has ~8–15 credentials to verify, each against a different issuing body. Doing them in parallel (Pattern 4) instead of sequentially is where the weeks-to-days compression comes from.

---

## Agent roster

| Agent | Role | Prompt file |
|---|---|---|
| **Orchestrator (Credentialing Coordinator)** | Owns the file lifecycle, fans out parallel PSV tasks, assembles the committee packet, enforces state transitions | `agents/orchestrator.md` |
| **Application Intake** | Parses the provider application + uploaded documents; builds the checklist of credentials to verify; flags missing items | `agents/application-intake.md` |
| **Primary-Source Verification** | Verifies ONE credential against its issuing body; instantiated in parallel across all credentials; cites the source + verification method | `agents/primary-source-verification.md` |
| **Sanctions & Red-Flag Screening** | NPDB query, OIG exclusions, state license actions, malpractice history, sanctions; hard-stops flagged | `agents/sanctions-screening.md` |
| **Privileging Analyst** | Matches verified credentials + training + competency against the requested privileges and facility criteria; flags gaps requiring FPPE | `agents/privileging-analyst.md` |
| **Compliance & Audit** | Ensures the file meets Joint Commission / NCQA / CMS / VHA 1100.19 standards; builds the survey-defensible audit trail | `agents/compliance-auditor.md` |
| **HITL Gate** | Professional Standards Board / Credentialing Committee privileging decision; authority never leaves the committee | `agents/hitl-gate.md` |

---

## Governance primitives (the differentiator)

- **Mandatory primary-source verification** — no credential is "verified" on the applicant's word; every verification cites the issuing body and the method (e.g., "ABMS certification verified via ABMS API, 2026-06-01" or "state license verified via {board} online lookup"). Self-reported is never sufficient.
- **Parallel-but-isolated verification** — each PSV agent sees only the one credential it verifies; no agent holds the whole provider's PII unnecessarily.
- **NPDB + sanctions hard-stops** — a National Practitioner Data Bank report or an OIG exclusion is a hard-stop that surfaces at the top of the committee packet; it cannot be buried.
- **Survey-defensible audit trail** — every verification, every source, every committee action is logged append-only, reconstructable for a Joint Commission or VA survey without talking to anyone.
- **HITL committee authority** — the agents assemble and recommend; the Professional Standards Board grants privileges. The privileging decision is legally the committee's and never transfers to the model.
- **FPPE routing** — for new or expanded privileges, the system routes to Focused Professional Practice Evaluation rather than auto-granting; the human decides the monitoring plan.

---

## Metrics to instrument

- **File-completion time** — application-received to file-complete (the compression vs. manual is the headline metric)
- **PSV parallelization gain** — sequential-equivalent time vs. parallel actual time
- **Verification coverage** — % of credentials with a traceable primary source (target: 100%)
- **Red-flag catch rate** — on a synthetic test set with planted issues
- **Audit completeness** — % of file actions reconstructable from the trail (target: 100%)
- **Uptime + cost** — Langfuse traces, cost per credentialing file

---

## Demo data (NEVER real)

- Synthetic provider applications (generated personas, not real physicians)
- Synthetic education/training/employment histories
- Public structure of issuing-body verification (the *process* is public even though real queries require credentials/fees) — simulated verification responses
- Public OIG exclusion list (it's public data)
- A small synthetic privilege-criteria set + facility delineation-of-privileges form
- Synthetic NPDB-style report structure (NPDB itself is access-controlled; demo uses synthetic report shapes)

No real provider PII, no real NPDB data, no real facility credentialing files. The demo proves the *architecture and the verification orchestration*, not access to protected systems.

---

## Two deployment versions

The same 7-agent team, the same governance discipline, realized on two stacks:

- **V1 — Greenfield self-hosted / Ubuntu** (`v1-donquixote-ubuntu/IMPLEMENTATION.md`): LangGraph + FastAPI message bus + Docker + Claude + ChromaDB + SQLite + Langfuse. Demonstrates building the architecture from primitives.
- **V2 — Microsoft enterprise stack** (`v2-microsoft-copilot-studio/IMPLEMENTATION.md`): Copilot Studio + Power Automate + SharePoint/Dataverse + Azure OpenAI + on-prem data gateway + Entra + Purview, in-tenant. Demonstrates enterprise delivery in the Microsoft stack most health systems and large federal health systems actually run.

**The agent roles (`agents/`) are platform-neutral; only the implementation differs.** That portability — same architecture, environment-adapted realization — is the architectural thesis. See the V1↔V2 mapping table at the end of the V2 implementation doc.

## Build status

- [x] Design + agent roster
- [x] Agent prompt files (7 — shared across both versions)
- [x] V1 implementation design (Don Quixote / Ubuntu)
- [x] V2 implementation design (Microsoft Copilot Studio / SharePoint / on-prem)
- [ ] Orchestration build — V1 (parallel PSV fan-out is the key challenge) and/or V2 (Power Platform solution)
- [ ] Synthetic data generation
- [ ] Deploy + observability (Langfuse for V1 / App Insights + Purview for V2)
- [ ] GitHub repo / Power Platform solution package (public, synthetic data only)
- [ ] Metrics captured
