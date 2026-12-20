"""Detect numerical / calculation questions so Track A does not answer them.

Plan rule: an LLM's arithmetic is never trusted. A question that asks the student to compute
something must go to Track B (parametric templates where code computes the answer). Until
Track B exists, Track A refuses these instead of returning an LLM-computed answer with an NCERT
citation attached, which would make a guess look verified.

This is a cheap, dependency-free heuristic, tuned to avoid blocking recall questions that only
mention a number ("How many chromosomes...", "Which year..."). It looks for:
  - a calculation verb ("calculate", "find the value of", "what is the magnitude of"),
  - physical quantities written as number + unit in the stem ("100 m", "5 kg", "2 mol"),
  - options that are numeric expressions (every option contains a digit),
  - dimensional-formula questions whose options are formulas (named-quantity options are recall).
Two independent signals are needed, except for the unambiguous cases below.
"""
from __future__ import annotations

import re

NUMERICAL_MSG = (
    "This looks like a numerical (calculation) question. I don't compute these from "
    "NCERT passages, because a calculated answer must come from code, not from a language model."
)

_CALC_VERB = re.compile(
    r"\b(calculate|compute|evaluate|determine the (?:value|magnitude|number|amount)"
    r"|find the (?:value|magnitude|number|amount|ratio|speed|velocity|acceleration|force|"
    r"work|energy|power|time|distance|height|range|current|resistance|charge|mass|"
    r"moment of inertia|period|frequency|wavelength|pH|molarity|molality|percentage)"
    r"|what is the (?:value|magnitude|ratio|speed|velocity|acceleration|force|"
    r"work done|energy|power|time|distance|height|range|current|resistance|charge|"
    r"moment of inertia|period|frequency|wavelength|pH|molarity|molality|percentage)"
    r"|how (?:much|far|fast|long|high)\b)",
    re.I,
)
# Case-sensitive on purpose: "5 M" / "3 A" style single letters must be real units.
_NUM_UNIT = re.compile(
    r"(?<![\w.])\d+(?:\.\d+)?\s*(?:×\s*10\^?-?\d+\s*)?"
    r"(?:km|cm|mm|nm|m|kg|mg|g|ms|s|N|kJ|J|W|V|mA|Hz|K|°C|°|mol|M|mL|L|eV|Pa|atm|rad|T|Wb|ohm|Ω)"
    r"(?![A-Za-z])"
)
_DIMENSION_Q = re.compile(r"dimensional (?:formula|formulae)|dimensions of|dimensionally", re.I)
_HAS_DIGIT = re.compile(r"\d")
# An option written as a formula ("[M L^-1 T^-2]", "ML2T-2", "M^0 L^1") rather than a named quantity.
_FORMULA_OPTION = re.compile(r"[\d\[\]^⁰¹²³⁴⁵⁶⁷⁸⁹⁻]|\b[MLTAK]{2,}\b|\b[MLT]\s*[-−]")


def is_numerical_question(question: str, options: dict[str, str] | None = None) -> bool:
    """True if the question asks for a computed value (to be handled by Track B, not Track A)."""
    opts = [v for v in (options or {}).values() if v]
    # "Which quantity has the same dimensions as pressure? Force / Young's modulus / ..." is a
    # recall question: its options are named quantities, not formulas to derive. Only refuse a
    # dimensions question when there are no options or the options are dimensional formulas.
    if _DIMENSION_Q.search(question) and (
        len(opts) < 3 or any(_FORMULA_OPTION.search(o) for o in opts)
    ):
        return True
    signals = 0
    if _CALC_VERB.search(question):
        signals += 1
    if _NUM_UNIT.search(question):
        signals += 1
    if len(opts) >= 3 and all(_HAS_DIGIT.search(o) for o in opts) and _HAS_DIGIT.search(question):
        signals += 1
    return signals >= 2
