"""Minimal stdlib HTTP entrypoint that receives GitHub webhooks."""
from __future__ import annotations

import asyncio
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from src.pipeline.config import load_settings
from src.pipeline.github_client import HttpGitHubClient
from src.pipeline.handler import EventHandler
from src.pipeline.llm_client import CopilotLLMClient
from src.steps.approval_applier import ApprovalApplier

__all__ = ["make_server", "main"]

MAX_BODY = 5_000_000


def _start_loop() -> asyncio.AbstractEventLoop:
    """One shared loop so async clients and per-PR locks live on a single event loop."""
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    return loop


def _make_request_handler(
    handler: EventHandler, loop: asyncio.AbstractEventLoop
) -> type[BaseHTTPRequestHandler]:
    class Webhook(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", 0))
            if length > MAX_BODY:
                return self._reply(413)
            body = self.rfile.read(length)
            future = asyncio.run_coroutine_threadsafe(
                handler.handle(
                    self.headers.get("X-GitHub-Event", ""),
                    self.headers.get("X-GitHub-Delivery", ""),
                    self.headers.get("X-Hub-Signature-256", ""),
                    body,
                ),
                loop,
            )
            self._reply(future.result())

        def _reply(self, status: int) -> None:
            self.send_response(status)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

    return Webhook


def make_server(handler: EventHandler, port: int) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("0.0.0.0", port), _make_request_handler(handler, _start_loop()))


def main() -> None:
    settings = load_settings()
    github = HttpGitHubClient(settings.github_token, settings.call_timeout_s)
    llm = CopilotLLMClient(settings.copilot_token, settings.call_timeout_s)
    applier = ApprovalApplier(github, settings.path_allowlist)
    handler = EventHandler(settings.webhook_secret, github, llm, applier, settings.deadline_s)
    make_server(handler, int(os.environ.get("PORT", "8080"))).serve_forever()


if __name__ == "__main__":
    main()
