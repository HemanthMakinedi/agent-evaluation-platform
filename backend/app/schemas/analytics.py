"""Pydantic schemas for analytics, leaderboard, version comparison, snapshots, and configs."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class EvaluatorLatencyItem(BaseModel):
    """Per-evaluator execution observability stats."""

    evaluator_type: str
    evaluation_count: int
    avg_latency_ms: float
    max_latency_ms: float
    failures: int
    timeouts: int


class HumanReviewSummaryMetrics(BaseModel):
    """Aggregated human review counts and agreement with automated verdicts."""

    total: int
    correct: int
    incorrect: int
    needs_review: int
    overrides: int
    agreement_rate_percent: Optional[float] = None


class EvaluationTrendItem(BaseModel):
    """Daily evaluation trend bucket."""

    date: str
    total_runs: int
    total_evaluations: int
    average_score: Optional[float] = None
    pass_rate_percent: float
    hallucination_count: int


class OverviewMetricsResponse(BaseModel):
    """Overview and evaluation observability metrics."""

    total_runs: int
    completed_runs: int
    failed_runs: int
    completion_rate_percent: float
    average_run_latency_ms: float

    evaluation_count: int
    successful_evaluations: int
    failed_evaluations: int
    error_evaluations: int
    evaluation_failures: int
    evaluation_timeouts: int
    average_score: Optional[float] = None
    unweighted_average_score: Optional[float] = None
    pass_rate_percent: float
    tool_accuracy_percent: float
    hallucination_rate_percent: float
    average_evaluation_duration_ms: float

    evaluator_latency: List[EvaluatorLatencyItem]
    evaluations_per_day: Dict[str, int]
    evaluations_per_agent: Dict[str, int]
    evaluations_per_dataset: Dict[str, int]

    automated_reviews: int
    human_reviews: HumanReviewSummaryMetrics
    evaluation_trends: List[EvaluationTrendItem]


class ToolBreakdownItem(BaseModel):
    """Per-tool reliability and latency metrics."""

    tool_name: str
    total_calls: int
    successful_calls: int
    error_count: int
    success_rate_percent: float
    avg_latency_ms: float


class ToolMetricsResponse(BaseModel):
    """Aggregated tool selection, argument, execution, and retry metrics."""

    total_tool_calls: int
    successful_tool_calls: int
    failed_tool_calls: int
    timeout_count: int
    rate_limit_count: int
    retry_recovered_count: int
    tool_availability_percent: Optional[float] = None
    avg_tool_latency_ms: float
    tool_selection_accuracy_percent: float
    tool_argument_accuracy_percent: float
    total_retries: int
    retried_runs: int
    retry_success_rate_percent: Optional[float] = None
    retry_effectiveness_score: Optional[float] = None
    by_tool: List[ToolBreakdownItem]


class HallucinationTrendItem(BaseModel):
    """Daily hallucination count and rate."""

    date: str
    findings: int
    hallucination_rate_percent: float


class HallucinationMetricsResponse(BaseModel):
    """Aggregated hallucination metrics by category, severity, agent, and dataset."""

    total_findings: int
    runs_with_hallucinations: int
    total_runs: int
    hallucination_rate_percent: float
    by_category: Dict[str, int]
    by_severity: Dict[str, int]
    hallucinations_per_agent: Dict[str, int]
    hallucinations_per_dataset: Dict[str, int]
    hallucination_trend: List[HallucinationTrendItem]


class LeaderboardEntry(BaseModel):
    """Ranked agent version entry on the Agent Leaderboard."""

    rank: int
    agent_id: str
    agent_name: str
    agent_version: str
    release_date: datetime
    total_runs: int
    completed_runs: int
    total_evaluations: int
    average_score: float
    unweighted_average_score: float
    answer_accuracy_percent: float
    tool_selection_accuracy_percent: float
    hallucination_rate_percent: float
    completion_rate_percent: float
    avg_latency_ms: float


class AgentVersionComparisonResponse(BaseModel):
    """Version-to-version delta comparison (e.g. v1 vs v2)."""

    agent_name: str
    base: LeaderboardEntry
    target: LeaderboardEntry
    score_delta: float
    accuracy_delta: float
    tool_accuracy_delta: float
    hallucination_delta: float
    completion_rate_delta: float
    verdict: Literal["improved", "regressed", "unchanged"]


class AnalyticsSnapshotCreateRequest(BaseModel):
    """Payload to compute and store an analytics snapshot."""

    snapshot_type: Literal["leaderboard", "agent", "dataset"]
    scope_key: str = Field(default="global", min_length=1, max_length=256)


class AnalyticsSnapshotItem(BaseModel):
    """Serialized persisted analytics snapshot."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    snapshot_id: str
    snapshot_type: str
    scope_key: str
    payload: Dict[str, Any]
    computed_at: datetime
    created_at: datetime


class EvaluationConfigItem(BaseModel):
    """Serialized evaluator configuration including metric weights."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    evaluator_type: str
    is_enabled: bool
    pass_threshold: float
    partial_threshold: float
    timeout_seconds: float
    max_retries: int
    metric_weights: Optional[Dict[str, float]] = None
    config_payload: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime


class EvaluationConfigUpdateRequest(BaseModel):
    """Payload to update evaluator thresholds, flags, timeouts, or metric weights."""

    is_enabled: Optional[bool] = None
    pass_threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    partial_threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    timeout_seconds: Optional[float] = Field(default=None, gt=0.0, le=300.0)
    max_retries: Optional[int] = Field(default=None, ge=0, le=10)
    metric_weights: Optional[Dict[str, float]] = None
    actor: str = Field(default="admin", min_length=1, max_length=128)
