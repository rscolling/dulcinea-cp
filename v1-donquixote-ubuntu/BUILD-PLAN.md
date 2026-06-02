# V1 Build Plan — Dulcinea C&P on Don Quixote / Ubuntu

**Status:** planning. This is the total build plan for the V1 proof-of-concept — the publicly-demonstrable, self-hosted realization of the C&P agent team (see [../DESIGN.md](../DESIGN.md) for the architecture and [IMPLEMENTATION.md](IMPLEMENTATION.md) for the V1↔stack mapping this plan executes).

**What V1 is:** the publicly demonstrable proof-of-concept for the architecture — proving it from primitives, on synthetic data, in a public repo. V2 (Copilot Studio / Power Platform) is the in-tenant enterprise realization, documented as design only.

**Deployment vs. repo (from the project CLAUDE.md):** code is a self-contained public repo (no source imports from Don Quixote); the running pilot deploys onto the Don Quixote Ubuntu server and shares `agent-net`, the host, and the Cloudflare Tunnel at runtime. This plan keeps those separable — primitives are re-derived in-repo, infrastructure is shared only at runtime.

---

## 1. Scope and success criteria

V1 is **done** when the DESIGN.md build-status boxes are checked:

- A provider application + synthetic documents enter; a decision-ready committee packet comes out; a human decision at the HITL gate closes the file — all on synthetic data.
- The parallel PSV fan-out demonstrably runs N verifications concurrently and the compression is measured.
- Every file action is reconstructable from an append-only audit trail.
- Langfuse traces every call; cost-per-file and the headline metrics are captured.
- The repo is public (synthetic data only) and the pilot is reachable by authenticated committee members via CF Tunnel.

**Out of scope for V1:** real issuing-body APIs (simulated), real NPDB (synthetic shapes), V2 anything, and any tenant/employer artifacts.

---

## 2. Target metrics (instrument from day one, not bolted on)

These map 1:1 to DESIGN.md "Metrics to instrument." Each needs a capture point designed into the relevant component:

| Metric | Capture point |
|---|---|
| File-completion time (received → FILE_COMPLETE) | Bus state-transition timestamps |
| PSV parallelization gain (sequential-equiv vs. parallel actual) | PSV fan-out: sum of per-task durations vs. wall-clock of the task group |
| Verification coverage (% credentials with traceable primary source) | Compliance agent `psv_completeness` over the checklist |
| Red-flag catch rate (on planted-issue test set) | Synthetic-data manifest (ground truth) vs. screening output |
| Audit completeness (% actions reconstructable) | Audit-entry count vs. expected events per file |
| Uptime + cost per file | Langfuse traces, aggregated per `file_id` |

The synthetic-data manifest (§9) is the ground truth that makes red-flag catch rate and verification coverage measurable — build it as a first-class artifact, not an afterthought.

---

## 3. Tech stack

Per IMPLEMENTATION.md: LangGraph (`create_react_agent`) + a custom FastAPI/SQLite state-machine bus + Docker Compose + Anthropic Claude (tiered Sonnet/Opus) + ChromaDB + SQLite + Langfuse, on bare-metal Ubuntu, joining the existing `agent-net`.

---

## 4. Proposed repo layout

```
dulcinea-cp/                      # the standalone public repo (this directory, lifted out)
├── DESIGN.md                     # architecture spec (already written)
├── ADOPTION-AND-TRAINING.md      # adoption plan (already written)
├── CLAUDE.md                     # repo guidance (already written)
├── agents/                       # 7 platform-neutral agent prompts (already written)
├── v1-donquixote-ubuntu/
│   ├── IMPLEMENTATION.md         # stack mapping (already written)
│   ├── BUILD-PLAN.md             # this file
│   ├── docker-compose.yml        # cp-* services on agent-net
│   ├── bus/                      # cp-bus: FastAPI + SQLite state machine + audit
│   │   ├── app/
│   │   │   ├── main.py           # endpoints
│   │   │   ├── models.py         # File, states, VALID_TRANSITIONS, audit entry
│   │   │   ├── audit.py          # append-only audit writer
│   │   │   └── db.py
│   │   └── Dockerfile
│   ├── orchestrator/             # cp-coordinator
│   ├── agents/                   # cp-intake, cp-psv-worker, cp-screening,
│   │   │                         #   cp-privileging, cp-compliance (LangGraph agents)
│   │   ├── common/               # shared agent scaffolding (model tiering, tool-allowlist
│   │   │                         #   enforcement, Langfuse callback, ChromaDB client)
│   │   └── ...
│   ├── tools/                    # verification simulators, sanctions, doc parse, retrieval
│   ├── gate/                     # cp-gate: FastAPI promotion gate + packet UI + ntfy
│   ├── knowledge/                # ChromaDB seed: privilege criteria + regulatory standards
│   ├── synthetic/                # persona generator + manifest (ground truth)
│   └── eval/                     # metric harness: runs the synthetic set, emits the table
└── v2-microsoft-copilot-studio/  # design-only; NO tenant artifacts
    └── IMPLEMENTATION.md
```

