"""Secret scrubbing utilities to prevent credential exposure in logs or artifacts."""

import re
from typing import Any, Mapping

REDACTED_VALUE = "[REDACTED]"

_SENSITIVE_KEY_FRAGMENTS = (
    "api_key", "apikey", "x-api-key", "x_api_key", "authorization",
    "secret", "password", "passwd", "credential", "access_token",
    "refresh_token", "private_key", "client_secret", "auth_token",
    "session_token", "cookie", "bearer", "token",
)

_SECRET_PATTERNS = (
    re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/-]+=*", re.IGNORECASE),
    re.compile(r"\b(sk-(?:proj-|ant-)?[A-Za-z0-9_\-]{10,})\b"),
    re.compile(r"\b(AIza[0-9A-Za-z_\-]{20,})\b"),
    re.compile(r"\b((?:ghp|gho|ghu|ghs|ghr)_[0-9A-Za-z]{20,}|github_pat_[0-9A-Za-z_]{20,})\b"),
    re.compile(r"\b(AKIA[0-9A-Z]{16})\b"),
    re.compile(r"\b(xox[baprs]-[0-9A-Za-z-]{10,})\b"),
    re.compile(
        r"\b(api_key|apikey|password|passwd|pwd|token|access_token|refresh_token|secret|client_secret|authorization)\s*([:=])\s*(['\"]?)([^\s,'\";&]+)\3",
        re.IGNORECASE,
    ),
)


def scrub_secrets(text: str) -> str:
    """Mask common credential tokens and inline secret assignments in free-form text."""
    cleaned = _SECRET_PATTERNS[0].sub(r"\1[REDACTED]", text)
    cleaned = _SECRET_PATTERNS[1].sub("[REDACTED_KEY]", cleaned)
    cleaned = _SECRET_PATTERNS[2].sub("[REDACTED_KEY]", cleaned)
    cleaned = _SECRET_PATTERNS[3].sub("[REDACTED_TOKEN]", cleaned)
    cleaned = _SECRET_PATTERNS[4].sub("[REDACTED_KEY]", cleaned)
    cleaned = _SECRET_PATTERNS[5].sub("[REDACTED_TOKEN]", cleaned)
    return _SECRET_PATTERNS[6].sub(r"\1\2\3[REDACTED]\3", cleaned)


def _sanitize_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return sanitize_mapping(value)
    if isinstance(value, (list, tuple)):
        return type(value)(_sanitize_value(item) for item in value)
    if isinstance(value, str):
        return scrub_secrets(value)
    return value


def sanitize_mapping(data: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively mask sensitive keys and secret patterns in dictionaries and collections."""
    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        lowered = str(key).lower().strip().replace("-", "_")
        if any(fragment.replace("-", "_") in lowered for fragment in _SENSITIVE_KEY_FRAGMENTS):
            sanitized[key] = REDACTED_VALUE
        else:
            sanitized[key] = _sanitize_value(value)
    return sanitized
