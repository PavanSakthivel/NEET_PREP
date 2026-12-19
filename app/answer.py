"""Single entry point for answering a student question: route, then call the track.

    from app.answer import answer
    result = answer(conn, "Which reagent is used in Clemmensen reduction?", subject="chemistry")
    result.track, result.label, result.selected_option, result.citations

Track B (computation) is not wired in yet: numerical questions get Track A's numerical refusal,
marked track="B". When Track B's router lands, replace that branch.
"""
from __future__ import annotations

from collections.abc import Callable

from app.router import route_question
from app.services.llm import LLMClient, OllamaClient
from app.tracks import recall
from app.tracks.concept import answer_concept
from app.tracks.concept_table import ReactionTable
from app.tracks.recall import AnswerResult, Mode


def answer(
    conn,
    question: str,
    *,
    options: dict[str, str] | None = None,
    subject: str | None = None,
    mode: Mode = "simple",
    k: int = 5,
    llm: LLMClient | None = None,
    retriever: Callable[..., list[dict]] | None = None,
    table: ReactionTable | None = None,
    reasoning: bool = False,
    temperature: float = 0.0,
    seed: int | None = None,
) -> AnswerResult:
    client = llm or OllamaClient()
    if not recall._has_options(options):
        question, options = recall.split_inline_options(question)
    route = route_question(question, options, subject, table=table)
    if route.track == "C":
        return answer_concept(
            conn, question, route=route, options=options, subject=subject, mode=mode, k=k,
            llm=client, retriever=retriever, table=table, reasoning=reasoning,
            temperature=temperature, seed=seed,
        )
    result = recall.answer_question(
        conn, question, options=options, subject=subject, mode=mode, k=k, llm=client,
        retriever=retriever, reasoning=reasoning, temperature=temperature, seed=seed,
    )
    result.track = route.track
    return result
