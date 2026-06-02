# cp-bus — credentialing-file lifecycle service

The spine of V1. FastAPI + SQLite. Owns the credentialing file's state machine
and the append-only audit trail. Modeled on the Don Quixote message bus,
re-derived here so this repo stands alone. (Build plan: `../BUILD-PLAN.md` §5.)

## State machine (server-enforced)

```
RECEIVED → INTAKE → PSV → SCREENING → PRIVILEGING → FILE_COMPLETE → BOARD_REVIEW
                                                          → (APPROVED | DENIED | DEFERRED_FPPE) → CLOSED
```

`INTAKE` and `SCREENING` may divert to `BLOCKED` (intake gap / `UNABLE_TO_SCREEN`)
and resume once resolved. Any transition not in `VALID_TRANSITIONS` is rejected.

## Invariants enforced here (not by callers)

- **HITL gate** — leaving `BOARD_REVIEW` to a decision requires `actor="committee"`
  plus `decided_by` and `reasoning` in the payload. An agent cannot grant.
- **Auto-close** — a recorded decision auto-advances the file to `CLOSED`; it is
  never left stuck in a decided-but-open state.
- **Append-only audit** — `audit_entries` UPDATE/DELETE raise at the SQLite-trigger
  level. Corrections are new rows referencing the prior `seq`.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET  | `/health` | liveness |
| POST | `/files` | create a file (→ `RECEIVED`) |
| GET  | `/files` | list files |
| GET  | `/files/{id}` | current state |
| POST | `/files/{id}/transition` | advance state (enforced) |
| POST | `/files/{id}/audit` | append a non-transition event (PSV result, screening, …) |
| GET  | `/files/{id}/audit` | full ordered trail |
| GET  | `/files/{id}/packet` | committee-packet raw materials, reconstructed from the trail |

## Run locally

```bash
cd v1-donquixote-ubuntu/bus
pip install -r requirements.txt
CP_BUS_DB=./cp_bus.sqlite uvicorn app.main:app --port 8120
# curl http://localhost:8120/health
```

## Smoke test (no server needed)

```bash
cd v1-donquixote-ubuntu
pip install -r bus/requirements.txt httpx
python -m bus.tests.smoke
```

Walks a file end-to-end and asserts: illegal transition rejected, HITL gate
(agent blocked / incomplete decision rejected / valid decision auto-closes),
audit gap-free + append-only.

## Deploy (on Don Quixote)

```bash
docker network create agent-net   # one-time, if missing
docker compose -f v1-donquixote-ubuntu/docker-compose.yml up -d cp-bus
```
