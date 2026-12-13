"""Pydantic schemas for dataset management, versioning, benchmark runs, and comparison."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import RunStatus


class DatasetItemInput(BaseModel):
    """Single benchmark test case with ground-truth expectations."""

    task: str = Field(..., min_length=1)
    expected_intent: Optional[str] = Field(default=None, max_length=256)
    expected_tool: Optional[str] = Field(default=None, max_length=128)
    expected_arguments: Optional[Dict[str, Any]] = None
    expected_answer: Optional[str] = None
    expected_outcome: Optional[str] = Field(default=None, max_length=128)
    reference_contexts: Optional[List[str]] = None


class DatasetItemResponse(BaseModel):
    """Serialized dataset test case."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: str
    task: str
    expected_intent: Optional[str] = None
    expected_tool: Optional[str] = None
    expected_arguments: Optional[Dict[str, Any]] = None
    expected_answer: Optional[str] = None
    expected_outcome: Optional[str] = None
    reference_contexts: Optional[List[str]] = None
    created_at: datetime


class DatasetCreateRequest(BaseModel):
    """Create or register a versioned benchmark dataset."""

    dataset_name: str = Field(..., min_length=1, max_length=128)
    dataset_version: str = Field(default="1.0.0", min_length=1, max_length=64)
    description: Optional[str] = None
    items: List[DatasetItemInput] = Field(default_factory=list)
    actor: str = Field(default="api_user", max_length=128)


class DatasetUpdateRequest(BaseModel):
    """Update dataset metadata or optionally publish a new bumped version/items."""

    description: Optional[str] = None
    dataset_version: Optional[str] = Field(default=None, min_length=1, max_length=64)
    items: Optional[List[DatasetItemInput]] = None
    actor: str = Field(default="api_user", max_length=128)


class DatasetUploadRequest(BaseModel):
    """Bulk JSON upload creating a dataset version (auto-bumping version if requested)."""

    dataset_name: str = Field(..., min_length=1, max_length=128)
    dataset_version: Optional[str] = Field(default=None, min_length=1, max_length=64)
    description: Optional[str] = None
    cases: List[Dict[str, Any]] = Field(..., min_length=1)
    actor: str = Field(default="api_user", max_length=128)


class DatasetSummaryResponse(BaseModel):
    """Summary metadata for dataset listing."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    dataset_id: str
    dataset_name: str
    dataset_version: str
    description: Optional[str] = None
    item_count: int = 0
    created_at: datetime
    updated_at: datetime


class DatasetDetailResponse(DatasetSummaryResponse):
    """Detailed dataset view including all items."""

    items: List[DatasetItemResponse] = Field(default_factory=list)


class DatasetExportResponse(BaseModel):
    """Portable JSON export representation of a benchmark dataset."""

    dataset_id: str
    dataset_name: str
    dataset_version: str
    description: Optional[str] = None
    exported_at: datetime
    items: List[DatasetItemInput]


class BenchmarkExecutionOverride(BaseModel):
    """Optional simulated/actual agent response for deterministic benchmark item execution."""

    task: Optional[str] = None
    item_index: Optional[int] = None
    skip: bool = False
    skip_reason: Optional[str] = None
    actual_intent: Optional[str] = None
    actual_tool: Optional[str] = None
    actual_arguments: Optional[Dict[str, Any]] = None
    actual_answer: Optional[str] = None
    actual_outcome: Optional[str] = None
    retrieved_contexts: Optional[List[str]] = None
    status: RunStatus = RunStatus.COMPLETED
    retry_count: int = Field(default=0, ge=0)
    retry_succeeded: Optional[bool] = None
    latency_ms: float = Field(default=85.0, ge=0.0)


class BenchmarkRunCreateRequest(BaseModel):
    """Trigger a benchmark execution run for an agent version and dataset version."""

    dataset_id: str = Field(..., min_length=1, max_length=64)
    agent_id: Optional[str] = Field(default=None, max_length=64)
    agent_name: Optional[str] = Field(default=None, max_length=128)
    agent_version: Optional[str] = Field(default=None, max_length=64)
    evaluator_types: Optional[List[str]] = None
    simulation_profile: str = Field(default="accurate", max_length=64)
    item_overrides: List[BenchmarkExecutionOverride] = Field(default_factory=list)
    actor: str = Field(default="api_user", max_length=128)


class BenchmarkRunResponse(BaseModel):
    """Benchmark evaluation run summary and metrics."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    evaluation_run_id: str
    dataset_id_str: str
    dataset_name: str
    dataset_version: str
    agent_id_str: str
    agent_name: str
    agent_version: str
    evaluation_config_version: str
    evaluation_config_snapshot: Optional[Dict[str, Any]] = None
    average_score: Optional[float] = None
    pass_rate: Optional[float] = None
    hallucination_rate: Optional[float] = None
    tool_accuracy: Optional[float] = None
    total_items: int
    completed_items: int
    passed_items: int
    failed_items: int
    skipped_items: int
    status: RunStatus
    duration_ms: Optional[float] = None
    started_at: datetime
    completed_at: Optional[datetime] = None


class EvaluatorComparisonMetric(BaseModel):
    """Single evaluator's metric score in a cross-evaluator run comparison."""

    evaluation_id: str
    metric_name: str
    score: Optional[float] = None
    status: str
    match_classification: Optional[str] = None
    explanation: str
    execution_time_ms: float


class EvaluatorComparisonGroup(BaseModel):
    """Aggregated evaluation comparison for one evaluator family."""

    evaluator_type: str
    average_score: Optional[float] = None
    passed_count: int
    failed_count: int
    partial_count: int
    error_count: int
    hallucination_count: int
    artifact_count: int
    metrics: List[EvaluatorComparisonMetric] = Field(default_factory=list)


class RunEvaluatorComparisonResponse(BaseModel):
    """Cross-evaluator comparison (RuleBased vs DeepEval vs RAGAS) for a single run."""

    run_id: str
    task: str
    agent_name: Optional[str] = None
    agent_version: Optional[str] = None
    evaluators: List[EvaluatorComparisonGroup] = Field(default_factory=list)
    score_spread: Optional[float] = None
