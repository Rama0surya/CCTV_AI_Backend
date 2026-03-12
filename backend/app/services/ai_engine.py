"""
app/services/ai_engine.py
──────────────────────────
Core AI detection engine supporting:
- Multiple YOLO models (v8n, v10n, v11n, …)
- Per-camera model selection
- Configurable scheduler interval (0–60 s)
- ROI zone hit detection
- Line crossing detection
- Heatmap accumulation
"""
from __future__ import annotations

import asyncio
import io
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from loguru import logger

from app.core.config import settings

from concurrent.futures import ProcessPoolExecutor
import asyncio

# ── Available YOLO models ────────────────────────────────────────────────────
AVAILABLE_MODELS: Dict[str, str] = {
    "yolov8n": "yolov8n.pt",
    "yolov8s": "yolov8s.pt",
    "yolov8m": "yolov8m.pt",
    "yolov8l": "yolov8l.pt",
    "yolov8x": "yolov8x.pt",
    "yolov9n": "yolov9n.pt",
    "yolov9s": "yolov9s.pt",
    "yolov10n": "yolov10n.pt",
    "yolov10s": "yolov10s.pt",
    "yolov11n": "yolo11n.pt",
    "yolov11s": "yolo11s.pt",
    "yolov11m": "yolo11m.pt",
}
# max_workers=2 means max 2 cameras inferring simultaneously
_process_pool = ProcessPoolExecutor(max_workers=2)

# Loaded model cache  {model_name: YOLO instance}
_model_cache: Dict[str, Any] = {}

# Per-camera detection tasks  {camera_id: asyncio.Task}
_camera_tasks: Dict[int, asyncio.Task] = {}

# Per-camera heatmap accumulator  {camera_id: np.ndarray}
_heatmap_accumulators: Dict[int, np.ndarray] = {}


def get_available_models() -> List[str]:
    return list(AVAILABLE_MODELS.keys())


def _load_model(model_name: str) -> Any:
    """Load (and cache) a YOLO model by name."""
    if model_name in _model_cache:
        return _model_cache[model_name]

    try:
        from ultralytics import YOLO  # lazy import

        weight_file = AVAILABLE_MODELS.get(model_name, f"{model_name}.pt")
        model_path = os.path.join(settings.MODELS_DIR, weight_file)

        # If not in local models dir, ultralytics auto-downloads
        if not os.path.exists(model_path):
            model_path = weight_file   # let ultralytics resolve

        logger.info(f"Loading AI model: {model_name} from {model_path}")
        model = YOLO(model_path)
        _model_cache[model_name] = model
        logger.success(f"Model {model_name} loaded successfully.")
        return model
    except Exception as exc:
        logger.error(f"Failed to load model {model_name}: {exc}")
        raise


def _point_in_polygon(px: float, py: float, polygon: List[Dict]) -> bool:
    """Ray-casting point-in-polygon test (normalised coords)."""
    n = len(polygon)
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]["x"], polygon[i]["y"]
        xj, yj = polygon[j]["x"], polygon[j]["y"]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def _check_line_crossing(
    cx: float, cy: float, prev_cx: float, prev_cy: float, line: Dict
) -> Optional[str]:
    """
    Determine if a point crossed a line between frames.
    Returns "in", "out", or None.
    """
    # Simplified: check which side of the line the point is on
    x1, y1, x2, y2 = line["x1"], line["y1"], line["x2"], line["y2"]
    cross = (x2 - x1) * (cy - y1) - (y2 - y1) * (cx - x1)
    prev_cross = (x2 - x1) * (prev_cy - y1) - (y2 - y1) * (prev_cx - x1)
    if cross * prev_cross < 0:
        return "in" if cross < 0 else "out"
    return None


