"""Pluggable evaluator registry."""

from typing import Dict, Iterable, Optional

from app.core.config import Settings, get_settings
from app.evaluation.base import BaseEvaluator
from app.evaluation.deepeval_adapter import DeepEvalEvaluator
from app.evaluation.ragas_adapter import RagasEvaluator
from app.evaluation.rule_based import RuleBasedEvaluator


class EvaluatorRegistry:
    """Registry holding pluggable BaseEvaluator implementations by evaluator_type."""

    def __init__(
        self,
        initial: Optional[Dict[str, BaseEvaluator]] = None,
        *,
        settings: Optional[Settings] = None,
    ) -> None:
        resolved_settings = settings or get_settings()
        self._evaluators: Dict[str, BaseEvaluator] = {
            "rule_based": RuleBasedEvaluator(),
            "deepeval": DeepEvalEvaluator(settings=resolved_settings),
            "ragas": RagasEvaluator(settings=resolved_settings),
        }
        if initial:
            self._evaluators.update(initial)

    def register(self, evaluator: BaseEvaluator) -> None:
        """Register or replace an evaluator adapter."""
        self._evaluators[evaluator.evaluator_type] = evaluator

    def get(self, evaluator_type: str) -> Optional[BaseEvaluator]:
        """Look up an evaluator by type."""
        return self._evaluators.get(evaluator_type)

    def registered_types(self) -> Iterable[str]:
        """Return registered evaluator type identifiers."""
        return self._evaluators.keys()
