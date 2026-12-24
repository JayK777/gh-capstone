"""Render the PR comment with detected changes and approvable suggestions."""
from __future__ import annotations

import base64
import json
import re

from src.pipeline.github_client import BOT_MARKER
from src.pipeline.models import ChangeKind, DetectedChange, Suggestion

__all__ = ["format_comment", "parse_checked", "decode_suggestions"]

CHECKED_RE = re.compile(r"- \[[xX]\] .*?<!-- id:(\d+) -->")
DATA_RE = re.compile(r"<!-- data:([A-Za-z0-9+/=]+) -->")


def _encode_suggestions(suggestions: list[Suggestion]) -> str:
    rows = [
        {"k": s.change.kind.value, "n": s.change.name, "f": s.change.file,
         "p": s.target_path, "t": s.text, "d": s.degraded}
        for s in suggestions
    ]
    return base64.b64encode(json.dumps(rows).encode()).decode()


def decode_suggestions(comment_body: str) -> list[Suggestion]:
    """Rebuild suggestions embedded in the bot comment; empty if absent or corrupt."""
    match = DATA_RE.search(comment_body)
    if not match:
        return []
    try:
        rows = json.loads(base64.b64decode(match.group(1)))
        return [
            Suggestion(DetectedChange(ChangeKind(r["k"]), r["n"], r["f"]), r["p"], r["t"], r["d"])
            for r in rows
        ]
    except (ValueError, KeyError, TypeError):
        return []


def _changes_section(changes: list[DetectedChange]) -> str:
    if not changes:
        return "_No documentation-relevant code changes detected._"
    return "\n".join(f"- **{c.kind.value}** `{c.name}` in `{c.file}`" for c in changes)


def _suggestion_line(index: int, s: Suggestion) -> str:
    body = s.text.replace("\n", "\n  > ")
    return f"- [ ] Apply to `{s.target_path}` <!-- id:{index} -->\n  > {body}"


def format_comment(changes: list[DetectedChange], suggestions: list[Suggestion]) -> str:
    parts = [BOT_MARKER, "## 📄 Documentation Sync", "### Detected changes", _changes_section(changes)]
    if suggestions:
        degraded = any(s.degraded for s in suggestions)
        parts.append("### Suggested documentation updates")
        if degraded:
            parts.append("_Degraded mode: template suggestions (AI service unavailable)._")
        parts += [_suggestion_line(i, s) for i, s in enumerate(suggestions)]
        paths = sorted({s.target_path for s in suggestions})
        parts.append("### Generated doc files\n" + "\n".join(f"- `{p}`" for p in paths))
        parts.append(f"<!-- data:{_encode_suggestions(suggestions)} -->")
    if any(c.kind is ChangeKind.BREAKING for c in changes):
        parts.append("> ⚠️ Breaking changes detected.")
    return "\n\n".join(parts)


def parse_checked(comment_body: str) -> list[int]:
    return [int(m) for m in CHECKED_RE.findall(comment_body)]
