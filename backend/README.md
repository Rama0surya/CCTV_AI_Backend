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
├── app/
│   ├── api/v1/
│   │   └── endpoints/
│   │       ├── auth.py            # Login, /me
│   │       ├── users.py           # User CRUD
│   │       ├── cameras.py         # Camera CRUD + AI + ROI + test
│   │       ├── detections.py      # Query detections
│   │       ├── alerts.py          # Alert rules + alert instances
│   │       ├── analytics.py       # Heatmaps, trends, historical
│   │       ├── dashboard.py       # Dashboard summary
│   │       ├── system_settings.py # Storage, AI config
│   │       └── websocket.py       # Real-time WS events
│   ├── core/
│   │   ├── config.py              # Settings (pydantic-settings)
│   │   ├── security.py            # JWT + password hashing
│   │   └── deps.py                # FastAPI dependency injection
│   ├── db/
│   │   └── database.py            # Async SQLAlchemy engine
│   ├── models/                    # SQLAlchemy ORM models
│   │   ├── user.py
│   │   ├── camera.py
│   │   ├── detection.py
│   │   ├── alert.py
│   │   ├── analytics.py
│   │   └── recording.py
│   ├── schemas/                   # Pydantic request/response schemas
│   ├── services/
│   │   ├── ai_engine.py           # YOLO inference, frame capture, heatmap
│   │   ├── camera_scheduler.py    # APScheduler per-camera AI tasks
│   │   ├── alert_service.py       # Rule evaluation + notification dispatch
│   │   ├── storage_service.py     # Storage metrics, purge, heatmap generation
│   │   └── websocket_manager.py   # WS connection pool + broadcast
│   └── main.py                    # App factory + lifespan
├── storage/
│   ├── snapshots/                 # Per-camera dated JPEG snapshots
│   ├── recordings/                # Video recordings
│   └── heatmaps/                  # Generated heatmap PNGs
├── tests/
│   └── test_api.py
├── run.py
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

---

## 🚀 Quick Start

### 1. Clone & install

```bash
git clone <repo>
cd cctv_backend

# Create virtual environment
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Copy environment config
cp .env.example .env
# Edit .env as needed (change SECRET_KEY at minimum)
```

### 2. Run

```bash
python run.py
```

API will be live at `http://localhost:8000`  
Interactive docs: `http://localhost:8000/docs`

### 3. Default login

```
Username: admin
Password: admin1234
```
⚠️ Change this immediately via `PATCH /api/v1/users/{id}` with a password change.

---

## 🐳 Docker

```bash
docker-compose up --build
```

---

## 📡 API Endpoints Summary

### Authentication
| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/auth/login` | Login (form: username, password) |
| GET | `/api/v1/auth/me` | Current user info |

### Cameras
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/cameras` | List all cameras |
| POST | `/api/v1/cameras` | Add camera |
| GET | `/api/v1/cameras/{id}` | Get camera details |
| PATCH | `/api/v1/cameras/{id}` | Edit camera (name, stream, group…) |
| DELETE | `/api/v1/cameras/{id}` | Delete camera |
| PUT | `/api/v1/cameras/{id}/roi` | Edit Region of Interest zones |
| POST | `/api/v1/cameras/{id}/ai/toggle` | Toggle AI detection on/off |
| POST | `/api/v1/cameras/{id}/ai/model?model_name=yolov8n` | Switch YOLO model |
| POST | `/api/v1/cameras/{id}/test` | Test connection (returns FPS, resolution) |
| GET | `/api/v1/cameras/{id}/snapshot?ai_overlay=true` | Live snapshot (with optional AI overlay) |
| GET | `/api/v1/cameras/models/available` | List all supported YOLO models |

### Camera Groups
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/camera-groups` | List groups |
| POST | `/api/v1/camera-groups` | Create group |
| DELETE | `/api/v1/camera-groups/{id}` | Delete group |

### Alerts & Rules
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/alerts/rules` | List alert rules |
| POST | `/api/v1/alerts/rules` | Create alert rule |
| PATCH | `/api/v1/alerts/rules/{id}` | Edit rule |
| DELETE | `/api/v1/alerts/rules/{id}` | Delete rule |
| GET | `/api/v1/alerts` | List fired alerts |
| POST | `/api/v1/alerts/acknowledge` | Acknowledge alerts |
| POST | `/api/v1/alerts/{id}/resolve` | Resolve alert |

