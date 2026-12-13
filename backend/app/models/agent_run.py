"""ORM model for recorded AI agent execution runs."""

from datetime import datetime
from typing import TYPE_CHECKING, Any, List, Optional

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, Float, ForeignKey, Index, Integer, JSON, String, Text, event, inspect as sa_inspect
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, utc_now
from app.models.enums import TERMINAL_RUN_STATUSES, RunStatus

if TYPE_CHECKING:
    from app.models.agent import Agent
    from app.models.agent_step import AgentStep
    from app.models.benchmark import BenchmarkDatasetItem
    from app.models.evaluation import Evaluation, HallucinationFinding
    from app.models.evaluation_artifact import EvaluationArtifact
    from app.models.human_review import HumanReview
    from app.models.tool_call import ToolCall


class AgentRun(CreatedAtMixin, Base):
    """Represents a complete end-to-end AI agent execution and ground-truth comparison."""

    __tablename__ = "agent_runs"
    __table_args__ = (
        Index("ix_agent_runs_agent_created", "agent_id", "created_at"),
        Index("ix_agent_runs_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    agent_id: Mapped[int] = mapped_column(
        ForeignKey("agents.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    dataset_item_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("benchmark_dataset_items.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    task: Mapped[str] = mapped_column(Text, nullable=False)
    expected_intent: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    actual_intent: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)

    expected_tool: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    actual_tool: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    expected_arguments: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    actual_arguments: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    expected_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    actual_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    expected_outcome: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    actual_outcome: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    retrieved_contexts: Mapped[Optional[List[str]]] = mapped_column(JSON, nullable=True)

    status: Mapped[str] = mapped_column(
        SAEnum(
            *[s.value for s in RunStatus],
            name="run_status_enum",
            native_enum=False,
            validate_strings=True,
        ),
        default=RunStatus.CREATED.value,
        nullable=False,
        index=True,
    )
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    retry_succeeded: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    total_latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    agent: Mapped["Agent"] = relationship(back_populates="runs")
    dataset_item: Mapped[Optional["BenchmarkDatasetItem"]] = relationship(
        back_populates="agent_runs"
    )
    steps: Mapped[List["AgentStep"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="AgentStep.sequence_order",
    )
    tool_calls: Mapped[List["ToolCall"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )
    evaluations: Mapped[List["Evaluation"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )
    hallucination_findings: Mapped[List["HallucinationFinding"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )
    human_reviews: Mapped[List["HumanReview"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )
    artifacts: Mapped[List["EvaluationArtifact"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )


@event.listens_for(AgentRun, "before_update")
def _prevent_completed_run_mutation(_mapper, _connection, target: AgentRun) -> None:
    history = sa_inspect(target).attrs.status.history
    prior_status = history.deleted[0] if history.deleted else target.status
    if prior_status in TERMINAL_RUN_STATUSES:
        raise PermissionError(
            f"AgentRun '{target.run_id}' is in terminal status '{prior_status}' and its trace is immutable."
        )
