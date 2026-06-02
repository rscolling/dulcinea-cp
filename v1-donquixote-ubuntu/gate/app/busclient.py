"""Minimal async bus client for cp-gate (queue + packet read, decision write)."""

from __future__ import annotations

from typing import Any

import httpx


class BusError(RuntimeError):
    pass


class BusClient:
    def __init__(self, client: httpx.AsyncClient):
        self._c = client

    async def list_files(self) -> list[dict[str, Any]]:
        r = await self._c.get("/files")
        return r.json()

    async def get_packet(self, file_id: str) -> dict[str, Any]:
        r = await self._c.get(f"/files/{file_id}/packet")
        if r.status_code >= 400:
            raise BusError(f"packet {file_id} -> {r.status_code}: {r.text}")
        return r.json()

    async def transition(self, file_id: str, to_state: str, actor: str,
                         reason: str, payload: dict[str, Any]) -> dict[str, Any]:
        r = await self._c.post(
            f"/files/{file_id}/transition",
            json={"to_state": to_state, "actor": actor, "reason": reason, "payload": payload},
        )
        if r.status_code >= 400:
            raise BusError(f"transition {file_id} -> {r.status_code}: {r.text}")
        return r.json()
