# Track B architecture

The [catalog](FORMULA_CATALOG.md) lists the 25 original practice templates and the optional inverse resistance problem. Each named specification declares canonical units, input variables, wording, a trusted SymPy calculation, an independent identity or reference check, and distractor strategies. Startup exercises dimensions with Pint. A dimensional check alone cannot establish a coefficient or sign.

## Three checks on the inputs

1. Variable.read accepts bounded signed decimal text with up to 30 digits on each side and a two-digit exponent. A small unit allowlist limits Pint to known conversions. Converted nonzero magnitudes must lie between 10⁻³⁰ and 10³⁰. Scales are rationalized with denominator at most 10⁹. Raw expressions never enter an expression evaluator.
2. validate_physical_constraints and the specification's condition apply to solving and generation. Positive denominators, nonnegative times, positive mass and concentration, real roots, Cartesian signs for real objects, finite focal configurations, cathode above anode and increasing dilution volume are examples. The signed kinematics equations allow negative velocities and accelerations. Speed from distance takes the positive root without reversal. Work uses the included angle from 0 to 180 degrees with reduced denominator at most 10,000. Ideal pH uses the supplied hydrogen ion concentration relative to 1 mol/L, with a computational ceiling of 55 mol/L. Students must check ideality. Electrolysis assumes full efficiency and F = 96500 C/mol. Known practice metals retain their specified charge states. Other molar masses require integral z from 1 to 8 and are not independently identified.
3. Generation also enforces the catalog sample grid. For example, 200 Ω is valid for solving although resistance draws for voltage practice stop at 100 Ω. Decimal grids for particle amount, solution amount and solvent mass use hundredths.

## Practice sessions

The CLI defaults to standard mode. Standard, easy, medium and hard reject zero results and zeros in current, speed, elapsed time or acceleration. Initial rest is allowed. Easy reduces upper bounds, medium uses standard sampling, hard favors upper positive ranges and converts selected units. Difficulty filters choose template families separately. Conceptual mode allows boundaries and deliberately chooses 90° for work. The single-question Python API defaults to mixed for historical boundary regressions. Subject batches default to standard.

Batch generation shares a set of normalized fingerprints. A fingerprint contains the template, unknown and relation, output unit and canonical exact arguments. The template fixes the physical assumptions. Commutative resistor pairs are sorted. Wording and shuffled letters are excluded. Each request gets at most 50 draws per template. Exhaustion means the retry budget was spent. Small pools such as the four pH concentrations repeat quickly across sessions.

## Verification and display

The calculation runs on exact rationals, radicals or logarithms. The check typically inverts the equation. Work also uses the complementary sine identity. pH checks the recovered concentration ratio. Non-exact checks use 45-digit evaluation and a 10⁻³⁵ residual bound. No stored expression is parsed during validation. The validator recomputes the result, applies the check and rebuilds feedback, LaTeX, reference, stem and options. It shares code with generation so a shared formula or rendering error may escape this audit.

Student options start at three significant digits, half-even, retaining small exact integers. Equal displays are discarded. If fewer than three alternatives survive the engine retries through six digits. A valid question has four distinct displays and exactly one answer. The legacy display helper remains available. Keep graded records server-side and use q.student() before submission. Validation does not authenticate untrusted client records.
