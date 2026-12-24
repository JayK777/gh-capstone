"""DiffAnalyzer: detect documentation-relevant changes in a unified diff (single pass, no I/O)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

__all__ = ["DetectedChange", "analyze_diff"]

_DOC_SUFFIXES = {".md", ".rst", ".txt"}
_CONFIG_SUFFIXES = {".env", ".ini", ".cfg", ".toml", ".yml", ".yaml", ".json", ".example"}
_COMMENT_PREFIXES = ("#", "//", ";", "/*", "*")

_FUNC_RE = re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:def|function)\s+(\w+)\s*\(([^)]*)")
_DECORATOR_ROUTE_RE = re.compile(
    r"@\w+\.(get|post|put|patch|delete)\(\s*[\"']([^\"']+)", re.IGNORECASE
)
_EXPRESS_ROUTE_RE = re.compile(
    r"\b(?:app|router)\.(get|post|put|patch|delete)\(\s*[\"']([^\"']+)", re.IGNORECASE
)
_CONFIG_KEY_RE = re.compile(r"^\s*([A-Za-z_][\w.-]*)\s*[=:]")


@dataclass(frozen=True)
class DetectedChange:
    """One documentation-relevant change found in a diff."""

    kind: str  # function | endpoint | config | breaking
    name: str
    file: str
    detail: str = ""


@dataclass
class _FileChanges:
    added_funcs: dict[str, str] = field(default_factory=dict)
    removed_funcs: dict[str, str] = field(default_factory=dict)
    added_routes: set[str] = field(default_factory=set)
    removed_routes: set[str] = field(default_factory=set)
    config_keys: list[str] = field(default_factory=list)


def analyze_diff(diff: str) -> list[DetectedChange]:
    """Return the new functions, endpoint/config changes and breaking changes in a unified diff."""
    files: dict[str, _FileChanges] = {}
    current: _FileChanges | None = None
    current_path = ""
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current_path = line[4:].removeprefix("b/").strip()
            current = files.setdefault(current_path, _FileChanges())
        elif current is not None and _is_change_line(line):
            _record_line(current, current_path, line[0], line[1:])
    return _build_changes(files)


def _is_change_line(line: str) -> bool:
    return line[:1] in ("+", "-") and not line.startswith(("+++", "---"))


def _record_line(changes: _FileChanges, path: str, sign: str, text: str) -> None:
    suffix = PurePosixPath(path).suffix.lower()
    if suffix in _DOC_SUFFIXES or text.strip().startswith(_COMMENT_PREFIXES) or not text.strip():
        return
    func = _FUNC_RE.match(text)
    if func:
        target = changes.added_funcs if sign == "+" else changes.removed_funcs
        target[func.group(1)] = func.group(2).strip()
    route = _DECORATOR_ROUTE_RE.search(text) or _EXPRESS_ROUTE_RE.search(text)
    if route:
        label = f"{route.group(1).upper()} {route.group(2)}"
        (changes.added_routes if sign == "+" else changes.removed_routes).add(label)
    elif sign == "+" and _is_config_file(path):
        key = _CONFIG_KEY_RE.match(text)
        if key:
            changes.config_keys.append(key.group(1))


def _is_config_file(path: str) -> bool:
    name = PurePosixPath(path).name.lower()
    return PurePosixPath(path).suffix.lower() in _CONFIG_SUFFIXES or name.startswith(".env")


def _build_changes(files: dict[str, _FileChanges]) -> list[DetectedChange]:
    result: list[DetectedChange] = []
    for path, fc in files.items():
        for name, params in fc.added_funcs.items():
            if name not in fc.removed_funcs:
                result.append(DetectedChange("function", name, path, f"({params})"))
        for route in sorted(fc.added_routes - fc.removed_routes):
            result.append(DetectedChange("endpoint", route, path, "added"))
        result.extend(DetectedChange("config", key, path, "added") for key in fc.config_keys)
        result.extend(_breaking_changes(path, fc))
    return result


def _breaking_changes(path: str, fc: _FileChanges) -> list[DetectedChange]:
    found: list[DetectedChange] = []
    for name, old_params in fc.removed_funcs.items():
        if name.startswith("_"):
            continue
        new_params = fc.added_funcs.get(name)
        if new_params is None:
            found.append(DetectedChange("breaking", name, path, "function removed or renamed"))
        elif new_params != old_params:
            found.append(DetectedChange("breaking", name, path, f"signature changed ({old_params}) -> ({new_params})"))
    for route in sorted(fc.removed_routes - fc.added_routes):
        found.append(DetectedChange("breaking", route, path, "endpoint removed"))
    return found
