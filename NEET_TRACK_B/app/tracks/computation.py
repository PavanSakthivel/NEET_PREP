import re
from dataclasses import dataclass
from decimal import Decimal, localcontext
from functools import lru_cache
from random import Random

import sympy as s

from .alternatives import alternatives
from .base import (
    Distractor,
    FormulaReference,
    GeneratedQuestion,
    GivenValue,
    NumericalResult,
    NumericalTemplate,
)
from .registry import templates

INDEX = {t.template_id: t for t in templates}
if len(INDEX) != len(templates):
    raise RuntimeError("Duplicate template")
for spec in templates:
    spec.check_dimensions()
RETRIES = 50


def list_templates() -> list[str]:
    return list(INDEX)


def supports_template(template_id: str) -> bool:
    return isinstance(template_id, str) and template_id in INDEX


def get_template(template_id: str) -> NumericalTemplate:
    if not supports_template(template_id):
        raise ValueError(f"Unsupported template: {template_id}")
    return INDEX[template_id]


@lru_cache(maxsize=10000)
def display(x: s.Expr, unit: str) -> str:
    x = s.sympify(x, strict=True)
    if x.is_real is not True or x.is_finite is not True:
        raise ValueError("Nonfinite or complex option")
    with localcontext() as ctx:
        ctx.prec = 6
        ctx.rounding = "ROUND_HALF_EVEN"
        number = (
            Decimal(int(x.p)) / Decimal(int(x.q)) if x.is_Rational else Decimal(str(x.evalf(30)))
        ).normalize()
        label = format(number, "f") if -4 <= number.adjusted() < 6 else format(number, "E")
    return f"{label} {unit}".strip()


def values(t: NumericalTemplate, givens: dict) -> tuple:
    if not isinstance(givens, dict) or givens.keys() != t.inputs.keys():
        raise ValueError(f"Expected {list(t.inputs)}")
    args = tuple(v.read(givens[k]) for k, v in t.inputs.items())
    if not t.condition(*args):
        raise ValueError("Inputs violate assumptions: " + t.wording)
    return args


@lru_cache
def latex(key: str) -> str:
    t = get_template(key)
    return (
        s.latex(s.Symbol(t.formula.split(" = ")[0]))
        + " = "
        + s.latex(t.calculate(*map(s.Symbol, t.inputs)))
    )


def solve_template(template_id: str, givens: dict) -> NumericalResult:
    t = get_template(template_id)
    args = values(t, givens)
    x = checked_value(t, args)
    return describe(t, args, x, display(x, t.unit))


def checked_value(t: NumericalTemplate, args: tuple) -> s.Expr:
    x = t.calculate(*args)
    if not t.verify(x, *args):
        raise ArithmeticError("Independent check failed")
    return x


def describe(t: NumericalTemplate, args: tuple, x: s.Expr, answer: str) -> NumericalResult:
    """Render canonical feedback from an already checked number."""
    template_id = t.template_id
    names = dict(zip(t.inputs, args, strict=True))
    substitution = re.sub(
        r"\b[A-Za-z]\w*\b",
        lambda m: f"({names[m[0]]})" if m[0] in names else m[0],
        t.formula.replace("²", "^2"),
    )
    given = ", ".join(f"{k} = {names[k]} {v.unit}" for k, v in t.inputs.items())
    return NumericalResult(
        template_id=template_id,
        exact=str(x),
        unit=t.unit,
        answer=answer,
        formula=t.formula,
        formula_latex=latex(template_id),
        steps=[given, t.formula, substitution, f"Result (up to 6 significant figures) = {answer}"],
        ncert_reference=FormulaReference(
            subject=t.subject, grade=t.grade, chapter=t.chapter, formula=t.formula
        ),
    )


@dataclass
class GenerationStats:
    retries: int = 0
    collisions: int = 0
    invalid_inputs: int = 0
    invalid_candidates: int = 0
    exhausted_pools: int = 0


def candidates(t, args, x):
    for tag, (msg, fn) in t.mistakes.items():
        try:
            yield tag, msg, fn(*args)
        except ZeroDivisionError:
            yield tag, msg, s.nan
    yield from alternatives(t.template_id, args)
    if x:
        yield "decimal_left", "Shifted the final decimal one place left", x / 10
        yield "decimal_right", "Shifted the final decimal one place right", 10 * x
        yield "double_count", "Counted the result twice", 2 * x


def distractors(
    t: NumericalTemplate, args: tuple, x: s.Expr | None = None, stats: GenerationStats | None = None
) -> list[Distractor]:
    if x is None:
        x = checked_value(t, args)
    if stats is None:
        stats = GenerationStats()
    seen = {display(x, t.unit)}
    wrong = []
    for tag, msg, value in candidates(t, args, x):
        try:
            label = display(value, t.unit)
        except ValueError:
            stats.invalid_candidates += 1
            continue
        if label in seen:
            stats.collisions += 1
            continue
        seen.add(label)
        wrong.append(Distractor(value=label, unit=t.unit, tag=tag, explanation=msg))
        if len(wrong) == 3:
            break
    return wrong


