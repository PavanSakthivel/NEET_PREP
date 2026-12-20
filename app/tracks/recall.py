"""Track A answer layer: Cited Q&A grounded strictly in retrieved NCERT passages.

Flow:
  1. Build the search query from the stem plus all option texts, with no labels. A question
     typed with inline options "(A) .. (D) .." (or "(1) .. (4) ..") is split into stem + options.
  2. Retrieve top-k NCERT passages using the single shared retrieval stack. The subject, if
     known, is only a SOFT boost on the fused score: NCERT often answers a question in another
     subject's book, so it is never a hard filter.
  3. Prompt the LLM to answer ONLY from the retrieved passages, cite passage numbers [1]..[k],
     or refuse with "Not covered in NCERT". Options are shown NUMBERED (1)-(4), as on the real
     NEET paper, because stems often label statements A-E or (a)-(d) and lettered options
     collide with them. The chosen number is mapped back to A-D. An optional "reasoning" field
     (off by default: on qwen2.5:7b it lowered accuracy and doubled latency) can come first.
  4. An MCQ answer with no valid option number gets one repair request; if it still has none,
     it is returned as not covered rather than as an explanation with no choice.
  5. Questions that need steps, not lookup (physics concepts, genetic crosses, "what would happen
     if"), are first worked through (`_worked_answer`): the model copies the deciding NCERT
     sentence, reasons briefly and must pick an option. Code checks that the sentence really is in
     a retrieved passage and cites that passage; if it is not, steps 3-4 run as usual. Plain
     recall questions do not get this: in tests it turned correct refusals into wrong answers.
  6. Resolve cited passage numbers directly from retrieved chunk metadata so
     chapter/section/page citations can never be hallucinated.
"""
from __future__ import annotations

import json
import re
from typing import Callable, Literal

from pydantic import BaseModel, Field, ValidationError
from rapidfuzz import fuzz

from app.config import settings
from app.services.llm import LLMClient, OllamaClient
from app.tracks.numerical import NUMERICAL_MSG, is_numerical_question
from app.services.retrieval import (
    POOL_MULTIPLIER,
    SUBJECT_BOOST,
    boost_subject,
    hybrid_search,
)

Mode = Literal["simple", "crunch"]
OptionLetter = Literal["A", "B", "C", "D"]

NOT_COVERED_MSG = "Not covered in NCERT."
ERROR_MSG = "Sorry, I could not produce a reliable answer. Please try again."
NO_OPTION_MSG = "I could not pick an option for this question from the NCERT passages."

# Re-exported alias for callers/tests referencing recall._boost_subject.
_boost_subject = boost_subject

LETTERS = ("A", "B", "C", "D")
NUM_TO_LETTER = {"1": "A", "2": "B", "3": "C", "4": "D"}


def _response_schema(is_mcq: bool, reasoning: bool) -> dict:
    """JSON schema Ollama constrains the output to. Key order matters: the model writes its
    reasoning and explanation BEFORE committing to an option number."""
    text: dict = {"type": "string"}
    if settings.local_llm_max_answer_chars is not None:
        text["maxLength"] = settings.local_llm_max_answer_chars
    props: dict = {}
    if is_mcq and reasoning:
        props["reasoning"] = dict(text)
    props["answer"] = dict(text)
    props["selected_option"] = (
        {"anyOf": [{"type": "string", "enum": ["1", "2", "3", "4"]}, {"type": "null"}]}
        if is_mcq
        else {"type": "null"}
    )
    props["cited_passages"] = {"type": "array", "items": {"type": "integer"}}
    props["covered"] = {"type": "boolean"}
    return {"type": "object", "properties": props, "required": list(props)}


# Matches MCQ option labels like "(A)", "(B)", "A)", "(a)" without eating option text
# or multi-statement stem labels like "A. Spermatogonia...".
# "Assertion (A): ..." is a statement label, not an option label, so a following colon is skipped.
_OPTION_LABEL_RE = re.compile(r"(?:^|(?<=\s))(?:\([A-Da-d]\)|[A-Da-d]\))(?!\s*:)\s*")
_OPTION_NUM_RE = re.compile(r"^\s*(?:option\s*)?\(?([1-4])\)?(?:\s|$|[.):\-])", re.I)


