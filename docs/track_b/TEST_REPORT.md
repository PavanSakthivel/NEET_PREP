# Track B evaluation

Each template uses 1000 seeds starting at 100000 times its zero-based index. Time includes retries and excludes validation. Incorrect counts include any failed independent validation. Generation failures are separate. Rates use generated questions.

| Template | Generated | Correct | Incorrect | Wrong % | Duplicates | Unit failures | Generation failures | Mean ms per seed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| physics_kinetic_energy | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.887 |
| physics_final_velocity | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 1.202 |
| physics_ohms_law | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.833 |
| physics_potential_energy | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.946 |
| physics_displacement | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.999 |
| physics_velocity_displacement | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 2.808 |
| physics_average_velocity | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 1.020 |
| physics_work | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.901 |
| physics_average_power | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.777 |
| physics_electrical_power | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.745 |
| physics_series_resistance | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.844 |
| physics_parallel_resistance | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 1.156 |
| physics_thin_lens | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 1.340 |
| physics_spherical_mirror | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.879 |
| physics_lens_power | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.778 |
| chemistry_moles | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.722 |
| chemistry_particles | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.608 |
| chemistry_molarity | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.878 |
| chemistry_molality | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.883 |
| chemistry_mass_percentage | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.798 |
| chemistry_dilution | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.870 |
| chemistry_ph | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.803 |
| chemistry_equilibrium | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.910 |
| chemistry_cell_potential | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.785 |
| chemistry_electrolysis | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 2.722 |
| Overall | 25000 | 25000 | 0 | 0.0000 | 0 | 0 | 0 | 1.044 |

Distinct mathematical problems 18796 (75.18%). Repeats 6204. Zero input 489. Zero answer 0. Trivial 0. Integer endpoint hits (questions) 2077.
Zero input rate 1.96%. Zero answer rate 0.00%. Trivial rate 0.00%. Integer boundary rate 8.31%.

## Sampling and distractors

Inputs are ordered given-value tuples within each template. Repeats count additional samples of the same tuple regardless of choice order. Different inputs can have the same answer. Stems count distinct question text. Overall totals sum per-template counts.

