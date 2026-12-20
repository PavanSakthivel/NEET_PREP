"""Resolve an explicit requested quantity before binding measurements."""

import re

TARGETS = {
    "kinetic_energy": r"kinetic energy|ke",
    "potential_energy": r"(?:gravitational )?potential energy|pe",
    "final_velocity": r"final velocity|velocity after|final speed",
    "average_velocity": r"(?:mean|average) velocity",
    "displacement": r"(?:signed )?displacement",
    "work": r"work(?: done)?",
    "average_power": r"(?:mean |average useful |average |electrical |absorbed |useful )?power",
    "ohms_law": r"voltage(?: drop)?|potential difference",
    "ohms_current": r"(?:electric(?:al)? )?current",
    "series_resistance": r"(?:(?:net|total|equivalent|combined|effective) )?resistance",
    "thin_lens": r"image distance|image position",
    "moles": r"(?:number of )?moles|amount in moles",
    "particles": r"(?:number of |how many |count of )?(?:molecules|particles)|molecular count",
    "molarity": r"(?:final )?molarity|final concentration",
    "molality": r"molality",
    "mass_percentage": r"(?:solute )?mass percent(?:age)?|percent by mass|mass %",
    "ph": r"ph",
    "equilibrium": r"kc|concentration quotient kc|equilibrium constant",
    "cell_potential": r"(?:cell )?emf|cell potential",
    "electrolysis": r"deposited mass|mass (?:of (?:the )?metal )?deposited|mass of deposit",
}


class Refusal(ValueError):
    def __init__(self, status, reason):
        self.status = status
        super().__init__(reason)


def match(text):
    q = text.lower()
    if re.search(
        r"\b(?:not|except|nonuniform|variable acceleration|varying acceleration|rotational|change in kinetic energy|nonlinear|non-ideal|parallel plates|non-ohmic|friction|relativistic|weak acid|oxidation potential|rms|ac circuit|inelastic|efficiency below)\b",
        q,
    ):
        raise Refusal("unsupported", "Additional conditions require a different model")
    clauses = re.split(
        r"\b(?:find|calculate|compute|determine|evaluate|what is|how much|what(?= (?:electric(?:al)? )?current\b)|obtain|give\b|estimate|solve for|(?=how many))\s*",
        q,
    )
    targets = []
    for clause in clauses[1:] or clauses:
        clause = re.split(r"[.?!](?:\s|$)", clause, maxsplit=1)[0]
        clause = re.sub(
            r"^(?:(?:the|a|an|its|signed|standard|galvanic|classical|of|this|body.s|total|increase in)\s+)*",
            "",
            clause,
        )
        matches = [
            k
            for k, pat in TARGETS.items()
            if re.match("(?:" + pat + r")(?!\w)", clause)
        ]
        if re.search(
            r"\b(?:and|or|also)\s+(?:the |its )?(?:current|resistance|voltage|power|energy|speed|time|work|mass|acceleration|displacement|final velocity|potential energy|molarity|molality)\b"
            # "voltage is 36 V and current is 3 A" gives the current, it does not ask for it.
            r"(?!\s*(?:is |was |=)?\s*[+-]?\.?\d)",
            clause,
        ):
            raise Refusal("ambiguous", "Ask for just one quantity")
        if not matches:
            raise Refusal("unsupported", "Requested quantity is not recognized")
        targets.extend(matches)
    if len(set(targets)) != 1:
        raise Refusal("ambiguous", "Identify one unknown")
    key = targets[0]
    if key == "series_resistance":
        if (
            "series" not in q
            and "parallel" not in q
            and re.search(r"\d\s*(?:mv|v)\b", q)
        ):
            return "physics_ohms_resistance"
        parallel = "parallel" in q
        if parallel == ("series" in q):
            raise Refusal("ambiguous", "Specify series or parallel")
        if parallel:
            key = "parallel_resistance"
    if key == "ohms_current":
        # Only I = V / R for one resistor. Any other current question needs a different model.
        if not (re.search(r"\d\s*(?:mv|v)\b", q) and re.search(r"\d\s*k?ohm\b", q)):
            raise Refusal("unsupported", "Current needs one voltage and one resistance")
        if re.search(r"\b(?:series|parallel|diode)\b", q):
            raise Refusal("unsupported", "Current is only supported for a single ohmic resistor")
    if key == "average_power":
        if "lens" in q:
            key = "lens_power"
        elif re.search(r"\d\s*(?:mv|v|ma|a)\b", q):
            key = "electrical_power"
    if key == "thin_lens":
        if ("lens" in q) == ("mirror" in q):
            raise Refusal("ambiguous", "Specify lens or mirror")
        if "mirror" in q:
            key = "spherical_mirror"
    if key == "final_velocity" and "final speed" in q:
        key = "velocity_displacement"
    if key == "molarity" and re.search("dilut|final concentration", q):
        key = "dilution"
    if key == "ph" and not re.search(r"hydrogen ion|h\+|h3o\+|strong monoprotic", q):
        raise Refusal("missing_information", "Specify hydrogen ion concentration")
    if key == "equilibrium" and not re.search(r"\ba\s*\+\s*b\s*(?:⇌|<=>)\s*c\b", q):
        raise Refusal("unsupported", "Expected the equilibrium A + B ⇌ C")
    if key == "molality" and "solution mass" in q:
        raise Refusal("missing_information", "Molality needs solvent mass")
    if key == "molarity" and "solvent" in q and "solution volume" not in q:
        raise Refusal("missing_information", "Molarity needs final solution volume")
    if key == "work" and "angle" in q and "vertical" in q:
        raise Refusal("ambiguous", "Specify angle relative to displacement")
    if key == "kinetic_energy" and re.search(r"\bspeed (?:of |is )?-", q):
        raise Refusal("invalid_input", "Speed cannot be negative")
    from .computation import supports_template

    physics = "physics_" + key
    return physics if supports_template(physics) else "chemistry_" + key
