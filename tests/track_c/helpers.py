"""Shared fakes for Track C tests: no database, Ollama or network needed."""
from __future__ import annotations

import json


class FakeLLM:
    """Returns queued replies in order (the last one repeats) and records every call."""

    def __init__(self, *replies: str, model: str = "fake") -> None:
        self.model = model
        self.replies = list(replies)
        self.calls: list[dict] = []

    def chat(self, messages, *, json_mode=False, temperature=0.1, seed=None, json_schema=None):
        self.calls.append({"messages": messages, "json_schema": json_schema, "seed": seed})
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def chunk(i: int, subject: str = "chemistry", content: str | None = None) -> dict:
    return {
        "chunk_id": 1000 + i, "subject": subject, "class_level": 12, "chapter_code": "lech203",
        "chapter_title": "Aldehydes, Ketones and Carboxylic Acids", "section_title": "8.4 Chemical Reactions",
        "page_number": 238 + i, "content": content or f"retrieved passage {i}", "score": 0.03,
    }


def retriever_of(passages: list[dict]):
    seen: dict = {}

    def retriever(conn, q, subject=None, k=5):
        seen.update(q=q, subject=subject, k=k)
        return passages[:k]

    retriever.seen = seen  # type: ignore[attr-defined]
    return retriever


def answer_json(option: str | None = "1", cited=(1,), covered=True, answer="because") -> str:
    return json.dumps(
        {"answer": answer, "selected_option": option, "cited_passages": list(cited), "covered": covered}
    )


def judgements(*items, explains: str | None = None) -> str:
    body: dict = {"judgements": [{"label": lab, "verdict": v, "passage": p} for lab, v, p in items]}
    if explains is not None:
        body["reason_explains_assertion"] = explains
    return json.dumps(body)
