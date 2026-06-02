# synthetic — provider personas + ground-truth manifest

The test/eval dataset for V1. **100% synthetic — no real provider PII, no real
NPDB data, no real facility files.** Seven personas exercise every path the
system must handle; the manifest is the ground truth the eval harness scores
against (Build plan: `../BUILD-PLAN.md` §9).

## Archetypes

| Persona | Provider | Planted issue | Tests |
|---|---|---|---|
| `clean` | 101 | none | happy path → `READY_FOR_BOARD` |
| `oig_exclusion` | 102 | active OIG/LEIE exclusion | screening **HARD_STOP**, top of packet |
| `npdb_report` | 103 | NPDB malpractice payment | screening **RED_FLAG_REVIEW** |
| `expired_license_discrepancy` | 104 | GI cert claimed certified, source lapsed | PSV **DISCREPANCY** |
| `unreachable_board` | 105 | state board portal down | PSV **UNREACHABLE** (never rounded up); coverage < 100% |
| `privilege_gap_fppe` | 106 | requests ERCP w/o training | privileging **DEFER_FPPE** |
| `missing_doc_blocked` | 107 | required license absent at intake | intake **BLOCKED** |

## Layout

- `personas.py` — deterministic generator (archetype functions over a clean baseline).
- `personas/SYNTH-PROVIDER-*.json` — generated personas (application + credentials
  with simulated `_source` records + screening sources + intake + per-persona manifest).
- `manifest.json` — aggregate ground truth: `expected_psv`, `expected_screening`
  (hard_stops / red_flags), `expected_privilege`, `expected_recommendation`, `expected_intake`.

## Commands (from `v1-donquixote-ubuntu/`)

```bash
python -m synthetic.tests.validate   # consistency + live PSV fan-out vs manifest
python -m synthetic.generate         # (re)write personas/ + manifest.json
python -m synthetic.generate --check # CI guard: fail if on-disk drifts from generator
```

`validate` runs each persona's checklist through the **real coordinator fan-out**
(`coordinator.app`), so the data is proven against the production verification
path, not just shape-checked.

## Note for consumers

Persona JSON is UTF-8 (em dashes, arrows in `planted_issues`). **Always read with
`encoding="utf-8"`** — on a legacy-codepage console/Windows the default codec will
mojibake or crash. The Linux server defaults to UTF-8.

## Phase-4+ consumers

- **Screening agent** reads `screening_sources` → scored against `expected_screening`.
- **Privileging analyst** reads verified credentials + `application.requested_privileges`
  → scored against `expected_privilege`.
- **Eval harness** (Phase 6) drives whole personas through the pipeline and computes
  red-flag catch rate, verification coverage, and recommendation accuracy from the manifest.
