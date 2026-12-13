"""ORM model for replayable step-by-step agent execution traces."""

from datetime import datetime
from typing import TYPE_CHECKING, Any, List, Optional

from sqlalchemy import DateTime, Enum as SAEnum, Float, ForeignKey, Index, Integer, JSON, String, event
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, utc_now
from app.models.enums import StepType

if TYPE_CHECKING:
    from app.models.agent_run import AgentRun
    from app.models.tool_call import ToolCall


class AgentStep(CreatedAtMixin, Base):
    """Represents a single chronological trace step within an agent execution run."""

    __tablename__ = "agent_steps"
    __table_args__ = (
        Index("ix_agent_steps_run_seq", "run_id", "sequence_order"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    step_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sequence_order: Mapped[int] = mapped_column(Integer, nullable=False)
    step_type: Mapped[str] = mapped_column(
        SAEnum(
            *[s.value for s in StepType],
            name="step_type_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    input_payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    output_payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="success", nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )

    run: Mapped["AgentRun"] = relationship(back_populates="steps")
    tool_calls: Mapped[List["ToolCall"]] = relationship(back_populates="step")


@event.listens_for(AgentStep, "before_update")
def _prevent_step_update(_mapper, _connection, _target) -> None:
    raise PermissionError("AgentStep trace records are immutable once recorded.")


@event.listens_for(AgentStep, "before_delete")
def _prevent_step_delete(_mapper, _connection, _target) -> None:
    raise PermissionError("AgentStep trace records are immutable and cannot be deleted.")
