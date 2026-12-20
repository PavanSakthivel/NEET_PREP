"""Questions from a teammate's mock (20 Dec 2026), their close variants, and neighbours that must be refused."""

import pytest

from app.answer import answer_numerical
from app.tracks.track_b.solver import solve_numerical_question as ask

SOLVED = [
    # The six mock questions.
    ("Find the kinetic energy of a 4 kg body moving at 5 m/s.", "50 J"),
    ("Find the resistance at 36 V and 3 A.", "12 Ω"),
    ("Current through a 6 Ω resistor connected to 24 V", "4 A"),
    ("Molarity of 0.75 mol in 250 mL solution", "3 mol/L"),
    ("pH when [H+] = 10^-4 M", "4"),
    ("Moles in 88 g of CO2 with molar mass 44 g/mol", "2 mol"),
    # Current: wording and the two omega characters.
    ("Find the current through a 6 \u03a9 resistor connected to 24 V.", "4 A"),
    ("Find the current through a 6 \u2126 resistor connected to 24 V.", "4 A"),
    ("What is the current through a 6 ohm resistor connected to a 24 V battery?", "4 A"),
    ("How much current flows through a 6 ohms resistor connected to a 24 V battery?", "4 A"),
    ("What current flows through a 2 kΩ resistor at 10 V?", "0.005 A"),
    ("What is the current when the voltage is 24 V and the resistance is 6 Ω?", "4 A"),
    ("The resistance of a 6 ohm resistor connected to 24 V is doubled. Find the current.", "2 A"),
    ("Find the resistance when voltage is 36 V and current is 3 A.", "12 Ω"),
    # pH notations.
    ("pH when [H⁺] = 10⁻⁴ M", "4"),
    ("pH when [H+] = 1e-4 M", "4"),
    ("pH when [H+] = 1 × 10^-4 mol/L", "4"),
    ("Find the pH when [H₃O⁺] = 10^{-4} M.", "4"),
    # Volumes, molar mass units and substance names.
    ("Find the molarity of 0.75 mol in 250 ml solution.", "3 mol/L"),
    ("Find the molarity of 0.75 mol in 0.25 L solution.", "3 mol/L"),
    ("Moles in 88 g of CO₂ with molar mass 44 g mol⁻¹", "2 mol"),
    ("Moles in 88 g of carbon dioxide with molar mass 44 g/mol", "2 mol"),
    ("Moles of hydrogen in 4 g of hydrogen gas with molar mass 2 g/mol", "2 mol"),
    ("Find the number of moles of sodium chloride in 117 g of sodium chloride with molar mass 58.5 g/mol.", "2 mol"),
]


@pytest.mark.parametrize("question, answer", SOLVED)
def test_solved(question, answer):
    reply = ask(question)
    assert reply["status"] == "solved", reply
    assert reply["result"]["answer"] == answer
    assert answer_numerical(question).covered is True


@pytest.mark.parametrize("question, options, letter", [
    ("Current through a 6 Ω resistor connected to 24 V", {"A": "144 A", "B": "0.25 A", "C": "4 A", "D": "18 A"}, "C"),
    ("Current through a 6 Ω resistor connected to 24 V", {"A": "4000 mA", "B": "0.25 A"}, "A"),
    ("Molarity of 0.75 mol in 250 mL solution", {"A": "1 M", "B": "2 M", "C": "3 M", "D": "4 M"}, "C"),
    ("pH when [H+] = 10^-4 M", {"A": "4", "B": "-4", "C": "10", "D": "1"}, "A"),
    ("Moles in 88 g of CO2 with molar mass 44 g/mol", {"A": "1 mol", "B": "2 mol"}, "B"),
])
def test_option_letter(question, options, letter):
    assert ask(question, options).get("selected_option") == letter


@pytest.mark.parametrize("question", [
    # Not one ohmic resistor.
    "Find the current through two 6 ohm resistors in series connected to 24 V.",
    "Find the current through 6 ohm and 3 ohm resistors connected to 24 V.",
    "Find the current through a diode of 6 ohm at 24 V.",
    "Find the current if a 24 V battery of internal resistance 1 ohm is connected to 6 ohm.",
    "Find the current drawn by a 60 W bulb at 120 V.",
    "Find the current density through a 6 ohm resistor connected to 24 V.",
    # Two quantities asked for.
    "Find the current and power of a 6 ohm resistor connected to 24 V.",
    "Find the voltage and power of 5 ohm resistor at 2 A.",
    # The superscript was lost, so the exponent is a guess.
    "Find the pH when [H+] = 10-4 M.",
    "Find the pH of 0.01 M acetic acid.",
    "Find the pH of 0.01 M HCl.",
    # One element of a compound: 88 g of CO2 holds 4 mol of oxygen atoms, not 2.
    "Moles of oxygen in 88 g of CO2 with molar mass 44 g/mol",
    "Find the number of moles of hydrogen in 36 g of water with molar mass 18 g/mol.",
    "Find the number of moles of sodium in 106 g of sodium carbonate with molar mass 106 g/mol.",
    "A sample has 88 g of CO2 with molar mass 44 g/mol. Find the number of moles of oxygen.",
    "Find the number of molecules of oxygen in 2 mol of CO2.",
    "Moles in 88 g of CO2",
])
def test_refused_not_guessed(question):
    assert ask(question)["status"] != "solved"
    assert answer_numerical(question).covered is False


def test_current_in_a_concept_question_is_not_taken_as_a_calculation():
    assert answer_numerical("A current carrying wire of 2 ohm is placed in a field. Which rule gives the force?") is None
