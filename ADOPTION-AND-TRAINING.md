# C&P System — Staff Adoption & Training Plan

**Why this document exists:** A credentialing & privileging multi-agent system that the Medical Staff Office doesn't trust or use is a failed project, no matter how good the architecture. Adoption is the deliverable, not an afterthought. This plan is built on Lean Systems Design / DMAIC discipline (instructor-taught) and the same staged-rollout pattern proven in the field: canary user → punch holes → iterate → ongoing audit + flag loop.

**The commercial point:** the system only delivers ROI if the staff actually use it. The training/adoption layer is what converts a working system into a productive one. This is the difference between "I built an agent team" and "I made provider onboarding measurably faster" — the second is what an enterprise buys.

---

## Principle: adoption is designed alongside the system, not after it

Training is not a phase that starts at go-live. It is designed in parallel with the agents, because the system's *shape* must respect how the staff actually work. DMAIC frame:

- **Define** — what does "adopted" mean? (Staff use it for real files, trust the verifications, file-completion time drops, override rate falls over time.)
- **Measure** — baseline the current manual process: actual file-completion time, where the toil is, where errors happen.
- **Analyze** — observe the *real* workflow, not the SOP. The official process and the actual process always differ; the coordinators know where the gaps and workarounds are.
- **Improve** — deploy the system + train, staged.
- **Control** — ongoing audit, flag-for-review loop, adoption metrics.

---

## Phase 0 — Discovery (before any training or even final design)

Shadow the credentialing coordinators doing real files. Map the *actual* workflow:
- Which verifications are API'd vs. portal-lookups vs. phone calls?
- Where do files actually stall (waiting on the provider? on a slow board? on committee scheduling?)
- What workarounds have the staff invented that the official SOP doesn't mention?
- What does the Medical Staff Office leadership measure today, and what do they wish they could measure?

This observation determines what the system must respect and predicts where adoption friction will land. It also signals to the staff that they're being *worked with*, not *replaced* — which starts trust before training even begins.

---

## Reframe the fear — first thing, every audience

Credentialing specialists will assume the AI is here to replace them. Name it and dismiss it in the opening of every session:

> "This does not replace you. It removes the parts of your job you like least — chasing documents, re-keying data, sitting on hold with a state board portal. It does the toil so you can do the judgment: the exceptions, the discrepancies, the provider relationships, the committee prep. You move up, not out."

If this isn't said up front and made true, adoption dies quietly — staff will find reasons the tool "doesn't work" rather than admit they're protecting their role. (Same disclaim-the-silent-worry move that earns trust in any rollout.)

---

## Role-based training tracks

Not one generic class. Each audience has a different relationship to the system.

### Track 1 — Credentialing Coordinators / Specialists (primary users; biggest behavior change)
**From:** manual verifiers chasing every credential.
**To:** exception-handlers and verification auditors.
- How the system fans out parallel verification and what it produces (VERIFIED / DISCREPANCY / UNREACHABLE)
- **How to audit any verification back to its primary source in one click** — the trust mechanism (see below)
- How to handle the exceptions the system surfaces: a DISCREPANCY to resolve, an UNREACHABLE credential to chase manually, a flagged work-history gap
- How to use the flag-for-review tool when they think the system is wrong
- Hands-on with synthetic files before touching real ones

### Track 2 — Professional Standards Board / Credentialing Committee (the HITL approvers)
**Short and respectful of their time — they're busy clinicians.**
- The new committee packet: red-flag banner on top, recommendation, verified credentials with sources, privilege-by-privilege analysis
- How to drill from any conclusion to its source (verify, don't just trust)
- The decision options: GRANT / GRANT WITH FPPE / DEFER / DENY / OVERRIDE
- That OVERRIDE is expected and valued — their disagreement is captured and improves the system
- That the privileging authority is still entirely theirs — the system assembles, they decide

### Track 3 — Compliance / Accreditation staff (the audit consumers)
**This is their dream feature — train it as a win, not a burden.**
- How to pull a survey-ready audit trail for any file (Joint Commission / VA survey)
- How the append-only trail proves PSV completeness, NPDB query, privilege-to-competency linkage
- How to demonstrate the decision authority chain to a surveyor

### Track 4 — Medical Staff Office leadership (oversight)
- The adoption + throughput dashboards (file-completion time, override rate trend, verification coverage)
- How to read the system's confidence flags and exception queue
- How to sponsor the change with their staff (leadership air-cover matters)

---

## Trust through transparency — the core of coordinator training

Credentialing staff carry real liability — their facility's accreditation and the safety of privileging decisions ride on verifications being genuinely primary-source. They cannot be asked to *blindly* trust an AI "VERIFIED" stamp. So the training inverts the usual "trust the tool" message:

> "Don't trust it. Verify it. Every single verification traces to its source in one click — the issuing body, the method, the date. When you spot-check and it holds up, your trust is earned, not assigned. And when it's ever wrong, you flag it, and we fix the system."

Trust built on auditability is durable. Trust built on "the vendor said it works" collapses the first time something looks off. This is also exactly what an accreditor wants to see — staff who verify, not staff who rubber-stamp.

---

## Staged rollout (the proven pattern)

1. **Canary — one detail-oriented coordinator.** The most skeptical, most precise person in the office. Give them synthetic files and ask them to *break it* — find where it's wrong. Their findings drive iteration.
2. **Iterate** until that coordinator will vouch for it to their peers. This is the gate — not a calendar date, a person's earned confidence.
3. **Peer expansion.** The canary coordinator becomes the first internal advocate. Peer trust spreads adoption faster than any top-down mandate in a credentialing office.
4. **Full office**, with the canary + train-the-trainer cohort as ongoing support.
5. **Re-credentialing cycle** — prove it on the recurring workload, not just new providers.

---

## Train-the-trainer (sustainable internal capability)

Don't become the permanent dependency. Certify one or two coordinators as internal experts who own ongoing onboarding and first-line questions — a standard train-the-trainer model for building durable internal capability. The system survives the consultant leaving.

---

## Ongoing adoption mechanics (Control phase)

- **Flag-for-review tool** — any staff member can challenge any AI output. Each flag feeds root-cause analysis: was it a prompt issue, a verification-source issue, a criteria gap? Fixes tune the agents.
- **Periodic audit** — sample agentic outputs on a schedule; confirm verifications hold, confirm privilege matches are sound. Both a quality control and an accreditation-readiness practice.
- **Override-rate tracking** — a falling committee override rate over time is the clearest signal that the system is earning trust and improving. A rising one is an early warning to investigate.
- **Feedback loop is the adoption engine** — staff who see their flags actually change the system stay engaged; staff who feel ignored revert to manual.

---

## Adoption metrics (measure adoption, not just deployment)

| Metric | Why it matters |
|---|---|
| **File-completion time** (vs. manual baseline) | The headline ROI — is onboarding actually faster? |
| **Staff usage rate** | Are they using it for real files, or quietly working around it? |
| **Verification spot-check pass rate** | Is trust earned (staff check and it holds)? |
| **Committee override rate trend** | Falling = trust + accuracy improving |
| **Flag-for-review volume + resolution time** | Is the feedback loop alive and responsive? |
| **Survey-readiness** (audit completeness) | The compliance win |
| **Provider onboarding lead time** | The business outcome leadership actually cares about |

"It's deployed" is not success. "Provider onboarding dropped from N weeks to M days, staff trust it, and the override rate is falling" is success.