def _inline_options_re(labels: tuple[str, str, str, str], *, open_paren: bool = True) -> re.Pattern:
    # Greedy stem, so the LAST "(A) .. (B) .. (C) .. (D)" (or "A) .. D)") run is taken as options.
    a, b, c, d = (re.escape(f"({x})" if open_paren else f"{x})") for x in labels)
    return re.compile(rf"^(?P<stem>.*\S)\s+{a}\s*(?P<A>.+?)\s+{b}\s*(?P<B>.+?)\s+{c}\s*(?P<C>.+?)\s+{d}\s*(?P<D>.+?)\s*$", re.S)


# Uppercase first: "(a)-(d)" in a stem usually labels statements, with options "(A)-(D)" after it.
_INLINE_OPTION_RES = [
    _inline_options_re(tuple("ABCD"), open_paren=True),
    _inline_options_re(tuple("1234"), open_paren=True),
    _inline_options_re(tuple("ABCD"), open_paren=False),
    _inline_options_re(tuple("1234"), open_paren=False),
    _inline_options_re(tuple("abcd"), open_paren=True),
]


class Citation(BaseModel):
    passage_num: int
    chunk_id: int | None = None
    subject: str
    class_level: int
    chapter_code: str
    chapter_title: str
    section_title: str | None = None
    page_number: int

    def format_short(self) -> str:
        sec = f" > {self.section_title}" if self.section_title else ""
        return (
            f"NCERT {self.subject.title()} Class {self.class_level}, "
            f"{self.chapter_title}{sec}, p. {self.page_number}"
        )


class AnswerResult(BaseModel):
    covered: bool
    answer: str
    selected_option: OptionLetter | None = None
    citations: list[Citation] = Field(default_factory=list)
    retrieved_passages: list[dict] = Field(default_factory=list)
    search_query: str = ""
    mode: Mode = "simple"
    model: str = ""
    valid_json: bool = True
    warning: str | None = None
    reasoning: str = ""  # the model's statement/option check (MCQs only); for debugging, not shown
    track: Literal["A", "B", "C"] = "A"
    # How the answer was produced: an LLM answer with citations, statement verdicts with the
    # option picked in code, a Track C table lookup, or a Track B calculation (no LLM in either).
    method: Literal["cited_llm", "statement_check", "table_lookup", "computed"] = "cited_llm"
    # How far the answer can be trusted (shown to the student):
    #   ai_assisted            LLM answer grounded in cited NCERT passages (default)
    #   table_verified         answered in code from a reviewer-verified Track C table row
    #   table_unreviewed       answered in code from a Track C row not yet reviewed
    #   ai_unverified          LLM answer to a "product of this compound" question (out of MVP
    #                          scope for verification; shown with an explicit warning)
    #   computed               calculated in code by Track B from a fixed formula
    label: str = "ai_assisted"

    def unique_citations(self) -> list[Citation]:
        """Deduplicate citations that point to the same chapter, section, and page for display."""
        seen: set[tuple[str, str | None, int]] = set()
        out: list[Citation] = []
        for c in self.citations:
            key = (c.chapter_code, c.section_title, c.page_number)
            if key not in seen:
                seen.add(key)
                out.append(c)
        return out


class _LLMPayload(BaseModel):
    reasoning: str = ""
    covered: bool
    selected_option: str | int | None = None
    answer: str
    cited_passages: list[int] = Field(default_factory=list)


def strip_option_labels(text: str) -> str:
    """Remove MCQ option labels like (A), (B), (C), (D) while keeping all option text."""
    cleaned = _OPTION_LABEL_RE.sub(" ", text)
    return re.sub(r"\s+", " ", cleaned).strip()


def split_inline_options(question: str) -> tuple[str, dict[str, str] | None]:
    """Split "stem (A) x (B) y (C) z (D) w" (or (1)-(4), or (a)-(d)) into (stem, {A..D}).
    Returns (question, None) unless all four labels appear in order."""
    text = question.strip()
    for rx in _INLINE_OPTION_RES:
        m = rx.match(text)
        if m:
            return m.group("stem").strip(), {k: m.group(k).strip() for k in LETTERS}
    return text, None


