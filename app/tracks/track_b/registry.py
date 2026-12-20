from functools import lru_cache

import sympy as s

from .base import NumericalTemplate, Variable, pick, units

templates = [
    NumericalTemplate(
        template_id="physics_kinetic_energy",
        chapter="Work, Energy and Power",
        grade=11,
        difficulty="easy",
        wording="A body of mass {mass} moves at {velocity}. Find its classical kinetic energy.",
        inputs={"mass": Variable("kg", 1, 100), "velocity": Variable("m/s", 0, 40)},
        unit="J",
        formula="KE = mass × velocity² / 2",
        calculate=lambda mass, velocity: mass * velocity**2 / 2,
        verify=lambda y, mass, velocity: 2 * y == velocity * mass * velocity,
        mistakes={
            "forgot_half": (
                "Omitted the factor 1/2",
                lambda mass, velocity: mass * velocity**2,
            ),
            "forgot_square": (
                "Used speed to the first power",
                lambda mass, velocity: mass * velocity / 2,
            ),
            "used_momentum_formula": (
                "Calculated momentum",
                lambda mass, velocity: mass * velocity,
            ),
        },
    ),
    NumericalTemplate(
        template_id="physics_final_velocity",
        chapter="Kinematics",
        grade=11,
        difficulty="easy",
        wording="A body starts at {u} with constant acceleration {a} for {t}. Find its signed final velocity along the same axis.",
        inputs={
            "u": Variable("m/s", -30, 30),
            "a": Variable("m/s^2", -8, 8),
            "t": Variable("s", 0, 15),
        },
        unit="m/s",
        formula="v = u + a × t",
        calculate=lambda u, a, t: u + a * t,
        verify=lambda y, u, a, t: y - u == t * a,
        mistakes={
            "sign_error": ("Reversed acceleration", lambda u, a, t: u - a * t),
            "ignored_initial": ("Ignored starting velocity", lambda u, a, t: a * t),
            "wrong_formula": (
                "Computed average velocity",
                lambda u, a, t: u + a * t / 2,
            ),
        },
    ),
    NumericalTemplate(
        template_id="physics_ohms_law",
        chapter="Current Electricity",
        grade=12,
        difficulty="easy",
        wording="A current of {I} flows through an ohmic resistor of {R} at fixed temperature. Find the voltage drop.",
        inputs={"I": Variable("A", 0, 10), "R": Variable("ohm", 1, 100)},
        unit="V",
        formula="V = I × R",
        calculate=lambda I, R: I * R,
        verify=lambda y, I, R: y / R == I,
        mistakes={
            "inverted_formula": ("Divided resistance by current", lambda I, R: R / I),
            "power_formula": ("Computed dissipated power", lambda I, R: I**2 * R),
            "unit_conversion_error": (
                "Misplaced a decimal in current",
                lambda I, R: I * R / 10,
            ),
        },
    ),
    NumericalTemplate(
        template_id="physics_potential_energy",
        chapter="Work, Energy and Power",
        grade=11,
        difficulty="easy",
        wording="A mass of {mass} is raised by {h} near Earth. Find the increase in potential energy for constant g = {g}.",
        inputs={
            "mass": Variable("kg", 1, 100),
            "g": pick("m/s^2", 9.8, 10),
            "h": Variable("m", 1, 50),
        },
        unit="J",
        formula="PE = mass × g × h",
        calculate=lambda mass, g, h: mass * g * h,
        verify=lambda y, mass, g, h: y / h / g == mass,
        mistakes={
            "ignored_gravity": ("Omitted g", lambda mass, g, h: mass * h),
            "wrong_formula": (
                "Introduced a kinetic energy factor",
                lambda mass, g, h: mass * g * h / 2,
            ),
            "ignored_height": ("Computed weight only", lambda mass, g, h: mass * g),
        },
    ),
]


def root(x):
    return x**0.5 if isinstance(x, units.Quantity) else s.sqrt(x)


