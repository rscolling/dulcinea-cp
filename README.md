# Dulcinea — Provider Credentialing & Privileging, multi-agent system

A multi-agent system for **healthcare provider credentialing & privileging (C&P)**:
turn a provider application into a decision-ready, survey-defensible file for a
credentialing committee — compressing the verification work from weeks to hours,
without ever letting the model make the privileging decision.

> **Synthetic data only.** This repository contains no real provider PII, no real
> NPDB data, and no real facility credentialing files. Every persona, document,
> and verification response is generated. It demonstrates the *architecture and
> verification orchestration*, not access to protected systems.

## The problem

A provider cannot see patients or bill until they are **credentialed** (every
qualification primary-source verified with the issuing body) and **privileged**
(granted permission to perform specific procedures based on verified competency).
The verification work is enormously manual — querying dozens of separate issuing
bodies one at a time — and it recurs every 2–3 years. Delays of weeks to months
are routine, and every delayed day is lost clinical capacity.

## Architecture

An **Orchestrator** owns each file through a server-enforced lifecycle:

```
RECEIVED → INTAKE → PSV → SCREENING → PRIVILEGING → FILE_COMPLETE → BOARD_REVIEW
                                                          → (APPROVED | DENIED | DEFERRED_FPPE) → CLOSED
```

The architecturally interesting move is the **parallel Primary-Source-Verification
fan-out**: one isolated worker per credential, run concurrently, each verifying
one credential against one issuing body. That concurrency is where the weeks→hours
compression comes from. Sanctions/red-flag screening, a privileging analysis, and
a compliance/audit pass follow; then a **human committee gate** makes the actual
privileging decision.

Seven platform-neutral agent roles ([`agents/`](agents/)) drive it: Orchestrator,
Application Intake, Primary-Source Verification (×N), Sanctions & Screening,
Privileging Analyst, Compliance & Audit, and the HITL committee gate.

## Governance invariants (the product)

- **Mandatory primary-source verification** — a credential is verified only when
  the *issuing body* confirms it; every result cites source + method + date.
- **`UNREACHABLE` is never rounded up to `VERIFIED`** — absence of confirmation is
  not confirmation.
- **The committee decision never transfers to the model** — agents assemble and
  recommend; the committee grants. Enforced at the bus: no file leaves
  `BOARD_REVIEW` without a recorded committee identity + reasoning.
- **Append-only, survey-defensible audit trail** — every action is reconstructable
  end-to-end (enforced by storage-level triggers, not convention).
- **Per-agent data isolation** — each verification worker sees one credential;
  each agent receives only its data-allowlisted slice.

## Two realizations, one architecture

The agent roles are platform-neutral; only the implementation differs:

- **V1 — self-hosted** ([`v1-donquixote-ubuntu/`](v1-donquixote-ubuntu/)): LangGraph-style
  orchestration + a custom FastAPI/SQLite state-machine bus + Docker, on bare-metal
  Ubuntu. **This is the working proof-of-concept in this repo.**
- **V2 — Microsoft enterprise** ([`v2-microsoft-copilot-studio/`](v2-microsoft-copilot-studio/)):
  the same architecture mapped to Copilot Studio + Power Automate + SharePoint/
  Dataverse + Azure OpenAI + on-prem gateway, in-tenant. **Design documentation.**

That portability — same architecture, environment-adapted realization — is the thesis.

## Run V1 (synthetic)

```bash
docker network create agent-net           # one-time
docker compose -f v1-donquixote-ubuntu/docker-compose.yml up -d --build
# bus :8120 · coordinator :8121 · committee gate :8122
```

Drive the synthetic personas and open the committee queue:

```bash
cd v1-donquixote-ubuntu
python3 scripts/drive_http.py             # runs all personas through the pipeline
#   committee gate UI: http://localhost:8122
```

### Tests & metrics (no server needed)

```bash
cd v1-donquixote-ubuntu
python -m bus.tests.smoke                 # state machine + append-only audit
python -m coordinator.tests.spike         # parallel PSV fan-out
python -m coordinator.tests.pipeline      # full pipeline vs ground truth
python -m gate.tests.gate_test            # HITL committee gate
python -m eval.harness                    # → eval/RESULTS.md (the metrics table)
```

## Measured results (synthetic eval, 7 personas)

| Metric | Result |
|---|---|
| Planted-issue catch rate | 100% (6/6) |
| Recommendation accuracy vs ground truth | 7/7 |
| Audit completeness (reconstructable from trail) | 100% (7/7) |
| PSV parallelization gain | 4.87× (8-credential personas); 7.45× on an 11-credential file |
| Verification coverage | 95.8% mean (100% on clean files) |

See [`v1-donquixote-ubuntu/eval/RESULTS.md`](v1-donquixote-ubuntu/eval/RESULTS.md).

## Repository layout

```
DESIGN.md                     architecture + agent roster + governance
ADOPTION-AND-TRAINING.md      staff adoption / training plan
agents/                       the 7 platform-neutral agent prompts
v1-donquixote-ubuntu/         the working V1 PoC (bus, coordinator, gate, synthetic, eval)
v2-microsoft-copilot-studio/  the V2 design (Microsoft enterprise stack)
```

## Status

Proof-of-concept. The agent reasoning layer is deterministic in V1 (the rules each
agent prompt specifies); swapping in LLM reasoning (Claude / Azure OpenAI) and live
issuing-body connectors are documented integration points at the same seams.
