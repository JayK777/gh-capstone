# Architecture — Auto-Sync Documentation When Code Changes

Source: [requirements.md](./requirements.md) (JIRA EPMCDMETST-54263)

## 1. Component Diagram

```mermaid
graph TD
    subgraph GH["GitHub (trust boundary: GITHUB_TOKEN)"]
        PR[Pull Request Event]
        API[GitHub REST API]
    end
    subgraph SVC["Doc-Sync Service (container)"]
        WH[Webhook Handler]
        DF[Diff Fetcher]
        CD[Change Detector]
        SG[Suggestion Generator]
        CF[Comment Formatter]
        AP[Approval Applier]
    end
    subgraph AI["GitHub Copilot API (trust boundary: COPILOT_TOKEN)"]
        LLM[Copilot Model API]
    end
    PR --> WH
    WH --> DF
    DF --> API
    DF --> CD
    CD --> SG
    SG --> LLM
    SG --> CF
    CF --> API
    API -- checkbox edit event --> AP
    AP --> API
```

| Component | Description |
|-----------|-------------|
| Webhook Handler | Validates the webhook signature and payload, then triggers analysis for PR opened/synchronize events and for checkbox edit events. |
| Diff Fetcher | Fetches the PR diff via the GitHub API with a 3 s timeout; handles docs-only and empty diffs. |
| Change Detector | Parses diffs to find new functions/methods, HTTP endpoint changes, new config parameters and breaking changes; ignores comment-only changes. |
| Suggestion Generator | Builds one batched prompt per PR for the Copilot API and produces doc blocks, README section suggestions and API changelog entries. |
| Comment Formatter | Renders the PR comment: detected changes, suggestions with checkboxes, and links to generated doc files. |
| Approval Applier | When a checkbox is ticked, commits the approved doc update to the PR branch. Never merges the PR itself. |
| GitHub REST API | External system: source of diffs, target for comments and commits. |
| Copilot Model API | External system: generates the suggested documentation text. |

## 2. Technology Choices

| Choice | Justification | NFR |
|--------|---------------|-----|
| Python 3.11 + `asyncio` | Concurrent, non-blocking external calls keep total analysis under 5 s. | NFR-01 |
| `httpx.AsyncClient` with `timeout=3.0` | Enforces the per-call 3 s limit; async-capable. | NFR-01 |
| stdlib `re` / `difflib` for detection | No dependencies; linear-time diff parsing scales to large repos. | NFR-02 |
| One batched Copilot call per PR | Limits API cost versus per-file calls. | NFR-04 |
| Defensive empty/docs-only handling in the detector | Returns an empty result instead of raising. | NFR-03 |
| Env-var credentials via `python-dotenv` | No secrets in code or logs. | NFR-05 |
| `pytest` + `pytest-cov` | Standard test tooling. | NFR-01..NFR-05 |

## 3. Data Flow

```mermaid
sequenceDiagram
    participant Dev as Developer
    participant GH as GitHub
    participant WH as Webhook Handler
    participant DF as Diff Fetcher
    participant CD as Change Detector
    participant SG as Suggestion Generator
    participant AI as Copilot API
    participant AP as Approval Applier
    Dev->>GH: Open PR
    GH->>WH: pull_request webhook (HMAC signed)
    WH->>WH: Verify signature, validate payload
    WH->>DF: analyse(pr)
    DF->>GH: GET diff (timeout 3s, token)
    GH-->>DF: diff
    DF->>CD: diff
    CD-->>SG: detected changes
    SG->>AI: single batched prompt (timeout 3s)
    AI-->>SG: suggestions
    SG->>GH: POST PR comment with checkboxes
    Dev->>GH: Tick checkbox
    GH->>AP: issue_comment edited webhook
    AP->>GH: Commit approved docs to PR branch
```

## 4. Key Design Decisions

| Decision | Rationale | Alternatives rejected |
|----------|-----------|-----------------------|
| Event-driven webhook service | Triggers on PR creation (FR-01) with low latency. | Polling (slow, wasteful); GitHub Action only (harder to meet the 5 s target and to handle checkbox events). |
| Single batched LLM call | Cost control (NFR-04) and time budget (NFR-01). | Per-file calls (cost, latency). |
| Rule-based detection, LLM only for text generation | Deterministic, fast and testable detection (FR-01, NFR-02). | LLM-only detection (non-deterministic, costly). |
| Checkbox in PR comment drives commits | Directly satisfies FR-06. | Separate docs PR (auto-merge is out of scope). |
| Commit to the PR branch only; never merge | Respects the out-of-scope item "auto-merging documentation PRs". | Auto-merge. |
| Fail-soft on empty input | Satisfies NFR-03. | Raising errors. |

## 5. Security Boundaries

```mermaid
graph TD
    subgraph B1["Boundary 1: Public Internet to Service (auth: webhook HMAC secret)"]
        WH[Webhook Handler]
    end
    subgraph B2["Boundary 2: Service to GitHub API (authN: GITHUB_TOKEN; authZ: pull-requests write, contents write)"]
        DF[Diff Fetcher]
        AP[Approval Applier]
    end
    subgraph B3["Boundary 3: Service to Copilot API (authN: COPILOT_TOKEN)"]
        SG[Suggestion Generator]
    end
    WH --> DF --> SG
    WH --> AP
```

- **Inbound authentication:** the webhook signature (HMAC SHA-256) is verified before any processing.
- **Outbound authentication:** tokens are read from environment variables only, with least-privilege scopes.
- **Authorisation:** only a user with write access to the PR can trigger an approval commit; the applier checks the commenter's permission.
- **Input validation:** payload schema, diff size and file paths are validated; commits are restricted to documentation paths.
- **Logging:** no tokens or code bodies are logged (NFR-05).

## 5a. Design Review Updates (from design-review.md)

- **Deadline and retry (NFR-01):** the whole analysis runs under an overall 5 s deadline (`asyncio.timeout`). Each call keeps a 3 s timeout; at most one short-back-off retry is allowed only while budget remains, otherwise a degraded comment is posted.
- **Commit serialisation:** the Approval Applier takes a per-PR lock, re-reads the branch head SHA before each commit, and handles 409 conflicts.
- **Generated-docs link (FR-05):** the link points to the doc paths in the PR branch; before approval, the comment body shows a preview of each suggestion.
- **Observability:** structured logs with PR id and duration, a latency metric against the 5 s SLA, and failure counters. No tokens or code bodies are logged.
- **Idempotency:** the Webhook Handler dedupes on the delivery id, updates the existing bot comment instead of adding new ones, and ignores events from the bot.
- **Large diffs:** the Suggestion Generator chunks by token budget into a few batched calls and truncates with a note.
- **Fallback:** if the Copilot API fails, deterministic template suggestions from the Change Detector are posted and flagged as degraded.
- **Other:** at least 2 replicas; commits limited to a configured allowlist (`README.md`, `docs/**`, `CHANGELOG.md`); `GitHubClient` and `LLMClient` are injectable protocols for testing.

## 6. Deployment View

- A single stateless container (Docker image) runs the async Python service behind HTTPS, on any cloud container service such as Azure Container Apps or AWS Fargate.
- Secrets (`GITHUB_TOKEN`, `COPILOT_TOKEN`, `WEBHOOK_SECRET`) are injected as environment variables from the platform secret store.
- No database: all state lives in the PR (the comment and its checkboxes), so the service scales horizontally.
- A GitHub App or repository webhook sends `pull_request` and `issue_comment` events to the service.
