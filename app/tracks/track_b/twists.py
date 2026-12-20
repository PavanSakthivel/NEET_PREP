"""Wording that changes the numbers: "its speed is halved", "at the highest point", "cut into 3".

The grammar in matcher/parser binds measurements to a formula and used to ignore everything else,
so "5 kg at 20 m/s is brought to half its speed" was solved with 20 m/s. Two steps prevent that:

  1. `read_twists` recognises a fixed set of changes, removes their words from the question and
     returns them as exact factors on one input or on the result.
  2. `check_wording` then requires EVERY remaining word to be known not to matter. An unknown word
     means an unknown effect, so the question is refused and the word is named.

Nothing here guesses: a change that cannot be tied to one quantity is a refusal.
"""

import re
from dataclasses import dataclass

import sympy as s

from .matcher import Refusal
from .parser import MEASURE, NUM

RESULT = "result"


@dataclass(frozen=True)
class Twist:
    role: str  # quantity noun ("speed"), RESULT, or "measure" for one exact measurement
    factor: s.Rational
    note: str
    measure: tuple[str, str] | None = None  # (value, unit) when role == "measure"
    unit: str | None = None  # new unit of the result, e.g. atoms instead of molecules


# ---- multipliers -------------------------------------------------------------------------------
_PARTS = {"half": 2, "third": 3, "fourth": 4, "quarter": 4, "fifth": 5, "tenth": 10}
_COUNT = {"one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
          "eight": 8, "ten": 10}
_WORDS = {"double": 2, "twice": 2, "thrice": 3, "triple": 3, "quadruple": 4}
K = (
    r"(?:(?:one|a|an|two|three|four)[ -](?:half|third|fourth|quarter|fifth|tenth)s?|half|"
    r"(?:two|three|four|five|six|eight|ten|\d+(?:\.\d+)?) times|double|twice|thrice|triple|quadruple)"
)
_VERB = {"halv": s.Rational(1, 2), "doubl": s.Integer(2), "tripl": s.Integer(3), "quadrupl": s.Integer(4)}
V = r"(?:halv|doubl|tripl|quadrupl)"
UP = r"(?:increas(?:ed|es)|rais(?:ed|es)|brought|changed|changes|made|becomes?|grows|rises)"
DOWN = r"(?:reduc(?:ed|es)|decreas(?:ed|es)|lower(?:ed|s)|slow(?:ed|s)(?: down)?|falls|drops)"


def multiplier(phrase: str) -> s.Rational:
    words = phrase.lower().replace("-", " ").split()
    if words[-1] == "times":
        return s.Rational(str(_COUNT.get(words[0], words[0])))
    if words[0] in _WORDS:
        return s.Integer(_WORDS[words[0]])
    part = words[-1].rstrip("s") if words[-1] != "half" else "half"
    return s.Rational(_COUNT[words[0]] if len(words) > 1 else 1, _PARTS[part])


# ---- quantities --------------------------------------------------------------------------------
# Noun -> input names it may mean, in order. The template decides which one exists.
ROLES = {
    "speed": ("velocity",), "velocity": ("velocity",),
    "initial speed": ("u",), "initial velocity": ("u",),
    "mass": ("mass",), "current": ("I",), "resistance": ("R",), "voltage": ("V",),
    "height": ("h",), "gravity": ("g",), "acceleration due to gravity": ("g",),
    "force": ("F",), "displacement": ("d",), "distance": ("d",), "time": ("t",),
    "focal length": ("f",), "acceleration": ("a",), "volume": ("amount",), "work": ("W",),
    "kinetic energy": (RESULT,), "potential energy": (RESULT,),
}
Q = "(?:" + "|".join(sorted(ROLES, key=len, reverse=True)) + ")"
OWN = r"(?:its|the|their|whose|his|her)"
OF_IT = rf"(?:(?: of)? {OWN}(?: (?:initial|original|previous|earlier|first))?(?: (?:value|{Q}))?| as (?:much|large|great))?"
END = r"(?=\s*(?:[.,;?]|$|and\b|while\b|then\b|find\b|calculate\b|of \d|from \d|to \d|by a\b))"


