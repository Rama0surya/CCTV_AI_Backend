"""
tests/test_detections.py
─────────────────────────
Integration tests for the /api/v1/detections endpoint.
Covers pagination, filters, and auth guards.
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


# ── Auth guard ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_detections_unauthenticated(client: AsyncClient):
    r = await client.get("/api/v1/detections")
    assert r.status_code == 401


# ── Pagination shape ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_detections_paginated_shape(
    client: AsyncClient, auth_headers: dict
):
    """Response must contain pagination envelope fields."""
    r = await client.get("/api/v1/detections", headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert "total" in data
    assert "total_pages" in data
    assert isinstance(data["items"], list)


@pytest.mark.asyncio
async def test_list_detections_respects_limit(
    client: AsyncClient, auth_headers: dict
):
    r = await client.get("/api/v1/detections?limit=5&offset=0", headers=auth_headers)
    assert r.status_code == 200
    assert len(r.json()["items"]) <= 5


@pytest.mark.asyncio
async def test_list_detections_limit_boundary(
    client: AsyncClient, auth_headers: dict
):
    """limit above max (500) must be rejected."""
    r = await client.get("/api/v1/detections?limit=9999", headers=auth_headers)
    assert r.status_code == 422  # FastAPI validation error


# ── Filters ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_filter_by_camera_id(client: AsyncClient, auth_headers: dict):
    r = await client.get(
        "/api/v1/detections?camera_id=9999", headers=auth_headers
    )
    assert r.status_code == 200
    # Non-existent camera → empty items, not 404
    assert r.json()["items"] == []


@pytest.mark.asyncio
async def test_filter_by_detected_class(client: AsyncClient, auth_headers: dict):
    r = await client.get(
        "/api/v1/detections?detected_class=person", headers=auth_headers
    )
    assert r.status_code == 200
    for item in r.json()["items"]:
        assert item["detected_class"] == "person"


@pytest.mark.asyncio
async def test_filter_by_confidence_min(client: AsyncClient, auth_headers: dict):
    r = await client.get(
        "/api/v1/detections?confidence_min=0.9", headers=auth_headers
    )
    assert r.status_code == 200
    for item in r.json()["items"]:
        assert item["confidence"] >= 0.9


@pytest.mark.asyncio
async def test_filter_by_date_range(client: AsyncClient, auth_headers: dict):
    r = await client.get(
        "/api/v1/detections?date_from=2024-01-01&date_to=2024-12-31",
        headers=auth_headers,
    )
    assert r.status_code == 200
    assert "items" in r.json()


@pytest.mark.asyncio
async def test_filter_by_roi_zone(client: AsyncClient, auth_headers: dict):
    r = await client.get(
        "/api/v1/detections?roi_zone=Zone+A", headers=auth_headers
    )
    assert r.status_code == 200
