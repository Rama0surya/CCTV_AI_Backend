"""
app/api/v1/endpoints/alerts.py
──────────────────────────────
Alert management:
  - CRUD for alert rules
  - List / acknowledge / resolve alerts
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, func

from app.core.deps import get_current_active_user, require_operator, require_viewer
from app.db.database import get_db
from app.models.alert import Alert, AlertRule
from app.models.user import User
from app.schemas.alert import (
    AlertAcknowledge, AlertOut, AlertRuleCreate, AlertRuleOut, AlertRuleUpdate,
)
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/alerts", tags=["Alerts"])


@router.get("", response_model=PaginatedResponse[AlertOut])
async def list_alerts(
    camera_id: Optional[int] = None,
    severity: Optional[str] = None,
    unresolved_only: bool = False,
    unacknowledged_only: bool = False,
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_viewer),
):
    q = select(Alert).order_by(Alert.timestamp.desc())
    if camera_id:           q = q.where(Alert.camera_id == camera_id)
    if severity:            q = q.where(Alert.severity == severity)
    if unresolved_only:     q = q.where(Alert.is_resolved == False)
    if unacknowledged_only: q = q.where(Alert.is_acknowledged == False)

    # ✅ Count before pagination
    count_result = await db.execute(select(func.count()).select_from(q.subquery()))
    total = count_result.scalar_one()

    result = await db.execute(q.offset(skip).limit(limit))
    items = result.scalars().all()

    return {
        "items": items, "total": total,
        "limit": limit, "offset": skip,
        "total_pages": -(-total // limit),
    }

# ── Alert Rules ───────────────────────────────────────────────────────────────

@router.get("/rules", response_model=List[AlertRuleOut])
async def list_rules(
    camera_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_viewer),
):
    q = select(AlertRule)
    if camera_id:
        q = q.where(AlertRule.camera_id == camera_id)
    result = await db.execute(q)
    return result.scalars().all()


@router.post("/rules", response_model=AlertRuleOut, status_code=201)
async def create_rule(
    payload: AlertRuleCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_operator),
):
    rule = AlertRule(**payload.model_dump())
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return rule


@router.get("/rules/{rule_id}", response_model=AlertRuleOut)
async def get_rule(
    rule_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_viewer),
):
    result = await db.execute(select(AlertRule).where(AlertRule.id == rule_id))
    rule = result.scalar_one_or_none()
    if not rule:
        raise HTTPException(404)
    return rule


@router.patch("/rules/{rule_id}", response_model=AlertRuleOut)
async def update_rule(
    rule_id: int,
    payload: AlertRuleUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_operator),
):
    result = await db.execute(select(AlertRule).where(AlertRule.id == rule_id))
    rule = result.scalar_one_or_none()
    if not rule:
        raise HTTPException(404)
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(rule, field, val)
    await db.commit()
    await db.refresh(rule)
    return rule


@router.delete("/rules/{rule_id}", status_code=204)
async def delete_rule(
    rule_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_operator),
):
    result = await db.execute(select(AlertRule).where(AlertRule.id == rule_id))
    rule = result.scalar_one_or_none()
    if not rule:
        raise HTTPException(404)
    await db.delete(rule)
    await db.commit()


# ── Alert Instances ────────────────────────────────────────────────────────────

# @router.get("", response_model=List[AlertOut])
# async def list_alerts(
#     camera_id: Optional[int] = None,
#     severity: Optional[str] = None,
#     unresolved_only: bool = False,
#     unacknowledged_only: bool = False,
#     skip: int = 0,
#     limit: int = 50,
#     db: AsyncSession = Depends(get_db),
#     _: User = Depends(require_viewer),
# ):
#     q = select(Alert).order_by(Alert.timestamp.desc())
#     if camera_id:
#         q = q.where(Alert.camera_id == camera_id)
#     if severity:
#         q = q.where(Alert.severity == severity)
#     if unresolved_only:
#         q = q.where(Alert.is_resolved == False)  # noqa
#     if unacknowledged_only:
#         q = q.where(Alert.is_acknowledged == False)  # noqa
#     result = await db.execute(q.offset(skip).limit(limit))
#     return result.scalars().all()


@router.get("/{alert_id}", response_model=AlertOut)
async def get_alert(
    alert_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_viewer),
):
    result = await db.execute(select(Alert).where(Alert.id == alert_id))
    alert = result.scalar_one_or_none()
    if not alert:
        raise HTTPException(404)
    return alert


@router.post("/acknowledge", status_code=200)
async def acknowledge_alerts(
    payload: AlertAcknowledge,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_operator),
):
    now = datetime.now(timezone.utc)
    await db.execute(
        update(Alert)
        .where(Alert.id.in_(payload.alert_ids))
        .values(is_acknowledged=True, acknowledged_by=current_user.id, acknowledged_at=now)
    )
    await db.commit()
    return {"acknowledged": len(payload.alert_ids)}


@router.post("/{alert_id}/resolve", status_code=200)
async def resolve_alert(
    alert_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_operator),
):
    now = datetime.now(timezone.utc)
    await db.execute(
        update(Alert)
        .where(Alert.id == alert_id)
        .values(is_resolved=True, resolved_at=now)
    )
    await db.commit()
    return {"resolved": True}