def _noun(text: str) -> str:
    return " ".join(text.lower().split())


def _scaled(noun: str, k: s.Rational, after: str) -> Twist:
    # "doubles its speed to 20 m/s": the number given is already the new value.
    if re.match(r"\s*to \d", after):
        return Twist(noun, s.Integer(1), f"The {noun} given is the value after the change")
    return Twist(noun, k, f"The {noun} changes to {k} of its given value" if k < 1
                 else f"The {noun} becomes {k} times its given value")


def _verb_factor(word: str) -> s.Rational:
    return next(f for stem, f in _VERB.items() if word.lower().startswith(stem))


def _percent(sign: int, number: str) -> s.Rational:
    k = 1 + sign * s.Rational(number) / 100
    if k < 0:
        raise Refusal("invalid_input", "A quantity cannot lose more than 100%")
    return k


# Each rule: (pattern, builder(match, text after the match) -> (Twist, text kept in its place)).
_F = re.IGNORECASE
_SCALE_RULES = [
    # "doubles its speed", "has its kinetic energy doubled", "the current is doubled"
    (rf"(?:and |then |now )*{V}(?:es|s) {OWN} (?P<q>{Q})\b", lambda m, a: _scaled(_noun(m["q"]), _verb_factor(m[0].split()[-1 - len(m["q"].split()) - 1]), a)),
    (rf"(?:if |when |has |have |with |and |but |then )*\b{OWN} (?P<q>{Q})(?: (?:is|are|was|gets))?(?: now| then)? (?P<v>{V}(?:ed|d))\b", lambda m, a: _scaled(_noun(m["q"]), _verb_factor(m["v"]), a)),
    # "the resistance is reduced to half", "its speed becomes three times the initial value"
    (rf"(?:if |when |and |but |then )*\b{OWN} (?P<q>{Q}) (?:(?:is|are|was|gets) )?(?:then |now )?(?:{UP}|{DOWN})(?: to)? (?P<k>{K}){OF_IT}{END}", lambda m, a: _scaled(_noun(m["q"]), multiplier(m["k"]), a)),
    (rf"(?:if |when |and |but |then )*\b{OWN} (?P<q>{Q}) (?:is|are|was) (?:now )?(?P<k>{K}){OF_IT}{END}", lambda m, a: _scaled(_noun(m["q"]), multiplier(m["k"]), a)),
    # "is brought to half its speed", "slows down to one third of its initial velocity"
    (rf"(?:and |then )*(?:(?:is|was) )?(?:{UP}|{DOWN})(?: to)? (?P<k>{K})(?: of)? {OWN}(?: (?:initial|original))? (?P<q>{Q})\b", lambda m, a: _scaled(_noun(m["q"]), multiplier(m["k"]), a)),
    # "loses half its kinetic energy", "loses 20% of its speed"
    (rf"(?:and |then )*loses (?P<k>{K})(?: of)? {OWN}(?: (?:initial|original))? (?P<q>{Q})\b", lambda m, a: _scaled(_noun(m["q"]), _keep(multiplier(m["k"])), a)),
    (rf"(?:and |then )*(?P<s>loses|gains) (?P<n>\d+(?:\.\d+)?)\s*%(?: of)? {OWN}(?: (?:initial|original))? (?P<q>{Q})\b", lambda m, a: _scaled(_noun(m["q"]), _percent(-1 if m["s"].lower() == "loses" else 1, m["n"]), a)),
    # "its speed increases by 20%", "the mass is reduced by 10%"
    (rf"(?:if |when |and |but |then )*\b{OWN} (?P<q>{Q}) (?:(?:is|are|was) )?(?P<d>{UP}|{DOWN}) by (?P<n>\d+(?:\.\d+)?)\s*%", lambda m, a: _scaled(_noun(m["q"]), _percent(-1 if re.fullmatch(DOWN, m["d"], _F) else 1, m["n"]), a)),
]


def _keep(lost: s.Rational) -> s.Rational:
    if lost > 1:
        raise Refusal("invalid_input", "A quantity cannot lose more than all of itself")
    return 1 - lost


