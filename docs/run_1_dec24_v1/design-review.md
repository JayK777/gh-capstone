# Design Review — 2026-12-24

## Reviewer: GitHub Copilot Agent

## Summary
The architecture covers every functional requirement and most non-functional ones. The main gaps are observability, retry/back-off with the 5 s budget, concurrency safety for checkbox commits, and the unspecified "link to auto-generated doc files" (FR-05). No CRITICAL issues. Two HIGH items must be fixed before implementation.

## Findings
| # | Severity | Component | Finding | Recommendation |
|---|----------|-----------|---------|----------------|
| 1 | HIGH | Suggestion Generator / Diff Fetcher | The 3 s per-call timeout and 5 s total budget conflict with any retry: one retry of a timed-out call can exceed 5 s (NFR-01). | Add an overall 5 s deadline (`asyncio.timeout`); allow at most one retry with short back-off only while budget remains; otherwise post a partial/degraded comment. |
| 2 | HIGH | Approval Applier | Concurrent checkbox edits can produce racing commits to the same PR branch and stale-SHA conflicts (shared mutable state). | Serialise commits per PR (per-PR lock or queue); re-read the branch head SHA before each commit; handle 409 conflicts. |
| 3 | MEDIUM | Comment Formatter | The "link to auto-generated doc files" (FR-05) has no defined target; files are only created after approval. | Define the target as the docs paths in the PR branch, or a preview in the comment body. |
| 4 | MEDIUM | All | No logs, metrics or traces defined. | Add structured logging with PR id and duration, a latency metric against the 5 s SLA, and failure counters; never log tokens or code bodies. |
| 5 | MEDIUM | Webhook Handler | Duplicate webhook deliveries and the service's own comment edits could cause loops or double comments. | Idempotency key (delivery id) and update the existing bot comment rather than posting a new one; ignore events from the bot. |
| 6 | MEDIUM | Suggestion Generator | A very large diff (10K LOC) may exceed the model's context limit in a single batched call. | Chunk by token budget into a few batched calls (not per-file); truncate with a note in the comment. |
| 7 | MEDIUM | Resilience | No circuit-breaker or fallback if the Copilot API is down. | Fall back to deterministic template suggestions from the Change Detector and report the degraded mode. |
| 8 | LOW | Deployment | A single container instance is a single point of failure. | Run at least 2 replicas; stateless design already allows it. |
| 9 | LOW | Security | Commit path restriction is stated but the allowlist is not. | Define the allowed doc paths (`README.md`, `docs/**`, `CHANGELOG.md`) in configuration. |
| 10 | LOW | Testability | Components are separable, but the external clients are not named as injectable interfaces. | Define `GitHubClient` and `LLMClient` protocols and inject them to allow fake-based unit tests. |

## Agreed Design Decisions
- Event-driven webhook service with a stateless container.
- Rule-based change detection; the LLM only generates text.
- One batched LLM call per PR (chunked only if needed).
- Checkbox approvals commit to the PR branch; the service never merges.
- Credentials from environment variables only; webhook HMAC verification.
- Async `httpx` with a 3 s per-call timeout.

## Required Changes to architecture.md
- [ ] Add an overall 5 s deadline and a retry policy bounded by it (Finding 1).
- [ ] Add per-PR commit serialisation and SHA re-read (Finding 2).
- [ ] Define the target of the generated-docs link (Finding 3).
- [ ] Add an Observability section (Finding 4).
- [ ] Add idempotency and bot-loop protection to the Webhook Handler (Finding 5).
- [ ] Add diff chunking for large PRs (Finding 6).
- [ ] Add a fallback mode when the Copilot API fails (Finding 7).
- [ ] Optional: replicas, path allowlist, injectable client interfaces (Findings 8-10).

## Verification Report

- **Test run timestamp:** 2026-12-24 17:15 (+05:30)
- **Command:** `pytest tests/ -v --cov=src --cov-report=term-missing`
- **Results:** 37 total / 37 passed / 0 failed / 0 skipped
- **Coverage:** 89% (527 statements, 58 missed)
- **Failing tests:** none
- **Acceptance criteria mapping:** `test_ac_01` to `test_ac_08` in `tests/test_acceptance.py` cover AC-01 to AC-08 (AC-07 has two tests: 10K-LOC timing and 3 s client timeouts; AC-06 reuses the checkbox-approval scenario from `tests/test_doc_sync.py`).
- **Not covered:** `src/pipeline/server.py` (0%, thin stdlib HTTP wrapper); a few error branches in `handler.py`, `orchestrator.py` and `suggestion_generator.py`.
- **Notes:** all external calls (GitHub, Copilot) are mocked with fakes or `httpx.MockTransport`; no live-API integration test was run. AC-07 timing is measured with fake clients, so it excludes real network latency.
- **Fixed since code review:** blocking issues 1-3 and medium issues 4-6 (see Step 6 review) were fixed and re-tested.
