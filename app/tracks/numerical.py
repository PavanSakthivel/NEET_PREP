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
  - dimensional-formula questions.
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


def is_numerical_question(question: str, options: dict[str, str] | None = None) -> bool:
    """True if the question asks for a computed value (to be handled by Track B, not Track A)."""
    if _DIMENSION_Q.search(question):
        return True
    opts = [v for v in (options or {}).values() if v]
    signals = 0
    if _CALC_VERB.search(question):
        signals += 1
    if _NUM_UNIT.search(question):
        signals += 1
    if len(opts) >= 3 and all(_HAS_DIGIT.search(o) for o in opts) and _HAS_DIGIT.search(question):
        signals += 1
    return signals >= 2
