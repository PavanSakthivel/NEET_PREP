"""Swappable LLM client interface with local Ollama implementation.

Keeps LLM transport and structured-JSON handling in one place so services
(Track A Q&A, MCQ verification, grill follow-ups) stay testable with mock
clients and can later swap between local models or API fallbacks via config.
"""
from __future__ import annotations

import atexit
from typing import Protocol

import httpx

from app.config import settings

_client: httpx.Client | None = None


class LLMError(RuntimeError):
    """Raised when the LLM backend is unreachable or returns an invalid response."""


class LLMClient(Protocol):
    model: str

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool = False,
        temperature: float = 0.1,
        seed: int | None = None,
        json_schema: dict | None = None,
    ) -> str: ...


def _get_client() -> httpx.Client:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.Client(timeout=300.0)
    return _client


def close_client() -> None:
    global _client
    if _client is not None and not _client.is_closed:
        _client.close()
        _client = None


atexit.register(close_client)


class OllamaClient:
    """Local Ollama /api/chat client."""

    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        timeout: float = 300.0,
    ) -> None:
        self.model = model or settings.local_llm_model
        self.base_url = (base_url or settings.local_llm_base_url).rstrip("/")
        self.timeout = timeout

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool = False,
        temperature: float = 0.1,
        seed: int | None = None,
        json_schema: dict | None = None,
    ) -> str:
        """Send a chat request. `json_schema` (a JSON Schema dict) makes Ollama constrain the
        output to that schema, including key order; it falls back to plain JSON mode if this
        Ollama version rejects schemas."""
        url = f"{self.base_url}/api/chat"
        options: dict = {"temperature": temperature, "num_ctx": settings.local_llm_num_ctx}
        if seed is not None:
            options["seed"] = seed
        body: dict = {
            "model": self.model,
            "stream": False,
            "options": options,
            "messages": messages,
        }
        if json_schema is not None:
            body["format"] = json_schema
        elif json_mode:
            body["format"] = "json"
        resp = self._post(url, body)
        if resp.status_code == 400 and json_schema is not None:
            # Older Ollama versions only accept format="json".
            body["format"] = "json"
            resp = self._post(url, body)

        if resp.status_code == 404:
            raise LLMError(
                f"Ollama does not have '{self.model}'. Run: ollama pull {self.model}"
            )
        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise LLMError(
                f"Ollama returned HTTP {resp.status_code} for '{self.model}': {resp.text[:200]}"
            ) from exc

        try:
            content = resp.json()["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMError(
                f"Unexpected response from Ollama /api/chat: {resp.text[:200]}"
            ) from exc
        if not isinstance(content, str):
            raise LLMError(f"Expected string message content from Ollama, got {type(content).__name__}")
        return content

    def _post(self, url: str, body: dict) -> httpx.Response:
        try:
            return _get_client().post(url, json=body, timeout=self.timeout)
        except httpx.ConnectError as exc:
            raise LLMError(
                f"Cannot reach Ollama at {self.base_url}. Is Ollama running?"
            ) from exc
        except httpx.TimeoutException as exc:
            raise LLMError(
                f"Timed out after {self.timeout:.0f}s waiting for Ollama ({self.model})."
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"HTTP error talking to Ollama: {exc}") from exc
