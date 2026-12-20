"""Statement-type questions: the LLM judges each statement, CODE picks the option.

NEET asks many questions whose options are patterns of true/false statements:

  two_statements     "Statement I: ... Statement II: ..."  ->  "Statement I is correct but II is incorrect"
  assertion_reason   "Assertion (A): ... Reason (R): ..."  ->  "Both A and R are true and R explains A"
  labelled           "A. ... B. ... C. ... Choose: A, C and D only"
  count              "A. ... B. ... How many of the above are correct?  ->  Two"
  option_statements  "Which of the following is incorrect?"  (each option is a statement)

A 7B model reading the whole question at once often gets the right facts but the wrong option.
Here the model only returns one verdict per statement (true / false / not_covered), each tied to a
numbered NCERT passage. Code then finds the options consistent with those verdicts, treating a
statement no passage decides as "could be either". If exactly one option fits, it is the answer
(NEET has one correct option); if none or several fit, the question is returned as not covered
instead of guessing.

Statements are labelled S1, S2... or "Statement A", never [1] [2], so the model cannot confuse a
statement label with a passage number.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ValidationError

from app.services.llm import LLMClient
from app.tracks import recall
from app.tracks.recall import (
    LETTERS,
    NOT_COVERED_MSG,
    AnswerResult,
    Mode,
    _extract_json_object,
    _resolve_citations,
    format_passages,
)

Kind = Literal["two_statements", "assertion_reason", "labelled", "count", "option_statements"]
Truth = dict[str, bool]

STATEMENT_NOT_DECIDED_MSG = (
    "The NCERT passages do not decide every statement in this question, so I won't pick an option."
)
NO_UNIQUE_OPTION_MSG = (
    "My statement-by-statement check does not match exactly one option, so I won't pick one."
)


@dataclass
class StatementQuestion:
    kind: Kind
    lead: str
    statements: list[tuple[str, str]]  # (label, text)
    # Per option letter: the truth pattern it claims (labelled / two_statements / assertion_reason),
    # a count (count), or nothing (option_statements, decided by `polarity`).
    option_truths: dict[str, Truth] = field(default_factory=dict)
    option_counts: dict[str, int] = field(default_factory=dict)
    option_explains: dict[str, bool | None] = field(default_factory=dict)
    # option_statements: True = pick the true statement, False = the false one.
    # count: True = count the true statements, False = count the false ones.
    polarity: bool = True


# ---------------------------------------------------------------- parsing

_END_OF_STATEMENTS = re.compile(
    r"\s*(?:In the light of|Choose the|Select the|Choose from|Pick the|Which of the above|"
    r"How many of the above|Identify the (?:in)?correct|Mark the (?:in)?correct|Codes?\s*:"
    # Other closing questions ("Which of these statements is incorrect?"). The capital is
    # required, so "a medium in which the ..." inside a statement is not cut.
    r"|(?-i:Which) (?:one )?(?:of|among) (?:the|these|those|them)\b|(?-i:Which) (?:statements?|is|are)\b"
    r"|(?-i:How) many (?:of|among|statements?|are)\b"
    r"|(?-i:Find|Identify|Mark|Pick|Select|Choose) (?:out )?the\b"
    r"|(?-i:The) (?:in)?(?:correct|true|false|wrong) statements?\b)",
    re.IGNORECASE,
)
# Signs that a closing question is still attached to the last statement. Its wording decides
# whether the true or the false statements are wanted, so the question is not handled here.
_LEFTOVER_INSTRUCTION = re.compile(
    r"\?"
    r"|\b(?:these|those|above|given|following|correct|incorrect|true|false|wrong|untrue) statements?\b"
    r"|\bstatements? (?:given )?above\b"
    r"|[.;:]\s.*\b(?:correct|incorrect|true|false|wrong|untrue|except)\b",
    re.IGNORECASE,
)
_TRUE_WORDS = r"(?:true|correct|right|valid)"
_FALSE_WORDS = r"(?:false|incorrect|not\s+correct|wrong|not\s+true|invalid)"


def _cut_at_end(text: str) -> str:
    m = _END_OF_STATEMENTS.search(text)
    return (text[: m.start()] if m else text).strip().rstrip(".;,")


def _truth_word(text: str) -> bool | None:
    t = text.strip().lower()
    if re.match(_FALSE_WORDS, t):
        return False
    if re.match(_TRUE_WORDS, t):
        return True
    return None


def _parse_two_statement_option(opt: str) -> Truth | None:
    o = re.sub(r"\s+", " ", opt.replace("–", "-")).strip().rstrip(".")
    m = re.match(rf"^Both Statement I and Statement II are ({_FALSE_WORDS}|{_TRUE_WORDS})$", o, re.IGNORECASE)
    if m:
        v = _truth_word(m.group(1))
        return None if v is None else {"I": v, "II": v}
    m = re.match(
        rf"^Statement I is ({_FALSE_WORDS}|{_TRUE_WORDS}),? (?:but|and) Statement II is "
        rf"({_FALSE_WORDS}|{_TRUE_WORDS})$",
        o,
        re.IGNORECASE,
    )
    if m:
        a, b = _truth_word(m.group(1)), _truth_word(m.group(2))
        return None if a is None or b is None else {"I": a, "II": b}
    return None


def _parse_ar_option(opt: str) -> tuple[Truth, bool | None] | None:
    # "Assertion (A)", "Assertion", "(A)" and "A" all mean A; likewise for R.
    o = re.sub(r"\bAssertion\s*(?:\(\s*A\s*\))?", "A", opt, flags=re.IGNORECASE)
    o = re.sub(r"\bReason\s*(?:\(\s*R\s*\))?", "R", o, flags=re.IGNORECASE)
    o = re.sub(r"[()]", "", o)
    o = re.sub(r"\s+", " ", o).strip().rstrip(".")
    m = re.match(
        rf"^Both A and R are {_TRUE_WORDS},? (?:and|but) R is (not )?the correct explanation of A$",
        o,
        re.IGNORECASE,
    )
    if m:
        return {"A": True, "R": True}, m.group(1) is None
    m = re.match(rf"^Both A and R are {_FALSE_WORDS}$", o, re.IGNORECASE)
    if m:
        return {"A": False, "R": False}, None
    m = re.match(
        rf"^A is ({_FALSE_WORDS}|{_TRUE_WORDS}),? (?:but|and) R is ({_FALSE_WORDS}|{_TRUE_WORDS})$",
        o,
        re.IGNORECASE,
    )
    if m:
        a, r = _truth_word(m.group(1)), _truth_word(m.group(2))
        return None if a is None or r is None else ({"A": a, "R": r}, None)
    return None


_LABEL_STYLES: list[tuple[str, list[str], str]] = [
    # (name, labels, regex template for one marker; {L} is the escaped label)
    ("upper_dot", list("ABCDEF"), r"(?:(?<=\s)|^){L}\.\s"),
    ("upper_paren", list("ABCDEF"), r"(?:(?<=\s)|^)\({L}\)\s?"),
    ("lower_paren", list("abcdef"), r"(?:(?<=\s)|^)\({L}\)\s?"),
    ("roman_paren", ["i", "ii", "iii", "iv", "v", "vi"], r"(?:(?<=\s)|^)\({L}\)\s?"),
]


def _split_labelled(stem: str) -> tuple[str, list[tuple[str, str]], list[str], str] | None:
    """Find statements labelled in order (A. B. C. ... or (a) (b) ... or (i) (ii) ...).
    Returns (lead, [(label, text)], all labels of that style, tail after the statements)
    or None. Needs at least 3 statements."""
    best = None
    for _, labels, template in _LABEL_STYLES:
        pos = 0
        marks: list[tuple[str, int, int]] = []
        for lab in labels:
            m = re.compile(template.format(L=re.escape(lab))).search(stem, pos)
            if not m:
                break
            marks.append((lab, m.start(), m.end()))
            pos = m.end()
        if len(marks) >= 3 and (best is None or len(marks) > len(best[1])):
            best = (labels, marks)
    if best is None:
        return None
    labels, marks = best
    statements = []
    tail = ""
    for i, (lab, _, end) in enumerate(marks):
        stop = marks[i + 1][1] if i + 1 < len(marks) else len(stem)
        text = stem[end:stop]
        if i + 1 == len(marks):
            cut = _END_OF_STATEMENTS.search(text)
            if cut:
                tail = text[cut.start():].strip()
            text = _cut_at_end(text)
        statements.append((lab, text.strip().rstrip(";,").strip()))
    if any(not t for _, t in statements):
        return None
    return stem[: marks[0][1]].strip(), statements, labels, tail


def _parse_label_set(opt: str, labels: list[str], used: list[str]) -> set[str] | None:
    o = opt.strip().rstrip(".")
    low = o.lower()
    if re.fullmatch(r"all (?:of )?(?:the above|these)(?: statements)?(?: are correct)?", low):
        return set(used)
    if re.fullmatch(r"none (?:of )?(?:the above|these)", low):
        return set()
    o = re.sub(r"\b(?:only|and|statements?)\b|[,&()]", " ", o, flags=re.IGNORECASE)
    tokens = o.split()
    if not tokens:
        return None
    case_sensitive = labels[0].isupper()
    pool = set(used) if case_sensitive else {u.lower() for u in used}
    out = set()
    for t in tokens:
        key = t if case_sensitive else t.lower()
        if key not in pool:
            return None
        out.add(key)
    return out


_COUNT_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "zero": 0, "none": 0}


def _parse_count(opt: str) -> int | None:
    o = re.sub(r"\b(?:only|statements?|of them|are correct|correct)\b", " ", opt.strip().lower())
    o = o.strip(" .")
    if re.fullmatch(r"\d", o):
        return int(o)
    return _COUNT_WORDS.get(o)


def parse_statement_question(
    stem: str, options: dict[str, str] | None
) -> StatementQuestion | None:
    """Recognise a statement-type MCQ and how each option maps to statement truths.
    Returns None unless EVERY option parses, so a half-understood question is never handled."""
    if not options or not all((options.get(k) or "").strip() for k in LETTERS):
        return None
    stem = re.sub(r"\s+", " ", stem).strip()

    m = re.search(
        r"Statement\s*I\s*[:\-–]\s*(.+?)\s*Statement\s*II\s*[:\-–]\s*(.+)$", stem, re.IGNORECASE | re.DOTALL
    )
    if m:
        truths = {k: _parse_two_statement_option(options[k]) for k in LETTERS}
        if all(truths.values()):
            return StatementQuestion(
                kind="two_statements",
                lead=stem[: m.start()].strip(),
                statements=[("I", m.group(1).strip()), ("II", _cut_at_end(m.group(2)))],
                option_truths=truths,  # type: ignore[arg-type]
            )
        return None

    m = re.search(
        r"Assertion\s*\(?A\)?\s*[:\-–]\s*(.+?)\s*Reason\s*\(?R\)?\s*[:\-–]\s*(.+)$", stem, re.IGNORECASE | re.DOTALL
    )
    if m:
        parsed = {k: _parse_ar_option(options[k]) for k in LETTERS}
        if all(parsed.values()):
            return StatementQuestion(
                kind="assertion_reason",
                lead=stem[: m.start()].strip(),
                statements=[("A", m.group(1).strip()), ("R", _cut_at_end(m.group(2)))],
                option_truths={k: v[0] for k, v in parsed.items()},  # type: ignore[index]
                option_explains={k: v[1] for k, v in parsed.items()},  # type: ignore[index]
            )
        return None

    split = _split_labelled(stem)
    if split:
        lead, statements, labels, tail = split
        if _LEFTOVER_INSTRUCTION.search(statements[-1][1]):
            return None
        used = [lab for lab, _ in statements]
        if re.search(r"how many", stem, re.IGNORECASE):
            counts = {k: _parse_count(options[k]) for k in LETTERS}
            if all(v is not None for v in counts.values()):
                return StatementQuestion(
                    kind="count", lead=lead, statements=statements,
                    option_counts=counts,  # type: ignore[arg-type]
                    polarity=not _asks_for_false(f"{lead} {tail}"),
                )
            return None
        sets = {k: _parse_label_set(options[k], labels, used) for k in LETTERS}
        if all(v is not None for v in sets.values()):
            truths = {k: {lab: lab in s for lab in used} for k, s in sets.items()}  # type: ignore[operator]
            # "Select the INCORRECT statements" inverts what a chosen label means.
            if _asks_for_false(f"{lead} {tail}"):
                truths = {k: {lab: not v for lab, v in t.items()} for k, t in truths.items()}
            return StatementQuestion(
                kind="labelled", lead=lead, statements=statements, option_truths=truths
            )
        return None

    if _OPTION_STATEMENT_Q.search(stem) and all(len(options[k].split()) >= 3 for k in LETTERS):
        return StatementQuestion(
            kind="option_statements",
            lead=stem,
            statements=[(f"S{i}", options[k].strip()) for i, k in enumerate(LETTERS, 1)],
            polarity=not _asks_for_false(stem),
        )
    return None


_OPTION_STATEMENT_Q = re.compile(
    r"\bwhich (?:one )?of the following(?: statements?)?(?: \w+){0,3} (?:is|are) (?:not )?"
    r"(?:correct|incorrect|true|false|wrong)\b"
    r"|\b(?:correct|incorrect|true|false|wrong) statements?\b"
    r"|\bstatements? (?:is|are) (?:not )?(?:correct|incorrect|true|false)\b",
    re.IGNORECASE,
)


_ANSWER_INSTRUCTION = re.compile(
    r"\b(?:choose|select|pick|mark|identify) the (?:most )?(?:correct|appropriate|right|best) "
    r"(?:answer|option|code)s?\b[^.?:;]*",
    re.IGNORECASE,
)
_ASKS_FALSE = re.compile(
    r"\b(?:incorrect|untrue|wrong|false)\b"
    r"|\b(?:not|never)\s+(?:correct|true|valid|applicable|right)\b"
    r"|\bexcept\b",
    re.IGNORECASE,
)


def _asks_for_false(instruction: str) -> bool:
    """True if the question asks for the false/incorrect statement(s).

    Only the instruction is examined (for labelled questions: the text before and after the
    statements, never the statements). The boilerplate "Choose the correct answer from the
    options given below" is removed first, because "correct" there says nothing about which
    statements are wanted. Then it looks for: incorrect / false / wrong / untrue, "not correct",
    "not true", "except", or a capitalised NOT. A plain "not" in a condition ("when T is not
    constant") does not count."""
    text = _ANSWER_INSTRUCTION.sub(" ", instruction)
    if re.search(r"\bNOT\b", text):
        return True
    return bool(_ASKS_FALSE.search(text))


# ---------------------------------------------------------------- resolving

def _consistent(truth: Truth, verdicts: dict[str, bool | None]) -> bool:
    """An option's truth pattern fits unless a DECIDED verdict contradicts it."""
    return all(verdicts.get(lab) is None or verdicts[lab] is v for lab, v in truth.items())


def choose_option(
    sq: StatementQuestion, verdicts: dict[str, bool | None], explains: bool | None = None
) -> str | None:
    """The single option letter consistent with the verdicts, or None.

    A statement no passage decides (verdict None) can be either true or false, so it rules no
    option out. NEET questions have exactly one correct option, so if only one option survives,
    it is the answer even when some statements are undecided. Nothing decided -> every option
    survives -> None."""
    if all(verdicts.get(lab) is None for lab, _ in sq.statements):
        return None

    if sq.kind == "option_statements":
        target = sq.polarity  # True: pick the correct statement; False: the incorrect one
        pairs = list(zip(LETTERS, (lab for lab, _ in sq.statements), strict=True))
        confirmed = [letter for letter, lab in pairs if verdicts.get(lab) is target]
        if len(confirmed) == 1:
            return confirmed[0]
        if confirmed:
            return None  # two options both confirmed: the verdicts contradict the question
        open_ = [letter for letter, lab in pairs if verdicts.get(lab) is None]
        return open_[0] if len(open_) == 1 else None  # all others ruled out

    if sq.kind == "count":
        # "How many are correct?" counts true verdicts; "how many are incorrect?" false ones.
        known = sum(1 for lab, _ in sq.statements if verdicts.get(lab) is sq.polarity)
        unknown = sum(1 for lab, _ in sq.statements if verdicts.get(lab) is None)
        hits = [k for k, c in sq.option_counts.items() if known <= c <= known + unknown]
        return hits[0] if len(hits) == 1 else None

    hits = []
    for letter, truth in sq.option_truths.items():
        if not _consistent(truth, verdicts):
            continue
        if sq.kind == "assertion_reason":
            claimed = sq.option_explains.get(letter)
            if claimed is not None and explains is not None and claimed is not explains:
                continue
        hits.append(letter)
    return hits[0] if len(hits) == 1 else None


# ---------------------------------------------------------------- LLM judging

class _Judgement(BaseModel):
    label: str | int
    verdict: Literal["true", "false", "not_covered"]
    passage: int | None = None


class _JudgePayload(BaseModel):
    judgements: list[_Judgement]
    reason_explains_assertion: Literal["yes", "no", "not_applicable"] = "not_applicable"


def _judge_schema(sq: StatementQuestion) -> dict:
    props: dict = {
        "judgements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "label": {"type": "string", "enum": [lab for lab, _ in sq.statements]},
                    "verdict": {"type": "string", "enum": ["true", "false", "not_covered"]},
                    "passage": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
                },
                "required": ["label", "verdict", "passage"],
            },
        }
    }
    if sq.kind == "assertion_reason":
        props["reason_explains_assertion"] = {
            "type": "string",
            "enum": ["yes", "no", "not_applicable"],
        }
    return {"type": "object", "properties": props, "required": list(props)}


