from dataclasses import dataclass
from time import perf_counter

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from backend.app.core.config import Settings, get_settings
from backend.app.db.session import engine
from backend.app.schemas.health import DependencyStatus, ReadinessResponse


@dataclass(slots=True)
class ReadinessService:
    settings: Settings
    db_engine: AsyncEngine

    async def check(self) -> ReadinessResponse:
        checks = {
            "postgres": await self._check_postgres(),
            "qdrant": await self._check_qdrant(),
        }
        status = "ready" if all(item.status == "ok" for item in checks.values()) else "not_ready"
        return ReadinessResponse(status=status, checks=checks)

    async def _check_postgres(self) -> DependencyStatus:
        started = perf_counter()
        try:
            async with self.db_engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
            return DependencyStatus(status="ok", latency_ms=_elapsed_ms(started))
        except Exception as error:  # dependency errors are returned as readiness data
            return DependencyStatus(
                status="error",
                latency_ms=_elapsed_ms(started),
                error=type(error).__name__,
            )

    async def _check_qdrant(self) -> DependencyStatus:
        started = perf_counter()
        headers = {}
        if self.settings.qdrant_api_key:
            headers["api-key"] = self.settings.qdrant_api_key
        try:
            async with httpx.AsyncClient(timeout=self.settings.readiness_timeout_seconds) as client:
                response = await client.get(
                    f"{str(self.settings.qdrant_url).rstrip('/')}/readyz",
                    headers=headers,
                )
                response.raise_for_status()
            return DependencyStatus(status="ok", latency_ms=_elapsed_ms(started))
        except Exception as error:  # dependency errors are returned as readiness data
            return DependencyStatus(
                status="error",
                latency_ms=_elapsed_ms(started),
                error=type(error).__name__,
            )


def _elapsed_ms(started: float) -> float:
    return round((perf_counter() - started) * 1000, 2)


def get_readiness_service() -> ReadinessService:
    return ReadinessService(settings=get_settings(), db_engine=engine)
