"""ORM models for evaluation metric scores and hallucination classifications."""

from typing import TYPE_CHECKING, Any, List, Optional

from sqlalchemy import Enum as SAEnum, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin
from app.models.enums import EvaluationStatus, HallucinationCategory, HallucinationSeverity, MatchClassification

if TYPE_CHECKING:
    from app.models.agent_run import AgentRun
    from app.models.benchmark import EvaluationRun
    from app.models.evaluation_artifact import EvaluationArtifact
    from app.models.human_review import HumanReview


class Evaluation(CreatedAtMixin, Base):
    """Stores normalized evaluation metric results produced by pluggable evaluators."""

    __tablename__ = "evaluations"
    __table_args__ = (
        Index("ix_evaluations_run_metric", "run_id", "metric_name"),
        Index("ix_evaluations_type_status", "evaluator_type", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evaluation_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    run_id: Mapped[int] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evaluation_run_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    evaluator_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    metric_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    status: Mapped[str] = mapped_column(
        SAEnum(
            *[s.value for s in EvaluationStatus],
            name="evaluation_status_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    match_classification: Mapped[Optional[str]] = mapped_column(
        SAEnum(
            *[m.value for m in MatchClassification],
            name="match_classification_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=True,
        index=True,
    )
    expected_value: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    actual_value: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    extra_metadata: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    execution_time_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    run: Mapped["AgentRun"] = relationship(back_populates="evaluations")
    evaluation_run: Mapped[Optional["EvaluationRun"]] = relationship(
        back_populates="evaluations"
    )
    hallucination_findings: Mapped[List["HallucinationFinding"]] = relationship(
        back_populates="evaluation",
        cascade="all, delete-orphan",
    )
    human_reviews: Mapped[List["HumanReview"]] = relationship(
        back_populates="evaluation",
        cascade="all, delete-orphan",
    )
    artifacts: Mapped[List["EvaluationArtifact"]] = relationship(
        back_populates="evaluation",
        cascade="all, delete-orphan",
    )


class HallucinationFinding(CreatedAtMixin, Base):
    """Categorized hallucination finding detected during agent evaluation."""

    __tablename__ = "hallucination_findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    finding_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evaluation_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("evaluations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    category: Mapped[str] = mapped_column(
        SAEnum(
            *[c.value for c in HallucinationCategory],
            name="hallucination_category_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    severity: Mapped[str] = mapped_column(
        SAEnum(
            *[s.value for s in HallucinationSeverity],
            name="hallucination_severity_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    explanation: Mapped[str] = mapped_column(Text, nullable=False)

    run: Mapped["AgentRun"] = relationship(back_populates="hallucination_findings")
    evaluation: Mapped[Optional["Evaluation"]] = relationship(
        back_populates="hallucination_findings"
    )
