"""Async client for the Copilot/OpenAI-compatible chat completions API."""
from __future__ import annotations

import httpx

__all__ = ["CopilotLLMClient"]

ENDPOINT = "https://api.githubcopilot.com/chat/completions"


class CopilotLLMClient:
    def __init__(self, token: str, timeout_s: float = 3.0, model: str = "gpt-4o") -> None:
        self._model = model
        self._client = httpx.AsyncClient(
            timeout=timeout_s, headers={"Authorization": f"Bearer {token}"}
        )

    async def complete(self, prompt: str) -> str:
        resp = await self._client.post(
            ENDPOINT,
            json={"model": self._model, "messages": [{"role": "user", "content": prompt}]},
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    async def aclose(self) -> None:
        await self._client.aclose()
