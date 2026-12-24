"""Tests for src/pipeline/utils.py."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest

from src.pipeline.utils import ensure_dir, get_env, read_doc, request_with_retry, write_doc


def _client_returning(*statuses: int) -> MagicMock:
    responses = []
    for code in statuses:
        resp = MagicMock(status_code=code)
        if code >= 400:
            resp.raise_for_status.side_effect = httpx.HTTPStatusError(
                str(code), request=MagicMock(), response=resp
            )
        responses.append(resp)
    client = MagicMock()
    client.__enter__ = MagicMock(return_value=client)
    client.__exit__ = MagicMock(return_value=False)
    client.get.side_effect = responses
    return client


def test_request_retries_5xx_then_succeeds() -> None:
    client = _client_returning(503, 200)
    with patch("httpx.Client", return_value=client) as cls:
        resp = request_with_retry("GET", "http://x", backoff=0)
    assert resp.status_code == 200 and client.get.call_count == 2
    assert cls.call_args.kwargs["timeout"] == 3.0


def test_request_does_not_retry_4xx() -> None:
    client = _client_returning(404)
    with patch("httpx.Client", return_value=client), pytest.raises(httpx.HTTPStatusError):
        request_with_retry("GET", "http://x", backoff=0)
    assert client.get.call_count == 1


def test_request_raises_after_exhausting_5xx_retries() -> None:
    client = _client_returning(500, 500, 500)
    with patch("httpx.Client", return_value=client), pytest.raises(httpx.HTTPStatusError):
        request_with_retry("GET", "http://x", backoff=0)
    assert client.get.call_count == 3


def test_post_is_never_retried() -> None:
    client = _client_returning(500)
    client.post.side_effect = client.get.side_effect
    with patch("httpx.Client", return_value=client), pytest.raises(httpx.HTTPStatusError):
        request_with_retry("POST", "http://x", backoff=0)
    assert client.post.call_count == 1


def test_request_retries_timeouts() -> None:
    client = _client_returning(200)
    client.get.side_effect = [httpx.ConnectTimeout("t"), MagicMock(status_code=200)]
    with patch("httpx.Client", return_value=client):
        assert request_with_retry("GET", "http://x", backoff=0).status_code == 200


def test_get_env_returns_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_VAR", "hello")
    assert get_env("TEST_VAR") == "hello"


def test_get_env_raises_on_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MISSING_VAR", raising=False)
    with pytest.raises(EnvironmentError, match="MISSING_VAR"):
        get_env("MISSING_VAR")


def test_ensure_dir_creates_nested(tmp_path: Path) -> None:
    nested = tmp_path / "a" / "b" / "c"
    result = ensure_dir(nested)
    assert result.is_dir()


def test_write_and_read_doc(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    write_doc(docs, "test.md", "# Hello")
    content = read_doc(docs, "test.md")
    assert content == "# Hello"


def test_read_doc_raises_on_missing(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="no_such_file.md"):
        read_doc(tmp_path, "no_such_file.md")