def cosine(angle):
    if isinstance(angle, units.Quantity):
        angle.to("degree")
        return 1
    return s.cos(s.pi * angle / 180)


def lens_power(f):
    return 1 / f.to("m") if isinstance(f, units.Quantity) else 100 / f


templates.extend(
    [
        NumericalTemplate(
            template_id="physics_displacement",
            chapter="Kinematics",
            grade=11,
            difficulty="medium",
            wording="Find signed displacement in {t} from initial velocity {u} under constant acceleration {a}.",
            inputs={
                "u": Variable("m/s", -20, 20),
                "a": Variable("m/s^2", -6, 6),
                "t": Variable("s", 0, 12),
            },
            unit="m",
            formula="S = u × t + a × t² / 2",
            calculate=lambda u, a, t: u * t + a * t**2 / 2,
            verify=lambda y, u, a, t: 2 * y == t * (2 * u + t * a),
            mistakes={
                "forgot_half": ("Omitted half", lambda u, a, t: u * t + a * t**2),
                "forgot_square": (
                    "Used time instead of its square",
                    lambda u, a, t: u * t + a * t / 2,
                ),
                "ignored_initial": ("Assumed rest", lambda u, a, t: a * t**2 / 2),
            },
        ),
        NumericalTemplate(
            template_id="physics_velocity_displacement",
            chapter="Kinematics",
            grade=11,
            difficulty="medium",
            wording="Starting at {u}, a body travels {d} under constant acceleration {a} without reversing. Find its final speed (nonnegative root).",
            inputs={
                "u": Variable("m/s", 0, 20),
                "a": Variable("m/s^2", -5, 6),
                "d": Variable("m", 1, 60),
            },
            unit="m/s",
            formula="v = sqrt(u² + 2 × a × d)",
            calculate=lambda u, a, d: root(u**2 + 2 * a * d),
            verify=lambda y, u, a, d: y >= 0 and y**2 - u**2 == 2 * a * d,
            mistakes={
                "forgot_two": (
                    "Omitted factor two",
                    lambda u, a, d: root(u**2 + a * d),
                ),
                "ignored_initial": ("Assumed rest", lambda u, a, d: root(2 * a * d)),
                "forgot_square": (
                    "Used initial speed instead of its square",
                    lambda u, a, d: root(u + 2 * a * d),
                ),
            },
            condition=lambda u, a, d: u**2 + 2 * a * d >= 0 and (u > 0 or a > 0),
        ),
        NumericalTemplate(
            template_id="physics_average_velocity",
            chapter="Kinematics",
            grade=11,
            difficulty="easy",
            wording="Velocity changes uniformly from {u} to {v} in a nonzero time. Find signed average velocity.",
            inputs={"u": Variable("m/s", -20, 20), "v": Variable("m/s", -20, 20)},
            unit="m/s",
            formula="avg = (u + v) / 2",
            calculate=lambda u, v: (u + v) / 2,
            verify=lambda y, u, v: y - u == v - y,
            mistakes={
                "forgot_half": ("Added without averaging", lambda u, v: u + v),
                "sign_error": ("Halved the change", lambda u, v: (v - u) / 2),
                "final_only": ("Used final velocity", lambda u, v: v),
            },
        ),
        NumericalTemplate(
            template_id="physics_work",
            chapter="Work, Energy and Power",
            grade=11,
            difficulty="medium",
            wording="A constant force {F} acts at {theta} to a displacement of {d}. Find signed work by this force.",
            inputs={
                "F": Variable("N", 1, 80),
                "d": Variable("m", 1, 30),
                "theta": pick("degree", 0, 60, 90, 120, 180),
            },
            unit="J",
            formula="W = F × d × cos_deg(theta)",
            calculate=lambda F, d, theta: F * d * cosine(theta),
            verify=lambda y, F, d, theta: (
                y == F * d * s.sin(s.pi * (90 - theta) / 180)
                or abs((y - F * d * s.sin(s.pi * (90 - theta) / 180)).evalf(45))
                < s.Float("1e-35")
            ),
            mistakes={
                "ignored_angle": ("Used force magnitude", lambda F, d, theta: F * d),
                "sign_error": (
                    "Reversed the projection",
                    lambda F, d, theta: -F * d * cosine(theta),
                ),
                "extra_half": (
                    "Halved the projection",
                    lambda F, d, theta: F * d * cosine(theta) / 2,
                ),
            },
        ),
        NumericalTemplate(
            template_id="physics_average_power",
            chapter="Work, Energy and Power",
            grade=11,
            difficulty="easy",
            wording="A machine delivers {W} of useful work in {t}. Find average useful power.",
            inputs={"W": Variable("J", 20, 1000), "t": Variable("s", 1, 60)},
            unit="W",
            formula="P = W / t",
            calculate=lambda W, t: W / t,
            verify=lambda y, W, t: y * t == W,
            mistakes={
                "multiplied_time": ("Multiplied by duration", lambda W, t: W * t),
                "extra_half": ("Halved the work", lambda W, t: W / (2 * t)),
                "unit_conversion_error": (
                    "Misplaced a decimal in time",
                    lambda W, t: 10 * W / t,
                ),
            },
        ),
        NumericalTemplate(
            template_id="physics_electrical_power",
            chapter="Current Electricity",
            grade=12,
            difficulty="easy",
            wording="A DC load draws {I} at constant voltage {V}. Find absorbed power.",
            inputs={"V": Variable("V", 2, 48), "I": Variable("A", 1, 10)},
            unit="W",
            formula="P = V × I",
            calculate=lambda V, I: V * I,
            verify=lambda y, V, I: y / V == I,
            mistakes={
                "wrong_formula": ("Calculated resistance", lambda V, I: V / I),
                "extra_square": ("Squared current again", lambda V, I: V * I**2),
                "extra_half": ("Used a peak AC factor", lambda V, I: V * I / 2),
            },
        ),
        NumericalTemplate(
            template_id="physics_series_resistance",
            chapter="Current Electricity",
            grade=12,
            difficulty="easy",
            wording="Ideal resistors {R1} and {R2} are connected in series. Find equivalent resistance.",
            inputs={"R1": Variable("ohm", 1, 50), "R2": Variable("ohm", 1, 50)},
            unit="ohm",
            formula="R = R1 + R2",
            calculate=lambda R1, R2: R1 + R2,
            verify=lambda y, R1, R2: y - R2 == R1,
            mistakes={
                "series_parallel_confusion": (
                    "Used the opposite connection",
                    lambda R1, R2: R1 * R2 / (R1 + R2),
                ),
                "averaged": ("Used arithmetic mean", lambda R1, R2: (R1 + R2) / 2),
                "equal_resistors": (
                    "Treated both as the first resistor",
                    lambda R1, R2: 2 * R1,
                ),
            },
        ),
        NumericalTemplate(
            template_id="physics_parallel_resistance",
            chapter="Current Electricity",
            grade=12,
            difficulty="medium",
            wording="Ideal resistors {R1} and {R2} are connected in parallel. Find equivalent resistance.",
            inputs={"R1": Variable("ohm", 1, 50), "R2": Variable("ohm", 1, 50)},
            unit="ohm",
            formula="R = R1 × R2 / (R1 + R2)",
            calculate=lambda R1, R2: R1 * R2 / (R1 + R2),
            verify=lambda y, R1, R2: 1 / y == 1 / R1 + 1 / R2,
            mistakes={
                "series_parallel_confusion": (
                    "Used the opposite connection",
                    lambda R1, R2: R1 + R2,
                ),
                "averaged": ("Used arithmetic mean", lambda R1, R2: (R1 + R2) / 2),
                "equal_resistors": (
                    "Treated both as the first resistor",
                    lambda R1, R2: R1 / 2,
                ),
            },
        ),
        NumericalTemplate(
            template_id="physics_thin_lens",
            chapter="Ray Optics and Optical Instruments",
            grade=12,
            difficulty="hard",
            wording="For a thin lens in air with f = {f} and u = {u}, find signed image distance v. Use Cartesian signs with incident light travelling right and a real object. Assume paraxial rays.",
            inputs={"u": Variable("cm", -100, -5), "f": Variable("cm", -40, 40)},
            unit="cm",
            formula="v = f × u / (u + f)",
            calculate=lambda u, f: f * u / (u + f),
            verify=lambda y, u, f: 1 / y - 1 / u == 1 / f,
            mistakes={
                "sign_error": (
                    "Used the opposite optical formula",
                    lambda u, f: f * u / (u - f),
                ),
                "reversed_axis": ("Reversed image sign", lambda u, f: -f * u / (u + f)),
                "infinite_object": ("Assumed a very distant object", lambda u, f: f),
            },
            condition=lambda u, f: f != 0 and u != -f,
        ),
        NumericalTemplate(
            template_id="physics_spherical_mirror",
            chapter="Ray Optics and Optical Instruments",
            grade=12,
            difficulty="hard",
            wording="For a spherical mirror with f = {f} and u = {u}, find signed image distance v. Use Cartesian signs with incident light travelling right and a real object. Assume paraxial rays.",
            inputs={"u": Variable("cm", -100, -5), "f": Variable("cm", -40, 40)},
            unit="cm",
            formula="v = f × u / (u - f)",
            calculate=lambda u, f: f * u / (u - f),
            verify=lambda y, u, f: 1 / y + 1 / u == 1 / f,
            mistakes={
                "sign_error": (
                    "Used the opposite optical formula",
                    lambda u, f: f * u / (u + f),
                ),
                "reversed_axis": ("Reversed image sign", lambda u, f: -f * u / (u - f)),
                "infinite_object": ("Assumed a very distant object", lambda u, f: f),
            },
            condition=lambda u, f: f != 0 and u != f,
        ),
        NumericalTemplate(
            template_id="physics_lens_power",
            chapter="Ray Optics and Optical Instruments",
            grade=12,
            difficulty="medium",
            wording="A thin lens in air has signed focal length {f} (positive for converging). Find its power in dioptres.",
            inputs={"f": Variable("cm", -100, 100)},
            unit="dioptre",
            formula="P = 100 / f",
            calculate=lambda f: lens_power(f),
            verify=lambda y, f: y * f == 100,
            mistakes={
                "unit_conversion_error": (
                    "Took reciprocal in centimetres",
                    lambda f: 1 / f,
                ),
                "sign_error": ("Reversed convergence", lambda f: -100 / f),
                "wrong_power_of_ten": ("Converted as millimetres", lambda f: 1000 / f),
            },
            condition=lambda f: f != 0,
        ),
    ]
)