# ---- chemistry ---------------------------------------------------------------------------------
_ATOMS = {
    r"O2|oxygen gas|oxygen molecules|N2|nitrogen gas|nitrogen molecules|H2|hydrogen gas|hydrogen molecules|Cl2|chlorine gas|CO|carbon monoxide|HCl": 2,
    r"O3|ozone|CO2|carbon dioxide|H2O|water|SO2|sulphur dioxide|sulfur dioxide|NO2|N2O": 3,
    r"NH3|ammonia|SO3": 4, r"CH4|methane": 5, r"He|helium|Ne|neon|Ar|argon": 1,
    r"H2SO4|sulphuric acid|sulfuric acid": 7, r"C6H12O6|glucose": 24,
}
_IONS = {
    "H": {r"HCl|HBr|HI|HNO3|HClO4|hydrochloric acid|nitric acid": 1, r"H2SO4|sulphuric acid|sulfuric acid": 2},
    "OH": {r"NaOH|KOH|LiOH|sodium hydroxide|potassium hydroxide": 1, r"Ba\(OH\)2|Ca\(OH\)2|Sr\(OH\)2": 2},
}
# Formulas carry digits that are not measurements; which solute it is does not change molarity.
_FORMULA = re.compile(
    r"(?<![\w])(?:NaCl|KCl|HCl|HBr|HI|HNO3|HClO4|H2SO4|NaOH|KOH|LiOH|CaCl2|MgCl2|AgNO3|KMnO4|K2Cr2O7|"
    r"Na2CO3|C6H12O6|C12H22O11|(?:Ba|Ca|Sr)\(OH\)2|O2|N2|H2|Cl2|O3|CO2|H2O|SO2|NO2|N2O|NH3|SO3|CH4|CaCO3)(?![\w(])"
)

# Full names only: "carbon" alone stays unknown, as it may mean part of a compound.
_COMPOUND = re.compile(
    r"\b(?:carbon (?:di|mon)oxide|sul(?:ph|f)ur dioxide|sodium (?:chloride|hydroxide|carbonate)|potassium (?:chloride|hydroxide)|"
    r"calcium (?:carbonate|chloride)|(?:hydrochloric|sul(?:ph|f)uric|nitric) acid|ammonia|methane)\b", re.IGNORECASE)
_WATER = re.compile(r"\b(?:water|glucose|urea)\b", re.IGNORECASE)
# "moles of oxygen in 88 g of CO2" asks about one element of the compound, not about the CO2.
_ELEMENT_COUNT = re.compile(
    r"\b(?:moles|molecules|particles|amount) of (carbon|oxygen|hydrogen|nitrogen|chlorine|sodium|potassium|calcium|sul(?:ph|f)ur|[CHONS])\b",
    re.IGNORECASE)


def _species(table: dict, text: str, what: str) -> tuple[str, int]:
    found = {(m[0], n) for names, n in table.items() for m in re.finditer(rf"(?<![\w])(?:{names})(?![\w(])", text)}
    if len({n for _, n in found}) != 1 or len(found) != 1:
        raise Refusal("missing_information", f"Name one known substance, to count its {what}")
    return next(iter(found))


# ---- wires and lenses --------------------------------------------------------------------------
_WIRE = r"(?:wire|conductor|resistor|resistance)"
_STRETCH = re.compile(
    rf"(?:and |then )*(?:(?:is|was) )?(?:uniformly )?stretched(?: uniformly)? (?:to (?P<k>{K})(?: of)? (?:its|the)(?: (?:original|initial))? length|"
    rf"(?:so that|until|till) its length (?:is (?P<v>{V}(?:ed|d))|becomes (?P<k2>{K})(?: of)?(?: (?:its|the) (?:original|initial) (?:length|value))?))", _F)
