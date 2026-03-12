# 🎥 AI CCTV Monitoring Dashboard — Backend API

A production-ready **FastAPI** backend for an AI-powered CCTV monitoring system.  
Supports multiple cameras, real-time YOLO detection, smart alerts, heatmaps, analytics, and multi-role user management.

---

## ✨ Feature Overview

| Module | Features |
|---|---|
| **Dashboard** | Online cameras, active alerts, storage usage, live snapshot grid, recent detections |
| **Cameras** | Add / edit / delete cameras, group/location management, ROI zone editor, AI toggle, model switcher, connection test |
| **Live View** | Live snapshot endpoint, AI overlay toggle, FPS display |
| **AI Engine** | YOLO v8n/v8s/v9n/v10n/v11n support, model switching, configurable scheduler (0–60s) |
| **Alerts & Rules** | Object detected, zone intrusion/exit, line crossing, crowd threshold, loitering |
| **Analytics** | Activity heatmap, detection trends, historical data, class summary |
| **Settings** | Storage management, retention policies, AI engine config |
| **Users** | CRUD, roles (superadmin/admin/operator/viewer), per-camera access control |
| **Streams** | RTSP, HLS, HTTP, FTP, Webcam |
| **Real-time** | WebSocket push for alerts, detections, camera status |

---

## 🗂️ Project Structure

```
cctv_backend/
├── app
│   ├── api
│   │   ├── v1
│   │   │   ├── endpoints
│   │   │   │   ├── __init__.py
│   │   │   │   ├── alerts.py
│   │   │   │   ├── analytics.py
│   │   │   │   ├── auth.py
│   │   │   │   ├── cameras.py
│   │   │   │   ├── dashboard.py
│   │   │   │   ├── detections.py
│   │   │   │   ├── recordings.py
│   │   │   │   ├── stream.py
│   │   │   │   ├── system_settings.py
│   │   │   │   ├── users.py
│   │   │   │   └── websocket.py
│   │   │   ├── __init__.py
│   │   │   └── router.py
│   │   └── __init__.py
│   ├── core
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── deps.py
│   │   └── security.py
│   ├── db
│   │   ├── __init__.py
│   │   └── database.py
│   ├── models
│   │   ├── __init__.py
│   │   ├── alert.py
│   │   ├── analytics.py
│   │   ├── camera.py
│   │   ├── detection.py
│   │   ├── recording.py
│   │   ├── settings.py
│   │   └── user.py
│   ├── schemas
│   │   ├── __init__.py
│   │   ├── alert.py
│   │   ├── analytics.py
│   │   ├── camera.py
│   │   ├── common.py
│   │   ├── detection.py
│   │   ├── recording.py
│   │   └── user.py
│   ├── services
│   │   ├── __init__.py
│   │   ├── ai_engine.py
│   │   ├── alert_service.py
│   │   ├── camera_scheduler.py
│   │   ├── mediamtx_service.py
│   │   ├── storage_service.py
│   │   └── websocket_manager.py
│   ├── utils
│   │   ├── __init__.py
│   │   └── stream_embed.py
│   ├── __init__.py
│   └── main.py
├── mediamtx
│   ├── LICENSE
│   ├── mediamtx.exe
│   └── mediamtx.yml
├── scripts
├── storage
│   ├── heatmaps
│   ├── models
│   ├── recordings
│   ├── snapshots
│   └── cctv.db
├── tests
│   ├── __init__.py
│   ├── test_ai_engine.py
│   ├── test_alerts.py
│   ├── test_api.py
│   ├── test_detections.py
│   └── test_recordings.py
├── .env.example
├── Dockerfile
├── README.md
├── docker-compose.yml
├── mediamtx.native.yml
├── pytest.ini
├── requirements.txt
└── run.py
```

---

## 🔐 1. Authentication (`/api/v1/auth`)

