# Track B evaluation

Seeds 0 through 999 for each template. Time includes retries and excludes validation. Incorrect counts include any failed independent validation. Generation failures are separate. Rates use generated questions.

| Template | Generated | Correct | Incorrect | Wrong % | Duplicates | Unit failures | Generation failures | Mean ms per seed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| physics_kinetic_energy | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.464 |
| physics_final_velocity | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.312 |
| physics_ohms_law | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.323 |
| physics_potential_energy | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.580 |
| physics_displacement | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.420 |
| physics_velocity_displacement | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 1.776 |
| physics_average_velocity | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.298 |
| physics_work | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.551 |
| physics_average_power | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.455 |
| physics_electrical_power | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.323 |
| physics_series_resistance | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.321 |
| physics_parallel_resistance | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.448 |
| physics_thin_lens | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.485 |
| physics_spherical_mirror | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.395 |
| physics_lens_power | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.293 |
| chemistry_moles | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.411 |
| chemistry_particles | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.293 |
| chemistry_molarity | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.337 |
| chemistry_molality | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.396 |
| chemistry_mass_percentage | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.456 |
| chemistry_dilution | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.587 |
| chemistry_ph | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.266 |
| chemistry_equilibrium | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.473 |
| chemistry_cell_potential | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.453 |
| chemistry_electrolysis | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.969 |
| Overall | 25000 | 25000 | 0 | 0.0000 | 0 | 0 | 0 | 0.483 |

## Sampling and distractors

Inputs are ordered given-value tuples within each template. Repeats count additional samples of the same tuple regardless of choice order. Different inputs can have the same answer. Stems count distinct question text. Overall totals sum per-template counts.

| Template | Unique inputs | Repeats | Unique stems | A | B | C | D | Retries | Invalid draws | Collisions | Invalid candidates | Exhausted pools |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| physics_kinetic_energy | 886 | 114 | 886 | 253 | 244 | 232 | 271 | 0 | 0 | 163 | 0 | 0 |
| physics_final_velocity | 973 | 27 | 973 | 237 | 256 | 266 | 241 | 0 | 0 | 544 | 0 | 0 |
| physics_ohms_law | 682 | 318 | 682 | 246 | 234 | 243 | 277 | 0 | 0 | 473 | 96 | 0 |
| physics_potential_energy | 956 | 44 | 956 | 253 | 249 | 248 | 250 | 0 | 0 | 83 | 0 | 0 |
| physics_displacement | 931 | 69 | 931 | 234 | 247 | 261 | 258 | 0 | 0 | 620 | 0 | 0 |
| physics_velocity_displacement | 953 | 47 | 953 | 247 | 252 | 241 | 260 | 348 | 348 | 649 | 506 | 0 |
| physics_average_velocity | 754 | 246 | 754 | 249 | 244 | 232 | 275 | 0 | 0 | 222 | 0 | 0 |
| physics_work | 962 | 38 | 962 | 231 | 251 | 257 | 261 | 0 | 0 | 994 | 0 | 0 |
| physics_average_power | 995 | 5 | 995 | 260 | 232 | 236 | 272 | 0 | 0 | 15 | 0 | 0 |
| physics_electrical_power | 417 | 583 | 417 | 243 | 241 | 233 | 283 | 0 | 0 | 186 | 0 | 0 |
| physics_series_resistance | 831 | 169 | 831 | 253 | 233 | 241 | 273 | 0 | 0 | 33 | 0 | 0 |
| physics_parallel_resistance | 831 | 169 | 831 | 253 | 233 | 241 | 273 | 0 | 0 | 26 | 0 | 0 |
| physics_thin_lens | 944 | 56 | 944 | 246 | 238 | 240 | 276 | 25 | 25 | 3 | 5 | 0 |
| physics_spherical_mirror | 943 | 57 | 943 | 246 | 243 | 235 | 276 | 23 | 23 | 2 | 8 | 0 |
| physics_lens_power | 200 | 800 | 200 | 245 | 235 | 263 | 257 | 4 | 4 | 0 | 0 | 0 |
| chemistry_moles | 977 | 23 | 977 | 251 | 233 | 242 | 274 | 0 | 0 | 2 | 0 | 0 |
| chemistry_particles | 7 | 993 | 7 | 245 | 235 | 266 | 254 | 0 | 0 | 0 | 0 | 0 |
| chemistry_molarity | 42 | 958 | 42 | 253 | 236 | 240 | 271 | 0 | 0 | 419 | 0 | 0 |
| chemistry_molality | 42 | 958 | 42 | 253 | 236 | 240 | 271 | 0 | 0 | 419 | 0 | 0 |
| chemistry_mass_percentage | 959 | 41 | 959 | 250 | 240 | 232 | 278 | 0 | 0 | 0 | 0 | 0 |
| chemistry_dilution | 998 | 2 | 998 | 237 | 233 | 267 | 263 | 28 | 28 | 0 | 0 | 0 |
| chemistry_ph | 4 | 996 | 4 | 249 | 246 | 244 | 261 | 0 | 0 | 0 | 0 | 0 |
| chemistry_equilibrium | 333 | 667 | 333 | 233 | 236 | 267 | 264 | 0 | 0 | 60 | 0 | 0 |
| chemistry_cell_potential | 11 | 989 | 11 | 230 | 225 | 250 | 295 | 460 | 460 | 272 | 0 | 0 |
| chemistry_electrolysis | 997 | 3 | 997 | 261 | 265 | 225 | 249 | 1960 | 1960 | 0 | 0 | 0 |
| Overall | 16628 | 8372 | 16628 | 6158 | 6017 | 6142 | 6683 | 2848 | 2848 | 5185 | 615 | 0 |

