"""
app/api/v1/endpoints/system_settings.py
"""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings as app_settings
from app.core.deps import require_admin, require_viewer
from app.db.database import get_db
from app.models.recording import SystemSettings
from app.models.user import User
from app.services.storage_service import get_storage_usage, purge_old_files

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("")
async def list_settings(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    result = await db.execute(select(SystemSettings))
    rows = result.scalars().all()
    return [{"key": r.key, "value": r.value, "value_json": r.value_json, "description": r.description} for r in rows]


@router.put("/{key}")
async def upsert_setting(
    key: str,
    value: str | None = None,
    value_json: Any = None,
    description: str | None = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    result = await db.execute(select(SystemSettings).where(SystemSettings.key == key))
    setting = result.scalar_one_or_none()
    if setting:
        if value is not None:
            setting.value = value
        if value_json is not None:
            setting.value_json = value_json
        if description is not None:
            setting.description = description
    else:
        setting = SystemSettings(key=key, value=value, value_json=value_json, description=description)
        db.add(setting)
    await db.commit()
    return {"key": key, "saved": True}


@router.get("/storage/usage")
async def storage_usage(_: User = Depends(require_viewer)):
    return get_storage_usage()


@router.post("/storage/purge")
async def purge_storage(_: User = Depends(require_admin)):
    removed = purge_old_files()
    return {"files_removed": removed, "storage": get_storage_usage()}


@router.get("/ai/models")
async def list_ai_models(_: User = Depends(require_viewer)):
    from app.services.ai_engine import get_available_models, AVAILABLE_MODELS
    return {"models": get_available_models(), "details": AVAILABLE_MODELS}


@router.get("/app/info")
async def app_info(_: User = Depends(require_viewer)):
    return {
        "name": app_settings.APP_NAME,
        "version": app_settings.APP_VERSION,
        "default_model": app_settings.DEFAULT_AI_MODEL,
        "scheduler_interval": app_settings.AI_SCHEDULER_INTERVAL_SECONDS,
    }
