"""Agent Run tracking, replayable trace inspection, and tool call endpoints."""

import math
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.evaluation.engine import EvaluationEngine
from app.models.enums import TERMINAL_RUN_STATUSES, RunStatus
from app.schemas.agent import AgentResponse
from app.schemas.evaluation import (
    EvaluationArtifactItem,
    EvaluationItem,
    HallucinationFindingItem,
)
from app.schemas.run import (
    AgentRunCreateRequest,
    AgentRunDetailResponse,
    AgentRunFinalizeRequest,
    AgentRunSummaryResponse,
    AgentStepCreateRequest,
    AgentStepResponse,
    PaginatedRunsResponse,
    ReplayableTraceResponse,
    ToolCallCreateRequest,
    ToolCallResponse,
)
from app.services.agent_service import AgentNotFoundError
from app.services.run_trace_service import (
    InvalidRunStateError,
    RunNotFoundError,
    RunTraceService,
    StepInput,
    ToolCallInput,
    TraceImmutableError,
)

router = APIRouter(prefix="/runs", tags=["Agent Runs & Traces"])


def get_run_trace_service() -> RunTraceService:
    """Dependency returning RunTraceService."""
    return RunTraceService()


def get_evaluation_engine() -> EvaluationEngine:
    """Dependency returning EvaluationEngine."""
    return EvaluationEngine()


def _serialize_eval_items(run) -> list[EvaluationItem]:
    items: list[EvaluationItem] = []
    for ev in getattr(run, "evaluations", []) or []:
        items.append(
            EvaluationItem(
                id=ev.id,
                evaluation_id=ev.evaluation_id,
                run_id_str=run.run_id,
                evaluator_type=ev.evaluator_type,
                metric_name=ev.metric_name,
                score=ev.score,
                confidence_score=ev.confidence_score,
                status=ev.status,
                match_classification=ev.match_classification,
                expected_value=ev.expected_value,
                actual_value=ev.actual_value,
                explanation=ev.explanation,
                extra_metadata=ev.extra_metadata,
                execution_time_ms=ev.execution_time_ms,
                created_at=ev.created_at,
                hallucination_findings=[
                    HallucinationFindingItem.model_validate(f)
                    for f in ev.hallucination_findings
                ],
                artifacts=[EvaluationArtifactItem.model_validate(a) for a in ev.artifacts],
            )
        )
    return items


def _to_detail_response(run) -> AgentRunDetailResponse:
    return AgentRunDetailResponse(
        id=run.id,
        run_id=run.run_id,
        agent=AgentResponse.model_validate(run.agent),
        task=run.task,
        expected_intent=run.expected_intent,
        actual_intent=run.actual_intent,
        expected_tool=run.expected_tool,
        actual_tool=run.actual_tool,
        expected_arguments=run.expected_arguments,
        actual_arguments=run.actual_arguments,
        expected_answer=run.expected_answer,
        actual_answer=run.actual_answer,
        expected_outcome=run.expected_outcome,
        actual_outcome=run.actual_outcome,
        retrieved_contexts=run.retrieved_contexts,
        status=RunStatus(run.status),
        retry_count=run.retry_count,
        retry_succeeded=run.retry_succeeded,
        total_latency_ms=run.total_latency_ms,
        is_trace_immutable=run.status in TERMINAL_RUN_STATUSES,
        started_at=run.started_at,
        completed_at=run.completed_at,
        created_at=run.created_at,
        steps=[AgentStepResponse.model_validate(s) for s in run.steps],
        tool_calls=[ToolCallResponse.model_validate(t) for t in run.tool_calls],
        evaluations=_serialize_eval_items(run),
        hallucination_findings=[
            HallucinationFindingItem.model_validate(f)
            for f in (getattr(run, "hallucination_findings", []) or [])
        ],
    )


