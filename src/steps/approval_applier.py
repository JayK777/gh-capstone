"""Commit approved suggestions to the PR branch. Never merges."""
from __future__ import annotations

import asyncio
from collections import defaultdict

from src.pipeline.clients import CommitConflict, GitHubClient
from src.pipeline.models import PullRequest, Suggestion

__all__ = ["ApprovalApplier", "PathNotAllowed", "NotAuthorized"]


class PathNotAllowed(ValueError):
    pass


class NotAuthorized(PermissionError):
    pass


def _is_allowed(path: str, allowlist: tuple[str, ...]) -> bool:
    if ".." in path.split("/") or path.startswith("/"):
        return False
    return any(path == a or (a.endswith("/") and path.startswith(a)) for a in allowlist)


def _merge(existing: str | None, text: str) -> str | None:
    """Append the suggestion to the existing file; None means it is already present."""
    if existing is None:
        return text + "\n"
    if text in existing:
        return None
    return existing.rstrip("\n") + "\n\n" + text + "\n"


class ApprovalApplier:
    def __init__(self, github: GitHubClient, allowlist: tuple[str, ...]) -> None:
        self._github = github
        self._allowlist = allowlist
        self._locks: defaultdict[tuple[str, str, int], asyncio.Lock] = defaultdict(asyncio.Lock)

    async def _commit_one(self, pr: PullRequest, s: Suggestion) -> bool:
        merged = _merge(await self._github.get_file(pr, s.target_path), s.text)
        if merged is None:
            return False
        sha = await self._github.get_head_sha(pr)
        await self._github.commit_file(pr, s.target_path, merged, sha)
        return True

    async def _commit_with_retry(self, pr: PullRequest, s: Suggestion) -> bool:
        try:
            return await self._commit_one(pr, s)
        except CommitConflict:
            return await self._commit_one(pr, s)

    async def apply(self, pr: PullRequest, user: str, approved: list[Suggestion]) -> int:
        if not await self._github.has_write_access(pr, user):
            raise NotAuthorized(user)
        for s in approved:
            if not _is_allowed(s.target_path, self._allowlist):
                raise PathNotAllowed(s.target_path)
        applied = 0
        async with self._locks[(pr.owner, pr.repo, pr.number)]:
            for s in approved:
                applied += await self._commit_with_retry(pr, s)
        return applied