_CUT_EACH = re.compile(r"\b(?:are|were) (?:each )?cut (?:in|into) (?:half|two equal (?:halves|parts|pieces))", _F)
_CUT = re.compile(r"(?:and |then )*\b(?:is|was) cut (?:in half|(?:in|into) (?P<n>two|three|four|five|six|eight|ten|\d+) equal (?:parts|pieces|halves|lengths))", _F)
_JOINED = re.compile(r"(?:,? ?(?:and |which |these |the (?:parts|pieces) )*(?:are |is )?(?:then )?(?:joined|connected|placed) in (parallel|series)(?: with each other| together)?)", _F)
_EACH_PART = re.compile(r"\b(?:of )?(?:each|one)(?: of)?(?: the)? (?:part|piece|half)s?(?: of (?:the |a )?(?:wire|lens))?", _F)
_LENS_CUT = re.compile(r"(?:and |then )*\b(?:is|was) cut(?P<a> [\w ]*?)? ?(?:in|into) (?:half|two(?: equal)? (?:halves|parts|pieces|planoconvex lenses))(?P<b> (?:along|perpendicular to|parallel to|normal to) (?:the|its) principal axis)?", _F)


def wire_question(text: str):
    """One wire stretched or cut: (exact resistance, changes) or None.

    Stretching keeps the volume, so k times the length means 1/k the area and k² the resistance."""
    stretch, cut = _STRETCH.search(text), _CUT.search(text)
    if not (stretch or cut) or not re.search(r"\bwire|conductor|resistor", text, _F) or "lens" in text.lower():
        return None
    spans = [m for m in MEASURE.finditer(text) if m[2] in ("ohm", "kohm")]
    if len(spans) != 1 or len(MEASURE.findall(text)) != 1 or (stretch and cut):
        return None
    start = s.Rational(spans[0][1]) * (1000 if spans[0][2] == "kohm" else 1)
    if start <= 0:
        raise Refusal("invalid_input", "Resistance must be positive")
    rest = text[: spans[0].start()] + text[spans[0].end():]
    if stretch:
        k = _verb_factor(stretch["v"]) if stretch["v"] else multiplier(stretch["k"] or stretch["k2"])
        if k < 1:
            raise Refusal("invalid_input", "Stretching makes a wire longer")
        rest = _STRETCH.sub(" ", rest, count=1)
        x, steps = start * k**2, [f"Length × {k}, same volume, so area ÷ {k}", f"R' = R × {k}² = {start} × {k**2}"]
    else:
        n = _COUNT.get((cut["n"] or "two").lower()) or int(cut["n"])
        if not 2 <= n <= 1000:
            raise Refusal("invalid_input", "Expected at least two parts")
        rest = _CUT.sub(" ", rest, count=1)
        x, steps = start / n, [f"Resistance is proportional to length, so each part is {start} ÷ {n}"]
        joined = _JOINED.search(rest)
        if joined:
            parallel = joined[1].lower() == "parallel"
            rest = _JOINED.sub(" ", rest, count=1)
            x = x / n if parallel else x * n
            steps.append(f"{n} equal parts in {joined[1].lower()}: {'÷' if parallel else '×'} {n}")
        elif not _EACH_PART.search(rest):
            raise Refusal("ambiguous", "Ask for the resistance of each part, or say how the parts are joined")
        rest = _EACH_PART.sub(" ", rest)
    if not re.search(r"\bresistance\b", re.split(r"\b(?:find|calculate|determine|what|compute)\b", rest, flags=_F)[-1], _F):
        raise Refusal("unsupported", "Requested quantity is not recognized")
    check_wording(_AFTER_CHANGE.sub("", rest))
    return x, f"{start} ohm", steps


_FOCAL = re.compile(rf"(?:focal length|\bf)\s*(?:of|is|=|:)?\s*(?P<a>{NUM})|(?P<b>{NUM})\s*(?:cm|mm|m) focal length", _F)
_SLOWING = re.compile(r"\b(?:brakes|decelerates|retards|is (?:decelerated|retarded|slowed(?: down)?)(?: by brakes)?)\b", _F)
_SLOWING_NOUN = re.compile(r"\b(?:retardation|deceleration)\b", _F)


