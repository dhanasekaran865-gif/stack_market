from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, Optional, Set

from fastapi import WebSocket

logger = logging.getLogger("stack_market.ws")


class ConnectionManager:
    """Thread-safe WebSocket room manager supporting group isolation, admin, public, and demo channels."""

    def __init__(self) -> None:
        self._channels: Dict[str, Set[WebSocket]] = {}
        self._meta: Dict[WebSocket, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, channels: Set[str], meta: Dict[str, Any]) -> None:
        await websocket.accept()
        async with self._lock:
            self._meta[websocket] = meta
            for ch in channels:
                self._channels.setdefault(ch, set()).add(websocket)

    async def disconnect(self, websocket: WebSocket) -> Optional[Dict[str, Any]]:
        async with self._lock:
            meta = self._meta.pop(websocket, None)
            empty_keys = []
            for ch, conns in self._channels.items():
                conns.discard(websocket)
                if not conns:
                    empty_keys.append(ch)
            for k in empty_keys:
                self._channels.pop(k, None)
            return meta

    async def _cleanup_dead_sockets(self, dead: list[WebSocket]) -> None:
        if not dead:
            return
        affected_team_groups: Set[int] = set()
        for ws in dead:
            meta = await self.disconnect(ws)
            if meta and meta.get("role") == "team" and meta.get("group_id") is not None:
                affected_team_groups.add(int(meta["group_id"]))
        for gid in affected_team_groups:
            count = await self.connected_teams_count(gid)
            await self.broadcast_many(
                {"admin", f"admin:group:{gid}"},
                "presence_updated",
                {"group_id": gid, "connected_teams": count},
            )

    async def _send_with_timeout(self, ws: WebSocket, payload: str, timeout: float = 2.0) -> bool:
        try:
            await asyncio.wait_for(ws.send_text(payload), timeout=timeout)
            return True
        except Exception:
            return False

    async def broadcast(self, channel: str, event: str, data: Any) -> None:
        payload = json.dumps({"event": event, "data": data}, default=str)
        async with self._lock:
            targets = list(self._channels.get(channel, set()))
        if not targets:
            return
        results = await asyncio.gather(*(self._send_with_timeout(ws, payload) for ws in targets))
        dead = [ws for ws, ok in zip(targets, results) if not ok]
        await self._cleanup_dead_sockets(dead)

    async def broadcast_many(self, channels: Set[str], event: str, data: Any) -> None:
        seen: Set[WebSocket] = set()
        async with self._lock:
            for ch in channels:
                seen.update(self._channels.get(ch, set()))
        if not seen:
            return
        targets = list(seen)
        payload = json.dumps({"event": event, "data": data}, default=str)
        results = await asyncio.gather(*(self._send_with_timeout(ws, payload) for ws in targets))
        dead = [ws for ws, ok in zip(targets, results) if not ok]
        await self._cleanup_dead_sockets(dead)

    async def send_to_team(self, team_id: int, event: str, data: Any) -> None:
        await self.broadcast(f"team:{team_id}", event, data)

    async def connected_teams_count(self, group_id: Optional[int] = None) -> int:
        async with self._lock:
            team_ids: Set[int] = set()
            for meta in self._meta.values():
                if meta.get("role") == "team":
                    if group_id is None or meta.get("group_id") == group_id:
                        tid = meta.get("id")
                        if tid is not None:
                            team_ids.add(int(tid))
            return len(team_ids)


ws_manager = ConnectionManager()
demo_ws_manager = ConnectionManager()