Retries are extra draws after the first. Invalid draws violate input constraints. Collisions count individual candidates matching a previously displayed value after rounding, including the answer. Invalid candidates are undefined, complex or nonfinite. Only an exhausted pool needs a new draw for distractor reasons.

## Input coverage in seeded samples

Choice counts show actual occurrences. Bounds show hits at each inclusive endpoint. Distinct values count sampled marginal values, not joint coverage. Integer ranges include values excluded by physical constraints, such as zero focal length.

| Template | Input | Kind | Distinct | Value (hits) | Missing choices or bounds |
|---|---|---|---:|---|---|
| physics_kinetic_energy | mass | Bounds | 100 | 1 (8), 100 (7) | None |
| physics_kinetic_energy | velocity | Bounds | 41 | 0 (19), 40 (26) | None |
| physics_final_velocity | u | Bounds | 61 | -30 (14), 30 (12) | None |
| physics_final_velocity | a | Bounds | 17 | -8 (45), 8 (66) | None |
| physics_final_velocity | t | Bounds | 16 | 0 (64), 15 (91) | None |
| physics_ohms_law | I | Bounds | 11 | 0 (96), 10 (90) | None |
| physics_ohms_law | R | Bounds | 100 | 1 (10), 100 (9) | None |
| physics_potential_energy | mass | Bounds | 100 | 1 (8), 100 (7) | None |
| physics_potential_energy | g | Choices | 2 | 9.8 (479), 10 (521) | None |
| physics_potential_energy | h | Bounds | 50 | 1 (18), 50 (25) | None |
| physics_displacement | u | Bounds | 41 | -20 (18), 20 (24) | None |
| physics_displacement | a | Bounds | 13 | -6 (66), 6 (76) | None |
| physics_displacement | t | Bounds | 13 | 0 (74), 12 (82) | None |
| physics_velocity_displacement | u | Bounds | 21 | 0 (30), 20 (62) | None |
| physics_velocity_displacement | a | Bounds | 12 | -5 (22), 6 (101) | None |
| physics_velocity_displacement | d | Bounds | 60 | 1 (13), 60 (15) | None |
| physics_average_velocity | u | Bounds | 41 | -20 (18), 20 (24) | None |
| physics_average_velocity | v | Bounds | 41 | -20 (21), 20 (24) | None |
| physics_work | F | Bounds | 80 | 1 (9), 80 (14) | None |
| physics_work | d | Bounds | 30 | 1 (34), 30 (34) | None |
| physics_work | theta | Choices | 5 | 0 (201), 60 (174), 90 (194), 120 (220), 180 (211) | None |
| physics_average_power | W | Bounds | 640 | 20 (0), 1000 (0) | 20, 1000 |
| physics_average_power | t | Bounds | 60 | 1 (15), 60 (16) | None |
| physics_electrical_power | V | Bounds | 47 | 2 (17), 48 (20) | None |
| physics_electrical_power | I | Bounds | 10 | 1 (93), 10 (102) | None |
| physics_series_resistance | R1 | Bounds | 50 | 1 (17), 50 (14) | None |
| physics_series_resistance | R2 | Bounds | 50 | 1 (18), 50 (19) | None |
| physics_parallel_resistance | R1 | Bounds | 50 | 1 (17), 50 (14) | None |
| physics_parallel_resistance | R2 | Bounds | 50 | 1 (18), 50 (19) | None |
| physics_thin_lens | u | Bounds | 96 | -100 (9), -5 (8) | None |
| physics_thin_lens | f | Bounds | 80 | -40 (12), 40 (13) | None |
| physics_spherical_mirror | u | Bounds | 96 | -100 (9), -5 (7) | None |
| physics_spherical_mirror | f | Bounds | 80 | -40 (12), 40 (13) | None |
| physics_lens_power | f | Bounds | 200 | -100 (4), 100 (5) | None |
| chemistry_moles | mass | Bounds | 100 | 1 (8), 100 (7) | None |
| chemistry_moles | M | Bounds | 198 | 2 (3), 200 (7) | None |
| chemistry_particles | n | Choices | 7 | 0.05 (159), 0.1 (154), 0.2 (136), 0.25 (143), 0.5 (151), 1 (128), 2 (129) | None |
| chemistry_molarity | n | Choices | 7 | 0.05 (159), 0.1 (154), 0.2 (136), 0.25 (143), 0.5 (151), 1 (128), 2 (129) | None |
| chemistry_molarity | amount | Choices | 6 | 0.1 (157), 0.2 (168), 0.25 (174), 0.5 (169), 1 (177), 2 (155) | None |
| chemistry_molality | n | Choices | 7 | 0.05 (159), 0.1 (154), 0.2 (136), 0.25 (143), 0.5 (151), 1 (128), 2 (129) | None |
| chemistry_molality | amount | Choices | 6 | 0.1 (157), 0.2 (168), 0.25 (174), 0.5 (169), 1 (177), 2 (155) | None |
| chemistry_mass_percentage | solute | Bounds | 40 | 1 (18), 40 (33) | None |
| chemistry_mass_percentage | total | Bounds | 288 | 100 (3), 400 (4) | None |
| chemistry_dilution | M | Choices | 7 | 0.01 (157), 0.05 (153), 0.1 (140), 0.2 (145), 0.4 (151), 0.5 (130), 0.8 (124) | None |
| chemistry_dilution | initial | Bounds | 91 | 10 (13), 100 (8) | None |
| chemistry_dilution | final | Bounds | 400 | 50 (1), 500 (3) | None |
| chemistry_ph | H | Choices | 4 | 0.01 (257), 0.001 (246), 0.0001 (252), 0.00001 (245) | None |
| chemistry_equilibrium | A | Choices | 7 | 0.01 (159), 0.05 (154), 0.1 (136), 0.2 (143), 0.4 (151), 0.5 (128), 0.8 (129) | None |
| chemistry_equilibrium | B | Choices | 7 | 0.01 (127), 0.05 (149), 0.1 (150), 0.2 (146), 0.4 (149), 0.5 (136), 0.8 (143) | None |
| chemistry_equilibrium | C | Choices | 7 | 0.01 (147), 0.05 (125), 0.1 (120), 0.2 (140), 0.4 (145), 0.5 (165), 0.8 (158) | None |
| chemistry_cell_potential | cathode | Choices | 4 | 0.34 (272), 0.8 (368), 0 (272), -0.44 (88) | None |
| chemistry_cell_potential | anode | Choices | 4 | -0.76 (359), -0.44 (258), -0.13 (279), 0.34 (104) | None |
| chemistry_electrolysis | I | Bounds | 10 | 1 (103), 10 (100) | None |
| chemistry_electrolysis | t | Bounds | 884 | 60 (0), 3600 (0) | 60, 3600 |
| chemistry_electrolysis | M | Choices | 3 | 63.5 (335), 108 (313), 27 (352) | None |
| chemistry_electrolysis | z | Choices | 3 | 1 (313), 2 (335), 3 (352) | None |

