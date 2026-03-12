"""
app/services/alert_service.py
──────────────────────────────
Evaluates alert rules against new detections and fires alerts.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.alert import Alert, AlertRule, TriggerType, AlertSeverity
from app.models.camera import Camera
from app.services.websocket_manager import ws_manager


async def evaluate_alert_rules(
    db: AsyncSession,
    camera: Camera,
    detections: List[Dict[str, Any]],
    snapshot_path: Optional[str],
) -> None:
    """
    Check all active rules for this camera + global rules.
    Fire an Alert for each rule that matches.
    """
    now = datetime.now(timezone.utc)

    result = await db.execute(
        select(AlertRule).where(
            AlertRule.is_active == True,
            (AlertRule.camera_id == camera.id) | (AlertRule.camera_id == None),  # noqa
        )
    )
    rules = result.scalars().all()

    for rule in rules:
        # ── Cooldown check ────────────────────────────────────────────────
        if rule.last_triggered:
            elapsed = (now - rule.last_triggered.replace(tzinfo=timezone.utc)).total_seconds()
            if elapsed < rule.cooldown_seconds:
                continue

        # ── Schedule check ────────────────────────────────────────────────
        if rule.schedule_start and rule.schedule_end:
            current_time = now.strftime("%H:%M")
            if not (rule.schedule_start <= current_time <= rule.schedule_end):
                continue

        matched = _check_rule(rule, detections)
        if not matched:
            continue

        # Fire the alert
        alert = Alert(
            camera_id=camera.id,
            rule_id=rule.id,
            title=f"[{rule.severity.upper()}] {rule.name} — {camera.name}",
            message=_build_message(rule, detections, camera.name),
            severity=rule.severity,
            trigger_type=rule.trigger_type,
            snapshot_path=snapshot_path,
            detection_data={
                "detections": [
                    {
                        "class": d["detected_class"],
                        "confidence": d["confidence"],
                        "roi_zone": d.get("roi_zone"),
                    }
                    for d in detections[:10]
                ],
                "total": len(detections),
            },
        )
        db.add(alert)
        rule.last_triggered = now

        # Push real-time notification via WebSocket
        asyncio.create_task(
            ws_manager.broadcast({
                "type": "alert",
                "camera_id": camera.id,
                "camera_name": camera.name,
                "title": alert.title,
                "severity": rule.severity.value,
                "trigger_type": rule.trigger_type.value,
                "snapshot_path": snapshot_path,
                "timestamp": now.isoformat(),
            })
        )

        # Optional external notifications
        if rule.notify_email:
            asyncio.create_task(_send_email_alert(alert, camera))
        if rule.notify_webhook and rule.rule_id:
            asyncio.create_task(_send_webhook_alert(alert, camera))

        logger.info(f"Alert fired: rule={rule.name} camera={camera.name} trigger={rule.trigger_type}")


def _check_rule(rule: AlertRule, detections: List[Dict]) -> bool:
    """Return True if any detection satisfies the rule."""
    if not detections:
        return False

    for d in detections:
        # Class filter
        if rule.target_classes and d["detected_class"] not in rule.target_classes:
            continue

        # Confidence
        if d["confidence"] < rule.confidence_threshold:
            continue

        if rule.trigger_type == TriggerType.OBJECT_DETECTED:
            return True

        if rule.trigger_type == TriggerType.ZONE_INTRUSION:
            if rule.roi_zones and d.get("roi_zone") in rule.roi_zones:
                return True

        if rule.trigger_type == TriggerType.ZONE_EXIT:
            # Simplified: if zone hit was recorded last cycle but not now
            # Full implementation needs per-camera object tracking
            return False

        if rule.trigger_type == TriggerType.CROWD:
            class_count = sum(
                1 for x in detections
                if not rule.target_classes or x["detected_class"] in rule.target_classes
            )
            if rule.crowd_threshold and class_count >= rule.crowd_threshold:
                return True

        if rule.trigger_type == TriggerType.LINE_CROSSING:
            # Requires object tracking across frames (simplified stub)
            return False

        if rule.trigger_type == TriggerType.MOTION:
            return True  # any detection counts as motion

    return False


def _build_message(rule: AlertRule, detections: List[Dict], camera_name: str) -> str:
    classes = [d["detected_class"] for d in detections]
    class_counts: Dict[str, int] = {}
    for c in classes:
        class_counts[c] = class_counts.get(c, 0) + 1

    parts = [f"Trigger: {rule.trigger_type.value}", f"Camera: {camera_name}"]
    for cls, cnt in class_counts.items():
        parts.append(f"  • {cls}: {cnt} detected")
    return "\n".join(parts)


async def _send_email_alert(alert: Alert, camera: Camera) -> None:
    from app.core.config import settings
    if not settings.ALERT_EMAIL_ENABLED or not settings.ALERT_EMAIL_USER:
        return
    try:
        import aiosmtplib
        from email.message import EmailMessage
        msg = EmailMessage()
        msg["Subject"] = alert.title
        msg["From"] = settings.ALERT_EMAIL_USER
        msg["To"] = settings.ALERT_EMAIL_USER
        msg.set_content(alert.message)
        await aiosmtplib.send(
            msg,
            hostname=settings.ALERT_EMAIL_HOST,
            port=settings.ALERT_EMAIL_PORT,
            username=settings.ALERT_EMAIL_USER,
            password=settings.ALERT_EMAIL_PASS,
            start_tls=True,
        )
    except Exception as exc:
        logger.error(f"Email alert failed: {exc}")


async def _send_webhook_alert(alert: Alert, camera: Camera) -> None:
    from app.core.config import settings
    if not settings.ALERT_WEBHOOK_URL:
        return
    try:
        import httpx
        async with httpx.AsyncClient() as client:
            await client.post(
                settings.ALERT_WEBHOOK_URL,
                json={
                    "alert_id": alert.id,
                    "title": alert.title,
                    "message": alert.message,
                    "severity": alert.severity.value,
                    "camera_id": camera.id,
                    "camera_name": camera.name,
                    "timestamp": alert.timestamp.isoformat() if alert.timestamp else None,
                },
                timeout=5.0,
            )
    except Exception as exc:
        logger.error(f"Webhook alert failed: {exc}")
