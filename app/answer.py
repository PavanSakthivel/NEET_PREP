"""Single entry point for answering a student question: route, then call the track.

    from app.answer import answer
    result = answer(conn, "Which reagent is used in Clemmensen reduction?", subject="chemistry")
    result.track, result.label, result.selected_option, result.citations

Track B's solver sees every question first. It is plain code (no LLM, no database) and solves only
when it recognises the quantity asked for and can assign every number, so theory questions pass
through it untouched. A calculation it cannot solve is refused, never given to a language model.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from app.router import route_question
from app.services.llm import LLMClient, OllamaClient
from app.tracks import recall
from app.tracks.concept import answer_concept
from app.tracks.concept_table import ReactionTable
from app.tracks.numerical import is_numerical_question
from app.tracks.recall import AnswerResult, Mode
from app.tracks.track_b.parser import MEASURE, normalize, read_molar
from app.tracks.track_b.solver import solve_numerical_question

NOT_COMPUTED_MSG = (
    "This is a calculation question that I can't work out reliably yet, so I won't guess."
)


# With two or more measurements in the question, this asks for a calculation.
_ASKS_VALUE = re.compile(r"\b(?:find|calculate|compute|determine|what (?:is|will be|volume|mass)|how (?:much|many))\b", re.I)

# Wording that makes "0.5 M" a concentration rather than a multiple of a mass M.
_CHEMISTRY = re.compile(
    r"\b(?:solutions?|solute|molarity|concentrations?|dilut\w+|neutrali[sz]\w+|titrat\w+|acids?|pH|"
    r"HCl|HNO3|H2SO4|NaOH|KOH|NaCl)\b"
)


def answer_numerical(
    question: str, options: dict[str, str] | None = None, *, mode: Mode = "simple"
) -> AnswerResult | None:
    """Track B's answer or refusal, or None if this is not a calculation question.

    The caller's subject is not passed on: the solver would refuse a calculation filed under the
    wrong subject, and it does not need the hint."""
    reply = solve_numerical_question(question, options)
    common = dict(mode=mode, model="track-b", track="B", method="computed")
    if reply["status"] == "solved":
        result = reply["result"]
        ref = result["ncert_reference"]
        return AnswerResult(
            covered=True,
            answer="\n".join(result["steps"]),
            selected_option=reply["selected_option"],
            label="computed",
            # No citation: no reviewer has tied these formulas to an NCERT page yet.
            warning=None if ref["verified"] else (
                f"Formula from NCERT {ref['subject'].title()} Class {ref['class']}, "
                f"{ref['chapter']} (page not checked by a reviewer)."
            ),
            **common,
        )
    # The solver knows the quantity asked for, and the question gives measurements, but something
    # is missing or unclear: still a calculation, even if the keyword guard misses it.
    text = normalize(question)
    if _CHEMISTRY.search(text):
        text = read_molar(text)  # "0.5 M" is a measurement here; in "mass 2M" it is not
    measurements = len(MEASURE.findall(text))
    recognised = measurements and reply["status"] != "unsupported"
    asks_for_a_value = measurements >= 2 and _ASKS_VALUE.search(question)
    if recognised or asks_for_a_value or is_numerical_question(question, options):
        return AnswerResult(
            covered=False,
            answer=f"{NOT_COMPUTED_MSG}\nReason: {reply['reason']}.",
            warning=f"numerical_question | {reply['status']}",
            **common,
        )
    return None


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
    if not recall._has_options(options):
        question, options = recall.split_inline_options(question)
    computed = answer_numerical(question, options, mode=mode)
    if computed is not None:
        return computed
    client = llm or OllamaClient()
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
    return result
