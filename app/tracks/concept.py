"""Track C answer layer: physics conceptual and organic named-reaction / reagent recall.

  1. Direct lookups are answered IN CODE from the curated table, with no LLM call:
       - "name the reaction": the options are reaction names and the stem's reagents point to
         exactly one of them ("H2, Pd-BaSO4 ... is called" -> Rosenmund reduction);
       - "which reagent": the stem names exactly one reaction and exactly one option contains
         one of its reagents ("Reagent used in Clemmensen reduction" -> Zn-Hg/conc. HCl).
  2. Statement-type questions (Statement I/II, Assertion-Reason, "A, C and D only", "how many",
     "which statement is incorrect") go to the statement handler: the LLM judges each
     statement against passages, code picks the option. If the LLM picks an option of a "which
     statement is correct" question but cites no passage, or cannot judge any statement, step 3
     answers it instead.
  3. Everything else uses Track A's cited answer layer, with the matching table rows shown as
     the first passages, ahead of the retrieved NCERT chunks. Physics conceptual questions
     are worked through step by step first (see app.tracks.recall).

A question asking for the product of a specific compound is still answered through RAG (the
team's decision), but labelled "ai_unverified": the plan excludes product prediction from
verification, so such answers must never look as trustworthy as table answers.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

from app.router import Route
from app.services.llm import LLMClient, OllamaClient
from app.tracks import recall
from app.tracks.concept_table import Reaction, ReactionTable, cue_regex, load_table, squash
from app.tracks.recall import LETTERS, AnswerResult, Mode
from app.tracks.statements import (
    NOTHING_DECIDED,
    UNCITED_OPTION,
    answer_statements,
    parse_statement_question,
)

MANIFEST = Path(__file__).resolve().parents[2] / "data" / "ncert" / "manifest.json"
MAX_TABLE_PASSAGES = 4

UNVERIFIED_PREDICTION_WARNING = (
    "This asks for the product of a specific compound. The answer comes from NCERT passages "
    "but has not been verified; check it against your textbook."
)

_NAME_ASK = re.compile(
    r"\b(?:is|are) (?:called|known as|termed|named|referred to as)\b|\bname of the reaction\b|"
    r"\bwhich (?:named )?reaction\b|\bthe reaction is\b|\bis an example of\b|\bknown as\b",
    re.IGNORECASE,
)
_REAGENT_ASK = re.compile(
    r"\breagents?\b|\bcatalyst\b|\bused in\b|\brequired (?:for|in)\b|\bconditions?\b", re.IGNORECASE
)
_NEGATION = re.compile(r"\b(?:not|except|incorrect|false|wrong|cannot|never)\b", re.IGNORECASE)
_PRODUCT_ASK = re.compile(
    r"\b(?:major |main |final |organic )?products?\b|\bcompound [A-Z]\b|\bgives\b|\bforms?\b",
    re.IGNORECASE,
)
# A specific compound: a condensed formula, or a name built on a carbon-count / parent stem
# (propene, 2-methylpropan-2-ol, ethanal, butan-2-one, acetophenone, phenol, aniline...).
# Class words such as "alkene", "carbylamine" or "plane" do not match.
_FORMULA = re.compile(r"\b(?:C\d*H\d+\w*|CH3\w*|C2H5\w*|C6H5\w*|\w*COOH|\w*CHO)\b")
_COMPOUND_NAME = re.compile(
    r"(?<![A-Za-z])(?:\d+(?:,\d+)*-)?(?:(?:di|tri|tetra)?(?:methyl|ethyl|propyl|chloro|bromo|"
    r"iodo|nitro|amino|hydroxy|cyclo)-?)*"
    r"(?:meth|eth|prop|but|pent|hex|hept|oct|non|dec)(?:-\d+(?:,\d+)*-)?(?:an|en|yn)[a-z0-9,-]*"
    r"|\b(?:benzene|benzaldehyde|benzoic|benzyl\w*|phenol|aniline|toluene|acetophenone|acetone|"
    r"acetaldehyde|acetic|formaldehyde|formic|cyclohex\w+|nitrobenzene|chlorobenzene|anisole|"
    r"cumene|chloroform|glucose)\b",
    re.IGNORECASE,
)


@lru_cache(maxsize=1)
def _chapters() -> dict[str, dict]:
    return {c["chapter_code"]: c for c in json.loads(MANIFEST.read_text("utf-8"))["chapters"]}


def table_passage(row: Reaction) -> dict | None:
    """A Track C table row in the same shape as a retrieved chunk, so Track A's prompt and
    citation code work unchanged. Rows whose page has not been located are skipped."""
    src = row.source
    ch = _chapters().get(src.chapter)
    if ch is None or src.page is None:
        return None
    return {
        "chunk_id": None,
        "table_row": row.id,
        "subject": ch["subject"],
        "class_level": ch["class_level"],
        "chapter_code": src.chapter,
        "chapter_title": ch["chapter_title"],
        "section_title": src.section,
        "page_number": src.page,
        "content": row.as_passage_text(),
    }


def _option_row(table: ReactionTable, text: str) -> Reaction | None:
    row = table.by_name(text)
    if row is not None:
        return row
    found = table.mentioned_in(text)
    return found[0] if len(found) == 1 else None


def _option_has_reagent(row: Reaction, option: str) -> bool:
    opt = squash(option)
    if not opt:
        return False

    if any(squash(x) in opt for x in row.excludes):
        return False
    if any(cue_regex(c).search(option) for c in row.cues):
        return True
    for reagent in row.reagents:
        core = squash(re.sub(r"\(.*?\)", "", reagent))
        # Only "the reagent appears in the option". The reverse ("the option appears in the
        # reagent") let a bare "HCl" match "conc. HCl" of Clemmensen.
        if len(core) >= 3 and core in opt:
            return True
    return False


def direct_lookup(
    question: str, options: dict[str, str] | None, table: ReactionTable
) -> tuple[str, Reaction, str] | None:
    """(option letter, table row, kind) when the answer follows from the table alone."""
    if not options or not all((options.get(k) or "").strip() for k in LETTERS):
        return None
    if _NEGATION.search(question):
        return None

    # "Name the reaction": options are reaction names, stem cues identify exactly one of them.
    option_rows = {k: _option_row(table, options[k]) for k in LETTERS}
    named = {k: r for k, r in option_rows.items() if r is not None}
    # Every option must be a known, distinct row, and the stem must point to exactly one of
    # them. With an unknown option (e.g. "Hofmann isonitrile synthesis") the real answer could
    # be that option while a cue such as CHCl3 also fits a known one (Reimer-Tiemann).
    if (
        len(named) == 4
        and len({r.id for r in named.values()}) == 4
        and _NAME_ASK.search(question)
    ):
        # A reaction the stem names is being compared or described, not asked for ("Which
        # reaction can replace Clemmensen reduction ..."), so it must never be the answer.
        in_stem_ids = {r.id for r in table.mentioned_in(question)}
        stem_ids = {r.id for r in table.cue_matches(question)}
        hits = [k for k, r in named.items() if r.id in stem_ids]
        if len(hits) == 1 and not any(r.id in in_stem_ids for r in named.values()):
            return hits[0], named[hits[0]], "name_the_reaction"

    # "Which reagent": the stem names exactly one reaction; exactly one option has its reagent.
    in_stem = table.mentioned_in(question)
    if len(in_stem) == 1 and _REAGENT_ASK.search(question):
        row = in_stem[0]
        hits = [k for k in LETTERS if _option_has_reagent(row, options[k])]
        if len(hits) == 1:
            return hits[0], row, "which_reagent"
    return None


def is_compound_product_question(question: str) -> bool:
    """A chemistry question asking what a specific compound gives ("major product when propene
    reacts with HBr"), as opposed to a reaction or class ("Clemmensen reduction of ketones")."""
    if not _PRODUCT_ASK.search(question):
        return False
    if _FORMULA.search(question):
        return True
    text = re.sub(r"\bbenzene ring\b", " ", question, flags=re.IGNORECASE)
    return bool(_COMPOUND_NAME.search(text))


def answer_concept(
    conn,
    question: str,
    *,
    route: Route,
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
    table = table or load_table()
    client = llm or OllamaClient()
    if not recall._has_options(options):
        question, options = recall.split_inline_options(question)

    # 1. Direct table lookup: no LLM.
    hit = direct_lookup(question, options, table)
    if hit is not None:
        letter, row, kind = hit
        passage = table_passage(row)
        if passage is not None:
            what = "This is" if kind == "name_the_reaction" else "Reagents:"
            detail = (
                f"{row.name}." if kind == "name_the_reaction" else f"{', '.join(row.reagents)}."
            )
            return AnswerResult(
                covered=True,
                answer=f"{what} {detail}\n{row.as_passage_text()}",
                selected_option=letter,  # type: ignore[arg-type]
                citations=recall._resolve_citations([1], [passage]),
                retrieved_passages=[passage],
                search_query="",
                mode=mode,
                model="track-c-table",
                track="C",
                method="table_lookup",
                label="table_verified" if row.verified else "table_unreviewed",
            )

    # Table rows shown first: those the router found plus any named in the options.
    rows: dict[str, Reaction] = {r.id: r for r in route.reactions}
    for letter in LETTERS:
        if options and (options.get(letter) or "").strip():
            r = _option_row(table, options[letter])
            if r is not None:
                rows.setdefault(r.id, r)
    extra = [p for p in (table_passage(r) for r in list(rows.values())[:MAX_TABLE_PASSAGES]) if p]

    # Physics concept questions need the passage applied to a situation, not just looked up: the
    # model picks better when it works through the case first (slower, one longer LLM reply).
    work_first = True if route.reason == "physics_conceptual" else None

    # 2. Statement-type questions.
    sq = parse_statement_question(question, options)
    fell_back = False
    if sq is not None:
        search_fn = retriever or recall.hybrid_search
        search_query = recall.build_search_query(question, options)
        pool_k = k * recall.POOL_MULTIPLIER if subject else k
        passages = recall.boost_subject(
            search_fn(conn, search_query, subject=None, k=pool_k), subject, k
        )
        passages = recall.merge_passages(extra, passages)
        if not passages:
            return AnswerResult(
                covered=False, answer=recall.NOT_COVERED_MSG, search_query=search_query,
                mode=mode, model=client.model, track="C", warning="No NCERT passages retrieved.",
                method="statement_check",
            )
        checked = answer_statements(
            client, sq, passages, track="C", mode=mode, search_query=search_query,
            temperature=temperature, seed=seed,
        )
        # The checker chose an option but cited no passage, or judged nothing at all: fall through
        # to the cited answer, which must still name a supporting passage or refuse. Any other
        # outcome is final.
        if checked.covered or not (checked.warning or "").startswith((UNCITED_OPTION, NOTHING_DECIDED)):
            return checked
        fell_back = True

    # 3. Cited answer through Track A's layer, table rows first.
    result = recall.answer_question(
        conn,
        question,
        options=options,
        subject=subject,
        mode=mode,
        k=k,
        llm=client,
        retriever=retriever,
        reasoning=reasoning,
        temperature=temperature,
        seed=seed,
        extra_passages=extra,
        work_first=work_first,
    )
    result.track = "C"
    if fell_back:
        note = "cited_answer_after_statement_check"
        result.warning = f"{note} | {result.warning}" if result.warning else note
    if route.reason != "physics_conceptual" and is_compound_product_question(question):
        result.label = "ai_unverified"
        result.warning = (
            f"{result.warning} | {UNVERIFIED_PREDICTION_WARNING}"
            if result.warning
            else UNVERIFIED_PREDICTION_WARNING
        )
    return result