| Template | Unique inputs | Repeats | Unique stems | Wordings | Problems | A | B | C | D | Retries | Invalid draws | Collisions | Invalid candidates | Exhausted pools |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| physics_kinetic_energy | 884 | 116 | 964 | 3 | 884 | 251 | 241 | 232 | 276 | 20 | 0 | 107 | 0 | 0 |
| physics_final_velocity | 958 | 42 | 988 | 3 | 958 | 251 | 262 | 258 | 229 | 143 | 0 | 30 | 0 | 0 |
| physics_ohms_law | 633 | 367 | 846 | 3 | 633 | 262 | 229 | 255 | 254 | 95 | 0 | 283 | 0 | 0 |
| physics_potential_energy | 963 | 37 | 989 | 3 | 963 | 260 | 271 | 251 | 218 | 0 | 0 | 62 | 0 | 0 |
| physics_displacement | 917 | 83 | 977 | 3 | 917 | 250 | 268 | 232 | 250 | 212 | 0 | 141 | 0 | 0 |
| physics_velocity_displacement | 950 | 50 | 986 | 3 | 950 | 245 | 239 | 272 | 244 | 540 | 416 | 199 | 582 | 0 |
| physics_average_velocity | 744 | 256 | 907 | 3 | 744 | 240 | 264 | 244 | 252 | 25 | 0 | 216 | 0 | 0 |
| physics_work | 951 | 49 | 980 | 3 | 951 | 255 | 238 | 265 | 242 | 0 | 0 | 501 | 0 | 0 |
| physics_average_power | 990 | 10 | 999 | 3 | 990 | 274 | 257 | 252 | 217 | 0 | 0 | 13 | 0 | 0 |
| physics_electrical_power | 411 | 589 | 717 | 3 | 411 | 257 | 275 | 241 | 227 | 0 | 0 | 206 | 0 | 0 |
| physics_series_resistance | 833 | 167 | 932 | 3 | 706 | 239 | 252 | 248 | 261 | 0 | 0 | 19 | 0 | 0 |
| physics_parallel_resistance | 825 | 175 | 936 | 3 | 683 | 236 | 259 | 266 | 239 | 0 | 0 | 20 | 0 | 0 |
| physics_thin_lens | 940 | 60 | 972 | 3 | 940 | 248 | 244 | 264 | 244 | 16 | 16 | 0 | 3 | 0 |
| physics_spherical_mirror | 932 | 68 | 981 | 3 | 932 | 248 | 242 | 260 | 250 | 14 | 14 | 5 | 2 | 0 |
| physics_lens_power | 199 | 801 | 486 | 3 | 199 | 245 | 219 | 265 | 271 | 4 | 4 | 0 | 0 | 0 |
| chemistry_moles | 966 | 34 | 988 | 3 | 966 | 246 | 247 | 233 | 274 | 0 | 0 | 6 | 0 | 0 |
| chemistry_particles | 639 | 361 | 865 | 3 | 639 | 253 | 238 | 236 | 273 | 0 | 0 | 180 | 0 | 0 |
| chemistry_molarity | 970 | 30 | 991 | 3 | 970 | 271 | 268 | 231 | 230 | 0 | 0 | 17 | 0 | 0 |
| chemistry_molality | 984 | 16 | 995 | 3 | 984 | 248 | 226 | 269 | 257 | 0 | 0 | 24 | 0 | 0 |
| chemistry_mass_percentage | 956 | 44 | 984 | 3 | 956 | 241 | 248 | 251 | 260 | 0 | 0 | 4 | 0 | 0 |
| chemistry_dilution | 1000 | 0 | 1000 | 3 | 1000 | 253 | 278 | 233 | 236 | 31 | 31 | 0 | 0 | 0 |
| chemistry_ph | 4 | 996 | 12 | 3 | 4 | 252 | 261 | 239 | 248 | 0 | 0 | 0 | 0 | 0 |
| chemistry_equilibrium | 328 | 672 | 624 | 3 | 328 | 253 | 264 | 227 | 256 | 0 | 0 | 57 | 0 | 0 |
| chemistry_cell_potential | 91 | 909 | 265 | 3 | 91 | 246 | 265 | 225 | 264 | 108 | 108 | 84 | 0 | 0 |
| chemistry_electrolysis | 997 | 3 | 999 | 3 | 997 | 233 | 261 | 249 | 257 | 1918 | 1918 | 0 | 0 | 0 |
| Overall | 19065 | 5935 | 21383 | 75 | 18796 | 6257 | 6316 | 6198 | 6229 | 3126 | 2507 | 2174 | 587 | 0 |

Retries are extra draws after the first. Invalid draws violate input constraints. Collisions count individual candidates matching a previously displayed value after rounding, including the answer. Invalid candidates are undefined, complex or nonfinite. Only an exhausted pool needs a new draw for distractor reasons.

## Input coverage in seeded samples

Choice counts show actual occurrences. Bounds show hits at each inclusive endpoint. Distinct values count sampled marginal values, not joint coverage. Integer ranges include values excluded by physical constraints, such as zero focal length.