def stem(t, givens):
    return t.wording.format(
        **{
            k: str(g.value)
            if g.unit == "dimensionless"
            else f"{g.value}°"
            if g.unit == "degree"
            else f"{g.value} {g.unit}".strip()
            for k, g in givens.items()
        }
    )


def generate_question(
    template_id: str, seed: int | None = None, *, stats: GenerationStats | None = None
) -> GeneratedQuestion:
    t = get_template(template_id)
    rng = Random(seed)
    stats = stats if stats is not None else GenerationStats()
    for attempt in range(RETRIES):
        if attempt:
            stats.retries += 1
        givens = {
            k: GivenValue(
                value=rng.choice(v.choices) if v.choices else rng.randint(v.low, v.high),
                unit=v.unit,
            )
            for k, v in t.inputs.items()
        }
        try:
            args = values(t, givens)
        except ValueError:
            stats.invalid_inputs += 1
            continue
        question = assemble(t, givens, args, rng, stats)
        if question is not None:
            return question
    raise RuntimeError(f"Exhausted {RETRIES} attempts for {template_id}, seed {seed}")


def assemble(
    t: NumericalTemplate,
    givens: dict[str, GivenValue],
    args: tuple,
    rng: Random,
    stats: GenerationStats,
) -> GeneratedQuestion | None:
    x = checked_value(t, args)
    result = describe(t, args, x, display(x, t.unit))
    wrong = distractors(t, args, x, stats)
    if len(wrong) != 3:
        stats.exhausted_pools += 1
        return None
    labels = list("ABCD")
    rng.shuffle(labels)
    key = labels.pop()
    mistakes = dict(zip(labels, wrong, strict=True))
    options = {k: result.answer if k == key else mistakes[k].value for k in "ABCD"}
    return GeneratedQuestion(
        **dict(result),
        subject=t.subject,
        chapter=t.chapter,
        difficulty=t.difficulty,
        question=stem(t, givens),
        givens=givens,
        options=options,
        selected_option=key,
        distractors=mistakes,
    )


def validate_question(question: GeneratedQuestion) -> bool:
    q = question
    try:
        t = get_template(q.template_id)
        args = values(t, q.givens)
        # Check the claimed exact answer without parsing expressions from JSON.
        if q.template_id == "physics_velocity_displacement":
            u, a, d = args
            expected = s.sqrt(u * u + d * a * 2)
        elif not re.fullmatch(r"-?\d{1,180}(/\d{1,180})?", q.exact):
            return False
        else:
            expected = s.Rational(q.exact)
        if t.template_id == "chemistry_ph" and expected not in (2, 3, 4, 5):
            return False
        if not t.verify(expected, *args):
            return False
        canonical = describe(t, args, expected, display(expected, t.unit))
        wrong = {d.tag: d for d in distractors(t, args, expected, GenerationStats())}
        return bool(
            q.track == canonical.track
            and q.steps == canonical.steps
            and q.formula_latex == canonical.formula_latex
            and q.ncert_reference == canonical.ncert_reference
            and len(wrong) == 3
            and q.exact == str(expected)
            and q.unit == t.unit
            and q.subject == t.subject
            and q.chapter == t.chapter
            and q.difficulty == t.difficulty
            and all(g.unit == t.inputs[k].unit for k, g in q.givens.items())
            and q.question == stem(t, q.givens)
            and q.formula == t.formula
            and set(q.options) == set("ABCD")
            and len(set(q.options.values())) == 4
            and q.options[q.selected_option] == q.answer == display(expected, t.unit)
            and set(q.distractors) == set("ABCD") - {q.selected_option}
            and {d.tag for d in q.distractors.values()} == wrong.keys()
            and all(d == wrong[d.tag] and d.value == q.options[k] for k, d in q.distractors.items())
        )
    except (ValueError, KeyError, ArithmeticError, TypeError, AttributeError):
        return False


def generate_questions(
    subject: str, count: int, difficulty: str | None = None, seed: int | None = None
) -> list[GeneratedQuestion]:
    pool = [
        t.template_id
        for t in templates
        if t.subject == subject and difficulty in (None, t.difficulty)
    ]
    if not pool or type(count) is not int or count < 1:
        raise ValueError("Unsupported subject, difficulty or count")
    rng = Random(seed)
    return [generate_question(rng.choice(pool), rng.getrandbits(64)) for _ in range(count)]


def solve_supported(template_id: str, givens: dict) -> dict:
    """Adapter for a structured router. Never infer missing inputs."""
    try:
        result = solve_template(template_id, givens)
    except ValueError as exc:
        return {"status": "unsupported", "reason": str(exc)}
    return {"status": "solved", "track": "B", "result": result.model_dump(by_alias=True)}
