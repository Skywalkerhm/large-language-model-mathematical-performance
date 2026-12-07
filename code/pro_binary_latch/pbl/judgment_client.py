"""Compatibility facade for the canonical Fold-X client in :mod:`src`."""

from src.judgment_client import (
    DEFAULT_URL,
    evaluate_binary_tree,
    evaluate_flat,
    evaluate_questions,
)

__all__ = [
    "DEFAULT_URL",
    "evaluate_binary_tree",
    "evaluate_flat",
    "evaluate_questions",
]