def _judge_prompt(sq: StatementQuestion) -> str:
    extra = (
        ' Also set "reason_explains_assertion" to "yes" only if both are true AND the passages '
        "show that R is the reason for A; otherwise \"no\" (or \"not_applicable\" if either is false)."
        if sq.kind == "assertion_reason"
        else ""
    )
    return (
        "You check statements for a NEET student against NCERT passages. Passages are "
        "numbered [1], [2], ...; statements have their own labels (S1, S2, ... or A, B, ...), "
        "which are NOT passage numbers.\n"
        "For EACH statement, decide using ONLY the passages:\n"
        '- "true" if a passage states or directly implies it;\n'
        '- "false" if a passage contradicts it;\n'
        '- "not_covered" if no passage decides it. Never use outside knowledge.\n'
        'Give the deciding PASSAGE number (from [1], [2], ...) in "passage" '
        "(null only for not_covered). "
        "Judge every statement on its own, in the situation the question describes. Ignore "
        "whether the question asks for correct or incorrect statements: say whether each "
        "statement itself is true. Do not try to match an answer option." + extra
        + '\nReply only with JSON: {"judgements": [{"label", "verdict", "passage"}, ...]'
        + (', "reason_explains_assertion"' if sq.kind == "assertion_reason" else "")
        + "}."
    )


