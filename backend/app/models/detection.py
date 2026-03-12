"""
app/models/detection.py
"""
from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Integer, String, JSON, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class DetectionClass(str, enum.Enum):
    PERSON = "person"
    CAR = "car"
    TRUCK = "truck"
    MOTORCYCLE = "motorcycle"
    BICYCLE = "bicycle"
    BUS = "bus"
    ANIMAL = "animal"
    FACE = "face"
    WEAPON = "weapon"
    FIRE = "fire"
    SMOKE = "smoke"
    OTHER = "other"


class Detection(Base):
    __tablename__ = "detections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    camera_id: Mapped[int] = mapped_column(
        ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    camera: Mapped["Camera"] = relationship("Camera", back_populates="detections")  # noqa: F821

    # AI results
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    detected_class: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)

    # Bounding box (normalised 0–1)
    bbox_x: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_y: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_w: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_h: Mapped[float] = mapped_column(Float, nullable=False)

    # Full YOLO result JSON (all detections in the frame)
    raw_result: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Associated ROI zone name (if detection occurred in a zone)
    roi_zone: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # Snapshot path
    snapshot_path: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Heatmap coordinates (pixel position in frame for accumulation)
    heatmap_x: Mapped[float | None] = mapped_column(Float, nullable=True)
    heatmap_y: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Count in scene (how many of this class in same frame)
    count_in_frame: Mapped[int] = mapped_column(Integer, default=1)

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return f"<Detection id={self.id} class={self.detected_class} conf={self.confidence:.2f}>"