def _has_options(options: dict[str, str] | None) -> bool:
    return bool(options) and any((options.get(k) or "").strip() for k in LETTERS)


def build_search_query(question: str, options: dict[str, str] | None = None) -> str:
    """Search query = stem plus ALL option texts, with no labels. Free text without a full
    A-D option set is left as typed, so "Vitamin (A)" keeps its "(A)"."""
    if not _has_options(options):
        question, options = split_inline_options(question)
    if _has_options(options):
        ordered = [options[k].strip() for k in LETTERS if (options.get(k) or "").strip()]
        return re.sub(r"\s+", " ", f"{question.strip()} {' / '.join(ordered)}").strip()
    return re.sub(r"\s+", " ", question).strip()


def format_prompt_question(question: str, options: dict[str, str] | None = None) -> str:
    """Format the question for the LLM. Options are numbered (1)-(4), never lettered, so they
    cannot be confused with statement labels (A, B, C... or (a), (b)...) inside the stem."""
    stem = question.strip()
    if not _has_options(options):
        return stem
    lines = [stem, "", "Options:"]
    for num, letter in zip("1234", LETTERS):
        if (options.get(letter) or "").strip():
            lines.append(f"({num}) {options[letter].strip()}")
    return "\n".join(lines)


def _is_mcq(question: str, options: dict[str, str] | None) -> bool:
    if _has_options(options):
        return True
    return split_inline_options(question)[1] is not None


def format_passages(passages: list[dict]) -> str:
    """Render retrieved NCERT chunks as numbered passages [1]..[k]."""
    blocks: list[str] = []
    for i, r in enumerate(passages, start=1):
        sec = f" > {r['section_title']}" if r.get("section_title") else ""
        header = (
            f"[{i}] NCERT {r['subject'].title()} Class {r['class_level']}, "
            f"{r['chapter_title']}{sec}, p. {r['page_number']}"
        )
        blocks.append(f"{header}\n{r['content'].strip()}")
    return "\n\n".join(blocks)


def _build_system_prompt(mode: Mode, is_mcq: bool, reasoning: bool = True) -> str:
    style = (
        "Write a clear, concise explanation in 2 to 4 sentences."
        if mode == "simple"
        else "Write ultra-brief exam-revision bullet points (2 to 3 short bullets, high yield)."
    )
    if is_mcq:
        check = (
            "First, in \"reasoning\": if the question lists statements or items (A, B, C... or "
            "(a), (b)... or Statement I / Statement II), go through EVERY one and mark it TRUE or "
            "FALSE, naming the passage number that decides it. Otherwise check each option against "
            "the passages. Then work out which option matches. "
            if reasoning
            else "Check the options against the passages. "
        )
        mcq_rule = (
            "This is a multiple-choice question. The options are numbered (1), (2), (3) and (4). "
            "Letters inside the question (A, B, C, D, E or (a), (b), (c), (d)) label statements "
            "or items, NOT options. "
            + check
            + "Set \"selected_option\" to the single correct option NUMBER as a string (\"1\", "
            "\"2\", \"3\" or \"4\"). In \"answer\", explain WHY your chosen option answers the "
            "question based on the passages (do not refer to options by number, and for negative "
            "questions like 'incorrect', 'not', or 'except', explicitly state why that option is "
            "incorrect or does not apply rather than quoting it bare). Make sure \"answer\" and "
            "\"selected_option\" agree."
        )
        keys = (
            ("\"reasoning\" (string), " if reasoning else "")
            + "\"answer\" (string), \"selected_option\" (\"1\"|\"2\"|\"3\"|\"4\"|null), "
        )
    else:
        mcq_rule = "This is an open-ended question, so set \"selected_option\" to null."
        keys = "\"answer\" (string), \"selected_option\" (null), "
    return (
        "You are a NEET UG study assistant strictly grounded in NCERT textbooks.\n"
        "Rules:\n"
        "1. Answer ONLY from the numbered NCERT passages provided by the user. "
        "Do NOT use outside knowledge or facts not supported by those passages.\n"
        "2. If the passages do not contain enough evidence to answer the question reliably, "
        f"set \"answer\": \"{NOT_COVERED_MSG}\", \"selected_option\": null, "
        "\"cited_passages\": [] and \"covered\": false.\n"
        f"3. {mcq_rule}\n"
        f"4. {style}\n"
        "5. In \"cited_passages\", list the integer passage numbers (e.g. [1] or [1, 2]) "
        "that directly support your answer. Never invent passage numbers.\n"
        "6. Reply ONLY as a valid JSON object with these keys, in this order: "
        + keys
        + "\"cited_passages\" (list of integers), \"covered\" (boolean)."
    )


