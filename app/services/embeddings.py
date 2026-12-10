"""Embedding client (Ollama).

One embedding model is used everywhere: indexing, evaluation and production.
Vectors from different models are not comparable, so never mix them.
"""
from __future__ import annotations

import atexit

import httpx

from app.config import settings

# Some embedding models expect task prefixes on their input.
# Note: bge-m3 does NOT use the English BGE v1.5 query prefix, so match v1.5 families explicitly.
_PREFIXES: dict[str, tuple[str, str]] = {
    # model-name fragment: (document prefix, query prefix)
    "nomic-embed-text": ("search_document: ", "search_query: "),
    "bge-small": ("", "Represent this sentence for searching relevant passages: "),
    "bge-base": ("", "Represent this sentence for searching relevant passages: "),
    "bge-large": ("", "Represent this sentence for searching relevant passages: "),
}

_client: httpx.Client | None = None


class EmbeddingError(RuntimeError):
    pass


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


def _prefixes(model_name: str | None = None) -> tuple[str, str]:
    name = (model_name or settings.embedding_model).lower()
    for fragment, pair in _PREFIXES.items():
        if fragment in name:
            return pair
    return ("", "")


def _parse_response(resp: httpx.Response, expected_count: int) -> list[list[float]]:
    if resp.status_code == 404:
        raise EmbeddingError(
            f"Ollama does not have '{settings.embedding_model}'. "
            f"Run: ollama pull {settings.embedding_model}"
        )
    try:
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise EmbeddingError(
            f"Ollama returned HTTP {resp.status_code} for '{settings.embedding_model}': {resp.text[:200]}"
        ) from exc

    try:
        payload = resp.json()
        vectors = payload["embeddings"]
    except (ValueError, KeyError, TypeError) as exc:
        raise EmbeddingError(
            f"Unexpected response from Ollama /api/embed: {resp.text[:200]}"
        ) from exc

    if len(vectors) != expected_count:
        raise EmbeddingError(
            f"Expected {expected_count} embeddings from '{settings.embedding_model}', got {len(vectors)}."
        )
    for vec in vectors:
        if len(vec) != settings.embedding_dim:
            raise EmbeddingError(
                f"{settings.embedding_model} returned {len(vec)} dimensions, "
                f"but the database expects {settings.embedding_dim}."
            )
    return vectors


def _embed(texts: list[str], timeout: float = 300.0) -> list[list[float]]:
    if not texts:
        return []
    url = f"{settings.local_llm_base_url.rstrip('/')}/api/embed"
    try:
        resp = _get_client().post(
            url,
            json={"model": settings.embedding_model, "input": texts},
            timeout=timeout,
        )
    except httpx.ConnectError as exc:
        raise EmbeddingError(
            f"Cannot reach Ollama at {settings.local_llm_base_url}. Is Ollama running?"
        ) from exc
    except httpx.TimeoutException as exc:
        raise EmbeddingError(
            f"Timed out after {timeout:.0f}s waiting for Ollama at {settings.local_llm_base_url}."
        ) from exc
    except httpx.HTTPError as exc:
        raise EmbeddingError(f"HTTP error talking to Ollama: {exc}") from exc
    return _parse_response(resp, len(texts))


async def _aembed(texts: list[str], timeout: float = 300.0) -> list[list[float]]:
    if not texts:
        return []
    url = f"{settings.local_llm_base_url.rstrip('/')}/api/embed"
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                url,
                json={"model": settings.embedding_model, "input": texts},
            )
    except httpx.ConnectError as exc:
        raise EmbeddingError(
            f"Cannot reach Ollama at {settings.local_llm_base_url}. Is Ollama running?"
        ) from exc
    except httpx.TimeoutException as exc:
        raise EmbeddingError(
            f"Timed out after {timeout:.0f}s waiting for Ollama at {settings.local_llm_base_url}."
        ) from exc
    except httpx.HTTPError as exc:
        raise EmbeddingError(f"HTTP error talking to Ollama: {exc}") from exc
    return _parse_response(resp, len(texts))


def embed_documents(texts: list[str], batch_size: int = 32) -> list[list[float]]:
    doc_prefix, _ = _prefixes()
    out: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = [doc_prefix + t for t in texts[i : i + batch_size]]
        out.extend(_embed(batch))
    return out


def embed_query(text: str) -> list[float]:
    _, query_prefix = _prefixes()
    return _embed([query_prefix + text])[0]


async def aembed_query(text: str) -> list[float]:
    """Async query embedding for FastAPI routes (avoids blocking the event loop)."""
    _, query_prefix = _prefixes()
    return (await _aembed([query_prefix + text]))[0]


def to_pgvector(vec: list[float]) -> str:
    """Format a vector as a pgvector text literal, e.g. '[0.1,0.2]'."""
    return "[" + ",".join(f"{x:.7f}" for x in vec) + "]"
