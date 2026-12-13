"""ORM models for versioned benchmark datasets, items, and benchmark evaluation runs."""

from datetime import datetime
from typing import TYPE_CHECKING, Any, List, Optional

from sqlalchemy import DateTime, Enum as SAEnum, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, TimestampMixin, utc_now
from app.models.enums import RunStatus

if TYPE_CHECKING:
    from app.models.agent import Agent
    from app.models.agent_run import AgentRun
    from app.models.evaluation import Evaluation


class BenchmarkDataset(TimestampMixin, Base):
    """Versioned benchmark dataset catalog."""

    __tablename__ = "benchmark_datasets"
    __table_args__ = (
        UniqueConstraint("dataset_name", "dataset_version", name="uq_datasets_name_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    dataset_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    dataset_version: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    items: Mapped[List["BenchmarkDatasetItem"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
    )
    evaluation_runs: Mapped[List["EvaluationRun"]] = relationship(back_populates="dataset")


class BenchmarkDatasetItem(CreatedAtMixin, Base):
    """Individual benchmark evaluation case with ground-truth expectations."""

    __tablename__ = "benchmark_dataset_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("benchmark_datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    task: Mapped[str] = mapped_column(Text, nullable=False)
    expected_intent: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    expected_tool: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    expected_arguments: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    expected_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    expected_outcome: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    reference_contexts: Mapped[Optional[List[str]]] = mapped_column(JSON, nullable=True)

    dataset: Mapped["BenchmarkDataset"] = relationship(back_populates="items")
    agent_runs: Mapped[List["AgentRun"]] = relationship(back_populates="dataset_item")


class EvaluationRun(CreatedAtMixin, Base):
    """Tracks historical benchmark execution runs per dataset and agent version."""

    __tablename__ = "evaluation_runs"
    __table_args__ = (
        Index("ix_eval_runs_dataset_agent", "dataset_id", "agent_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evaluation_run_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("benchmark_datasets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    agent_id: Mapped[int] = mapped_column(
        ForeignKey("agents.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    agent_version: Mapped[str] = mapped_column(String(64), nullable=False, default="1.0.0")
    dataset_version: Mapped[str] = mapped_column(String(64), nullable=False, default="1.0.0")
    evaluation_config_version: Mapped[str] = mapped_column(
        String(64), nullable=False, default="v1"
    )
    evaluation_config_snapshot: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )
    average_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pass_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    hallucination_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    tool_accuracy: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    passed_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(
        SAEnum(
            *[s.value for s in RunStatus],
            name="eval_run_status_enum",
            native_enum=False,
            validate_strings=True,
        ),
        default=RunStatus.CREATED.value,
        nullable=False,
        index=True,
    )
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    dataset: Mapped["BenchmarkDataset"] = relationship(back_populates="evaluation_runs")
    agent: Mapped["Agent"] = relationship(back_populates="evaluation_runs")
    evaluations: Mapped[List["Evaluation"]] = relationship(back_populates="evaluation_run")
