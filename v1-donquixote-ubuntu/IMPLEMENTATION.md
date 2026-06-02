# C&P System — Version 1: Greenfield on Don Quixote / Ubuntu

**Stack:** LangGraph + FastAPI message bus + Docker Compose + Anthropic Claude (tiered) + ChromaDB + SQLite + Langfuse, on bare-metal Ubuntu.
**Purpose:** Prove the architecture from primitives. This is the "I built the agent team from the ground up and I understand every layer" version.

---

## How the shared 7-agent team maps onto Don Quixote

The agent *roles* (see `../agents/`) are platform-neutral. Here is how each is realized on the Don Quixote stack.

### Per-agent reasoning — LangGraph `create_react_agent`

Each agent is a LangGraph `create_react_agent` instance with:
- Its system prompt from `../agents/{agent}.md`
- A model tier matched to the job: **Sonnet (HEAVY)** for intake, verification, screening, coordination, and compliance, and **Opus (DEEP)** for the Privileging Analyst (the judgment-adjacent matching of credentials to privileges — the highest-reasoning step in the pipeline). Application Intake is Sonnet, not a lighter tier: extraction quality (correct issuing-body routing) gates the entire parallel fan-out, so the robustness is worth the tier.
- SQLite-backed thread checkpointing (`AsyncSqliteSaver`) so a long-running credentialing file survives restarts
- A scoped tool set (only the tools that agent's role permits)

### Inter-agent coordination — the custom FastAPI + SQLite message bus (BOB pattern)

The Credentialing Coordinator (orchestrator) runs on the existing BOB message-bus pattern:
- Work item = one provider credentialing file
- Server-enforced state machine: `RECEIVED → INTAKE → PSV → SCREENING → PRIVILEGING → FILE_COMPLETE → BOARD_REVIEW → APPROVED/DENIED/DEFERRED_FPPE`
- The bus enforces transitions — an agent cannot advance a file out of order, and the orchestrator cannot skip the BOARD_REVIEW (HITL) state

**Why the custom bus and not pure LangGraph for coordination:** the credentialing file needs server-enforced state transitions with an append-only audit guarantee for accreditation surveys — exactly the reason Don Quixote uses a custom bus for inter-agent state rather than a graph DSL. LangGraph handles each agent's *cognition*; the bus handles the *file's lifecycle and audit*.

### The parallel PSV fan-out — the key build

This is the architecturally interesting part. When a file reaches `PSV`, the Coordinator:
1. Reads the credential checklist from Application Intake (e.g., 11 credentials to verify)
2. Spawns 11 Primary-Source-Verification agent instances **concurrently** (asyncio task group), each scoped to ONE credential and ONE issuing body
3. Each PSV agent has a data allowlist of exactly its one credential — no PSV agent holds the whole provider's PII
4. Gathers all results, writes each (with source + method + timestamp) to the file's audit record
5. Advances to `SCREENING` only when all PSV tasks have returned (or flagged unreachable)

The compression vs. sequential manual verification (weeks → hours) is the headline metric, and it comes from this concurrency.

### Tools (custom Python, scoped per agent)

- **Verification tools** — per issuing body (state board lookup, ABMS, NPDB-shape, DEA, education, employer). In the demo these hit synthetic-response simulators; in a real deployment they'd be the actual issuing-body APIs / secured connectors. Each tool returns a structured verification result with source + method.
- **Sanctions tools** — public OIG exclusion list (real, public), synthetic NPDB-report shape
- **Document parsing** — for the uploaded credential documents (intake)
- **Knowledge retrieval** — ChromaDB collections for the privilege-criteria set and the regulatory-standard set (Joint Commission / NCQA / CMS / VHA 1100.19), with per-agent collection allowlists

### HITL gate — the FastAPI + SQLite promotion gate

Reuses Don Quixote's existing promotion-gate pattern, re-pointed at the privileging decision:
- The Coordinator assembles the committee packet → writes it to the gate
- The gate presents the packet (the "diff preview" analog — here, the full credentialing file with red-flags banner on top) via the web UI
- ntfy push notifies the Professional Standards Board reviewer(s)
- The committee member's decision (approve / deny / defer-for-FPPE / override) is written to the append-only SQLite audit trail with identity + timestamp + reasoning
- No file advances past `BOARD_REVIEW` without a recorded human decision

### Observability — Langfuse

Every agent call, every verification, every state transition is traced in Langfuse end-to-end. Cost per credentialing file is measurable. Same observability discipline as the rest of Don Quixote.

### Security & governance (the compliance-engineering signature)

- **Per-agent capability allowlists** — each agent's tools are explicitly enumerated; no agent can call a tool outside its role
- **Per-agent ChromaDB collection allowlists** — the Privileging Analyst reads the privilege-criteria collection; the Compliance agent reads the regulatory-standard collection; no cross-reading
- **Per-PSV-agent data isolation** — each verification agent sees one credential, not the whole provider file
- **Append-only SQLite audit trail** — survey-defensible, reconstructable end-to-end
- **Cloudflare Tunnel + Zero Trust + Tailscale** — no public ingress; the gate UI is reachable only by authenticated committee members
- **Zero secrets in VCS** — verification API keys (in a real deployment) live in environment/secret storage, regex-validated before every commit

### Deployment

- Docker Compose on bare-metal Ubuntu, per-service resource and capability boundaries (the existing Don Quixote pattern)
- New services: `cp-coordinator`, `cp-psv-worker` (scaled to N), `cp-screening`, `cp-privileging`, `cp-compliance`, `cp-gate` — joining the existing Don Quixote service mesh
- Public GitHub repo (synthetic data only)

---

## What this version demonstrates

- I can architect a queue-driven, state-machine-enforced multi-agent system with parallel fan-out from primitives
- I understand the cognition-vs-coordination split (LangGraph for reasoning, custom bus for lifecycle/audit)
- I build governance in by default — allowlists, isolation, append-only audit, HITL authority
- I instrument everything (Langfuse, cost-per-file, compression metrics)

V1 demonstrates building the architecture from primitives; V2 demonstrates delivering the same architecture in a Microsoft enterprise environment.
