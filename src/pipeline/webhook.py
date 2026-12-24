"""Webhook validation: HMAC signature, payload checks, idempotency, bot-loop guard."""
from __future__ import annotations

import hashlib
import hmac

from src.pipeline.models import PullRequest

__all__ = ["WebhookError", "verify_signature", "DeliveryTracker", "parse_pull_request", "is_bot_event"]


class WebhookError(ValueError):
    pass


def verify_signature(secret: str, body: bytes, header: str) -> bool:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(f"sha256={digest}", header or "")


class DeliveryTracker:
    """Remembers delivery ids so duplicate webhooks are processed once."""

    def __init__(self, capacity: int = 1000) -> None:
        self._seen: dict[str, None] = {}
        self._capacity = capacity

    def first_time(self, delivery_id: str) -> bool:
        if delivery_id in self._seen:
            return False
        self._seen[delivery_id] = None
        if len(self._seen) > self._capacity:
            self._seen.pop(next(iter(self._seen)))
        return True


def parse_pull_request(payload: dict) -> PullRequest:
    try:
        repo = payload["repository"]
        number = payload.get("number") or payload["issue"]["number"]
        head_ref = payload.get("pull_request", {}).get("head", {}).get("ref", "")
        return PullRequest(repo["owner"]["login"], repo["name"], int(number), head_ref)
    except (KeyError, TypeError, ValueError) as exc:
        raise WebhookError("Invalid webhook payload") from exc


def is_bot_event(payload: dict) -> bool:
    return payload.get("sender", {}).get("type") == "Bot"