| Template | Input | Kind | Distinct | Value (hits) | Missing choices or bounds |
|---|---|---|---:|---|---|
| physics_kinetic_energy | mass | Bounds | 100 | 1 (8), 100 (7) | None |
| physics_kinetic_energy | velocity | Bounds | 40 | 0 (0), 40 (26) | 0 |
| physics_final_velocity | u | Bounds | 61 | -30 (12), 30 (21) | None |
| physics_final_velocity | a | Bounds | 16 | -8 (75), 8 (59) | None |
| physics_final_velocity | t | Bounds | 15 | 0 (0), 15 (66) | 0 |
| physics_ohms_law | I | Bounds | 10 | 0 (0), 10 (113) | 0 |
| physics_ohms_law | R | Bounds | 100 | 1 (11), 100 (10) | None |
| physics_potential_energy | mass | Bounds | 100 | 1 (9), 100 (15) | None |
| physics_potential_energy | g | Choices | 2 | 9.8 (512), 10 (488) | None |
| physics_potential_energy | h | Bounds | 50 | 1 (11), 50 (18) | None |
| physics_displacement | u | Bounds | 41 | -20 (24), 20 (25) | None |
| physics_displacement | a | Bounds | 12 | -6 (80), 6 (85) | None |
| physics_displacement | t | Bounds | 12 | 0 (0), 12 (101) | 0 |
| physics_velocity_displacement | u | Bounds | 21 | 0 (50), 20 (74) | None |
| physics_velocity_displacement | a | Bounds | 11 | -5 (33), 6 (124) | None |
| physics_velocity_displacement | d | Bounds | 60 | 1 (29), 60 (15) | None |
| physics_average_velocity | u | Bounds | 41 | -20 (28), 20 (26) | None |
| physics_average_velocity | v | Bounds | 41 | -20 (23), 20 (24) | None |
| physics_work | F | Bounds | 80 | 1 (12), 80 (12) | None |
| physics_work | d | Bounds | 30 | 1 (38), 30 (28) | None |
| physics_work | theta | Choices | 4 | 0 (253), 60 (245), 90 (0), 120 (254), 180 (248) | 90 |
| physics_average_power | W | Bounds | 629 | 20 (1), 1000 (2) | None |
| physics_average_power | t | Bounds | 60 | 1 (13), 60 (8) | None |
| physics_electrical_power | V | Bounds | 47 | 2 (23), 48 (22) | None |
| physics_electrical_power | I | Bounds | 10 | 1 (103), 10 (109) | None |
| physics_series_resistance | R1 | Bounds | 50 | 1 (24), 50 (25) | None |
| physics_series_resistance | R2 | Bounds | 50 | 1 (19), 50 (21) | None |
| physics_parallel_resistance | R1 | Bounds | 50 | 1 (22), 50 (18) | None |
| physics_parallel_resistance | R2 | Bounds | 50 | 1 (26), 50 (17) | None |
| physics_thin_lens | u | Bounds | 96 | -100 (11), -5 (8) | None |
| physics_thin_lens | f | Bounds | 80 | -40 (12), 40 (13) | None |
| physics_spherical_mirror | u | Bounds | 96 | -100 (9), -5 (12) | None |
| physics_spherical_mirror | f | Bounds | 80 | -40 (15), 40 (12) | None |
| physics_lens_power | f | Bounds | 199 | -100 (2), 100 (5) | None |
| chemistry_moles | mass | Bounds | 100 | 1 (15), 100 (14) | None |
| chemistry_moles | M | Bounds | 197 | 2 (5), 200 (7) | None |
| chemistry_particles | n | Bounds | 639 | 0.01 (1), 10 (1) | None |
| chemistry_molarity | n | Bounds | 100 | 0.01 (13), 1 (8) | None |
| chemistry_molarity | amount | Bounds | 191 | 0.1 (3), 2 (10) | None |
| chemistry_molality | n | Bounds | 100 | 0.01 (4), 1 (15) | None |
| chemistry_molality | amount | Bounds | 190 | 0.1 (4), 2 (8) | None |
| chemistry_mass_percentage | solute | Bounds | 40 | 1 (27), 40 (24) | None |
| chemistry_mass_percentage | total | Bounds | 288 | 100 (2), 400 (1) | None |
| chemistry_dilution | M | Choices | 7 | 0.01 (149), 0.05 (141), 0.1 (155), 0.2 (135), 0.4 (129), 0.5 (152), 0.8 (139) | None |
| chemistry_dilution | initial | Bounds | 91 | 10 (8), 100 (13) | None |
| chemistry_dilution | final | Bounds | 400 | 50 (1), 500 (0) | 500 |
| chemistry_ph | H | Choices | 4 | 0.01 (238), 0.001 (251), 0.0001 (260), 0.00001 (251) | None |
| chemistry_equilibrium | A | Choices | 7 | 0.01 (142), 0.05 (151), 0.1 (134), 0.2 (144), 0.4 (153), 0.5 (150), 0.8 (126) | None |
| chemistry_equilibrium | B | Choices | 7 | 0.01 (140), 0.05 (155), 0.1 (141), 0.2 (142), 0.4 (139), 0.5 (140), 0.8 (143) | None |
| chemistry_equilibrium | C | Choices | 7 | 0.01 (135), 0.05 (154), 0.1 (150), 0.2 (157), 0.4 (131), 0.5 (124), 0.8 (149) | None |
| chemistry_cell_potential | cathode | Choices | 10 | 0.34 (92), 0.8 (126), 0 (84), -0.44 (55), 1.36 (113), 1.5 (107), 0.54 (104), 1.07 (102), 0.15 (99), 0.77 (118) | None |
| chemistry_cell_potential | anode | Choices | 10 | -0.76 (109), -0.44 (109), -0.13 (102), 0.34 (69), -2.37 (114), -1.66 (114), -2.71 (102), -0.25 (103), -0.14 (95), -0.41 (83) | None |
| chemistry_electrolysis | I | Bounds | 10 | 1 (99), 10 (110) | None |
| chemistry_electrolysis | t | Bounds | 881 | 60 (0), 3600 (0) | 60, 3600 |
| chemistry_electrolysis | M | Choices | 3 | 63.5 (350), 108 (316), 27 (334) | None |
| chemistry_electrolysis | z | Choices | 3 | 1 (316), 2 (350), 3 (334) | None |

