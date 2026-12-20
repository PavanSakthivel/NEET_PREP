from dataclasses import dataclass
from decimal import Decimal, localcontext
from functools import lru_cache
from random import Random

import sympy as s

from .alternatives import alternatives
from .base import (
    Distractor,
    GeneratedQuestion,
    GivenValue,
    NumericalResult,
    NumericalTemplate,
)
from .formatting import feedback, latex_steps, quantity
from .references import reference
from .registry import current_from_voltage, resistance_from_voltage, templates

INDEX = {t.template_id: t for t in templates}
if len(INDEX) != len(templates):
    raise RuntimeError("Duplicate template")
for spec in templates:
    spec.check_dimensions()
for spec in (resistance_from_voltage, current_from_voltage):
    spec.check_dimensions()
    INDEX[spec.template_id] = spec
RETRIES = 50


def list_templates(*, include_variants=False) -> list[str]:
    """The original practice inventory stays stable for existing callers."""
    if include_variants:
        return list(INDEX)
    return [t.template_id for t in templates]


def supports_template(template_id: str) -> bool:
    return isinstance(template_id, str) and template_id in INDEX


def get_template(template_id: str) -> NumericalTemplate:
    if not supports_template(template_id):
        raise ValueError(f"Unsupported template: {template_id}")
    return INDEX[template_id]


@lru_cache(maxsize=10000)
def display(x: s.Expr, unit: str) -> str:
    """Legacy six-digit output. Student-facing code uses formatting.quantity."""
    x = s.sympify(x, strict=True)
    if x.is_real is not True or x.is_finite is not True:
        raise ValueError("Nonfinite or complex option")
    with localcontext() as ctx:
        ctx.prec = 6
        ctx.rounding = "ROUND_HALF_EVEN"
        number = (
            Decimal(int(x.p)) / Decimal(int(x.q))
            if x.is_Rational
            else Decimal(str(x.evalf(30)))
        ).normalize()
        label = (
            format(number, "f") if -4 <= number.adjusted() < 6 else format(number, "E")
        )
    return f"{label} {unit}".strip()


def validate_physical_constraints(t, args):
    for name, x in zip(t.inputs, args, strict=True):
        if (
            name
            in {
                "mass",
                "g",
                "h",
                "R",
                "R1",
                "R2",
                "M",
                "n",
                "amount",
                "total",
                "initial",
                "final",
                "H",
                "A",
                "B",
                "C",
                "z",
                "d",
                "F",
            }
            and x <= 0
        ):
            raise ValueError(f"{name} must be positive")
        if name == "t" and (x < 0 or (not x and t.unit in {"W", "g"})):
            raise ValueError("Invalid time")
        if name == "theta" and (not 0 <= x <= 180 or x.q > 10000):
            raise ValueError("Angle must be in [0,180]")
        if name == "u" and "f" in t.inputs and x >= 0:
            raise ValueError("Real object requires u < 0")
        if name == "u" and "d" in t.inputs and x < 0:
            raise ValueError("Speed cannot be negative")
        if name in {"solute", "I", "W", "V"} and x < 0:
            raise ValueError("Expected a nonnegative magnitude")
        if name == "V" and x == 0:
            raise ValueError("Supply voltage must be positive")
        if t.inputs[name].unit == "m/s" and abs(x) >= 299792458:
            raise ValueError("Outside classical speed range")
    if t.topic == "ph" and args[0] > 55:
        raise ValueError("Outside the supported concentration model")
    if not t.condition(*args):
        raise ValueError("Inputs violate the formula assumptions")


def values(t: NumericalTemplate, givens: dict, *, generation=False) -> tuple:
    if not isinstance(givens, dict) or givens.keys() != t.inputs.keys():
        raise ValueError(f"Expected {list(t.inputs)}")
    args = tuple(v.read(givens[k], generation=generation) for k, v in t.inputs.items())
    validate_physical_constraints(t, args)
    return args


@lru_cache
def latex(key: str) -> str:
    t = get_template(key)
    return (
        s.latex(s.Symbol(t.formula.split(" = ")[0]))
        + " = "
        + s.latex(
            t.calculate(
                *(
                    s.Symbol({"mass": "m", "velocity": "v", "theta": "theta"}.get(k, k))
                    for k in t.inputs
                )
            )
        )
    )


def solve_template(template_id: str, givens: dict) -> NumericalResult:
    t = get_template(template_id)
    args = values(t, givens)
    x = checked_value(t, args)
    original = {
        k: GivenValue.model_validate(v) if isinstance(v, dict) else v
        for k, v in givens.items()
    }
    return describe(t, args, x, quantity(x, t.unit), original)


