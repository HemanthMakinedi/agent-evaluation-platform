"""Human Review workflow service supporting automated vs human score overrides."""

import uuid
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.base import utc_now
from app.models.agent_run import AgentRun
from app.models.enums import ReviewStatus
from app.models.evaluation import Evaluation
from app.models.human_review import HumanReview
from app.services.audit_service import AuditService


class EvaluationNotFoundError(Exception):
    """Raised when the referenced Evaluation cannot be found."""


class HumanReviewService:
    """Manages human verification verdicts and automated vs human review metrics."""

    def __init__(self, audit_service: Optional[AuditService] = None) -> None:
        self._audit = audit_service or AuditService()

    async def create_review(
        self,
        session: AsyncSession,
        *,
        evaluation_id: str,
        review_status: ReviewStatus,
        reviewer: str = "reviewer",
        review_notes: Optional[str] = None,
        human_score: Optional[float] = None,
        override_reason: Optional[str] = None,
    ) -> HumanReview:
        """Create a human review linked to an Evaluation, capturing automated_score."""
        stmt = (
            select(Evaluation)
            .options(selectinload(Evaluation.run))
            .where(Evaluation.evaluation_id == evaluation_id)
        )
        evaluation = await session.scalar(stmt)
        if evaluation is None:
            raise EvaluationNotFoundError(f"Evaluation '{evaluation_id}' not found.")

        review = HumanReview(
            review_id=str(uuid.uuid4()),
            evaluation_id=evaluation.id,
            run_id=evaluation.run_id,
            review_status=review_status.value,
            reviewer=reviewer.strip() or "reviewer",
            automated_score=evaluation.score,
            human_score=human_score,
            override_reason=override_reason,
            review_notes=review_notes,
            reviewed_at=utc_now(),
        )
        session.add(review)
        await session.flush()

        await self._audit.record_change(
            session,
            entity_type="human_review",
            entity_id=review.review_id,
            change_type="create",
            actor=review.reviewer,
            previous_value={"automated_score": evaluation.score},
            new_value={
                "evaluation_id": evaluation.evaluation_id,
                "review_status": review.review_status,
                "human_score": review.human_score,
                "override_reason": review.override_reason,
            },
            commit=False,
        )

        await session.commit()
        return await self.get_by_review_id(session, review.review_id)

    async def get_by_review_id(self, session: AsyncSession, review_id: str) -> HumanReview:
        stmt = (
            select(HumanReview)
            .options(selectinload(HumanReview.evaluation), selectinload(HumanReview.run))
            .where(HumanReview.review_id == review_id)
        )
        row = await session.scalar(stmt)
        assert row is not None
        return row

    async def list_reviews(
        self,
        session: AsyncSession,
        *,
        evaluation_id: Optional[str] = None,
        run_id: Optional[str] = None,
        review_status: Optional[str] = None,
        reviewer: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[HumanReview], int]:
        """List human reviews with filtering and pagination."""
        conditions = []
        if review_status:
            conditions.append(HumanReview.review_status == review_status)
        if reviewer:
            conditions.append(HumanReview.reviewer == reviewer)

        count_stmt = select(func.count(HumanReview.id))
        query_stmt = select(HumanReview).options(
            selectinload(HumanReview.evaluation),
            selectinload(HumanReview.run),
        )

        if evaluation_id:
            count_stmt = count_stmt.join(Evaluation, HumanReview.evaluation_id == Evaluation.id)
            query_stmt = query_stmt.join(Evaluation, HumanReview.evaluation_id == Evaluation.id)
            conditions.append(Evaluation.evaluation_id == evaluation_id)

        if run_id:
            count_stmt = count_stmt.join(AgentRun, HumanReview.run_id == AgentRun.id)
            query_stmt = query_stmt.join(AgentRun, HumanReview.run_id == AgentRun.id)
            conditions.append(AgentRun.run_id == run_id)

        if conditions:
            count_stmt = count_stmt.where(*conditions)
            query_stmt = query_stmt.where(*conditions)

        total = int((await session.scalar(count_stmt)) or 0)
        offset = (page - 1) * page_size
        query_stmt = (
            query_stmt.order_by(HumanReview.reviewed_at.desc(), HumanReview.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        items = list((await session.scalars(query_stmt)).all())
        return items, total