def merge_passages(first: list[dict], rest: list[dict]) -> list[dict]:
    """`first` then `rest`, dropping a retrieved chunk that repeats one already listed (same
    chunk id) so the model never sees the same text under two passage numbers."""
    seen = {p.get("chunk_id") for p in first if p.get("chunk_id") is not None}
    return list(first) + [p for p in rest if p.get("chunk_id") is None or p["chunk_id"] not in seen]


def _normalize_option(raw: str | int | None) -> OptionLetter | None:
    """Map the model's option NUMBER ("2", "(2)", 2, "option 2") to its letter ("B").
    A letter is rejected: letters in the stem label statements, so "C" would be ambiguous."""
    if raw is None or isinstance(raw, bool):
        return None
    m = _OPTION_NUM_RE.match(str(raw))
    return NUM_TO_LETTER[m.group(1)] if m else None  # type: ignore[return-value]


def _extract_json_object(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I).strip()
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise
        obj = json.loads(text[start : end + 1])
    if not isinstance(obj, dict):
        raise ValueError("LLM JSON response must be an object")
    return obj


def _resolve_citations(indices: list[int], passages: list[dict]) -> list[Citation]:
    seen: set[int] = set()
    out: list[Citation] = []
    for idx in indices:
        if not isinstance(idx, int) or idx < 1 or idx > len(passages) or idx in seen:
            continue
        seen.add(idx)
        r = passages[idx - 1]
        out.append(
            Citation(
                passage_num=idx,
                chunk_id=r.get("chunk_id"),
                subject=r["subject"],
                class_level=r["class_level"],
                chapter_code=r["chapter_code"],
                chapter_title=r["chapter_title"],
                section_title=r.get("section_title"),
                page_number=r["page_number"],
            )
        )
    return out


_JSON_REPAIR_MSG = "Your reply was not valid JSON matching the required schema. "
_OPTION_REPAIR_MSG = (
    "You did not choose an option. Reply with the same JSON object, setting \"selected_option\" "
    "to the number of the single correct option: \"1\", \"2\", \"3\" or \"4\"."
)


# A sentence ends at . ! or ? followed by a space (so not inside "1.5"), or at a line break
# (crunch-mode bullets). "..." and common abbreviations do not end one.
_SENTENCE_END_RE = re.compile(
    r"(?<!\.\.)(?<!\be\.g)(?<!\bi\.e)(?<!\bvs)(?<!\bFig)(?<!\bEq)(?<!\bNo)[.!?](?!\.)(?=\s)|\n"
)


def _trim_cut_text(text: str, limit: int | None = None) -> str:
    """Text that reached the length limit stops mid-sentence: end it at the last full sentence,
    or at the last whole word plus "..." if there is none. Shorter text is returned unchanged."""
    limit = limit or settings.local_llm_max_answer_chars
    if limit is None or len(text) < limit:
        return text
    ends = [m.end() for m in _SENTENCE_END_RE.finditer(text)]
    trimmed = text[: ends[-1]].rstrip() if ends else ""
    return trimmed or text.rsplit(None, 1)[0].rstrip(" .") + "..."


