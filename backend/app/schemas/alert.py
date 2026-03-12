"""
app/schemas/alert.py
"""
from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.models.alert import AlertSeverity, TriggerType


class AlertRuleCreate(BaseModel):
    camera_id: Optional[int] = None
    name: str = Field(..., min_length=1, max_length=128)
    description: Optional[str] = None
    severity: AlertSeverity = AlertSeverity.MEDIUM
    trigger_type: TriggerType
    target_classes: Optional[List[str]] = None
    roi_zones: Optional[List[str]] = None
    crossing_lines: Optional[List[Dict]] = None
    confidence_threshold: float = Field(default=0.45, ge=0.1, le=1.0)
    crowd_threshold: Optional[int] = None
    loitering_seconds: Optional[int] = None
    schedule_start: Optional[str] = None
    schedule_end: Optional[str] = None
    notify_email: bool = False
    notify_webhook: bool = False
    notify_in_app: bool = True
    cooldown_seconds: int = Field(default=60, ge=0)


class AlertRuleUpdate(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = None
    severity: Optional[AlertSeverity] = None
    trigger_type: Optional[TriggerType] = None
    target_classes: Optional[List[str]] = None
    roi_zones: Optional[List[str]] = None
    crossing_lines: Optional[List[Dict]] = None
    confidence_threshold: Optional[float] = None
    crowd_threshold: Optional[int] = None
    schedule_start: Optional[str] = None
    schedule_end: Optional[str] = None
    notify_email: Optional[bool] = None
    notify_webhook: Optional[bool] = None
    notify_in_app: Optional[bool] = None
    cooldown_seconds: Optional[int] = None


class AlertRuleOut(AlertRuleCreate):
    id: int
    is_active: bool
    last_triggered: Optional[datetime] = None
    created_at: datetime
    model_config = {"from_attributes": True}


class AlertOut(BaseModel):
    id: int
    camera_id: Optional[int] = None
    rule_id: Optional[int] = None
    title: str
    message: str
    severity: AlertSeverity
    trigger_type: TriggerType
    snapshot_path: Optional[str] = None
    detection_data: Optional[Dict[str, Any]] = None
    is_acknowledged: bool
    acknowledged_at: Optional[datetime] = None
    is_resolved: bool
    resolved_at: Optional[datetime] = None
    timestamp: datetime
    model_config = {"from_attributes": True}


class AlertAcknowledge(BaseModel):
    alert_ids: List[int]
