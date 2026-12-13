"""Evaluation listing, detail lookup, and manual trigger endpoints."""

import math
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db
from app.evaluation.engine import EvaluationEngine
from app.models.agent_run import AgentRun
from app.models.enums import EvaluationStatus, MatchClassification
from app.models.evaluation import Evaluation
from app.schemas.analytics import EvaluationConfigItem, EvaluationConfigUpdateRequest
from app.schemas.benchmark import RunEvaluatorComparisonResponse
from app.schemas.evaluation import (
    EvaluateRunRequest,
    EvaluationArtifactItem,
    EvaluationItem,
    HallucinationFindingItem,
    PaginatedEvaluationsResponse,
)
from app.services.analytics_service import AnalyticsScopeNotFoundError, AnalyticsService
from app.services.benchmark_service import BenchmarkService
from app.services.run_trace_service import RunNotFoundError, RunTraceService

router = APIRouter(prefix="/evaluations", tags=["Evaluations"])


def get_evaluation_engine() -> EvaluationEngine:
    """Dependency returning the configured EvaluationEngine."""
    return EvaluationEngine()


def _serialize_evaluation(ev: Evaluation, run_id_str: Optional[str] = None) -> EvaluationItem:
    return EvaluationItem(
        id=ev.id,
        evaluation_id=ev.evaluation_id,
        run_id_str=run_id_str or (ev.run.run_id if getattr(ev, "run", None) else None),
        evaluator_type=ev.evaluator_type,
        metric_name=ev.metric_name,
        score=ev.score,
        confidence_score=ev.confidence_score,
        status=EvaluationStatus(ev.status),
        match_classification=(
            MatchClassification(ev.match_classification) if ev.match_classification else None
        ),
        expected_value=ev.expected_value,
        actual_value=ev.actual_value,
        explanation=ev.explanation,
        extra_metadata=ev.extra_metadata,
        execution_time_ms=ev.execution_time_ms,
        created_at=ev.created_at,
        hallucination_findings=[
            HallucinationFindingItem.model_validate(f) for f in ev.hallucination_findings
        ],
        artifacts=[EvaluationArtifactItem.model_validate(a) for a in ev.artifacts],
    )


@router.get("", response_model=PaginatedEvaluationsResponse)
async def list_evaluations(
    run_id: Optional[str] = Query(default=None, max_length=64),
    evaluator_type: Optional[str] = Query(default=None, max_length=64),
    metric_name: Optional[str] = Query(default=None, max_length=128),
    status_filter: Optional[EvaluationStatus] = Query(default=None, alias="status"),
    match_classification: Optional[MatchClassification] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedEvaluationsResponse:
    """Search, filter, and paginate evaluation metric results."""
    conditions = []
    if evaluator_type:
        conditions.append(Evaluation.evaluator_type == evaluator_type)
    if metric_name:
        conditions.append(Evaluation.metric_name == metric_name)
    if status_filter:
        conditions.append(Evaluation.status == status_filter.value)
    if match_classification:
        conditions.append(Evaluation.match_classification == match_classification.value)

    count_stmt = select(func.count(Evaluation.id))
    query_stmt = select(Evaluation).options(
        selectinload(Evaluation.run),
        selectinload(Evaluation.hallucination_findings),
        selectinload(Evaluation.artifacts),
    )

    if run_id:
        count_stmt = count_stmt.join(AgentRun, Evaluation.run_id == AgentRun.id)
        query_stmt = query_stmt.join(AgentRun, Evaluation.run_id == AgentRun.id)
        conditions.append(AgentRun.run_id == run_id)

    if conditions:
        count_stmt = count_stmt.where(*conditions)
        query_stmt = query_stmt.where(*conditions)

    total = int((await db.scalar(count_stmt)) or 0)
    offset = (page - 1) * page_size
    query_stmt = (
        query_stmt.order_by(Evaluation.created_at.desc(), Evaluation.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    items = list((await db.scalars(query_stmt)).all())
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0

    return PaginatedEvaluationsResponse(
        items=[_serialize_evaluation(ev) for ev in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/configs", response_model=List[EvaluationConfigItem])
async def list_evaluation_configs(
    db: AsyncSession = Depends(get_db),
) -> List[EvaluationConfigItem]:
    """List evaluator configurations, thresholds, flags, and metric weights."""
    rows = await AnalyticsService().list_evaluation_configs(db)
    return [EvaluationConfigItem.model_validate(r) for r in rows]


@router.put("/configs/{evaluator_type}", response_model=EvaluationConfigItem)
async def update_evaluation_config(
    evaluator_type: str,
    payload: EvaluationConfigUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> EvaluationConfigItem:
    """Update evaluator thresholds, flags, timeouts, or metric weights with audit logging."""
    try:
        cfg = await AnalyticsService().update_evaluation_config(
            db,
            evaluator_type=evaluator_type,
            is_enabled=payload.is_enabled,
            pass_threshold=payload.pass_threshold,
            partial_threshold=payload.partial_threshold,
            timeout_seconds=payload.timeout_seconds,
            max_retries=payload.max_retries,
            metric_weights=payload.metric_weights,
            actor=payload.actor,
        )
    except AnalyticsScopeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return EvaluationConfigItem.model_validate(cfg)


@router.get("/compare/{run_id}", response_model=RunEvaluatorComparisonResponse)
async def compare_run_evaluators(
    run_id: str,
    db: AsyncSession = Depends(get_db),
) -> RunEvaluatorComparisonResponse:
    """Compare persisted RuleBased, DeepEval, and RAGAS scores for the same run."""
    try:
        return await BenchmarkService().compare_run_evaluators(db, run_id)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{evaluation_id}", response_model=EvaluationItem)
async def get_evaluation(
    evaluation_id: str,
    db: AsyncSession = Depends(get_db),
) -> EvaluationItem:
    """Retrieve a single evaluation result with linked hallucination findings and artifacts."""
    stmt = (
        select(Evaluation)
        .options(
            selectinload(Evaluation.run),
            selectinload(Evaluation.hallucination_findings),
            selectinload(Evaluation.artifacts),
        )
        .where(Evaluation.evaluation_id == evaluation_id)
    )
    ev = await db.scalar(stmt)
    if ev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Evaluation '{evaluation_id}' not found.",
        )
    return _serialize_evaluation(ev)


@router.post("/run/{run_id}", response_model=List[EvaluationItem])
async def evaluate_existing_run(
    run_id: str,
    payload: Optional[EvaluateRunRequest] = None,
    db: AsyncSession = Depends(get_db),
    engine: EvaluationEngine = Depends(get_evaluation_engine),
) -> List[EvaluationItem]:
    """Explicitly run enabled evaluators against an existing AgentRun."""
    try:
        run = await RunTraceService().get_run_detail(db, run_id)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    created = await engine.evaluate_run(
        db,
        run,
        evaluator_types=payload.evaluator_types if payload else None,
    )
    eval_ids = [ev.id for ev in created]
    if not eval_ids:
        return []

    refreshed = list(
        (
            await db.scalars(
                select(Evaluation)
                .options(
                    selectinload(Evaluation.run),
                    selectinload(Evaluation.hallucination_findings),
                    selectinload(Evaluation.artifacts),
                )
                .where(Evaluation.id.in_(eval_ids))
                .order_by(Evaluation.id.asc())
            )
        ).all()
    )
    return [_serialize_evaluation(ev, run_id_str=run.run_id) for ev in refreshed]