### Detections
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/detections` | Query detections (filterable by camera, class, model, date) |

### Analytics
| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/analytics/heatmap` | Generate activity heatmap PNG |
| GET | `/api/v1/analytics/trends` | Detection trends over time |
| GET | `/api/v1/analytics/historical` | Historical group-by (hour/day/week) |
| GET | `/api/v1/analytics/summary/classes` | Top detected classes |

### Dashboard
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/dashboard/summary` | Full dashboard snapshot |

### Settings
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/settings/storage/usage` | Storage stats |
| POST | `/api/v1/settings/storage/purge` | Purge old files |
| GET | `/api/v1/settings/ai/models` | Available YOLO models |
| GET | `/api/v1/settings/app/info` | App version info |

### Users
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/users` | List users (admin) |
| POST | `/api/v1/users` | Create user |
| PATCH | `/api/v1/users/{id}` | Edit user |
| DELETE | `/api/v1/users/{id}` | Delete user |
| POST | `/api/v1/users/{id}/change-password` | Change password |

### WebSocket
```
ws://localhost:8000/api/v1/ws?token=<JWT>&cameras=1,2,3
```
**Event types pushed:**
- `connected` – on connect
- `alert` – new alert fired
- `detection` – new detection (broadcasted from scheduler)
- `status` – camera status change
- `heartbeat` – keep-alive every 30s

---

## 🤖 AI Models Supported

| Key | Weights File | Notes |
|---|---|---|
| `yolov8n` | yolov8n.pt | Default – fast, lightweight |
| `yolov8s` | yolov8s.pt | Small |
| `yolov8m` | yolov8m.pt | Medium accuracy |
| `yolov8l` | yolov8l.pt | Large |
| `yolov8x` | yolov8x.pt | Most accurate |
| `yolov9n` | yolov9n.pt | YOLOv9 nano |
| `yolov10n` | yolov10n.pt | YOLOv10 nano |
| `yolov11n` | yolo11n.pt | YOLOv11 nano |
| `yolov11s` | yolo11s.pt | YOLOv11 small |
| `yolov11m` | yolo11m.pt | YOLOv11 medium |

Models are auto-downloaded by `ultralytics` on first use.  
To pre-download: place `.pt` files in `./storage/models/`.

---

## 🔐 Roles

| Role | Access |
|---|---|
| `superadmin` | Full access to everything |
| `admin` | Full access, cannot delete self |
| `operator` | Add/edit cameras, manage alerts, toggle AI |
| `viewer` | Read-only, dashboard, analytics |

Per-camera access: set `camera_access: [1,2,3]` on a user to restrict them to specific cameras.

---

## ⚙️ AI Scheduler

The scheduler interval is configurable **per camera** from **0 to 60 seconds**.

- `0` → uses 1 second minimum (near real-time)
- `5` → captures + detects every 5 seconds (default)
- `60` → once per minute (low-resource mode)

Change at runtime: `PATCH /api/v1/cameras/{id}` with `{ "ai_scheduler_interval": 10 }`

---

## 🗺️ ROI Zone Format

```json
[
  {
    "label": "Entrance Zone",
    "zone_type": "polygon",
    "points": [
      {"x": 0.1, "y": 0.1},
      {"x": 0.4, "y": 0.1},
      {"x": 0.4, "y": 0.6},
      {"x": 0.1, "y": 0.6}
    ],
    "color": "#FF0000",
    "active": true
  }
]
```
Coordinates are **normalised (0.0–1.0)** relative to frame width/height.

---

## 🧪 Tests

```bash
pytest tests/ -v
```

---

## 📦 Environment Variables

See `.env.example` for all options. Key ones:

```env
SECRET_KEY=your-secret              # JWT signing key
DATABASE_URL=sqlite+aiosqlite:///./storage/cctv.db
DEFAULT_AI_MODEL=yolov8n
AI_SCHEDULER_INTERVAL_SECONDS=5     # 0-60
MAX_STORAGE_BYTES=107374182400      # 100GB
SNAPSHOT_RETENTION_DAYS=30
RECORDING_RETENTION_DAYS=7
```

---

## 📡 MediaMTX Video Streaming Integration

MediaMTX acts as the **media router** between your cameras and the browser. FastAPI manages it via its REST API on port 9997.

### Architecture

```
IP Camera (RTSP/HLS/RTMP)
        │
        ▼
   MediaMTX :8554          ← ingests + re-muxes stream
   ├── WebRTC  :8889        ← browser live view (lowest latency ~100–300ms)
   ├── HLS     :8888        ← browser fallback (2–5s latency)
   └── RTSP    :8554        ← re-stream to other tools (VLC, FFmpeg)
        │
        ▼
   FastAPI :8000
   ├── GET /api/v1/stream/{id}/urls   ← returns stream URLs to frontend
   ├── POST /api/v1/stream/auth       ← MediaMTX calls this to validate JWT
   └── GET /api/v1/stream/status/paths ← viewer counts, bytes, health
