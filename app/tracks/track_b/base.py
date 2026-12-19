import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

import pint
import sympy as s
from pydantic import BaseModel, ConfigDict, Field

units = pint.UnitRegistry()
units.define("dioptre = 1 / meter")
units.define("molecules = []")


class Model(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True, strict=True, extra="forbid", frozen=True
    )


class GivenValue(Model):
    value: int | float | str = Field()
    unit: str


class FormulaReference(Model):
    subject: str
    grade: Literal[11, 12] = Field(alias="class")
    chapter: str
    formula: str
    section: str | None = None
    page: int | None = None
    source: Literal["NCERT"] = "NCERT"
    section_number: str | None = None
    pdf_page: int | None = None
    chapter_code: str | None = None
    edition: str | None = None
    verified: bool = False


class NumericalResult(Model):
    track: Literal["B"] = "B"
    template_id: str
    exact: str
    answer: str
    unit: str
    formula: str
    formula_latex: str
    steps_latex: list[str] = Field(default_factory=list)
    steps: list[str]
    ncert_reference: FormulaReference


class Distractor(Model):
    value: str
    unit: str
    tag: str
    explanation: str


class GeneratedQuestion(NumericalResult):
    subject: str
    chapter: str
    difficulty: str
    question: str
    givens: dict[str, GivenValue]
    options: dict[str, str]
    variant: Literal[0, 1, 2] = 0
    precision: int = 3
    selected_option: Literal["A", "B", "C", "D"]
    distractors: dict[str, Distractor]

    def student(self) -> dict:
        return self.model_dump(
            include={
                "track",
                "template_id",
                "subject",
                "chapter",
                "difficulty",
                "question",
                "givens",
                "options",
            }
        )


@lru_cache(maxsize=256)
def factor(source: str, target: str) -> s.Rational:
    source = {
        "Ω": "ohm",
        "kΩ": "kohm",
        "cm³": "cm^3",
        "m/s²": "m/s^2",
        "kmph": "km/h",
        "°": "degree",
    }.get(source, source)
    if source == target:
        return s.Integer(1)
    if target in ("", "dimensionless", "%", "molecules") or (
        source in {"degree", "deg"}
    ) != (target == "degree"):
        raise ValueError("Unit mismatch")
    if source not in {
        "g",
        "cm^3",
        "W",
        "kW",
        "mol/kg",
        "L/mol",
        "dioptre",
        "kg",
        "mg",
        "m",
        "cm",
        "mm",
        "km",
        "s",
        "ms",
        "min",
        "h",
        "m/s",
        "km/h",
        "cm/s",
        "m/s^2",
        "cm/s^2",
        "A",
        "mA",
        "V",
        "mV",
        "ohm",
        "kohm",
        "J",
        "kJ",
        "N",
        "kN",
        "mol",
        "mmol",
        "g/mol",
        "kg/mol",
        "L",
        "mL",
        "mol/L",
        "mmol/L",
        "degree",
        "deg",
    }:
        raise ValueError("Use simple unit symbols")
    try:
        scale = units.Quantity(1, source).to(target).magnitude
    except (pint.PintError, TypeError, KeyError, ValueError) as exc:
        raise ValueError(f"Cannot convert {source} to {target}") from exc
    return s.Rational(str(scale)).limit_denominator(10**9)


@dataclass(frozen=True)
class Variable:
    unit: str
    low: int | float
    high: int | float
    choices: tuple = ()

    divisor: int = 1

    @property
    def minimum_tick(self):
        return round(self.low * self.divisor)

    @property
    def maximum_tick(self):
        return round(self.high * self.divisor)

    def read(self, raw, *, generation=False) -> s.Rational:
        if isinstance(raw, dict):
            raw = GivenValue.model_validate(raw)
        if isinstance(raw, GivenValue):
            scale = factor(raw.unit, self.unit)
            raw = raw.value
        else:
            scale = 1
        if not re.fullmatch(
            r"[+-]?\d{1,30}(?:\.\d{1,30})?(?:[eE][+-]?\d{1,2})?", str(raw)
        ):
            raise ValueError("Expected a finite decimal")
        x = s.Rational(str(raw)) * scale
        if abs(x) > 10**30 or (x and abs(x) < s.Rational(1, 10**30)):
            raise ValueError("Magnitude outside resource bounds")
        if not generation:
            return x
        if self.choices:
            valid = any(x == s.Rational(str(c)) for c in self.choices)
        else:
            valid = (
                self.minimum_tick <= x * self.divisor <= self.maximum_tick
                and (x * self.divisor).is_integer
            )
        if not valid:
            raise ValueError(f"{x} outside {self}")
        return x


def pick(unit, *values):
    return Variable(unit, 0, 0, values)


@dataclass(frozen=True)
class NumericalTemplate:
    template_id: str
    chapter: str
    grade: int
    difficulty: str
    wording: str
    inputs: dict[str, Variable]
    unit: str
    formula: str
    calculate: Callable
    verify: Callable
    mistakes: dict[str, tuple[str, Callable]]
    condition: Callable = lambda *args: True

    @property
    def subject(self):
        return self.template_id.split("_")[0]

    @property
    def topic(self):
        return self.template_id.split("_", 1)[1].replace("_", " ")

    def check_dimensions(self):
        values = [
            units.Quantity(i, x.unit) for i, x in enumerate(self.inputs.values(), 2)
        ]
        self.calculate(*values).to(self.unit)
