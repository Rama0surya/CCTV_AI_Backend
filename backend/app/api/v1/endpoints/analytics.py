"""
app/api/v1/endpoints/analytics.py
───────────────────────────────────
Heatmap generation, detection trends, historical queries.
"""
# from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel  # <--- ADD THIS IMPORT
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
import os

from app.core.config import settings
from app.core.deps import require_viewer
from app.db.database import get_db
from app.models.detection import Detection
from app.models.user import User
# REMOVE HeatmapRequest from the line below since it's now defined locally
from app.schemas.analytics import DetectionTrendOut, HistoricalQuery 
from app.services.storage_service import generate_heatmap, get_detection_trends

class HeatmapRequest(BaseModel):
    model_config = {"protected_namespaces": ()} 
    camera_id: int
    date_from: date
    date_to: date
    detected_class: str = "person"

router = APIRouter(prefix="/analytics", tags=["Analytics"])


from fastapi import Request
from app.core.limiter import limiter
@router.post("/heatmap")
@limiter.limit("5/minute")
async def request_heatmap(
    request: Request,
    payload: HeatmapRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_viewer),
):
    path = await generate_heatmap(
        payload.camera_id, payload.date_from, payload.date_to, payload.detected_class
    )
    if not path:
        raise HTTPException(404, detail="No detection data for the given range")
    full_path = os.path.join(settings.STORAGE_BASE, path)
    return FileResponse(full_path, media_type="image/png")


@router.get("/trends")
async def get_trends(
    camera_id: int,
    detected_class: str = "person",
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    _: User = Depends(require_viewer),
):
    if not date_from:
        date_from = (datetime.now(timezone.utc) - timedelta(days=7)).date()
    if not date_to:
        date_to = datetime.now(timezone.utc).date()

    data = await get_detection_trends(camera_id, detected_class, date_from, date_to)
    return DetectionTrendOut(
        camera_id=camera_id,
        detected_class=detected_class,
        date_from=date_from,
        date_to=date_to,
        data=data,
    )


@router.get("/historical")
async def get_historical(
    camera_id: Optional[int] = None,
    detected_class: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    group_by: str = Query(default="hour", regex="^(hour|day|week)$"),
    limit: int = 500,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_viewer),
):
    if not date_from:
        date_from = (datetime.now(timezone.utc) - timedelta(days=30)).date()
    if not date_to:
        date_to = datetime.now(timezone.utc).date()

    # Build SQLite-compatible time truncation
    if group_by == "hour":
        trunc = func.strftime("%Y-%m-%dT%H:00:00", Detection.timestamp)
    elif group_by == "day":
        trunc = func.strftime("%Y-%m-%d", Detection.timestamp)
    else:  # week
        trunc = func.strftime("%Y-W%W", Detection.timestamp)

    q = (
        select(
            trunc.label("bucket"),
            Detection.detected_class,
            func.count(Detection.id).label("count"),
            func.avg(Detection.confidence).label("avg_confidence"),
        )
        .where(
            Detection.timestamp >= datetime.combine(date_from, datetime.min.time()).replace(tzinfo=timezone.utc),
            Detection.timestamp <= datetime.combine(date_to, datetime.max.time()).replace(tzinfo=timezone.utc),
        )
        .group_by("bucket", Detection.detected_class)
        .order_by("bucket")
        .limit(limit)
    )

    if camera_id:
        q = q.where(Detection.camera_id == camera_id)
    if detected_class:
        q = q.where(Detection.detected_class == detected_class)

    result = await db.execute(q)
    rows = result.all()

    return [
        {
            "bucket": row.bucket,
            "detected_class": row.detected_class,
            "count": row.count,
            "avg_confidence": round(row.avg_confidence or 0, 3),
        }
        for row in rows
    ]


@router.get("/summary/classes")
async def detection_class_summary(
    camera_id: Optional[int] = None,
    days: int = 7,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_viewer),
):
    """Top detected classes over last N days."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    q = (
        select(Detection.detected_class, func.count(Detection.id).label("count"))
        .where(Detection.timestamp >= since)
        .group_by(Detection.detected_class)
        .order_by(func.count(Detection.id).desc())
    )
    if camera_id:
        q = q.where(Detection.camera_id == camera_id)
    result = await db.execute(q)
    return [{"class": row[0], "count": row[1]} for row in result.all()]
