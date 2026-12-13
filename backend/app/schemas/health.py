"""Schemas for health and readiness endpoints."""

from datetime import datetime
from typing import Dict, Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness probe response."""

    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: datetime


class DependencyCheck(BaseModel):
    """Status of an individual downstream dependency."""

    status: Literal["up", "down", "degraded", "disabled"]
    detail: str | None = None


class ReadinessResponse(BaseModel):
    """Readiness probe response including DB and evaluator configuration readiness."""

    status: Literal["ready", "not_ready"]
    checks: Dict[str, DependencyCheck]
    timestamp: datetime
