"""Swappable LLM client interface with local Ollama implementation.

Keeps LLM transport and structured-JSON handling in one place so services
(Track A Q&A, MCQ verification, grill follow-ups) stay testable with mock
clients and can later swap between local models or API fallbacks via config.
"""
from __future__ import annotations

import atexit
import logging
import time
from typing import Protocol

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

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
        if settings.local_llm_num_predict is not None:
            options["num_predict"] = settings.local_llm_num_predict
        body: dict = {
            "model": self.model,
            "stream": False,
            "options": options,
            "messages": messages,
        }
        if settings.local_llm_think is not None:
            body["think"] = settings.local_llm_think
        if json_schema is not None:
            body["format"] = json_schema
        elif json_mode:
            body["format"] = "json"
        resp = self._post(url, body)
        if resp.status_code == 400 and json_schema is not None:
            # Older Ollama versions only accept format="json".
            logger.warning("Ollama rejected the JSON schema, using plain JSON: %s", resp.text[:200])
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


class OpenAICompatClient:
    """Chat client for any OpenAI-compatible /chat/completions endpoint (Groq, Gemini's OpenAI
    endpoint, OpenRouter, a local llama.cpp server). Used as the independent second model that
    verifies generated questions, so it must be a DIFFERENT model from the generator.

    Free tiers are rate limited: calls are spaced by `min_interval_s`, and HTTP 429/503 replies
    are retried (honouring Retry-After) before giving up with LLMError."""

    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        *,
        timeout: float = 120.0,
        min_interval_s: float | None = None,
        max_retries: int = 4,
    ) -> None:
        self.model = model or settings.verifier_model
        self.base_url = (base_url or settings.verifier_base_url).rstrip("/")
        self.api_key = api_key if api_key is not None else settings.verifier_api_key
        self.timeout = timeout
        self.min_interval_s = (
            settings.verifier_min_interval_s if min_interval_s is None else min_interval_s
        )
        self.max_retries = max_retries
        self._last_call = 0.0
        # response_format types this provider rejected (HTTP 400): not retried on later calls,
        # so a provider without json_schema support does not cost an extra request each time.
        self._rejected_formats: set[str] = set()
        if not self.model:
            raise LLMError("Set VERIFIER_MODEL in .env (see .env.example).")
        if not self.api_key:
            raise LLMError("Set VERIFIER_API_KEY in .env (see .env.example).")

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    def list_models(self) -> list[str]:
        try:
            resp = _get_client().get(f"{self.base_url}/models", headers=self._headers(), timeout=self.timeout)
            resp.raise_for_status()
            return sorted(m["id"] for m in resp.json().get("data", []))
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            raise LLMError(f"Could not list models at {self.base_url}: {exc}") from exc

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool = False,
        temperature: float = 0.1,
        seed: int | None = None,
        json_schema: dict | None = None,
    ) -> str:
        body: dict = {"model": self.model, "messages": messages, "temperature": temperature}
        if seed is not None:
            body["seed"] = seed
        formats: list[dict | None] = []
        if json_schema is not None:
            formats.append(
                {"type": "json_schema", "json_schema": {"name": "reply", "schema": json_schema}}
            )
        if json_schema is not None or json_mode:
            formats.append({"type": "json_object"})
        formats.append(None)
        last = ""
        formats = [f for f in formats if f is None or f["type"] not in self._rejected_formats]
        for fmt in formats:  # providers differ in which response_format they accept
            payload = dict(body)
            if fmt is not None:
                payload["response_format"] = fmt
            resp = self._post(payload)
            if resp.status_code == 400 and fmt is not None:
                self._rejected_formats.add(fmt["type"])
                last = resp.text[:200]
                continue
            try:
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
            except httpx.HTTPStatusError as exc:
                raise LLMError(
                    f"{self.base_url} returned HTTP {resp.status_code} for '{self.model}': {resp.text[:200]}"
                ) from exc
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise LLMError(f"Unexpected response from {self.base_url}: {resp.text[:200]}") from exc
            if not isinstance(content, str):
                raise LLMError(f"Expected string content from {self.base_url}")
            return content
        raise LLMError(f"{self.base_url} rejected every response format: {last}")

    def _post(self, body: dict) -> httpx.Response:
        url = f"{self.base_url}/chat/completions"
        for attempt in range(self.max_retries + 1):
            wait = self.min_interval_s - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()
            try:
                resp = _get_client().post(url, json=body, headers=self._headers(), timeout=self.timeout)
            except httpx.HTTPError as exc:
                if attempt == self.max_retries:
                    raise LLMError(f"HTTP error talking to {self.base_url}: {exc}") from exc
                time.sleep(2**attempt)
                continue
            if resp.status_code in (429, 500, 502, 503) and attempt < self.max_retries:
                retry_after = resp.headers.get("retry-after")
                try:
                    delay = float(retry_after) if retry_after else 2.0 * 2**attempt
                except ValueError:
                    delay = 2.0 * 2**attempt
                time.sleep(min(delay, 60.0))
                continue
            return resp
        raise LLMError(f"{self.base_url}: still rate limited after {self.max_retries} retries")
