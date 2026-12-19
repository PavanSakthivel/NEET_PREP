"""Phase 2 regression coverage, including the frozen typed examples."""

import json
from pathlib import Path

import pytest
import sympy as s

from app.tracks.track_b import computation as engine
from app.tracks.track_b.formatting import number, quantity
from app.tracks.track_b.references import INDEX
from app.tracks.track_b.solver import solve_numerical_question as ask

ROWS = json.loads(
    (Path(__file__).resolve().parents[2] / "data/track_b/typed.json").read_text(
        encoding="utf8"
    )
)


@pytest.mark.parametrize("row", ROWS)
def test_typed(row):
    reply = ask(row["question"])
    assert reply["track"] == "B"
    if "template" not in row:
        assert reply["status"] != "solved" and "result" not in reply
        return
    assert reply["status"] == "solved", reply
    assert reply["template_id"] == row["template"]
    assert list(reply["givens"].values()) == row["givens"]
    assert reply["result"]["exact"] == row["exact"]
    assert reply["selected_option"] == row["option"]


@pytest.mark.parametrize("key", engine.list_templates())
def test_sampling_contract(key):
    seen = set()
    for seed in range(3):
        q = engine.generate_question(key, seed, mode="standard", seen=seen)
        assert engine.validate_question(q)
        assert engine.solve_template(key, q.givens).exact == q.exact != "0"
        assert not INDEX[key].verified
        assert not any("NCERT" in step for step in q.steps)
        assert "dimensionless" not in " ".join(q.steps)
        assert len(set(q.options.values())) == 4
    assert len(seen) == 3


@pytest.mark.parametrize(
    "name,args",
    [
        ("kinetic_energy", [101, 41]),
        ("final_velocity", [-31, -9, 16]),
        ("ohms_law", [2, 200]),
        ("potential_energy", [101, 9.81, 51]),
        ("displacement", [30, 10, 20]),
        ("velocity_displacement", [25, 7, 70]),
        ("average_velocity", [-60, 100]),
        ("work", [90, 40, 45]),
        ("average_power", [2000, 90]),
        ("electrical_power", [220, 20]),
        ("series_resistance", [210, 350]),
        ("parallel_resistance", [100, 200]),
        ("thin_lens", [-200, 60]),
        ("spherical_mirror", [-200, -60]),
        ("lens_power", [-150]),
        ("moles", [360, 18]),
        ("particles", [12]),
        ("molarity", [3, 4]),
        ("molality", [3, 4]),
        ("mass_percentage", [50, 500]),
        ("dilution", [1.2, 200, 600]),
        ("ph", ["2e-4"]),
        ("equilibrium", [0.7, 0.9, 0.3]),
        ("cell_potential", [0.75, -0.7]),
        ("electrolysis", [12, 4000, 56, 2]),
    ],
)
def test_wider_solver_domains(name, args):
    key = next(k for k in engine.list_templates() if k.split("_", 1)[1] == name)
    t = engine.get_template(key)
    data = dict(zip(t.inputs, args, strict=True))
    with pytest.raises(ValueError):
        engine.values(t, data, generation=True)
    assert engine.solve_supported(key, data)["status"] == "solved"


def test_question_cases():
    assert (
        ask(
            "Question 20: A resistor of 100 ohms carries a current of 2 A. Calculate the voltage. Options: (A) 50 V (B) 100 V (C) 200 V (D) 400 V"
        )["selected_option"]
        == "C"
    )
    assert (
        ask("Find voltage at 2 A across 2 × 10^3 Ω", {"A": "4000 V", "B": "4 V"})[
            "selected_option"
        ]
        == "A"
    )
    assert (
        ask("Find voltage at 2 A across 2 Ω", {"A": "4000 mV", "B": "4 V"})["status"]
        == "ambiguous"
    )
    assert (
        ask("Find voltage at 2 A across 2 Ω", {"A": "5 V", "B": "6 V"})["status"]
        == "no_matching_option"
    )
    assert ask("Find voltage at 2 A")["status"] == "missing_information"
    assert ask("Find resistance at 20 V and 2 A")["result"]["exact"] == "10"
    assert engine.validate_question(
        engine.generate_question("physics_ohms_resistance", 5)
    )
    assert (
        ask("Find voltage at 1 A across 2 Ω", subject="chemistry")["status"]
        == "unsupported"
    )


def test_feedback():
    result = ask("Find KE at 72 km/h with mass 5 kg")["result"]
    steps = " ".join(result["steps"])
    assert "72 km/h" in steps and "5/18" in steps and "20 m/s" in steps
    assert "(20)²" in steps and "400" in steps and result["steps_latex"]
    assert number(s.Rational(4, 5)) == "0.8"
    assert quantity(s.Rational(1, 100000), "mol/L") == "1 × 10⁻⁵ mol/L"
    assert quantity(s.Rational(165541, 10000), "ohm") == "16.6 Ω"
    assert quantity(12 * 10**23, "molecules") == "1.2 × 10²⁴ molecules"
    assert quantity(2, "dimensionless") == "2"
    assert quantity(s.Rational(49, 5), "m/s^2") == "9.8 m/s²"
    assert number(s.Rational(10001, 10000)) == number(1)


def test_exhaustion_and_boundaries():
    assert (
        engine.generate_question("physics_work", 12, mode="conceptual").answer == "0 J"
    )
    seen = set()
    for seed in range(4):
        engine.generate_question("chemistry_ph", seed, seen=seen)
    with pytest.raises(engine.GenerationExhausted):
        engine.generate_question("chemistry_ph", 13, seen=seen)
    for key in ["chemistry_particles", "chemistry_molarity", "chemistry_molality"]:
        assert (
            len(
                {
                    engine.fingerprint(engine.generate_question(key, i))
                    for i in range(100)
                }
            )
            > 75
        )
    for mode in ["easy", "medium", "hard"]:
        q = engine.generate_question("physics_kinetic_energy", 17, mode=mode)
        assert engine.validate_question(q)


@pytest.mark.parametrize("key", engine.INDEX)
def test_generated_round_trip(key):
    for seed in (38, 103, 200):
        q = engine.generate_question(key, seed, mode="standard")
        response = ask(q.question, q.options)
        assert response["status"] == "solved", (q.question, response)
        assert response["result"]["exact"] == q.exact
        assert response["selected_option"] == q.selected_option


def test_conflicting_units_and_unsupported_models():
    for question in (
        "Find kinetic energy for mass 5 m/s speed 2 kg",
        "Find molarity of 2 mol in 500 mL solvent",
        "Find rotational kinetic energy for 3 kg at 5 m/s",
    ):
        assert ask(question)["status"] != "solved"
