"""Environment-based settings. Credentials come only from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

__all__ = ["Settings", "load_settings"]

DEFAULT_ALLOWLIST = ("README.md", "CHANGELOG.md", "docs/")


@dataclass(frozen=True)
class Settings:
    github_token: str = field(repr=False)
    copilot_token: str = field(repr=False)
    webhook_secret: str = field(repr=False)
    deadline_s: float = 5.0
    call_timeout_s: float = 3.0
    path_allowlist: tuple[str, ...] = DEFAULT_ALLOWLIST


def _require(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def load_settings() -> Settings:
    load_dotenv()
    return Settings(
        github_token=_require("GITHUB_TOKEN"),
        copilot_token=_require("COPILOT_TOKEN"),
        webhook_secret=_require("WEBHOOK_SECRET"),
    )
