"""Shared deterministic text-scoring utilities for offline evaluator modes."""

import re
from typing import Iterable, Optional

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "to",
        "was",
        "what",
        "which",
        "with",
    }
)


def tokenize_text(text: Optional[str]) -> list[str]:
    """Extract lowercase alphanumeric tokens."""
    if not text:
        return []
    return re.findall(r"[a-z0-9]+", text.lower())


def content_tokens(text: Optional[str]) -> set[str]:
    """Return unique non-stopword tokens."""
    return {tok for tok in tokenize_text(text) if tok not in _STOPWORDS}


def extract_numbers(text: Optional[str]) -> set[str]:
    """Return numeric literals present in text."""
    if not text:
        return set()
    return set(re.findall(r"(?<![a-zA-Z0-9])\d+(?:\.\d+)?", text))


def token_recall(reference: Optional[str], candidate: Optional[str]) -> float:
    """Compute fraction of reference content tokens present in candidate."""
    ref_tokens = content_tokens(reference)
    cand_tokens = content_tokens(candidate)
    if not ref_tokens:
        return 1.0 if cand_tokens else 0.5
    if not cand_tokens:
        return 0.0
    return round(len(ref_tokens & cand_tokens) / len(ref_tokens), 4)


def token_precision(reference: Optional[str], candidate: Optional[str]) -> float:
    """Compute fraction of candidate content tokens supported by reference."""
    ref_tokens = content_tokens(reference)
    cand_tokens = content_tokens(candidate)
    if not cand_tokens:
        return 0.0
    if not ref_tokens:
        return 0.5
    return round(len(ref_tokens & cand_tokens) / len(cand_tokens), 4)


def token_f1(reference: Optional[str], candidate: Optional[str]) -> float:
    """Compute F1 overlap between reference and candidate content tokens."""
    prec = token_precision(reference, candidate)
    rec = token_recall(reference, candidate)
    if prec + rec == 0:
        return 0.0
    return round((2.0 * prec * rec) / (prec + rec), 4)


def joined_contexts(contexts: Iterable[str]) -> str:
    """Combine non-empty retrieved contexts into a single reference string."""
    return "\n".join(c.strip() for c in contexts if c and c.strip())


def resolve_evaluator_mode(
    default_mode: str,
    config_payload: Optional[dict] = None,
) -> str:
    """Resolve effective mode ('mock' vs 'live') from runtime config or settings."""
    payload_mode = (config_payload or {}).get("mode")
    if isinstance(payload_mode, str) and payload_mode.lower() in {"mock", "live"}:
        return payload_mode.lower()
    if default_mode.lower() == "live":
        return "live"
    return "mock"