def particles(n):
    constant = 6022 * 10**20
    if isinstance(n, units.Quantity):
        return n * constant * units("molecules/mol")
    return n * constant


def percent(solute, total):
    if isinstance(solute, units.Quantity):
        return (solute / total).to("percent")
    return 100 * solute / total


@lru_cache(maxsize=16)
def acidity(H):
    if isinstance(H, units.Quantity):
        return H / units("mol/L")
    if H.is_number:
        if H.p == 1 and str(H.q).rstrip("0") == "1":
            return s.Integer(len(str(H.q)) - 1)
        return -s.log(H) / s.log(10)
    return -s.log(H, 10)


def deposit(I, t, M, z):
    constant = 96500
    if isinstance(I, units.Quantity):
        constant *= units("C/mol")
    return I * t * M / (z * constant)


templates.extend(
    [
        NumericalTemplate(
            template_id="chemistry_moles",
            chapter="Some Basic Concepts of Chemistry",
            grade=11,
            difficulty="easy",
            wording="A pure sample has mass {mass} and molar mass {M}. Find the amount in moles.",
            inputs={"mass": Variable("g", 1, 100), "M": Variable("g/mol", 2, 200)},
            unit="mol",
            formula="n = mass / M",
            calculate=lambda mass, M: mass / M,
            verify=lambda y, mass, M: y * M == mass,
            mistakes={
                "inverted_formula": (
                    "Inverted the mass ratio",
                    lambda mass, M: M / mass,
                ),
                "wrong_power_of_ten": (
                    "Shifted the decimal",
                    lambda mass, M: 10 * mass / M,
                ),
                "diatomic_error": (
                    "Doubled the molar mass",
                    lambda mass, M: mass / (2 * M),
                ),
            },
        ),
        NumericalTemplate(
            template_id="chemistry_particles",
            chapter="Some Basic Concepts of Chemistry",
            grade=11,
            difficulty="easy",
            wording="How many molecules are in {n} of a molecular gas? Use Avogadro constant 6.022 × 10^23 per mole.",
            inputs={"n": Variable("mol", 0.01, 10, divisor=100)},
            unit="molecules",
            formula="N = n × 6.022 × 10^23",
            calculate=lambda n: particles(n),
            verify=lambda y, n: y / 10**23 == n * s.Rational(6022, 1000),
            mistakes={
                "wrong_power_of_ten": ("Used exponent 22", lambda n: particles(n) / 10),
                "counted_atoms": (
                    "Counted two particles per molecule",
                    lambda n: 2 * particles(n),
                ),
                "incorrect_constant": (
                    "Rounded the coefficient to six",
                    lambda n: 6 * n * 10**23,
                ),
            },
        ),
        NumericalTemplate(
            template_id="chemistry_molarity",
            chapter="Solutions",
            grade=12,
            difficulty="easy",
            wording="A solution contains {n} of solute. The final solution volume is {amount}. Find the molarity.",
            inputs={
                "n": Variable("mol", 0.01, 1, divisor=100),
                "amount": Variable("L", 0.1, 2, divisor=100),
            },
            unit="mol/L",
            formula="M = n / amount",
            calculate=lambda n, amount: n / amount,
            verify=lambda y, n, amount: y * amount == n,
            mistakes={
                "inverted_formula": (
                    "Inverted the ratio",
                    lambda n, amount: amount / n,
                ),
                "unit_conversion_error": (
                    "Used milli-units in denominator",
                    lambda n, amount: n / (1000 * amount),
                ),
                "wrong_formula": (
                    "Multiplied by denominator",
                    lambda n, amount: n * amount,
                ),
            },
        ),
        NumericalTemplate(
            template_id="chemistry_molality",
            chapter="Solutions",
            grade=12,
            difficulty="easy",
            wording="A solution contains {n} of solute. The solvent mass is {amount}. Find the molality.",
            inputs={
                "n": Variable("mol", 0.01, 1, divisor=100),
                "amount": Variable("kg", 0.1, 2, divisor=100),
            },
            unit="mol/kg",
            formula="m = n / amount",
            calculate=lambda n, amount: n / amount,
            verify=lambda y, n, amount: y * amount == n,
            mistakes={
                "inverted_formula": (
                    "Inverted the ratio",
                    lambda n, amount: amount / n,
                ),
                "unit_conversion_error": (
                    "Used milli-units in denominator",
                    lambda n, amount: n / (1000 * amount),
                ),
                "wrong_formula": (
                    "Multiplied by denominator",
                    lambda n, amount: n * amount,
                ),
            },
        ),
        NumericalTemplate(
            template_id="chemistry_mass_percentage",
            chapter="Some Basic Concepts of Chemistry",
            grade=11,
            difficulty="easy",
            wording="A solution of total mass {total} includes {solute} of solute. Find the solute mass percentage.",
            inputs={"solute": Variable("g", 1, 40), "total": Variable("g", 100, 400)},
            unit="%",
            formula="w = 100 × solute / total",
            calculate=lambda solute, total: percent(solute, total),
            verify=lambda y, solute, total: y * total == solute * 100,
            mistakes={
                "forgot_percent": (
                    "Reported mass fraction",
                    lambda solute, total: solute / total,
                ),
                "solvent_only": (
                    "Divided by solvent mass",
                    lambda solute, total: 100 * solute / (total - solute),
                ),
                "double_count": (
                    "Added solute twice",
                    lambda solute, total: 100 * solute / (total + solute),
                ),
            },
            condition=lambda solute, total: solute < total,
        ),
        NumericalTemplate(
            template_id="chemistry_dilution",
            chapter="Solutions",
            grade=12,
            difficulty="medium",
            wording="Dilute {initial} of a solution of concentration {M} to {final} without losing solute. Find final molarity.",
            inputs={
                "M": pick("mol/L", 0.01, 0.05, 0.1, 0.2, 0.4, 0.5, 0.8),
                "initial": Variable("mL", 10, 100),
                "final": Variable("mL", 50, 500),
            },
            unit="mol/L",
            formula="result = M × initial / final",
            calculate=lambda M, initial, final: M * initial / final,
            verify=lambda y, M, initial, final: y * final == initial * M,
            mistakes={
                "inverted_formula": (
                    "Reversed volume ratio",
                    lambda M, initial, final: M * final / initial,
                ),
                "added_volume": (
                    "Treated final volume as water added",
                    lambda M, initial, final: M * initial / (initial + final),
                ),
                "unchanged": ("Ignored dilution", lambda M, initial, final: M),
            },
            condition=lambda M, initial, final: initial < final,
        ),
        NumericalTemplate(
            template_id="chemistry_ph",
            chapter="Equilibrium",
            grade=11,
            difficulty="medium",
            wording="A dilute strong monoprotic acid is fully dissociated at {H}. Neglect water ionisation and assume ideal behaviour. Find pH relative to 1 mol/L.",
            inputs={"H": pick("mol/L", "0.01", "0.001", "0.0001", "0.00001")},
            unit="",
            formula="pH = -log10(H / 1)",
            calculate=lambda H: acidity(H),
            verify=lambda y, H: abs((10 ** (-y) / H - 1).evalf(45)) < s.Float("1e-35"),
            mistakes={
                "incorrect_logarithm": ("Used natural logarithm", lambda H: -s.log(H)),
                "exponent_high": (
                    "Overestimated dilution tenfold",
                    lambda H: acidity(H) + 1,
                ),
                "exponent_low": (
                    "Underestimated dilution tenfold",
                    lambda H: acidity(H) - 1,
                ),
            },
        ),
        NumericalTemplate(
            template_id="chemistry_equilibrium",
            chapter="Equilibrium",
            grade=11,
            difficulty="hard",
            wording="For A + B ⇌ C, equilibrium concentrations are A = {A}, B = {B}, C = {C}. Find the concentration quotient Kc using molar concentrations.",
            inputs={
                "A": pick("mol/L", 0.01, 0.05, 0.1, 0.2, 0.4, 0.5, 0.8),
                "B": pick("mol/L", 0.01, 0.05, 0.1, 0.2, 0.4, 0.5, 0.8),
                "C": pick("mol/L", 0.01, 0.05, 0.1, 0.2, 0.4, 0.5, 0.8),
            },
            unit="L/mol",
            formula="Kc = C / (A × B)",
            calculate=lambda A, B, C: C / (A * B),
            verify=lambda y, A, B, C: y * A * B == C,
            mistakes={
                "inverted_formula": ("Reversed reaction", lambda A, B, C: A * B / C),
                "added_reactants": (
                    "Added concentrations",
                    lambda A, B, C: C / (A + B),
                ),
                "omitted_reactant": ("Left out B", lambda A, B, C: C / A),
            },
        ),
        NumericalTemplate(
            template_id="chemistry_cell_potential",
            chapter="Electrochemistry",
            grade=12,
            difficulty="medium",
            wording="Standard reduction potentials are {cathode} at the cathode and {anode} at the anode. Find the standard galvanic cell emf.",
            inputs={
                "cathode": pick(
                    "V", 0.34, 0.8, 0, -0.44, 1.36, 1.5, 0.54, 1.07, 0.15, 0.77
                ),
                "anode": pick(
                    "V",
                    -0.76,
                    -0.44,
                    -0.13,
                    0.34,
                    -2.37,
                    -1.66,
                    -2.71,
                    -0.25,
                    -0.14,
                    -0.41,
                ),
            },
            unit="V",
            formula="E = cathode - anode",
            calculate=lambda cathode, anode: cathode - anode,
            verify=lambda y, cathode, anode: y + anode == cathode,
            mistakes={
                "sign_error": (
                    "Reversed electrodes",
                    lambda cathode, anode: anode - cathode,
                ),
                "added_potentials": (
                    "Added reduction potentials",
                    lambda cathode, anode: anode + cathode,
                ),
                "incorrect_electron_count": (
                    "Doubled an intensive potential",
                    lambda cathode, anode: 2 * (cathode - anode),
                ),
            },
            condition=lambda cathode, anode: cathode > anode,
        ),
        NumericalTemplate(
            template_id="chemistry_electrolysis",
            chapter="Electrochemistry",
            grade=12,
            difficulty="hard",
            wording="A constant current of {I} flows for {t}. The electron count per metal ion is {z} and metal molar mass is {M}. Find deposited mass at 100% efficiency using F = 96500 C/mol.",
            inputs={
                "I": Variable("A", 1, 10),
                "t": Variable("s", 60, 3600),
                "M": pick("g/mol", 63.5, 108, 27),
                "z": pick("dimensionless", 1, 2, 3),
            },
            unit="g",
            formula="mass = I × t × M / (z × 96500)",
            calculate=lambda I, t, M, z: deposit(I, t, M, z),
            verify=lambda y, I, t, M, z: y * z * 96500 / M == t * I,
            mistakes={
                "incorrect_electron_count": (
                    "Used one extra electron",
                    lambda I, t, M, z: deposit(I, t, M, z + 1),
                ),
                "unit_conversion_error": (
                    "Used minutes with amperes",
                    lambda I, t, M, z: deposit(I, t, M, z) / 60,
                ),
                "incorrect_constant": (
                    "Used 100000 C/mol",
                    lambda I, t, M, z: I * t * M / (z * 100000),
                ),
            },
            condition=lambda I, t, M, z: (
                z.is_Integer
                and 1 <= z <= 8
                and (
                    M not in (s.Rational(127, 2), 108, 27)
                    or (2 * M, z) in {(127, 2), (216, 1), (54, 3)}
                )
            ),
        ),
    ]
)

