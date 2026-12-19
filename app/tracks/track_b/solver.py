"""Public adapter for typed numerical requests. No retrieval or model access."""

import re

import sympy as s

from .base import factor
from .computation import checked_value, get_template, solve_template, values
from .formatting import decimal_value
from .matcher import Refusal, match
from .parser import NUM, UNIT, extract, normalize, split_options


def select(t, x, options):
    matches = []
    for letter, value in options.items():
        if not isinstance(value, (str, int, float)) or len(str(value)) > 150:
            raise Refusal("invalid_input", "Invalid option")
        m = re.fullmatch(
            f"({NUM})(?:/([1-9][0-9]*))?\\s*({UNIT})?",
            normalize(str(value)).rstrip("."),
        )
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


def solve_numerical_question(
    question: str, options: dict | None = None, subject: str | None = None
):
    """Return a terminal Track B response. Only solved responses carry a key."""
    try:
        if not isinstance(question, str) or not 0 < len(question) <= 3000:
            raise ValueError("Expected 1–3000 characters")
        text, choices = split_options(question, options)
        t = get_template(match(text))
        if subject and subject != t.subject:
            raise Refusal("unsupported", "Subject mismatch")
        data = extract(t, text)
        args = values(t, data)
        result = solve_template(t.template_id, data)
        key = select(t, checked_value(t, args), choices) if choices else None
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
