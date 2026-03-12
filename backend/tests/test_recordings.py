"""
tests/test_recordings.py
─────────────────────────
Integration tests for the /api/v1/recordings endpoints.
Matches async style from test_api.py (AsyncClient + pytest_asyncio).
"""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

from app.main import app


# ── Shared fixture ─────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient) -> dict:
    """Returns Bearer auth headers for the default admin user."""
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": "admin", "password": "admin1234"},
    )
    assert r.status_code == 200
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ── List recordings ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_recordings_unauthenticated(client: AsyncClient):
    """Unauthenticated requests must be rejected."""
    r = await client.get("/api/v1/recordings")
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_list_recordings_returns_paginated_shape(
    client: AsyncClient, auth_headers: dict
):
    """Response must contain pagination fields."""
    r = await client.get("/api/v1/recordings", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert "total" in data
    assert "total_pages" in data
    assert isinstance(data["items"], list)


@pytest.mark.asyncio
async def test_list_recordings_pagination_params(
    client: AsyncClient, auth_headers: dict
):
    """limit and offset query params must be accepted."""
    r = await client.get(
        "/api/v1/recordings?limit=5&offset=0", headers=auth_headers
    )
    assert r.status_code == 200
    data = r.json()
    assert len(data["items"]) <= 5


@pytest.mark.asyncio
async def test_list_recordings_filter_by_camera(
    client: AsyncClient, auth_headers: dict
):
    """camera_id filter must be accepted without error."""
    r = await client.get(
        "/api/v1/recordings?camera_id=9999", headers=auth_headers
    )
    assert r.status_code == 200
    data = r.json()
    # camera 9999 doesn't exist → empty list, not a 404
    assert data["items"] == []


# ── Download recording ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_download_recording_not_found(
    client: AsyncClient, auth_headers: dict
):
    """Downloading a non-existent recording must return 404."""
    r = await client.get("/api/v1/recordings/99999/download", headers=auth_headers)
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_download_recording_unauthenticated(client: AsyncClient):
    """Unauthenticated download must be rejected."""
    r = await client.get("/api/v1/recordings/1/download")
    assert r.status_code == 401


# ── Delete recording ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_delete_recording_not_found(
    client: AsyncClient, auth_headers: dict
):
    """Deleting a non-existent recording must return 404."""
    r = await client.delete("/api/v1/recordings/99999", headers=auth_headers)
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_delete_recording_unauthenticated(client: AsyncClient):
    """Unauthenticated delete must be rejected."""
    r = await client.delete("/api/v1/recordings/1")
    assert r.status_code == 401
