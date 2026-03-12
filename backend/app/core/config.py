"""
app/core/config.py
──────────────────
Central configuration loaded from environment / .env file.
"""
from __future__ import annotations

import os
from typing import List
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ───────────────────────────────────────────────────────────────
    APP_NAME: str = "AI CCTV Monitoring Dashboard"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # ── Security ──────────────────────────────────────────────────────────
    SECRET_KEY: str = "change-me-in-production-must-be-at-least-32-characters"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # ── Database ──────────────────────────────────────────────────────────
    DATABASE_URL: str = "sqlite+aiosqlite:///./storage/cctv.db"

    # ── Storage ───────────────────────────────────────────────────────────
    STORAGE_BASE: str = "./storage"
    SNAPSHOTS_DIR: str = "./storage/snapshots"
    RECORDINGS_DIR: str = "./storage/recordings"
    HEATMAPS_DIR: str = "./storage/heatmaps"
    MAX_STORAGE_BYTES: int = 107_374_182_400  # 100 GB
    SNAPSHOT_RETENTION_DAYS: int = 30
    RECORDING_RETENTION_DAYS: int = 7
    MODELS_DIR: str = "./storage/models"

    # ── AI Engine ─────────────────────────────────────────────────────────
    DEFAULT_AI_MODEL: str = "yolov8n"
    AI_CONFIDENCE_THRESHOLD: float = 0.45
    AI_SCHEDULER_INTERVAL_SECONDS: int = 5   # 0–60

    # ── CORS ──────────────────────────────────────────────────────────────
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:8080",
    ]

    # ── WebSocket ─────────────────────────────────────────────────────────
    WS_HEARTBEAT_INTERVAL: int = 30

    # ── MediaMTX ──────────────────────────────────────────────────────────────
    MEDIAMTX_HOST: str = "localhost"
    MEDIAMTX_API_PORT: int = 9997
    MEDIAMTX_RTSP_PORT: int = 8554
    MEDIAMTX_HLS_PORT: int = 8888
    MEDIAMTX_WEBRTC_PORT: int = 8889
    MEDIAMTX_RTMP_PORT: int = 1935

        # ── Alerts ────────────────────────────────────────────────────────────
    ALERT_EMAIL_ENABLED: bool = False
    ALERT_EMAIL_HOST: str = "smtp.gmail.com"
    ALERT_EMAIL_PORT: int = 587
    ALERT_EMAIL_USER: str = ""
    ALERT_EMAIL_PASS: str = ""
    ALERT_WEBHOOK_URL: str = ""

    @field_validator("AI_SCHEDULER_INTERVAL_SECONDS")
    @classmethod
    def clamp_scheduler_interval(cls, v: int) -> int:
        return max(0, min(60, v))

    def ensure_dirs(self) -> None:
        for d in [
            self.STORAGE_BASE,
            self.SNAPSHOTS_DIR,
            self.RECORDINGS_DIR,
            self.HEATMAPS_DIR,
            self.MODELS_DIR,
        ]:
            os.makedirs(d, exist_ok=True)


settings = Settings()
