"""
app/main.py
────────────
FastAPI application factory with:
  - CORS
  - DB initialization
  - Camera scheduler startup
  - Static file serving for snapshots/heatmaps
  - Global exception handlers
  - Auto-seeded superadmin account
"""
from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger

from app.core.config import settings
from app.db.database import init_db
from app.api.v1.router import api_router

from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.core.limiter import limiter

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.services.storage_service import auto_purge

from app.services.ai_engine import _process_pool



async def seed_superadmin() -> None:
    """Create default superadmin if no users exist."""
    from app.db.database import AsyncSessionLocal
    from app.models.user import User, UserRole
    from app.core.security import get_password_hash
    from sqlalchemy import select, func

    async with AsyncSessionLocal() as db:
        count = (await db.execute(select(func.count(User.id)))).scalar()
        if count == 0:
            admin = User(
                username="admin",
                email="admin@cctv.com",
                full_name="Super Administrator",
                hashed_password=get_password_hash("admin1234"),
                role=UserRole.SUPERADMIN,
                is_active=True,
                is_verified=True,
            )
            db.add(admin)
            await db.commit()
            logger.warning(
                "⚠️  Default superadmin created: admin / admin1234  "
                "— CHANGE THIS PASSWORD IMMEDIATELY"
            )

scheduler = AsyncIOScheduler()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / Shutdown."""
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    settings.ensure_dirs()
    await init_db()
    await seed_superadmin()

    from app.services.camera_scheduler import startup_scheduler
    await startup_scheduler()

    # ── MediaMTX sync ─────────────────────────────────────────────────
    from app.services.mediamtx_service import sync_all_cameras
    asyncio.create_task(sync_all_cameras())

    # ✅ Scheduler must start BEFORE yield (startup, not shutdown)
    scheduler.add_job(
        auto_purge,
        trigger="interval",
        hours=24,
        id="auto_purge",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Auto-purge scheduler started — runs every 24h")

    yield  # ← application runs here, only ONE yield allowed

    # ── Shutdown (everything below yield runs on shutdown) ─────────────
    from app.services.camera_scheduler import shutdown_scheduler
    await shutdown_scheduler()

    scheduler.shutdown(wait=False)
    _process_pool.shutdown(wait=False)

    from app.services import mediamtx_service
    await mediamtx_service.shutdown()
    logger.info("Application shutdown complete.")


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        lifespan=lifespan,
        description=(
            "AI CCTV Monitoring Dashboard Backend API. "
            "Supports RTSP/HLS/FTP cameras, YOLO detection, "
            "ROI zones, line-crossing alerts, heatmaps and analytics."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    # ── CORS ──────────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── API Routes ────────────────────────────────────────────────────────
    app.include_router(api_router)

    # ── Static files (snapshots, heatmaps) ───────────────────────────────
    os.makedirs(settings.STORAGE_BASE, exist_ok=True)
    app.mount("/storage", StaticFiles(directory=settings.STORAGE_BASE), name="storage")

    # ── Global error handlers ─────────────────────────────────────────────
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        # Don't mask SlowAPI errors
        if isinstance(exc, RateLimitExceeded):
            return await _rate_limit_exceeded_handler(request, exc)
            
        logger.error(f"Unhandled error on {request.url}: {exc}")
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )

    @app.get("/health", tags=["Health"])
    async def health():
        return {"status": "healthy", "version": settings.APP_VERSION}

    return app


app = create_app()
