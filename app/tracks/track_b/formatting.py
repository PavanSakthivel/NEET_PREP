"""Student-facing displays. Keep the exact SymPy expression for grading."""

import re
from decimal import Decimal, localcontext
from functools import lru_cache

import sympy as s

SUPER = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def superscript(n):
    return str(n).translate(SUPER)


def display_unit(unit):
    return {"degree": "°", "dimensionless": "", "ohm": "Ω", "kohm": "kΩ"}.get(
        unit, unit.replace("^2", "²").replace("^3", "³")
    )


def latex_unit(unit):
    if unit == "dimensionless" or not unit:
        return ""
    label = (
        unit.replace("ohm", r"\Omega").replace("%", r"\%").replace("degree", r"^\circ")
    )
    return r"\mathrm{" + label + "}"


def latex_value(x):
    return s.latex(x)


@lru_cache(maxsize=30000)
def decimal_value(x, digits=3):
    x = s.sympify(x, strict=True)
    if x.is_real is not True or x.is_finite is not True:
        raise ValueError("Expected a real finite value")
    with localcontext() as ctx:
        ctx.prec = digits
        ctx.rounding = "ROUND_HALF_EVEN"
        if x.is_Integer and abs(x) < 1000000:
            return Decimal(int(x))
        return (
            Decimal(int(x.p)) / Decimal(int(x.q))
            if x.is_Rational
            else Decimal(str(x.evalf(digits + 10)))
        ).normalize()


def number(x, digits=3):
    n = decimal_value(x, digits)
    if -4 <= n.adjusted() < 6:
        return format(n, "f")
    return f"{format(n, 'E').split('E')[0]} × 10{superscript(n.adjusted())}"


def quantity(x, unit, digits=3):
    label = display_unit(unit)
    return number(x, digits) + ("" if label in ("", "°") else " ") + label


def feedback(t, args, x, answer, original):
    symbols = {
        "mass": "m",
        "velocity": "v",
        "theta": "θ",
        "amount": "V" if t.unit == "mol/L" else "mₛ",
        "result": "M₂",
        "initial": "V₁",
        "final": "V₂",
        "avg": "v̄",
    }
    names = dict(zip(t.inputs, args, strict=True))
    target, expression = t.formula.split(" = ")
    target = symbols.get(target, target)

    def render(match):
        return symbols.get(match[0], match[0])

    pattern = r"[a-zA-Z][a-zA-Z0-9_]*"
    expression = expression.replace("cos_deg", "cos°").replace("sqrt", "√")
    formula = target + " = " + re.sub(pattern, render, expression)
    substitute = re.sub(
        pattern,
        lambda m: "(" + number(names[m[0]], 70) + ")" if m[0] in names else m[0],
        expression,
    )
    given = []
    conversions = []
    for key, var in t.inputs.items():
        raw = original.get(key)
        unit = getattr(raw, "unit", var.unit)
        value = s.Rational(str(raw.value)) if hasattr(raw, "value") else names[key]
        name = symbols.get(key, key)
        given.append(name + " = " + quantity(value, unit, 70))
        if unit != var.unit:
            from .base import factor

            conversions.append(
                f"Convert {name}: {number(value, 70)} × {factor(unit, var.unit)} = {quantity(names[key], var.unit, 70)}"
            )
    calculation = number(x, 70) if x.is_Rational and (10**70 % x.q == 0) else str(x)
    if "velocity" in names:
        calculation = (
            f"{number(names['mass'], 70)} × {number(names['velocity'] ** 2, 70)} / 2"
        )
    if not x.is_Rational:
        calculation = str(x).replace("sqrt", "√")
    steps = [
        "Given: " + ", ".join(given),
        "Required: " + target,
        *conversions,
        "Formula: " + formula,
        f"Substitute: {target} = {substitute}",
        "Calculate: " + target + " = " + calculation,
        f"Final answer: {answer}",
    ]
    return steps


def latex_steps(t, args, x, original, formula):
    from .base import factor

    steps = []
    for (k, v), value in zip(t.inputs.items(), args, strict=True):
        name = {"mass": "m", "velocity": "v", "theta": r"\theta"}.get(k, k)
        raw = original.get(k)
        prefix = ""
        if getattr(raw, "unit", v.unit) != v.unit:
            prefix = (
                s.latex(s.Rational(str(raw.value)))
                + r"\,"
                + latex_unit(raw.unit)
                + " = "
                + s.latex(s.Rational(str(raw.value)))
                + r"\times "
                + s.latex(factor(raw.unit, v.unit))
                + " = "
            )
        steps.append(
            name + " = " + prefix + latex_value(value) + r"\," + latex_unit(v.unit)
        )
    steps.append(formula)
    expr = t.formula.split(" = ")[1]
    mapping = dict(zip(t.inputs, args, strict=True))
    expr = re.sub(
        r"[a-zA-Z][a-zA-Z0-9_]*",
        lambda m: "(" + s.latex(mapping[m[0]]) + ")" if m[0] in mapping else m[0],
        expr,
    )
    steps.append(
        expr.replace("×", r"\times")
        .replace("²", "^2")
        .replace("cos_deg", r"\cos_{\rm deg}")
        .replace("sqrt", r"\operatorname{sqrt}")
        .replace("log10", r"\log_{10}")
        .replace("^23", "^{23}")
    )
    steps.append(latex_value(x) + r"\," + latex_unit(t.unit))
    return steps
