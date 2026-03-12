"""
app/api/v1/endpoints/cameras.py
──────────────────────────────────
Full camera management including:
  - CRUD
  - Group management
  - ROI zone editing
  - AI toggle (enable/disable per camera)
  - Model switching
  - Connection test
  - Live snapshot
"""
from __future__ import annotations

import asyncio
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import os

from app.core.config import settings
from app.core.deps import (
    get_current_active_user, require_admin, require_operator,
    require_viewer, check_camera_access,
)
from app.db.database import get_db
from app.models.camera import Camera, CameraGroup, CameraStatus
from app.models.user import User, UserRole
from app.schemas.camera import (
    CameraCreate, CameraOut, CameraROIUpdate, CameraUpdate,
    CameraGroupCreate, CameraGroupOut, ConnectionTestResult,
)
from app.services import ai_engine
from app.services.camera_scheduler import register_camera, unregister_camera
from sqlalchemy import update

from app.services.ai_engine import _process_pool

from app.schemas.camera import CameraGroupUpdate

router = APIRouter(prefix="/cameras", tags=["Cameras"])
groups_router = APIRouter(prefix="/camera-groups", tags=["Camera Groups"])


# ── Camera Groups ─────────────────────────────────────────────────────────────

@groups_router.get("", response_model=List[CameraGroupOut])
async def list_groups(db: AsyncSession = Depends(get_db), _: User = Depends(require_viewer)):
    result = await db.execute(select(CameraGroup))
    groups = result.scalars().all()
    out = []
    for g in groups:
        count_res = await db.execute(
            select(func.count(Camera.id)).where(Camera.group_id == g.id)
        )
        out.append(CameraGroupOut(
            id=g.id, name=g.name, description=g.description, location=g.location,
            created_at=g.created_at, camera_count=count_res.scalar() or 0,
        ))
    return out


@groups_router.post("", response_model=CameraGroupOut, status_code=201)
async def create_group(
    payload: CameraGroupCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_operator),
):
    group = CameraGroup(**payload.model_dump())
    db.add(group)
    await db.commit()
    await db.refresh(group)
    return CameraGroupOut(**group.__dict__, camera_count=0)


@groups_router.delete("/{group_id}", status_code=204)
async def delete_group(
    group_id: int, db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)
):
    result = await db.execute(select(CameraGroup).where(CameraGroup.id == group_id))
    g = result.scalar_one_or_none()
    if not g:
        raise HTTPException(404)
    await db.delete(g)
    await db.commit()
    
@groups_router.patch("/{group_id}", response_model=CameraGroupOut)
async def update_group(
    group_id: int,
    payload: CameraGroupUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_operator),
):
    result = await db.execute(select(CameraGroup).where(CameraGroup.id == group_id))
    group = result.scalar_one_or_none()
    if not group:
        raise HTTPException(404, detail="Group not found")

    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(group, field, val)

    await db.commit()
    await db.refresh(group)

    count_res = await db.execute(
        select(func.count(Camera.id)).where(Camera.group_id == group_id)
    )
    return CameraGroupOut(
        **group.__dict__,
        camera_count=count_res.scalar() or 0
    )


# ── Cameras ───────────────────────────────────────────────────────────────────

async def _camera_to_out(cam: Camera, db: AsyncSession) -> CameraOut:
    d = {k: v for k, v in cam.__dict__.items() if not k.startswith("_")}
    
    # Manually fetch group name if group_id exists to avoid Lazy Load error
    if cam.group_id:
        group_result = await db.execute(
            select(CameraGroup.name).where(CameraGroup.id == cam.group_id)
        )
        d["group_name"] = group_result.scalar()
    else:
        d["group_name"] = None
        
    return CameraOut.model_validate(d)



