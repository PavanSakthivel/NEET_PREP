"""Track A answer layer: Cited Q&A grounded strictly in retrieved NCERT passages.

Flow:
  1. Strip MCQ option labels (keeping all option text) for hybrid_search().
  2. Retrieve top-k NCERT passages using the single shared retrieval stack. The subject, if
     known, is only a SOFT boost on the fused score: NCERT often answers a question in another
     subject's book, so it is never a hard filter.
  3. Prompt the LLM (keeping option labels (A)-(D) when present) to answer ONLY
     from the retrieved passages, cite passage numbers [1]..[k], or refuse with
     "Not covered in NCERT".
  4. Resolve cited passage numbers directly from retrieved chunk metadata so
     chapter/section/page citations can never be hallucinated.
"""
from __future__ import annotations

import json
import re
from typing import Callable, Literal

from pydantic import BaseModel, Field, ValidationError

from app.services.llm import LLMClient, OllamaClient
from app.services.retrieval import hybrid_search

Mode = Literal["simple", "crunch"]
OptionLetter = Literal["A", "B", "C", "D"]

NOT_COVERED_MSG = "Not covered in NCERT."
ERROR_MSG = "Sorry, I could not produce a reliable answer. Please try again."

# Soft subject preference. Fused RRF scores are ~0.014-0.033, so 0.004 lets a same-subject chunk
# overtake a few ranks of other-subject chunks without hiding a clearly better cross-subject hit.
SUBJECT_BOOST = 0.004
POOL_MULTIPLIER = 3  # candidates fetched per wanted passage when boosting

# Constrains Ollama's output. Key order matters: the model writes its reasoning ("answer")
# BEFORE committing to a letter, which helps a 7B model on MCQs.
_RESPONSE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "selected_option": {
            "anyOf": [{"type": "string", "enum": ["A", "B", "C", "D"]}, {"type": "null"}]
        },
        "cited_passages": {"type": "array", "items": {"type": "integer"}},
        "covered": {"type": "boolean"},
    },
    "required": ["answer", "selected_option", "cited_passages", "covered"],
}

# Matches MCQ option labels like "(A)", "(B)", "A)", "(a)" without eating option text
# or multi-statement stem labels like "A. Spermatogonia...".
# "Assertion (A): ..." is a statement label, not an option label, so a following colon is skipped.
_OPTION_LABEL_RE = re.compile(r"(?:^|(?<=\s))(?:\([A-Da-d]\)|[A-Da-d]\))(?!\s*:)\s*")
_HAS_OPT_A_RE = re.compile(r"(?:^|\s)(?:\([Aa]\)|[Aa]\))(?!\s*:)\s+\S")
_HAS_OPT_B_RE = re.compile(r"(?:^|\s)(?:\([Bb]\)|[Bb]\))(?!\s*:)\s+\S")
_OPTION_LETTER_RE = re.compile(r"^\s*\(?([A-Da-d])\)?(?:\s|$|[.):\-])")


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


class _LLMPayload(BaseModel):
    covered: bool
    selected_option: str | None = None
    answer: str
    cited_passages: list[int] = Field(default_factory=list)


def strip_option_labels(text: str) -> str:
    """Remove MCQ option labels like (A), (B), (C), (D) while keeping all option text."""
    cleaned = _OPTION_LABEL_RE.sub(" ", text)
    return re.sub(r"\s+", " ", cleaned).strip()


def build_search_query(question: str, options: dict[str, str] | None = None) -> str:
    """Construct the label-free search query from a question and optional A-D options."""
    if options:
        ordered = [options[k].strip() for k in ("A", "B", "C", "D") if options.get(k)]
        if ordered:
            return re.sub(r"\s+", " ", f"{question.strip()} {' / '.join(ordered)}").strip()
    return strip_option_labels(question)


def format_prompt_question(question: str, options: dict[str, str] | None = None) -> str:
    """Format the question for the LLM prompt, preserving (A)-(D) labels for MCQs."""
    stem = question.strip()
    if not options:
        return stem
    lines = [stem, "", "Options:"]
    for letter in ("A", "B", "C", "D"):
        if letter in options and options[letter].strip():
            lines.append(f"({letter}) {options[letter].strip()}")
    return "\n".join(lines)


