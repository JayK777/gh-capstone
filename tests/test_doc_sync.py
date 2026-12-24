"""Tests for DiffAnalyzer, DocSuggester, PrCommenter and the orchestrator PR-sync path."""

from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.pipeline.diff_analyzer import analyze_diff
from src.pipeline.doc_suggester import suggest_docs
from src.pipeline.orchestrator import PipelineConfig, SDLCOrchestrator
from src.pipeline.pr_commenter import MARKER, post_comment, redact, render_comment

SAMPLE_DIFF = """diff --git a/api/users.py b/api/users.py
--- a/api/users.py
+++ b/api/users.py
@@ -1,3 +1,9 @@
+@router.post("/api/users/validate")
+def validate_user(email: str) -> bool:
+    return "@" in email
-def old_helper(a, b):
-    return a
-def stable(x):
+def stable(x, y):
     pass
diff --git a/.env.example b/.env.example
--- a/.env.example
+++ b/.env.example
+NEW_SETTING=1
+# just a comment
diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
+def not_code():
"""


def _kinds(diff: str) -> set[tuple[str, str]]:
    return {(c.kind, c.name) for c in analyze_diff(diff)}


def test_ac_01_detects_functions_endpoints_config_and_breaking() -> None:
    found = _kinds(SAMPLE_DIFF)
    assert ("function", "validate_user") in found
    assert ("endpoint", "POST /api/users/validate") in found
    assert ("config", "NEW_SETTING") in found
    assert ("breaking", "old_helper") in found
    assert ("breaking", "stable") in found  # signature changed


def test_ac_06_docs_only_comments_only_and_empty_diffs_are_safe() -> None:
    assert analyze_diff("") == []
    docs_only = "--- a/README.md\n+++ b/README.md\n+def x():\n"
    assert analyze_diff(docs_only) == []
    comments = "--- a/a.py\n+++ b/a.py\n+# def hidden():\n+// function nope()\n"
    assert analyze_diff(comments) == []


def test_ac_05_analyze_large_diff_within_five_seconds() -> None:
    body = "".join(f"+def func_{i}(a, b):\n+    return a\n" for i in range(5000))
    start = time.perf_counter()
    changes = analyze_diff("--- a/big.py\n+++ b/big.py\n" + body)
    assert len(changes) == 5000
    assert time.perf_counter() - start < 5


def test_ac_02_each_change_gets_a_suggestion() -> None:
    changes = analyze_diff(SAMPLE_DIFF)
    suggestions = suggest_docs(changes)
    assert len(suggestions) == len(changes)
    targets = {s.target for s in suggestions}
    assert "README.md > Configuration" in targets
    assert "CHANGELOG.md > API changelog" in targets


def test_ac_03_ac_04_comment_has_sections_and_unchecked_boxes() -> None:
    changes = analyze_diff(SAMPLE_DIFF)
    body = render_comment(changes, suggest_docs(changes))
    assert body.startswith(MARKER)
    assert "Detected code changes" in body and "Suggested documentation updates" in body
    assert "- [ ] " in body and "docs/api" in body


def test_comment_when_no_changes() -> None:
    assert "No code changes" in render_comment([], [])


def test_ac_07_redact_masks_tokens_and_env_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIRA_API_TOKEN", "super-secret-value-123")
    text = "key ghp_abcdefghijklmnopqrstuvwxyz0123 and super-secret-value-123"
    cleaned = redact(text)
    assert "ghp_" not in cleaned and "super-secret" not in cleaned


def test_post_comment_updates_existing_instead_of_duplicating() -> None:
    client = MagicMock()
    client.list_issue_comments.return_value = [{"id": 5, "body": f"{MARKER} old"}]
    assert post_comment(client, 1, f"{MARKER} new") == "updated"
    client.update_issue_comment.assert_called_once()
    client.create_issue_comment.assert_not_called()


def test_post_comment_creates_when_missing() -> None:
    client = MagicMock()
    client.list_issue_comments.return_value = [{"id": 1, "body": "unrelated"}]
    assert post_comment(client, 1, f"{MARKER} new") == "created"
    client.create_issue_comment.assert_called_once()


def test_orchestrator_diff_file_dry_run(tmp_path: Path) -> None:
    diff = tmp_path / "pr.diff"
    diff.write_text(SAMPLE_DIFF, encoding="utf-8")
    orch = SDLCOrchestrator(PipelineConfig(jira_story_id="X-1", repo_root=tmp_path, dry_run=True))
    output = orch.sync_pr_docs(diff_file=diff)
    assert "Documentation Sync" in output and "validate_user" in output


def test_orchestrator_requires_pr_or_diff(tmp_path: Path) -> None:
    orch = SDLCOrchestrator(PipelineConfig(jira_story_id="X-1", repo_root=tmp_path, dry_run=True))
    with pytest.raises(ValueError):
        orch.sync_pr_docs()
