"""Benchmark execution and historical run comparison endpoints."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.benchmark import EvaluationRun
from app.models.enums import RunStatus
from app.schemas.benchmark import BenchmarkRunCreateRequest, BenchmarkRunResponse
from app.services.agent_service import AgentNotFoundError
from app.services.benchmark_service import (
    BenchmarkRunNotFoundError,
    BenchmarkService,
    EmptyDatasetError,
)
from app.services.dataset_service import DatasetNotFoundError

router = APIRouter(prefix="/benchmarks", tags=["Benchmarks"])


def _to_run_response(run: EvaluationRun) -> BenchmarkRunResponse:
    return BenchmarkRunResponse(
        id=run.id,
        evaluation_run_id=run.evaluation_run_id,
        dataset_id_str=run.dataset.dataset_id,
        dataset_name=run.dataset.dataset_name,
        dataset_version=run.dataset_version,
        agent_id_str=run.agent.agent_id,
        agent_name=run.agent.agent_name,
        agent_version=run.agent_version,
        evaluation_config_version=run.evaluation_config_version,
        evaluation_config_snapshot=run.evaluation_config_snapshot,
        average_score=run.average_score,
        pass_rate=run.pass_rate,
        hallucination_rate=run.hallucination_rate,
        tool_accuracy=run.tool_accuracy,
        total_items=run.total_items,
        completed_items=run.completed_items,
        passed_items=run.passed_items,
        failed_items=run.failed_items,
        skipped_items=run.skipped_items,
        status=RunStatus(run.status),
        duration_ms=run.duration_ms,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


@router.post("/run", response_model=BenchmarkRunResponse, status_code=status.HTTP_201_CREATED)
async def execute_benchmark(
    payload: BenchmarkRunCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> BenchmarkRunResponse:
    """Execute a benchmark dataset against a registered agent version."""
    try:
        run = await BenchmarkService().run_benchmark(db, payload)
    except (DatasetNotFoundError, AgentNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except EmptyDatasetError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _to_run_response(run)


@router.get("/runs", response_model=List[BenchmarkRunResponse])
async def list_benchmark_runs(
    dataset_id: Optional[str] = Query(default=None, max_length=64),
    agent_id: Optional[str] = Query(default=None, max_length=64),
    agent_version: Optional[str] = Query(default=None, max_length=64),
    db: AsyncSession = Depends(get_db),
) -> List[BenchmarkRunResponse]:
    """List historical benchmark evaluation runs for trend and version comparison."""
    runs = await BenchmarkService().list_benchmark_runs(
        db,
        dataset_id=dataset_id,
        agent_id=agent_id,
        agent_version=agent_version,
    )
    return [_to_run_response(r) for r in runs]


@router.get("/runs/{evaluation_run_id}", response_model=BenchmarkRunResponse)
async def get_benchmark_run(
    evaluation_run_id: str,
    db: AsyncSession = Depends(get_db),
) -> BenchmarkRunResponse:
    """Retrieve details for a specific historical benchmark execution."""
    try:
        run = await BenchmarkService().get_benchmark_run(db, evaluation_run_id)
    except BenchmarkRunNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _to_run_response(run)
