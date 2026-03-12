"""
app/services/camera_scheduler.py
──────────────────────────────────
Background scheduler that runs AI detection for every active camera
at its configured interval (0–60 seconds).

Uses APScheduler for reliable async job management.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Dict, Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from loguru import logger

from app.core.config import settings
from app.db.database import AsyncSessionLocal
from app.services import ai_engine
from app.services.alert_service import evaluate_alert_rules


scheduler = AsyncIOScheduler(timezone="UTC")
_camera_jobs: Dict[int, str] = {}  # camera_id -> job_id


async def process_camera(camera_id: int) -> None:
    """Main task: grab frame, run inference, persist detections, fire alerts."""
    from app.models.camera import Camera, CameraStatus
    from app.models.detection import Detection
    from sqlalchemy import select, update

    async with AsyncSessionLocal() as db:
        try:
            result = await db.execute(
                select(Camera).where(Camera.id == camera_id, Camera.is_active == True)
            )
            camera = result.scalar_one_or_none()
            if not camera or not camera.ai_enabled:
                return

            # Grab frame
            frame = await asyncio.get_event_loop().run_in_executor(
                None,
                ai_engine.capture_frame_from_source,
                camera.stream_url,
                camera.stream_type.value,
            )

            if frame is None:
                # Mark offline
                await db.execute(
                    update(Camera)
                    .where(Camera.id == camera_id)
                    .values(status=CameraStatus.OFFLINE)
                )
                await db.commit()
                return

            # Update camera status
            h, w = frame.shape[:2]
            await db.execute(
                update(Camera)
                .where(Camera.id == camera_id)
                .values(
                    status=CameraStatus.ONLINE,
                    last_seen=datetime.now(timezone.utc),
                    resolution=f"{w}x{h}",
                )
            )

            # Run detection (in thread pool, YOLO is CPU-bound)
            roi_zones = camera.roi_zones or []
            detections = await asyncio.get_event_loop().run_in_executor(
                None,
                ai_engine.detect_frame,
                frame,
                camera.ai_model,
                camera.ai_confidence,
                camera.ai_detect_classes,
                roi_zones,
            )

            if not detections:
                await db.commit()
                return

            # Accumulate heatmap
            ai_engine.accumulate_heatmap(camera_id, detections, (h, w))

            # Annotate & save snapshot
            ann_frame = ai_engine.draw_detections(frame, detections, roi_zones)
            snap_path = ai_engine.save_snapshot(ann_frame, camera_id, annotated=True)

            # Persist detections
            now = datetime.now(timezone.utc)
            for d in detections:
                detection = Detection(
                    camera_id=camera_id,
                    model_name=camera.ai_model,
                    detected_class=d["detected_class"],
                    confidence=d["confidence"],
                    bbox_x=d["bbox_x"],
                    bbox_y=d["bbox_y"],
                    bbox_w=d["bbox_w"],
                    bbox_h=d["bbox_h"],
                    roi_zone=d.get("roi_zone"),
                    snapshot_path=snap_path,
                    heatmap_x=d.get("heatmap_x"),
                    heatmap_y=d.get("heatmap_y"),
                    count_in_frame=len(detections),
                    timestamp=now,
                )
                db.add(detection)

            await db.flush()

            # Evaluate alert rules
            await evaluate_alert_rules(db, camera, detections, snap_path)

            await db.commit()
            logger.debug(
                f"Camera {camera_id}: {len(detections)} detections by {camera.ai_model}"
            )

        except Exception as exc:
            logger.error(f"Error processing camera {camera_id}: {exc}")
            await db.rollback()


def register_camera(camera_id: int, interval_seconds: int) -> None:
    """Add or update a camera job in the scheduler."""
    job_id = f"cam_{camera_id}"

    # Clamp interval
    interval = max(1, min(60, interval_seconds)) if interval_seconds > 0 else 1

    if job_id in [j.id for j in scheduler.get_jobs()]:
        scheduler.reschedule_job(job_id, trigger=IntervalTrigger(seconds=interval))
        logger.info(f"Rescheduled camera {camera_id} to every {interval}s")
    else:
        scheduler.add_job(
            process_camera,
            trigger=IntervalTrigger(seconds=interval),
            id=job_id,
            args=[camera_id],
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )
        logger.info(f"Registered camera {camera_id} every {interval}s")

    _camera_jobs[camera_id] = job_id


def unregister_camera(camera_id: int) -> None:
    """Remove a camera job."""
    job_id = f"cam_{camera_id}"
    try:
        scheduler.remove_job(job_id)
        _camera_jobs.pop(camera_id, None)
        logger.info(f"Unregistered camera {camera_id}")
    except Exception:
        pass


async def startup_scheduler() -> None:
    """Called at application startup – register all active AI cameras."""
    from app.models.camera import Camera
    from sqlalchemy import select

    scheduler.start()
    logger.info("Camera scheduler started.")

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Camera).where(Camera.is_active == True, Camera.ai_enabled == True)
        )
        cameras = result.scalars().all()
        for cam in cameras:
            register_camera(cam.id, cam.ai_scheduler_interval)

    logger.info(f"Registered {len(cameras)} cameras for AI processing.")


async def shutdown_scheduler() -> None:
    scheduler.shutdown(wait=False)
    logger.info("Camera scheduler stopped.")