# Optional inverse exercise, outside the original 25-template sampling pool.
resistance_from_voltage = NumericalTemplate(
    template_id="physics_ohms_resistance",
    chapter="Current Electricity",
    grade=12,
    difficulty="easy",
    wording="An ohmic resistor draws {I} at {V}. Find its resistance.",
    inputs={"V": Variable("V", 1, 240), "I": Variable("A", 1, 10)},
    unit="ohm",
    formula="R = V / I",
    calculate=lambda V, I: V / I,
    verify=lambda y, V, I: y * I == V,
    condition=lambda V, I: I > 0,
    mistakes={
        "power": ("Multiplied voltage and current", lambda V, I: V * I),
        "conductance": ("Found conductance", lambda V, I: I / V),
        "squared_current": ("Divided by current twice", lambda V, I: V / I**2),
    },
)

current_from_voltage = NumericalTemplate(
    template_id="physics_ohms_current",
    chapter="Current Electricity",
    grade=12,
    difficulty="easy",
    wording="An ohmic resistor of {R} is connected to {V}. Find the current.",
    inputs={"V": Variable("V", 1, 240), "R": Variable("ohm", 1, 100)},
    unit="A",
    formula="I = V / R",
    calculate=lambda V, R: V / R,
    verify=lambda y, V, R: y * R == V,
    condition=lambda V, R: R > 0,
    mistakes={
        "product": ("Multiplied voltage and resistance", lambda V, R: V * R),
        "inverse": ("Divided resistance by voltage", lambda V, R: R / V),
        "squared_resistance": ("Divided by resistance twice", lambda V, R: V / R**2),
    },
)
