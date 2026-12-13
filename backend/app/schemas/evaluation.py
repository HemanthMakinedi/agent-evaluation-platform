"""Pydantic schemas for evaluations, hallucination findings, and evaluation artifacts."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict

from app.models.enums import (
    EvaluationStatus,
    HallucinationCategory,
    HallucinationSeverity,
    MatchClassification,
)


class HallucinationFindingItem(BaseModel):
    """Serialized categorized hallucination finding."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    finding_id: str
    category: HallucinationCategory
    severity: HallucinationSeverity
    explanation: str
    created_at: datetime


class EvaluationArtifactItem(BaseModel):
    """Serialized raw evaluator artifact and debug info."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    artifact_id: str
    evaluator_type: str
    artifact_type: str
    raw_output: Optional[Dict[str, Any]] = None
    evaluator_metadata: Optional[Dict[str, Any]] = None
    debug_info: Optional[Dict[str, Any]] = None
    created_at: datetime


class EvaluationItem(BaseModel):
    """Serialized evaluation metric result."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    evaluation_id: str
    run_id_str: Optional[str] = None
    evaluator_type: str
    metric_name: str
    score: Optional[float] = None
    confidence_score: float
    status: EvaluationStatus
    match_classification: Optional[MatchClassification] = None
    expected_value: Optional[Any] = None
    actual_value: Optional[Any] = None
    explanation: str
    extra_metadata: Optional[Dict[str, Any]] = None
    execution_time_ms: float
    created_at: datetime
    hallucination_findings: List[HallucinationFindingItem] = []
    artifacts: List[EvaluationArtifactItem] = []


class PaginatedEvaluationsResponse(BaseModel):
    """Paginated list of evaluation results."""

    items: List[EvaluationItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class EvaluateRunRequest(BaseModel):
    """Optional filter for explicit run evaluation."""

    evaluator_types: Optional[List[str]] = None
