"""Rule-based detection of documentation-relevant code changes."""
from __future__ import annotations

import re

from src.pipeline.models import ChangeKind, DetectedChange, FileDiff
from src.steps.diff_parser import is_code_file

__all__ = ["detect_changes"]

FUNC_RE = re.compile(r"^\s*(?:async\s+)?(?:def|function|func)\s+(\w+)|^\s*export\s+(?:async\s+)?function\s+(\w+)")
ENDPOINT_RE = re.compile(r"""(?:@\w+\.|\b\w+\.)(get|post|put|patch|delete)\(\s*["'](/[^"']*)["']""", re.I)
CONFIG_RE = re.compile(r"""(?:os\.environ(?:\.get)?\(|os\.getenv\(|process\.env\.)\s*["']?([A-Z][A-Z0-9_]+)""")
COMMENT_PREFIXES = ("#", "//", "/*", "*", '"""', "'''")


def _is_comment(line: str) -> bool:
    return line.strip().startswith(COMMENT_PREFIXES) or not line.strip()


def _signature(line: str) -> str | None:
    match = FUNC_RE.match(line)
    return (match.group(1) or match.group(2)) if match else None


def _added_changes(diff: FileDiff) -> list[DetectedChange]:
    found: list[DetectedChange] = []
    for line in diff.added:
        if _is_comment(line):
            continue
        if (name := _signature(line)) and not name.startswith("_"):
            found.append(DetectedChange(ChangeKind.FUNCTION, name, diff.path))
        if m := ENDPOINT_RE.search(line):
            found.append(DetectedChange(ChangeKind.ENDPOINT, f"{m.group(1).upper()} {m.group(2)}", diff.path))
        if m := CONFIG_RE.search(line):
            found.append(DetectedChange(ChangeKind.CONFIG, m.group(1), diff.path))
    return found


def _breaking_changes(diff: FileDiff) -> list[DetectedChange]:
    added = {n for line in diff.added if (n := _signature(line))}
    removed = {n for line in diff.removed if (n := _signature(line)) and not n.startswith("_")}
    return [DetectedChange(ChangeKind.BREAKING, n, diff.path) for n in sorted(removed - added)]


def detect_changes(diffs: list[FileDiff]) -> list[DetectedChange]:
    changes: list[DetectedChange] = []
    for diff in diffs:
        if not is_code_file(diff.path):
            continue
        changes += _added_changes(diff) + _breaking_changes(diff)
    return list(dict.fromkeys(changes))
