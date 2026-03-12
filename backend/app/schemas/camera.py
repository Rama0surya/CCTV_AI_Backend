"""
app/schemas/camera.py
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator

from app.models.camera import CameraStatus, StreamType


# ── Camera Group ──────────────────────────────────────────────────────────────

class CameraGroupCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: Optional[str] = None
    location: Optional[str] = None


class CameraGroupOut(CameraGroupCreate):
    id: int
    created_at: datetime
    camera_count: int = 0
    model_config = {"from_attributes": True}


# ── ROI Zone ──────────────────────────────────────────────────────────────────

class ROIPoint(BaseModel):
    x: float = Field(..., ge=0.0, le=1.0)  # normalised 0-1
    y: float = Field(..., ge=0.0, le=1.0)


class ROIZone(BaseModel):
    label: str
    zone_type: str = "polygon"  # polygon | line
    points: List[ROIPoint]
    color: Optional[str] = "#00FF00"
    active: bool = True


# ── Camera ────────────────────────────────────────────────────────────────────

class CameraCreate(BaseModel):
    model_config = {"protected_namespaces": ()}
    name: str = Field(..., min_length=1, max_length=128)
    description: Optional[str] = None
    stream_type: StreamType
    stream_url: str = Field(..., min_length=1, max_length=1024)
    username: Optional[str] = None
    password: Optional[str] = None
    group_id: Optional[int] = None
    location: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    ai_enabled: bool = False
    ai_model: str = "yolov8n"
    ai_confidence: float = Field(default=0.45, ge=0.1, le=1.0)
    ai_scheduler_interval: int = Field(default=5, ge=0, le=60)
    ai_detect_classes: Optional[List[str]] = None
    roi_zones: Optional[List[ROIZone]] = None
    recording_enabled: bool = False
    snapshot_enabled: bool = True


class CameraUpdate(BaseModel):
    model_config = {"protected_namespaces": ()}
    name: Optional[str] = None
    description: Optional[str] = None
    stream_type: Optional[StreamType] = None
    stream_url: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    group_id: Optional[int] = None
    location: Optional[str] = None
    ai_enabled: Optional[bool] = None
    ai_model: Optional[str] = None
    ai_confidence: Optional[float] = Field(default=None, ge=0.1, le=1.0)
    ai_scheduler_interval: Optional[int] = Field(default=None, ge=0, le=60)
    ai_detect_classes: Optional[List[str]] = None
    roi_zones: Optional[List[ROIZone]] = None
    recording_enabled: Optional[bool] = None
    snapshot_enabled: Optional[bool] = None
    is_active: Optional[bool] = None


class CameraROIUpdate(BaseModel):
    roi_zones: List[ROIZone]


class CameraOut(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    stream_type: StreamType
    stream_url: str
    group_id: Optional[int] = None
    group_name: Optional[str] = None
    location: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    status: CameraStatus
    last_seen: Optional[datetime] = None
    fps: Optional[float] = None
    resolution: Optional[str] = None
    ai_enabled: bool
    ai_model: str
    ai_confidence: float
    ai_scheduler_interval: int
    ai_detect_classes: Optional[List[str]] = None
    roi_zones: Optional[List[Dict]] = None
    recording_enabled: bool
    snapshot_enabled: bool
    is_active: bool
    thumbnail_path: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True,
                    "protected_namespaces": ()
                    }


class ConnectionTestResult(BaseModel):
    success: bool
    fps: Optional[float] = None
    resolution: Optional[str] = None
    latency_ms: Optional[float] = None
    error: Optional[str] = None
    stream_type: Optional[str] = None
    
class CameraGroupUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    location: Optional[str] = None