### `POST /auth/login`
| Detail | Value |
|---|---|
| **Auth** | ❌ None (public) |
| **Request** | `OAuth2PasswordRequestForm` — `username` + `password` (form-encoded) |
| **Response** | `Token { access_token, token_type, user: UserOut }` |
| **Logic** | Verifies password with bcrypt → updates `last_login` → creates JWT with claims `{sub, role, username, exp, iat}` |
| **Token Lifetime** | 24 hours (configurable via `ACCESS_TOKEN_EXPIRE_MINUTES`) |

```json
// Response
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "user": {
    "id": 1, "username": "admin", "email": "admin@cctv.com",
    "role": "superadmin", "is_active": true, ...
  }
}
```

### `GET /auth/me`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Bearer JWT (any active user) |
| **Response** | `UserOut` — current user's profile |

---

## 📸 2. Camera Management (`/api/v1/cameras`)

### `GET /cameras`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Any active user |
| **Query Params** | `group_id`, `status`, `skip` (default 0), `limit` (default 100) |
| **Access Control** | Non-admin users only see cameras listed in their `camera_access` array |
| **Response** | `List[CameraOut]` with eagerly loaded `group_name` |

### `POST /cameras`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Request Body** | `CameraCreate` |
| **Side Effects** | If `ai_enabled=true` → registers in APScheduler. MediaMTX path auto-created. |

```json
// CameraCreate
{
  "name": "Lobby Camera",
  "stream_type": "rtsp",              // rtsp | hls | http | ftp | webcam
  "stream_url": "rtsp://192.168.1.100:554/stream",
  "username": "admin",                // optional stream auth
  "password": "pass123",
  "group_id": 1,                      // optional
  "location": "Building A - Lobby",
  "latitude": -6.2088,               // optional
  "longitude": 106.8456,
  "ai_enabled": false,
  "ai_model": "yolov8n",             // 12 models supported
  "ai_confidence": 0.45,             // 0.1–1.0
  "ai_scheduler_interval": 5,        // 0–60 seconds
  "ai_detect_classes": ["person", "car"],  // null = all classes
  "roi_zones": [                      // optional
    {
      "label": "Entrance",
      "zone_type": "polygon",
      "points": [{"x": 0.1, "y": 0.1}, {"x": 0.4, "y": 0.1}, ...],
      "color": "#FF0000",
      "active": true
    }
  ],
  "recording_enabled": false,
  "snapshot_enabled": true
}
```

### `GET /cameras/{id}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Camera access check (user must have access to this camera) |
| **Response** | `CameraOut` — full camera details including AI settings, ROI zones, status |

### `PATCH /cameras/{id}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Request** | `CameraUpdate` (all fields optional) |
| **Side Effects** | Re-registers scheduler if AI settings change. Updates MediaMTX path if stream URL changes. |

### `DELETE /cameras/{id}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Admin+ |
| **Side Effects** | Unregisters from scheduler. Removes MediaMTX path. Cascades delete to detections, alerts, rules, recordings. |
| **Status** | `204 No Content` |

### `PUT /cameras/{id}/roi`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Request** | `{ roi_zones: [ROIZone] }` — list of polygon zones with normalized coords (0.0–1.0) |
| **Response** | Updated `CameraOut` |

### `POST /cameras/{id}/ai/toggle`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Logic** | Flips `ai_enabled` boolean. Registers/unregisters from scheduler accordingly. |
| **Response** | Updated `CameraOut` |

### `POST /cameras/{id}/ai/model`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Query Param** | `model_name` (e.g., `yolov8n`, `yolov11m`) |
| **Validation** | Checks against 12 available models, returns 400 if unknown |
| **Response** | Updated `CameraOut` |

### `POST /cameras/{id}/test`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Camera access check |
| **Logic** | Runs in thread pool. Opens stream with 5s timeout → reads one frame → reports FPS, resolution, latency. Updates camera status (ONLINE/OFFLINE). |
| **Response** | `ConnectionTestResult { success, fps, resolution, latency_ms, error, stream_type }` |

### `GET /cameras/{id}/snapshot`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Camera access check |
| **Rate Limit** | ⚡ 10 requests/minute per IP |
| **Query Param** | `ai_overlay` (bool) — if true, runs YOLO + draws bounding boxes + ROI zones |
| **Logic** | Captures frame → (optional AI inference + annotation) → saves JPEG → returns `FileResponse` |
| **Response** | `image/jpeg` binary |

