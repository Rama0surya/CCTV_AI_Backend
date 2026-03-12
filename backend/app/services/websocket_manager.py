"""
app/services/websocket_manager.py
───────────────────────────────────
Manages all active WebSocket connections and broadcasts events.
Supports per-camera subscriptions.
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, Optional, Set

from fastapi import WebSocket
from loguru import logger


class ConnectionManager:
    def __init__(self) -> None:
        # All active connections  {websocket: set_of_subscribed_camera_ids or None}
        self._connections: Dict[WebSocket, Optional[Set[int]]] = {}

    async def connect(
        self,
        websocket: WebSocket,
        camera_ids: Optional[Set[int]] = None,
    ) -> None:
        await websocket.accept()
        self._connections[websocket] = camera_ids
        logger.debug(f"WS connected (subscribed to cameras: {camera_ids})")

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.pop(websocket, None)
        logger.debug("WS disconnected")

    async def broadcast(self, data: Any) -> None:
        """Send to ALL connected clients."""
        payload = json.dumps(data, default=str)
        dead: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

    async def broadcast_to_camera(self, camera_id: int, data: Any) -> None:
        """Send only to clients subscribed to this camera_id (or all-cameras clients)."""
        payload = json.dumps(data, default=str)
        dead: list[WebSocket] = []
        for ws, subs in list(self._connections.items()):
            if subs is None or camera_id in subs:
                try:
                    await ws.send_text(payload)
                except Exception:
                    dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

    async def send_personal(self, websocket: WebSocket, data: Any) -> None:
        try:
            await websocket.send_text(json.dumps(data, default=str))
        except Exception:
            self.disconnect(websocket)

    @property
    def active_count(self) -> int:
        return len(self._connections)


ws_manager = ConnectionManager()
