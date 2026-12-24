"""JIRA client: fetch and parse user stories via JIRA REST API v2."""

from __future__ import annotations

import re
from typing import Any

import httpx

from src.pipeline.utils import get_env, request_with_retry

__all__ = ["JiraClient", "JiraStory"]

_PRIORITY_MAP = {
    "Highest": "P0",
    "High": "P1",
    "Medium": "P2",
    "Low": "P3",
    "Lowest": "P4",
}

# Common custom field names used for story points across JIRA instances
_SP_FIELDS = ("story_points", "customfield_10016", "customfield_10028")


def _map_priority(name: str) -> str:
    """Map a JIRA priority label to a P-level string; defaults to P2."""
    return _PRIORITY_MAP.get(name, "P2")


def _extract_ac(description: str) -> list[str]:
    """
    Extract acceptance criteria from a description string.
    Looks for Given/When/Then sentences; falls back to a placeholder if none found.
    """
    gwt = re.findall(r"Given\s+.+?(?=Given\s|$)", description, re.DOTALL | re.IGNORECASE)
    if gwt:
        return [ac.strip() for ac in gwt if ac.strip()]
    functional = _extract_requirements(description, ("FC", "FR"))
    if functional:
        return [f"{key}: {text}" for key, text, _ in functional]
    return ["Acceptance criteria not explicitly defined."]


def _wiki_to_markdown(text: str) -> str:
    """Convert common JIRA wiki markup (headings, bold, bullets, code) to Markdown."""
    text = re.sub(r"\{code(?::[^}]*)?\}", "```", text)
    text = re.sub(r"(?<!\*)\*(?![\s*])([^*\n]+?)(?<!\s)\*(?!\*)", r"**\1**", text)
    text = re.sub(r"^\*\* ", "  - ", text, flags=re.MULTILINE)
    text = re.sub(r"^\* ", "- ", text, flags=re.MULTILINE)
    return re.sub(
        r"^h([1-6])\.\s*",
        lambda m: "#" * (int(m.group(1)) + 1) + " ",
        text,
        flags=re.MULTILINE,
    )


def _extract_requirements(
    description: str, prefixes: tuple[str, ...]
) -> list[tuple[str, str, list[str]]]:
    """
    Extract labelled requirements such as 'FC-1: text' with their sub-bullets.
    Returns (key, text, sub_items) tuples in document order.
    """
    key_re = re.compile(r"^[-*\s]*\*{0,2}([A-Z]{2,3})-(\d+)\*{0,2}\s*:\s*(.*)$")
    sub_re = re.compile(r"^(?:\s+-|\*\*)\s+(.+)$")
    found: list[tuple[str, str, list[str]]] = []
    current: list[str] | None = None
    for line in description.splitlines():
        if re.match(r"^(#|h\d\.)", line.strip()):
            current = None
            continue
        match = key_re.match(line)
        if match:
            if match.group(1) in prefixes:
                current = []
                found.append((f"{match.group(1)}-{match.group(2)}", match.group(3).strip(), current))
            else:
                current = None
            continue
        sub = sub_re.match(line)
        if current is not None and sub:
            current.append(sub.group(1).strip())
    return found


def _adf_to_text(node: dict[str, Any]) -> str:
    """Recursively extract plain text from an ADF node."""
    if node.get("type") == "text":
        return node.get("text", "")
    parts = [_adf_to_text(child) for child in node.get("content", [])]
    sep = "\n" if node.get("type") in ("paragraph", "bulletList", "orderedList", "listItem", "doc") else ""
    return sep.join(parts)


def _coerce_description(raw: Any) -> str:
    """Return description as plain text, handling string (wiki) and ADF (dict) formats."""
    if isinstance(raw, str):
        return _wiki_to_markdown(raw.strip()) or "No description provided."
    if isinstance(raw, dict):
        return _adf_to_text(raw).strip() or "No description provided."
    return "No description provided."


class JiraStory:
    """Parsed representation of a JIRA user story."""

    def __init__(self, raw: dict[str, Any]) -> None:
        fields: dict[str, Any] = raw.get("fields", {})
        self.id: str = raw["key"]
        self.title: str = fields.get("summary", "")
        self.description: str = _coerce_description(fields.get("description"))

        self.acceptance_criteria: list[str] = _extract_ac(self.description)
        self.functional_requirements = _extract_requirements(self.description, ("FC", "FR"))
        self.non_functional_requirements = _extract_requirements(self.description, ("NF", "NFR"))
        self.labels: list[str] = list(fields.get("labels") or [])

        priority_obj = fields.get("priority") or {}
        priority_name = priority_obj.get("name", "Medium") if isinstance(priority_obj, dict) else "Medium"
        self.priority: str = _map_priority(priority_name)

        sp = fields.get("story_points")
        for cf in _SP_FIELDS:
            if sp is not None:
                break
            sp = fields.get(cf)
        try:
            self.story_points: int = int(sp) if sp is not None else 0
        except (TypeError, ValueError):
            self.story_points = 0

        status_obj = fields.get("status") or {}
        self.status: str = status_obj.get("name", "Open") if isinstance(status_obj, dict) else "Open"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "acceptance_criteria": self.acceptance_criteria,
            "story_points": self.story_points,
            "priority": self.priority,
            "labels": self.labels,
        }


class JiraClient:
    """Wrapper around the JIRA REST API v2 for fetching user stories."""

    def __init__(self) -> None:
        self._base_url = get_env("JIRA_BASE_URL").rstrip("/")
        self._email = get_env("JIRA_EMAIL")
        self._token = get_env("JIRA_API_TOKEN")

    def get_story(self, issue_key: str) -> JiraStory:
        """Fetch a JIRA issue and return a JiraStory."""
        if not issue_key:
            raise ValueError("issue_key must be non-empty.")
        url = f"{self._base_url}/rest/api/2/issue/{issue_key}"
        response = request_with_retry(
            "GET", url, auth=(self._email, self._token), headers={"Accept": "application/json"}
        )
        return JiraStory(response.json())