### `GET /cameras/models/available`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Response** | `{ models: ["yolov8n", "yolov8s", ..., "yolov11m"] }` |

---

## 👥 3. Camera Groups (`/api/v1/camera-groups`)

### `GET /camera-groups`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Response** | `List[CameraGroupOut]` — each includes `camera_count` |

### `POST /camera-groups`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Request** | `{ name, description?, location? }` |
| **Status** | `201 Created` |

### `PATCH /camera-groups/{id}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Request** | `CameraGroupUpdate` (all optional) |

### `DELETE /camera-groups/{id}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Admin+ |
| **Status** | `204 No Content` |

---

## 🚨 4. Alerts & Rules (`/api/v1/alerts`)

### `GET /alerts`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Query Params** | `camera_id`, `severity`, `unresolved_only`, `unacknowledged_only`, `skip`, `limit` (default 50) |
| **Response** | `PaginatedResponse[AlertOut] { items, total, limit, offset, total_pages }` |

### `GET /alerts/{id}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Response** | `AlertOut` — single alert with full details |

```json
// AlertOut
{
  "id": 42,
  "camera_id": 1,
  "rule_id": 5,
  "title": "[HIGH] Zone Intrusion — Lobby Camera",
  "message": "Trigger: zone_intrusion\nCamera: Lobby\n  • person: 3 detected",
  "severity": "high",
  "trigger_type": "zone_intrusion",
  "snapshot_path": "snapshots/1/2026-03-12/120530_ann.jpg",
  "detection_data": {
    "detections": [{"class": "person", "confidence": 0.87, "roi_zone": "Entrance"}],
    "total": 3
  },
  "is_acknowledged": false,
  "acknowledged_at": null,
  "is_resolved": false,
  "resolved_at": null,
  "timestamp": "2026-03-12T12:05:30Z"
}
```

### `POST /alerts/acknowledge`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Request** | `{ alert_ids: [1, 2, 3] }` — bulk acknowledge |
| **Logic** | Sets `is_acknowledged=true`, records `acknowledged_by` (user ID) and `acknowledged_at` |

### `POST /alerts/{id}/resolve`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Logic** | Sets `is_resolved=true` and `resolved_at` timestamp |

---

### Alert Rules Sub-API (`/api/v1/alerts/rules`)

### `GET /alerts/rules`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Query Param** | `camera_id` (optional filter) |
| **Response** | `List[AlertRuleOut]` |

### `POST /alerts/rules`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Request** | `AlertRuleCreate` |
| **Status** | `201 Created` |

```json
// AlertRuleCreate
{
  "camera_id": 1,                    // null = global rule (all cameras)
  "name": "Entrance Intrusion",
  "description": "Alert when person enters restricted zone",
  "severity": "high",                // low | medium | high | critical
  "trigger_type": "zone_intrusion",  // 9 trigger types ↓
  "target_classes": ["person"],      // null = all classes
  "roi_zones": ["Entrance Zone"],    // ROI zone labels to watch
  "crossing_lines": null,            // for line_crossing rules
  "confidence_threshold": 0.45,
  "crowd_threshold": null,           // for crowd rules
  "loitering_seconds": null,         // for loitering rules
  "schedule_start": "22:00",         // restrict to time window
  "schedule_end": "06:00",
  "notify_email": false,
  "notify_webhook": true,
  "notify_in_app": true,
  "cooldown_seconds": 60             // flood prevention
}
```

**Supported trigger types:**

| Trigger | Implementation | Description |
|---|---|---|
| `object_detected` | ✅ Full | Any matching object detected |
| `zone_intrusion` | ✅ Full | Object enters a ROI zone |
| `crowd` | ✅ Full | Count of objects ≥ threshold |
| `motion` | ✅ Full | Any detection counts as motion |
| `camera_offline` | ✅ Full | Camera goes offline |
| `camera_online` | ✅ Full | Camera comes back online |
| `line_crossing` | 🟡 Stub | Needs multi-frame object tracking |
| `zone_exit` | 🟡 Stub | Needs previous-frame tracking |
| `loitering` | 🟡 Stub | Needs persistent object tracking |

