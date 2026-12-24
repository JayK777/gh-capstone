# Requirements — Auto-Sync Documentation When Code Changes

> JIRA: EPMCDMETST-54263 | Status: In Progress | Date: 2026-12-22

## User Story
**EPMCDMETST-54263** (verbatim):

As a **Developer/Tech Lead**, I want **documentation to automatically sync when code changes are committed**, so that **documentation stays fresh and reduces manual update burden**.

*Background:* The repository maintains README.md files, API endpoint documentation, function/class reference docs and configuration examples. When code changes (new functions, API endpoints, config options), developers manually update docs in a separate commit, causing stale documentation and knowledge gaps.

Story acceptance criteria: FC-1..FC-4 (functional), NF-1..NF-4 (non-functional). Out of scope: syncing to external wikis, auto-merging documentation PRs, non-English docs, syncing code comments into docs.

## Clarifications Answered
| Question | Answer |
|----------|--------|
| Primary end-user persona | Developer / Tech Lead |
| Existing systems to integrate with | GitHub (PRs, diffs, PR comments) and GitHub Copilot API |
| Response-time SLA | Analysis within 5 seconds; API calls time out under 3 seconds |
| Regulatory / compliance constraints | None; no secrets or credentials in generated docs, logs or PR comments |
| Successful acceptance test | A new function in a PR produces a PR comment with detected changes and suggested docs; a developer approves via checkbox and the docs merge into the PR branch |
| Build scope | Middle option: keep the 8-step pipeline, add a PR-diff analyser and PR comment (FC-1 to FC-3, checkboxes shown); auto-commit of approved docs (FC-4) deferred |

## Functional Requirements
- FR-01 (FC-1): When a PR is created, the system shall scan the PR diff and identify new functions/methods, API endpoint changes (GET, POST, PUT, PATCH, DELETE), configuration parameter additions, and breaking changes.
- FR-02 (FC-2): For each identified change, the system shall generate a suggested doc block for each new function, the README sections to update, and an API changelog entry.
- FR-03 (FC-3): The system shall post one comment on the PR listing the detected changes, the suggested documentation updates, and links to the generated doc files.
- FR-04 (FC-4, partial): The PR comment shall contain one checkbox per suggested doc update. Automatically committing approved updates to the PR branch is a **known limitation** for this build (deferred).
- FR-05: The system shall fetch the JIRA story by key and record it in the SDLC artefacts (JIRA via MCP in chat, REST in CLI/CI).
- FR-06: The system shall produce the eight SDLC artefacts and open a GitHub PR with Summary, Changes Made, Test Evidence, Known Limitations and Reviewer Checklist.

## Non-Functional Requirements
- NFR-01: Performance — Analysis of a PR shall complete within 5 seconds; each external API call shall time out within 3 seconds.
- NFR-02: Scalability — The system shall work on repositories up to 10,000 lines of code.
- NFR-03: Robustness — The system shall complete without error when the PR has only docs changes, the repo has no existing docs, or the changes are comments-only.
- NFR-04: Cost — GitHub Copilot API usage shall be batched into one analysis request per PR, not one per file.
- NFR-05: Security — No credentials shall appear in generated docs, logs, PR comments or committed files; credentials come only from environment variables or MCP input prompts.
- NFR-06: Observability — The pipeline shall log the start and end of each step at INFO level.

## Acceptance Criteria
- AC-01 (FR-01): Given a PR adds a function and a `POST /api/users/validate` endpoint, When the PR is created, Then both are listed as detected changes.
- AC-02 (FR-02): Given a detected new function, When suggestions are generated, Then a doc block, a README section to update and an API changelog entry are produced.
- AC-03 (FR-03): Given detected changes and suggestions, When analysis completes, Then exactly one comment is posted on the PR containing changes, suggestions and doc file links.
- AC-04 (FR-04): Given the PR comment has suggestion checkboxes, When a developer views it, Then each suggested doc update has an unchecked checkbox (auto-commit of ticked items is out of scope for this build).
- AC-05 (NFR-01): Given a PR of up to 10,000 LOC, When analysis runs, Then it completes within 5 seconds and no API call exceeds 3 seconds.
- AC-06 (NFR-03): Given a docs-only PR, a repo with no docs, or a comments-only change, When analysis runs, Then it completes without error and reports no code changes or creates the docs.
- AC-07 (NFR-05): Given any run, When logs, docs and PR comments are inspected, Then no token or password appears.
- AC-08 (FR-06): Given the pipeline finishes, When the PR is opened, Then its description contains all five required sections.

## Out of Scope
- Syncing docs to external wikis (Confluence, Notion)
- Auto-merging documentation PRs
- Supporting non-English documentation
- Syncing code comments into documentation
