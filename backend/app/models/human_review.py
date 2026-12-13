"""ORM model for human reviewer verifications of agent evaluations."""

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, Enum as SAEnum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, utc_now
from app.models.enums import ReviewStatus

if TYPE_CHECKING:
    from app.models.agent_run import AgentRun
    from app.models.evaluation import Evaluation


class HumanReview(CreatedAtMixin, Base):
    """Stores human review judgments (Correct / Incorrect / Needs Review)."""

    __tablename__ = "human_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    review_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    evaluation_id: Mapped[int] = mapped_column(
        ForeignKey("evaluations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    run_id: Mapped[int] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    review_status: Mapped[str] = mapped_column(
        SAEnum(
            *[r.value for r in ReviewStatus],
            name="review_status_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    reviewer: Mapped[str] = mapped_column(String(128), default="reviewer", nullable=False)
    automated_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    human_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    override_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    review_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )

    evaluation: Mapped["Evaluation"] = relationship(back_populates="human_reviews")
    run: Mapped["AgentRun"] = relationship(back_populates="human_reviews")