def _implied_sign(text: str) -> tuple[str, list[Twist]]:
    """NCERT's Cartesian signs: f is negative for a concave lens and a concave mirror, positive for
    a convex one. Slowing down means an acceleration against the motion."""
    shape = re.search(r"\b(concave|convex|diverging|converging)\b[\w ]*?\b(lens|mirror)\b", text, _F)
    if shape:
        kind, device = shape[1].lower(), shape[2].lower()
        negative = kind in (("concave", "diverging") if device == "lens" else ("concave", "converging"))
        focal = _FOCAL.search(text)
        if not focal:
            raise Refusal("missing_information", "Supply the focal length as a labelled number")
        given = focal["a"] or focal["b"]
        if given.startswith("-") and not negative:
            raise Refusal("invalid_input", f"A {kind} {device} has a positive focal length")
        if negative and not given.startswith("-"):
            return text, [Twist("focal sign", s.Integer(-1), f"The focal length of a {kind} {device} is negative")]
    if _SLOWING.search(text) or _SLOWING_NOUN.search(text):
        text = _SLOWING_NOUN.sub("acceleration", _SLOWING.sub("accelerates", text))
        size = re.search(rf"({NUM})\s*c?m/s\^2", text)
        negative = bool(size) and size[1].startswith("-")
        return text, [Twist("slowing", s.Integer(1 if negative else -1), "It slows down, so the acceleration is against the motion")]
    return text, []


