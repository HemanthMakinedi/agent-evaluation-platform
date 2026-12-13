"""ORM model for raw evaluator outputs, metadata, and debugging artifacts."""

from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin

if TYPE_CHECKING:
    from app.models.agent_run import AgentRun
    from app.models.evaluation import Evaluation


class EvaluationArtifact(CreatedAtMixin, Base):
    """Stores raw evaluator responses, metadata, and debug traces for auditability."""

    __tablename__ = "evaluation_artifacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    artifact_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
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
    evaluator_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    artifact_type: Mapped[str] = mapped_column(String(64), default="raw_output", nullable=False)
    raw_output: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    evaluator_metadata: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    debug_info: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    run: Mapped["AgentRun"] = relationship(back_populates="artifacts")
    evaluation: Mapped[Optional["Evaluation"]] = relationship(back_populates="artifacts")
