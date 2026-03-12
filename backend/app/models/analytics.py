"""
app/models/analytics.py
"""
from __future__ import annotations
from datetime import datetime, timezone, date

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, JSON, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class HeatmapSnapshot(Base):
    __tablename__ = "heatmap_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    camera_id: Mapped[int] = mapped_column(
        ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour: Mapped[int | None] = mapped_column(Integer, nullable=True)        # 0–23 or None (daily)
    detected_class: Mapped[str] = mapped_column(String(64), default="person")
    heatmap_path: Mapped[str] = mapped_column(String(512), nullable=False)  # PNG file path
    point_data: Mapped[list | None] = mapped_column(JSON, nullable=True)    # [[x,y,count],...]
    total_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class DetectionTrend(Base):
    """Aggregated detection counts per camera per hour."""
    __tablename__ = "detection_trends"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    camera_id: Mapped[int] = mapped_column(
        ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hour: Mapped[int] = mapped_column(Integer, nullable=False)              # 0–23
    detected_class: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    count: Mapped[int] = mapped_column(Integer, default=0)
    avg_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
