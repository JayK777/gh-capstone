# GitHub Copilot Instructions — Agentic SDLC Pipeline

## Project Purpose
This repository implements an **Agentic SDLC Pipeline** that turns a JIRA User Story into a
production-ready GitHub PR by driving every phase of the software delivery lifecycle through
GitHub Copilot Agents, Prompts, Instructions, Skills, and Hooks.

## Repo Layout
```
src/pipeline/     – SDLC orchestrator and integrations (JIRA, GitHub)
src/steps/        – One module per SDLC step (steps 1-8)
.github/prompts/  – Reusable prompt files for each SDLC step
.github/agents/   – Custom agent-mode definitions
.github/skills/   – Domain-skill SKILL.md files
hooks/            – Git hooks (pre-commit, post-commit)
docs/run_1_<mon><dd>_v<N>/ – SDLC artefacts of one run (requirements, architecture, design-review, impl-plan)
tests/            – Pytest suite
```

## Copilot Behaviour Rules
1. **Always follow SDLC order** — never jump ahead of the current step.
2. **Preserve existing docs** — append/update, never overwrite without reading first.
3. **Security first** — never echo secrets, tokens, or passwords; validate all external inputs.
4. **Minimal footprint** — only write code directly requested or architecturally necessary.
5. **Deterministic outputs** — generated artefact filenames are fixed; do not invent new ones.

## Run Folder Convention
Every pipeline run writes all its SDLC artefacts into its own folder under `docs/`.
In all agents, prompts and skills, `<RUN_DIR>` means that folder.
- **Name**: `run_1_<mon><dd>_v<N>` — `<mon>` is the lowercase 3-letter month, `<dd>` the
  two-digit day, `<N>` the run counter for that day starting at 1.
  Example: `docs/run_1_dec24_v1`, then `docs/run_1_dec24_v2` for a second run the same day.
- **Step 1 chooses it**: take today's date from the system clock, create `docs/` if it is
  missing (treat that as "no previous runs"), list `docs/`, find existing
  `run_1_<mon><dd>_v*` folders for today, and use the highest `N` + 1 (`v1` if none). Create it.
- **Steps 2-8 reuse it**. If a step is run on its own, use the most recently modified
  `docs/run_1_*` folder.
- Filenames inside `<RUN_DIR>` stay fixed: `requirements.md`, `architecture.md`,
  `design-review.md`, `impl-plan.md`.
- Never write into or overwrite the folder of a previous run.

## Technology Stack
- **Language**: Python 3.11+
- **JIRA client**: `jira` (PyPI) or REST API via `httpx`
- **GitHub client**: PyGithub (`github`)
- **AI/LLM orchestration**: prompt files + agent mode (no external LLM dependency at runtime)
- **Testing**: `pytest` + `pytest-cov`
- **Config**: `.env` (loaded via `python-dotenv`); never commit real secrets

## Coding Conventions
- All functions have a single, clearly named responsibility.
- Module-level `__all__` lists exported symbols.
- No bare `except:` clauses; catch the narrowest exception possible.
- Use `pathlib.Path` for all file I/O.
- Environment variables are the ONLY accepted source of credentials.
