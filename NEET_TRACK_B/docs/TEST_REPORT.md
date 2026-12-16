# Track B evaluation

Seeds 0 through 999 for each template. Time includes retries and excludes validation. Incorrect counts include any failed independent validation. Generation failures are separate. Rates use generated questions.

| Template | Generated | Correct | Incorrect | Wrong % | Duplicates | Unit failures | Generation failures | Mean ms per attempt |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| physics_kinetic_energy | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.533 |
| physics_final_velocity | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.672 |
| physics_ohms_law | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.437 |
| physics_potential_energy | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.447 |
| physics_displacement | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.546 |
| physics_velocity_displacement | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 2.400 |
| physics_average_velocity | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.344 |
| physics_work | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 1.042 |
| physics_average_power | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.469 |
| physics_electrical_power | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.389 |
| physics_series_resistance | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.324 |
| physics_parallel_resistance | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.435 |
| physics_thin_lens | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.574 |
| physics_spherical_mirror | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.487 |
| physics_lens_power | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.274 |
| chemistry_moles | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.498 |
| chemistry_particles | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.268 |
| chemistry_molarity | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.519 |
| chemistry_molality | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.567 |
| chemistry_mass_percentage | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.375 |
| chemistry_dilution | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.594 |
| chemistry_ph | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.234 |
| chemistry_equilibrium | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.500 |
| chemistry_cell_potential | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.428 |
| chemistry_electrolysis | 1000 | 1000 | 0 | 0.0000 | 0 | 0 | 0 | 0.744 |
| Overall | 25000 | 25000 | 0 | 0.0000 | 0 | 0 | 0 | 0.564 |

## Failing seeds

None.

## Scope

The suite checks inverse identities or separate reference calculations and displayed options. Samples may repeat inputs. No coverage measurement or textbook verification. Review references and question wording with a teacher before publication.

## Fast checks

Windows, Python 3.14.0. All 73 pytest tests passed in 5.03 seconds. Ruff lint and format checks passed for 15 files. No line coverage data collected.