## Separate reachability audit

Each marginal value (every integer or decimal tick or listed choice) is tested with other inputs drawn from endpoints and discrete choices until a validated MCQ is found. These probes are excluded from seeded totals. No valid context means no such combination met the physical constraints. Blocked means an allowed context existed but no validated question was found.

| Template | Field | Reached / declared | No valid context | Blocked |
|---|---|---:|---|---|
| physics_kinetic_energy | mass | 100/100 | None | None |
| physics_kinetic_energy | velocity | 41/41 | None | None |
| physics_final_velocity | u | 61/61 | None | None |
| physics_final_velocity | a | 17/17 | None | None |
| physics_final_velocity | t | 16/16 | None | None |
| physics_ohms_law | I | 11/11 | None | None |
| physics_ohms_law | R | 100/100 | None | None |
| physics_potential_energy | mass | 100/100 | None | None |
| physics_potential_energy | g | 2/2 | None | None |
| physics_potential_energy | h | 50/50 | None | None |
| physics_displacement | u | 41/41 | None | None |
| physics_displacement | a | 13/13 | None | None |
| physics_displacement | t | 13/13 | None | None |
| physics_velocity_displacement | u | 21/21 | None | None |
| physics_velocity_displacement | a | 12/12 | None | None |
| physics_velocity_displacement | d | 60/60 | None | None |
| physics_average_velocity | u | 41/41 | None | None |
| physics_average_velocity | v | 41/41 | None | None |
| physics_work | F | 80/80 | None | None |
| physics_work | d | 30/30 | None | None |
| physics_work | theta | 5/5 | None | None |
| physics_average_power | W | 981/981 | None | None |
| physics_average_power | t | 60/60 | None | None |
| physics_electrical_power | V | 47/47 | None | None |
| physics_electrical_power | I | 10/10 | None | None |
| physics_series_resistance | R1 | 50/50 | None | None |
| physics_series_resistance | R2 | 50/50 | None | None |
| physics_parallel_resistance | R1 | 50/50 | None | None |
| physics_parallel_resistance | R2 | 50/50 | None | None |
| physics_thin_lens | u | 96/96 | None | None |
| physics_thin_lens | f | 80/81 | [0] | None |
| physics_spherical_mirror | u | 96/96 | None | None |
| physics_spherical_mirror | f | 80/81 | [0] | None |
| physics_lens_power | f | 200/201 | [0] | None |
| chemistry_moles | mass | 100/100 | None | None |
| chemistry_moles | M | 199/199 | None | None |
| chemistry_particles | n | 1000/1000 | None | None |
| chemistry_molarity | n | 100/100 | None | None |
| chemistry_molarity | amount | 191/191 | None | None |
| chemistry_molality | n | 100/100 | None | None |
| chemistry_molality | amount | 191/191 | None | None |
| chemistry_mass_percentage | solute | 40/40 | None | None |
| chemistry_mass_percentage | total | 301/301 | None | None |
| chemistry_dilution | M | 7/7 | None | None |
| chemistry_dilution | initial | 91/91 | None | None |
| chemistry_dilution | final | 451/451 | None | None |
| chemistry_ph | H | 4/4 | None | None |
| chemistry_equilibrium | A | 7/7 | None | None |
| chemistry_equilibrium | B | 7/7 | None | None |
| chemistry_equilibrium | C | 7/7 | None | None |
| chemistry_cell_potential | cathode | 10/10 | None | None |
| chemistry_cell_potential | anode | 10/10 | None | None |
| chemistry_electrolysis | I | 10/10 | None | None |
| chemistry_electrolysis | t | 3541/3541 | None | None |
| chemistry_electrolysis | M | 3/3 | None | None |
| chemistry_electrolysis | z | 3/3 | None | None |

