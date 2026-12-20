"""Public adapter for typed numerical requests. No retrieval or model access."""

import re

import sympy as s

from types import SimpleNamespace

from .base import FormulaReference, NumericalResult, factor
from .computation import (
    checked_value,
    describe,
    get_template,
    solve_template,
    validate_physical_constraints,
    values,
)
from .formatting import decimal_value, quantity
from .matcher import Refusal, match
from .parser import NUM, UNIT, extract, normalize, read_molar, split_options
from .twists import bind, check_wording, read_twists, wire_question


def select(t, x, options):
    matches = []
    for letter, value in options.items():
        if not isinstance(value, (str, int, float)) or len(str(value)) > 150:
            raise Refusal("invalid_input", "Invalid option")
        shown = normalize(str(value)).rstrip(".")
        if t.unit == "mol/L":
            shown = read_molar(shown)
        m = re.fullmatch(f"({NUM})(?:/([1-9][0-9]*))?\\s*({UNIT})?", shown)
        if not m or re.search(r"[Ee][+-]?\d{3}", m[1]):
            raise Refusal("invalid_input", "Expected numeric options")
        ratio = factor(m[3] or t.unit, t.unit)
        candidate = s.Rational(m[1]) / int(m[2] or 1) * ratio
        if candidate == x or any(
            s.Rational(str(decimal_value(x, d))) == candidate for d in range(3, 13)
        ):
            matches.append(letter)
    if len(matches) != 1:
        raise Refusal(
            "ambiguous" if matches else "no_matching_option",
            "Expected exactly one equivalent answer",
        )
    return matches[0]


def short(line):
    """Trim endless decimals (1/3 as 0.333...) in shown steps. The calculation itself is exact."""
    return re.sub(r"\d+\.\d{7,}", lambda m: f"{float(m[0]):.6g}", line)


def solve_changed(t, args, twists, data):
    """Solve with the changes the question describes, showing each one as its own step."""
    factors, total, unit = bind(twists, t, data)
    new = tuple(x * factors.get(k, 1) for k, x in zip(t.inputs, args, strict=True))
    validate_physical_constraints(t, new)
    if any(tw.role == "slowing" for tw in twists) and "t" in t.inputs:
        now = dict(zip(t.inputs, new, strict=True))
        if now["a"] * now["u"] > 0 or (now["u"] + now["a"] * now["t"]) * now["u"] < 0:
            raise Refusal("ambiguous", "It would stop before the given time: ask about a time while it still moves")
    x = checked_value(t, new)
    result = describe(t, new, x, quantity(x, t.unit))
    given = ", ".join(
        f"{k} = {quantity(a, v.unit, 12)}"
        for (k, v), a in zip(t.inputs.items(), args, strict=True)
    )
    steps = ["Given: " + given, *("Change: " + tw.note for tw in twists)]
    steps += [line.replace("Given:", "Use:", 1) for line in result.steps]
    final, shown = x * total, unit or t.unit
    if total != 1 or shown != t.unit:
        steps[-1] = steps[-1].replace("Final answer", "Before the change")
        steps.append(f"Final answer: {quantity(x, '')} × {total} = {quantity(final, shown)}")
    result = result.model_copy(
        update={
            "exact": str(final),
            "answer": quantity(final, shown),
            "unit": shown,
            "steps": [short(line) for line in steps],
        }
    )
    return new, final, result


def solve_wire(x, start, changes):
    return NumericalResult(
        template_id="physics_wire_resistance",
        exact=str(x),
        answer=quantity(x, "ohm"),
        unit="ohm",
        formula="R = rho × L / A",
        formula_latex=r"R = \frac{\rho L}{A}",
        steps=[f"Given: R = {start}", *changes, f"Final answer: {quantity(x, 'ohm')}"],
        ncert_reference=FormulaReference(
            subject="physics", grade=12, chapter="Current Electricity", formula="R = rho × L / A"
        ),
    )


def solve_numerical_question(
    question: str, options: dict | None = None, subject: str | None = None
):
    """Return a terminal Track B response. Only solved responses carry a key."""
    try:
        if not isinstance(question, str) or not 0 < len(question) <= 3000:
            raise ValueError("Expected 1–3000 characters")
        text, choices = split_options(question, options)
        if wire := wire_question(text):
            x, start, changes = wire
            return {
                "status": "solved",
                "track": "B",
                "template_id": "physics_wire_resistance",
                "givens": {"R": start},
                "selected_option": (
                    select(SimpleNamespace(unit="ohm"), x, choices) if choices else None
                ),
                "result": solve_wire(x, start, changes).model_dump(by_alias=True),
            }
        text, twists = read_twists(text)
        t = get_template(match(text))
        if subject and subject != t.subject:
            raise Refusal("unsupported", "Subject mismatch")
        if any(v.unit == "mol/L" for v in t.inputs.values()):
            text = read_molar(text)
        data = extract(t, text)
        args = values(t, data)
        # Last, so that a missing or conflicting measurement is reported first.
        check_wording(text)
        if twists:
            args, x, result = solve_changed(t, args, twists, data)
        else:
            x, result = checked_value(t, args), solve_template(t.template_id, data)
        key = select(t, x, choices) if choices else None
        return {
            "status": "solved",
            "track": "B",
            "template_id": t.template_id,
            "givens": {k: str(v) for k, v in zip(t.inputs, args, strict=True)},
            "selected_option": key,
            "result": result.model_dump(by_alias=True),
        }
    except Refusal as error:
        return {"track": "B", "status": error.status, "reason": str(error)}
    except ValueError as error:
        return {"track": "B", "status": "invalid_input", "reason": str(error)}
