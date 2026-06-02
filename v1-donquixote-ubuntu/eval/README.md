# eval — metrics harness

Runs the full synthetic persona set through the real pipeline (bus + coordinator
+ gate, in-process) and emits the metrics table (BUILD-PLAN §2). Scores
every result against the manifest ground truth and reconstructs each file's
timeline from the append-only audit trail.

## Run

```bash
cd v1-donquixote-ubuntu
python -m eval.harness          # writes eval/RESULTS.md and prints it
python -m eval.harness --print  # stdout only, no file write
```

The harness asserts **planted-issue catch rate = 100%** and **audit completeness
= 100%**, so it doubles as an end-to-end regression gate (non-zero exit on
regression).

## Metrics

| Metric | How it's computed |
|---|---|
| Planted-issue catch rate | system recommendation + screening flags vs. manifest, over personas with planted issues |
| Recommendation accuracy | recommendation == manifest `expected_recommendation`, all personas |
| Audit completeness | every expected stage event present to reconstruct the file from the trail |
| PSV parallelization gain | sequential-equivalent vs. parallel-actual time (from the PSV metrics in the trail) |
| Verification coverage | % credentials primary-source verified (from the compliance check) |
| File-completion time | received → FILE_COMPLETE, from audit-entry timestamps |
| Cost per file | n/a in deterministic V1 — attaches with the Claude reasoning drop-in |

## Observability

There is no separate telemetry store in V1: **per-stage timing is derived from
the append-only audit trail's timestamps.** The record that makes the file
survey-defensible is the same record that measures it. Langfuse is the documented
drop-in for richer tracing and per-call cost accounting once the Claude reasoning
layer replaces the deterministic agents — it attaches at the same agent-call
seam. (Set `LANGFUSE_PUBLIC_KEY`/`LANGFUSE_SECRET_KEY` to activate that path.)

See `RESULTS.md` for the latest generated table.