### `GET /alerts/rules/{id}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Response** | `AlertRuleOut` |

### `PATCH /alerts/rules/{id}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Request** | `AlertRuleUpdate` (all fields optional) |

### `DELETE /alerts/rules/{id}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Status** | `204 No Content` |

---

## 🔍 5. Detections (`/api/v1/detections`)

### `GET /detections`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Query Params** | `camera_id`, `detected_class`, `model_name`, `confidence_min`, `roi_zone`, `date_from`, `date_to`, `limit` (max 500), `offset` |
| **Response** | `PaginatedResponse[DetectionOut] { items, total, limit, offset, total_pages }` |

```json
// DetectionOut
{
  "id": 1234,
  "camera_id": 1,
  "model_name": "yolov8n",
  "detected_class": "person",
  "confidence": 0.92,
  "bbox_x": 0.15,      // normalized 0–1
  "bbox_y": 0.20,
  "bbox_w": 0.12,
  "bbox_h": 0.45,
  "roi_zone": "Entrance Zone",
  "snapshot_path": "snapshots/1/2026-03-12/120530_ann.jpg",
  "count_in_frame": 3,
  "timestamp": "2026-03-12T12:05:30Z",
  "raw_result": null   // optional full YOLO JSON
}
```

> [!NOTE]
> Detections are created automatically by the camera scheduler — there is no manual POST endpoint.

---

## 📊 6. Analytics (`/api/v1/analytics`)

### `POST /analytics/heatmap`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Rate Limit** | ⚡ 5 requests/minute per IP |
| **Request** | `{ camera_id, date_from, date_to, detected_class }` |
| **Logic** | Queries detection coords from DB → builds 640×480 accumulator → GaussianBlur → JET colormap → saves PNG |
| **Response** | `image/png` (FileResponse) |

### `GET /analytics/trends`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Query Params** | `camera_id` (required), `detected_class` (default "person"), `date_from`, `date_to` |
| **Logic** | Aggregates detections per hour via SQLite `strftime` |
| **Response** | `DetectionTrendOut { camera_id, detected_class, date_from, date_to, data: [{timestamp, count, avg_confidence}] }` |

### `GET /analytics/historical`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Query Params** | `camera_id`, `detected_class`, `date_from`, `date_to`, `group_by` (hour\|day\|week), `limit` (default 500) |
| **Logic** | Time-bucketed aggregation with count + avg confidence per class |
| **Response** | `[{ bucket, detected_class, count, avg_confidence }]` |

### `GET /analytics/summary/classes`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Query Params** | `camera_id` (optional), `days` (default 7) |
| **Response** | `[{ class: "person", count: 1523 }, { class: "car", count: 421 }]` — sorted descending |

---

## 📋 7. Dashboard (`/api/v1/dashboard`)

### `GET /dashboard/summary`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Response** | `DashboardSummary` — aggregated system overview |

```json
// DashboardSummary
{
  "camera_status": {
    "total": 8, "online": 5, "offline": 2, "error": 1, "disabled": 0
  },
  "active_alerts": {
    "total_active": 3, "critical": 1, "high": 1, "medium": 1, "low": 0
  },
  "storage_usage": {
    "total_bytes": 107374182400,
    "used_bytes": 5243289600,
    "free_bytes": 102130892800,
    "snapshots_bytes": 3221225472,
    "recordings_bytes": 1610612736,
    "heatmaps_bytes": 411451392,
    "retention_days_snapshot": 30,
    "retention_days_recording": 7
  },
  "live_snapshots": [
    { "camera_id": 1, "camera_name": "Lobby", "status": "online",
      "snapshot_path": "...", "ai_enabled": true, "fps": 25.0 }
  ],
  "recent_detections": [
    { "id": 1234, "camera_id": 1, "camera_name": "Lobby",
      "detected_class": "person", "confidence": 0.92,
      "snapshot_path": "...", "timestamp": "2026-03-12T12:05:30Z" }
  ],
  "detections_today": 1523,
  "detections_this_hour": 87
}
```

