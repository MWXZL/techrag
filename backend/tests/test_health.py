import httpx
import pytest

from backend.app.main import app
from backend.app.schemas.health import DependencyStatus, ReadinessResponse
from backend.app.services.readiness import get_readiness_service


class ReadyServiceStub:
    async def check(self) -> ReadinessResponse:
        return ReadinessResponse(
            status="ready",
            checks={
                "postgres": DependencyStatus(status="ok", latency_ms=1.0),
                "qdrant": DependencyStatus(status="ok", latency_ms=2.0),
            },
        )


class NotReadyServiceStub:
    async def check(self) -> ReadinessResponse:
        return ReadinessResponse(
            status="not_ready",
            checks={
                "postgres": DependencyStatus(
                    status="error", latency_ms=1.0, error="ConnectionError"
                ),
                "qdrant": DependencyStatus(status="ok", latency_ms=2.0),
            },
        )


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    )


@pytest.mark.asyncio
async def test_health_returns_service_metadata() -> None:
    async with _client() as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "TechRAG", "version": "0.1.0"}
    assert response.headers["X-Request-ID"]


@pytest.mark.asyncio
async def test_request_id_is_preserved() -> None:
    async with _client() as client:
        response = await client.get("/health", headers={"X-Request-ID": "test-request"})

    assert response.headers["X-Request-ID"] == "test-request"


@pytest.mark.asyncio
async def test_ready_returns_200_when_dependencies_are_available() -> None:
    app.dependency_overrides[get_readiness_service] = ReadyServiceStub
    try:
        async with _client() as client:
            response = await client.get("/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["status"] == "ready"


@pytest.mark.asyncio
async def test_ready_returns_503_when_a_dependency_is_unavailable() -> None:
    app.dependency_overrides[get_readiness_service] = NotReadyServiceStub
    try:
        async with _client() as client:
            response = await client.get("/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
