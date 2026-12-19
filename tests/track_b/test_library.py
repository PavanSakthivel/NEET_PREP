import random

import pytest
import sympy as s
from hypothesis import given
from hypothesis import strategies as st

from app.tracks.track_b import computation as e


@pytest.mark.parametrize("key", e.list_templates())
def test_record(key):
    state = random.getstate()
    q = e.generate_question(key, 42)
    assert random.getstate() == state
    assert q == e.generate_question(key, 42)
    assert q == e.GeneratedQuestion.model_validate_json(
        q.model_dump_json(by_alias=True)
    )
    assert set(q.student()) == {
        "track",
        "template_id",
        "subject",
        "chapter",
        "difficulty",
        "question",
        "givens",
        "options",
    }
    assert q.formula_latex and not q.ncert_reference.verified
    assert e.validate_question(q)
    bad = next(iter(q.distractors))
    assert not e.validate_question(q.model_copy(update={"selected_option": bad}))
    assert not e.validate_question(q.model_copy(update={"exact": "0/0"}))
    assert not e.validate_question(
        q.model_copy(update={"options": dict(q.options, **{bad: q.answer})})
    )
    q.distractors[bad] = q.distractors[bad].model_copy(update={"tag": "unknown"})
    assert not e.validate_question(q)


@pytest.mark.parametrize(
    "key,args,exact",
    [
        ("physics_displacement", [2, 3, 4], "32"),
        ("physics_velocity_displacement", [2, -1, 2], "0"),
        ("physics_velocity_displacement", [1, 1, 1], "sqrt(3)"),
        ("physics_average_velocity", [-2, 6], "2"),
        ("physics_work", [10, 2, 120], "-10"),
        ("physics_work", [10, 2, 90], "0"),
        ("physics_average_power", [100, 3], "100/3"),
        ("physics_electrical_power", [12, 2], "24"),
        ("physics_series_resistance", [3, 6], "9"),
        ("physics_parallel_resistance", [3, 6], "2"),
        ("physics_thin_lens", [-30, 10], "15"),
        ("physics_thin_lens", [-10, 20], "-20"),
        ("physics_spherical_mirror", [-30, -10], "-15"),
        ("physics_spherical_mirror", [-30, 15], "10"),
        ("physics_lens_power", [-25], "-4"),
        ("chemistry_moles", [18, 18], "1"),
        ("chemistry_particles", [1], str(6022 * 10**20)),
        ("chemistry_molarity", [0.5, 0.25], "2"),
        ("chemistry_molality", [0.2, 0.5], "2/5"),
        ("chemistry_mass_percentage", [10, 200], "5"),
        ("chemistry_dilution", [0.5, 50, 250], "1/10"),
        ("chemistry_ph", [0.001], "3"),
        ("chemistry_equilibrium", [0.1, 0.2, 0.4], "20"),
        ("chemistry_cell_potential", [0.34, -0.76], "11/10"),
        ("chemistry_electrolysis", [10, 965, 108, 1], "54/5"),
    ],
)
def test_known(key, args, exact):
    assert (
        e.solve_template(
            key, dict(zip(e.get_template(key).inputs, args, strict=True))
        ).exact
        == exact
    )


@pytest.mark.parametrize(
    "key,args",
    [
        ("physics_thin_lens", [-10, 10]),
        ("physics_spherical_mirror", [-10, -10]),
        ("physics_lens_power", [0]),
        ("physics_velocity_displacement", [1, -3, 10]),
        ("physics_average_power", [20, 0]),
        ("chemistry_ph", [0]),
        ("chemistry_dilution", [0.1, 100, 50]),
        ("chemistry_cell_potential", [-0.44, 0.34]),
        ("chemistry_electrolysis", [10, 965, 108, 2]),
        ("physics_kinetic_energy", [float("nan"), 1]),
        ("physics_work", [2, 2, 360]),
        ("physics_ohms_law", [{"value": 3, "unit": "kg"}, 5]),
    ],
)
def test_invalid(key, args):
    with pytest.raises(ValueError):
        e.solve_template(key, dict(zip(e.get_template(key).inputs, args, strict=True)))


@given(st.integers(1, 100), st.integers(0, 40))
def test_conversion(m, v):
    data = {"mass": {"value": m * 1000, "unit": "g"}, "velocity": v}
    assert e.solve_template("physics_kinetic_energy", data).exact == str(
        s.Rational(m * v * v, 2)
    )


def test_api(monkeypatch):
    assert len(e.list_templates()) == 25
    assert not e.supports_template("unknown")
    with pytest.raises(ValueError):
        e.generate_question("unknown")
    with pytest.raises(ValueError):
        e.generate_questions("biology", 1)
    assert e.generate_questions("physics", 4, "hard", 1) == e.generate_questions(
        "physics", 4, "hard", 1
    )
    assert {
        e.generate_question("physics_final_velocity", i).selected_option
        for i in range(50)
    } == set("ABCD")
    monkeypatch.setattr(e, "RETRIES", 2)
    monkeypatch.setattr(e, "distractors", lambda *_: [])
    with pytest.raises(RuntimeError, match="2 attempts"):
        e.generate_question("physics_final_velocity", 1)


def test_formatting():
    assert e.display(s.Rational(1, 3), "V") == "0.333333 V"
    assert e.display(s.Integer(6022) * 10**20, "molecules") == "6.022E+23 molecules"
    assert e.display(s.Rational(10000001, 10000000), "m") == e.display(
        s.Integer(1), "m"
    )
    with pytest.raises(ValueError):
        e.display(s.oo, "m")


def test_router():
    assert e.solve_supported("unmatched", {})["status"] == "unsupported"
    assert e.solve_supported("physics_ohms_law", {"I": 1})["status"] == "unsupported"
    assert (
        e.solve_supported("physics_ohms_law", {"I": 1, "R": 5})["result"]["answer"]
        == "5 V"
    )


def test_exact_conversion():
    result = e.solve_template(
        "physics_kinetic_energy", {"velocity": {"value": 36, "unit": "km/h"}, "mass": 5}
    )
    assert result.answer == "250 J" and result.exact == "250"
    result = e.solve_template(
        "chemistry_molarity", {"amount": {"value": 250, "unit": "mL"}, "n": 0.5}
    )
    assert result.answer == "2 mol/L"


def test_verification_independent(monkeypatch):
    q = e.generate_question("physics_kinetic_energy", 42)

    def forbidden(*args):
        raise AssertionError("solver called")

    monkeypatch.setattr(e, "solve_template", forbidden)
    assert e.validate_question(q)
    assert not e.validate_question(q.model_copy(update={"exact": "999999"}))


def test_mistakes():
    q = e.generate_question("physics_kinetic_energy", 0)
    m, v = q.givens["mass"].value, q.givens["velocity"].value
    assert {d.tag: d.value for d in q.distractors.values()} == {
        "forgot_half": e.display(s.Integer(m * v * v), "J"),
        "forgot_square": e.display(s.Rational(m * v, 2), "J"),
        "used_momentum_formula": e.display(s.Integer(m * v), "J"),
    }