---

## 🎥 8. Streaming (`/api/v1/stream`)

### `POST /stream/auth`
| Detail | Value |
|---|---|
| **Auth** | Called by MediaMTX (not exposed in OpenAPI schema) |
| **Logic** | Validates JWT from `password` field or `?token=` query string. Checks user camera access. Allows unauthenticated reads by default. |

### `GET /stream/{camera_id}/urls`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Any active user (with camera access check) |
| **Response** | Stream URLs + status |

```json
{
  "camera_id": 1,
  "camera_name": "Lobby Camera",
  "stream_type": "rtsp",
  "status": "online",
  "urls": {
    "webrtc": "http://localhost:8889/camera_1",
    "webrtc_iframe": "http://localhost:8889/camera_1",
    "hls": "http://localhost:8888/camera_1/index.m3u8",
    "hls_page": "http://localhost:8888/camera_1",
    "rtsp": "rtsp://localhost:8554/camera_1",
    "protocol": "webrtc+hls"
  },
  "active_readers": 2,
  "source_state": "ready",
  "recommended": "webrtc"
}
```

### `GET /stream/{camera_id}/urls/batch`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Logic** | Returns stream URLs for ALL cameras the user has access to |
| **Response** | `[{ camera_id, camera_name, stream_type, status, urls }]` |

### `GET /stream/status/paths`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Logic** | Queries MediaMTX `/v3/paths/list` API |
| **Response** | `{ paths: [...], count: N }` |

### `GET /stream/status/webrtc`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Response** | `{ sessions: [...], count: N }` — active WebRTC viewer sessions |

### `GET /stream/status/hls`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Response** | `{ muxers: [...], count: N }` — active HLS muxer instances |

### `POST /stream/{camera_id}/enable`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Logic** | Register/re-register camera in MediaMTX |
| **Response** | `{ success, path_name, urls }` |

### `DELETE /stream/{camera_id}/disable`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Operator+ |
| **Logic** | Removes camera path from MediaMTX (stops streaming) |
| **Response** | `{ success: bool }` |

---

## 👤 9. User Management (`/api/v1/users`)

### `GET /users`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Admin+ |
| **Query Params** | `skip`, `limit` (default 50) |
| **Response** | `List[UserOut]` |

### `POST /users`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Admin+ |
| **Validation** | `username` and `email` must be unique |
| **Status** | `201 Created` |

```json
// UserCreate
{
  "username": "operator1",          // min 3, max 64 chars
  "email": "operator@cctv.com",
  "full_name": "John Operator",
  "role": "operator",               // superadmin | admin | operator | viewer
  "password": "secure-pw-123",      // min 8 chars
  "camera_access": [1, 2, 3]        // null = access to ALL cameras
}
```

### `GET /users/{id}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Self or Admin+ |
| **Logic** | Users can view their own profile; admins can view anyone |

### `PATCH /users/{id}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Self or Admin+ |
| **Request** | `UserUpdate { full_name?, email?, role?, is_active?, camera_access?, notes? }` |

### `POST /users/{id}/change-password`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Self only |
| **Request** | `{ current_password, new_password }` |
| **Validation** | Verifies old password before updating |

### `DELETE /users/{id}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Admin+ |
| **Safety** | Cannot delete yourself |
| **Status** | `204 No Content` |

---

## 🎬 10. Recordings (`/api/v1/recordings`)

### `GET /recordings`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Any active user |
| **Query Params** | `camera_id`, `page` (default 1), `page_size` (default 20, max 100) |
| **Response** | `{ items, total, page, page_size }` |

### `GET /recordings/{id}/download`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Any active user |
| **Logic** | Validates file exists on disk → returns `FileResponse` |

### `DELETE /recordings/{id}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Any active user |
| **Logic** | Removes file from disk + deletes DB record |
| **Status** | `204 No Content` |

---

## ⚙️ 11. System Settings (`/api/v1/settings`)

### `GET /settings`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Admin+ |
| **Response** | `[{ key, value, value_json, description }]` — all system settings |