`common/` is where the governance primitives live so every agent inherits them: model-tier selection, **tool-allowlist enforcement** (an agent physically cannot call a tool outside its role), the **ChromaDB collection allowlist**, and the Langfuse trace callback.

---

## 5. The file-lifecycle bus (`cp-bus`) — build first

The bus owns the credentialing file's state and the audit trail. It is modeled on the Don Quixote message-bus pattern but re-implemented here so the repo stands alone.

**State machine (server-enforced, like the BOB bus):**

```
RECEIVED → INTAKE → PSV → SCREENING → PRIVILEGING → FILE_COMPLETE → BOARD_REVIEW
                                                          → (APPROVED | DENIED | DEFERRED_FPPE → CLOSED)
```

Plus `BLOCKED` (a sub-state / flag for intake gaps or `UNABLE_TO_SCREEN`) that holds the file without advancing.

- `VALID_TRANSITIONS` table enforces order; an agent **cannot** jump states, and the orchestrator **cannot** advance past `BOARD_REVIEW` without a recorded human decision at the gate. (Mirror the Don Quixote invariant: no auto-jump to a terminal state; files must auto-close to `CLOSED` after a terminal decision — do not leave them stuck.)
- Endpoints: `POST /files` (create), `GET /files/{id}`, `POST /files/{id}/transition`, `POST /files/{id}/audit` (append-only), `GET /files/{id}/audit`, `GET /files/{id}/packet`.
- **Audit table is append-only** — corrections are new rows referencing the prior entry; no UPDATE/DELETE. This is the integrity guarantee the Compliance agent and the surveyor rely on.

**Audit entry shape** (one row per event, ordered): `file_id, seq, ts, actor (agent|committee), event_type (transition|psv_result|screening_result|privilege_determination|committee_decision|override), from_state, to_state, payload (json: source/method/citation), references_seq (for corrections)`.

---

## 6. Agent layer (LangGraph `create_react_agent`)

Each agent = its prompt from `../agents/{agent}.md` + a model tier + a scoped tool set + (for stateful agents) `AsyncSqliteSaver` checkpointing so a long file survives restarts.

| Agent | Service | Tier (per agent file) | Tools (allowlisted) | Data allowlist |
|---|---|---|---|---|
| Orchestrator | `cp-coordinator` | Sonnet | bus transitions, dispatch | full file process metadata |
| Application Intake | `cp-intake` | **Sonnet** | doc parsing | application + uploaded docs only |
| Primary-Source Verification | `cp-psv-worker` (×N) | Sonnet | ONE issuing-body verifier | exactly ONE credential |
| Sanctions & Screening | `cp-screening` | Sonnet | OIG, NPDB-shape, license-action, malpractice | provider identity + screening sources |
| Privileging Analyst | `cp-privileging` | **Opus** | privilege-criteria retrieval | verified creds + screening + requested privileges + criteria |
| Compliance & Audit | `cp-compliance` | Sonnet | standards retrieval, audit read/write | full process metadata + standards set |
| HITL Gate | `cp-gate` | n/a (not an LLM) | gate + ntfy | the assembled packet |

Each agent's output format is already specified in its prompt file — implement structured parsing against those exact shapes so downstream consumers (and the audit) are stable.

---

## 7. The parallel PSV fan-out — the key build (highest risk, build the spike early)

This is the architecturally interesting part and the source of the headline metric. When the file reaches `PSV`, the coordinator:

1. Reads the credential checklist from intake (e.g., 11 entries).
2. Spawns one `cp-psv-worker` task **per credential, concurrently** (asyncio task group / `gather`), each scoped — by allowlist — to exactly one credential and one issuing body. **No PSV worker sees the rest of the provider's PII.**
3. Each worker returns `VERIFIED | DISCREPANCY | UNREACHABLE` with source + method + date, written to the audit via the bus.
4. The coordinator gathers all results (including timeouts → `UNREACHABLE`, never rounded to verified) and advances to `SCREENING` only when all tasks have returned.

**Measure both** the sum of per-task durations (sequential-equivalent) and the wall-clock of the task group (parallel actual) → the parallelization gain. **Build this spike first** (against stub verifiers) to de-risk the concurrency + data-isolation model before the rest of the pipeline is real.

---

## 8. Tools layer

- **Verification simulators** (one per issuing body: state board, ABMS, DEA, education, employer) — return a structured result with source + method against the synthetic dataset. The *interface* matches what a real connector would expose, so swapping a simulator for a real API is a one-file change. Each deterministically reads the synthetic record + its planted issue.
- **Sanctions tools** — real **public OIG/LEIE** exclusion list (this is genuinely public data), synthetic NPDB-report shapes, synthetic state-action/malpractice records.
- **Document parsing** — for the synthetic uploaded credential documents at intake.
- **Knowledge retrieval** — ChromaDB collections (read-only to agents).

All tools enforced through the per-agent allowlist in `common/` — an agent calling an unlisted tool is blocked (the firewall discipline from Don Quixote, re-derived here).

---

## 9. Synthetic data + ground-truth manifest (NEVER real)