def detect_frame(
    frame: np.ndarray,
    model_name: str,
    confidence: float = 0.45,
    target_classes: Optional[List[str]] = None,
    roi_zones: Optional[List[Dict]] = None,
) -> List[Dict[str, Any]]:
    """
    Run inference on a single frame.
    Returns list of detection dicts.
    """
    model = _load_model(model_name)

    h, w = frame.shape[:2]
    results = model(frame, conf=confidence, verbose=False)

    detections: List[Dict[str, Any]] = []
    for result in results:
        boxes = result.boxes
        if boxes is None:
            continue
        for box in boxes:
            cls_id = int(box.cls[0])
            cls_name = model.names[cls_id]

            if target_classes and cls_name not in target_classes:
                continue

            conf_val = float(box.conf[0])
            x1, y1, x2, y2 = box.xyxy[0].tolist()

            # Normalise
            nx = x1 / w
            ny = y1 / h
            nw = (x2 - x1) / w
            nh = (y2 - y1) / h

            # Centre
            cx = nx + nw / 2
            cy = ny + nh / 2

            # Which ROI zone (if any) contains this detection
            hit_zone: Optional[str] = None
            if roi_zones:
                for zone in roi_zones:
                    if not zone.get("active", True):
                        continue
                    if _point_in_polygon(cx, cy, zone.get("points", [])):
                        hit_zone = zone.get("label")
                        break

            detections.append({
                "detected_class": cls_name,
                "confidence": conf_val,
                "bbox_x": nx,
                "bbox_y": ny,
                "bbox_w": nw,
                "bbox_h": nh,
                "center_x": cx,
                "center_y": cy,
                "roi_zone": hit_zone,
                "heatmap_x": cx,
                "heatmap_y": cy,
                "pixel_x1": int(x1),
                "pixel_y1": int(y1),
                "pixel_x2": int(x2),
                "pixel_y2": int(y2),
            })

    return detections


