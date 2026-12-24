"""Acceptance-criteria tests (AC-01..AC-08) and HTTP client / config tests with mocked transports."""
import asyncio
import base64
import time

import httpx
import pytest

from src.pipeline.clients import CommitConflict
from src.pipeline.config import load_settings
from src.pipeline.github_client import API, BOT_MARKER, HttpGitHubClient
from src.pipeline.llm_client import CopilotLLMClient
from src.pipeline.models import ChangeKind, PullRequest
from src.pipeline.orchestrator import analyse_pull_request
from src.pipeline.webhook import WebhookError, is_bot_event, parse_pull_request
from tests.test_doc_sync import FakeGitHub, FakeLLM

PR = PullRequest("o", "r", 7, "feat")
FAIL_LLM = httpx.ConnectTimeout("llm down")


def _run(diff: str, llm=None):
    gh = FakeGitHub(diff=diff)
    result = asyncio.run(analyse_pull_request(gh, llm or FakeLLM(FAIL_LLM), PR))
    return gh, result


def test_ac_01_new_function_gets_doc_block_suggestion():
    gh, result = _run("+++ b/a.py\n+def new_feature(x):\n")
    assert result[0].change.name == "new_feature" and "new_feature" in result[0].text


def test_ac_02_endpoint_detected_with_changelog_target():
    gh, result = _run('+++ b/a.py\n+@app.delete("/api/users")\n')
    endpoint = [s for s in result if s.change.kind is ChangeKind.ENDPOINT][0]
    assert endpoint.change.name == "DELETE /api/users" and endpoint.target_path == "docs/api.md"


def test_ac_03_config_param_suggests_readme_section():
    gh, result = _run('+++ b/a.py\n+x = os.getenv("NEW_OPTION")\n')
    assert [s.target_path for s in result] == ["README.md"]


def test_ac_04_breaking_change_is_flagged_in_comment():
    gh, _ = _run("+++ b/a.py\n-def removed_api(x):\n")
    assert "Breaking changes detected" in gh.comments[0]


def test_ac_05_comment_lists_changes_suggestions_and_doc_links():
    gh, _ = _run("+++ b/a.py\n+def f():\n")
    body = gh.comments[0]
    assert "Detected changes" in body and "Suggested documentation updates" in body
    assert "Generated doc files" in body and "docs/reference.md" in body and BOT_MARKER in body


def test_ac_06_ticked_checkbox_commits_to_pr_branch():
    from tests.test_doc_sync import test_checkbox_edit_commits_to_pr_branch_fetched_from_api as scenario

    scenario()


def test_ac_07_ten_thousand_lines_analysed_within_five_seconds():
    lines = "".join(f"+def func_{i}(a):\n+    return a\n" for i in range(5000))
    start = time.perf_counter()
    _run("+++ b/big.py\n" + lines)
    assert time.perf_counter() - start < 5


def test_ac_07_http_clients_use_three_second_timeouts():
    assert HttpGitHubClient("t")._client.timeout.read == 3.0
    assert CopilotLLMClient("t")._client.timeout.read == 3.0


@pytest.mark.parametrize(
    "diff", ["", "+++ b/README.md\n+docs only\n", "+++ b/a.py\n+# comment only\n+\n"]
)
def test_ac_08_docs_only_empty_and_comment_only_do_not_fail(diff):
    gh, result = _run(diff)
    assert result == [] and "No documentation-relevant" in gh.comments[0]


def _github(handler) -> HttpGitHubClient:
    client = HttpGitHubClient("t")
    client._client = httpx.AsyncClient(base_url=API, transport=httpx.MockTransport(handler))
    return client


def test_client_upserts_existing_bot_comment_across_pages():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path, request.url.params.get("page")))
        if request.method == "GET" and request.url.params["page"] == "1":
            return httpx.Response(200, json=[{"id": i, "body": "x"} for i in range(100)])
        if request.method == "GET":
            return httpx.Response(200, json=[{"id": 999, "body": BOT_MARKER}])
        return httpx.Response(200, json={})

    asyncio.run(_github(handler).upsert_comment(PR, "new"))
    assert calls[-1] == ("PATCH", "/repos/o/r/issues/comments/999", None)


def test_client_posts_when_no_bot_comment_and_raises_on_error():
    def ok(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200 if request.method == "GET" else 201, json=[])

    asyncio.run(_github(ok).upsert_comment(PR, "b"))
    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(_github(lambda r: httpx.Response(500)).upsert_comment(PR, "b"))


def test_client_file_roundtrip_and_head_info():
    content = base64.b64encode(b"hello").decode()

    def handler(request: httpx.Request) -> httpx.Response:
        if "contents" in request.url.path:
            if "missing" in request.url.path:
                return httpx.Response(404)
            return httpx.Response(200, json={"content": content, "sha": "fs"})
        return httpx.Response(200, json={"head": {"sha": "h1", "ref": "feat"}})

    gh = _github(handler)
    assert asyncio.run(gh.get_file(PR, "README.md")) == "hello"
    assert asyncio.run(gh.get_file(PR, "missing.md")) is None
    assert asyncio.run(gh.get_head_ref(PR)) == "feat"


def test_client_commit_detects_moved_branch_and_conflict():
    def moved(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"head": {"sha": "new", "ref": "feat"}})

    with pytest.raises(CommitConflict):
        asyncio.run(_github(moved).commit_file(PR, "docs/a.md", "c", "old"))

    def put_conflict(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            return httpx.Response(409)
        if "contents" in request.url.path:
            return httpx.Response(404)
        return httpx.Response(200, json={"head": {"sha": "s", "ref": "feat"}})

    with pytest.raises(CommitConflict):
        asyncio.run(_github(put_conflict).commit_file(PR, "docs/a.md", "c", "s"))


def test_client_write_access_and_diff():
    def handler(request: httpx.Request) -> httpx.Response:
        if "permission" in request.url.path:
            ok = "alice" in request.url.path
            return httpx.Response(200 if ok else 404, json={"permission": "write"})
        return httpx.Response(200, text="DIFF")

    gh = _github(handler)
    assert asyncio.run(gh.has_write_access(PR, "alice"))
    assert not asyncio.run(gh.has_write_access(PR, "bob"))
    assert asyncio.run(gh.get_diff(PR)) == "DIFF"


def test_llm_client_returns_message_content():
    llm = CopilotLLMClient("t")
    transport = httpx.MockTransport(
        lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})
    )
    llm._client = httpx.AsyncClient(transport=transport)
    assert asyncio.run(llm.complete("p")) == "hi"


def test_settings_require_env_and_hide_secrets(monkeypatch):
    for name in ("GITHUB_TOKEN", "COPILOT_TOKEN", "WEBHOOK_SECRET"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("src.pipeline.config.load_dotenv", lambda: None)
    with pytest.raises(RuntimeError):
        load_settings()
    for name in ("GITHUB_TOKEN", "COPILOT_TOKEN", "WEBHOOK_SECRET"):
        monkeypatch.setenv(name, "secret-value")
    assert "secret-value" not in repr(load_settings())


def test_webhook_payload_parsing_and_bot_detection():
    with pytest.raises(WebhookError):
        parse_pull_request({})
    pr = parse_pull_request(
        {"number": 3, "repository": {"name": "r", "owner": {"login": "o"}},
         "pull_request": {"head": {"ref": "b"}}}
    )
    assert (pr.number, pr.head_ref) == (3, "b")
    assert is_bot_event({"sender": {"type": "Bot"}}) and not is_bot_event({})