def read_twists(text: str) -> tuple[str, list[Twist]]:
    """(question without the words that describe a change, the changes)."""
    twists: list[Twist] = []

    # Molecule and ion counts.
    if re.search(r"\b(?:number of|how many|total)\s+atoms\b", text, _F):
        name, n = _species(_ATOMS, text, "atoms")
        text = re.sub(r"\batoms\b", "molecules", text, flags=_F)
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "gas", text)
        twists.append(Twist(RESULT, s.Integer(n), f"Each molecule of {name} has {n} atom{'s' * (n > 1)}", unit="atoms"))
    ion = re.search(r"\b(?:of|in) (?:the )?(H|OH|hydroxide|hydrogen)\s*(?:\^?[+-])?(?: ions?)?(?=\s*(?:[.?,]|$|in\b|ions?\b))(?: ions?)?", text)
    if ion and re.search(r"molarity|concentration", text[: ion.start()].lower()[-30:]):
        kind = "OH" if ion[1].lower() in ("oh", "hydroxide") else "H"
        name, n = _species(_IONS[kind], text, kind + " ions")
        text = text[: ion.start()] + " " + text[ion.end():]
        twists.append(Twist(RESULT, s.Integer(n), f"Each {name} gives {n} {kind}{'⁺' if kind == 'H' else '⁻'} (fully ionised)"))
    if re.search(r"molar|molal|molecul|moles", text, _F):
        compound = _COMPOUND.search(text) or _WATER.search(text) or next(
            (m for m in _FORMULA.finditer(text) if m[0] not in ("O2", "N2", "H2", "Cl2", "O3")), None)
        text = _FORMULA.sub("solute", _COMPOUND.sub("solute", text))
        if compound and (part := _ELEMENT_COUNT.search(text)):
            raise Refusal("ambiguous", f"Counting {part[1]} inside {compound[0]} needs the formula of the compound")

    # Thrown upwards: at rest at the top.
    top = re.compile(r"\bat (?:the |its )?(?:highest point|top(?:most point)?|maximum height|peak)(?: of (?:its|the) (?:path|motion|flight|trajectory))?|when it reaches (?:its |the )?(?:highest point|maximum height)", _F)
    up = re.compile(r"\b(?:is |was )?(?:thrown|projected|tossed|launched) (?:vertically |straight )?(?:up(?:wards?)?|vertically)\b", _F)
    if top.search(text) and up.search(text):
        text = up.sub("moving", top.sub(" ", text))
        twists.append(Twist("speed", s.Integer(0), "At the highest point of a vertical throw the speed is 0"))

    # All kinetic energy is lost on stopping.
    stop = re.compile(r"(?:\b(?:when|as|until|if) it )?(?:\b(?:and|then) )*\b(?:(?:finally )?stops|comes to (?:a )?(?:rest|stop|halt)|is (?:stopped|brought to rest))(?: (?:halfway|suddenly|completely))?", _F)
    lost = re.compile(r"\bkinetic energy (?:that is |which is )?(?:lost|dissipated)\b|\bloss (?:in|of) (?:its )?kinetic energy\b", _F)
    if stop.search(text) and lost.search(text):
        text = stop.sub(" ", lost.sub("kinetic energy", text))
        twists.append(Twist(RESULT, s.Integer(1), "It stops, so all of its kinetic energy is lost"))
    elif stop.search(text):
        raise Refusal("ambiguous", "It stops: say if you want the value just before it stops, or the energy lost")

    # Lens halves: the cut direction decides.
    if "lens" in text.lower() and (cut := _LENS_CUT.search(text)):
        way = ((cut["a"] or "") + (cut["b"] or "")).lower()
        if "principal axis" not in way:
            raise Refusal("ambiguous", "Say if the lens is cut along its principal axis (focal length stays the same) or perpendicular to it (focal length doubles)")
        across = "perpendicular" in way or "normal" in way
        text = _EACH_PART.sub(" ", text[: cut.start()] + " " + text[cut.end():])
        twists.append(Twist("focal length", s.Integer(2 if across else 1),
                            "Cut perpendicular to the axis, each half has one curved face: focal length × 2" if across
                            else "Cut along the axis, both faces keep their curve: focal length is unchanged"))

    # Signs that a word states and the number leaves out: f of a concave lens, braking.
    text, sign = _implied_sign(text)
    twists += sign

    # Wires inside a two-resistor circuit.
    if _CUT_EACH.search(text) and re.search(r"resistors|wires", text, _F):
        text = _CUT_EACH.sub(" ", text, count=1)
        twists += [Twist(r, s.Rational(1, 2), f"Half the length has half the resistance ({r})") for r in ("R1", "R2")]
    elif (m := _STRETCH.search(text)) and (w := re.search(r"\bwire of (?:resistance )?(" + NUM + r")\s*(k?ohm)", text[: m.start()], _F)):
        k = _verb_factor(m["v"]) if m["v"] else multiplier(m["k"] or m["k2"])
        if k < 1:
            raise Refusal("invalid_input", "Stretching makes a wire longer")
        text = text[: m.start()] + " " + text[m.end():]
        twists.append(Twist("measure", k**2, f"Stretched to {k} times the length, its resistance becomes {k}² = {k**2} times", (w[1], w[2])))

    # Dilution written as a multiple of the volume.
    m = re.search(rf"(?:and |then )*(?:is |was )?diluted to (?P<k>{K})(?: of)? (?:the|its)(?: (?:original|initial))? volume", text, _F)
    if m:
        text = text[: m.start()] + " " + text[m.end():]
        twists.append(Twist("volume", multiplier(m["k"]), f"Diluted: the volume becomes {multiplier(m['k'])} times"))

    # "done in half the time", "for twice the time"
    m = re.search(rf"(?:(?:if|when) )?(?:the same work is done )?\b(?:in|for) (?P<k>{K})(?: of)? the time\b", text, _F)
    if m:
        text = text[: m.start()] + " " + text[m.end():]
        twists.append(Twist("time", multiplier(m["k"]), f"The time becomes {multiplier(m['k'])} times"))

    # "half of 2 mol", "gravity is half of 10 m/s^2": scales that one measurement.
    for m in reversed(list(re.finditer(rf"\b(?P<k>{K}) (?:of )?(?:a |the )?(?=(?P<n>{NUM})\s*(?P<u>[A-Za-z/^\d]+))", text, _F))):
        span = MEASURE.match(text, m.end())
        if span:
            k = multiplier(m["k"])
            text = text[: m.start()] + text[m.end():]
            twists.append(Twist("measure", k, f"{m['k']} of {span[1]} {span[2]}", (span[1], span[2])))

    # "The mass of a 3 kg body moving at 4 m/s is doubled."
    far = re.compile(rf"\b(?:if )?the (?P<q>{Q}) of (?P<body>(?:(?!\bof\b)[^.;?]|(?<=\d)\.(?=\d))*?) (?:is|was) (?:(?P<v>{V}(?:ed|d))|(?:{UP}|{DOWN})(?: to)? (?P<k>{K}){OF_IT})(?=\s*(?:[.,;?]|$))", _F)
    if m := far.search(text):
        k = _verb_factor(m["v"]) if m["v"] else multiplier(m["k"])
        twists.append(_scaled(_noun(m["q"]), k, text[m.end():]))
        text = text[: m.start()] + m["body"] + text[m.end():]

    for pattern, build in _SCALE_RULES:
        while m := re.search(pattern, text, _F):
            twists.append(build(m, text[m.end():]))
            text = text[: m.start()] + " " + text[m.end():]
    if twists:  # "find its new kinetic energy": after the change, which is what is computed
        text = _AFTER_CHANGE.sub("", text)
    return " ".join(text.split()), twists


