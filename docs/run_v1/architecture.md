# Architecture — Auto-Sync Documentation When Code Changes

> JIRA: EPMCDMETST-54263 | Run: run_v1 | Input: [requirements.md](requirements.md)

## 1. Component Diagram

```mermaid
graph TD
    User([Developer / Tech Lead])
    subgraph Trigger["Trigger (CI / CLI / Copilot Chat)"]
        CLI[run_pipeline.py]
        GHA[GitHub Action: PR opened]
    end
    subgraph Core["Pipeline Core (src/pipeline)"]
        ORCH[SDLCOrchestrator]
        DIFF[DiffAnalyzer - new]
        SUGG[DocSuggester - new]
        CMT[PrCommenter - new]
        DOCGEN[doc_generator]
        UTIL[utils: env, file I/O]
    end
    subgraph Steps["SDLC Steps (src/steps)"]
        S1[step1..step8]
    end
    subgraph Ext["External Systems - TRUST BOUNDARY"]
        JIRA[(JIRA REST / MCP)]
        GH[(GitHub REST / MCP)]
    end
    ENV[[.env / MCP inputs: secrets]]

    User --> CLI
    User --> GHA
    CLI --> ORCH
    GHA --> DIFF
    ORCH --> S1
    ORCH --> JIRA
    ORCH --> DOCGEN
    ORCH --> GH
    DIFF -->|PR diff| GH
    DIFF --> SUGG
    SUGG --> CMT
    CMT -->|1 comment per PR| GH
    ENV -.-> UTIL
    UTIL -.-> JIRA
    UTIL -.-> GH
```

### Component responsibilities
| Component | Responsibility |
|-----------|----------------|
| `run_pipeline.py` | CLI entry; builds `PipelineConfig` and starts the orchestrator. |
| GitHub Action | Triggers the diff analysis when a PR is opened. |
| `SDLCOrchestrator` | Runs the 8 SDLC steps in order; the only component that knows step order. |
| `DiffAnalyzer` (new) | Parses a unified diff; detects new functions/methods, endpoint changes, config additions, breaking changes (FR-01). Pure function, no I/O. |
| `DocSuggester` (new) | Turns detected changes into doc blocks, README sections and a changelog entry (FR-02). Pure function. |
| `PrCommenter` (new) | Renders one Markdown comment with changes, suggestions, links and unchecked checkboxes. The comment carries a hidden marker so reruns update it instead of adding a new one (FR-03, FR-04 partial). |
| `doc_generator` | Existing full-source scan producing `docs/api/*.md`; used for the links in the comment. |
| `utils` | Reads credentials from environment variables only; file I/O with `pathlib`. |
| `jira_client` / `github_client` | REST clients for CLI/CI; chat uses the JIRA/GitHub MCP servers instead. Timeout 3 s by default, up to 3 retries with exponential back-off on 5xx/timeouts (NFR-01). |
| `step1..step8` | One generator per SDLC artefact. |

## 2. Technology Choices
| Choice | Justification (NFR) |
|--------|---------------------|
| Python 3.11+, stdlib `re`/`difflib` for diff parsing | No extra dependency; keeps analysis fast (NFR-01) and handles 10K LOC (NFR-02). |
| `httpx` with explicit 3 s timeouts | Meets "API calls time out under 3 seconds" (NFR-01). Synchronous I/O is accepted for this build (deviation from the async-capable guideline: one PR, sequential calls). |
| Single batched analysis per PR | Limits GitHub Copilot API cost (NFR-04). |
| Env vars + MCP input prompts for secrets | No secrets in code, logs or comments (NFR-05). |
| `logging` at INFO per step | Observability (NFR-06). |
| `pytest` + `pytest-cov` | Verifiable ≥ 80% coverage. |
| GitHub Actions | Existing CI; natural PR-opened trigger. |

## 3. Data Flow

```mermaid
sequenceDiagram
    participant Dev as Developer
    participant GHA as GitHub Action
    participant D as DiffAnalyzer
    participant S as DocSuggester
    participant C as PrCommenter
    participant GH as GitHub API
    Dev->>GH: Open PR
    GH->>GHA: pull_request event
    GHA->>GH: GET PR diff (token, timeout 3s)
    GH-->>D: unified diff
    D->>D: detect functions, endpoints, config, breaking
    D->>S: list of changes
    S->>C: suggestions
    C->>GH: POST/PATCH single PR comment (secrets redacted)
    GH-->>Dev: comment with checkboxes
```

## 4. Key Design Decisions
| Decision | Rationale | Alternatives rejected |
|----------|-----------|-----------------------|
| Diff analysis is pure functions (no I/O) | Testable in isolation; fast (NFR-01, NFR-02) | Analysis inside the API client (hard to test) |
| Regex/AST heuristics, not an LLM call, for detection | Deterministic, cheap (NFR-04), no runtime LLM dependency | Per-file LLM calls (cost, latency) |
| Update the existing bot comment instead of posting new ones | One comment per PR (FR-03) | New comment on every push (noise) |
| Checkboxes shown, auto-commit deferred | Agreed middle scope | Full FC-4 now (needs a second trigger and write permissions) |
| REST for CLI/CI, MCP for chat | MCP tools exist only in a chat session | MCP-only (cannot run in CI) |
| Keep `docs/api` generator | Provides the "links to generated docs" | Remove it (loses FR links) |

## 5. Security Boundaries
- **Boundary 1 — Secrets:** read only from env vars (CLI/CI) or MCP input prompts (chat); never written to files or logs.
- **Boundary 2 — Network:** every JIRA/GitHub call is authenticated (bearer token) and crosses the trust boundary shown in the diagram; diff content is treated as untrusted input.
- **Boundary 3 — Output:** `PrCommenter` redacts token-like strings before posting (NFR-05).
- **Authorisation:** the GitHub Action token has `contents: read` and `pull-requests: write` only (least privilege).

## 6. Deployment View
- **CI:** GitHub-hosted runner runs `pytest` and `run_pipeline.py --dry-run`; a PR-triggered job runs the diff analysis.
- **Local/demo:** developer machine runs the CLI with `.env`, or Copilot Chat in VS Code with `.vscode/mcp.json`.
- No servers or containers to operate; stateless runs.