### `PUT /settings/{key}`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Admin+ |
| **Logic** | Upsert — creates if key doesn't exist, updates if it does |
| **Request** | `value`, `value_json`, `description` (all optional) |

### `GET /settings/storage/usage`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Response** | `StorageUsage` — bytes breakdown for snapshots/recordings/heatmaps |

### `POST /settings/storage/purge`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Admin+ |
| **Logic** | Deletes files older than retention policy (30 days snapshots, 7 days recordings) |
| **Response** | `{ files_removed: N, storage: StorageUsage }` |

### `GET /settings/ai/models`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Response** | `{ models: [...], details: { model_name: weight_file } }` |

### `GET /settings/app/info`
| Detail | Value |
|---|---|
| **Auth** | 🔒 Viewer+ |
| **Response** | `{ name, version, default_model, scheduler_interval }` |

---

## 🔌 12. WebSocket (`/api/v1/ws`)

### `ws://host/api/v1/ws?token=<JWT>&cameras=1,2,3`
| Detail | Value |
|---|---|
| **Auth** | JWT token via `?token=` query param |
| **Subscribe** | Optional `cameras` param (comma-separated IDs). Omit = subscribe to all. |

**Connection lifecycle:**

```mermaid
sequenceDiagram
    participant Browser
    participant Server
    participant CCTV Pipeline
    
    Browser->>Server: WS Connect (?token=JWT&cameras=1,2)
    Server->>Browser: {"type":"connected", "subscribed_cameras":[1,2]}
    
    loop Every 30s
        Server->>Browser: {"type":"heartbeat"}
    end
    
    CCTV Pipeline->>Server: Detection on Camera 1
    Server->>Browser: {"type":"alert", "camera_id":1, "severity":"high", ...}
    
    Browser->>Server: {"type":"subscribe", "cameras":[1,2,3]}
    Server->>Browser: {"type":"subscribed", "cameras":[1,2,3]}
```

**Pushed event types:**

| Event | Triggered By | Payload Fields |
|---|---|---|
| `connected` | On initial connection | `message`, `subscribed_cameras` |
| `alert` | Alert rule fires | `camera_id`, `camera_name`, `title`, `severity`, `trigger_type`, `snapshot_path`, `timestamp` |
| `detection` | Camera scheduler | Detection summary data |
| `status` | Camera status change | Camera state info |
| `heartbeat` | Timer (every 30s) | Empty |
| `subscribed` | Client re-subscribes | `cameras` (new list) |

---

## 🏥 13. Health (`/health`)

### `GET /health`
| Detail | Value |
|---|---|
| **Auth** | ❌ None (public) |
| **Response** | `{ status: "healthy", version: "1.0.0" }` |
| **Used By** | Docker health check |

---

## 🔐 Role Permission Matrix

| Endpoint Category | Superadmin | Admin | Operator | Viewer |
|---|---|---|---|---|
| Login / Me | ✅ | ✅ | ✅ | ✅ |
| List Cameras | ✅ (all) | ✅ (all) | ✅ (restricted) | ✅ (restricted) |
| Create/Edit Cameras | ✅ | ✅ | ✅ | ❌ |
| Delete Cameras | ✅ | ✅ | ❌ | ❌ |
| Toggle AI / Switch Model | ✅ | ✅ | ✅ | ❌ |
| Edit ROI Zones | ✅ | ✅ | ✅ | ❌ |
| View Detections/Alerts | ✅ | ✅ | ✅ | ✅ |
| Create/Edit Alert Rules | ✅ | ✅ | ✅ | ❌ |
| Acknowledge/Resolve Alerts | ✅ | ✅ | ✅ | ❌ |
| Analytics/Dashboard | ✅ | ✅ | ✅ | ✅ |
| Manage Users | ✅ | ✅ | ❌ | ❌ |
| System Settings (write) | ✅ | ✅ | ❌ | ❌ |
| Storage Purge | ✅ | ✅ | ❌ | ❌ |
| Enable/Disable Streams | ✅ | ✅ | ✅ | ❌ |
