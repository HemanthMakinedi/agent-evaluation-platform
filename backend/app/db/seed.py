"""Idempotent database seeding for evaluator configurations."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.evaluation_config import EvaluationConfig


async def seed_initial_data(session: AsyncSession, settings: Settings) -> None:
    """Ensure baseline evaluator configurations exist in evaluation_configs."""
    configs = [
        (
            "rule_based",
            settings.rule_based_evaluator_enabled,
            {
                "intent_match": 1.0,
                "tool_selection": 1.0,
                "tool_argument_match": 1.0,
                "tool_execution_success": 1.0,
                "retry_effectiveness": 1.0,
                "answer_accuracy": 1.0,
                "answer_relevance": 1.0,
                "answer_completeness": 1.0,
            },
            {
                "mode": "deterministic",
                "checks": [
                    "intent_match",
                    "tool_selection",
                    "tool_argument_match",
                    "tool_execution_success",
                    "retry_effectiveness",
                    "answer_accuracy",
                    "answer_relevance",
                    "answer_completeness",
                    "hallucination_detection",
                ],
            },
        ),
        (
            "deepeval",
            settings.deepeval_evaluator_enabled,
            {
                "deepeval_answer_relevancy": 1.0,
                "deepeval_faithfulness": 1.0,
                "deepeval_hallucination": 1.0,
                "deepeval_context_precision": 1.0,
                "deepeval_context_recall": 1.0,
            },
            {
                "mode": settings.evaluator_mode,
                "metrics": [
                    "Answer Relevancy",
                    "Faithfulness",
                    "Hallucination",
                    "Context Precision",
                    "Context Recall",
                ],
            },
        ),
        (
            "ragas",
            settings.ragas_evaluator_enabled,
            {
                "ragas_faithfulness": 1.0,
                "ragas_context_relevance": 1.0,
                "ragas_answer_correctness": 1.0,
                "ragas_context_precision": 1.0,
            },
            {
                "mode": settings.evaluator_mode,
                "metrics": [
                    "Faithfulness",
                    "Context Relevance",
                    "Answer Correctness",
                    "Context Precision",
                ],
            },
        ),
    ]

    for evaluator_type, is_enabled, weights, payload in configs:
        existing = await session.scalar(
            select(EvaluationConfig).where(
                EvaluationConfig.evaluator_type == evaluator_type
            )
        )
        if existing is None:
            session.add(
                EvaluationConfig(
                    evaluator_type=evaluator_type,
                    is_enabled=is_enabled,
                    pass_threshold=settings.eval_pass_threshold,
                    partial_threshold=settings.eval_partial_threshold,
                    timeout_seconds=settings.eval_timeout_seconds,
                    max_retries=settings.eval_max_retries,
                    metric_weights=weights,
                    config_payload=payload,
                )
            )

    await session.commit()
