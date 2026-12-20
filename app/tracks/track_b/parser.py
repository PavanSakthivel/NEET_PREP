"""Parse bounded decimal literals and allowlisted units, never expressions."""

import re

from .base import GivenValue, factor
from .matcher import Refusal

NUM = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[Ee][+-]?\d+)?"
UNIT = r"mol/kg|mol/L|mmol/L|L/mol|kg/mol|g/mol|km/h|cm/s\^2|m/s\^2|cm/s|m/s|cm\^3|kohm|ohm|degree|dioptre|molecules|mmol|mol|mL|L|kg|mg|g|km|cm|mm|min|ms|mV|mA|kN|kW|kJ|[VANJWsmh%]"
MEASURE = re.compile(r"(?<![\w.^/+-])(" + NUM + r")\s*(" + UNIT + r")(?![\w/^])")
ALIASES = {
    r"kilograms?": "kg",
    r"seconds?|secs?": "s",
    r"minutes?": "min",
    r"kmph": "km/h",
    r"ohms?": "ohm",
    r"degrees?": "degree",
    r"dioptres?": "dioptre",
    r"volts?": "V",
    r"amperes?|amps?": "A",
    r"joules?": "J",
    r"newtons?": "N",
    r"watts?": "W",
    r"litres?": "L",
    r"grams?": "g",
}


