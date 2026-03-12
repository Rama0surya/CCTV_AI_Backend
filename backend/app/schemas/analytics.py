"""
app/schemas/dashboard.py  +  app/schemas/analytics.py
"""
from __future__ import annotations
from datetime import datetime, date
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


# ── Dashboard ──────────────────────────────────────────────────────────────────

class CameraStatusSummary(BaseModel):
    total: int
    online: int
    offline: int
    error: int
    disabled: int


class StorageUsage(BaseModel):
    total_bytes: int
    used_bytes: int
    free_bytes: int
    snapshots_bytes: int
    recordings_bytes: int
    heatmaps_bytes: int
    retention_days_snapshot: int
    retention_days_recording: int


class RecentDetectionItem(BaseModel):
    id: int
    camera_id: int
    camera_name: str
    detected_class: str
    confidence: float
    snapshot_path: Optional[str] = None
    timestamp: datetime


class ActiveAlertSummary(BaseModel):
    total_active: int
    critical: int
    high: int
    medium: int
    low: int


class LiveSnapshotItem(BaseModel):
    camera_id: int
    camera_name: str
    status: str
    snapshot_path: Optional[str] = None
    last_updated: Optional[datetime] = None
    ai_enabled: bool
    fps: Optional[float] = None


class DashboardSummary(BaseModel):
    camera_status: CameraStatusSummary
    active_alerts: ActiveAlertSummary
    storage_usage: StorageUsage
    live_snapshots: List[LiveSnapshotItem]
    recent_detections: List[RecentDetectionItem]
    detections_today: int
    detections_this_hour: int


# ── Analytics ─────────────────────────────────────────────────────────────────

class HeatmapRequest(BaseModel):
    camera_id: int
    date_from: date
    date_to: date
    detected_class: str = "person"


class HeatmapOut(BaseModel):
    camera_id: int
    date: date
    hour: Optional[int] = None
    detected_class: str
    heatmap_url: str
    total_count: int
    created_at: datetime
    model_config = {"from_attributes": True}


class TrendDataPoint(BaseModel):
    timestamp: str
    count: int
    avg_confidence: float


class DetectionTrendOut(BaseModel):
    camera_id: int
    detected_class: str
    date_from: date
    date_to: date
    data: List[TrendDataPoint]


class HistoricalQuery(BaseModel):
    camera_id: Optional[int] = None
    detected_class: Optional[str] = None
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    group_by: str = "hour"  # hour | day | week
