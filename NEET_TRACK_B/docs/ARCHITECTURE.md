# Architecture
A registry of immutable formula specifications drives structured solving and generation. Each formula has a separate mathematical check. Only the server keeps the graded record. The student view uses an explicit allowlist.
## From inputs to a grade

1. At import, reject duplicate IDs. Run each callable with Pint quantities to check its output dimensions. Angle, constant, percentage and logarithm helpers handle the dimensional form separately. The dimensional check cannot prove a coefficient or a sign.
2. Resolve an exact ID and require exactly the registered fields. Convert allowed unit symbols using Pint before checking canonical bounds, choices and joint constraints. The metric and time conversions rationalize Pint's scale with a bounded denominator. Arbitrary unit expressions and offset units are outside scope. Angles are supplied in degrees.
3. Compute with SymPy rationals from decimal text. Keep radicals symbolic. For pH the numerical value of concentration in mol/L represents its ratio to 1 mol/L. Concentration Kc uses the textbook dimensional convention. Supplied constants define the precision of each problem.
4. Check an inverse relation or reference value independently of distractors. For example, lens and mirror calculations use solved expressions while validation checks reciprocal distances. Work uses a separate exact cosine table. Speed must satisfy both the squared identity and the root sign.
5. Format numerical options to six significant digits using half-even rounding and scientific notation outside the ordinary display interval. Irrational values use 30-digit numerical evaluation at display time. Reject nonfinite or colliding displays. Shuffle labels using a local Random instance. Exact answers stay in the private result.
6. Validation checks the claimed rational against the identity, or reconstructs the nonnegative speed from givens, then checks the answer, shuffled label, units, wording and distractor metadata. It never executes stored formulas or calls the structured solver. The evaluator shares display logic with generation. Separate regression tests cover rounding and known examples.

## Failures and limits

A direct solve raises ValueError for unsupported inputs. A failed mathematical invariant raises ArithmeticError. Generation retries unsuitable draws up to 50 times, then raises RuntimeError. The report counts exhausted seeds as failures. Rejected internal draws are part of sampling. Distractor collisions bias accepted distributions, so some valid solver cases such as zero kinetic energy never appear as MCQs. Difficulty is an author label. Seeds are for replay, not confidentiality.

Template definitions are code. Treat their nested maps as read-only. Validation checks mathematical integrity within a trusted process. It does not authenticate client records. Never accept a client-provided graded record.
