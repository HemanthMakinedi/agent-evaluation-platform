"""Analytics, Leaderboard, Version Comparison, and Metrics Snapshots API endpoints."""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.analytics import (
    AgentVersionComparisonResponse,
    AnalyticsSnapshotCreateRequest,
    AnalyticsSnapshotItem,
    HallucinationMetricsResponse,
    LeaderboardEntry,
    OverviewMetricsResponse,
    ToolMetricsResponse,
)
from app.services.analytics_service import (
    AnalyticsScopeNotFoundError,
    AnalyticsService,
)

router = APIRouter(tags=["Analytics & Leaderboard"])


def get_analytics_service() -> AnalyticsService:
    """Dependency returning AnalyticsService."""
    return AnalyticsService()


@router.get("/leaderboard", response_model=List[LeaderboardEntry])
async def get_agent_leaderboard(
    agent_name: Optional[str] = Query(default=None, max_length=128),
    agent_version: Optional[str] = Query(default=None, max_length=64),
    dataset_id: Optional[str] = Query(default=None, max_length=64),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    service: AnalyticsService = Depends(get_analytics_service),
) -> List[LeaderboardEntry]:
    """Return ranked agents and versions scored with configured metric weights."""
    entries = await service.get_leaderboard(
        db,
        agent_name=agent_name,
        agent_version=agent_version,
        dataset_id=dataset_id,
        start_date=start_date,
        end_date=end_date,
    )
    return [LeaderboardEntry(**e) for e in entries]


@router.get("/leaderboard/compare", response_model=AgentVersionComparisonResponse)
async def compare_agent_versions(
    agent_name: str = Query(..., min_length=1, max_length=128),
    base_version: str = Query(..., min_length=1, max_length=64),
    target_version: str = Query(..., min_length=1, max_length=64),
    dataset_id: Optional[str] = Query(default=None, max_length=64),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    service: AnalyticsService = Depends(get_analytics_service),
) -> AgentVersionComparisonResponse:
    """Compare two agent versions across score, accuracy, and hallucination deltas."""
    try:
        comparison = await service.compare_agent_versions(
            db,
            agent_name=agent_name,
            base_version=base_version,
            target_version=target_version,
            dataset_id=dataset_id,
            start_date=start_date,
            end_date=end_date,
        )
    except AnalyticsScopeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return AgentVersionComparisonResponse(**comparison)


@router.get("/metrics/overview", response_model=OverviewMetricsResponse)
async def get_metrics_overview(
    agent_name: Optional[str] = Query(default=None, max_length=128),
    agent_version: Optional[str] = Query(default=None, max_length=64),
    dataset_id: Optional[str] = Query(default=None, max_length=64),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    service: AnalyticsService = Depends(get_analytics_service),
) -> OverviewMetricsResponse:
    """Return evaluation overview, evaluator observability, review breakdown, and trends."""
    data = await service.get_overview_metrics(
        db,
        agent_name=agent_name,
        agent_version=agent_version,
        dataset_id=dataset_id,
        start_date=start_date,
        end_date=end_date,
    )
    return OverviewMetricsResponse(**data)


@router.get("/metrics/tools", response_model=ToolMetricsResponse)
async def get_tool_metrics(
    agent_name: Optional[str] = Query(default=None, max_length=128),
    agent_version: Optional[str] = Query(default=None, max_length=64),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    service: AnalyticsService = Depends(get_analytics_service),
) -> ToolMetricsResponse:
    """Return tool selection, argument accuracy, execution latency, and retry metrics."""
    data = await service.get_tool_metrics(
        db,
        agent_name=agent_name,
        agent_version=agent_version,
        start_date=start_date,
        end_date=end_date,
    )
    return ToolMetricsResponse(**data)


@router.get("/metrics/hallucinations", response_model=HallucinationMetricsResponse)
async def get_hallucination_metrics(
    agent_name: Optional[str] = Query(default=None, max_length=128),
    agent_version: Optional[str] = Query(default=None, max_length=64),
    dataset_id: Optional[str] = Query(default=None, max_length=64),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    service: AnalyticsService = Depends(get_analytics_service),
) -> HallucinationMetricsResponse:
    """Return hallucination rates, categories, severities, and per-agent/dataset trends."""
    data = await service.get_hallucination_metrics(
        db,
        agent_name=agent_name,
        agent_version=agent_version,
        dataset_id=dataset_id,
        start_date=start_date,
        end_date=end_date,
    )
    return HallucinationMetricsResponse(**data)


@router.post(
    "/metrics/snapshots",
    response_model=AnalyticsSnapshotItem,
    status_code=status.HTTP_201_CREATED,
)
async def create_analytics_snapshot(
    payload: AnalyticsSnapshotCreateRequest,
    db: AsyncSession = Depends(get_db),
    service: AnalyticsService = Depends(get_analytics_service),
) -> AnalyticsSnapshotItem:
    """Compute and persist a point-in-time analytics snapshot."""
    snap = await service.create_snapshot(
        db,
        snapshot_type=payload.snapshot_type,
        scope_key=payload.scope_key,
    )
    return AnalyticsSnapshotItem.model_validate(snap)


@router.get("/metrics/snapshots", response_model=List[AnalyticsSnapshotItem])
async def list_analytics_snapshots(
    snapshot_type: Optional[str] = Query(default=None, max_length=32),
    scope_key: Optional[str] = Query(default=None, max_length=256),
    db: AsyncSession = Depends(get_db),
    service: AnalyticsService = Depends(get_analytics_service),
) -> List[AnalyticsSnapshotItem]:
    """List persisted analytics snapshots."""
    rows = await service.list_snapshots(
        db,
        snapshot_type=snapshot_type,
        scope_key=scope_key,
    )
    return [AnalyticsSnapshotItem.model_validate(r) for r in rows]