@router.post("", response_model=AgentRunDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_agent_run(
    payload: AgentRunCreateRequest,
    db: AsyncSession = Depends(get_db),
    service: RunTraceService = Depends(get_run_trace_service),
    engine: EvaluationEngine = Depends(get_evaluation_engine),
) -> AgentRunDetailResponse:
    """Record an agent run along with optional trace steps and tool calls."""
    try:
        run = await service.create_run(
            db,
            agent_id=payload.agent_id,
            agent_name=payload.agent_name,
            agent_version=payload.agent_version,
            task=payload.task,
            expected_intent=payload.expected_intent,
            actual_intent=payload.actual_intent,
            expected_tool=payload.expected_tool,
            actual_tool=payload.actual_tool,
            expected_arguments=payload.expected_arguments,
            actual_arguments=payload.actual_arguments,
            expected_answer=payload.expected_answer,
            actual_answer=payload.actual_answer,
            expected_outcome=payload.expected_outcome,
            actual_outcome=payload.actual_outcome,
            retrieved_contexts=payload.retrieved_contexts,
            status=payload.status,
            retry_count=payload.retry_count,
            retry_succeeded=payload.retry_succeeded,
            total_latency_ms=payload.total_latency_ms,
            started_at=payload.started_at,
            completed_at=payload.completed_at,
            steps=[
                StepInput(
                    step_type=s.step_type,
                    sequence_order=s.sequence_order,
                    input_payload=s.input_payload,
                    output_payload=s.output_payload,
                    latency_ms=s.latency_ms,
                    status=s.status,
                    timestamp=s.timestamp,
                )
                for s in payload.steps
            ],
            tool_calls=[
                ToolCallInput(
                    tool_name=t.tool_name,
                    status=t.status,
                    expected_tool_name=t.expected_tool_name,
                    arguments=t.arguments,
                    expected_arguments=t.expected_arguments,
                    response_payload=t.response_payload,
                    latency_ms=t.latency_ms,
                    error_message=t.error_message,
                    attempt_number=t.attempt_number,
                    is_retry=t.is_retry,
                    step_sequence_order=t.step_sequence_order,
                    step_id=t.step_id,
                )
                for t in payload.tool_calls
            ],
            actor=payload.actor,
        )
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidRunStateError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if run.status in {RunStatus.COMPLETED.value, RunStatus.FAILED.value}:
        await engine.evaluate_run(db, run)
        run = await service.get_run_detail(db, run.run_id)

    return _to_detail_response(run)


@router.get("", response_model=PaginatedRunsResponse)
async def list_agent_runs(
    agent_id: Optional[str] = Query(default=None, max_length=64),
    agent_name: Optional[str] = Query(default=None, max_length=128),
    agent_version: Optional[str] = Query(default=None, max_length=64),
    status_filter: Optional[RunStatus] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None, max_length=256),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    service: RunTraceService = Depends(get_run_trace_service),
) -> PaginatedRunsResponse:
    """List recorded agent runs with filtering and pagination."""
    items, total = await service.list_runs(
        db,
        agent_id=agent_id,
        agent_name=agent_name,
        agent_version=agent_version,
        status=status_filter.value if status_filter else None,
        search=search,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    return PaginatedRunsResponse(
        items=[
            AgentRunSummaryResponse(
                id=r.id,
                run_id=r.run_id,
                agent=AgentResponse.model_validate(r.agent),
                task=r.task,
                expected_tool=r.expected_tool,
                actual_tool=r.actual_tool,
                status=RunStatus(r.status),
                retry_count=r.retry_count,
                retry_succeeded=r.retry_succeeded,
                total_latency_ms=r.total_latency_ms,
                started_at=r.started_at,
                completed_at=r.completed_at,
                created_at=r.created_at,
                step_count=len(r.steps),
                tool_call_count=len(r.tool_calls),
                average_score=(
                    round(
                        sum(e.score for e in r.evaluations if e.score is not None)
                        / len([e for e in r.evaluations if e.score is not None]),
                        4,
                    )
                    if any(e.score is not None for e in r.evaluations)
                    else None
                ),
            )
            for r in items
        ],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/{run_id}", response_model=AgentRunDetailResponse)
async def get_agent_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    service: RunTraceService = Depends(get_run_trace_service),
) -> AgentRunDetailResponse:
    """Retrieve complete execution details for a single run_id."""
    try:
        run = await service.get_run_detail(db, run_id)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _to_detail_response(run)


@router.get("/{run_id}/trace", response_model=ReplayableTraceResponse)
async def get_replayable_trace(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    service: RunTraceService = Depends(get_run_trace_service),
) -> ReplayableTraceResponse:
    """Return the chronological replayable execution trace for a run."""
    try:
        run = await service.get_run_detail(db, run_id)
    except RunNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return ReplayableTraceResponse(
        run_id=run.run_id,
        agent_id=run.agent.agent_id,
        agent_name=run.agent.agent_name,
        agent_version=run.agent.agent_version,
        task=run.task,
        status=RunStatus(run.status),
        is_immutable=run.status in TERMINAL_RUN_STATUSES,
        total_latency_ms=run.total_latency_ms,
        retry_count=run.retry_count,
        steps=[AgentStepResponse.model_validate(s) for s in run.steps],
        tool_calls=[ToolCallResponse.model_validate(t) for t in run.tool_calls],
        evaluations=_serialize_eval_items(run),
        hallucination_findings=[
            HallucinationFindingItem.model_validate(f)
            for f in (getattr(run, "hallucination_findings", []) or [])
        ],
    )


@router.post(
    "/{run_id}/steps",
    response_model=AgentStepResponse,
    status_code=status.HTTP_201_CREATED,
)
async def append_trace_step(
    run_id: str,
    payload: AgentStepCreateRequest,
    db: AsyncSession = Depends(get_db),
    service: RunTraceService = Depends(get_run_trace_service),
) -> AgentStepResponse:
    """Append a step to an active (non-finalized) run trace."""
    try:
        step = await service.append_step(
            db,
            run_id=run_id,
            step=StepInput(
                step_type=payload.step_type,
                sequence_order=payload.sequence_order,
                input_payload=payload.input_payload,
                output_payload=payload.output_payload,
                latency_ms=payload.latency_ms,
                status=payload.status,
                timestamp=payload.timestamp,
            ),
        )
    except RunNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except TraceImmutableError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return AgentStepResponse.model_validate(step)


@router.post(
    "/{run_id}/tool-calls",
    response_model=ToolCallResponse,
    status_code=status.HTTP_201_CREATED,
)
async def record_tool_call(
    run_id: str,
    payload: ToolCallCreateRequest,
    db: AsyncSession = Depends(get_db),
    service: RunTraceService = Depends(get_run_trace_service),
) -> ToolCallResponse:
    """Record a tool call on an active (non-finalized) run."""
    try:
        tc = await service.append_tool_call(
            db,
            run_id=run_id,
            tool_call=ToolCallInput(
                tool_name=payload.tool_name,
                status=payload.status,
                expected_tool_name=payload.expected_tool_name,
                arguments=payload.arguments,
                expected_arguments=payload.expected_arguments,
                response_payload=payload.response_payload,
                latency_ms=payload.latency_ms,
                error_message=payload.error_message,
                attempt_number=payload.attempt_number,
                is_retry=payload.is_retry,
                step_sequence_order=payload.step_sequence_order,
                step_id=payload.step_id,
            ),
        )
    except RunNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except TraceImmutableError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return ToolCallResponse.model_validate(tc)


@router.post("/{run_id}/complete", response_model=AgentRunDetailResponse)
async def finalize_agent_run(
    run_id: str,
    payload: AgentRunFinalizeRequest,
    db: AsyncSession = Depends(get_db),
    service: RunTraceService = Depends(get_run_trace_service),
    engine: EvaluationEngine = Depends(get_evaluation_engine),
) -> AgentRunDetailResponse:
    """Finalize an active run into completed, failed, or cancelled (locking the trace)."""
    try:
        run = await service.finalize_run(
            db,
            run_id=run_id,
            status=payload.status,
            actual_intent=payload.actual_intent,
            actual_tool=payload.actual_tool,
            actual_arguments=payload.actual_arguments,
            actual_answer=payload.actual_answer,
            actual_outcome=payload.actual_outcome,
            retry_succeeded=payload.retry_succeeded,
            total_latency_ms=payload.total_latency_ms,
            actor=payload.actor,
        )
    except RunNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except TraceImmutableError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InvalidRunStateError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if run.status in {RunStatus.COMPLETED.value, RunStatus.FAILED.value}:
        await engine.evaluate_run(db, run)
        run = await service.get_run_detail(db, run.run_id)

    return _to_detail_response(run)
