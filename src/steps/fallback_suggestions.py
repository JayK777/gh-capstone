"""Deterministic template suggestions used when the LLM is unavailable."""
from __future__ import annotations

from src.pipeline.models import ChangeKind, DetectedChange, Suggestion

__all__ = ["fallback_suggestions", "target_for"]


def target_for(change: DetectedChange) -> str:
    if change.kind is ChangeKind.ENDPOINT:
        return "docs/api.md"
    if change.kind in (ChangeKind.CONFIG, ChangeKind.BREAKING):
        return "README.md"
    return "docs/reference.md"


def _template(change: DetectedChange) -> str:
    templates = {
        ChangeKind.FUNCTION: f"### `{change.name}`\nTODO: describe purpose, parameters and return value.",
        ChangeKind.ENDPOINT: f"- `{change.name}` — TODO: describe request and response.",
        ChangeKind.CONFIG: f"- `{change.name}` — TODO: describe this configuration option.",
        ChangeKind.BREAKING: f"- **Breaking:** `{change.name}` was removed or renamed.",
    }
    return templates[change.kind]


def fallback_suggestions(changes: list[DetectedChange]) -> list[Suggestion]:
    return [Suggestion(c, target_for(c), _template(c), degraded=True) for c in changes]