## Separate reachability audit

Each marginal value (every integer or listed choice) is tested with other inputs drawn from endpoints and discrete choices until a validated MCQ is found. These probes are excluded from seeded totals. No valid context means no such combination met the physical constraints. Blocked means an allowed context existed but no validated question was found.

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
| chemistry_particles | n | 7/7 | None | None |
| chemistry_molarity | n | 7/7 | None | None |
| chemistry_molarity | amount | 6/6 | None | None |
| chemistry_molality | n | 7/7 | None | None |
| chemistry_molality | amount | 6/6 | None | None |
| chemistry_mass_percentage | solute | 40/40 | None | None |
| chemistry_mass_percentage | total | 301/301 | None | None |
| chemistry_dilution | M | 7/7 | None | None |
| chemistry_dilution | initial | 91/91 | None | None |
| chemistry_dilution | final | 451/451 | None | None |
| chemistry_ph | H | 4/4 | None | None |
| chemistry_equilibrium | A | 7/7 | None | None |
| chemistry_equilibrium | B | 7/7 | None | None |
| chemistry_equilibrium | C | 7/7 | None | None |
| chemistry_cell_potential | cathode | 4/4 | None | None |
| chemistry_cell_potential | anode | 4/4 | None | None |
| chemistry_electrolysis | I | 10/10 | None | None |
| chemistry_electrolysis | t | 3541/3541 | None | None |
| chemistry_electrolysis | M | 3/3 | None | None |
| chemistry_electrolysis | z | 3/3 | None | None |

## Failing seeds

None.

## Scope

The suite checks inverse identities or separate reference calculations and displayed options. Samples may repeat inputs. No source line coverage measurement or textbook verification. Review references and question wording with a teacher before publication.

## Regression checks for this run

On Windows with Python 3.14, pytest passed 138 tests in 7.78 seconds. Ruff lint and formatting passed, including an explicit README formatting check. The stationary displacement case at seed 257 is covered by a regression test. The probes cover individual values, not every joint combination.
