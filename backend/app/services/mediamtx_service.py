"""
app/services/mediamtx_service.py
──────────────────────────────────
Manages MediaMTX paths via its REST API (port 9997).

Responsibilities:
  - Register / update / remove camera paths when cameras are added/changed
  - Translate camera stream_url + stream_type into the correct MediaMTX source
  - Provide stream URLs for WebRTC, HLS, and RTSP output
  - Sync all active cameras on startup
  - Query path status (is anyone watching? bytes sent?)

MediaMTX API base: http://localhost:9997/v3
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx
from loguru import logger

from app.core.config import settings


# ── Config ────────────────────────────────────────────────────────────────────

MTX_API_BASE = "http://localhost:9997/v3"
MTX_HLS_BASE = "http://localhost:8888"
MTX_WEBRTC_BASE = "http://localhost:8889"
MTX_RTSP_BASE = "rtsp://localhost:8554"

_client: Optional[httpx.AsyncClient] = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(base_url=MTX_API_BASE, timeout=10.0)
    return _client


def camera_path_name(camera_id: int) -> str:
    """Consistent MediaMTX path name for a camera."""
    return f"camera_{camera_id}"


def build_source_url(stream_type: str, stream_url: str) -> str:
    """
    Translate our camera stream_type + stream_url into a MediaMTX source value.

    MediaMTX source field accepts:
      rtsp://...   → proxied RTSP
      http://...m3u8 → HLS pull
      rtmp://...   → RTMP pull
    FTP images are NOT streamable as video – we keep them as snapshot-only
    and return empty string so MediaMTX skips them.
    """
    st = stream_type.lower()

    if st == "rtsp":
        return stream_url  # already rtsp://

    elif st == "hls":
        # Must be a .m3u8 URL
        if not stream_url.endswith(".m3u8"):
            return stream_url + "/index.m3u8"
        return stream_url

    elif st == "rtmp":
        return stream_url

    elif st == "http":
        # Treat as HLS if ends with .m3u8
        if ".m3u8" in stream_url:
            return stream_url
        # Otherwise try as RTSP-over-HTTP (less common)
        return stream_url

    elif st == "ftp":
        # FTP is for periodic JPEG snapshots – not a continuous video stream.
        # We return empty string; MediaMTX won't be used for this camera's live view.
        return ""

    elif st == "webcam":
        # Local device – not remote-accessible via MediaMTX in server mode
        return stream_url

    return stream_url


# ── Path CRUD ─────────────────────────────────────────────────────────────────

async def add_path(camera_id: int, stream_type: str, stream_url: str) -> bool:
    """Register a camera as a MediaMTX path."""
    source = build_source_url(stream_type, stream_url)
    if not source:
        logger.info(f"Camera {camera_id} ({stream_type}) skipped in MediaMTX (no video stream)")
        return False

    path_name = camera_path_name(camera_id)
    payload = {
        "source": source,
        "sourceOnDemand": True,
        "sourceOnDemandStartTimeout": "10s",
        "sourceOnDemandCloseAfter": "10s",
        "maxReaders": 50,
    }

    try:
        client = _get_client()
        # Use add endpoint (creates or replaces)
        r = await client.post(f"/config/paths/add/{path_name}", json=payload)
        if r.status_code in (200, 201):
            logger.info(f"MediaMTX path added: {path_name} → {source}")
            return True
        elif r.status_code == 400 and "already exists" in r.text:
            # Already exists – patch it
            return await update_path(camera_id, stream_type, stream_url)
        else:
            logger.warning(f"MediaMTX add_path failed ({r.status_code}): {r.text}")
            return False
    except Exception as exc:
        logger.error(f"MediaMTX add_path error for camera {camera_id}: {exc}")
        return False


async def update_path(camera_id: int, stream_type: str, stream_url: str) -> bool:
    """Update an existing MediaMTX path (PATCH)."""
    source = build_source_url(stream_type, stream_url)
    if not source:
        return await remove_path(camera_id)

    path_name = camera_path_name(camera_id)
    try:
        client = _get_client()
        r = await client.patch(f"/config/paths/patch/{path_name}", json={"source": source})
        if r.status_code in (200, 204):
            logger.info(f"MediaMTX path updated: {path_name}")
            return True
        logger.warning(f"MediaMTX update_path failed ({r.status_code}): {r.text}")
        return False
    except Exception as exc:
        logger.error(f"MediaMTX update_path error: {exc}")
        return False


async def remove_path(camera_id: int) -> bool:
    """Remove a camera path from MediaMTX."""
    path_name = camera_path_name(camera_id)
    try:
        client = _get_client()
        r = await client.delete(f"/config/paths/delete/{path_name}")
        if r.status_code in (200, 204, 404):
            logger.info(f"MediaMTX path removed: {path_name}")
            return True
        logger.warning(f"MediaMTX remove_path failed ({r.status_code}): {r.text}")
        return False
    except Exception as exc:
        logger.error(f"MediaMTX remove_path error: {exc}")
        return False


# ── Path Status ───────────────────────────────────────────────────────────────

async def get_path_status(camera_id: int) -> Optional[Dict[str, Any]]:
    """Query live status of a path (readers, bytes, source state)."""
    path_name = camera_path_name(camera_id)
    try:
        client = _get_client()
        r = await client.get(f"/paths/get/{path_name}")
        if r.status_code == 200:
            return r.json()
        return None
    except Exception:
        return None


async def list_all_paths() -> List[Dict[str, Any]]:
    """List all active MediaMTX paths."""
    try:
        client = _get_client()
        r = await client.get("/paths/list")
        if r.status_code == 200:
            return r.json().get("items", [])
        return []
    except Exception:
        return []


async def get_webrtc_sessions() -> List[Dict[str, Any]]:
    """List active WebRTC reader sessions."""
    try:
        client = _get_client()
        r = await client.get("/webrtcsessions/list")
        if r.status_code == 200:
            return r.json().get("items", [])
        return []
    except Exception:
        return []


async def get_hls_muxers() -> List[Dict[str, Any]]:
    """List active HLS muxers."""
    try:
        client = _get_client()
        r = await client.get("/hlsmuxers/list")
        if r.status_code == 200:
            return r.json().get("items", [])
        return []
    except Exception:
        return []


# ── Stream URL Helpers ────────────────────────────────────────────────────────

def get_stream_urls(camera_id: int, stream_type: str) -> Dict[str, Optional[str]]:
    """
    Return all browser-accessible URLs for a camera.

    WebRTC: lowest latency (~100–300ms) — best for Live View page
    HLS:    higher latency (~2–5s)      — best for recordings / compatibility
    RTSP:   raw stream for VLC/FFmpeg
    """
    if stream_type.lower() == "ftp":
        # FTP cameras only support snapshots, not streaming
        return {
            "webrtc": None,
            "hls": None,
            "rtsp": None,
            "webrtc_iframe": None,
            "hls_m3u8": None,
            "protocol": "snapshot_only",
        }

    path_name = camera_path_name(camera_id)
    mtx_host = settings.MEDIAMTX_HOST

    return {
        "webrtc": f"http://{mtx_host}:{settings.MEDIAMTX_WEBRTC_PORT}/{path_name}",
        "webrtc_iframe": f"http://{mtx_host}:{settings.MEDIAMTX_WEBRTC_PORT}/{path_name}",
        "hls": f"http://{mtx_host}:{settings.MEDIAMTX_HLS_PORT}/{path_name}/index.m3u8",
        "hls_page": f"http://{mtx_host}:{settings.MEDIAMTX_HLS_PORT}/{path_name}",
        "rtsp": f"rtsp://{mtx_host}:{settings.MEDIAMTX_RTSP_PORT}/{path_name}",
        "protocol": "webrtc+hls",
    }


# ── Startup Sync ──────────────────────────────────────────────────────────────

async def sync_all_cameras() -> None:
    """
    Called at app startup – registers all active cameras in MediaMTX.
    Retries up to 5 times if MediaMTX isn't ready yet.
    """
    from app.db.database import AsyncSessionLocal
    from app.models.camera import Camera
    from sqlalchemy import select

    for attempt in range(1, 6):
        try:
            client = _get_client()
            r = await client.get("/paths/list")
            if r.status_code == 200:
                break
        except Exception:
            pass
        logger.info(f"Waiting for MediaMTX to start... (attempt {attempt}/5)")
        await asyncio.sleep(3)
    else:
        logger.warning("MediaMTX not reachable on startup – stream URLs will be unavailable")
        return

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Camera).where(Camera.is_active == True))
        cameras = result.scalars().all()

    success = 0
    for cam in cameras:
        ok = await add_path(cam.id, cam.stream_type.value, cam.stream_url)
        if ok:
            success += 1

    logger.info(f"MediaMTX sync complete: {success}/{len(cameras)} cameras registered")


async def shutdown() -> None:
    global _client
    if _client and not _client.is_closed:
        await _client.aclose()
