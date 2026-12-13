"""ORM model for recorded agent tool calls and retry attempts."""

from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import Boolean, Enum as SAEnum, Float, ForeignKey, Integer, JSON, String, Text, event
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin
from app.models.enums import ToolCallStatus

if TYPE_CHECKING:
    from app.models.agent_run import AgentRun
    from app.models.agent_step import AgentStep


class ToolCall(CreatedAtMixin, Base):
    """Tracks every tool selection, parameter payload, latency, and outcome."""

    __tablename__ = "tool_calls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tool_call_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    step_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("agent_steps.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    expected_tool_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    arguments: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    expected_arguments: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    response_payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(
        SAEnum(
            *[s.value for s in ToolCallStatus],
            name="tool_call_status_enum",
            native_enum=False,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_retry: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    run: Mapped["AgentRun"] = relationship(back_populates="tool_calls")
    step: Mapped[Optional["AgentStep"]] = relationship(back_populates="tool_calls")


@event.listens_for(ToolCall, "before_update")
def _prevent_tool_call_update(_mapper, _connection, _target) -> None:
    raise PermissionError("ToolCall trace records are immutable once recorded.")


@event.listens_for(ToolCall, "before_delete")
def _prevent_tool_call_delete(_mapper, _connection, _target) -> None:
    raise PermissionError("ToolCall trace records are immutable and cannot be deleted.")
