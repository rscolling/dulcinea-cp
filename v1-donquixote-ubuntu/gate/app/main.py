"""cp-gate — the HITL committee gate (FastAPI).

Presents the committee packet and captures the privileging decision. The bus
enforces that no file leaves BOARD_REVIEW without a recorded committee identity
+ reasoning — this service is the UI + the decision relay, not the authority.

  GET  /                       review queue (BOARD_REVIEW files)
  GET  /files/{id}             the packet + decision form
  POST /files/{id}/decide      record the committee decision
  GET  /health
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any, Optional

import httpx
from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from .busclient import BusClient, BusError
from .decide import DecisionError, submit_decision
from .render import render_packet, render_queue

CP_BUS_URL = os.environ.get("CP_BUS_URL", "http://localhost:8120")

app = FastAPI(title="cp-gate", version="0.1.0")


@asynccontextmanager
async def _bus() -> Any:
    async with httpx.AsyncClient(base_url=CP_BUS_URL, timeout=30.0) as client:
        yield BusClient(client)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "cp-gate", "bus": CP_BUS_URL}


@app.get("/", response_class=HTMLResponse)
async def queue() -> str:
    async with _bus() as bus:
        return render_queue(await bus.list_files())


@app.get("/files/{file_id}", response_class=HTMLResponse)
async def packet(file_id: str) -> str:
    async with _bus() as bus:
        return render_packet(await bus.get_packet(file_id))


@app.post("/files/{file_id}/decide")
async def decide(
    file_id: str,
    decision: str = Form(...),
    decided_by: str = Form(...),
    reasoning: str = Form(...),
    override: Optional[str] = Form(None),
    conditions: Optional[str] = Form(None),
):
    async with _bus() as bus:
        try:
            await submit_decision(
                bus, file_id, decision=decision, decided_by=decided_by,
                reasoning=reasoning, override=bool(override), conditions=conditions,
            )
        except DecisionError as e:
            return JSONResponse(status_code=422, content={"error": "invalid_decision", "detail": str(e)})
        except BusError as e:
            return JSONResponse(status_code=409, content={"error": "bus_rejected", "detail": str(e)})
    # Back to the packet, which now shows the recorded decision.
    return RedirectResponse(url=f"/files/{file_id}", status_code=303)