## Failing seeds

None.

## Scope

The suite checks inverse identities or separate reference calculations and displayed options. Samples may repeat inputs. No source line coverage measurement or textbook verification. Review references and question wording with a teacher before publication.

## Phase 2 comparison

The baseline on integrated main (87389b9) passed 212 tests. The full phase 2 run passed 499, comprising 425 Track B cases and 74 existing answer and pipeline tests. Both Ruff commands passed. Pytest reported the existing asyncio fixture loop scope deprecation warning. Three old parametrizations for discrete choices no longer apply to variables sampled on hundredth grids. New regression tests cover those grids. The generated audit above covers the original 25 templates. The inverse resistance variant is checked separately.

| Metric across 25,000 draws | Baseline | Phase 2 |
|---|---:|---:|
| Validated keys | 25,000 | 25,000 |
| Duplicate option failures | 0 | 0 |
| Generation failures | 0 | 0 |
| Distinct stems | 16,628 | 21,383 |
| Ordered numerical tuples | 16,628 | 19,065 |
| Repeated tuples | 8,372 | 5,935 |
| Particle tuples | 7 | 639 |
| Molarity tuples | 42 | 970 |
| Molality tuples | 42 | 984 |
| Cell potential tuples | 11 | 91 |

The old run reused seeds 0–999 for every template. Phase 2 separates seed ranges and uses standard mode. The changes include both sampling and seed selection. Sorted resistor pairs reduce phase 2 fingerprints to 18,796 distinct problems. Invalid draws, policy exclusions and candidate collisions were recovered before returning questions. The zero and trivial metrics apply to standard mode and the documented heuristic. Wording counts are variant IDs per template. Session deduplication was disabled for the sampling audit.

## Typed evaluation

| Split | Target | Givens | Exact and key | MCQs | Correct refusals | Wrong confident |
|---|---:|---:|---:|---:|---:|---:|
| Development | 75/75 | 75/75 | 75/75 | — | 30/30 | 0/105 |
| Held paraphrases | 50/50 | 50/50 | 50/50 | 5/5 | 20/20 | 0/70 |
| Final blind scenarios | 25/25 | 25/25 | 25/25 | 2/2 | 10/10 | 0/35 |

All original templates passed six positive examples each. The separate generated-stem check matched 78 keys and exact results from three seeds across 26 relations. See [typed solver limitations](TYPED_SOLVER.md). Rerunning evaluate_templates.py replaces this generated file. The typed metrics come from evaluate_typed.py.
