"""
app/models/camera.py
"""
from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, DateTime, Enum, Float, ForeignKey,
    Integer, String, Text, JSON
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class StreamType(str, enum.Enum):
    RTSP = "rtsp"
    HLS = "hls"
    FTP = "ftp"
    HTTP = "http"
    WEBCAM = "webcam"


class CameraStatus(str, enum.Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    ERROR = "error"
    DISABLED = "disabled"


class CameraGroup(Base):
    __tablename__ = "camera_groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    cameras: Mapped[list["Camera"]] = relationship("Camera", back_populates="group")


class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Stream
    stream_type: Mapped[StreamType] = mapped_column(Enum(StreamType), nullable=False)
    stream_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    username: Mapped[str | None] = mapped_column(String(128), nullable=True)
    password: Mapped[str | None] = mapped_column(String(255), nullable=True)  # stored encrypted

    # Location / group
    group_id: Mapped[int | None] = mapped_column(ForeignKey("camera_groups.id"), nullable=True)
    group: Mapped["CameraGroup | None"] = relationship("CameraGroup", back_populates="cameras")
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Status
    status: Mapped[CameraStatus] = mapped_column(
        Enum(CameraStatus), default=CameraStatus.OFFLINE, nullable=False
    )
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    resolution: Mapped[str | None] = mapped_column(String(32), nullable=True)  # e.g. "1920x1080"

    # AI settings per camera
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_model: Mapped[str] = mapped_column(String(64), default="yolov8n")
    ai_confidence: Mapped[float] = mapped_column(Float, default=0.45)
    ai_scheduler_interval: Mapped[int] = mapped_column(Integer, default=5)  # seconds 0-60
    ai_detect_classes: Mapped[list | None] = mapped_column(JSON, nullable=True)  # ["person","car"]

    # Region of Interest – list of polygons [{label, points: [[x,y],...]}]
    roi_zones: Mapped[list | None] = mapped_column(JSON, nullable=True)

    # Recording
    recording_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    snapshot_enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    # Metadata
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    thumbnail_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    detections: Mapped[list["Detection"]] = relationship(  # noqa: F821
        "Detection", back_populates="camera", cascade="all, delete-orphan"
    )
    alerts: Mapped[list["Alert"]] = relationship(  # noqa: F821
        "Alert", back_populates="camera", cascade="all, delete-orphan"
    )
    alert_rules: Mapped[list["AlertRule"]] = relationship(  # noqa: F821
        "AlertRule", back_populates="camera", cascade="all, delete-orphan"
    )
    recordings: Mapped[list["Recording"]] = relationship(  # noqa: F821
        "Recording", back_populates="camera", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Camera id={self.id} name={self.name} status={self.status}>"
