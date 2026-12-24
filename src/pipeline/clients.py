"""Injectable client interfaces so components can be tested with fakes."""
from __future__ import annotations

from typing import Protocol

from src.pipeline.models import PullRequest

__all__ = ["CommitConflict", "GitHubClient", "LLMClient"]


class CommitConflict(RuntimeError):
    """The PR branch moved while a commit was being prepared."""



class GitHubClient(Protocol):
    async def get_diff(self, pr: PullRequest) -> str: ...

    async def upsert_comment(self, pr: PullRequest, body: str) -> None: ...

    async def get_head_sha(self, pr: PullRequest) -> str: ...

    async def get_head_ref(self, pr: PullRequest) -> str: ...

    async def get_file(self, pr: PullRequest, path: str) -> str | None: ...

    async def commit_file(self, pr: PullRequest, path: str, content: str, sha: str) -> None: ...

    async def has_write_access(self, pr: PullRequest, user: str) -> bool: ...


class LLMClient(Protocol):
    async def complete(self, prompt: str) -> str: ...