def _call_llm(
    client: LLMClient,
    messages: list[dict],
    schema: dict,
    *,
    temperature: float = 0.1,
    seed: int | None = None,
) -> tuple[_LLMPayload | None, str, Exception | None]:
    """One schema-constrained call, with one retry if the reply does not parse."""
    raw_reply = ""
    last_err: Exception | None = None
    extra = {"seed": seed} if seed is not None else {}
    for attempt in range(2):
        call_messages = messages if attempt == 0 else messages + [
            {"role": "assistant", "content": raw_reply},
            {
                "role": "user",
                "content": _JSON_REPAIR_MSG
                + "Reply ONLY with a JSON object having keys, in this order: "
                + ", ".join(schema["properties"])
                + ".",
            },
        ]
        raw_reply = client.chat(
            call_messages,
            json_mode=True,
            temperature=temperature,
            json_schema=schema,
            **extra,
        )
        try:
            payload = _LLMPayload.model_validate(_extract_json_object(raw_reply))
            payload.answer = _trim_cut_text(payload.answer)
            return payload, raw_reply, None
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            last_err = exc
    return None, raw_reply, last_err


# Recall-track questions answered by applying a rule: genetic crosses and hypothetical cases.
_NEEDS_WORKING = re.compile(
    r"\b(?:offspring|progeny|(?:geno|pheno)types?|test cross|(?:is|are|was|were) crossed)\b"
    r"|\bif\b.*\bwould\b|\bwould have\b",
    re.IGNORECASE | re.DOTALL,
)

QUOTE_CHARS, WORKING_CHARS, WORKED_ANSWER_CHARS = 300, 700, 400
MIN_QUOTE_CHARS = 20  # letters and digits only; shorter "quotes" (a bare formula) prove nothing
MIN_QUOTE_MATCH = 90  # rapidfuzz partial ratio: allows a slip in copying, not a paraphrase

_WORKED_PROMPT = (
    "You are a NEET UG tutor grounded in NCERT textbooks. The question is a real exam question "
    "with exactly one correct option. Reply ONLY with a JSON object with these keys, in this order:\n"
    "1. \"quote\": copy, word for word, the one sentence from the numbered passages that does most "
    "to decide the question. If no passage deals with the specific thing asked about, use \"\".\n"
    "2. \"reasoning\": reason step by step, briefly: state the fact or rule, apply it to the case in "
    "the question, then compare with the options. Simple reasoning from the rule (ratios, genetic "
    "crosses, parts of a structure) is allowed, and the wording need not match the passages exactly.\n"
    "3. \"selected_option\": the option that fits best, copied with its number and text. If the question asks for what is "
    "NOT true or incorrect, choose that one.\n"
    "4. \"answer\": one or two sentences explaining why that option is correct, without option numbers.\n"
    "Letters inside the question (A, B, (a), (b)) label statements, not options."
)


def _worked_schema(options: dict[str, str]) -> dict:
    """The model picks "(2) <option text>", not a bare number: with numbers alone it reasoned
    correctly and then wrote the wrong one (NEET 2019 q112)."""
    choices = [
        f"({num}) {options[letter].strip()}"
        for num, letter in zip("1234", LETTERS)
        if (options.get(letter) or "").strip()
    ]
    props = {
        "quote": {"type": "string", "maxLength": QUOTE_CHARS},
        "reasoning": {"type": "string", "maxLength": WORKING_CHARS},
        "selected_option": {"type": "string", "enum": choices},
        "answer": {"type": "string", "maxLength": WORKED_ANSWER_CHARS},
    }
    return {"type": "object", "properties": props, "required": list(props)}


def needs_working(question: str) -> bool:
    return bool(_NEEDS_WORKING.search(question))


def _quoted_passage(quote: str, passages: list[dict]) -> int | None:
    """Number of the passage that really contains `quote`, else None. Case, spacing and
    punctuation are ignored, because PDF text and the model differ on them."""
    squash = lambda t: re.sub(r"[^a-z0-9]+", "", t.lower())  # noqa: E731
    wanted = squash(quote)
    if len(wanted) < MIN_QUOTE_CHARS:
        return None
    best, number = 0.0, None
    for i, p in enumerate(passages, start=1):
        text = squash(p["content"])
        # A passage shorter than the quote would be matched the wrong way round.
        score = fuzz.partial_ratio(wanted, text) if len(text) >= len(wanted) else 0.0
        if score > best:
            best, number = score, i
    return number if best >= MIN_QUOTE_MATCH else None


