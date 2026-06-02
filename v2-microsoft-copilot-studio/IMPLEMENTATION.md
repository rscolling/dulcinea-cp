# C&P System — Version 2: Microsoft Enterprise Stack (Copilot Studio + SharePoint + On-Prem)

**Stack:** Microsoft Copilot Studio (agents) + Power Automate (deterministic flows) + SharePoint / Dataverse (data) + Azure OpenAI (reasoning) + on-premises data gateway (legacy/VistA/SQL Server) + Entra ID + Microsoft Purview, all inside the organization's M365 tenant.
**Purpose:** Deliver the same agent team in the Microsoft stack most health systems and large federal health systems *actually run* — no data leaves the tenant boundary.

---

## Why this version exists

Most health systems and large federal health systems run on Microsoft + Epic. They will not deploy a self-hosted Anthropic stack behind their firewall on day one — they deploy inside their existing M365 tenant with their existing governance (Entra, Purview, DLP, data residency). **The agent architecture from Version 1 is identical; the realization is Microsoft-native.** Demonstrating both is the meta-skill: matching the tool to the environment, not falling in love with one stack.

---

## How the shared 7-agent team maps onto the Microsoft stack

### Per-agent reasoning — Copilot Studio agents + Azure OpenAI

Each agent role (see `../agents/`) becomes a **Copilot Studio agent** whose *instructions* are that role's system prompt, with:
- **Azure OpenAI (AOAI)** as the model backend — GPT-4o/GPT-5 deployment inside the tenant's Azure subscription, so no prompt or PHI leaves the boundary
- **Knowledge sources** = SharePoint document libraries (the regulatory-standard set, the privilege-criteria set) instead of ChromaDB collections
- **Actions** = Power Automate flows and custom connectors instead of Python tools
- **Connected agents / multi-agent orchestration** — Copilot Studio's agent-to-agent orchestration handles the hand-offs the BOB message bus handled in V1

### Inter-agent coordination — Copilot Studio orchestration + Power Automate

- The **Credentialing Coordinator** is the primary Copilot Studio agent; the six specialists are connected agents it invokes
- The **state machine** lives in a SharePoint list (or Dataverse table) `CredentialingFiles` with a `Status` column enforced by Power Automate flows — the same `RECEIVED → INTAKE → PSV → SCREENING → PRIVILEGING → FILE_COMPLETE → BOARD_REVIEW → APPROVED/DENIED/DEFERRED_FPPE` lifecycle
- Deterministic steps (move document to library, update status, send notification) are **Power Automate cloud flows**, not LLM calls — keeping the deterministic work deterministic and the LLM reasoning scoped to where judgment is actually needed

### The data layer — SharePoint + Dataverse + on-prem gateway

This is where real-world Microsoft-stack hybrid experience is load-bearing:

- **SharePoint** — the credentialing file lives as a SharePoint list item; uploaded credential documents (diplomas, licenses, CV, references) go in a SharePoint document library with sensitivity labels
- **Dataverse** — structured credential records (one row per credential with verification status, source, date) for relational integrity and Power BI reporting
- **On-premises data gateway** — connects Power Automate / Copilot Studio to **on-prem legacy systems behind the firewall**: VistA, SQL Server provider tables, the existing credentialing system of record. **Data stays on-prem; only query results flow, governed.** This is the standard hybrid on-prem↔cloud pattern with a data gateway.
- **Row-Level Security (RLS)** on the reporting layer — the same RLS-for-PHI discipline from VHA

### Primary-Source Verification — connectors + RPA for legacy

The parallel PSV fan-out is realized as:
- **Custom connectors / HTTP actions** to issuing-body APIs where they exist (ABMS, DEA, some state boards)
- **Power Automate Desktop (RPA)** for issuing bodies that are portal-only with no API — a real-world necessity in credentialing, where many state board verifications are website lookups. RPA bots drive the portal, capture the verification, attach the screenshot/result to the file.
- Power Automate's **parallel branches** run the verifications concurrently, the same compression as V1's asyncio fan-out
- Each verification result writes back to the Dataverse credential record with source + method + timestamp

### Sanctions & red-flag screening

