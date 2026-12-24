"""Async GitHub REST client with explicit timeouts."""
from __future__ import annotations

import base64
from urllib.parse import quote

import httpx

from src.pipeline.clients import CommitConflict
from src.pipeline.models import PullRequest

__all__ = ["HttpGitHubClient", "BOT_MARKER"]

API = "https://api.github.com"
BOT_MARKER = "<!-- doc-sync-bot -->"


class HttpGitHubClient:
    def __init__(self, token: str, timeout_s: float = 3.0) -> None:
        self._client = httpx.AsyncClient(
            base_url=API,
            timeout=timeout_s,
            headers={"Authorization": f"Bearer {token}", "X-GitHub-Api-Version": "2022-11-28"},
        )

    def _repo(self, pr: PullRequest) -> str:
        return f"/repos/{pr.owner}/{pr.repo}"

    async def get_diff(self, pr: PullRequest) -> str:
        resp = await self._client.get(
            f"{self._repo(pr)}/pulls/{pr.number}",
            headers={"Accept": "application/vnd.github.v3.diff"},
        )
        resp.raise_for_status()
        return resp.text

    async def _find_bot_comment(self, url: str) -> int | None:
        page = 1
        while True:
            resp = await self._client.get(url, params={"per_page": 100, "page": page})
            resp.raise_for_status()
            comments = resp.json()
            for comment in comments:
                if BOT_MARKER in comment.get("body", ""):
                    return comment["id"]
            if len(comments) < 100:
                return None
            page += 1

    async def upsert_comment(self, pr: PullRequest, body: str) -> None:
        url = f"{self._repo(pr)}/issues/{pr.number}/comments"
        comment_id = await self._find_bot_comment(url)
        if comment_id is None:
            resp = await self._client.post(url, json={"body": body})
        else:
            resp = await self._client.patch(
                f"{self._repo(pr)}/issues/comments/{comment_id}", json={"body": body}
            )
        resp.raise_for_status()

    async def _get_pull(self, pr: PullRequest) -> dict:
        resp = await self._client.get(f"{self._repo(pr)}/pulls/{pr.number}")
        resp.raise_for_status()
        return resp.json()

    async def get_head_sha(self, pr: PullRequest) -> str:
        return (await self._get_pull(pr))["head"]["sha"]

    async def get_head_ref(self, pr: PullRequest) -> str:
        return (await self._get_pull(pr))["head"]["ref"]

    def _contents_url(self, pr: PullRequest, path: str) -> str:
        return f"{self._repo(pr)}/contents/{quote(path)}"

    async def _file_meta(self, pr: PullRequest, path: str) -> dict | None:
        resp = await self._client.get(self._contents_url(pr, path), params={"ref": pr.head_ref})
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()

    async def get_file(self, pr: PullRequest, path: str) -> str | None:
        meta = await self._file_meta(pr, path)
        if meta is None:
            return None
        return base64.b64decode(meta["content"]).decode()

    async def commit_file(self, pr: PullRequest, path: str, content: str, sha: str) -> None:
        if await self.get_head_sha(pr) != sha:
            raise CommitConflict(path)
        meta = await self._file_meta(pr, path)
        payload = {
            "message": f"docs: sync {path}",
            "content": base64.b64encode(content.encode()).decode(),
            "branch": pr.head_ref,
        }
        if meta:
            payload["sha"] = meta["sha"]
        resp = await self._client.put(self._contents_url(pr, path), json=payload)
        if resp.status_code in (409, 422):
            raise CommitConflict(path)
        resp.raise_for_status()

    async def has_write_access(self, pr: PullRequest, user: str) -> bool:
        resp = await self._client.get(f"{self._repo(pr)}/collaborators/{user}/permission")
        if resp.status_code != 200:
            return False
        return resp.json().get("permission") in {"admin", "maintain", "write"}

    async def aclose(self) -> None:
        await self._client.aclose()
