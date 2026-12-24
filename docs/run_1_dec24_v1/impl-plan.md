# Implementation Plan

## Summary
Total tasks: 12 | Total story points: 40

## Task List
| ID | Title | Depends On | Points | Blocked? |
|----|-------|-----------|--------|----------|
| TASK-001 | Project scaffolding, config and models | — | 2 | No |
| TASK-002 | Client protocols and async GitHub client | TASK-001 | 3 | No |
| TASK-003 | Diff parser | TASK-001 | 3 | No |
| TASK-004 | Change detector | TASK-003 | 5 | No |
| TASK-005 | LLM client and batched/chunked suggestion generator | TASK-001, TASK-004 | 5 | No |
| TASK-006 | Fallback template suggestions | TASK-004 | 2 | No |
| TASK-007 | Comment formatter with checkboxes | TASK-005, TASK-006 | 3 | No |
| TASK-008 | Webhook handler (HMAC, idempotency, bot-loop guard) | TASK-001 | 3 | No |
| TASK-009 | Approval applier (per-PR lock, SHA re-read, path allowlist) | TASK-002, TASK-007 | 5 | No |
| TASK-010 | Pipeline orchestration with 5 s deadline and retry | TASK-002, TASK-005, TASK-007, TASK-008, TASK-009 | 5 | No |
| TASK-011 | Observability (structured logging, metrics) | TASK-010 | 2 | No |
| TASK-012 | Test suite and packaging (Dockerfile) | TASK-010, TASK-011 | 2 | No |

## Task Details

### TASK-001 — Project scaffolding, config and models
**Description**: Create package layout, env-based settings, and dataclasses for `PullRequest`, `DetectedChange`, `Suggestion`.
**Files to create/modify**: `src/pipeline/__init__.py`, `src/pipeline/config.py`, `src/pipeline/models.py`, `requirements.txt`
**Acceptance**: Settings load only from environment variables; models are typed; NFR-05.

### TASK-002 — Client protocols and async GitHub client
**Description**: Define `GitHubClient` and `LLMClient` protocols; implement the GitHub client with `httpx.AsyncClient`, 3 s timeout.
**Files to create/modify**: `src/pipeline/clients.py`, `src/pipeline/github_client.py`
**Acceptance**: Fetches diffs, posts and updates comments, commits files; timeouts enforced; NFR-01.

### TASK-003 — Diff parser
**Description**: Parse unified diffs into per-file added/removed hunks; handle empty and docs-only diffs.
**Files to create/modify**: `src/steps/diff_parser.py`
**Acceptance**: Linear-time parsing; no error on empty input; NFR-02, NFR-03.

### TASK-004 — Change detector
**Description**: Detect new functions/methods, HTTP endpoints, config parameters and breaking changes; ignore comment-only changes.
**Files to create/modify**: `src/steps/change_detector.py`
**Acceptance**: AC-01 to AC-04 and AC-08 pass on fixtures.

### TASK-005 — LLM client and batched/chunked suggestion generator
**Description**: Generate doc blocks, README sections and API changelog entries in one batched call, chunked by token budget for large diffs.
**Files to create/modify**: `src/pipeline/llm_client.py`, `src/steps/suggestion_generator.py`
**Acceptance**: Single batched call per PR for normal diffs; NFR-04; FR-02 to FR-04.

### TASK-006 — Fallback template suggestions
**Description**: Deterministic suggestions when the LLM is unavailable, flagged as degraded.
**Files to create/modify**: `src/steps/fallback_suggestions.py`
**Acceptance**: Output produced with the LLM client failing.

### TASK-007 — Comment formatter with checkboxes
**Description**: Render the PR comment with changes, suggestions as checkboxes, previews and the generated-docs link.
**Files to create/modify**: `src/steps/comment_formatter.py`
**Acceptance**: AC-05; checkbox state is parseable.

### TASK-008 — Webhook handler
**Description**: Verify HMAC signature, validate payload, dedupe on delivery id, ignore bot events.
**Files to create/modify**: `src/pipeline/webhook.py`
**Acceptance**: Invalid signature rejected; duplicates ignored; no secrets logged.

### TASK-009 — Approval applier
**Description**: On a ticked checkbox, commit the approved doc to the PR branch with a per-PR lock, a SHA re-read and a path allowlist; never merge.
**Files to create/modify**: `src/steps/approval_applier.py`
**Acceptance**: AC-06; concurrent edits do not conflict; non-allowlisted paths rejected.

### TASK-010 — Pipeline orchestration
**Description**: Wire the flow under a 5 s `asyncio.timeout` with at most one bounded retry; degrade gracefully.
**Files to create/modify**: `src/pipeline/orchestrator.py`
**Acceptance**: AC-07; end-to-end run on a fixture PR.

### TASK-011 — Observability
**Description**: Structured logging with PR id and duration, latency metric, failure counters.
**Files to create/modify**: `src/pipeline/observability.py`
**Acceptance**: No tokens or code bodies in logs.

### TASK-012 — Test suite and packaging
**Description**: Unit tests for each module using fake clients, coverage report, and a Dockerfile.
**Files to create/modify**: `tests/`, `Dockerfile`
**Acceptance**: `pytest --cov` passes; AC-01 to AC-08 covered.
