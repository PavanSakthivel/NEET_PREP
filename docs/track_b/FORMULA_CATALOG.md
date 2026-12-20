# Formula catalog

All entries have unverified NCERT references. Section and page are unknown. Ranges include both endpoints. Lists give the allowed values. Braces mark input fields. All signed distances follow the Cartesian convention. Ranges describe sampling only. See ARCHITECTURE.md for solver domains. Generation also rejects option collisions.

## physics_kinetic_energy

Class 11 · Work, Energy and Power · easy

A body of mass {mass} moves at {velocity}. Find its classical kinetic energy.

**KE = mass × velocity² / 2** in J

- mass (kg) — 1 to 100
- velocity (m/s) — 0 to 40



## physics_final_velocity

Class 11 · Kinematics · easy

A body starts at {u} with constant acceleration {a} for {t}. Find its signed final velocity along the same axis.

**v = u + a × t** in m/s

- u (m/s) — -30 to 30
- a (m/s^2) — -8 to 8
- t (s) — 0 to 15



## physics_ohms_law

Class 12 · Current Electricity · easy

A current of {I} flows through an ohmic resistor of {R} at fixed temperature. Find the voltage drop.

**V = I × R** in V

- I (A) — 0 to 10
- R (ohm) — 1 to 100



## physics_potential_energy

Class 11 · Work, Energy and Power · easy

A mass of {mass} is raised by {h} near Earth. Find the increase in potential energy for constant g = {g}.

**PE = mass × g × h** in J

- mass (kg) — 1 to 100
- g (m/s^2) — 9.8, 10
- h (m) — 1 to 50



## physics_displacement

Class 11 · Kinematics · medium

Find signed displacement in {t} from initial velocity {u} under constant acceleration {a}.

**S = u × t + a × t² / 2** in m

- u (m/s) — -20 to 20
- a (m/s^2) — -6 to 6
- t (s) — 0 to 12



## physics_velocity_displacement

Class 11 · Kinematics · medium

Starting at {u}, a body travels {d} under constant acceleration {a} without reversing. Find its final speed (nonnegative root).

**v = sqrt(u² + 2 × a × d)** in m/s

- u (m/s) — 0 to 20
- a (m/s^2) — -5 to 6
- d (m) — 1 to 60

Nonnegative radicand. No stationary start with nonpositive acceleration.

## physics_average_velocity

Class 11 · Kinematics · easy

Velocity changes uniformly from {u} to {v} in a nonzero time. Find signed average velocity.

**avg = (u + v) / 2** in m/s

- u (m/s) — -20 to 20
- v (m/s) — -20 to 20



## physics_work

Class 11 · Work, Energy and Power · medium

A constant force {F} acts at {theta} to a displacement of {d}. Find signed work by this force.

**W = F × d × cos_deg(theta)** in J

- F (N) — 1 to 80
- d (m) — 1 to 30
- theta (degree) — 0, 60, 90, 120, 180



## physics_average_power

Class 11 · Work, Energy and Power · easy

A machine delivers {W} of useful work in {t}. Find average useful power.

**P = W / t** in W

- W (J) — 20 to 1000
- t (s) — 1 to 60



## physics_electrical_power

Class 12 · Current Electricity · easy

A DC load draws {I} at constant voltage {V}. Find absorbed power.

**P = V × I** in W

- V (V) — 2 to 48
- I (A) — 1 to 10



## physics_series_resistance

Class 12 · Current Electricity · easy

Ideal resistors {R1} and {R2} are connected in series. Find equivalent resistance.

**R = R1 + R2** in ohm

- R1 (ohm) — 1 to 50
- R2 (ohm) — 1 to 50



## physics_parallel_resistance

Class 12 · Current Electricity · medium

Ideal resistors {R1} and {R2} are connected in parallel. Find equivalent resistance.

**R = R1 × R2 / (R1 + R2)** in ohm

- R1 (ohm) — 1 to 50
- R2 (ohm) — 1 to 50



## physics_thin_lens

Class 12 · Ray Optics and Optical Instruments · hard

For a thin lens in air with f = {f} and u = {u}, find signed image distance v. Use Cartesian signs with incident light travelling right and a real object. Assume paraxial rays.

**v = f × u / (u + f)** in cm

- u (cm) — -100 to -5
- f (cm) — -40 to 40

Nonzero f and u + f.

## physics_spherical_mirror

Class 12 · Ray Optics and Optical Instruments · hard

For a spherical mirror with f = {f} and u = {u}, find signed image distance v. Use Cartesian signs with incident light travelling right and a real object. Assume paraxial rays.

**v = f × u / (u - f)** in cm

