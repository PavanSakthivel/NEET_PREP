"""Questions whose wording changes the numbers (data/track_b/twists.json, worked out by hand).

"answer": null means refuse. A refusal is acceptable; a wrong number never is."""
import json
from pathlib import Path

import pytest

from app.answer import answer_numerical
from app.tracks.track_b.solver import solve_numerical_question as ask

ROWS = json.loads(
    (Path(__file__).resolve().parents[2] / "data/track_b/twists.json").read_text(encoding="utf8")
)


@pytest.mark.parametrize("row", ROWS, ids=lambda r: r["question"][:60])
def test_twist(row):
    reply = ask(row["question"])
    if row["answer"] is None:
        assert reply["status"] != "solved" and reply["reason"]
    else:
        assert reply["result"]["answer"] == row["answer"]
    # Solved or refused by Track B, so it never reaches the language model.
    assert answer_numerical(row["question"]) is not None


def test_change_is_shown_as_a_step():
    reply = ask("A 5 kg body moving at 72 km/h is brought to half its speed. Find kinetic energy.")
    steps = reply["result"]["steps"]
    assert steps[0] == "Given: mass = 5 kg, velocity = 20 m/s"
    assert any(x.startswith("Change: ") for x in steps)
    assert steps[-1] == "Final answer: 250 J"


def test_option_is_matched_after_the_change():
    q = "A 5 kg body moving at 20 m/s is brought to half its speed. Find kinetic energy. (A) 1000 J (B) 250 J"
    assert ask(q)["selected_option"] == "B"


def test_unknown_word_is_named():
    reply = ask("A 5 kg body moving at 20 m/s wobbles. Find kinetic energy.")
    assert reply["status"] == "ambiguous" and "wobbles" in reply["reason"]


@pytest.mark.parametrize("q", [
    "A solid sphere of mass 2 kg is rolling at 10 m/s. Find its kinetic energy.",
    "A ball of mass 2 kg rolls at 10 m/s. Calculate kinetic energy.",
])
def test_rolling_body_is_refused(q):
    # It also spins: a solid sphere has 7/10 mv² = 140 J, not 1/2 mv² = 100 J.
    reply = ask(q)
    assert reply["status"] == "ambiguous" and "roll" in reply["reason"]
    assert answer_numerical(q).covered is False


@pytest.mark.parametrize("q, answer, option", [
    ("Dilute 100 mL of 0.5 M NaCl to 250 mL. Find final molarity. (A) 0.2 M (B) 0.1 M (C) 0.5 M (D) 2 M", "0.2 mol/L", "A"),
    ("0.5 mol of solute in 250 mL solution. Find molarity. (A) 1 M (B) 2 M", "2 mol/L", "B"),
    ("Find the pH of a solution with hydrogen ion concentration 0.01M.", "2", None),
])
def test_capital_m_is_mol_per_litre_in_chemistry(q, answer, option):
    reply = ask(q)
    assert (reply["result"]["answer"], reply["selected_option"]) == (answer, option)


def test_molar_question_without_a_formula_is_refused_not_sent_to_the_llm():
    res = answer_numerical("What volume of 2 M HCl is needed to neutralise 50 mL of 1 M NaOH?")
    assert res is not None and res.covered is False


def test_capital_m_as_a_mass_is_not_a_concentration():
    assert ask("A body of mass 2 M moves at 3 m/s. Find kinetic energy.")["status"] != "solved"
    for q in ("A planet has mass 2M and radius 2R. How does its escape velocity compare with that of Earth?",
              "Two bodies of mass M and 4 M are a distance r apart. Where is the gravitational field zero?"):
        assert answer_numerical(q) is None


def test_no_endless_decimals_in_steps():
    steps = ask("The speed of a 2 kg ball moving at 10 m/s is reduced to one third. Find kinetic energy.")["result"]["steps"]
    assert max(len(line) for line in steps) < 120
