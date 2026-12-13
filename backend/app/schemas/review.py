"""Pydantic schemas for Human Review workflows."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ReviewStatus


class HumanReviewCreateRequest(BaseModel):
    """Payload to submit a human review on an automated evaluation."""

    evaluation_id: str = Field(..., min_length=1, max_length=64)
    review_status: ReviewStatus
    reviewer: str = Field(default="reviewer", min_length=1, max_length=128)
    human_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    override_reason: Optional[str] = Field(default=None, max_length=2000)
    review_notes: Optional[str] = Field(default=None, max_length=4000)


class HumanReviewItem(BaseModel):
    """Serialized human review record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    review_id: str
    evaluation_id_str: str
    run_id_str: str
    review_status: ReviewStatus
    reviewer: str
    automated_score: Optional[float] = None
    human_score: Optional[float] = None
    override_reason: Optional[str] = None
    review_notes: Optional[str] = None
    reviewed_at: datetime
    created_at: datetime


class PaginatedReviewsResponse(BaseModel):
    """Paginated list of human reviews."""

    items: List[HumanReviewItem]
    total: int
    page: int
    page_size: int
    total_pages: int