@router.get("", response_model=List[CameraOut])
async def list_cameras(
    group_id: Optional[int] = None,
    status: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    q = select(Camera)
    if group_id:
        q = q.where(Camera.group_id == group_id)
    if status:
        q = q.where(Camera.status == status)
    # Camera access filtering
    if current_user.role not in (UserRole.SUPERADMIN, UserRole.ADMIN):
        if current_user.camera_access is not None:
            q = q.where(Camera.id.in_(current_user.camera_access))

    result = await db.execute(q.offset(skip).limit(limit))
    cameras = result.scalars().all()
    # Eagerly load groups
    for cam in cameras:
        if cam.group_id:
            grp_result = await db.execute(select(CameraGroup).where(CameraGroup.id == cam.group_id))
            cam.group = grp_result.scalar_one_or_none()
    return [await _camera_to_out(c, db) for c in cameras]


@router.post("", response_model=CameraOut, status_code=201)
async def create_camera(
    payload: CameraCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_operator),
):
    cam_data = payload.model_dump()
    # ... your existing code to create the camera object ...
    camera = Camera(**cam_data)
    db.add(camera)
    await db.commit()
    await db.refresh(camera)

    # ... your existing scheduler/mediamtx code ...
    if camera.ai_enabled:
        register_camera(camera.id, camera.ai_scheduler_interval)

    # Add 'await' and pass 'db' here:
    return await _camera_to_out(camera, db)



@router.get("/{camera_id}", response_model=CameraOut)
async def get_camera(
    camera_id: int = Depends(check_camera_access),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Camera).where(Camera.id == camera_id))
    cam = result.scalar_one_or_none()
    if not cam:
        raise HTTPException(404)
    return await _camera_to_out(cam, db)


@router.patch("/{camera_id}", response_model=CameraOut)
async def update_camera(
    payload: CameraUpdate,
    camera_id: int = Depends(check_camera_access),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_operator),
):
    result = await db.execute(select(Camera).where(Camera.id == camera_id))
    cam = result.scalar_one_or_none()
    if not cam:
        raise HTTPException(404)

    update_data = payload.model_dump(exclude_none=True)
    if "roi_zones" in update_data and update_data["roi_zones"]:
        update_data["roi_zones"] = [
            z.model_dump() if hasattr(z, "model_dump") else z
            for z in update_data["roi_zones"]
        ]

    for field, val in update_data.items():
        setattr(cam, field, val)

    await db.commit()
    await db.refresh(cam)

    # Re-register scheduler if AI settings changed
    if cam.ai_enabled:
        register_camera(cam.id, cam.ai_scheduler_interval)
    else:
        unregister_camera(cam.id)

    # Update MediaMTX path if stream URL changed
    from app.services.mediamtx_service import add_path
    asyncio.create_task(add_path(cam.id, cam.stream_type.value, cam.stream_url))

    return await _camera_to_out(cam, db)


@router.delete("/{camera_id}", status_code=204)
async def delete_camera(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    result = await db.execute(select(Camera).where(Camera.id == camera_id))
    cam = result.scalar_one_or_none()
    if not cam:
        raise HTTPException(404)
    unregister_camera(camera_id)
    from app.services.mediamtx_service import remove_path
    asyncio.create_task(remove_path(camera_id))
    await db.delete(cam)
    await db.commit()


# ── ROI Management ────────────────────────────────────────────────────────────

@router.put("/{camera_id}/roi", response_model=CameraOut)
async def update_roi(
    payload: CameraROIUpdate,
    camera_id: int = Depends(check_camera_access),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_operator),
):
    result = await db.execute(select(Camera).where(Camera.id == camera_id))
    cam = result.scalar_one_or_none()
    if not cam:
        raise HTTPException(404)
    cam.roi_zones = [z.model_dump() for z in payload.roi_zones]
    await db.commit()
    await db.refresh(cam)
    return await _camera_to_out(cam, db)


# ── AI Toggle ─────────────────────────────────────────────────────────────────

