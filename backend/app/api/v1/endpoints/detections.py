"""
app/api/v1/endpoints/detections.py
"""
from __future__ import annotations

from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.deps import require_viewer
from app.db.database import get_db
from app.models.detection import Detection
from app.models.user import User
from app.schemas.detection import DetectionOut
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/detections", tags=["Detections"])


@router.get("", response_model=PaginatedResponse[DetectionOut])
async def list_detections(
    camera_id: Optional[int] = None,
    detected_class: Optional[str] = None,
    model_name: Optional[str] = None,
    confidence_min: Optional[float] = None,
    roi_zone: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    limit: int = Query(default=50, le=500),
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_viewer),
):
    q = select(Detection).order_by(Detection.timestamp.desc())
    if camera_id:
        q = q.where(Detection.camera_id == camera_id)
    if detected_class:
        q = q.where(Detection.detected_class == detected_class)
    if model_name:
        q = q.where(Detection.model_name == model_name)
    if confidence_min:
        q = q.where(Detection.confidence >= confidence_min)
    if roi_zone:
        q = q.where(Detection.roi_zone == roi_zone)
    if date_from:
        q = q.where(Detection.timestamp >= date_from)
    if date_to:
        q = q.where(Detection.timestamp <= date_to)

    count_result = await db.execute(select(func.count()).select_from(q.subquery()))
    total = count_result.scalar_one()

    result = await db.execute(q.offset(offset).limit(limit))
    items = result.scalars().all()

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "total_pages": -(-total // limit),  # ceiling division
    }
