# Typed numerical requests

    uv run python scripts/ask_numerical.py "A body of mass 5 kg moves at 72 km/h. Calculate kinetic energy." --json
    uv run python scripts/ask_numerical.py "Find voltage at 2 A through 100 ohms. (A) 50 V (B) 100 V (C) 200 V (D) 400 V"
    uv run python scripts/generate_numerical.py --template physics_work --mode conceptual --show-solution --seed 12
    uv run python scripts/evaluate_typed.py

Import solve_numerical_question from app.tracks.track_b.solver. Supply question text, optionally a dictionary of two to four A–D options and a lower-case subject. Requests are limited to 3,000 characters. A solved envelope contains track B, template ID, exact canonical givens, selected_option or null, and a result containing exact text, units, display answer, steps, LaTeX and reference metadata.

The parser separates inline options before normalizing scientific notation and unit aliases. Explicit targets such as “calculate final velocity” select one [catalog](FORMULA_CATALOG.md) relation. Units identify compatible variables. Use labels for same-dimension roles such as u and f, anode and cathode, initial and final volumes. Starts from rest supplies zero initial velocity. Label the two electrodes with reduction potentials. Kc requires A + B ⇌ C. Use a single included angle for work. Supply molar masses and gravity explicitly. Sign conventions and assumptions follow the catalog.

Options accept simple numeric values or ratios and supported units. Bare choices use the output unit. Matching accepts exact values and half-even decimal displays at 3 through 12 significant digits. Multiple matching letters yield ambiguous. No equivalent letter yields no_matching_option. Other terminal outcomes are unsupported, missing_information and invalid_input. No option is selected on failure.

This grammar handles curated single-step English questions. It cannot interpret arbitrary PYQs, diagrams, mixed theory and calculations, free-form equations, alternative constants, all chemical species or every negation. Question numbers can be ignored when explicitly labelled. Extra unassigned numbers normally cause refusal. Check the extracted inputs before using a result. The optional model extractor is unimplemented. See [integration](INTEGRATION.md).

## Wording that changes the numbers

`twists.py` reads a fixed set of changes before the formula is applied and shows each as a "Change:" step: a quantity halved, doubled, cut to a fraction or changed by a percentage; zero speed at the top of a vertical throw; kinetic energy lost on stopping; braking; the focal length sign of concave and convex lenses and mirrors; wires stretched or cut; lenses cut along or across the axis; dilution to a multiple of the volume; atoms per molecule; H+ and OH- from common strong acids and bases.

After that, every remaining word must be in the `KNOWN` list of words that do not affect the calculation. Any other word is refused by name. Add a word to `KNOWN` only if it can never change an answer. For example, "rolling" is left out because a rolling body also has spin energy.

Counting one element inside a named compound ("moles of oxygen in 88 g of CO2") is refused, because the answer depends on the compound's formula.

"Find the current" uses I = V / R for one resistor only. Series, parallel, diode and power questions are refused. Symbols copied from books are accepted: Ω, CO₂, [H⁺], H₃O⁺, 10⁻⁴, 10^{-4}, g mol⁻¹, ml.

"M" after a number is read as mol/L only for formulas that use concentration, never as a mass.

`data/track_b/twists.json` holds 108 hand-worked questions, written by the same author as the code. One fault appeared on first look at the 95 not used for development (a concave lens given without its minus sign) and is fixed. They are now regression tests, not an accuracy estimate for real exam questions.

## Evaluation scope

data/track_b/typed.json contains three development and two held paraphrases per original template plus 30 development and 20 held refusal cases. The expected canonical inputs, exact result and letter are stored independently of the parser. Metrics require a solved envelope to count a positive match. Negative cases require refusal, without scoring its precise subtype. Per-template counts are printed by the evaluation script. The examples reuse quantities across paraphrases. Held wording was fixed before running evaluation, but failures were visible during parser debugging. Treat results as regression coverage. Further validation needs independently sourced questions.

## Final untouched check

After parser development, the blind split added one new numeric scenario per original template and ten refusal cases. It was evaluated once before inclusion in the full regression run. The evaluation and test scripts read all three splits. See [results](TEST_REPORT.md) for the counts. These are author-written scenarios, with seven positive MCQs in total. No authentic PYQ accuracy estimate is implied.
