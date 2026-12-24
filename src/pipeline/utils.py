"""Shared utility functions used across pipeline steps."""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any

import httpx

__all__ = [
    "get_env",
    "ensure_dir",
    "write_doc",
    "read_doc",
    "request_with_retry",
    "DEFAULT_TIMEOUT",
]

log = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 3.0
_MAX_ATTEMPTS = 3
_BACKOFF_SECONDS = 0.5


def request_with_retry(
    method: str,
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    attempts: int = _MAX_ATTEMPTS,
    backoff: float = _BACKOFF_SECONDS,
    **kwargs: Any,
) -> httpx.Response:
    """
    Send an HTTP request with an explicit timeout.

    Timeouts, transport errors and 5xx responses are retried with exponential
    back-off; 4xx responses fail immediately. POST is never retried because it
    is not idempotent (a retry could create a duplicate PR or comment).
    """
    auth = kwargs.pop("auth", None)
    attempts = 1 if method.upper() == "POST" else attempts
    for attempt in range(1, attempts + 1):
        final = attempt == attempts
        try:
            resp = _send(method, url, timeout, auth, kwargs)
        except (httpx.TimeoutException, httpx.TransportError):
            if final:
                raise
        else:
            if final or not _is_server_error(resp):
                resp.raise_for_status()
                return resp
        log.warning("Request %s failed (attempt %d/%d); retrying", method, attempt, attempts)
        time.sleep(backoff * 2 ** (attempt - 1))
    raise RuntimeError("request_with_retry made no attempts")


def _send(method: str, url: str, timeout: float, auth: Any, kwargs: dict[str, Any]) -> httpx.Response:
    with httpx.Client(timeout=timeout, auth=auth) as client:
        return getattr(client, method.lower())(url, **kwargs)


def _is_server_error(resp: httpx.Response) -> bool:
    return isinstance(resp.status_code, int) and resp.status_code >= 500

def get_env(key: str) -> str:
    """Return an environment variable value; raise if missing or empty."""
    value = os.environ.get(key, "").strip()
    if not value:
        raise EnvironmentError(f"Required environment variable '{key}' is not set.")
    return value


def ensure_dir(path: Path) -> Path:
    """Create directory (and parents) if it doesn't exist; return the path."""
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_doc(docs_root: Path, filename: str, content: str) -> Path:
    """Write content to docs_root/filename, creating dirs as needed."""
    ensure_dir(docs_root)
    target = docs_root / filename
    target.write_text(content, encoding="utf-8")
    return target


def read_doc(docs_root: Path, filename: str) -> str:
    """Read and return the text of docs_root/filename."""
    target = docs_root / filename
    if not target.exists():
        raise FileNotFoundError(f"SDLC artefact not found: {target}")
    return target.read_text(encoding="utf-8")
