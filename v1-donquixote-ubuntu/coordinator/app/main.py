"""cp-coordinator — Credentialing Coordinator service (Phase 2 spike).

Exposes the parallel PSV fan-out over HTTP. Talks to cp-bus via CP_BUS_URL.

  GET  /health
  POST /demo  — run the built-in synthetic provider through intake -> PSV -> SCREENING
  POST /run   — run a caller-supplied {provider, requested_privileges, checklist}
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI
from pydantic import BaseModel, Field

from .busclient import BusClient
from .coordinator import run_case, run_credentialing
from . import fixtures

CP_BUS_URL = os.environ.get("CP_BUS_URL", "http://localhost:8120")

app = FastAPI(title="cp-coordinator", version="0.1.0")


@asynccontextmanager
async def _bus() -> Any:
    async with httpx.AsyncClient(base_url=CP_BUS_URL, timeout=30.0) as client:
        yield BusClient(client)


class RunRequest(BaseModel):
    provider: str
    requested_privileges: list[str] = Field(default_factory=list)
    checklist: list[dict[str, Any]]
    max_concurrency: int | None = None


class CaseRequest(BaseModel):
    """A full case — the persona-shaped payload the whole pipeline consumes."""
    provider: str
    application: dict[str, Any]
    credentials: list[dict[str, Any]]
    screening_sources: dict[str, Any] = Field(default_factory=dict)
    intake: dict[str, Any] = Field(default_factory=dict)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "cp-coordinator", "bus": CP_BUS_URL}


@app.post("/demo")
async def demo() -> dict:
    """Full pipeline on the built-in 11-credential sample.

    The sample carries a planted discrepancy + an unreachable board (it is the
    spike fixture), so it exercises the messy path and returns DEFER. For the
    full clean/flag matrix, drive the synthetic personas through POST /case.
    """
    clean_case = {
        "provider": fixtures.PROVIDER,
        "application": {"name": "Demo Provider", "requested_privileges": fixtures.REQUESTED_PRIVILEGES},
        "credentials": fixtures.CHECKLIST,
        "screening_sources": {
            "npdb": {"reachable": True, "report": None},
            "oig_leie": {"reachable": True, "excluded": False},
            "state_actions": [], "malpractice": [],
        },
        "intake": {},
    }
    async with _bus() as bus:
        return await run_case(bus, clean_case)


@app.post("/run")
async def run(req: RunRequest) -> dict:
    """PSV-only fan-out (Phase 2 entry — kept for the spike)."""
    async with _bus() as bus:
        return await run_credentialing(
            bus,
            provider=req.provider,
            checklist=req.checklist,
            requested_privileges=req.requested_privileges,
            max_concurrency=req.max_concurrency or 20,
        )


@app.post("/case")
async def case(req: CaseRequest) -> dict:
    """Full pipeline: intake -> PSV -> screening -> privileging -> compliance."""
    async with _bus() as bus:
        return await run_case(bus, req.model_dump())
