"""ORM model for configurable evaluation engine thresholds, flags, and timeouts."""

from typing import Any, Optional

from sqlalchemy import Boolean, Float, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class EvaluationConfig(TimestampMixin, Base):
    """Database-persisted evaluator configuration (thresholds, flags, timeouts)."""

    __tablename__ = "evaluation_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evaluator_type: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    pass_threshold: Mapped[float] = mapped_column(Float, default=0.75, nullable=False)
    partial_threshold: Mapped[float] = mapped_column(Float, default=0.45, nullable=False)
    timeout_seconds: Mapped[float] = mapped_column(Float, default=30.0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    metric_weights: Mapped[Optional[dict[str, float]]] = mapped_column(JSON, nullable=True)
    config_payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
