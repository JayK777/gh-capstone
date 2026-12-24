"""Structured logging and simple in-process metrics. Never logs secrets or code bodies."""
from __future__ import annotations

import json
import logging
import time
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager

__all__ = ["METRICS", "LATENCIES_MS", "log_event", "timed"]

_logger = logging.getLogger("doc_sync")
METRICS: Counter[str] = Counter()
LATENCIES_MS: list[float] = []


def log_event(event: str, **fields: object) -> None:
    _logger.info(json.dumps({"event": event, **fields}, default=str))


@contextmanager
def timed(pr_id: str) -> Iterator[None]:
    start = time.perf_counter()
    try:
        yield
    except Exception:
        METRICS["failures"] += 1
        log_event("analysis_failed", pr=pr_id)
        raise
    finally:
        elapsed = (time.perf_counter() - start) * 1000
        LATENCIES_MS.append(elapsed)
        log_event("analysis_done", pr=pr_id, duration_ms=round(elapsed, 1))
