# Design Review — 2026-12-24

## Reviewer: GitHub Copilot Agent

## Summary
The architecture covers FR-01 to FR-06 and keeps the new logic (diff analysis, suggestions) as pure, testable functions. The main risks are in the **existing** clients the design reuses: timeouts and retries do not yet meet the NFRs. Two items must change before implementation.

## Findings
| # | Severity | Component | Finding (CARS) | Recommendation |
|---|----------|-----------|----------------|----------------|
| 1 | HIGH | `github_client`, `jira_client` | **A:** HTTP timeouts are 30 s (verified in `github_client.py`, `jira_client.py`). **R:** violates NFR-01 (calls under 3 s). **S:** | Make the timeout configurable, default 3 s for the diff/comment path. |
| 2 | HIGH | `github_client` | **A:** No retry/back-off on transient errors. **R:** a single 5xx fails the run (resilience). **S:** | Add up to 3 retries with exponential back-off on 5xx/timeouts. |
| 3 | MEDIUM | `PrCommenter` | **A:** Re-runs could post duplicate comments. **R:** violates "one comment per PR" (FR-03). **S:** | Tag the comment with a hidden marker and update it if present. |
| 4 | MEDIUM | `DiffAnalyzer` | **A:** Regex detection can miss non-Python languages and unusual endpoint styles. **R:** false negatives. **S:** | Document supported patterns (Python functions, decorator/route endpoints, `.env`/config keys); list as a known limitation. |
| 5 | MEDIUM | Pipeline | **A:** Skill/prompt require async-capable I/O, but clients are synchronous. **R:** constraint mismatch. **S:** | Accept sync I/O for this build (single PR, sequential calls); record as a deviation. |
| 6 | MEDIUM | `PrCommenter` | **A:** Secret redaction is only a pattern match. **R:** may miss unusual tokens (NFR-05). **S:** | Redact known token prefixes plus any value equal to a loaded env secret; test both. |
| 7 | LOW | `DiffAnalyzer` | **A:** Large diffs (> 10K LOC) may exceed 5 s with naive loops. **R:** NFR-01/02. **S:** | Single pass over the diff; add a timing test. |
| 8 | LOW | Observability | **A:** No metrics, only INFO logs. **R:** acceptable for a CLI/CI tool. **S:** | Log counts of detected changes and elapsed time. |

## Requirement Coverage
| Requirement | Covered by | Status |
|-------------|------------|--------|
| FR-01 | DiffAnalyzer | Covered |
| FR-02 | DocSuggester | Covered |
| FR-03 | PrCommenter (finding 3) | Covered with fix |
| FR-04 | PrCommenter checkboxes | Partial (auto-commit deferred, agreed) |
| FR-05, FR-06 | Orchestrator, step 8 | Covered |
| NFR-01 | Timeouts, single pass | Needs findings 1, 7 |
| NFR-03 | Edge-case handling in DiffAnalyzer | Covered; needs tests |
| NFR-04 | One analysis per PR | Covered |
| NFR-05 | Redaction, env-only secrets | Covered with finding 6 |

## Agreed Design Decisions
- Pure-function analysis; no LLM at runtime.
- One updatable bot comment per PR.
- Sync I/O accepted for this build (finding 5).
- Auto-commit of approved docs (FC-4) is a documented known limitation.

## Required Changes to architecture.md
- [x] Timeouts of 3 s stated in technology choices (finding 1).
- [x] Add retry/back-off to the client description (finding 2).
- [x] Add the hidden-marker update behaviour to `PrCommenter` (finding 3).
- [x] Note the sync-I/O deviation from the async constraint (finding 5).


## Verification Report

**Timestamp**: 2026-12-24T05:30:26.484552+00:00
**Status**: ✅ PASSED

| Total | Passed | Failed | Skipped | Coverage |
|-------|--------|--------|---------|----------|
| 59 | 59 | 0 | 0 | 86% |

### Test Output (last 3000 chars)
```
est_steps.py::test_step6_detects_bare_except PASSED               [ 76%]
tests/test_steps.py::test_step7_run_no_tests PASSED                      [ 77%]
tests/test_steps.py::test_step7_append_report PASSED                     [ 79%]
tests/test_steps.py::test_step8_make_branch_name PASSED                  [ 81%]
tests/test_steps.py::test_step8_build_pr_body PASSED                     [ 83%]
tests/test_utils.py::test_request_retries_5xx_then_succeeds PASSED       [ 84%]
tests/test_utils.py::test_request_does_not_retry_4xx PASSED              [ 86%]
tests/test_utils.py::test_request_raises_after_exhausting_5xx_retries PASSED [ 88%]
tests/test_utils.py::test_post_is_never_retried PASSED                   [ 89%]
tests/test_utils.py::test_request_retries_timeouts PASSED                [ 91%]
tests/test_utils.py::test_get_env_returns_value PASSED                   [ 93%]
tests/test_utils.py::test_get_env_raises_on_missing PASSED               [ 94%]
tests/test_utils.py::test_ensure_dir_creates_nested PASSED               [ 96%]
tests/test_utils.py::test_write_and_read_doc PASSED                      [ 98%]
tests/test_utils.py::test_read_doc_raises_on_missing PASSED              [100%]Running teardown with pytest sessionfinish...


=============================== tests coverage ================================
_______________ coverage: platform win32, python 3.14.6-final-0 _______________

Name                                Stmts   Miss  Cover   Missing
-----------------------------------------------------------------
src\__init__.py                         2      0   100%
src\pipeline\__init__.py                1      0   100%
src\pipeline\diff_analyzer.py          81      2    98%   102, 109
src\pipeline\doc_generator.py         104     19    82%   40, 61-71, 96-98, 116-122
src\pipeline\doc_suggester.py          26      0   100%
src\pipeline\github_client.py          80     27    66%   44-47, 51-61, 67-89, 162
src\pipeline\jira_client.py            93      2    98%   131-132
src\pipeline\orchestrator.py          125     21    83%   113, 122-123, 138-142, 184-213
src\pipeline\pr_commenter.py           44      0   100%
src\pipeline\utils.py                  51      2    96%   53, 60
src\steps\__init__.py                   1      0   100%
src\steps\step1_requirements.py        38      3    92%   37, 42, 49
src\steps\step2_architecture.py         6      0   100%
src\steps\step3_design_review.py        6      0   100%
src\steps\step4_impl_plan.py            6      0   100%
src\steps\step5_implementation.py       7      0   100%
src\steps\step6_review.py              76     16    79%   49, 53, 61, 70, 79-82, 111, 123-130
src\steps\step7_verify.py              42     17    60%   41-49, 83-101
src\steps\step8_pr.py                  30      7    77%   26-34, 45
-----------------------------------------------------------------
TOTAL                                 819    116    86%
============================= 59 passed in 0.48s ==============================

```