- **OIG exclusion list** — public, via HTTP action
- **NPDB** — in a real deployment, a secured connector to the NPDB query service (NPDB is access-controlled); the demo uses synthetic report shapes
- Results flagged in the file with hard-stops surfaced to the top of the committee packet

### HITL gate — Power Automate Approvals + Teams adaptive cards

The Professional Standards Board / Credentialing Committee decision is realized natively:
- When the file reaches `BOARD_REVIEW`, a **Power Automate Approval** fires
- Committee members receive a **Teams adaptive card** (or Outlook actionable message) with the assembled packet — red-flags banner on top, recommendation, verified credentials with sources, compliance results
- Decision options: Approve privileges / Deny / Defer for FPPE / Override-with-reason
- The decision writes back to the SharePoint file status + the append-only audit (a SharePoint list with versioning + Purview audit logging)
- **No file advances past `BOARD_REVIEW` without a recorded committee decision** — enforced by the flow

### Observability & governance — Purview + Application Insights + Entra

This is the enterprise-governance story, and it's stronger than V1's for a regulated buyer:
- **Microsoft Purview** — DLP policies (no PHI egress), audit logging (every access and action), sensitivity labels on credentialing documents, compliance/eDiscovery for surveys
- **Entra ID** — managed identities for the agents/flows (no stored credentials), RBAC scoping who can see what, conditional access
- **Application Insights** — telemetry on the flows and agent calls
- **Data residency** — everything stays in the tenant; AOAI runs in the tenant's Azure region; the on-prem gateway means legacy PHI never leaves the data center
- **Survey-defensible audit trail** — SharePoint list versioning + Purview audit = reconstructable for Joint Commission / VA survey, in the tools the compliance office already uses

### Deployment

- Solution packaged as a **Power Platform solution** (managed) deployable into the org's tenant
- Environments: Dev → Test → Prod with Power Platform pipelines (the enterprise CI/CD analog)
- Runs entirely inside the customer's M365/Azure boundary — the deployment model a regulated health system will actually accept

---

## What this version demonstrates

- I can deliver an agentic system in the **Microsoft enterprise stack** a regulated buyer actually runs — Copilot Studio, Power Automate, SharePoint, Dataverse, AOAI, on-prem gateway
- I understand **enterprise governance** as the buyer experiences it — Entra managed identities, Purview DLP/audit, data residency, no-egress
- It handles the **real-world messiness** — RPA for portal-only verifications, hybrid on-prem↔cloud, RLS for PHI
- I can make the **deterministic-vs-LLM split** correctly (Power Automate flows for mechanical steps, AOAI reasoning only where judgment is needed) — the cost and reliability discipline enterprises need

Together with V1, the pair shows the same architecture both built from primitives and delivered in a regulated Microsoft environment — the same governance discipline realized two ways.

---

## The V1 ↔ V2 mapping table

| Capability | V1 (Don Quixote / Ubuntu) | V2 (Microsoft enterprise) |
|---|---|---|
| Per-agent reasoning | LangGraph `create_react_agent` + Claude (Sonnet/Opus) | Copilot Studio agent + Azure OpenAI |
| Coordination | Custom FastAPI + SQLite message bus | Copilot Studio orchestration + Power Automate |
| State machine | SQLite, server-enforced | SharePoint/Dataverse status + Power Automate |
| Parallel PSV | asyncio task group | Power Automate parallel branches + RPA for legacy |
| Knowledge | ChromaDB collections (allowlisted) | SharePoint knowledge sources |
| Data | SQLite + filesystem | SharePoint + Dataverse + on-prem gateway |
| HITL gate | FastAPI promotion gate + ntfy | Power Automate Approvals + Teams adaptive card |
| Identity/secrets | Per-agent allowlists, zero secrets in VCS | Entra managed identities, RBAC |
| Compliance/audit | Append-only SQLite audit | Purview audit + SharePoint versioning |
| Observability | Langfuse | Application Insights + Power Platform analytics |
| Deployment | Docker Compose, bare-metal Ubuntu | Power Platform managed solution, in-tenant |
| Data residency | Self-hosted | Stays in customer M365/Azure boundary |

**The architecture is identical. The implementation adapts to the environment. That's the skill.**