def checked_value(t: NumericalTemplate, args: tuple) -> s.Expr:
    x = t.calculate(*args)
    if not t.verify(x, *args):
        raise ArithmeticError("Independent check failed")
    return x


def describe(
    t: NumericalTemplate, args: tuple, x: s.Expr, answer: str, original=None
) -> NumericalResult:
    ref = reference(t)
    steps = feedback(t, args, x, answer, original or {})
    if ref.verified:
        steps.append(
            f"NCERT {ref.edition}, {ref.chapter}, {ref.section}, p. {ref.page}"
        )
    return NumericalResult(
        template_id=t.template_id,
        exact=str(x),
        unit=t.unit,
        answer=answer,
        formula=t.formula,
        formula_latex=latex(t.template_id),
        steps=steps,
        steps_latex=latex_steps(t, args, x, original or {}, latex(t.template_id)),
        ncert_reference=ref,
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
    t: NumericalTemplate,
    args: tuple,
    x: s.Expr | None = None,
    stats: GenerationStats | None = None,
    digits=3,
) -> list[Distractor]:
    if x is None:
        x = checked_value(t, args)
    if stats is None:
        stats = GenerationStats()
    seen = {quantity(x, t.unit, digits)}
    wrong = []
    for tag, msg, value in candidates(t, args, x):
        try:
            label = quantity(value, t.unit, digits)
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


def stem(t, givens, variant=0):
    labels = {
        k: quantity(s.Rational(str(g.value)), g.unit, 70) for k, g in givens.items()
    }
    wording = t.wording
    if variant == 1:
        wording = (
            wording.replace("Find ", "Calculate ")
            .replace(", find ", ", calculate ")
            .replace(
                "How many molecules are in", "Determine the number of molecules in"
            )
        )
    elif variant == 2:
        context, sep, task = wording.partition(". Find ")
        if sep:
            wording = "Determine " + task + " " + context + "."
        else:
            wording = (
                wording.replace("Find ", "Determine ")
                .replace(", find ", ", determine ")
                .replace(
                    "How many molecules are in", "Calculate the molecular count in"
                )
            )
    elif variant != 0:
        raise ValueError("Unknown wording")
    return wording.format(**labels)


def fingerprint(q):
    t = get_template(q.template_id)
    args = values(t, q.givens)
    if set(t.inputs) == {"R1", "R2"}:
        args = tuple(sorted(args))
    return (t.template_id, t.formula, t.unit, args)


