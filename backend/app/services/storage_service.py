"""
app/services/storage_service.py  +  analytics helpers
"""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from loguru import logger

from app.core.config import settings


# ── Storage ───────────────────────────────────────────────────────────────────

def get_dir_size(path: str) -> int:
    """Recursively compute directory size in bytes."""
    total = 0
    for root, dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def get_storage_usage() -> Dict[str, Any]:
    snap = get_dir_size(settings.SNAPSHOTS_DIR)
    rec = get_dir_size(settings.RECORDINGS_DIR)
    heat = get_dir_size(settings.HEATMAPS_DIR)
    used = snap + rec + heat
    total = settings.MAX_STORAGE_BYTES

    # Disk stats
    try:
        stat = os.statvfs(settings.STORAGE_BASE)
        disk_free = stat.f_bavail * stat.f_frsize
    except Exception:
        disk_free = max(0, total - used)

    return {
        "total_bytes": total,
        "used_bytes": used,
        "free_bytes": max(0, disk_free),
        "snapshots_bytes": snap,
        "recordings_bytes": rec,
        "heatmaps_bytes": heat,
        "retention_days_snapshot": settings.SNAPSHOT_RETENTION_DAYS,
        "retention_days_recording": settings.RECORDING_RETENTION_DAYS,
    }


def purge_old_files() -> int:
    """Delete files older than retention policy. Returns count removed."""
    removed = 0
    cutoffs = {
        settings.SNAPSHOTS_DIR: timedelta(days=settings.SNAPSHOT_RETENTION_DAYS),
        settings.RECORDINGS_DIR: timedelta(days=settings.RECORDING_RETENTION_DAYS),
    }
    now = datetime.now(timezone.utc)
    for base_dir, max_age in cutoffs.items():
        for root, dirs, files in os.walk(base_dir):
            for f in files:
                fpath = os.path.join(root, f)
                try:
                    mtime = datetime.fromtimestamp(os.path.getmtime(fpath), tz=timezone.utc)
                    if (now - mtime) > max_age:
                        os.remove(fpath)
                        removed += 1
                except OSError:
                    pass
    logger.info(f"Purged {removed} old files.")
    return removed

async def auto_purge() -> Dict[str, Any]:
    """
    Async wrapper around purge_old_files() for APScheduler.
    Runs purge_old_files() in executor so it doesn't block the event loop.
    """
    import asyncio
    loop = asyncio.get_event_loop()
    removed = await loop.run_in_executor(None, purge_old_files)
    return {"files_removed": removed}

# ── Analytics / Heatmap ───────────────────────────────────────────────────────

async def generate_heatmap(
    camera_id: int,
    date_from: date,
    date_to: date,
    detected_class: str = "person",
) -> Optional[str]:
    """
    Build a heatmap PNG from stored detection coords for a date range.
    Returns path to saved PNG or None.
    """
    from app.db.database import AsyncSessionLocal
    from app.models.detection import Detection
    from sqlalchemy import select, and_

    import numpy as np
    import cv2

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Detection).where(
                and_(
                    Detection.camera_id == camera_id,
                    Detection.detected_class == detected_class,
                    Detection.timestamp >= datetime.combine(date_from, datetime.min.time()).replace(tzinfo=timezone.utc),
                    Detection.timestamp <= datetime.combine(date_to, datetime.max.time()).replace(tzinfo=timezone.utc),
                    Detection.heatmap_x != None,  # noqa
                    Detection.heatmap_y != None,  # noqa
                )
            )
        )
        detections = result.scalars().all()

    if not detections:
        return None

    H, W = 480, 640
    acc = np.zeros((H, W), dtype=np.float32)

    for d in detections:
        px = int((d.heatmap_x or 0.5) * W)
        py = int((d.heatmap_y or 0.5) * H)
        px = max(0, min(W - 1, px))
        py = max(0, min(H - 1, py))
        acc[py, px] += 1.0

    acc = cv2.GaussianBlur(acc, (41, 41), 0)
    norm = cv2.normalize(acc, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    heatmap_img = cv2.applyColorMap(norm, cv2.COLORMAP_JET)

    out_dir = os.path.join(settings.HEATMAPS_DIR, str(camera_id))
    os.makedirs(out_dir, exist_ok=True)
    filename = f"{date_from}_{date_to}_{detected_class}.png"
    out_path = os.path.join(out_dir, filename)
    cv2.imwrite(out_path, heatmap_img)

    return os.path.relpath(out_path, settings.STORAGE_BASE)


async def get_detection_trends(
    camera_id: int,
    detected_class: str,
    date_from: date,
    date_to: date,
) -> List[Dict]:
    """Aggregate detection counts per hour between dates."""
    from app.db.database import AsyncSessionLocal
    from app.models.detection import Detection
    from sqlalchemy import select, and_, func

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(
                func.strftime("%Y-%m-%dT%H:00:00", Detection.timestamp).label("hour"),
                func.count(Detection.id).label("count"),
                func.avg(Detection.confidence).label("avg_confidence"),
            ).where(
                and_(
                    Detection.camera_id == camera_id,
                    Detection.detected_class == detected_class,
                    Detection.timestamp >= datetime.combine(date_from, datetime.min.time()).replace(tzinfo=timezone.utc),
                    Detection.timestamp <= datetime.combine(date_to, datetime.max.time()).replace(tzinfo=timezone.utc),
                )
            ).group_by("hour").order_by("hour")
        )
        rows = result.all()

    return [
        {
            "timestamp": row.hour,
            "count": row.count,
            "avg_confidence": round(row.avg_confidence or 0, 3),
        }
        for row in rows
    ]
