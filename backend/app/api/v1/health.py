"""Health (liveness) and readiness endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import Settings, get_db, get_settings
from app.db.session import check_db_connectivity
from app.models.evaluation_config import EvaluationConfig
from app.schemas.health import DependencyCheck, HealthResponse, ReadinessResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
async def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return lightweight API liveness status."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/ready", response_model=ReadinessResponse)
async def readiness_check(
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReadinessResponse:
    """Verify database connectivity and evaluator configuration availability."""
    checks: dict[str, DependencyCheck] = {}
    is_ready = True

    try:
        db_ok = await check_db_connectivity(db)
        checks["database"] = DependencyCheck(
            status="up" if db_ok else "down",
            detail="Database responded to SELECT 1" if db_ok else "Database check returned false",
        )
        if not db_ok:
            is_ready = False
    except Exception as exc:
        is_ready = False
        checks["database"] = DependencyCheck(status="down", detail=str(exc))

    if checks["database"].status == "up":
        try:
            enabled_evaluators = (
                await db.scalars(
                    select(EvaluationConfig).where(EvaluationConfig.is_enabled.is_(True))
                )
            ).all()
            if not enabled_evaluators:
                is_ready = False
                checks["evaluators"] = DependencyCheck(
                    status="down",
                    detail="No enabled evaluators configured in evaluation_configs",
                )
            else:
                names = [cfg.evaluator_type for cfg in enabled_evaluators]
                checks["evaluators"] = DependencyCheck(
                    status="up",
                    detail=f"Enabled evaluators: {', '.join(names)} (mode={settings.evaluator_mode})",
                )
        except Exception as exc:
            is_ready = False
            checks["evaluators"] = DependencyCheck(status="down", detail=str(exc))
    else:
        checks["evaluators"] = DependencyCheck(
            status="down",
            detail="Skipped because database is unavailable",
        )

    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if is_ready else "not_ready",
        checks=checks,
        timestamp=datetime.now(timezone.utc),
    )