```

### Browser Live View – Two Options

**Option A: WebRTC iframe (recommended, lowest latency)**
```html
<!-- No JS library needed. MediaMTX serves its own player page. -->
<iframe
  src="http://localhost:8889/camera_1?token=<YOUR_JWT>"
  style="width:100%; height:100%; border:0;"
  scrolling="no"
  allowfullscreen>
</iframe>
```

**Option B: HLS with hls.js (broadest compatibility)**
```html
<video id="player" autoplay muted controls></video>
<script src="https://cdn.jsdelivr.net/npm/hls.js@latest"></script>
<script>
  var hls = new Hls({ lowLatencyMode: true, backBufferLength: 0 });
  hls.loadSource('http://localhost:8888/camera_1/index.m3u8');
  hls.attachMedia(document.getElementById('player'));
</script>
```

### Fetching Stream URLs from the API

```javascript
// 1. Login and get token
const { access_token } = await fetch('/api/v1/auth/login', {
  method: 'POST',
  body: new URLSearchParams({ username: 'admin', password: 'admin1234' })
}).then(r => r.json());

// 2. Get stream URLs for camera
const info = await fetch('/api/v1/stream/1/urls', {
  headers: { Authorization: `Bearer ${access_token}` }
}).then(r => r.json());

// info.urls.webrtc_iframe  → use in <iframe src="...">
// info.urls.hls            → use with hls.js
// info.recommended         → "webrtc" or "snapshot"
```

### Protocol Support per Camera Type

| Camera Type | MediaMTX Source | WebRTC | HLS | Notes |
|---|---|---|---|---|
| RTSP | `rtsp://...` | ✅ | ✅ | Most IP cameras |
| HLS | `http://...m3u8` | ✅ | ✅ | Re-muxed by MediaMTX |
| RTMP | `rtmp://...` | ✅ | ✅ | OBS / encoders |
| HTTP | `http://...` | ✅ | ✅ | HTTP streams |
| FTP | *(snapshot only)* | ❌ | ❌ | JPEG snapshots via AI engine |
| Webcam | local only | ✅ | ✅ | FFmpeg push required |

### Startup Sequence

1. MediaMTX starts (Docker or binary)
2. FastAPI starts, calls `sync_all_cameras()` — registers every active camera as a MediaMTX path
3. When a camera is added/edited/deleted via API, MediaMTX path is updated instantly
4. Frontend calls `GET /api/v1/stream/{id}/urls` → gets WebRTC + HLS URLs
5. Browser plays via `<iframe>` (WebRTC) or `hls.js` (HLS)

### Running without Docker

```bash
# 1. Download MediaMTX binary
wget https://github.com/bluenviron/mediamtx/releases/latest/download/mediamtx_linux_amd64.tar.gz
tar -xzf mediamtx_linux_amd64.tar.gz
cp mediamtx.yml ./mediamtx.yml   # use the one from this repo

# 2. Start MediaMTX
./mediamtx

# 3. Start FastAPI (in another terminal)
python run.py
```

### Ports Summary

| Service | Port | Protocol | Purpose |
|---|---|---|---|
| FastAPI | 8000 | HTTP/WS | REST API + WebSocket |
| MediaMTX API | 9997 | HTTP | Internal management |
| MediaMTX WebRTC | 8889 | HTTP+UDP | Browser live view |
| MediaMTX HLS | 8888 | HTTP | Browser HLS fallback |
| MediaMTX RTSP | 8554 | TCP/UDP | Camera ingestion + re-stream |
| MediaMTX RTMP | 1935 | TCP | OBS / push sources |
| MediaMTX WebRTC ICE | 8189 | UDP | WebRTC ICE candidates |
