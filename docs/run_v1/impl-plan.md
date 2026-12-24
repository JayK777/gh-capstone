# Implementation Plan

> Run: run_v1 | Story: EPMCDMETST-54263 | Inputs: [architecture.md](architecture.md), [design-review.md](design-review.md)

## Summary
Total tasks: 9 | Total story points: 24

## Task List
| ID | Title | Depends On | Points | Blocked? |
|----|-------|-----------|--------|----------|
| TASK-001 | Shared HTTP helper: 3 s timeout + retry/back-off (finding 1, 2) | — | 3 | No | [x]
| TASK-002 | Use helper in `GitHubClient`; add PR diff + comment methods | TASK-001 | 3 | Blocked by 001 | [x]
| TASK-003 | Use helper in `JiraClient` | TASK-001 | 1 | Blocked by 001 | [x]
| TASK-004 | `DiffAnalyzer` (FR-01, NFR-03, finding 7) | — | 5 | No | [x]
| TASK-005 | `DocSuggester` (FR-02) | TASK-004 | 3 | Blocked by 004 | [x]
| TASK-006 | `PrCommenter`: render, redact, upsert comment (FR-03, FR-04 partial, findings 3, 6) | TASK-002, TASK-005 | 3 | Blocked by 002, 005 | [x]
| TASK-007 | CLI `--pr <number>` wiring in `run_pipeline.py` | TASK-006 | 2 | Blocked by 006 | [x]
| TASK-008 | GitHub Action job on `pull_request` | TASK-007 | 2 | Blocked by 007 | [x]
| TASK-009 | Tests, coverage ≥ 80%, README update | TASK-001..007 | 2 | Blocked by all | [x]

## Task Details

### TASK-001 — Shared HTTP helper
**Description**: Add `request_with_retry()` to `src/pipeline/utils.py`: `httpx` call, default timeout 3 s, up to 3 attempts, exponential back-off on timeouts and 5xx; no retry on 4xx.
**Files**: `src/pipeline/utils.py`, `.github/instructions/implementation.instructions.md` (timeout rule updated to 3 s).
**Acceptance**: 5xx retried then raised; 4xx raised at once; timeout is 3 s.

### TASK-002 — GitHubClient
**Description**: Route `_get/_post/_put` through the helper. Add `get_pull_request_diff`, `list_issue_comments`, `create_issue_comment`, `update_issue_comment`.
**Files**: `src/pipeline/github_client.py`.
**Acceptance**: diff fetched with `Accept: application/vnd.github.diff`; existing tests still pass.

### TASK-003 — JiraClient
**Description**: Use the helper for `get_story`.
**Files**: `src/pipeline/jira_client.py`.
**Acceptance**: 3 s timeout, retry on 5xx.

### TASK-004 — DiffAnalyzer
**Description**: Single-pass unified-diff parser returning `DetectedChange(kind, name, file, detail)` for new functions/methods, endpoint changes (route decorators, HTTP verb lines), config keys and breaking changes (removed/renamed public functions, removed params). Handles empty diff, docs-only diff and comment-only changes.
**Files**: `src/pipeline/diff_analyzer.py`.
**Acceptance**: AC-01, AC-06; 10K-line diff analysed in under 5 s.

### TASK-005 — DocSuggester
**Description**: For each change produce a doc block, README section hint and one API changelog entry.
**Files**: `src/pipeline/doc_suggester.py`.
**Acceptance**: AC-02.

### TASK-006 — PrCommenter
**Description**: Render the Markdown comment (changes, suggestions, links to `docs/api`, unchecked checkboxes), prefix with hidden marker `<!-- doc-sync-bot -->`, redact tokens (known prefixes + loaded env secrets), create or update the single comment.
**Files**: `src/pipeline/pr_commenter.py`.
**Acceptance**: AC-03, AC-04, AC-07; second run updates, not duplicates.

### TASK-007 — CLI wiring
**Description**: `python run_pipeline.py --story KEY --pr N` fetches the diff, analyses, suggests and comments; `--dry-run` prints the comment.
**Files**: `run_pipeline.py`, `src/pipeline/orchestrator.py`.
**Acceptance**: dry-run prints comment without network calls to GitHub write endpoints.

### TASK-008 — GitHub Action
**Description**: Job triggered on `pull_request` with `contents: read`, `pull-requests: write`.
**Files**: `.github/workflows/sdlc-pipeline.yml`.
**Acceptance**: job calls the CLI with the PR number.

### TASK-009 — Tests and docs
**Description**: Unit tests for each new module and the retry helper; coverage ≥ 80%; README usage.
**Files**: `tests/test_diff_analyzer.py`, `tests/test_doc_suggester.py`, `tests/test_pr_commenter.py`, `tests/test_utils.py`, `README.md`.
**Acceptance**: all green, coverage ≥ 80%.

## Known Limitations (carried forward)
- FC-4 auto-commit of approved docs is deferred.
- Detection covers Python-style functions, route decorators/HTTP verbs and `KEY=value`/config keys only.
- Synchronous I/O (documented deviation).