@router.post("/{camera_id}/ai/toggle", response_model=CameraOut)
async def toggle_ai(
    camera_id: int = Depends(check_camera_access),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_operator),
):
    result = await db.execute(select(Camera).where(Camera.id == camera_id))
    cam = result.scalar_one_or_none()
    if not cam:
        raise HTTPException(404, detail="Camera not found")
    cam.ai_enabled = not cam.ai_enabled
    
    await db.commit()
    await db.refresh(cam)

    if cam.ai_enabled:
        register_camera(cam.id, cam.ai_scheduler_interval)
    else:
        unregister_camera(cam.id)

    return await _camera_to_out(cam, db)


@router.post("/{camera_id}/ai/model", response_model=CameraOut)
async def switch_ai_model(
    model_name: str,
    camera_id: int = Depends(check_camera_access),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_operator),
):
    available = ai_engine.get_available_models()
    if model_name not in available:
        raise HTTPException(400, detail=f"Unknown model. Available: {available}")

    result = await db.execute(select(Camera).where(Camera.id == camera_id))
    cam = result.scalar_one_or_none()
    if not cam:
        raise HTTPException(404)
    cam.ai_model = model_name
    await db.commit()
    await db.refresh(cam)
    return await _camera_to_out(cam, db)


# ── Connection Test ────────────────────────────────────────────────────────────

@router.post("/{camera_id}/test", response_model=ConnectionTestResult)
async def test_connection(
    camera_id: int = Depends(check_camera_access),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Camera).where(Camera.id == camera_id))
    cam = result.scalar_one_or_none()
    if not cam:
        raise HTTPException(404)

    test_result = await asyncio.get_event_loop().run_in_executor(
        None, ai_engine.test_connection, cam.stream_url, cam.stream_type.value
    )
    # Update status
    from app.models.camera import CameraStatus
    from datetime import datetime, timezone
    if test_result.get("success"):
        await db.execute(
            update(Camera)
            .where(Camera.id == camera_id)
            .values(
                status=CameraStatus.ONLINE,
                fps=test_result.get("fps"),
                resolution=test_result.get("resolution"),
                last_seen=datetime.now(timezone.utc),
            )
        )
        await db.commit()
    else:
    # ✅ Also update status to OFFLINE when test fails
        await db.execute(
            update(Camera)
            .where(Camera.id == camera_id)
            .values(status=CameraStatus.OFFLINE)
        )
        await db.commit()

    return ConnectionTestResult(**test_result)


# ── Live Snapshot ──────────────────────────────────────────────────────────────
from fastapi import Request
from app.core.limiter import limiter

@router.get("/{camera_id}/snapshot")
@limiter.limit("10/minute")
async def get_live_snapshot(
    request: Request,
    camera_id: int = Depends(check_camera_access),
    db: AsyncSession = Depends(get_db),
    ai_overlay: bool = False,
):
    result = await db.execute(select(Camera).where(Camera.id == camera_id))
    cam = result.scalar_one_or_none()
    if not cam:
        raise HTTPException(404)

    frame = await asyncio.get_event_loop().run_in_executor(
        _process_pool, ai_engine.capture_frame_from_source, cam.stream_url, cam.stream_type.value
    )
    if frame is None:
        raise HTTPException(503, detail="Could not capture frame from camera")

    if ai_overlay and cam.ai_enabled:
        detections = await asyncio.get_event_loop().run_in_executor(
            None,
            ai_engine.detect_frame,
            frame, cam.ai_model, cam.ai_confidence,
            cam.ai_detect_classes, cam.roi_zones,
        )
        frame = ai_engine.draw_detections(frame, detections, cam.roi_zones)

    snap_path = ai_engine.save_snapshot(frame, camera_id, annotated=ai_overlay)
    if not snap_path:
        raise HTTPException(500, detail="Failed to save snapshot")

    full_path = os.path.join(settings.STORAGE_BASE, snap_path)
    return FileResponse(full_path, media_type="image/jpeg")


# ── Available Models ───────────────────────────────────────────────────────────

@router.get("/models/available")
async def available_models(_: User = Depends(require_viewer)):
    return {"models": ai_engine.get_available_models()}
