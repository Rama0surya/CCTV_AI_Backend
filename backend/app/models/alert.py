"""
app/models/alert.py
"""
from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, JSON, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class AlertSeverity(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TriggerType(str, enum.Enum):
    OBJECT_DETECTED = "object_detected"      # any object detected
    LINE_CROSSING = "line_crossing"           # object crosses a defined line
    ZONE_INTRUSION = "zone_intrusion"         # object enters a ROI zone
    ZONE_EXIT = "zone_exit"                   # object leaves a ROI zone
    LOITERING = "loitering"                   # object stays in zone > N seconds
    CROWD = "crowd"                           # count > threshold
    CAMERA_OFFLINE = "camera_offline"
    CAMERA_ONLINE = "camera_online"
    MOTION = "motion"


class AlertRule(Base):
    """Defines when an alert should fire."""
    __tablename__ = "alert_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    camera_id: Mapped[int | None] = mapped_column(
        ForeignKey("cameras.id", ondelete="CASCADE"), nullable=True, index=True
    )
    camera: Mapped["Camera | None"] = relationship("Camera", back_populates="alert_rules")  # noqa

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    severity: Mapped[AlertSeverity] = mapped_column(
        Enum(AlertSeverity), default=AlertSeverity.MEDIUM
    )
    trigger_type: Mapped[TriggerType] = mapped_column(Enum(TriggerType), nullable=False)

    # Which classes to watch (["person", "car"] or None = all)
    target_classes: Mapped[list | None] = mapped_column(JSON, nullable=True)

    # ROI zone name(s) this rule applies to
    roi_zones: Mapped[list | None] = mapped_column(JSON, nullable=True)

    # Line crossing definition: [{x1,y1,x2,y2,direction}]
    crossing_lines: Mapped[list | None] = mapped_column(JSON, nullable=True)

    # Thresholds
    confidence_threshold: Mapped[float] = mapped_column(Float, default=0.45)
    crowd_threshold: Mapped[int | None] = mapped_column(Integer, nullable=True)   # people count
    loitering_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Schedule (restrict rule to time window)
    schedule_start: Mapped[str | None] = mapped_column(String(8), nullable=True)   # "HH:MM"
    schedule_end: Mapped[str | None] = mapped_column(String(8), nullable=True)     # "HH:MM"

    # Notification channels
    notify_email: Mapped[bool] = mapped_column(Boolean, default=False)
    notify_webhook: Mapped[bool] = mapped_column(Boolean, default=False)
    notify_in_app: Mapped[bool] = mapped_column(Boolean, default=True)

    # Cooldown to avoid alert floods (seconds)
    cooldown_seconds: Mapped[int] = mapped_column(Integer, default=60)
    last_triggered: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    alerts: Mapped[list["Alert"]] = relationship("Alert", back_populates="rule")


class Alert(Base):
    """An individual alert instance that was fired."""
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    camera_id: Mapped[int | None] = mapped_column(
        ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True
    )
    camera: Mapped["Camera | None"] = relationship("Camera", back_populates="alerts")  # noqa
    rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("alert_rules.id", ondelete="SET NULL"), nullable=True
    )
    rule: Mapped["AlertRule | None"] = relationship("AlertRule", back_populates="alerts")

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[AlertSeverity] = mapped_column(
        Enum(AlertSeverity), default=AlertSeverity.MEDIUM
    )
    trigger_type: Mapped[TriggerType] = mapped_column(Enum(TriggerType))

    # Evidence
    snapshot_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    detection_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Lifecycle
    is_acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    acknowledged_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )

    def __repr__(self) -> str:
        return f"<Alert id={self.id} severity={self.severity} trigger={self.trigger_type}>"
