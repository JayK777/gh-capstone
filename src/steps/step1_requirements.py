"""Step 1 — Requirements: generate docs/requirements.md from a JiraStory."""

from __future__ import annotations

from datetime import date

from src.pipeline.jira_client import JiraStory

__all__ = ["generate", "generate_clarifying_questions"]

_MAX_QUESTIONS = 5


def generate_clarifying_questions(story: JiraStory) -> list[str]:
    """
    Analyse a JiraStory and return up to 5 targeted clarifying questions.
    Returns an empty list if the story is sufficiently detailed.
    """
    questions: list[str] = []

    # Vague or very short description
    if len(story.description.split()) < 30:
        questions.append(
            f"The description for {story.id} is brief. Can you elaborate on the "
            "expected user journey and any edge cases to consider?"
        )

    # No or very few acceptance criteria
    if len(story.acceptance_criteria) < 2:
        questions.append(
            "Only one or no acceptance criterion was found. "
            "What additional scenarios (error states, edge cases) should the solution handle?"
        )

    # Story points missing or suspiciously large
    if story.story_points == 0:
        questions.append(
            "No story points are assigned. What is the estimated complexity "
            "of this story, and are there sub-tasks that should be broken out?"
        )
    elif story.story_points > 8:
        questions.append(
            f"This story is estimated at {story.story_points} points, which is large. "
            "Should it be split into smaller stories before implementation begins?"
        )

    # No labels / missing categorisation
    if not story.labels:
        questions.append(
            "No labels are attached to the story. Which functional area or service "
            "does this change affect (e.g. auth, notifications, data-layer)?"
        )

    # Non-functional requirements missing
    desc_lower = story.description.lower()
    if not any(term in desc_lower for term in ("performance", "security", "timeout", "rate", "limit", "sla")):
        questions.append(
            "Are there non-functional requirements (performance SLAs, security constraints, "
            "rate limits) that should be captured before architecture begins?"
        )

    return questions[:_MAX_QUESTIONS]


_DEFAULT_FR = [
    "FR-01: The system shall fetch the JIRA user story and parse its fields.",
    "FR-02: The system shall scan all Python source files and extract module, class, and function docstrings.",
    "FR-03: The system shall generate a Markdown documentation file for each discovered module under `docs/api/`.",
    "FR-04: The system shall maintain a `docs/api_index.md` listing all generated module docs.",
    "FR-05: The system shall create a feature branch, push all generated artefacts, and open a GitHub PR.",
]
_DEFAULT_NFR = [
    "NFR-01: **Performance** — The full pipeline must complete within 120 seconds for a repository containing ≤ 500 Python files.",
    "NFR-02: **Security** — No credentials shall appear in generated documents, logs, or committed files.",
    "NFR-03: **Reliability** — All external API calls (JIRA, GitHub) shall retry up to 3 times on transient failure before raising.",
    "NFR-04: **Maintainability** — Each pipeline step is encapsulated in its own module; no step exceeds 200 lines.",
    "NFR-05: **Observability** — The pipeline emits structured log messages at INFO level for each step start/end.",
]


def _format_requirements(items: list[tuple[str, str, list[str]]], fallback: list[str]) -> str:
    """Render story-defined requirements as bullets; use the fallback when the story has none."""
    if not items:
        return "\n".join(f"- {line}" for line in fallback)
    lines: list[str] = []
    for key, text, subs in items:
        lines.append(f"- {key}: {text}")
        lines.extend(f"  - {sub}" for sub in subs)
    return "\n".join(lines)


def generate(story: JiraStory) -> str:
    """Return the full Markdown content for requirements.md."""
    today = date.today().isoformat()
    ac_block = "\n".join(f"- AC-{i+1:02d}: {ac}" for i, ac in enumerate(story.acceptance_criteria))
    labels = ", ".join(story.labels) if story.labels else "None"
    functional = _format_requirements(story.functional_requirements, _DEFAULT_FR)
    non_functional = _format_requirements(story.non_functional_requirements, _DEFAULT_NFR)

    return f"""# Requirements — {story.title}

> Generated: {today} | JIRA: {story.id} | Priority: {story.priority} | Story Points: {story.story_points}

## User Story
**{story.id}**: {story.title}

{story.description}

## Functional Requirements

{functional}

## Non-Functional Requirements

{non_functional}
## Acceptance Criteria

{ac_block}

## Labels
{labels}

## Out of Scope

- Confluence page sync
- Automatic code generation from requirements
- Non-Python source file parsing
"""
