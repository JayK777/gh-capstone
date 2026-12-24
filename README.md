# Agentic SDLC Pipeline — GitHub Copilot Capstone

> **Input**: A JIRA User Story ID → **Output**: A GitHub Pull Request URL

This project implements a complete, fully agentic Software Delivery Lifecycle (SDLC) pipeline
powered by **GitHub Copilot Agents, Prompts, Instructions, Skills, and Hooks**.

## What It Does

Given a JIRA User Story, the pipeline automatically:

| Step | Action | Artefact |
|------|--------|---------|
| 1 | Elicit requirements | `docs/run_1_<mon><dd>_v<N>/requirements.md` |
| 2 | Design architecture | `docs/run_1_<mon><dd>_v<N>/architecture.md` |
| 3 | Conduct design review | `docs/run_1_<mon><dd>_v<N>/design-review.md` |
| 4 | Create implementation plan | `docs/run_1_<mon><dd>_v<N>/impl-plan.md` |
| 5 | Implement (creates `src/` and `tests/`) | `src/**`, `tests/**` |
| 6 | Code review | findings in chat |
| 7 | Verify (run tests) | verification report |
| 8 | Create GitHub PR | PR URL returned |

## GitHub Copilot Features Used

| Feature | Location | Purpose |
|---------|----------|---------|
| **copilot-instructions.md** | `.github/copilot-instructions.md` | Repo-wide AI behaviour rules |
| **Prompts** | `.github/prompts/*.prompt.md` | Reusable step-specific prompts |
| **Instructions** | `.github/instructions/*.instructions.md` | File-scoped writing rules |
| **Skills** | `.github/skills/*/SKILL.md` | Domain knowledge per SDLC role |
| **Agents** | `.github/agents/*.agent.md` | Custom agent-mode definitions |
| **Git Hooks** | `hooks/` | Pre/post commit safety automation |

## Quick Start

```bash
# 1. Clone and install
git clone https://github.com/JayK777/gh-capstone.git
cd gh-capstone
pip install -r requirements.txt

# 2. Install git hooks
python hooks/install-hooks.py

# 3. Configure credentials (only needed for MCP token prompts / REST clients)
cp .env.example .env
```

Then open GitHub Copilot Chat in VS Code and start the pipeline (see below).
`src/` and `tests/` do not exist yet: they are created by Step 5 of the pipeline.

## Using with GitHub Copilot Chat

### Run the full SDLC from chat
Open GitHub Copilot Chat in VS Code and use the **SDLC Orchestrator** agent:

```
@sdlc-orchestrator  JIRA Story: <STORY-ID>
```

### MCP integration
In Copilot Chat the agents use MCP servers defined in `.vscode/mcp.json` — **JIRA**
(`jira/get_issue`) to read the story and **GitHub** (`github/create_branch`,
`github/push_files`, `github/create_pull_request`) to open the PR. VS Code prompts for the
tokens on first use; nothing is stored in the repo.

### Run a single step
```
@requirements-agent analyse story <STORY-ID>
@architect-agent design
@reviewer-agent review
@pr-agent create <STORY-ID>
```

### Use a prompt directly
Open `.github/prompts/01-requirements.prompt.md` in Copilot Chat and fill in `{{JIRA_STORY}}`.

## Project Structure

```
gh-capstone/
├── .github/
│   ├── copilot-instructions.md   ← Global Copilot instructions
│   ├── agents/                   ← 5 custom agent definitions
│   ├── instructions/             ← 3 file-scoped instruction files
│   ├── prompts/                  ← 8 SDLC step prompt files
│   └── skills/                   ← 6 domain skill SKILL.md files
├── .vscode/
│   ├── mcp.json                  ← JIRA + GitHub MCP servers
│   ├── settings.json             ← VS Code + Copilot settings
│   └── tasks.json                ← Install deps, run tests, install hooks
├── hooks/
│   ├── pre-commit                ← Secret & code quality checks
│   ├── post-commit               ← Auto CHANGELOG update
│   └── install-hooks.py          ← One-time setup script
├── docs/                         ← Reference docs; SDLC artefacts are generated here
├── requirements.txt
└── .env.example
```

Generated during a run: `docs/` artefacts (Steps 1-4), then `src/` and `tests/` (Step 5).

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `JIRA_BASE_URL` | Yes | e.g. `https://your-org.atlassian.net` |
| `JIRA_EMAIL` | Yes | Your Atlassian account email |
| `JIRA_API_TOKEN` | Yes | JIRA API token (not password) |
| `GITHUB_TOKEN` | Yes | GitHub Personal Access Token (repo + PR scope) |
| `GITHUB_OWNER` | Yes | GitHub username or org |
| `GITHUB_REPO` | Yes | Repository name |

## Running Tests

Once Step 5 has created `tests/`:

```bash
pytest tests/ -v --cov=src --cov-report=term-missing
```

Target: **≥ 80% coverage**, all tests green.

## License

MIT
