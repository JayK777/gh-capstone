"""Parse unified diffs into per-file added/removed lines."""
from __future__ import annotations

from src.pipeline.models import FileDiff

__all__ = ["parse_diff", "is_code_file"]

CODE_SUFFIXES = (".py", ".ts", ".js", ".java", ".go", ".cs", ".rb")


def is_code_file(path: str) -> bool:
    return path.endswith(CODE_SUFFIXES)


def _file_path(header: str) -> str:
    path = header.removeprefix("+++ ").strip()
    return path.removeprefix("b/")


def parse_diff(diff: str) -> list[FileDiff]:
    files: list[FileDiff] = []
    current: FileDiff | None = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current = FileDiff(path=_file_path(line))
            files.append(current)
        elif current is None or line.startswith("--- "):
            continue
        elif line.startswith("+"):
            current.added.append(line[1:])
        elif line.startswith("-"):
            current.removed.append(line[1:])
    return files
