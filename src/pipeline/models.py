"""Domain models shared across the pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

__all__ = ["ChangeKind", "DetectedChange", "FileDiff", "PullRequest", "Suggestion"]


class ChangeKind(str, Enum):
    FUNCTION = "function"
    ENDPOINT = "endpoint"
    CONFIG = "config"
    BREAKING = "breaking"


@dataclass(frozen=True)
class PullRequest:
    owner: str
    repo: str
    number: int
    head_ref: str = ""


@dataclass
class FileDiff:
    path: str
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DetectedChange:
    kind: ChangeKind
    name: str
    file: str


@dataclass(frozen=True)
class Suggestion:
    change: DetectedChange
    target_path: str
    text: str
    degraded: bool = False