def bind(twists: list[Twist], t, data: dict) -> tuple[dict, s.Rational, str | None]:
    """({input: factor}, factor on the result, new result unit) for template `t`."""
    factors: dict[str, s.Rational] = {}
    total, unit, on_result = s.Integer(1), None, 0
    signs = {"focal sign": "f", "slowing": "a"}
    for tw in twists:
        if tw.role in signs:
            if signs[tw.role] not in t.inputs:
                raise Refusal("ambiguous", "Unclear how the direction affects the answer")
            continue
        if tw.role == RESULT or ROLES.get(tw.role) == (RESULT,):
            if tw.role != RESULT and t.topic != tw.role:
                raise Refusal("ambiguous", f"Unclear how the change in {tw.role} affects the answer")
            total, unit, on_result = total * tw.factor, tw.unit or unit, on_result + 1
            continue
        if tw.role == "measure":
            names = [k for k, v in data.items() if (str(v.value), v.unit) == tw.measure]
        elif tw.role in ("R1", "R2"):
            names = [tw.role] if tw.role in t.inputs else []
        else:
            names = [n for n in ROLES[tw.role] if n in t.inputs]
            if tw.role == "time" and not names and t.topic in ("ohms law", "electrical power", "ohms resistance", "ohms current"):
                continue  # steady current: the duration does not enter the formula
        if len(names) != 1 or names[0] in factors:
            raise Refusal("ambiguous", f"Unclear which quantity changes ({tw.role})")
        factors[names[0]] = tw.factor
    # Counting atoms or ions is proportional to every input, so it combines with other changes.
    if on_result > 1 or (on_result and factors and total != 1 and t.topic not in ("particles", "molarity")):
        raise Refusal("ambiguous", "Too many changes at once")
    for tw in twists:
        if tw.role in signs:
            factors[signs[tw.role]] = factors.get(signs[tw.role], s.Integer(1)) * tw.factor
    return factors, total, unit


_AFTER_CHANGE = re.compile(r"\bnew (?=\w)|\bfinal (?=(?:kinetic|potential) energy|power|voltage|work)", _F)


