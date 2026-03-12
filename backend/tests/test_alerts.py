"""
tests/test_alerts.py
─────────────────────
Integration tests for /api/v1/alerts endpoints.
Covers alert listing, acknowledge (bulk), and resolve (single).
"""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

from app.main import app


# ── Shared fixtures ────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient) -> dict:
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": "admin", "password": "admin1234"},
    )
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest_asyncio.fixture
async def rule_id(client: AsyncClient, auth_headers: dict) -> int:
    """Creates a throwaway alert rule and returns its id."""
    r = await client.post(
        "/api/v1/alerts/rules",
        json={
            "name": "Test Rule",
            "trigger_type": "zone_intrusion",
            "severity": "low",
            "target_classes": ["person"],
            "roi_zones": ["Zone A"],
        },
        headers=auth_headers,
    )
    assert r.status_code == 201
    yield r.json()["id"]
    # Cleanup
    await client.delete(f"/api/v1/alerts/rules/{r.json()['id']}", headers=auth_headers)


# ── Auth guards ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_alerts_unauthenticated(client: AsyncClient):
    r = await client.get("/api/v1/alerts")
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_list_rules_unauthenticated(client: AsyncClient):
    r = await client.get("/api/v1/alerts/rules")
    assert r.status_code == 401


# ── Alert listing ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_alerts_returns_list(client: AsyncClient, auth_headers: dict):
    r = await client.get("/api/v1/alerts", headers=auth_headers)
    assert r.status_code == 200
    assert isinstance(r.json(), list)


@pytest.mark.asyncio
async def test_list_alerts_filter_unresolved(client: AsyncClient, auth_headers: dict):
    r = await client.get(
        "/api/v1/alerts?unresolved_only=true", headers=auth_headers
    )
    assert r.status_code == 200
    for alert in r.json():
        assert alert["is_resolved"] is False


@pytest.mark.asyncio
async def test_list_alerts_filter_unacknowledged(
    client: AsyncClient, auth_headers: dict
):
    r = await client.get(
        "/api/v1/alerts?unacknowledged_only=true", headers=auth_headers
    )
    assert r.status_code == 200
    for alert in r.json():
        assert alert["is_acknowledged"] is False


@pytest.mark.asyncio
async def test_list_alerts_pagination(client: AsyncClient, auth_headers: dict):
    r = await client.get(
        "/api/v1/alerts?skip=0&limit=5", headers=auth_headers
    )
    assert r.status_code == 200
    assert len(r.json()) <= 5


# ── Acknowledge (bulk) ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_acknowledge_empty_list(client: AsyncClient, auth_headers: dict):
    """Acknowledging an empty list must succeed gracefully."""
    r = await client.post(
        "/api/v1/alerts/acknowledge",
        json={"alert_ids": []},
        headers=auth_headers,
    )
    assert r.status_code == 200
    assert r.json()["acknowledged"] == 0


@pytest.mark.asyncio
async def test_acknowledge_nonexistent_ids(client: AsyncClient, auth_headers: dict):
    """Non-existent IDs must not raise errors — just acknowledge 0 rows."""
    r = await client.post(
        "/api/v1/alerts/acknowledge",
        json={"alert_ids": [999999, 999998]},
        headers=auth_headers,
    )
    assert r.status_code == 200


# ── Resolve (single) ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_resolve_nonexistent_alert(client: AsyncClient, auth_headers: dict):
    r = await client.post(
        "/api/v1/alerts/99999/resolve", headers=auth_headers
    )
    # Either 404 (if you guard it) or 200 with no rows updated — both are acceptable
    assert r.status_code in (200, 404)


# ── Alert rule CRUD (beyond test_api.py coverage) ─────────────────────────────

@pytest.mark.asyncio
async def test_get_rule_by_id(
    client: AsyncClient, auth_headers: dict, rule_id: int
):
    r = await client.get(f"/api/v1/alerts/rules/{rule_id}", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["id"] == rule_id


@pytest.mark.asyncio
async def test_get_rule_not_found(client: AsyncClient, auth_headers: dict):
    r = await client.get("/api/v1/alerts/rules/99999", headers=auth_headers)
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_update_rule_severity(
    client: AsyncClient, auth_headers: dict, rule_id: int
):
    r = await client.patch(
        f"/api/v1/alerts/rules/{rule_id}",
        json={"severity": "critical"},
        headers=auth_headers,
    )
    assert r.status_code == 200
    assert r.json()["severity"] == "critical"
