"""PrCommenter: render, redact and post the single documentation-sync comment on a PR."""

from __future__ import annotations

import os
import re
from typing import Protocol

from src.pipeline.diff_analyzer import DetectedChange
from src.pipeline.doc_suggester import Suggestion

__all__ = ["MARKER", "render_comment", "redact", "post_comment"]

MARKER = "<!-- doc-sync-bot -->"
_TOKEN_RE = re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|Bearer\s+\S{16,})")
_SECRET_ENV_KEYS = ("GITHUB_TOKEN", "JIRA_API_TOKEN")
_KIND_TITLES = {
    "function": "New functions/methods",
    "endpoint": "API endpoint changes",
    "config": "Configuration parameters added",
    "breaking": "Breaking changes",
}


class _CommentClient(Protocol):
    def list_issue_comments(self, pr_number: int) -> list[dict]: ...
    def create_issue_comment(self, pr_number: int, body: str) -> dict: ...
    def update_issue_comment(self, comment_id: int, body: str) -> dict: ...


def redact(text: str) -> str:
    """Mask token-like strings and any loaded secret environment values."""
    text = _TOKEN_RE.sub("[REDACTED]", text)
    for key in _SECRET_ENV_KEYS:
        value = os.environ.get(key, "").strip()
        if len(value) >= 8:
            text = text.replace(value, "[REDACTED]")
    return text


def render_comment(
    changes: list[DetectedChange], suggestions: list[Suggestion], docs_link: str = "docs/api"
) -> str:
    """Build the Markdown comment: detected changes, suggested updates and doc links."""
    lines = [MARKER, "## 📄 Documentation Sync", ""]
    if not changes:
        lines.append("No code changes requiring documentation updates were detected.")
        return "\n".join(lines) + "\n"
    lines.append("### Detected code changes")
    for kind, title in _KIND_TITLES.items():
        items = [c for c in changes if c.kind == kind]
        if items:
            lines.append(f"**{title}**")
            lines.extend(f"- `{c.name}` in `{c.file}` {c.detail}".rstrip() for c in items)
    lines += ["", "### Suggested documentation updates"]
    for s in suggestions:
        indented = "\n".join(f"  {ln}" if ln else "" for ln in s.text.splitlines())
        lines.append(f"- [ ] **{s.target}** — `{s.change.name}`\n\n  ```\n{indented}\n  ```")
    lines += ["", f"### Generated docs\nSee [{docs_link}]({docs_link}) for auto-generated reference docs."]
    return "\n".join(lines) + "\n"


def post_comment(client: _CommentClient, pr_number: int, body: str) -> str:
    """Create the sync comment, or update the existing one; returns 'created' or 'updated'."""
    safe_body = redact(body)
    for comment in client.list_issue_comments(pr_number):
        if MARKER in comment.get("body", ""):
            client.update_issue_comment(comment["id"], safe_body)
            return "updated"
    client.create_issue_comment(pr_number, safe_body)
    return "created"