def format_statements(sq: StatementQuestion) -> str:
    if sq.kind == "option_statements":
        lines = [f"Question: {sq.lead}", "Judge each of these statements:"]
    else:
        lines = [f"Question: {sq.lead}"] if sq.lead else []
        lines.append("Statements to judge:")
    lines += [f"Statement {lab}: {text}" for lab, text in sq.statements]
    return "\n".join(lines)


def normalise_label(raw: object, labels: list[str]) -> str | None:
    """Map the model's label to one of `labels`, accepting loose forms: "S1", "s1", "S 1", "1",
    "(1)", "Statement S1", "Statement 1", "(A)", "a", "Statement II", "Assertion", "Reason"."""
    if raw is None:
        return None
    text = str(raw).strip()
    if text in labels:
        return text
    t = re.sub(r"^(?:statement|option|stmt)\s*", "", text, flags=re.IGNORECASE)
    t = re.sub(r"[()\[\]\s.:]", "", t)
    if re.fullmatch(r"assertion", t, re.IGNORECASE):
        t = "A"
    elif re.fullmatch(r"reason", t, re.IGNORECASE):
        t = "R"
    for lab in labels:
        if t == lab or t.lower() == lab.lower():
            return lab
    if labels and labels[0].startswith("S") and t.isdigit():  # option statements S1..S4
        return f"S{t}" if f"S{t}" in labels else None
    return None


