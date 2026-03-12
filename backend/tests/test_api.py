"""
tests/test_api.py
──────────────────
Basic API integration tests (no real camera/AI needed).
"""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

from app.main import app


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_health(client: AsyncClient):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"


@pytest.mark.asyncio
async def test_login_default_admin(client: AsyncClient):
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": "admin", "password": "admin1234"},
    )
    assert r.status_code == 200
    data = r.json()
    assert "access_token" in data
    return data["access_token"]


@pytest.mark.asyncio
async def test_list_cameras_unauthenticated(client: AsyncClient):
    r = await client.get("/api/v1/cameras")
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_dashboard_summary(client: AsyncClient):
    # Login first
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": "admin", "password": "admin1234"},
    )
    token = r.json()["access_token"]

    r = await client.get(
        "/api/v1/dashboard/summary",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    data = r.json()
    assert "camera_status" in data
    assert "active_alerts" in data
    assert "storage_usage" in data


@pytest.mark.asyncio
async def test_create_camera(client: AsyncClient):
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": "admin", "password": "admin1234"},
    )
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    r = await client.post(
        "/api/v1/cameras",
        json={
            "name": "Test RTSP Camera",
            "stream_type": "rtsp",
            "stream_url": "rtsp://192.168.1.100:554/stream",
            "ai_enabled": False,
        },
        headers=headers,
    )
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Test RTSP Camera"
    assert data["stream_type"] == "rtsp"
    camera_id = data["id"]

    # Get it back
    r2 = await client.get(f"/api/v1/cameras/{camera_id}", headers=headers)
    assert r2.status_code == 200

    # Delete
    r3 = await client.delete(f"/api/v1/cameras/{camera_id}", headers=headers)
    assert r3.status_code == 204


@pytest.mark.asyncio
async def test_alert_rule_crud(client: AsyncClient):
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": "admin", "password": "admin1234"},
    )
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    r = await client.post(
        "/api/v1/alerts/rules",
        json={
            "name": "Person Intrusion",
            "trigger_type": "zone_intrusion",
            "severity": "high",
            "target_classes": ["person"],
            "roi_zones": ["Zone A"],
        },
        headers=headers,
    )
    assert r.status_code == 201
    rule_id = r.json()["id"]

    # Toggle off
    r2 = await client.patch(
        f"/api/v1/alerts/rules/{rule_id}",
        json={"is_active": False},
        headers=headers,
    )
    assert r2.status_code == 200
    assert r2.json()["is_active"] is False

    # Delete
    r3 = await client.delete(f"/api/v1/alerts/rules/{rule_id}", headers=headers)
    assert r3.status_code == 204
