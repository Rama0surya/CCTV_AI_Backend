"""
app/api/v1/endpoints/stream.py
───────────────────────────────
Stream-related endpoints:

  POST /stream/auth          – MediaMTX auth callback (verifies JWT)
  GET  /stream/{camera_id}   – Returns WebRTC / HLS URLs for a camera
  GET  /stream/status        – All active MediaMTX paths + reader counts
  POST /stream/{camera_id}/enable   – Register camera in MediaMTX
  DELETE /stream/{camera_id}/disable – Remove camera from MediaMTX
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.deps import get_current_active_user, require_operator, require_viewer
from app.core.security import decode_token
from app.db.database import get_db
from app.models.camera import Camera
from app.models.user import User, UserRole
from app.services import mediamtx_service as mtx

router = APIRouter(prefix="/stream", tags=["Streaming"])


# ── MediaMTX Auth Callback ────────────────────────────────────────────────────

@router.post("/auth", include_in_schema=False)
async def mediamtx_auth_callback(request: Request, db: AsyncSession = Depends(get_db)):
    """
    Called by MediaMTX for every publish/read action.
    Body: { user, password, ip, action, path, protocol, id, query }
    Returns 200 to allow, 401/403 to deny.

    Our convention: the JWT token is passed as the 'password' field,
    OR as ?token=<jwt> in the query string.
    """
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid request body")

    action = body.get("action", "")
    path_name = body.get("path", "")
    query = body.get("query", "")
    token = body.get("password", "") or ""

    # Extract token from query string if not in password field
    if not token and "token=" in query:
        for part in query.split("&"):
            if part.startswith("token="):
                token = part[6:]
                break

    # Allow unauthenticated reads if camera is public (no token needed for HLS/WebRTC)
    # For production you'd enforce this. We allow reads by default for the dashboard.
    if action in ("read", "playback"):
        if not token:
            return {"ok": True}  # Allow public read for browser players

    if not token:
        raise HTTPException(status_code=401, detail="No token provided")

    try:
        payload = decode_token(token)
        user_id = int(payload.get("sub", 0))
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")

    # Verify user + camera access
    result = await db.execute(select(User).where(User.id == user_id, User.is_active == True))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=403, detail="User not found or inactive")

    # Parse camera ID from path name (format: camera_<id>)
    if path_name.startswith("camera_"):
        try:
            camera_id = int(path_name.split("_", 1)[1])
            if (
                user.role not in (UserRole.SUPERADMIN, UserRole.ADMIN)
                and user.camera_access is not None
                and camera_id not in user.camera_access
            ):
                raise HTTPException(status_code=403, detail="No access to this camera")
        except (ValueError, IndexError):
            pass

    return {"ok": True}


# ── Stream URL Info ───────────────────────────────────────────────────────────

@router.get("/{camera_id}/urls")
async def get_stream_urls(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """
    Return all browser-playable stream URLs for a camera.
    Frontend uses these to embed <video> or <iframe> tags.
    """
    # Access check
    if (
        current_user.role not in (UserRole.SUPERADMIN, UserRole.ADMIN)
        and current_user.camera_access is not None
        and camera_id not in current_user.camera_access
    ):
        raise HTTPException(status_code=403)

    result = await db.execute(select(Camera).where(Camera.id == camera_id, Camera.is_active == True))
    cam = result.scalar_one_or_none()
    if not cam:
        raise HTTPException(404, detail="Camera not found")

    urls = mtx.get_stream_urls(camera_id, cam.stream_type.value)
    path_status = await mtx.get_path_status(camera_id)

    readers = 0
    source_state = "unknown"
    if path_status:
        readers = path_status.get("readers", 0) if isinstance(path_status.get("readers"), int) else 0
        source_state = path_status.get("source", {}).get("type", "unknown") if isinstance(path_status.get("source"), dict) else "unknown"

    return {
        "camera_id": camera_id,
        "camera_name": cam.name,
        "stream_type": cam.stream_type.value,
        "status": cam.status.value,
        "urls": urls,
        "active_readers": readers,
        "source_state": source_state,
        # Recommended protocol for frontend to use
        "recommended": "webrtc" if cam.stream_type.value != "ftp" else "snapshot",
    }


@router.get("/{camera_id}/urls/batch")
async def get_all_stream_urls(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_viewer),
):
    """Return stream URLs for ALL cameras the user has access to."""
    q = select(Camera).where(Camera.is_active == True)
    if (
        current_user.role not in (UserRole.SUPERADMIN, UserRole.ADMIN)
        and current_user.camera_access is not None
    ):
        q = q.where(Camera.id.in_(current_user.camera_access))

    result = await db.execute(q)
    cameras = result.scalars().all()

    return [
        {
            "camera_id": cam.id,
            "camera_name": cam.name,
            "stream_type": cam.stream_type.value,
            "status": cam.status.value,
            "urls": mtx.get_stream_urls(cam.id, cam.stream_type.value),
        }
        for cam in cameras
    ]


# ── MediaMTX Status ────────────────────────────────────────────────────────────

@router.get("/status/paths")
async def stream_paths_status(_: User = Depends(require_viewer)):
    """All active MediaMTX paths with reader counts."""
    paths = await mtx.list_all_paths()
    return {"paths": paths, "count": len(paths)}


@router.get("/status/webrtc")
async def webrtc_sessions(_: User = Depends(require_viewer)):
    sessions = await mtx.get_webrtc_sessions()
    return {"sessions": sessions, "count": len(sessions)}


@router.get("/status/hls")
async def hls_muxers(_: User = Depends(require_viewer)):
    muxers = await mtx.get_hls_muxers()
    return {"muxers": muxers, "count": len(muxers)}


# ── Path Management ────────────────────────────────────────────────────────────

@router.post("/{camera_id}/enable")
async def enable_stream(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_operator),
):
    """Register (or re-register) a camera in MediaMTX."""
    result = await db.execute(select(Camera).where(Camera.id == camera_id))
    cam = result.scalar_one_or_none()
    if not cam:
        raise HTTPException(404)

    ok = await mtx.add_path(cam.id, cam.stream_type.value, cam.stream_url)
    return {
        "success": ok,
        "path_name": mtx.camera_path_name(camera_id),
        "urls": mtx.get_stream_urls(camera_id, cam.stream_type.value),
    }


@router.delete("/{camera_id}/disable")
async def disable_stream(
    camera_id: int,
    _: User = Depends(require_operator),
):
    """Remove a camera path from MediaMTX (stops streaming)."""
    ok = await mtx.remove_path(camera_id)
    return {"success": ok}