def judge_statements(
    client: LLMClient,
    sq: StatementQuestion,
    passages: list[dict],
    *,
    temperature: float = 0.0,
    seed: int | None = None,
) -> tuple[dict[str, bool | None], dict[str, int | None], bool | None, str, bool, dict[str, bool]]:
    """One schema-constrained call (plus one retry on bad JSON). Returns (verdicts, cited
    passage per statement, R-explains-A, raw reply, parsed_ok, uncited verdicts). A true/false verdict needs a
    valid passage number: if some come back without one, one repair request asks for them;
    any still uncited stay not decided."""
    messages = [
        {"role": "system", "content": _judge_prompt(sq)},
        {
            "role": "user",
            "content": f"NCERT Passages:\n{format_passages(passages)}\n\n{format_statements(sq)}",
        },
    ]
    schema = _judge_schema(sq)
    extra = {"seed": seed} if seed is not None else {}
    raw = ""
    payload = None
    for attempt in range(2):
        msgs = messages if attempt == 0 else messages + [
            {"role": "assistant", "content": raw},
            {"role": "user", "content": "That was not valid JSON for the schema. Reply only with the JSON object."},
        ]
        raw = client.chat(msgs, json_mode=True, temperature=temperature, json_schema=schema, **extra)
        try:
            payload = _JudgePayload.model_validate(_extract_json_object(raw))
            break
        except (json.JSONDecodeError, ValidationError, ValueError):
            payload = None
    verdicts: dict[str, bool | None] = {lab: None for lab, _ in sq.statements}
    cites: dict[str, int | None] = {lab: None for lab, _ in sq.statements}
    explains: bool | None = None
    if payload is None:
        return verdicts, cites, explains, raw, False, {}
    labels = [lab for lab, _ in sq.statements]

    def take(p: _JudgePayload) -> dict[str, bool]:
        """Record cited verdicts; return those judged true/false but WITHOUT a valid passage."""
        uncited: dict[str, bool] = {}
        for j in p.judgements:
            lab = normalise_label(j.label, labels)
            if lab is None or j.verdict == "not_covered" or verdicts[lab] is not None:
                continue
            if isinstance(j.passage, int) and 1 <= j.passage <= len(passages):
                verdicts[lab] = j.verdict == "true"
                cites[lab] = j.passage
            else:
                uncited[lab] = j.verdict == "true"
        return uncited

    uncited = take(payload)
    if uncited:
        # One repair request, like Track A's option repair: the model often decides a statement
        # but leaves "passage" null. A verdict is only used once a passage backs it.
        names = ", ".join(uncited)
        repair_msgs = messages + [
            {"role": "assistant", "content": raw},
            {
                "role": "user",
                "content": (
                    f"For {names} you gave a verdict but no passage number. Reply with the same "
                    "JSON, and for each of these give the number of the passage ([1], [2], ...) "
                    'that decides it, or set its verdict to "not_covered" if no passage does.'
                ),
            },
        ]
        repaired_raw = client.chat(
            repair_msgs, json_mode=True, temperature=temperature, json_schema=schema, **extra
        )
        try:
            repaired = _JudgePayload.model_validate(_extract_json_object(repaired_raw))
            uncited = take(repaired)
            raw = f"{raw} || repair: {repaired_raw}"
        except (json.JSONDecodeError, ValidationError, ValueError):
            raw = f"{raw} || repair (unparseable): {repaired_raw}"
    if sq.kind == "assertion_reason":
        explains = {"yes": True, "no": False}.get(payload.reason_explains_assertion)
    return verdicts, cites, explains, raw, True, uncited