def _worked_answer(
    client: LLMClient,
    prompt_question: str,
    options: dict[str, str],
    passages: list[dict],
    *,
    temperature: float,
    seed: int | None,
) -> tuple[str, str, OptionLetter, list[Citation]] | None:
    """(answer, reasoning, option, citations), or None when no passage supports the choice or the
    reply is unusable. One call, never retried: the caller falls back to the cited answer."""
    extra = {"seed": seed} if seed is not None else {}
    raw = client.chat(
        [
            {"role": "system", "content": _WORKED_PROMPT},
            {
                "role": "user",
                "content": f"NCERT Passages:\n{format_passages(passages)}\n\nQuestion:\n{prompt_question}",
            },
        ],
        json_mode=True,
        temperature=temperature,
        json_schema=_worked_schema(options),
        **extra,
    )
    try:
        reply = _extract_json_object(raw)
    except (json.JSONDecodeError, ValueError):
        return None
    option = _normalize_option(reply.get("selected_option"))
    answer = _trim_cut_text(str(reply.get("answer") or "").strip(), WORKED_ANSWER_CHARS)
    number = _quoted_passage(str(reply.get("quote") or ""), passages)
    if option is None or number is None or not answer:
        return None
    reasoning = str(reply.get("reasoning") or "").strip()
    return answer, reasoning, option, _resolve_citations([number], passages)


def _refusal_note(model_text: str) -> str | None:
    """A refusal always shows NOT_COVERED_MSG. Whatever the model wrote alongside it is not
    grounded (e.g. "Metformin belongs to the Biguanides drug class" with covered=false), so it
    is kept for debugging only, never shown as the answer."""
    text = (model_text or "").strip()
    if not text or text.rstrip(".").lower() == NOT_COVERED_MSG.rstrip(".").lower():
        return None
    return f"Model refused; its uncited text was hidden: {text[:200]!r}"


