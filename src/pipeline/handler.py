"""Routes verified GitHub webhook events to analysis or approval handling."""
from __future__ import annotations

import dataclasses
import json

from src.pipeline.clients import GitHubClient, LLMClient
from src.pipeline.github_client import BOT_MARKER
from src.pipeline.models import PullRequest
from src.pipeline.observability import log_event
from src.pipeline.orchestrator import analyse_pull_request
from src.pipeline.webhook import (
    DeliveryTracker,
    WebhookError,
    is_bot_event,
    parse_pull_request,
    verify_signature,
)
from src.steps.approval_applier import ApprovalApplier
from src.steps.comment_formatter import decode_suggestions, parse_checked

__all__ = ["EventHandler"]

PR_ACTIONS = {"opened", "synchronize", "reopened"}


class EventHandler:
    def __init__(
        self,
        secret: str,
        github: GitHubClient,
        llm: LLMClient,
        applier: ApprovalApplier,
        deadline_s: float = 5.0,
    ) -> None:
        self._secret, self._github, self._llm = secret, github, llm
        self._applier, self._deadline_s = applier, deadline_s
        self._tracker = DeliveryTracker()

    async def handle(self, event: str, delivery_id: str, signature: str, body: bytes) -> int:
        """Return an HTTP status code."""
        if not verify_signature(self._secret, body, signature):
            return 401
        if not self._tracker.first_time(delivery_id):
            return 200
        try:
            payload = json.loads(body)
            return await self._route(event, payload)
        except (json.JSONDecodeError, WebhookError):
            return 400

    async def _route(self, event: str, payload: dict) -> int:
        if event == "pull_request" and payload.get("action") in PR_ACTIONS:
            pr = parse_pull_request(payload)
            await analyse_pull_request(self._github, self._llm, pr, self._deadline_s)
        elif event == "issue_comment" and payload.get("action") == "edited":
            await self._handle_comment_edit(payload)
        return 200

    async def _handle_comment_edit(self, payload: dict) -> None:
        body = payload.get("comment", {}).get("body", "")
        if BOT_MARKER not in body or is_bot_event(payload):
            return
        checked = parse_checked(body)
        suggestions = decode_suggestions(body)
        approved = [suggestions[i] for i in checked if i < len(suggestions)]
        if not approved:
            return
        pr = await self._with_head_ref(parse_pull_request(payload))
        user = payload.get("sender", {}).get("login", "")
        count = await self._applier.apply(pr, user, approved)
        log_event("approvals_applied", pr=pr.number, count=count)

    async def _with_head_ref(self, pr: PullRequest) -> PullRequest:
        if pr.head_ref:
            return pr
        return dataclasses.replace(pr, head_ref=await self._github.get_head_ref(pr))
