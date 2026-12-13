"""ORM model for versioned AI agents."""

from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utc_now

if TYPE_CHECKING:
    from app.models.agent_run import AgentRun
    from app.models.benchmark import EvaluationRun


class Agent(TimestampMixin, Base):
    """Represents a registered AI agent version (e.g. v1, v2, v3)."""

    __tablename__ = "agents"
    __table_args__ = (
        UniqueConstraint("agent_name", "agent_version", name="uq_agents_name_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    agent_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    agent_version: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    release_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    runs: Mapped[List["AgentRun"]] = relationship(back_populates="agent")
    evaluation_runs: Mapped[List["EvaluationRun"]] = relationship(back_populates="agent")
