"""DocSuggester: turn detected changes into suggested documentation updates (pure functions)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from src.pipeline.diff_analyzer import DetectedChange

__all__ = ["Suggestion", "suggest_docs"]


@dataclass(frozen=True)
class Suggestion:
    """A suggested documentation update tied to one detected change."""

    change: DetectedChange
    target: str  # file or README section to update
    text: str  # suggested doc block or changelog entry


def suggest_docs(changes: list[DetectedChange], today: date | None = None) -> list[Suggestion]:
    """Return one suggestion per change, in the order the changes were detected."""
    stamp = (today or date.today()).isoformat()
    return [_suggest_one(change, stamp) for change in changes]


def _suggest_one(change: DetectedChange, stamp: str) -> Suggestion:
    if change.kind == "function":
        return Suggestion(change, f"docs/api ({change.file})", _function_block(change))
    if change.kind == "endpoint":
        text = f"### `{change.name}`\n\nDescribe parameters, responses and errors."
        return Suggestion(change, "README.md > API endpoints", text)
    if change.kind == "config":
        text = f"| `{change.name}` | _description_ | _default_ |"
        return Suggestion(change, "README.md > Configuration", text)
    text = f"- {stamp} **BREAKING** `{change.name}`: {change.detail}"
    return Suggestion(change, "CHANGELOG.md > API changelog", text)


def _function_block(change: DetectedChange) -> str:
    return (
        f"### `{change.name}{change.detail}`\n\n"
        "Describe what it does, its parameters and return value."
    )