The dataset is also the evaluation harness. Generate ~6–10 provider personas, each a JSON record (application + "uploaded documents" + a manifest of planted issues = ground truth):

- **Clean provider** — everything verifies, privileges supported → expected `READY_FOR_BOARD`.
- **OIG exclusion** — a `HARD_STOP` that must surface at the top of the packet.
- **NPDB report** — a `RED_FLAG_REVIEW`.
- **Expired-license discrepancy** — PSV must return `DISCREPANCY`, not `VERIFIED`.
- **Unreachable board** — PSV `UNREACHABLE`; must NOT be rounded up; compliance flags coverage gap.
- **Privilege gap** — requested privilege without supporting verified competency → `DEFER_FPPE`.
- **Work-history gap / missing required doc** — intake `BLOCKED`.

The manifest is what red-flag catch rate and verification coverage are scored against. No real provider PII, no real NPDB data — synthetic shapes only.

---

## 10. HITL gate (`cp-gate`)

Reuse the Don Quixote promotion-gate pattern, re-pointed at the privileging decision:

- Coordinator assembles the committee packet (priority order per [../agents/hitl-gate.md](../agents/hitl-gate.md): red-flag banner → recommendation → privilege-by-privilege → verified credentials → screening → compliance → FPPE plan) and writes it to the gate.
- Gate web UI presents the packet with **one-click drill to source** on every conclusion (the trust mechanism from the adoption plan).
- **ntfy** push notifies committee reviewer(s).
- Decision options: `GRANT | GRANT_WITH_FPPE | DEFER | DENY | OVERRIDE` — written to the append-only audit with identity + timestamp + reasoning. Override captured explicitly (it is the feedback signal that tunes the agents).
- **No file advances past `BOARD_REVIEW` without a recorded human decision.** A screening hard-stop cannot be granted around silently — proceeding requires prominently-recorded justification.

---

## 11. Observability + governance

- **Langfuse** — trace every agent call, verification, and transition; tag by `file_id` so cost-per-file and timing roll up per file. (Reuse the running Langfuse at runtime; the trace callback lives in `common/`.)
- **Governance signature (build in, don't add later):** per-agent tool allowlists; per-agent ChromaDB collection allowlists (Privileging reads criteria, Compliance reads standards, no cross-read); per-PSV-worker data isolation; append-only audit; zero secrets in VCS (regex-validated pre-commit); CF Tunnel + Zero Trust so only authenticated committee members reach the gate UI — no public ingress.

---

## 12. Build phases (sequenced; riskiest-first)

1. **Bus + state machine + audit** (`cp-bus`) — the spine everything writes to. Includes append-only audit and `VALID_TRANSITIONS`. *Gate: a file can be created and walked through states via curl, every transition audited.*
2. **PSV fan-out spike** — coordinator + `cp-psv-worker` ×N against stub verifiers, with real concurrency and data-isolation. *Gate: N workers run concurrently, isolation enforced, parallelization gain measured.* (De-risks the hard part early.)
3. **Synthetic data + manifest** (`synthetic/`) — the personas and ground truth; needed to make everything downstream testable.
4. **Real agent pipeline** — intake → PSV → screening → privileging → compliance, each on its prompt + tier + allowlisted tools + ChromaDB collections. *Gate: a clean provider produces a correct packet; a planted-issue provider surfaces the right flag.*
5. **HITL gate + packet UI + ntfy** (`cp-gate`) — close the loop with a recorded human decision; file auto-closes to `CLOSED`.
6. **Observability + eval harness** (`eval/`) — Langfuse wired; the harness runs the whole synthetic set and emits the §2 metrics table.
7. **Deploy** — `docker-compose` up on Don Quixote, services on `agent-net`, gate behind CF Tunnel. Public GitHub repo (synthetic data only).

---

## 13. Open decisions to resolve before/while building

- **Dedicated `cp-bus` vs. reuse the running message-bus container.** For repo independence (public repo, no Don Quixote dependency) a dedicated `cp-bus` is cleaner and is the recommendation. Reusing the existing bus container with a new work-item type would couple the repos. **Confirm dedicated.**
- **`cp-intake` as its own service vs. a coordinator sub-step.** IMPLEMENTATION.md's service list omits a separate intake service. Proposing it as its own service for clean data-allowlist isolation (intake sees docs; coordinator sees process metadata). **Confirm.**
- **Privileging on Opus** — confirm budget tolerance; it's the only DEEP-tier agent and runs once per file (low volume, so likely fine).
- **Packet UI scope** — minimum is a server-rendered read-only packet with drill-to-source links + the five decision buttons. Confirm we don't need richer UI for the demo.

---

## 14. Definition of done (maps to DESIGN.md build status)

- [ ] Orchestration build — coordinator + parallel PSV fan-out working
- [ ] Synthetic data generation — personas + ground-truth manifest
- [ ] Deploy + observability — on Don Quixote, Langfuse tracing, CF Tunnel
- [ ] Public GitHub repo (synthetic data only)
- [ ] Metrics captured → the §2 table filled
