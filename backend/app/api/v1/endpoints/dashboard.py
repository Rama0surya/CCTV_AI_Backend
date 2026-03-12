"""
app/api/v1/endpoints/dashboard.py
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from app.core.deps import require_viewer
from app.db.database import get_db
from app.models.alert import Alert, AlertSeverity
from app.models.camera import Camera, CameraStatus
from app.models.detection import Detection
from app.models.user import User
from app.schemas.analytics import DashboardSummary
from app.services.storage_service import get_storage_usage

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummary)
async def get_dashboard(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_viewer),
):
    # Camera counts
    cam_result = await db.execute(select(Camera.status, func.count(Camera.id)).group_by(Camera.status))
    cam_rows = cam_result.all()
    status_map = {row[0]: row[1] for row in cam_rows}
    total_cams = sum(status_map.values())

    # Active alerts
    alert_result = await db.execute(
        select(Alert.severity, func.count(Alert.id))
        .where(Alert.is_resolved == False)  # noqa
        .group_by(Alert.severity)
    )
    alert_rows = alert_result.all()
    alert_map = {row[0]: row[1] for row in alert_rows}

    # Detections today / this hour
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    hour_start = now.replace(minute=0, second=0, microsecond=0)

    det_today = await db.execute(
        select(func.count(Detection.id)).where(Detection.timestamp >= today_start)
    )
    det_hour = await db.execute(
        select(func.count(Detection.id)).where(Detection.timestamp >= hour_start)
    )

    # Recent detections (last 20)
    recent_q = await db.execute(
        select(Detection, Camera.name)
        .join(Camera, Detection.camera_id == Camera.id)
        .order_by(Detection.timestamp.desc())
        .limit(20)
    )
    recent_rows = recent_q.all()

    # Live snapshots (all active cameras)
    cams_q = await db.execute(select(Camera).where(Camera.is_active == True))
    all_cameras = cams_q.scalars().all()

    return DashboardSummary(
        camera_status={
            "total": total_cams,
            "online": status_map.get(CameraStatus.ONLINE, 0),
            "offline": status_map.get(CameraStatus.OFFLINE, 0),
            "error": status_map.get(CameraStatus.ERROR, 0),
            "disabled": status_map.get(CameraStatus.DISABLED, 0),
        },
        active_alerts={
            "total_active": sum(alert_map.values()),
            "critical": alert_map.get(AlertSeverity.CRITICAL, 0),
            "high": alert_map.get(AlertSeverity.HIGH, 0),
            "medium": alert_map.get(AlertSeverity.MEDIUM, 0),
            "low": alert_map.get(AlertSeverity.LOW, 0),
        },
        storage_usage=get_storage_usage(),
        live_snapshots=[
            {
                "camera_id": c.id,
                "camera_name": c.name,
                "status": c.status.value,
                "snapshot_path": c.thumbnail_path,
                "last_updated": c.last_seen,
                "ai_enabled": c.ai_enabled,
                "fps": c.fps,
            }
            for c in all_cameras
        ],
        recent_detections=[
            {
                "id": row[0].id,
                "camera_id": row[0].camera_id,
                "camera_name": row[1],
                "detected_class": row[0].detected_class,
                "confidence": row[0].confidence,
                "snapshot_path": row[0].snapshot_path,
                "timestamp": row[0].timestamp,
            }
            for row in recent_rows
        ],
        detections_today=det_today.scalar() or 0,
        detections_this_hour=det_hour.scalar() or 0,
    )
