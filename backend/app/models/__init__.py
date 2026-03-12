"""
app/models/__init__.py
──────────────────────
All ORM models – imported here so Base.metadata sees them all.
"""
from app.models.user import User, UserRole
from app.models.camera import Camera, CameraGroup, CameraStatus, StreamType
from app.models.detection import Detection, DetectionClass
from app.models.alert import Alert, AlertRule, AlertSeverity, TriggerType
from app.models.analytics import HeatmapSnapshot, DetectionTrend
from app.models.recording import Recording
from app.models.settings import SystemSettings

__all__ = [
    "User", "UserRole",
    "Camera", "CameraGroup", "CameraStatus", "StreamType",
    "Detection", "DetectionClass",
    "Alert", "AlertRule", "AlertSeverity", "TriggerType",
    "HeatmapSnapshot", "DetectionTrend",
    "Recording",
    "SystemSettings",
]
