"""
app/schemas/detection.py
"""
from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class DetectionOut(BaseModel):
    id: int
    camera_id: int
    model_name: str
    detected_class: str
    confidence: float
    bbox_x: float
    bbox_y: float
    bbox_w: float
    bbox_h: float
    roi_zone: Optional[str] = None
    snapshot_path: Optional[str] = None
    count_in_frame: int
    timestamp: datetime
    raw_result: Optional[Dict[str, Any]] = None

    model_config = {"from_attributes": True}


class DetectionFilter(BaseModel):
    camera_id: Optional[int] = None
    detected_class: Optional[str] = None
    model_name: Optional[str] = None
    confidence_min: Optional[float] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    roi_zone: Optional[str] = None
    limit: int = 50
    offset: int = 0
