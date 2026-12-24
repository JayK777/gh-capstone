import asyncio
import hashlib
import hmac

import httpx
import pytest

from src.pipeline.clients import CommitConflict
from src.pipeline.handler import EventHandler
from src.pipeline.models import ChangeKind, DetectedChange, PullRequest, Suggestion
from src.pipeline.orchestrator import analyse_pull_request
from src.pipeline.webhook import DeliveryTracker, verify_signature
from src.steps.approval_applier import ApprovalApplier, NotAuthorized, PathNotAllowed
from src.steps.change_detector import detect_changes
from src.steps.comment_formatter import decode_suggestions, format_comment, parse_checked
from src.steps.diff_parser import parse_diff

PR = PullRequest("o", "r", 1, "feat")

DIFF = """--- a/app.py
+++ b/app.py
@@
+# just a comment
+@app.post("/api/users/validate")
+async def validate_user(email):
+    return os.environ.get("MAX_USERS")
-def old_func(x):
"""


class FakeGitHub:
    def __init__(self, diff: str = DIFF, write: bool = True, files: dict | None = None) -> None:
        self.diff, self.write = diff, write
        self.files = files if files is not None else {}
        self.comments: list[str] = []
        self.commits: list[str] = []
        self.conflicts = 0

    async def get_diff(self, pr): return self.diff
    async def upsert_comment(self, pr, body): self.comments.append(body)
    async def get_head_sha(self, pr): return "sha"
    async def get_head_ref(self, pr): return "feat"
    async def get_file(self, pr, path): return self.files.get(path)

    async def commit_file(self, pr, path, content, sha):
        if self.conflicts:
            self.conflicts -= 1
            raise CommitConflict(path)
        self.files[path] = content
        self.commits.append(path)

    async def has_write_access(self, pr, user): return self.write


class FakeLLM:
    def __init__(self, reply: str | Exception) -> None:
        self.reply, self.calls = reply, 0

    async def complete(self, prompt):
        self.calls += 1
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def test_detects_function_endpoint_config_and_breaking():
    kinds = {(c.kind, c.name) for c in detect_changes(parse_diff(DIFF))}
    assert (ChangeKind.FUNCTION, "validate_user") in kinds
    assert (ChangeKind.ENDPOINT, "POST /api/users/validate") in kinds
    assert (ChangeKind.CONFIG, "MAX_USERS") in kinds
    assert (ChangeKind.BREAKING, "old_func") in kinds


@pytest.mark.parametrize("diff", ["", "+++ b/README.md\n+new docs\n", "+++ b/a.py\n+# only comment\n"])
def test_no_changes_for_empty_docs_or_comment_only(diff):
    assert detect_changes(parse_diff(diff)) == []


def test_comment_roundtrip_checkboxes():
    change = DetectedChange(ChangeKind.FUNCTION, "f", "a.py")
    body = format_comment([change], [Suggestion(change, "docs/reference.md", "text")])
    assert "- [ ]" in body and parse_checked(body) == []
    assert parse_checked(body.replace("- [ ]", "- [x]")) == [0]


def test_orchestrator_batches_one_llm_call_and_posts_comment():
    llm = FakeLLM('[{"i":0,"text":"a"},{"i":1,"text":"b"},{"i":2,"text":"c"},{"i":3,"text":"d"}]')
    gh = FakeGitHub()
    result = asyncio.run(analyse_pull_request(gh, llm, PR))
    assert llm.calls == 1 and len(result) == 4 and len(gh.comments) == 1


def test_orchestrator_falls_back_when_llm_fails():
    gh = FakeGitHub()
    result = asyncio.run(analyse_pull_request(gh, FakeLLM(httpx.ConnectTimeout("x")), PR))
    assert result and all(s.degraded for s in result)
    assert "Degraded mode" in gh.comments[0]


def test_orchestrator_handles_docs_only_pr():
    gh = FakeGitHub(diff="+++ b/README.md\n+x\n")
    assert asyncio.run(analyse_pull_request(gh, FakeLLM("[]"), PR)) == []
    assert "No documentation-relevant" in gh.comments[0]


def test_deadline_is_enforced():
    class Slow(FakeGitHub):
        async def get_diff(self, pr): await asyncio.sleep(1)

    with pytest.raises(TimeoutError):
        asyncio.run(analyse_pull_request(Slow(), FakeLLM("[]"), PR, deadline_s=0.05))


def _suggestion(path: str) -> Suggestion:
    return Suggestion(DetectedChange(ChangeKind.FUNCTION, "f", "a.py"), path, "x")


