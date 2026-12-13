"""Base evaluation contract, context, and threshold classification helpers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

from app.models.enums import (
    EvaluationStatus,
    HallucinationCategory,
    HallucinationSeverity,
    MatchClassification,
)


@dataclass(frozen=True)
class HallucinationDraft:
    """Hallucination finding emitted by an evaluator to be persisted and linked."""

    category: HallucinationCategory
    severity: HallucinationSeverity
    explanation: str


@dataclass(frozen=True)
class EvaluationResult:
    """Normalized evaluation metric returned by every BaseEvaluator implementation."""

    metric_name: str
    score: Optional[float]
    status: EvaluationStatus
    explanation: str
    metadata: dict[str, Any] = field(default_factory=dict)
    expected_value: Any = None
    actual_value: Any = None
    confidence_score: float = 1.0
    match_classification: Optional[MatchClassification] = None
    hallucinations: list[HallucinationDraft] = field(default_factory=list)


@dataclass(frozen=True)
class ToolCallSnapshot:
    """Read-only snapshot of a recorded ToolCall for evaluation."""

    tool_name: str
    expected_tool_name: Optional[str]
    arguments: Optional[dict[str, Any]]
    expected_arguments: Optional[dict[str, Any]]
    response_payload: Optional[dict[str, Any]]
    latency_ms: float
    status: str
    error_message: Optional[str]
    attempt_number: int
    is_retry: bool


@dataclass(frozen=True)
class StepSnapshot:
    """Read-only snapshot of a recorded AgentStep for evaluation."""

    sequence_order: int
    step_type: str
    input_payload: Optional[dict[str, Any]]
    output_payload: Optional[dict[str, Any]]
    latency_ms: float
    status: str


@dataclass(frozen=True)
class EvaluationContext:
    """Immutable run context passed to evaluators."""

    run_id: str
    task: str
    expected_intent: Optional[str]
    actual_intent: Optional[str]
    expected_tool: Optional[str]
    actual_tool: Optional[str]
    expected_arguments: Optional[dict[str, Any]]
    actual_arguments: Optional[dict[str, Any]]
    expected_answer: Optional[str]
    actual_answer: Optional[str]
    expected_outcome: Optional[str]
    actual_outcome: Optional[str]
    retrieved_contexts: list[str]
    status: str
    retry_count: int
    retry_succeeded: Optional[bool]
    total_latency_ms: float
    steps: list[StepSnapshot]
    tool_calls: list[ToolCallSnapshot]
    pass_threshold: float = 0.75
    partial_threshold: float = 0.45
    config_payload: dict[str, Any] = field(default_factory=dict)


def score_to_status_and_match(
    score: Optional[float],
    *,
    pass_threshold: float = 0.75,
    partial_threshold: float = 0.45,
) -> tuple[EvaluationStatus, Optional[MatchClassification]]:
    """Map a 0.0-1.0 score to EvaluationStatus and Match / Partial Match / Mismatch."""
    if score is None:
        return EvaluationStatus.ERROR, None
    if score >= pass_threshold:
        return EvaluationStatus.PASS, MatchClassification.MATCH
    if score >= partial_threshold:
        return EvaluationStatus.PARTIAL, MatchClassification.PARTIAL_MATCH
    return EvaluationStatus.FAIL, MatchClassification.MISMATCH


class BaseEvaluator(ABC):
    """Abstract base class for all pluggable evaluators (Rule-based, DeepEval, RAGAS)."""

    evaluator_type: str

    @abstractmethod
    async def evaluate(self, context: EvaluationContext) -> list[EvaluationResult]:
        """Evaluate an agent execution context and return normalized EvaluationResults."""
        raise NotImplementedError