def draw_detections(
    frame: np.ndarray,
    detections: List[Dict],
    roi_zones: Optional[List[Dict]] = None,
) -> np.ndarray:
    """Annotate a frame with bounding boxes and ROI zones."""
    h, w = frame.shape[:2]
    out = frame.copy()

    # Draw ROI zones
    if roi_zones:
        for zone in roi_zones:
            if not zone.get("active", True):
                continue
            pts = [(int(p["x"] * w), int(p["y"] * h)) for p in zone.get("points", [])]
            if len(pts) >= 3:
                color_hex = zone.get("color", "#00FF00").lstrip("#")
                r, g, b = tuple(int(color_hex[i:i+2], 16) for i in (0, 2, 4))
                cv2.polylines(out, [np.array(pts)], isClosed=True, color=(b, g, r), thickness=2)
                cv2.putText(out, zone.get("label", ""), pts[0],
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (b, g, r), 2)

    # Draw detections
    for d in detections:
        x1 = int(d["bbox_x"] * w)
        y1 = int(d["bbox_y"] * h)
        x2 = x1 + int(d["bbox_w"] * w)
        y2 = y1 + int(d["bbox_h"] * h)
        label = f"{d['detected_class']} {d['confidence']:.2f}"
        if d.get("roi_zone"):
            label += f" [{d['roi_zone']}]"
        color = (0, 255, 0)
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        cv2.putText(out, label, (x1, y1 - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

    return out


def capture_frame_from_source(stream_url: str, stream_type: str) -> Optional[np.ndarray]:
    """
    Grab a single frame from any supported source.
    Returns ndarray or None on failure.
    """
    try:
        if stream_type == "ftp":
            # FTP: URL like ftp://user:pass@host/path/image.jpg
            import urllib.request
            with urllib.request.urlopen(stream_url, timeout=10) as resp:
                data = np.frombuffer(resp.read(), dtype=np.uint8)
                return cv2.imdecode(data, cv2.IMREAD_COLOR)

        elif stream_type in ("rtsp", "hls", "http", "webcam"):
            cap = cv2.VideoCapture()
            cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000)
            cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            cap.open(stream_url)
            ret, frame = cap.read()
            cap.release()
            return frame if ret else None

    except Exception as exc:
        logger.warning(f"Frame capture failed for {stream_url}: {exc}")
        return None


def save_snapshot(
    frame: np.ndarray,
    camera_id: int,
    timestamp: Optional[datetime] = None,
    annotated: bool = False,
) -> Optional[str]:
    """Save a JPEG snapshot and return its relative path."""
    try:
        ts = timestamp or datetime.now(timezone.utc)
        date_dir = os.path.join(settings.SNAPSHOTS_DIR, str(camera_id), ts.strftime("%Y-%m-%d"))
        os.makedirs(date_dir, exist_ok=True)
        filename = f"{ts.strftime('%H%M%S_%f')}_{'ann' if annotated else 'raw'}.jpg"
        filepath = os.path.join(date_dir, filename)
        cv2.imwrite(filepath, frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        # Return relative path from storage root
        return os.path.relpath(filepath, settings.STORAGE_BASE)
    except Exception as exc:
        logger.error(f"Failed to save snapshot for camera {camera_id}: {exc}")
        return None


def accumulate_heatmap(camera_id: int, detections: List[Dict], frame_shape: Tuple[int, int]):
    """Add detection centres to the per-camera heatmap accumulator."""
    h, w = frame_shape
    if camera_id not in _heatmap_accumulators:
        _heatmap_accumulators[camera_id] = np.zeros((h, w), dtype=np.float32)

    acc = _heatmap_accumulators[camera_id]
    if acc.shape != (h, w):
        # Resize accumulator if resolution changed
        _heatmap_accumulators[camera_id] = cv2.resize(acc, (w, h))
        acc = _heatmap_accumulators[camera_id]

    for d in detections:
        px = int(d.get("heatmap_x", 0.5) * w)
        py = int(d.get("heatmap_y", 0.5) * h)
        px = max(0, min(w - 1, px))
        py = max(0, min(h - 1, py))
        acc[py, px] += 1.0
        # Gaussian spread
        cv2.GaussianBlur(acc, (21, 21), 0, dst=acc)


def render_heatmap(camera_id: int, output_path: str) -> Optional[str]:
    """Render the accumulated heatmap to a PNG and return the path."""
    if camera_id not in _heatmap_accumulators:
        return None
    acc = _heatmap_accumulators[camera_id]
    if acc.max() == 0:
        return None
    norm = cv2.normalize(acc, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    heatmap_colored = cv2.applyColorMap(norm, cv2.COLORMAP_JET)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    cv2.imwrite(output_path, heatmap_colored)
    return output_path


def test_connection(stream_url: str, stream_type: str) -> Dict[str, Any]:
    start = time.monotonic()
    try:
        if stream_type == "ftp":
            import urllib.request
            with urllib.request.urlopen(stream_url, timeout=5) as resp:
                resp.read(1024)
            return {
                "success": True, "fps": None, "resolution": None,
                "latency_ms": round((time.monotonic() - start) * 1000, 1),
                "stream_type": stream_type, "error": None,
            }

        cap = cv2.VideoCapture()
        # ✅ Set timeout BEFORE opening — 5 seconds max
        cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000)
        cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000)
        cap.open(stream_url)

        if not cap.isOpened():
            return {"success": False, "fps": None, "resolution": None,
                    "latency_ms": None, "stream_type": None, "error": "Cannot open stream"}

        ret, frame = cap.read()
        latency_ms = (time.monotonic() - start) * 1000

        if not ret:
            cap.release()
            return {"success": False, "fps": None, "resolution": None,
                    "latency_ms": None, "stream_type": None,
                    "error": "Stream opened but no frame received"}

        fps = cap.get(cv2.CAP_PROP_FPS) or None
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()

        return {
            "success": True,
            "fps": round(fps, 2) if fps else None,
            "resolution": f"{w}x{h}" if w and h else None,
            "latency_ms": round(latency_ms, 1),
            "stream_type": stream_type,
            "error": None,
        }
    except Exception as exc:
        return {"success": False, "fps": None, "resolution": None,
                "latency_ms": None, "stream_type": None, "error": str(exc)}