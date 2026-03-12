"""
app/api/v1/endpoints/websocket.py
───────────────────────────────────
Real-time WebSocket endpoint.

Connect:  ws://host/api/v1/ws?token=<jwt>&cameras=1,2,3
Events pushed:
  - alert      – new alert fired
  - detection  – new detection
  - status     – camera status change
  - heartbeat  – keep-alive ping
"""
from __future__ import annotations

import asyncio
import json
from typing import Optional, Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from loguru import logger

from app.core.security import decode_token
from app.services.websocket_manager import ws_manager

router = APIRouter(tags=["WebSocket"])


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token: Optional[str] = Query(default=None),
    cameras: Optional[str] = Query(default=None),  # "1,2,3"
):
    # Auth via JWT query param
    if not token:
        await websocket.close(code=4001, reason="Missing token")
        return

    try:
        decode_token(token)
    except Exception:
        await websocket.close(code=4003, reason="Invalid token")
        return

    camera_ids: Optional[Set[int]] = None
    if cameras:
        try:
            camera_ids = {int(c) for c in cameras.split(",") if c.strip()}
        except ValueError:
            pass

    await ws_manager.connect(websocket, camera_ids)
    logger.info(f"WS client connected (cameras={camera_ids}, total={ws_manager.active_count})")

    try:
        # Send a welcome message
        await ws_manager.send_personal(websocket, {
            "type": "connected",
            "message": "Real-time CCTV feed active",
            "subscribed_cameras": list(camera_ids) if camera_ids else "all",
        })

        # Heartbeat loop
        from app.core.config import settings

        async def heartbeat():
            while True:
                await asyncio.sleep(settings.WS_HEARTBEAT_INTERVAL)
                try:
                    await ws_manager.send_personal(websocket, {"type": "heartbeat"})
                except Exception:
                    break

        heartbeat_task = asyncio.create_task(heartbeat())

        while True:
            # Wait for client messages (e.g. subscribe to different cameras)
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
                if msg.get("type") == "subscribe":
                    new_cams = msg.get("cameras", [])
                    ws_manager._connections[websocket] = set(new_cams)
                    await ws_manager.send_personal(websocket, {
                        "type": "subscribed",
                        "cameras": new_cams,
                    })
            except json.JSONDecodeError:
                pass

    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
        logger.info(f"WS client disconnected (total={ws_manager.active_count})")
    except Exception as exc:
        logger.error(f"WS error: {exc}")
        ws_manager.disconnect(websocket)
