"""Batched LLM suggestion generation, chunked only when the prompt is too large."""
from __future__ import annotations

import json

from src.pipeline.clients import LLMClient
from src.pipeline.models import DetectedChange, Suggestion
from src.steps.fallback_suggestions import target_for

__all__ = ["generate_suggestions", "chunk_changes"]

MAX_CHANGES_PER_CALL = 50


def chunk_changes(changes: list[DetectedChange], size: int = MAX_CHANGES_PER_CALL) -> list[list[DetectedChange]]:
    return [changes[i : i + size] for i in range(0, len(changes), size)]


def _build_prompt(changes: list[DetectedChange]) -> str:
    items = [{"i": i, "kind": c.kind.value, "name": c.name, "file": c.file} for i, c in enumerate(changes)]
    return (
        "For each code change below write a short Markdown documentation snippet "
        "(doc block, README entry or API changelog entry). Reply with a JSON list of "
        'objects {"i": <index>, "text": <markdown>}.\n' + json.dumps(items)
    )


def _parse_reply(reply: str, changes: list[DetectedChange]) -> list[Suggestion]:
    try:
        rows = json.loads(reply)
        return [Suggestion(changes[int(r["i"])], target_for(changes[int(r["i"])]), str(r["text"])) for r in rows]
    except (json.JSONDecodeError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise ValueError("Unparseable LLM reply") from exc


async def generate_suggestions(llm: LLMClient, changes: list[DetectedChange]) -> list[Suggestion]:
    result: list[Suggestion] = []
    for chunk in chunk_changes(changes):
        result += _parse_reply(await llm.complete(_build_prompt(chunk)), chunk)
    return result
