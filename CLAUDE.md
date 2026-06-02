# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A **standalone** project (working name **Dulcinea**): a multi-agent system for **healthcare provider credentialing & privileging (C&P)**, anchored in real-world healthcare credentialing & privileging practice.

**Repo vs. deployment — keep these separate in your head:**

- **Version control:** this ships as its **own GitHub repo, separate from Don Quixote**. It currently lives inside the Don Quixote checkout only for convenience. Keep the directory self-contained — no source-level imports from Don Quixote, no assumption that Don Quixote's repo (its root `CLAUDE.md`, source trees) sits alongside this code — so it can be lifted out cleanly into its own repo.
- **Deployment:** the **V1 pilot (proof-of-concept) deploys onto the Don Quixote Ubuntu server**, alongside the existing stacks. So at *runtime* it does share that environment — the `agent-net` Docker network, the host, the Cloudflare Tunnel ingress — even though its code lives in a separate repo. V1's `docker-compose` services join the existing Don Quixote service mesh.

**Why two versions, and why V1 is the one built here:** V2 (Microsoft Copilot Studio + Power Platform, in-tenant) targets the enterprise environment most health systems run, which is not publicly distributable. V1 is the **publicly demonstrable proof-of-concept** — a self-hosted stand-in that proves the *same architecture and governance* on synthetic data. V1 carries the demo, the public repo, and the metrics; V2 is documented here as design only. When in doubt, V1 is the buildable target; V2 lives as a design doc + the V1↔V2 mapping that shows the architecture ports cleanly.

**There is no code here yet — only Markdown.** Per [DESIGN.md](DESIGN.md) build status, the design, agent roster, and both implementation designs are complete; orchestration build, synthetic data, and deployment are not started. There are no build/lint/test commands because nothing is built. When you add code, it lands under `v1-donquixote-ubuntu/` (Python/LangGraph). `v2-microsoft-copilot-studio/` stays design-only and must contain no real tenant artifacts, connection strings, or org-specific configuration.

## File map

- [DESIGN.md](DESIGN.md) — the canonical spec: business problem, architecture diagram, agent roster, governance primitives, metrics, demo-data rules. **Read this first; it governs everything else.**
- [agents/](agents/) — the 7 **platform-neutral** agent system prompts. These are the shared contract: both implementation versions realize *these same roles*. Editing an agent's behavior means editing its prompt here, not in a version directory.
- [v1-donquixote-ubuntu/IMPLEMENTATION.md](v1-donquixote-ubuntu/IMPLEMENTATION.md) — realization on the Don Quixote stack (LangGraph + custom FastAPI/SQLite message bus + Claude + ChromaDB + Langfuse). The "build-from-primitives" version.
- [v2-microsoft-copilot-studio/IMPLEMENTATION.md](v2-microsoft-copilot-studio/IMPLEMENTATION.md) — realization on the Microsoft enterprise stack (Copilot Studio + Power Automate + SharePoint/Dataverse + Azure OpenAI + on-prem gateway + Entra + Purview). The in-tenant enterprise version. Its closing V1↔V2 mapping table is the key artifact.
- [ADOPTION-AND-TRAINING.md](ADOPTION-AND-TRAINING.md) — the staff adoption/training plan (DMAIC discovery, canary-coordinator rollout, train-the-trainer). Adoption is treated as a deliverable, not an afterthought.

## The central thesis (don't break it)

**The 7 agent roles are platform-neutral; only the implementation differs.** Same architecture, environment-adapted realization — that portability *is* the point of the project. Two consequences when editing:

1. Domain logic, governance rules, and agent responsibilities belong in [agents/](agents/) (and DESIGN.md), where both versions inherit them. Only stack-specific *realization* (asyncio vs. Power Automate branches, ChromaDB vs. SharePoint knowledge sources) belongs in a `v1-`/`v2-` doc.
2. If you change an agent's contract, reconcile **both** implementation docs and the V1↔V2 mapping table — they must stay in lockstep.

## Architecture in one paragraph

An **Orchestrator** (Credentialing Coordinator) owns a per-provider file through a server-enforced lifecycle: `RECEIVED → INTAKE → PSV → SCREENING → PRIVILEGING → FILE_COMPLETE → BOARD_REVIEW → (APPROVED | DENIED | DEFERRED_FPPE)`. The architecturally interesting move is the **parallel Primary-Source-Verification fan-out**: one PSV agent instance per credential (~8–15 per provider), each data-isolated to its single credential and issuing body, run concurrently — this is where the weeks→hours compression comes from. Sanctions/red-flag screening and the Privileging Analyst follow; Compliance & Audit builds the trail throughout; then a **HITL gate** (Professional Standards Board / Credentialing Committee) makes the actual privileging decision.

## Load-bearing invariants (these are the product)

These mirror the governance discipline of the parent Don Quixote system and are non-negotiable in any code or prompt edit:

- **`UNREACHABLE` is never rounded up to `VERIFIED`.** Absence of confirmation is not confirmation. PSV outcomes are exactly three: `VERIFIED` / `DISCREPANCY` / `UNREACHABLE`. This is the single most important rule in credentialing — see [agents/primary-source-verification.md](agents/primary-source-verification.md).
- **Mandatory primary-source verification.** A credential is verified only when the *issuing body itself* confirms it — never on the applicant's word or an uploaded document. Every verification cites source + method + date.
- **HITL committee authority never transfers to the model.** Agents assemble and *recommend*; the committee *grants*. No file advances past `BOARD_REVIEW` without a recorded human decision.
- **Never auto-grant.** A requested privilege without supporting verified competency routes to `DEFERRED_FPPE`; the human decides the Focused Professional Practice Evaluation plan.
- **Sanctions/NPDB hard-stops surface at the TOP of the committee packet** — they cannot be buried.
- **Append-only, survey-defensible audit trail.** Every verification, source, state transition, and committee action is logged so a Joint Commission / VA surveyor can reconstruct the file without talking to anyone. Provenance travels with every item; never strip source citations.
- **Per-agent isolation.** Each PSV agent sees only its one credential, not the whole provider's PII. Per-agent tool allowlists and (V1) per-agent ChromaDB collection allowlists.

## Demo data — synthetic ONLY, always

No real provider PII, no real NPDB data, no real facility files — ever. Use generated personas, synthetic education/employment histories, synthetic NPDB-report *shapes* (NPDB is access-controlled). The public OIG exclusion list is real public data and may be used. The demo proves the architecture and verification orchestration, not access to protected systems. See [DESIGN.md](DESIGN.md) "Demo data (NEVER real)".

## Design lineage (Don Quixote patterns, reimplemented here)

The V1 design is *modeled on* patterns the author built in Don Quixote — a server-enforced message-bus state machine, an approve-before-write promotion gate (here re-pointed at the privileging decision), tiered Claude routing (Haiku/Sonnet/Opus per agent), and Langfuse observability. Because the V1 pilot deploys onto the Don Quixote server (see "Repo vs. deployment" above), it can stand up its own services on the shared `agent-net` and reuse running infrastructure (ChromaDB, Langfuse, the Cloudflare Tunnel) at *runtime*. But keep the **code** self-contained: re-derive these primitives natively in this repo rather than importing from the Don Quixote source tree, so the repo stays independent and portable to V2.