RAW_REPLY_CHARS = 600

# Warning prefix: the checker picked an option but could not say which passage supports it.
# app.tracks.concept then tries the normal cited answer instead of refusing.
UNCITED_OPTION = "statement_check_uncited_option"
# Warning prefix: the checker could not judge a single statement. Also handed to the cited answer.
NOTHING_DECIDED = "statement_check_nothing_decided"


def _picked_option_uncited(sq: StatementQuestion, uncited: dict[str, bool]) -> bool:
    """True if, in a "which statement is (in)correct" question, the model gave the asked-for
    verdict to a statement but cited no usable passage (so it stayed undecided). Only for option
    statements: for Statement I/II and combination questions a refusal stays a refusal."""
    return sq.kind == "option_statements" and sq.polarity in uncited.values()


def answer_statements(
    client: LLMClient,
    sq: StatementQuestion,
    passages: list[dict],
    *,
    track: Literal["A", "C"] = "C",
    mode: Mode = "simple",
    search_query: str = "",
    temperature: float = 0.0,
    seed: int | None = None,
) -> AnswerResult:
    verdicts, cites, explains, raw, parsed, uncited = judge_statements(
        client, sq, passages, temperature=temperature, seed=seed
    )
    common = dict(
        retrieved_passages=passages, search_query=search_query, model=client.model,
        mode=mode, track=track, method="statement_check",
    )
    if not parsed:
        return AnswerResult(
            covered=False, answer=recall.ERROR_MSG, valid_json=False,
            warning=f"statement_check_bad_json | raw: {raw[:RAW_REPLY_CHARS]!r}", **common,
        )

    letter = choose_option(sq, verdicts, explains)
    word = {True: "correct", False: "incorrect", None: "not decided by NCERT"}

    def shown(lab: str) -> str:
        return f"Option {lab[1:]}" if sq.kind == "option_statements" else f"Statement {lab}"

    lines = [
        f"{shown(lab)}: {word[verdicts[lab]]}" + (f" [{cites[lab]}]" if cites[lab] else "")
        for lab, _ in sq.statements
    ]
    if sq.kind == "assertion_reason" and verdicts.get("A") and verdicts.get("R"):
        lines.append("R explains A: " + {True: "yes", False: "no", None: "not decided"}[explains])

    if letter is None:
        undecided = any(v is None for v in verdicts.values())
        # Keep the model's raw reply so an eval run shows WHY nothing was decided.
        why = "statement_check_undecided" if undecided else "statement_check_no_unique_option"
        if undecided and _picked_option_uncited(sq, uncited):
            why = UNCITED_OPTION
        elif all(v is None for v in verdicts.values()):
            why = NOTHING_DECIDED
        return AnswerResult(
            covered=False,
            answer=(STATEMENT_NOT_DECIDED_MSG if undecided else NO_UNIQUE_OPTION_MSG)
            + "\n" + "\n".join(lines),
            valid_json=True,
            reasoning="\n".join(lines),
            warning=f"{why} | raw: {raw[:RAW_REPLY_CHARS]!r}",
            **common,
        )
    citations = _resolve_citations(sorted({c for c in cites.values() if c}), passages)
    if not citations:
        return AnswerResult(
            covered=False, answer=NOT_COVERED_MSG, valid_json=True,
            reasoning="\n".join(lines), warning="statement_check_no_citation", **common,
        )
    partial = any(verdicts.get(lab) is None for lab, _ in sq.statements)
    if partial:
        lines.append("Chosen by elimination: the only option consistent with the decided statements.")
    return AnswerResult(
        covered=True,
        answer="\n".join(lines),
        selected_option=letter,  # type: ignore[arg-type]
        citations=citations,
        valid_json=True,
        reasoning="\n".join(lines),
        warning="statement_check_by_elimination" if partial else None,
        **common,
    )
