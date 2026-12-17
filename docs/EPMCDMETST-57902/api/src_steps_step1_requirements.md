# `src.steps.step1_requirements`

Step 1 — Requirements: generate docs/requirements.md from a JiraStory.

---

## `generate_clarifying_questions(story)`

Analyse a JiraStory and return up to 5 targeted clarifying questions.
Returns an empty list if the story is sufficiently detailed.

## `generate(story)`

Return the full Markdown content for requirements.md.