# ---- safety net --------------------------------------------------------------------------------
# Fixed phrases whose words would be unsafe on their own ("rest": from rest, but also comes to rest).
_PHRASES = re.compile(
    r"\b(?:starts?|starting|begins|beginning|released)? ?(?:from|at) rest(?: initially)?\b|\binitially at rest\b|"
    r"\bincrease in (?:gravitational )?potential energy\b|\bvoltage drop\b|\bvaries uniformly\b|"
    r"\b(?:changes|increases|decreases) uniformly\b|\b100\s*% efficiency\b|"
    r"\balong the same axis\b|\bnear (?:the )?earth\b|\bat (?:fixed|constant) temperature\b|"
    r"\bwithout (?:reversing|losing solute)\b|\bfully dissociated\b|\bin air\b|\btravelling right\b|"
    r"\bhow much\b|"
    r"\bneglect water ionisation and assume ideal behaviour\b|\bstandard reduction potentials?\b|"
    r"\b(?:question|problem|item)\s*#?\d+\s*[:.)]|\boptions:|"
    r"\bfalls (?=for|from|freely|through)|\b(?:link|connected) between\b|\bmass per\s?cent(?:age)?\b|\bpercent by mass\b",
    _F,
)
# Not here on purpose: "rolling"/"rolls". A rolling body also spins, so ½mv² is too small for it.
KNOWN = frozenset("""
a absorbed accelerate accelerated accelerates accelerating acceleration acid across action acts
after aluminium amount ampere amperes an and angle anode answer appliance applied apply are as
assume at average avogadro b bag ball bar battery be beam bike block boat body book bottle box boy
branch branches brick bulb bullet bus by c calculate calculated car carried carries carry carrying
cart cartesian cathode cell chain child circuit classical clockwise cm coin combination combined
compute concave concentration concentrations connected consider constant consumed container
containing contains converging convex copper count crane crate cricket current cycle cyclist dc
deg degree degrees deliver delivered delivers deposit deposited determine device did difference
dilute diluting dilution diode dioptre dioptres direction displacement dissolve dissolved
dissolving distance diverging do does doing done drawn draws drive driven drives driving during e
effective electric electrical electrode electrolysis electron electrons element elevator emf
energy equal equation equilibrium equivalent estimate evaluate exerted exerts experiences f final
find flask flow flowing flows focal following football for force form formed from g galvanic gas
girl give given gives glucose goes gold gram grams gravitational gravity h has have having heater
heating height held helium his hockey holds horizontal horizontally how hydrogen i ideal if image
in incident inclined includes initial initially ion ions iron is it its j joule joules k kc ke
kettle kg kinetic kj km kmph kn kohm l ladder lamp length lens lift lifted lifting lifts light
line link load lorry m machine magnitude makes making man many marble mass material mean metal
metallic mg min minute minutes mirror ml mm mmol mol molality molar molarity mole molecular
molecules moles monoprotic motor move moved moves moving ms mv n net newton newtons nichrome
nitrogen nonnegative nonzero number object obtain occupies of ohm ohmic ohms on ore over oxygen
parallel paraxial parcel particle particles pass passed passes passing pe pebble per person ph
placed planet plate point position positive potassium potential potentials pound power present
produced produces puck pull pulled pulls pump pure push pushed pushes quantity quotient r raise
raised raises ran rate ratio ray rays real relative required resistance resistor resistors rise
rises rock root run runner running runs s salt sample seconds series signed signs
silver simple sled slides sliding smooth sodium solid solute solution solvent speed sphere
spherical standard starting starts steadily steady steel stock stone straight strong student sugar
supplied supplies supply t take taken takes taking tennis that the their them there these thin
this through throughout time to tonne total tow toy train travel traveled traveling travelled
travelling travels trolley truck u under uniform uniformly urea use used useful using v value
varies vehicle velocity vessel volt voltage volts volume w was watt weight what will winch wire
wires with woman work works y z zero zinc
""".split())
# Words that are safe only for some formulas.
_LOCAL = {
    "two": r"\bresist|ohm\b|electrode|wires",  # the two inputs of a circuit or cell
    "then": r"\bohm\b.*\bthen\b.*\bohm\b",  # "10 ohm then 20 ohm"
    "joined": r"\bohm\b.*\bohm\b", "pair": r"\bohm\b.*\bohm\b",
    **dict.fromkeys(("up", "upward", "upwards", "vertical", "vertically"), r"potential|\bPE\b"),
    "water": r"\bmol\b|molar|molal|percent",
    "diluted": r"\bmL\b.*\bmL\b|\bL\b.*\bL\b",  # both volumes are given
    "if": r"", "when": r"", "where": r"", "which": r"",
}


def check_wording(text: str) -> None:
    """Refuse unless every word is known not to change the calculation."""
    rest = MEASURE.sub(" ", _PHRASES.sub(" ", text))
    for word in re.findall(r"[A-Za-z]+", rest):
        w = word.lower()
        if w in KNOWN or (w in _LOCAL and re.search(_LOCAL[w], text, _F)):
            continue
        raise Refusal("ambiguous", f"I am not sure how \"{word}\" changes the calculation")
