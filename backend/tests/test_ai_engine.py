"""
tests/test_ai_engine.py
────────────────────────
Integration tests for AI-related camera endpoints.
Uses a fake/offline camera so no real stream is needed.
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
async def camera_id(client: AsyncClient, auth_headers: dict) -> int:
    """Creates a throwaway camera and returns its id."""
    r = await client.post(
        "/api/v1/cameras",
        json={
            "name": "AI Test Camera",
            "stream_type": "rtsp",
            "stream_url": "rtsp://127.0.0.1:554/fake",
            "ai_enabled": False,
        },
        headers=auth_headers,
    )
    assert r.status_code == 201
    cam_id = r.json()["id"]
    yield cam_id
    # Cleanup
    await client.delete(f"/api/v1/cameras/{cam_id}", headers=auth_headers)


# ── AI toggle ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_toggle_ai_on(
    client: AsyncClient, auth_headers: dict, camera_id: int
):
    r = await client.post(
        f"/api/v1/cameras/{camera_id}/ai/toggle", headers=auth_headers
    )
    assert r.status_code == 200
    data = r.json()
    # Should return new ai_enabled state
    assert "ai_enabled" in data


@pytest.mark.asyncio
async def test_toggle_ai_nonexistent_camera(
    client: AsyncClient, auth_headers: dict
):
    r = await client.post(
        "/api/v1/cameras/99999/ai/toggle", headers=auth_headers
    )
    assert r.status_code == 404


# ── Model switching ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_switch_model_valid(
    client: AsyncClient, auth_headers: dict, camera_id: int
):
    r = await client.post(
        f"/api/v1/cameras/{camera_id}/ai/model?model_name=yolov8n",
        headers=auth_headers,
    )
    # 200 OK or 400 if model not downloaded — both acceptable in CI
    assert r.status_code in (200, 400)


@pytest.mark.asyncio
async def test_switch_model_invalid_name(
    client: AsyncClient, auth_headers: dict, camera_id: int
):
    """Passing a nonsense model name must return a clear error."""
    r = await client.post(
        f"/api/v1/cameras/{camera_id}/ai/model?model_name=not_a_real_model",
        headers=auth_headers,
    )
    assert r.status_code in (400, 422)


@pytest.mark.asyncio
async def test_list_available_models(client: AsyncClient, auth_headers: dict):
    r = await client.get(
        "/api/v1/cameras/models/available", headers=auth_headers
    )
    assert r.status_code == 200
    assert isinstance(r.json(), list)
    assert len(r.json()) > 0


# ── Snapshot (no real stream — expect 503, not 500) ───────────────────────────

@pytest.mark.asyncio
async def test_snapshot_offline_camera(
    client: AsyncClient, auth_headers: dict, camera_id: int
):
    """
    A fake stream URL means the camera is unreachable.
    Endpoint should return 503 (stream unavailable), not crash with 500.
    """
    r = await client.get(
        f"/api/v1/cameras/{camera_id}/snapshot", headers=auth_headers
    )
    assert r.status_code in (200, 503)


@pytest.mark.asyncio
async def test_snapshot_nonexistent_camera(
    client: AsyncClient, auth_headers: dict
):
    r = await client.get(
        "/api/v1/cameras/99999/snapshot", headers=auth_headers
    )
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_snapshot_unauthenticated(client: AsyncClient, camera_id: int):
    r = await client.get(f"/api/v1/cameras/{camera_id}/snapshot")
    assert r.status_code == 401


# ── ROI update ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_update_roi_valid(
    client: AsyncClient, auth_headers: dict, camera_id: int
):
    r = await client.put(
        f"/api/v1/cameras/{camera_id}/roi",
        json={
            "roi_zones": [
                {
                    "name": "Zone A",
                    "points": [[0, 0], [100, 0], [100, 100], [0, 100]],
                }
            ]
        },
        headers=auth_headers,
    )
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_update_roi_empty_zones(
    client: AsyncClient, auth_headers: dict, camera_id: int
):
    """Clearing all ROI zones must be allowed."""
    r = await client.put(
        f"/api/v1/cameras/{camera_id}/roi",
        json={"roi_zones": []},
        headers=auth_headers,
    )
    assert r.status_code == 200
    assert r.json()["roi_zones"] == []