def test_applier_commits_allowed_paths_only():
    gh = FakeGitHub()
    applier = ApprovalApplier(gh, ("README.md", "docs/"))
    assert asyncio.run(applier.apply(PR, "u", [_suggestion("docs/api.md")])) == 1
    for bad in ("src/app.py", "docs/../src/app.py"):
        with pytest.raises(PathNotAllowed):
            asyncio.run(applier.apply(PR, "u", [_suggestion(bad)]))
    assert gh.commits == ["docs/api.md"]


def test_applier_rejects_user_without_write_access():
    applier = ApprovalApplier(FakeGitHub(write=False), ("docs/",))
    with pytest.raises(NotAuthorized):
        asyncio.run(applier.apply(PR, "u", [_suggestion("docs/a.md")]))


def test_webhook_signature_and_dedup():
    body = b"{}"
    good = "sha256=" + hmac.new(b"s", body, hashlib.sha256).hexdigest()
    assert verify_signature("s", body, good)
    assert not verify_signature("s", body, "sha256=bad")
    tracker = DeliveryTracker()
    assert tracker.first_time("d1") and not tracker.first_time("d1")


def test_dict_get_is_not_an_endpoint():
    diff = '+++ b/a.py\n+    value = config.get("key")\n+@router.get("/items")\n'
    names = [c.name for c in detect_changes(parse_diff(diff)) if c.kind is ChangeKind.ENDPOINT]
    assert names == ["GET /items"]


def test_applier_appends_instead_of_overwriting_and_is_idempotent():
    gh = FakeGitHub(files={"README.md": "# Title\nexisting\n"})
    applier = ApprovalApplier(gh, ("README.md",))
    s = Suggestion(_suggestion("README.md").change, "README.md", "NEW-SECTION")
    assert asyncio.run(applier.apply(PR, "u", [s])) == 1
    assert gh.files["README.md"].startswith("# Title\nexisting\n")
    assert gh.files["README.md"].rstrip().endswith("NEW-SECTION")
    assert asyncio.run(applier.apply(PR, "u", [s])) == 0


def test_applier_retries_once_on_conflict():
    gh = FakeGitHub()
    gh.conflicts = 1
    applier = ApprovalApplier(gh, ("docs/",))
    assert asyncio.run(applier.apply(PR, "u", [_suggestion("docs/a.md")])) == 1
    gh.conflicts = 2
    with pytest.raises(CommitConflict):
        asyncio.run(applier.apply(PR, "u", [_suggestion("docs/b.md")]))


def test_comment_embeds_suggestions_for_approval():
    change = DetectedChange(ChangeKind.ENDPOINT, "GET /a", "a.py")
    body = format_comment([change], [Suggestion(change, "docs/api.md", "t")])
    assert decode_suggestions(body)[0].change == change
    assert decode_suggestions("no data") == []
    assert decode_suggestions("<!-- data:@@@ -->") == []


def _signed(body: bytes) -> str:
    return "sha256=" + hmac.new(b"s", body, hashlib.sha256).hexdigest()


def _handler(gh: FakeGitHub) -> EventHandler:
    return EventHandler("s", gh, FakeLLM("[]"), ApprovalApplier(gh, ("docs/", "README.md")))


def test_checkbox_edit_commits_to_pr_branch_fetched_from_api():
    import json

    change = DetectedChange(ChangeKind.FUNCTION, "f", "a.py")
    comment = format_comment([change], [Suggestion(change, "docs/reference.md", "doc")])
    comment = comment.replace("- [ ]", "- [x]")
    payload = {
        "action": "edited", "comment": {"body": comment}, "sender": {"login": "u", "type": "User"},
        "issue": {"number": 1}, "repository": {"name": "r", "owner": {"login": "o"}},
    }
    body = json.dumps(payload).encode()
    gh = FakeGitHub()
    assert asyncio.run(_handler(gh).handle("issue_comment", "d1", _signed(body), body)) == 200
    assert gh.commits == ["docs/reference.md"]


def test_handler_rejects_bad_signature_and_ignores_duplicates():
    gh = FakeGitHub()
    handler = _handler(gh)
    assert asyncio.run(handler.handle("pull_request", "d", "sha256=bad", b"{}")) == 401
    assert asyncio.run(handler.handle("ping", "d2", _signed(b"{}"), b"{}")) == 200
    assert asyncio.run(handler.handle("ping", "d2", _signed(b"{}"), b"{}")) == 200
    assert asyncio.run(handler.handle("ping", "d3", _signed(b"nope"), b"nope")) == 400
