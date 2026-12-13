"""Pydantic schemas for Agent Runs, replayable trace steps, and tool calls."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import RunStatus, StepType, ToolCallStatus
from app.schemas.agent import AgentResponse
from app.schemas.evaluation import EvaluationItem, HallucinationFindingItem


class AgentStepCreateRequest(BaseModel):
    """Payload to record a single controlled execution step."""

    step_type: StepType
    sequence_order: Optional[int] = Field(default=None, ge=1)
    input_payload: Optional[Dict[str, Any]] = None
    output_payload: Optional[Dict[str, Any]] = None
    latency_ms: float = Field(default=0.0, ge=0.0)
    status: str = Field(default="success", min_length=1, max_length=32)
    timestamp: Optional[datetime] = None


class AgentStepResponse(BaseModel):
    """Serialized trace step."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    step_id: str
    sequence_order: int
    step_type: StepType
    input_payload: Optional[Dict[str, Any]] = None
    output_payload: Optional[Dict[str, Any]] = None
    latency_ms: float
    status: str
    timestamp: datetime
    created_at: datetime


class ToolCallCreateRequest(BaseModel):
    """Payload to record a tool call and retry telemetry."""

    tool_name: str = Field(..., min_length=1, max_length=128)
    status: ToolCallStatus
    expected_tool_name: Optional[str] = Field(default=None, max_length=128)
    arguments: Optional[Dict[str, Any]] = None
    expected_arguments: Optional[Dict[str, Any]] = None
    response_payload: Optional[Dict[str, Any]] = None
    latency_ms: float = Field(default=0.0, ge=0.0)
    error_message: Optional[str] = None
    attempt_number: int = Field(default=1, ge=1)
    is_retry: bool = False
    step_sequence_order: Optional[int] = Field(default=None, ge=1)
    step_id: Optional[str] = None


class ToolCallResponse(BaseModel):
    """Serialized tool call record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tool_call_id: str
    step_id: Optional[int] = None
    tool_name: str
    expected_tool_name: Optional[str] = None
    arguments: Optional[Dict[str, Any]] = None
    expected_arguments: Optional[Dict[str, Any]] = None
    response_payload: Optional[Dict[str, Any]] = None
    latency_ms: float
    status: ToolCallStatus
    error_message: Optional[str] = None
    attempt_number: int
    is_retry: bool
    created_at: datetime


class AgentRunCreateRequest(BaseModel):
    """Payload to create an agent execution run (single-shot or incremental)."""

    agent_id: Optional[str] = Field(default=None, max_length=64)
    agent_name: Optional[str] = Field(default=None, max_length=128)
    agent_version: Optional[str] = Field(default=None, max_length=64)

    task: str = Field(..., min_length=1)
    expected_intent: Optional[str] = Field(default=None, max_length=256)
    actual_intent: Optional[str] = Field(default=None, max_length=256)
    expected_tool: Optional[str] = Field(default=None, max_length=128)
    actual_tool: Optional[str] = Field(default=None, max_length=128)
    expected_arguments: Optional[Dict[str, Any]] = None
    actual_arguments: Optional[Dict[str, Any]] = None
    expected_answer: Optional[str] = None
    actual_answer: Optional[str] = None
    expected_outcome: Optional[str] = Field(default=None, max_length=128)
    actual_outcome: Optional[str] = Field(default=None, max_length=128)
    retrieved_contexts: Optional[List[str]] = None

    status: RunStatus = RunStatus.COMPLETED
    retry_count: Optional[int] = Field(default=None, ge=0)
    retry_succeeded: Optional[bool] = None
    total_latency_ms: Optional[float] = Field(default=None, ge=0.0)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    steps: List[AgentStepCreateRequest] = []
    tool_calls: List[ToolCallCreateRequest] = []
    actor: str = Field(default="system", min_length=1, max_length=128)


class AgentRunFinalizeRequest(BaseModel):
    """Payload to finalize a created/running run into a terminal immutable state."""

    status: RunStatus = RunStatus.COMPLETED
    actual_intent: Optional[str] = Field(default=None, max_length=256)
    actual_tool: Optional[str] = Field(default=None, max_length=128)
    actual_arguments: Optional[Dict[str, Any]] = None
    actual_answer: Optional[str] = None
    actual_outcome: Optional[str] = Field(default=None, max_length=128)
    retry_succeeded: Optional[bool] = None
    total_latency_ms: Optional[float] = Field(default=None, ge=0.0)
    actor: str = Field(default="system", min_length=1, max_length=128)


class AgentRunSummaryResponse(BaseModel):
    """Summary view of an AgentRun for explorer listings."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: str
    agent: AgentResponse
    task: str
    expected_tool: Optional[str] = None
    actual_tool: Optional[str] = None
    status: RunStatus
    retry_count: int
    retry_succeeded: Optional[bool] = None
    total_latency_ms: float
    started_at: datetime
    completed_at: Optional[datetime] = None
    created_at: datetime
    step_count: int = 0
    tool_call_count: int = 0
    average_score: Optional[float] = None


class AgentRunDetailResponse(BaseModel):
    """Full AgentRun inspection view including trace steps, tool calls, and evaluations."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: str
    agent: AgentResponse
    task: str
    expected_intent: Optional[str] = None
    actual_intent: Optional[str] = None
    expected_tool: Optional[str] = None
    actual_tool: Optional[str] = None
    expected_arguments: Optional[Dict[str, Any]] = None
    actual_arguments: Optional[Dict[str, Any]] = None
    expected_answer: Optional[str] = None
    actual_answer: Optional[str] = None
    expected_outcome: Optional[str] = None
    actual_outcome: Optional[str] = None
    retrieved_contexts: Optional[List[str]] = None
    status: RunStatus
    retry_count: int
    retry_succeeded: Optional[bool] = None
    total_latency_ms: float
    is_trace_immutable: bool
    started_at: datetime
    completed_at: Optional[datetime] = None
    created_at: datetime
    steps: List[AgentStepResponse] = []
    tool_calls: List[ToolCallResponse] = []
    evaluations: List[EvaluationItem] = []
    hallucination_findings: List[HallucinationFindingItem] = []


class ReplayableTraceResponse(BaseModel):
    """Chronological replayable trace payload for the Trace Explorer."""

    run_id: str
    agent_id: str
    agent_name: str
    agent_version: str
    task: str
    status: RunStatus
    is_immutable: bool
    total_latency_ms: float
    retry_count: int
    steps: List[AgentStepResponse]
    tool_calls: List[ToolCallResponse]
    evaluations: List[EvaluationItem] = []
    hallucination_findings: List[HallucinationFindingItem] = []


class PaginatedRunsResponse(BaseModel):
    """Paginated list of AgentRun summaries."""

    items: List[AgentRunSummaryResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
