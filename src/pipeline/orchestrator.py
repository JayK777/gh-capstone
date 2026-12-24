"""End-to-end analysis under an overall deadline with a bounded retry and graceful degradation."""
from __future__ import annotations

import asyncio

import httpx

from src.pipeline.clients import GitHubClient, LLMClient
from src.pipeline.models import PullRequest, Suggestion
from src.pipeline.observability import METRICS, log_event, timed
from src.steps.change_detector import detect_changes
from src.steps.comment_formatter import format_comment
from src.steps.diff_parser import parse_diff
from src.steps.fallback_suggestions import fallback_suggestions
from src.steps.suggestion_generator import generate_suggestions

__all__ = ["analyse_pull_request"]

RETRYABLE = (httpx.TimeoutException, httpx.TransportError)


async def _fetch_diff_with_retry(github: GitHubClient, pr: PullRequest) -> str:
    try:
        return await github.get_diff(pr)
    except RETRYABLE:
        await asyncio.sleep(0.2)
        return await github.get_diff(pr)


async def _suggest(llm: LLMClient, changes: list) -> list[Suggestion]:
    if not changes:
        return []
    try:
        return await generate_suggestions(llm, changes)
    except (*RETRYABLE, httpx.HTTPStatusError, ValueError):
        METRICS["fallbacks"] += 1
        log_event("llm_fallback")
        return fallback_suggestions(changes)


async def _run(github: GitHubClient, llm: LLMClient, pr: PullRequest) -> list[Suggestion]:
    diffs = parse_diff(await _fetch_diff_with_retry(github, pr))
    changes = detect_changes(diffs)
    suggestions = await _suggest(llm, changes)
    await github.upsert_comment(pr, format_comment(changes, suggestions))
    return suggestions


async def analyse_pull_request(
    github: GitHubClient, llm: LLMClient, pr: PullRequest, deadline_s: float = 5.0
) -> list[Suggestion]:
    with timed(f"{pr.owner}/{pr.repo}#{pr.number}"):
        async with asyncio.timeout(deadline_s):
            return await _run(github, llm, pr)
