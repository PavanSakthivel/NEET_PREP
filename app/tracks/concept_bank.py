"""Track C question-bank generation.

Two sources, with the plan's trust labels:

1. Table questions (no LLM). Built from data/track_c/reactions.yaml, so the key is correct by
   construction, the same idea as Track B's templates. Three templates per row:
     name_the_reaction   description (substrate + reagents -> outcome)  ->  which name?
     which_reagent       reaction name                                   ->  which reagents?
     what_outcome        reaction name + substrate                       ->  what is formed?
   Wrong options come from rows in the same category first (real confusion pairs such as
   Clemmensen vs Wolff-Kishner), and a distractor that could also be right (same reagent,
   same outcome) is never used. Label: "verified" only if the row is reviewer-verified.

2. NCERT chunk questions (LLM). The local model writes one conceptual MCQ from one chunk and
   copies the sentence that supports the key. Code checks the draft; then a DIFFERENT model
   (free-tier API) answers it blind from the same chunk. The question is "verified" only if
   every check passes: same answer, the verifier says exactly one option is correct, and both
   supporting quotes are really in the chunk. Otherwise "unverified" (practice only, labelled).

No "predict the product of this compound" questions are generated (plan, Section 5).
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.services.llm import LLMClient
from app.tracks.concept import is_compound_product_question
from app.tracks.concept_table import Reaction, ReactionTable, name_key, squash
from app.tracks.numerical import is_numerical_question
from app.tracks.recall import LETTERS, _extract_json_object

Trust = Literal["verified", "unverified"]


class NcertRef(BaseModel):
    chapter_code: str
    page: int | None = None
    section: str | None = None
    quote: str = ""


class GeneratedMCQ(BaseModel):
    id: str
    track: Literal["C"] = "C"
    source: Literal["table", "ncert_chunk"]
    template: str
    subject: str
    chapter_code: str
    question: str
    options: dict[str, str]
    answer: Literal["A", "B", "C", "D"]
    explanation: str
    distractor_notes: dict[str, str] = Field(default_factory=dict)
    ncert_reference: NcertRef
    trust: Trust
    verification: dict = Field(default_factory=dict)
    table_row: str | None = None
    chunk_index: int | None = None

    def student_view(self) -> dict:
        """What may be sent to the browser before the student answers."""
        return self.model_dump(include={"id", "track", "subject", "chapter_code", "question", "options", "trust"})


def _qid(*parts: object) -> str:
    return "c-" + hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:12]


# ---------------------------------------------------------------- table questions

_KIND_WORD = {"reaction": "reaction", "test": "test", "reagent": "reagent", "rule": "rule", "process": "process"}


def _reagents(row: Reaction) -> str:
    return ", ".join(row.reagents)


def _describe(row: Reaction) -> str:
    cond = f" ({row.conditions})" if row.conditions else ""
    return f"{row.substrate} with {_reagents(row)}{cond} gives {row.product}"


def _overlaps(a: Reaction, b: Reaction) -> bool:
    """True if b's reagents or outcome could also make it a right answer for a."""
    ra = {squash(re.sub(r"\(.*?\)", "", x)) for x in a.reagents}
    rb = {squash(re.sub(r"\(.*?\)", "", x)) for x in b.reagents}
    return bool(ra & rb) or squash(a.product) == squash(b.product)


def _pool(table: ReactionTable, row: Reaction, rng: random.Random) -> list[Reaction]:
    same_cat = [r for r in table.same_category(row)]
    same_kind = [r for r in table.rows if r.kind == row.kind and r.category != row.category and r.id != row.id]
    rest = [r for r in table.rows if r.kind != row.kind and r.id != row.id]
    for group in (same_cat, same_kind, rest):
        rng.shuffle(group)
    return same_cat + same_kind + rest


def _assemble(
    row: Reaction,
    template: str,
    question: str,
    correct: str,
    wrong: list[tuple[str, str]],
    key: str,
    rng: random.Random,
) -> GeneratedMCQ:
    others = [k for k in LETTERS if k != key]
    rng.shuffle(wrong)
    options = {key: correct}
    notes = {}
    for letter, (text, note) in zip(others, wrong, strict=True):
        options[letter] = text
        notes[letter] = note
    trust: Trust = "verified" if row.verified else "unverified"
    return GeneratedMCQ(
        id=_qid("table", row.id, template),
        source="table",
        template=template,
        subject="chemistry",
        chapter_code=row.source.chapter,
        question=question,
        options={k: options[k] for k in LETTERS},
        answer=key,  # type: ignore[arg-type]
        explanation=row.as_passage_text(),
        distractor_notes={k: notes[k] for k in LETTERS if k in notes},
        ncert_reference=NcertRef(
            chapter_code=row.source.chapter, page=row.source.page,
            section=row.source.section, quote=row.source.quote,
        ),
        trust=trust,
        verification={
            "method": "curated_table",
            "row_verified_by_reviewer": row.verified,
            **({} if row.verified else {"reason": "table row not yet reviewed"}),
        },
        table_row=row.id,
    )