def draw(t, rng, mode):
    data = {}
    for k, v in t.inputs.items():
        if v.choices:
            choices = v.choices
            if k == "theta" and mode == "conceptual":
                choices = (90,)
            if k == "theta" and mode != "conceptual":
                choices = tuple(x for x in choices if x != 90) + (
                    (90,) if mode == "mixed" and rng.randrange(12) == 0 else ()
                )
            n = rng.choice(choices)
        else:
            low, high = v.minimum_tick, v.maximum_tick
            if mode == "easy":
                high = max(low, high // 2)
            if mode == "hard" and low > 0:
                low = max(low, high // 2)
            n = rng.randint(low, high)
            if v.divisor != 1:
                n = n / v.divisor
        unit = v.unit
        if mode == "hard" and unit in {"kg", "L", "m/s"}:
            unit, scale = {"kg": ("g", 1000), "L": ("mL", 1000), "m/s": ("km/h", 3.6)}[
                unit
            ]
            n = round(n * scale, 6)
        data[k] = GivenValue(value=n, unit=unit)
    return data


def trivial(t, args):
    d = dict(zip(t.inputs, args, strict=True))
    return (
        any(d.get(k) == 0 for k in ("I", "velocity", "t", "a"))
        or t.calculate(*args) == 0
    )


class GenerationExhausted(RuntimeError):
    """The session could not find a fresh question within its retry budget."""


def generate_question(
    template_id: str,
    seed: int | None = None,
    *,
    stats: GenerationStats | None = None,
    mode="mixed",
    seen=None,
) -> GeneratedQuestion:
    t = get_template(template_id)
    rng = Random(seed)
    stats = stats if stats is not None else GenerationStats()
    if mode not in {"mixed", "standard", "conceptual", "easy", "medium", "hard"}:
        raise ValueError("Unknown practice mode")
    for attempt in range(RETRIES):
        if attempt:
            stats.retries += 1
        givens = draw(t, rng, mode)
        try:
            args = values(t, givens, generation=True)
            if (
                mode != "conceptual"
                and (mode != "mixed" or t.topic in {"ohms law", "kinetic energy"})
                and trivial(t, args)
            ):
                continue
        except ValueError:
            stats.invalid_inputs += 1
            continue
        question = assemble(t, givens, args, rng, stats)
        if question is not None:
            if seen is not None:
                key = fingerprint(question)
                if key in seen:
                    continue
                seen.add(key)
            return question
    raise GenerationExhausted(
        f"Exhausted {RETRIES} attempts to find a distinct valid question for {template_id}, seed {seed}"
    )


def option_pool(t, args, x, stats):
    for digits in range(3, 7):
        wrong = distractors(t, args, x, stats, digits)
        if len(wrong) == 3:
            return digits, wrong
    return 6, []


def assemble(
    t: NumericalTemplate,
    givens: dict[str, GivenValue],
    args: tuple,
    rng: Random,
    stats: GenerationStats,
) -> GeneratedQuestion | None:
    x = checked_value(t, args)
    digits, wrong = option_pool(t, args, x, stats)
    result = describe(t, args, x, quantity(x, t.unit, digits), givens)
    if len(wrong) != 3:
        stats.exhausted_pools += 1
        return None
    labels = list("ABCD")
    rng.shuffle(labels)
    key = labels.pop()
    mistakes = dict(zip(labels, wrong, strict=True))
    options = {k: result.answer if k == key else mistakes[k].value for k in "ABCD"}
    variant = rng.randrange(3)
    return GeneratedQuestion(
        **dict(result),
        subject=t.subject,
        chapter=t.chapter,
        difficulty=t.difficulty,
        question=stem(t, givens, variant),
        variant=variant,
        givens=givens,
        options=options,
        precision=digits,
        selected_option=key,
        distractors=mistakes,
    )


def validate_question(question: GeneratedQuestion) -> bool:
    q = question
    try:
        t = get_template(q.template_id)
        args = values(t, q.givens, generation=True)
        expected = checked_value(t, args)
        digits, pool = option_pool(t, args, expected, GenerationStats())
        canonical = describe(
            t, args, expected, quantity(expected, t.unit, digits), q.givens
        )
        wrong = {d.tag: d for d in pool}
        return bool(
            q.precision == digits
            and q.track == canonical.track
            and q.steps == canonical.steps
            and q.formula_latex == canonical.formula_latex
            and q.ncert_reference == canonical.ncert_reference
            and len(wrong) == 3
            and q.exact == str(expected)
            and q.unit == t.unit
            and q.subject == t.subject
            and q.chapter == t.chapter
            and q.difficulty == t.difficulty
            and q.steps_latex == canonical.steps_latex
            and q.question == stem(t, q.givens, q.variant)
            and q.formula == t.formula
            and set(q.options) == set("ABCD")
            and len(set(q.options.values())) == 4
            and q.options[q.selected_option]
            == q.answer
            == quantity(expected, t.unit, digits)
            and set(q.distractors) == set("ABCD") - {q.selected_option}
            and {d.tag for d in q.distractors.values()} == wrong.keys()
            and all(
                d == wrong[d.tag] and d.value == q.options[k]
                for k, d in q.distractors.items()
            )
        )
    except (ValueError, KeyError, ArithmeticError, TypeError, AttributeError):
        return False


def generate_questions(
    subject: str,
    count: int,
    difficulty: str | None = None,
    seed: int | None = None,
    *,
    mode=None,
) -> list[GeneratedQuestion]:
    pool = [
        t.template_id
        for t in templates
        if t.subject == subject and difficulty in (None, t.difficulty)
    ]
    if not pool or type(count) is not int or count < 1:
        raise ValueError("Unsupported subject, difficulty or count")
    rng = Random(seed)
    seen = set()
    questions = []
    while len(questions) < count:
        if not pool:
            raise RuntimeError(
                "No more distinct questions within the session retry budget"
            )
        key = rng.choice(pool)
        try:
            questions.append(
                generate_question(
                    key,
                    rng.getrandbits(64),
                    seen=seen,
                    mode=mode or difficulty or "standard",
                )
            )
        except GenerationExhausted:
            pool.remove(key)
    return questions


def solve_supported(template_id: str, givens: dict) -> dict:
    """Adapter for a structured router. Never infer missing inputs."""
    try:
        result = solve_template(template_id, givens)
    except ValueError as exc:
        return {"status": "unsupported", "reason": str(exc)}
    return {
        "status": "solved",
        "track": "B",
        "result": result.model_dump(by_alias=True),
    }
