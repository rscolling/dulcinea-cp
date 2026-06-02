"""Thin async client for cp-bus.

Wraps an httpx.AsyncClient (already configured with the bus base_url). The same
client works over the network (CP_BUS_URL=http://cp-bus:8120) and in-process via
httpx ASGITransport (used by the spike test, no running server needed).
"""

from __future__ import annotations

from typing import Any, Optional

import httpx


class BusError(RuntimeError):
    pass


class BusClient:
    def __init__(self, client: httpx.AsyncClient):
        self._c = client

    async def _post(self, path: str, json: dict) -> dict:
        r = await self._c.post(path, json=json)
        if r.status_code >= 400:
            raise BusError(f"{path} -> {r.status_code}: {r.text}")
        return r.json()

    async def create_file(self, provider: str, requested_privileges: list[str]) -> dict:
        return await self._post(
            "/files",
            {"provider": provider, "requested_privileges": requested_privileges, "actor": "cp-coordinator"},
        )

    async def transition(
        self,
        file_id: str,
        to_state: str,
        actor: str,
        reason: Optional[str] = None,
        payload: Optional[dict[str, Any]] = None,
    ) -> dict:
        return await self._post(
            f"/files/{file_id}/transition",
            {"to_state": to_state, "actor": actor, "reason": reason, "payload": payload or {}},
        )

    async def append_audit(
        self,
        file_id: str,
        actor: str,
        event_type: str,
        payload: dict[str, Any],
        references_seq: Optional[int] = None,
    ) -> dict:
        return await self._post(
            f"/files/{file_id}/audit",
            {"actor": actor, "event_type": event_type, "payload": payload, "references_seq": references_seq},
        )

    async def get_file(self, file_id: str) -> dict:
        r = await self._c.get(f"/files/{file_id}")
        return r.json()

    async def get_audit(self, file_id: str) -> dict:
        r = await self._c.get(f"/files/{file_id}/audit")
        return r.json()