def answer_question(
    conn,
    question: str,
    *,
    options: dict[str, str] | None = None,
    subject: str | None = None,
    mode: Mode = "simple",
    k: int = 5,
    llm: LLMClient | None = None,
    retriever: Callable[..., list[dict]] | None = None,
    reasoning: bool = False,
    temperature: float = 0.1,
    seed: int | None = None,
    extra_passages: list[dict] | None = None,
    work_first: bool | None = None,
) -> AnswerResult:
    """Answer a NEET question strictly from top-k retrieved NCERT passages with citations.
    `options` is {"A": .., "D": ..}; if omitted, inline "(A) .. (D) .." options are parsed out.
    `reasoning=True` adds a per-statement check before the choice (off by default; for A/B tests).
    `extra_passages` (Track C) are shown first, before the retrieved passages; each needs the
    same citation fields as a retrieved chunk (subject, class_level, chapter_code, ...).
    `work_first` works an MCQ through before the normal cited answer (see step 5 above); None
    decides from the question text."""
    client = llm or OllamaClient()
    if not _has_options(options):
        question, options = split_inline_options(question)
    if is_numerical_question(question, options):
        # Plan rule: never trust LLM arithmetic. Calculations belong to Track B (code computes).
        return AnswerResult(
            covered=False,
            answer=NUMERICAL_MSG,
            selected_option=None,
            citations=[],
            retrieved_passages=[],
            search_query="",
            mode=mode,
            model=client.model,
            valid_json=True,
            warning="numerical_question",
        )
    search_fn = retriever or hybrid_search
    search_query = build_search_query(question, options)
    # Never hard-filter by subject. With a subject, over-fetch unfiltered and softly re-rank.
    pool_k = k * POOL_MULTIPLIER if subject else k
    passages = boost_subject(search_fn(conn, search_query, subject=None, k=pool_k), subject, k)
    if extra_passages:
        passages = merge_passages(extra_passages, passages)

    if not passages:
        return AnswerResult(
            covered=False,
            answer=NOT_COVERED_MSG,
            selected_option=None,
            citations=[],
            retrieved_passages=[],
            search_query=search_query,
            mode=mode,
            model=client.model,
            valid_json=True,
            warning="No NCERT passages retrieved.",
        )

    is_mcq = _is_mcq(question, options)
    prompt_q = format_prompt_question(question, options)
    if is_mcq and (needs_working(question) if work_first is None else work_first):
        worked = _worked_answer(client, prompt_q, options, passages, temperature=temperature, seed=seed)
        if worked is not None:
            answer, working, option, cites = worked
            return AnswerResult(
                covered=True,
                answer=answer,
                selected_option=option,
                citations=cites,
                retrieved_passages=passages,
                search_query=search_query,
                mode=mode,
                model=client.model,
                reasoning=working,
            )

    messages = [
        {"role": "system", "content": _build_system_prompt(mode, is_mcq, reasoning)},
        {
            "role": "user",
            "content": f"NCERT Passages:\n{format_passages(passages)}\n\nQuestion:\n{prompt_q}",
        },
    ]

    schema = _response_schema(is_mcq, reasoning)
    payload, raw_reply, last_err = _call_llm(
        client, messages, schema, temperature=temperature, seed=seed
    )
    if payload is None:
        return AnswerResult(
            covered=False,
            answer=ERROR_MSG,
            selected_option=None,
            citations=[],
            retrieved_passages=passages,
            search_query=search_query,
            mode=mode,
            model=client.model,
            valid_json=False,
            warning=f"Invalid structured output from {client.model}: {last_err}",
        )

    if not payload.covered:
        return AnswerResult(
            covered=False,
            answer=NOT_COVERED_MSG,
            selected_option=None,
            citations=[],
            retrieved_passages=passages,
            search_query=search_query,
            mode=mode,
            model=client.model,
            valid_json=True,
            warning=_refusal_note(payload.answer),
            reasoning=payload.reasoning.strip(),
        )

    citations = _resolve_citations(payload.cited_passages, passages)
    selected = _normalize_option(payload.selected_option) if is_mcq else None
    if is_mcq and citations and selected is None:
        # One targeted repair: ask only for the missing option number.
        first_option = payload.selected_option
        repair, _, _ = _call_llm(
            client,
            messages + [
                {"role": "assistant", "content": raw_reply},
                {"role": "user", "content": _OPTION_REPAIR_MSG},
            ],
            schema,
            temperature=temperature,
            seed=seed,
        )
        repaired = _normalize_option(repair.selected_option) if repair else None
        if repair is not None and repair.covered and repaired is not None:
            repaired_cites = _resolve_citations(repair.cited_passages, passages)
            payload, selected = repair, repaired
            citations = repaired_cites or citations
        elif repair is not None and not repair.covered:
            return AnswerResult(
                covered=False,
                answer=NOT_COVERED_MSG,
                selected_option=None,
                citations=[],
                retrieved_passages=passages,
                search_query=search_query,
                mode=mode,
                model=client.model,
                valid_json=True,
                warning=_refusal_note(repair.answer),
                reasoning=repair.reasoning.strip() or payload.reasoning.strip(),
            )
        else:
            return AnswerResult(
                covered=False,
                answer=NO_OPTION_MSG,
                selected_option=None,
                citations=[],
                retrieved_passages=passages,
                search_query=search_query,
                mode=mode,
                model=client.model,
                valid_json=True,
                warning=(
                    f"Model gave no valid option number (1-4), even after a repair request: "
                    f"{first_option!r}. Model said: {payload.answer.strip()[:200]!r}"
                ),
                reasoning=payload.reasoning.strip(),
            )
    if not citations:
        # Cite or say "not covered": an answer with no valid citation is not shown as covered.
        return AnswerResult(
            covered=False,
            answer=NOT_COVERED_MSG,
            selected_option=None,
            citations=[],
            retrieved_passages=passages,
            search_query=search_query,
            mode=mode,
            model=client.model,
            valid_json=True,
            warning=(
                "Model answered without citing any valid retrieved passage, so it was treated "
                f"as not covered. Model said: {payload.answer.strip()[:200]!r} "
                f"(option={payload.selected_option!r})"
            ),
            reasoning=payload.reasoning.strip(),
        )

    return AnswerResult(
        covered=True,
        answer=payload.answer.strip(),
        selected_option=selected,
        citations=citations,
        retrieved_passages=passages,
        search_query=search_query,
        mode=mode,
        model=client.model,
        valid_json=True,
        warning=None,
        reasoning=payload.reasoning.strip(),
    )