- u (cm) — -100 to -5
- f (cm) — -40 to 40

Nonzero f and u − f.

## physics_lens_power

Class 12 · Ray Optics and Optical Instruments · medium

A thin lens in air has signed focal length {f} (positive for converging). Find its power in dioptres.

**P = 100 / f** in dioptre

- f (cm) — -100 to 100

Nonzero focal length in cm.

## chemistry_moles

Class 11 · Some Basic Concepts of Chemistry · easy

A pure sample has mass {mass} and molar mass {M}. Find the amount in moles.

**n = mass / M** in mol

- mass (g) — 1 to 100
- M (g/mol) — 2 to 200



## chemistry_particles

Class 11 · Some Basic Concepts of Chemistry · easy

How many molecules are in {n} of a molecular gas? Use Avogadro constant 6.022 × 10^23 per mole.

**N = n × 6.022 × 10^23** in molecules

- n (mol) — 0.01 to 10



## chemistry_molarity

Class 12 · Solutions · easy

A solution contains {n} of solute. The final solution volume is {amount}. Find the molarity.

**M = n / amount** in mol/L

- n (mol) — 0.01 to 1
- amount (L) — 0.1 to 2



## chemistry_molality

Class 12 · Solutions · easy

A solution contains {n} of solute. The solvent mass is {amount}. Find the molality.

**m = n / amount** in mol/kg

- n (mol) — 0.01 to 1
- amount (kg) — 0.1 to 2



## chemistry_mass_percentage

Class 11 · Some Basic Concepts of Chemistry · easy

A solution of total mass {total} includes {solute} of solute. Find the solute mass percentage.

**w = 100 × solute / total** in %

- solute (g) — 1 to 40
- total (g) — 100 to 400

Solute mass below total mass.

## chemistry_dilution

Class 12 · Solutions · medium

Dilute {initial} of a solution of concentration {M} to {final} without losing solute. Find final molarity.

**result = M × initial / final** in mol/L

- M (mol/L) — 0.01, 0.05, 0.1, 0.2, 0.4, 0.5, 0.8
- initial (mL) — 10 to 100
- final (mL) — 50 to 500

Final volume exceeds initial volume.

## chemistry_ph

Class 11 · Equilibrium · medium

A dilute strong monoprotic acid is fully dissociated at {H}. Neglect water ionisation and assume ideal behaviour. Find pH relative to 1 mol/L.

**pH = -log10(H / 1)** in dimensionless units

- H (mol/L) — 0.01, 0.001, 0.0001, 0.00001



## chemistry_equilibrium

Class 11 · Equilibrium · hard

For A + B ⇌ C, equilibrium concentrations are A = {A}, B = {B}, C = {C}. Find the concentration quotient Kc using molar concentrations.

**Kc = C / (A × B)** in L/mol

- A (mol/L) — 0.01, 0.05, 0.1, 0.2, 0.4, 0.5, 0.8
- B (mol/L) — 0.01, 0.05, 0.1, 0.2, 0.4, 0.5, 0.8
- C (mol/L) — 0.01, 0.05, 0.1, 0.2, 0.4, 0.5, 0.8



## chemistry_cell_potential

Class 12 · Electrochemistry · medium

Standard reduction potentials are {cathode} at the cathode and {anode} at the anode. Find the standard galvanic cell emf.

**E = cathode - anode** in V

- cathode (V) — 0.34, 0.8, 0, -0.44, 1.36, 1.5, 0.54, 1.07, 0.15, 0.77
- anode (V) — -0.76, -0.44, -0.13, 0.34, -2.37, -1.66, -2.71, -0.25, -0.14, -0.41

Cathode potential exceeds anode potential.

## chemistry_electrolysis

Class 12 · Electrochemistry · hard

A constant current of {I} flows for {t}. The electron count per metal ion is {z} and metal molar mass is {M}. Find deposited mass at 100% efficiency using F = 96500 C/mol.

**mass = I × t × M / (z × 96500)** in g

- I (A) — 1 to 10
- t (s) — 60 to 3600
- M (g/mol) — 63.5, 108, 27
- z (dimensionless) — 1, 2, 3

Practice (M, z) pairs are (63.5, 2), (108, 1), (27, 3).

## physics_ohms_resistance

Class 12 · Current Electricity · easy

An ohmic resistor draws {I} at {V}. Find its resistance.

**R = V / I** in ohm

- V (V) — 1 to 240
- I (A) — 1 to 10

## physics_ohms_current

Class 12 · Current Electricity · easy

An ohmic resistor of {R} is connected to {V}. Find the current.

**I = V / R** in A

- V (V) — 1 to 240
- R (ohm) — 1 to 100
