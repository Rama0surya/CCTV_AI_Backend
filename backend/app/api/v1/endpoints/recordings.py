from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.core.deps import get_current_active_user
from app.db.database import get_db
from app.models.recording import Recording
from app.models.user import User
import os

router = APIRouter()

@router.get("")
async def list_recordings(
    camera_id: int = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    q = select(Recording)
    if camera_id:
        q = q.where(Recording.camera_id == camera_id)
    count_result = await db.execute(select(func.count()).select_from(q.subquery()))
    total = count_result.scalar_one()
    result = await db.execute(q.offset((page - 1) * page_size).limit(page_size))
    items = result.scalars().all()
    return {"items": [{"id": r.id, "camera_id": r.camera_id, "file_path": r.file_path,
                       "file_size_bytes": r.file_size_bytes, "duration_seconds": r.duration_seconds,
                       "resolution": r.resolution, "started_at": r.started_at,
                       "ended_at": r.ended_at, "is_complete": r.is_complete}
                      for r in items],
            "total": total, "page": page, "page_size": page_size}

@router.get("/{id}/download")
async def download_recording(
    id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    result = await db.execute(select(Recording).where(Recording.id == id))
    recording = result.scalar_one_or_none()
    if not recording:
        raise HTTPException(status_code=404, detail="Recording not found")
    if not os.path.exists(recording.file_path):
        raise HTTPException(status_code=404, detail="File not found on disk")
    filename = os.path.basename(recording.file_path)
    return FileResponse(recording.file_path, filename=filename)

@router.delete("/{id}", status_code=204)
async def delete_recording(
    id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    result = await db.execute(select(Recording).where(Recording.id == id))
    recording = result.scalar_one_or_none()
    if not recording:
        raise HTTPException(status_code=404, detail="Recording not found")
    if os.path.exists(recording.file_path):
        os.remove(recording.file_path)
    await db.delete(recording)
    await db.commit()