def normalize(text):
    text = text.replace("−", "-").replace("°", " degree").replace("⁺", "+")
    text = re.sub("[\u03a9\u2126]", "ohm", text)  # Greek omega and the separate ohm sign
    text = text.translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")).replace("H3O+", "H+")
    text = re.sub(r"10\^(?:\{([+-]?\d+)\}|\(([+-]?\d+)\))", lambda m: "10^" + (m[1] or m[2]), text)
    text = re.sub(r"(?<=\d)(\s*)ml\b", r"\1mL", text)
    text = re.sub(
        r"[⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+",
        lambda m: "^" + m[0].translate(str.maketrans("⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "-0123456789")),
        text,
    )
    text = re.sub(r"(\d+(?:\.\d+)?)\s*[×x*]\s*10\^([+-]?\d+)", r"\1e\2", text)
    text = re.sub(r"(?<!\w)10\^([+-]?\d+)", r"1e\1", text)
    text = re.sub(
        r"\bm\s+s\^-([12])", lambda m: "m/s" if m[1] == "1" else "m/s^2", text
    )
    text = re.sub(r"\b(k?g)\s+mol\^-1(?!\d)", r"\1/mol", text)
    text = re.sub(r"\bmol\s+(?:L\^-1|dm\^-3)(?!\d)", "mol/L", text)
    for pat, repl in ALIASES.items():
        text = re.sub(r"\b(?:" + pat + r")\b", repl, text, flags=re.IGNORECASE)
    return " ".join(text.split())


MOLAR = re.compile(r"(?<![\w.^/+-])(" + NUM + r")\s*M(?![\w/^=])")


def read_molar(text):
    """Write "0.5 M" as "0.5 mol/L". Only call this when a concentration is expected: in physics
    "2M" is twice a mass M."""
    return MOLAR.sub(r"\1 mol/L", text)


def split_options(text, options):
    chunks = re.split(r"(?<!\w)(?:\(([A-D])\)|([A-D])[.)](?=\s*\d))", text)
    if len(chunks) > 1:
        if options is not None:
            raise Refusal("ambiguous", "Two sets of choices")
        options = {
            a or b: v.strip()
            for a, b, v in zip(chunks[1::3], chunks[2::3], chunks[3::3], strict=True)
        }
        if len(options) * 3 + 1 != len(chunks):
            raise Refusal("invalid_input", "Repeated option")
        text = chunks[0]
    if options is not None and (
        not isinstance(options, dict)
        or not 2 <= len(options) <= 4
        or not set(options) <= set("ABCD")
    ):
        raise Refusal("invalid_input", "Use two to four labelled options")
    return normalize(text), options


ROLES = {
    "u": r"u|initial velocity|initial speed|object distance|starts at|from",
    "v": r"v|final velocity|to",
    "f": r"f|focal length",
    "anode": "anode",
    "cathode": "cathode",
    "initial": "initial volume|dilute|diluting|from|initial",
    "final": "final volume|to|final",
    "solute": "solute(?: mass)?",
    "total": "total(?: mass)?|solution mass",
    "A": r"\[?A\]?",
    "B": r"\[?B\]?",
    "C": r"\[?C\]?",
}


def extract(t, text):
    text = re.sub(
        r"\b(?:question|problem|item)\s*#?\d+\s*[:.)]", "", text, flags=re.IGNORECASE
    )
    data = {}
    if (
        re.search(
            r"\b(?:from rest|initially at rest|starts at rest)\b", text, re.IGNORECASE
        )
        and "u" in t.inputs
    ):
        data["u"] = GivenValue(value=0, unit="m/s")
    if t.topic == "kinetic energy" and "from rest" in text.lower():
        raise Refusal("ambiguous", "Specify the speed at the requested instant")
    if "z" in t.inputs:
        m = re.search(
            r"\b(?:z|electron count per metal ion)\s*(?:is|=)\s*(\d+)\b",
            text,
            re.IGNORECASE,
        )
        if m:
            data["z"] = GivenValue(value=m[1], unit="dimensionless")
            text = text[: m.start()] + text[m.end() :]
        text = re.sub(r"100\s*% efficiency|96500 C/mol", "", text)
    if t.unit == "molecules":
        text = text.replace("6.022e23 per mole", "")
    if t.topic == "ph":
        text = text.replace("relative to 1 mol/L", "")
    spans = list(MEASURE.finditer(text))
    residue = MEASURE.sub("", text)
    if re.search(r"\d", residue.replace("H3O+", "")):
        raise Refusal("invalid_input", "Unassigned number or unknown unit")
    for i, m in enumerate(spans):
        raw, unit = m.groups()
        names = []
        for k, v in t.inputs.items():
            try:
                factor(unit, v.unit)
            except ValueError:
                continue
            names.append(k)
        if not names:
            raise Refusal("invalid_input", "Unexpected measurement " + m[0])
        # Explicit labels must agree with the dimension, even when a swap
        # would otherwise produce a complete input dictionary.
        before = text[: m.start()]
        for pattern, role in (
            (r"mass", "mass"),
            (r"(?:speed|velocity)", "velocity"),
            ("current", "I"),
            ("resistance", "R"),
            ("acceleration", "a"),
            ("molar mass", "M"),
            ("focal length", "f"),
            ("object distance", "u"),
        ):
            if role not in t.inputs or (
                role == "mass"
                and re.search(r"molar mass\s*(?:of|is|=)?\s*$", before, re.IGNORECASE)
            ):
                continue
            if role not in names and re.search(
                r"\b" + pattern + r"\s*(?:of|is|=)?\s*$", before, re.IGNORECASE
            ):
                raise Refusal("invalid_input", "Measurement conflicts with " + role)
        if names == ["R1", "R2"]:
            name = names[0] if "R1" not in data else "R2"
        elif len(names) == 1:
            name = names[0]
        else:
            left = text[spans[i - 1].end() if i else 0 : m.start()]
            right = text[m.end() : spans[i + 1].start() if i + 1 < len(spans) else None]
            labels = [
                k
                for k in names
                if re.search(
                    r"(?<!\w)(?:" + ROLES[k] + r")\s*(?:is|of|=|:)?\s*$",
                    left,
                    re.IGNORECASE,
                )
            ]
            if not labels:
                labels = [
                    k
                    for k in names
                    if re.match(
                        r"\s*(?:(?:of|at) (?:the )?)?(?:" + ROLES[k] + r")(?!\w)",
                        right,
                        re.IGNORECASE,
                    )
                ]
            if len(labels) != 1:
                raise Refusal("ambiguous", "Label the quantities " + ", ".join(names))
            name = labels[0]
        if name in data:
            raise Refusal("ambiguous", "Repeated " + name)
        data[name] = GivenValue(value=re.sub(r"^([+-]?)\.", r"\g<1>0.", raw), unit=unit)
    missing = t.inputs.keys() - data.keys()
    if missing:
        raise Refusal("missing_information", "Supply " + ", ".join(sorted(missing)))
    return data