def _pick(
    row: Reaction, pool: list[Reaction], text_of, *, need: int = 3
) -> list[tuple[str, str]] | None:
    seen = {squash(text_of(row))}
    out: list[tuple[str, str]] = []
    for other in pool:
        if _overlaps(row, other):
            continue
        text = text_of(other)
        key = squash(text)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append((text, f"This describes {other.name}: {_describe(other)}."))
        if len(out) == need:
            return out
    return None


def is_proper_name(row: Reaction) -> bool:
    """A real reaction/test/reagent name ("Etard reaction"), not a description
    ("Reduction of carboxylic acids", "Phenol with zinc dust")."""
    return row.match_name and not re.search(r"\b(?:of|with|from|by|to)\b", row.name)


def _gives_away(question: str, answer: str) -> bool:
    """The stem already contains the answer: a reagent ("SOCl2" in "Acid chlorides with
    thionyl chloride") or a distinctive word of a name ("DIBAL" in "... + DIBAL-H ->")."""
    q = squash(question)
    parts = [squash(re.sub(r"\(.*?\)", "", p)) for p in re.split(r",| or ", answer)]
    words = [squash(w) for w in name_key(answer).split()]
    return any(len(p) >= 4 and p in q for p in parts + words)


def _arrow(row: Reaction) -> str:
    cond = f" ({row.conditions})" if row.conditions else ""
    return f"{row.substrate} + {_reagents(row)}{cond} → {row.product}"


def table_questions(table: ReactionTable, seed: int = 0) -> list[GeneratedMCQ]:
    """Recall MCQs whose key comes from the table. Answer letters are rotated A, B, C, D so
    the key position is balanced."""
    out: list[GeneratedMCQ] = []
    for row in table.rows:
        word = _KIND_WORD[row.kind]
        templates = []
        if is_proper_name(row):
            templates.append((
                "name_the_reaction",
                f"{word.capitalize()}: {_arrow(row)}. Which {word} is this?",
                lambda r: r.name,
                lambda r, row=row: is_proper_name(r) and r.kind == row.kind,
            ))
        # Descriptive names make clumsy stems ("In Phenol with zinc dust, what is obtained
        # from phenol?"), so reagent/outcome questions are only asked about proper names.
        if row.kind in {"reaction", "test", "process"} and is_proper_name(row):
            templates += [
                ("which_reagent", f"Which reagents are used in {row.name}?", _reagents,
                 lambda r: r.kind in {"reaction", "test", "process", "reagent"}),
                ("what_outcome", f"In {row.name}, what is obtained from {row.substrate}?",
                 lambda r: r.product, lambda r: True),
            ]
        for name, question, text_of, allowed in templates:
            if _gives_away(question, text_of(row)):
                continue
            rng = random.Random(f"{seed}:{row.id}:{name}")
            pool = [r for r in _pool(table, row, rng) if allowed(r)]
            wrong = _pick(row, pool, text_of)
            if wrong is None:
                continue
            key = LETTERS[len(out) % 4]
            out.append(_assemble(row, name, question, text_of(row), wrong, key, rng))
    return out


# ---------------------------------------------------------------- NCERT chunk questions

_GEN_SCHEMA = {
    "type": "object",
    "properties": {
        "question": {"type": "string"},
        "options": {"type": "array", "items": {"type": "string"}, "minItems": 4, "maxItems": 4},
        "answer": {"type": "string", "enum": ["1", "2", "3", "4"]},
        "supporting_quote": {"type": "string"},
        "skip": {"type": "boolean"},
    },
    "required": ["question", "options", "answer", "supporting_quote", "skip"],
}

_GEN_PROMPT = (
    "You write NEET UG practice questions from one NCERT passage.\n"
    "Write ONE multiple-choice question that tests a concept, definition, law, property or "
    "named reaction stated in the passage, with exactly four options and exactly one correct "
    "option. Rules:\n"
    "- The correct answer must be stated in the passage. Copy the sentence that proves it, "
    'word for word, into "supporting_quote".\n'
    "- Wrong options must be plausible to a student but clearly wrong according to the passage.\n"
    "- No calculations or numerical answers. No 'all of the above' or 'none of the above'.\n"
    "- Do not ask for the product of a specific compound.\n"
    '- Give the correct option NUMBER ("1"-"4") in "answer".\n'
    '- If the passage has nothing suitable (e.g. only an example list or a garbled equation), '
    'set "skip": true.\n'
    "Reply only with the JSON object."
)

_VERIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string", "enum": ["1", "2", "3", "4", "none"]},
        "exactly_one_correct": {"type": "boolean"},
        "supporting_quote": {"type": "string"},
        "problem": {"type": "string"},
    },
    "required": ["answer", "exactly_one_correct", "supporting_quote", "problem"],
}

_VERIFY_PROMPT = (
    "You check a NEET practice question against one NCERT passage. Use ONLY the passage.\n"
    '- "answer": the number of the option the passage supports, or "none".\n'
    '- "exactly_one_correct": true only if exactly one option is correct according to the '
    "passage and the others are clearly wrong.\n"
    '- "supporting_quote": copy the deciding sentence from the passage word for word.\n'
    '- "problem": one short sentence on any flaw (ambiguous wording, two right options, '
    'fact not in the passage), or "" if none.\n'
    "Reply only with the JSON object."
)

