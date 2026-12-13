"""Formal controlled enums for agent runs, evaluation runs, trace steps, and tool calls."""

from enum import Enum


class RunStatus(str, Enum):
    """Lifecycle states for agent_runs and evaluation_runs."""

    CREATED = "created"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


TERMINAL_RUN_STATUSES = frozenset(
    {
        RunStatus.COMPLETED.value,
        RunStatus.FAILED.value,
        RunStatus.CANCELLED.value,
    }
)


class StepType(str, Enum):
    """Controlled trace step types matching the agent execution lifecycle."""

    USER_TASK = "user_task"
    REASONING = "reasoning"
    TOOL_SELECTION = "tool_selection"
    TOOL_CALL = "tool_call"
    TOOL_RESPONSE = "tool_response"
    RETRY = "retry"
    ERROR = "error"
    FINAL_ANSWER = "final_answer"
    EVALUATION = "evaluation"


class ToolCallStatus(str, Enum):
    """Outcome categories for individual tool invocations."""

    SUCCESS = "success"
    FAILURE = "failure"
    TIMEOUT = "timeout"
    RATE_LIMIT = "rate_limit"
    RETRY_RECOVERED = "retry_recovered"


class EvaluationStatus(str, Enum):
    """Result status for individual metric evaluations."""

    PASS = "pass"
    PARTIAL = "partial"
    FAIL = "fail"
    ERROR = "error"


class MatchClassification(str, Enum):
    """Expected vs Actual comparison outcome."""

    MATCH = "Match"
    PARTIAL_MATCH = "Partial Match"
    MISMATCH = "Mismatch"


class HallucinationCategory(str, Enum):
    """Standardized hallucination classification taxonomy."""

    FACTUAL_ERROR = "Factual Error"
    UNSUPPORTED_CLAIM = "Unsupported Claim"
    TOOL_MISUSE = "Tool Misuse"
    MISSING_INFORMATION = "Missing Information"
    REASONING_FAILURE = "Reasoning Failure"


class HallucinationSeverity(str, Enum):
    """Severity levels for hallucination findings."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ReviewStatus(str, Enum):
    """Human review verdict statuses."""

    CORRECT = "Correct"
    INCORRECT = "Incorrect"
    NEEDS_REVIEW = "Needs Review"