def _is_mcq(question: str, options: dict[str, str] | None) -> bool:
    if options and any(options.get(k) for k in ("A", "B", "C", "D")):
        return True
    return bool(_HAS_OPT_A_RE.search(question) and _HAS_OPT_B_RE.search(question))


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


def _build_system_prompt(mode: Mode, is_mcq: bool) -> str:
    style = (
        "Write a clear, concise explanation in 2 to 4 sentences."
        if mode == "simple"
        else "Write ultra-brief exam-revision bullet points (2 to 3 short bullets, high yield)."
    )
    mcq_rule = (
        "This is a multiple-choice question with options (A), (B), (C), and (D). "
        "In \"answer\", first check the options against the passages, then state which one is correct. "
        "Set \"selected_option\" to that single letter (\"A\", \"B\", \"C\", or \"D\"). "
        "Watch out for negative phrasing such as 'incorrect', 'not', or 'except'."
        if is_mcq
        else "This is an open-ended question, so set \"selected_option\" to null."
    )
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
        "\"answer\" (string), \"selected_option\" (\"A\"|\"B\"|\"C\"|\"D\"|null), "
        "\"cited_passages\" (list of integers), \"covered\" (boolean)."
    )


def _normalize_option(raw: str | None) -> OptionLetter | None:
    if not raw:
        return None
    m = _OPTION_LETTER_RE.match(raw)
    if not m:
        return None
    letter = m.group(1).upper()
    if letter in ("A", "B", "C", "D"):
        return letter  # type: ignore[return-value]
    return None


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


def _boost_subject(passages: list[dict], subject: str | None, k: int) -> list[dict]:
    """Top-k of `passages`, nudging chunks from `subject` up by SUBJECT_BOOST (soft preference)."""
    if not subject:
        return passages[:k]
    ranked = sorted(
        passages,
        # score is a Postgres numeric, i.e. Decimal in psycopg: convert before adding a float
        key=lambda r: float(r.get("score") or 0.0) + (SUBJECT_BOOST if r.get("subject") == subject else 0.0),
        reverse=True,
    )
    return ranked[:k]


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
) -> AnswerResult:
    """Answer a NEET question strictly from top-k retrieved NCERT passages with citations."""
    client = llm or OllamaClient()
    search_fn = retriever or hybrid_search
    search_query = build_search_query(question, options)
    # Never hard-filter by subject. With a subject, over-fetch unfiltered and softly re-rank.
    pool_k = k * POOL_MULTIPLIER if subject else k
    passages = _boost_subject(search_fn(conn, search_query, subject=None, k=pool_k), subject, k)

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
    messages = [
        {"role": "system", "content": _build_system_prompt(mode, is_mcq)},
        {
            "role": "user",
            "content": f"NCERT Passages:\n{format_passages(passages)}\n\nQuestion:\n{prompt_q}",
        },
    ]

    payload: _LLMPayload | None = None
    last_err: Exception | None = None
    raw_reply = ""
    for attempt in range(2):
        call_messages = messages if attempt == 0 else messages + [
            {"role": "assistant", "content": raw_reply},
            {
                "role": "user",
                "content": (
                    "Your reply was not valid JSON matching the required schema. "
                    "Reply ONLY with a JSON object having keys, in this order: answer, "
                    "selected_option, cited_passages, covered."
                ),
            },
        ]
        raw_reply = client.chat(
            call_messages, json_mode=True, temperature=0.1, json_schema=_RESPONSE_SCHEMA
        )
        try:
            data = _extract_json_object(raw_reply)
            payload = _LLMPayload.model_validate(data)
            break
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            last_err = exc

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
            answer=payload.answer.strip() or NOT_COVERED_MSG,
            selected_option=None,
            citations=[],
            retrieved_passages=passages,
            search_query=search_query,
            mode=mode,
            model=client.model,
            valid_json=True,
        )

    citations = _resolve_citations(payload.cited_passages, passages)
    selected = _normalize_option(payload.selected_option) if is_mcq else None
    warning = None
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
        )
    if is_mcq and selected is None:
        warning = "Model answered an MCQ without returning a valid option letter (A-D)."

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
        warning=warning,
    )
