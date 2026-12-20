"""Route a question to Track A (recall), B (computation) or C (concept).

Plan, Section 5: Biology and inorganic chemistry -> A; physics and physical-chemistry
numericals -> B; physics conceptual and organic named-reaction / reagent recall -> C.

Rules, in order:
  1. A calculation question -> B. app.answer asks Track B's solver first, which also recognises
     calculations this keyword check misses.
  2. A question that names a reaction, test or reagent in the Track C table -> C, unless the
     subject is biology or physics. A reagent cue alone (e.g. "Zn-Hg", "CrO2Cl2") routes to C
     when the subject is chemistry, or when the subject is unknown and the cue is a formula.
  3. Subject physics (not numerical) -> C.
  4. Everything else -> A.

The subject comes from the caller (UI chapter choice, PYQ paper section). It is never guessed
from the text: a wrong guess would route biology questions away from their engine.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.tracks.concept_table import Reaction, ReactionTable, load_table
from app.tracks.numerical import is_numerical_question

Track = Literal["A", "B", "C"]


@dataclass
class Route:
    track: Track
    reason: str
    reactions: list[Reaction] = field(default_factory=list)


def _full_text(question: str, options: dict[str, str] | None) -> str:
    opts = " ".join((options or {}).get(k, "") or "" for k in "ABCD")
    return f"{question} {opts}".strip()


def route_question(
    question: str,
    options: dict[str, str] | None = None,
    subject: str | None = None,
    *,
    table: ReactionTable | None = None,
) -> Route:
    subject = (subject or "").strip().lower() or None
    if is_numerical_question(question, options):
        return Route("B", "numerical")

    table = table or load_table()
    text = _full_text(question, options)
    if subject not in {"biology", "physics"}:
        named = table.mentioned_in(text)
        if named:
            return Route("C", "named_reaction", named)
        cued = table.cue_matches(text, strong_only=subject != "chemistry")
        if cued:
            return Route("C", "reagent_cue", cued)

    if subject == "physics":
        return Route("C", "physics_conceptual")
    return Route("A", "recall")