_BANNED = re.compile(r"\ball of the above\b|\bnone of the above\b|\bboth (?:a|b|1|2) and\b", re.IGNORECASE)


class _Draft(BaseModel):
    question: str
    options: list[str]
    answer: Literal["1", "2", "3", "4"]
    supporting_quote: str
    skip: bool = False


class _Check(BaseModel):
    answer: Literal["1", "2", "3", "4", "none"]
    exactly_one_correct: bool
    supporting_quote: str = ""
    problem: str = ""


def _chat_json(client: LLMClient, system: str, user: str, schema: dict, seed: int | None):
    extra = {"seed": seed} if seed is not None else {}
    raw = client.chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        json_mode=True, temperature=0.2 if seed is None else 0.0, json_schema=schema, **extra,
    )
    return _extract_json_object(raw)


def quote_in(chunk_text: str, quote: str, *, min_chars: int = 25) -> bool:
    q = squash(quote)
    return len(q) >= min_chars and q in squash(chunk_text)


def draft_problems(draft: _Draft, chunk_text: str) -> list[str]:
    problems = []
    opts = [o.strip() for o in draft.options]
    if len(opts) != 4 or any(not o for o in opts):
        problems.append("needs four non-empty options")
    elif len({squash(o) for o in opts}) < 4:
        problems.append("options are not distinct")
    if len(draft.question.strip()) < 15:
        problems.append("question too short")
    if _BANNED.search(draft.question + " " + " ".join(opts)):
        problems.append("uses all/none of the above")
    if is_numerical_question(draft.question, dict(zip(LETTERS, opts, strict=False))):
        problems.append("numerical question (belongs to Track B)")
    if is_compound_product_question(draft.question):
        problems.append("asks for the product of a specific compound (out of scope)")
    if not quote_in(chunk_text, draft.supporting_quote):
        problems.append("generator's supporting quote is not in the passage")
    return problems


def generate_from_chunk(
    generator: LLMClient,
    chunk: dict,
    *,
    verifier: LLMClient | None,
    seed: int | None = 42,
) -> GeneratedMCQ | None:
    """`chunk` needs: subject, chapter_code, page_number, section_title, chunk_index, content.
    Returns None if the generator skipped the passage or produced unusable JSON."""
    text = chunk["content"]
    user = f"NCERT passage ({chunk['chapter_code']}, p. {chunk['page_number']}):\n{text}"
    try:
        draft = _Draft.model_validate(_chat_json(generator, _GEN_PROMPT, user, _GEN_SCHEMA, seed))
    except (ValidationError, ValueError, json.JSONDecodeError):
        return None
    if draft.skip or len(draft.options) != 4:
        return None

    problems = draft_problems(draft, text)
    verification: dict = {"method": "second_model", "generator": generator.model, "checks": {}}
    if problems:
        verification["checks"]["draft"] = problems
    if verifier is None:
        verification["checks"]["verifier"] = "not run"
    elif not problems:
        opts = "\n".join(f"({i}) {o}" for i, o in enumerate(draft.options, 1))
        vuser = f"NCERT passage:\n{text}\n\nQuestion:\n{draft.question}\n\nOptions:\n{opts}"
        try:
            check = _Check.model_validate(_chat_json(verifier, _VERIFY_PROMPT, vuser, _VERIFY_SCHEMA, seed))
            verification["verifier"] = verifier.model
            verification["checks"]["verifier"] = check.model_dump()
            if check.answer != draft.answer:
                problems.append(f"verifier chose {check.answer}, generator keyed {draft.answer}")
            if not check.exactly_one_correct:
                problems.append("verifier: not exactly one correct option")
            if not quote_in(text, check.supporting_quote):
                problems.append("verifier's supporting quote is not in the passage")
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            problems.append(f"verifier reply unusable: {exc.__class__.__name__}")

    trust: Trust = "verified" if verifier is not None and not problems else "unverified"
    if problems:
        verification["problems"] = problems
    key = LETTERS[int(draft.answer) - 1]
    return GeneratedMCQ(
        id=_qid("chunk", chunk["chapter_code"], chunk["chunk_index"], draft.question),
        source="ncert_chunk",
        template="concept_mcq",
        subject=chunk["subject"],
        chapter_code=chunk["chapter_code"],
        question=draft.question.strip(),
        options={k: o.strip() for k, o in zip(LETTERS, draft.options, strict=True)},
        answer=key,  # type: ignore[arg-type]
        explanation=f'NCERT: "{draft.supporting_quote.strip()}"',
        ncert_reference=NcertRef(
            chapter_code=chunk["chapter_code"], page=chunk["page_number"],
            section=chunk.get("section_title"), quote=draft.supporting_quote.strip(),
        ),
        trust=trust,
        verification=verification,
        chunk_index=chunk["chunk_index"],
    )
