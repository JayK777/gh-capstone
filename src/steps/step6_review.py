"""Step 6 — Code Review: run automated checks across all 7 SDLC review areas."""

from __future__ import annotations

import logging
import re
from pathlib import Path

__all__ = ["run"]

log = logging.getLogger(__name__)

# Security
_SECRET_RE = re.compile(
    r'(?i)(password|passwd|secret|api_key|apikey|token|private_key)\s*=\s*["\'][^"\']{6,}["\']'
)
# Security / Error Handling
_BARE_EXCEPT_RE = re.compile(r'^\s*except\s*:\s*$', re.MULTILINE)
_EVAL_RE = re.compile(r'\beval\s*\(')
# Error Handling
_BROAD_EXCEPT_RE = re.compile(r'^\s*except\s+Exception\s*:\s*$', re.MULTILINE)
_SILENT_EXCEPT_RE = re.compile(r'except[^:]+:\s*\n\s*pass\b', re.MULTILINE)
# Code Clarity
_MAX_FUNC_LINES = 50
_FUNC_DEF_RE = re.compile(r'^( *)def \w+\(', re.MULTILINE)
# DRY
_MIN_DUP_LINES = 6  # flag copy-paste blocks of ≥ this many identical lines
# Dependency Safety
_UNPINNED_RE = re.compile(r'^[A-Za-z0-9_\-]+\s*$', re.MULTILINE)


def run(src_root: Path, docs_root: Path) -> list[str]:
    """
    Scan src_root across all 7 review areas defined in the SDLC process.
    Returns list of finding strings; also logs each at WARNING level.
    """
    findings: list[str] = []

    py_files = sorted(src_root.rglob("*.py"))
    all_texts: dict[Path, str] = {f: f.read_text(encoding="utf-8") for f in py_files}

    for py_file, text in all_texts.items():
        rel = py_file.relative_to(src_root.parent)
        lines = text.splitlines()

        for i, line in enumerate(lines, 1):
            # ── Security: hardcoded secrets ──────────────────────────────────
            if _SECRET_RE.search(line):
                _add(findings, f"[CRITICAL] {rel}:{i} — possible hardcoded secret")

            # ── Security: eval() ─────────────────────────────────────────────
            if _EVAL_RE.search(line):
                _add(findings, f"[HIGH] {rel}:{i} — eval() call detected")

        # ── Error Handling: bare except ──────────────────────────────────────
        if _BARE_EXCEPT_RE.search(text):
            _add(findings, f"[HIGH] {rel} — bare except: clause found")

        # ── Error Handling: broad Exception swallowed silently ───────────────
        if _SILENT_EXCEPT_RE.search(text):
            _add(findings, f"[MEDIUM] {rel} — silent except (pass after broad except)")

        # ── Code Clarity: overly long functions ──────────────────────────────
        for match in _FUNC_DEF_RE.finditer(text):
            indent = len(match.group(1))
            start = text[:match.start()].count("\n") + 1
            end = _find_func_end(lines, start, indent)
            length = end - start
            if length > _MAX_FUNC_LINES:
                _add(findings,
                     f"[LOW] {rel}:{start} — function exceeds {_MAX_FUNC_LINES} lines ({length} lines); consider splitting")

    # ── DRY: detect identical line blocks across files ───────────────────────
    _check_dup_blocks(all_texts, findings, src_root)

    # ── Dependency Safety: unpinned packages in requirements.txt ─────────────
    req_file = src_root.parent / "requirements.txt"
    if req_file.exists():
        for i, line in enumerate(req_file.read_text().splitlines(), 1):
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and _UNPINNED_RE.match(stripped):
                _add(findings,
                     f"[LOW] requirements.txt:{i} — '{stripped}' has no version pin; add >=X.Y.Z")

    # ── Test Coverage: warn if test files are missing ────────────────────────
    tests_root = src_root.parent / "tests"
    if tests_root.exists():
        src_modules = {f.stem for f in py_files if not f.name.startswith("_")}
        tested = {f.stem.replace("test_", "") for f in tests_root.rglob("test_*.py")}
        for mod in sorted(src_modules - tested):
            _add(findings, f"[LOW] No test file found for module '{mod}'")

    if findings:
        log.warning("Code review: %d finding(s) detected.", len(findings))
    else:
        log.info("Code review: no issues found. ✅")

    return findings


def _add(findings: list[str], msg: str) -> None:
    findings.append(msg)
    log.warning(msg)


def _find_func_end(lines: list[str], start: int, indent: int) -> int:
    """Return the last line number of a function starting at `start`."""
    for i in range(start, len(lines)):
        line = lines[i]
        if i > start and line.strip() and not line.startswith(" " * (indent + 1)) and not line.strip().startswith("#"):
            return i
    return len(lines)


def _check_dup_blocks(
    all_texts: dict[Path, str], findings: list[str], src_root: Path
) -> None:
    """Flag line blocks of _MIN_DUP_LINES+ that appear identically in multiple files."""
    seen: dict[str, Path] = {}
    for path, text in all_texts.items():
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        for i in range(len(lines) - _MIN_DUP_LINES):
            block = "\n".join(lines[i:i + _MIN_DUP_LINES])
            if block in seen and seen[block] != path:
                rel = path.relative_to(src_root.parent)
                orig = seen[block].relative_to(src_root.parent)
                _add(findings,
                     f"[LOW] {rel}:{i+1} — {_MIN_DUP_LINES}-line block duplicated from {orig} (DRY violation)")
                break
            seen[block] = path
