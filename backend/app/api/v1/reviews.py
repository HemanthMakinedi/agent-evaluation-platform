"""Human Review API endpoints."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.enums import ReviewStatus
from app.schemas.review import (
    HumanReviewCreateRequest,
    HumanReviewItem,
    PaginatedReviewsResponse,
)
from app.services.review_service import EvaluationNotFoundError, HumanReviewService

router = APIRouter(prefix="/reviews", tags=["Human Reviews"])


def get_review_service() -> HumanReviewService:
    """Dependency returning HumanReviewService."""
    return HumanReviewService()


def _serialize_review(rev) -> HumanReviewItem:
    return HumanReviewItem(
        id=rev.id,
        review_id=rev.review_id,
        evaluation_id_str=rev.evaluation.evaluation_id,
        run_id_str=rev.run.run_id,
        review_status=ReviewStatus(rev.review_status),
        reviewer=rev.reviewer,
        automated_score=rev.automated_score,
        human_score=rev.human_score,
        override_reason=rev.override_reason,
        review_notes=rev.review_notes,
        reviewed_at=rev.reviewed_at,
        created_at=rev.created_at,
    )


@router.post("", response_model=HumanReviewItem, status_code=status.HTTP_201_CREATED)
async def create_human_review(
    payload: HumanReviewCreateRequest,
    db: AsyncSession = Depends(get_db),
    service: HumanReviewService = Depends(get_review_service),
) -> HumanReviewItem:
    """Submit a human verification verdict and optional score override for an evaluation."""
    try:
        review = await service.create_review(
            db,
            evaluation_id=payload.evaluation_id,
            review_status=payload.review_status,
            reviewer=payload.reviewer,
            review_notes=payload.review_notes,
            human_score=payload.human_score,
            override_reason=payload.override_reason,
        )
    except EvaluationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _serialize_review(review)


@router.get("", response_model=PaginatedReviewsResponse)
async def list_human_reviews(
    evaluation_id: Optional[str] = Query(default=None, max_length=64),
    run_id: Optional[str] = Query(default=None, max_length=64),
    review_status: Optional[ReviewStatus] = Query(default=None),
    reviewer: Optional[str] = Query(default=None, max_length=128),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    service: HumanReviewService = Depends(get_review_service),
) -> PaginatedReviewsResponse:
    """List human reviews with filtering and pagination."""
    items, total = await service.list_reviews(
        db,
        evaluation_id=evaluation_id,
        run_id=run_id,
        review_status=review_status.value if review_status else None,
        reviewer=reviewer,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    return PaginatedReviewsResponse(
        items=[_serialize_review(r) for r in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
