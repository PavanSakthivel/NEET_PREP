from functools import lru_cache

import sympy as s

from .base import NumericalTemplate, Variable, pick, units

templates = [
    NumericalTemplate(
        "physics_kinetic_energy",
        "Work, Energy and Power",
        11,
        "easy",
        "A body of mass {mass} moves at {velocity}. Find its classical kinetic energy.",
        {"mass": Variable("kg", 1, 100), "velocity": Variable("m/s", 0, 40)},
        "J",
        "KE = mass × velocity² / 2",
        lambda mass, velocity: mass * velocity**2 / 2,
        lambda y, mass, velocity: 2 * y == velocity * mass * velocity,
        {
            "forgot_half": ("Omitted the factor 1/2", lambda mass, velocity: mass * velocity**2),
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
        "physics_final_velocity",
        "Kinematics",
        11,
        "easy",
        "A body starts at {u} with constant acceleration {a} for {t}. Find its signed final velocity along the same axis.",
        {"u": Variable("m/s", -30, 30), "a": Variable("m/s^2", -8, 8), "t": Variable("s", 0, 15)},
        "m/s",
        "v = u + a × t",
        lambda u, a, t: u + a * t,
        lambda y, u, a, t: y - u == t * a,
        {
            "sign_error": ("Reversed acceleration", lambda u, a, t: u - a * t),
            "ignored_initial": ("Ignored starting velocity", lambda u, a, t: a * t),
            "wrong_formula": ("Computed average velocity", lambda u, a, t: u + a * t / 2),
        },
    ),
    NumericalTemplate(
        "physics_ohms_law",
        "Current Electricity",
        12,
        "easy",
        "A current of {I} flows through an ohmic resistor of {R} at fixed temperature. Find the voltage drop.",
        {"I": Variable("A", 0, 10), "R": Variable("ohm", 1, 100)},
        "V",
        "V = I × R",
        lambda I, R: I * R,
        lambda y, I, R: y / R == I,
        {
            "inverted_formula": ("Divided resistance by current", lambda I, R: R / I),
            "power_formula": ("Computed dissipated power", lambda I, R: I**2 * R),
            "unit_conversion_error": ("Misplaced a decimal in current", lambda I, R: I * R / 10),
        },
    ),
    NumericalTemplate(
        "physics_potential_energy",
        "Work, Energy and Power",
        11,
        "easy",
        "A mass of {mass} is raised by {h} near Earth. Find the increase in potential energy for constant g = {g}.",
        {"mass": Variable("kg", 1, 100), "g": pick("m/s^2", 9.8, 10), "h": Variable("m", 1, 50)},
        "J",
        "PE = mass × g × h",
        lambda mass, g, h: mass * g * h,
        lambda y, mass, g, h: y / h / g == mass,
        {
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
            "physics_displacement",
            "Kinematics",
            11,
            "medium",
            "Find signed displacement in {t} from initial velocity {u} under constant acceleration {a}.",
            {
                "u": Variable("m/s", -20, 20),
                "a": Variable("m/s^2", -6, 6),
                "t": Variable("s", 0, 12),
            },
            "m",
            "S = u × t + a × t² / 2",
            lambda u, a, t: u * t + a * t**2 / 2,
            lambda y, u, a, t: 2 * y == t * (2 * u + t * a),
            {
                "forgot_half": ("Omitted half", lambda u, a, t: u * t + a * t**2),
                "forgot_square": (
                    "Used time instead of its square",
                    lambda u, a, t: u * t + a * t / 2,
                ),
                "ignored_initial": ("Assumed rest", lambda u, a, t: a * t**2 / 2),
            },
        ),
        NumericalTemplate(
            "physics_velocity_displacement",
            "Kinematics",
            11,
            "medium",
            "Starting at {u}, a body travels {d} under constant acceleration {a} without reversing. Find its final speed (nonnegative root).",
            {"u": Variable("m/s", 0, 20), "a": Variable("m/s^2", -5, 6), "d": Variable("m", 1, 60)},
            "m/s",
            "v = sqrt(u² + 2 × a × d)",
            lambda u, a, d: root(u**2 + 2 * a * d),
            lambda y, u, a, d: y >= 0 and y**2 - u**2 == 2 * a * d,
            {
                "forgot_two": ("Omitted factor two", lambda u, a, d: root(u**2 + a * d)),
                "ignored_initial": ("Assumed rest", lambda u, a, d: root(2 * a * d)),
                "forgot_square": (
                    "Used initial speed instead of its square",
                    lambda u, a, d: root(u + 2 * a * d),
                ),
            },
            lambda u, a, d: u**2 + 2 * a * d >= 0 and (u > 0 or a > 0),
        ),
        NumericalTemplate(
            "physics_average_velocity",
            "Kinematics",
            11,
            "easy",
            "Velocity changes uniformly from {u} to {v} in a nonzero time. Find signed average velocity.",
            {"u": Variable("m/s", -20, 20), "v": Variable("m/s", -20, 20)},
            "m/s",
            "avg = (u + v) / 2",
            lambda u, v: (u + v) / 2,
            lambda y, u, v: y - u == v - y,
            {
                "forgot_half": ("Added without averaging", lambda u, v: u + v),
                "sign_error": ("Halved the change", lambda u, v: (v - u) / 2),
                "final_only": ("Used final velocity", lambda u, v: v),
            },
        ),
        NumericalTemplate(
            "physics_work",
            "Work, Energy and Power",
            11,
            "medium",
            "A constant force {F} acts at {theta} to a displacement of {d}. Find signed work by this force.",
            {
                "F": Variable("N", 1, 80),
                "d": Variable("m", 1, 30),
                "theta": pick("degree", 0, 60, 90, 120, 180),
            },
            "J",
            "W = F × d × cos_deg(theta)",
            lambda F, d, theta: F * d * cosine(theta),
            lambda y, F, d, theta: 2 * y == F * d * {0: 2, 60: 1, 90: 0, 120: -1, 180: -2}[theta],
            {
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
            "physics_average_power",
            "Work, Energy and Power",
            11,
            "easy",
            "A machine delivers {W} of useful work in {t}. Find average useful power.",
            {"W": Variable("J", 20, 1000), "t": Variable("s", 1, 60)},
            "W",
            "P = W / t",
            lambda W, t: W / t,
            lambda y, W, t: y * t == W,
            {
                "multiplied_time": ("Multiplied by duration", lambda W, t: W * t),
                "extra_half": ("Halved the work", lambda W, t: W / (2 * t)),
                "unit_conversion_error": ("Misplaced a decimal in time", lambda W, t: 10 * W / t),
            },
        ),
        NumericalTemplate(
            "physics_electrical_power",
            "Current Electricity",
            12,
            "easy",
            "A DC load draws {I} at constant voltage {V}. Find absorbed power.",
            {"V": Variable("V", 2, 48), "I": Variable("A", 1, 10)},
            "W",
            "P = V × I",
            lambda V, I: V * I,
            lambda y, V, I: y / V == I,
            {
                "wrong_formula": ("Calculated resistance", lambda V, I: V / I),
                "extra_square": ("Squared current again", lambda V, I: V * I**2),
                "extra_half": ("Used a peak AC factor", lambda V, I: V * I / 2),
            },
        ),
        NumericalTemplate(
            "physics_series_resistance",
            "Current Electricity",
            12,
            "easy",
            "Ideal resistors {R1} and {R2} are connected in series. Find equivalent resistance.",
            {"R1": Variable("ohm", 1, 50), "R2": Variable("ohm", 1, 50)},
            "ohm",
            "R = R1 + R2",
            lambda R1, R2: R1 + R2,
            lambda y, R1, R2: y - R2 == R1,
            {
                "series_parallel_confusion": (
                    "Used the opposite connection",
                    lambda R1, R2: R1 * R2 / (R1 + R2),
                ),
                "averaged": ("Used arithmetic mean", lambda R1, R2: (R1 + R2) / 2),
                "equal_resistors": ("Treated both as the first resistor", lambda R1, R2: 2 * R1),
            },
        ),
        NumericalTemplate(
            "physics_parallel_resistance",
            "Current Electricity",
            12,
            "medium",
            "Ideal resistors {R1} and {R2} are connected in parallel. Find equivalent resistance.",
            {"R1": Variable("ohm", 1, 50), "R2": Variable("ohm", 1, 50)},
            "ohm",
            "R = R1 × R2 / (R1 + R2)",
            lambda R1, R2: R1 * R2 / (R1 + R2),
            lambda y, R1, R2: 1 / y == 1 / R1 + 1 / R2,
            {
                "series_parallel_confusion": (
                    "Used the opposite connection",
                    lambda R1, R2: R1 + R2,
                ),
                "averaged": ("Used arithmetic mean", lambda R1, R2: (R1 + R2) / 2),
                "equal_resistors": ("Treated both as the first resistor", lambda R1, R2: R1 / 2),
            },
        ),
        NumericalTemplate(
            "physics_thin_lens",
            "Ray Optics and Optical Instruments",
            12,
            "hard",
            "For a thin lens in air with f = {f} and u = {u}, find signed image distance v. Use Cartesian signs with incident light travelling right and a real object. Assume paraxial rays.",
            {"u": Variable("cm", -100, -5), "f": Variable("cm", -40, 40)},
            "cm",
            "v = f × u / (u + f)",
            lambda u, f: f * u / (u + f),
            lambda y, u, f: 1 / y - 1 / u == 1 / f,
            {
                "sign_error": ("Used the opposite optical formula", lambda u, f: f * u / (u - f)),
                "reversed_axis": ("Reversed image sign", lambda u, f: -f * u / (u + f)),
                "infinite_object": ("Assumed a very distant object", lambda u, f: f),
            },
            lambda u, f: f != 0 and u != -f,
        ),
        NumericalTemplate(
            "physics_spherical_mirror",
            "Ray Optics and Optical Instruments",
            12,
            "hard",
            "For a spherical mirror with f = {f} and u = {u}, find signed image distance v. Use Cartesian signs with incident light travelling right and a real object. Assume paraxial rays.",
            {"u": Variable("cm", -100, -5), "f": Variable("cm", -40, 40)},
            "cm",
            "v = f × u / (u - f)",
            lambda u, f: f * u / (u - f),
            lambda y, u, f: 1 / y + 1 / u == 1 / f,
            {
                "sign_error": ("Used the opposite optical formula", lambda u, f: f * u / (u + f)),
                "reversed_axis": ("Reversed image sign", lambda u, f: -f * u / (u - f)),
                "infinite_object": ("Assumed a very distant object", lambda u, f: f),
            },
            lambda u, f: f != 0 and u != f,
        ),
        NumericalTemplate(
            "physics_lens_power",
            "Ray Optics and Optical Instruments",
            12,
            "medium",
            "A thin lens in air has signed focal length {f} (positive for converging). Find its power in dioptres.",
            {"f": Variable("cm", -100, 100)},
            "dioptre",
            "P = 100 / f",
            lambda f: lens_power(f),
            lambda y, f: y * f == 100,
            {
                "unit_conversion_error": ("Took reciprocal in centimetres", lambda f: 1 / f),
                "sign_error": ("Reversed convergence", lambda f: -100 / f),
                "wrong_power_of_ten": ("Converted as millimetres", lambda f: 1000 / f),
            },
            lambda f: f != 0,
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
        return s.expand_log(-s.log(H) / s.log(10), force=True).simplify()
    return -s.log(H, 10)


def deposit(I, t, M, z):
    constant = 96500
    if isinstance(I, units.Quantity):
        constant *= units("C/mol")
    return I * t * M / (z * constant)


templates.extend(
    [
        NumericalTemplate(
            "chemistry_moles",
            "Some Basic Concepts of Chemistry",
            11,
            "easy",
            "A pure sample has mass {mass} and molar mass {M}. Find the amount in moles.",
            {"mass": Variable("g", 1, 100), "M": Variable("g/mol", 2, 200)},
            "mol",
            "n = mass / M",
            lambda mass, M: mass / M,
            lambda y, mass, M: y * M == mass,
            {
                "inverted_formula": ("Inverted the mass ratio", lambda mass, M: M / mass),
                "wrong_power_of_ten": ("Shifted the decimal", lambda mass, M: 10 * mass / M),
                "diatomic_error": ("Doubled the molar mass", lambda mass, M: mass / (2 * M)),
            },
        ),
        NumericalTemplate(
            "chemistry_particles",
            "Some Basic Concepts of Chemistry",
            11,
            "easy",
            "How many molecules are in {n} of a molecular gas? Use Avogadro constant 6.022 × 10^23 per mole.",
            {"n": pick("mol", 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2)},
            "molecules",
            "N = n × 6.022 × 10^23",
            lambda n: particles(n),
            lambda y, n: y / 10**23 == n * s.Rational(6022, 1000),
            {
                "wrong_power_of_ten": ("Used exponent 22", lambda n: particles(n) / 10),
                "counted_atoms": ("Counted two particles per molecule", lambda n: 2 * particles(n)),
                "incorrect_constant": ("Rounded the coefficient to six", lambda n: 6 * n * 10**23),
            },
        ),
        NumericalTemplate(
            "chemistry_molarity",
            "Solutions",
            12,
            "easy",
            "A solution contains {n} of solute. The final solution volume is {amount}. Find the molarity.",
            {
                "n": pick("mol", 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2),
                "amount": pick("L", 0.1, 0.2, 0.25, 0.5, 1, 2),
            },
            "mol/L",
            "M = n / amount",
            lambda n, amount: n / amount,
            lambda y, n, amount: y * amount == n,
            {
                "inverted_formula": ("Inverted the ratio", lambda n, amount: amount / n),
                "unit_conversion_error": (
                    "Used milli-units in denominator",
                    lambda n, amount: n / (1000 * amount),
                ),
                "wrong_formula": ("Multiplied by denominator", lambda n, amount: n * amount),
            },
        ),
        NumericalTemplate(
            "chemistry_molality",
            "Solutions",
            12,
            "easy",
            "A solution contains {n} of solute. The solvent mass is {amount}. Find the molality.",
            {
                "n": pick("mol", 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2),
                "amount": pick("kg", 0.1, 0.2, 0.25, 0.5, 1, 2),
            },
            "mol/kg",
            "m = n / amount",
            lambda n, amount: n / amount,
            lambda y, n, amount: y * amount == n,
            {
                "inverted_formula": ("Inverted the ratio", lambda n, amount: amount / n),
                "unit_conversion_error": (
                    "Used milli-units in denominator",
                    lambda n, amount: n / (1000 * amount),
                ),
                "wrong_formula": ("Multiplied by denominator", lambda n, amount: n * amount),
            },
        ),
        NumericalTemplate(
            "chemistry_mass_percentage",
            "Some Basic Concepts of Chemistry",
            11,
            "easy",
            "A solution of total mass {total} includes {solute} of solute. Find the solute mass percentage.",
            {"solute": Variable("g", 1, 40), "total": Variable("g", 100, 400)},
            "%",
            "w = 100 × solute / total",
            lambda solute, total: percent(solute, total),
            lambda y, solute, total: y * total == solute * 100,
            {
                "forgot_percent": ("Reported mass fraction", lambda solute, total: solute / total),
                "solvent_only": (
                    "Divided by solvent mass",
                    lambda solute, total: 100 * solute / (total - solute),
                ),
                "double_count": (
                    "Added solute twice",
                    lambda solute, total: 100 * solute / (total + solute),
                ),
            },
            lambda solute, total: solute < total,
        ),
        NumericalTemplate(
            "chemistry_dilution",
            "Solutions",
            12,
            "medium",
            "Dilute {initial} of a solution of concentration {M} to {final} without losing solute. Find final molarity.",
            {
                "M": pick("mol/L", 0.01, 0.05, 0.1, 0.2, 0.4, 0.5, 0.8),
                "initial": Variable("mL", 10, 100),
                "final": Variable("mL", 50, 500),
            },
            "mol/L",
            "result = M × initial / final",
            lambda M, initial, final: M * initial / final,
            lambda y, M, initial, final: y * final == initial * M,
            {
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
            lambda M, initial, final: initial < final,
        ),
        NumericalTemplate(
            "chemistry_ph",
            "Equilibrium",
            11,
            "medium",
            "A dilute strong monoprotic acid is fully dissociated at {H}. Neglect water ionisation and assume ideal behaviour. Find pH relative to 1 mol/L.",
            {"H": pick("mol/L", "0.01", "0.001", "0.0001", "0.00001")},
            "",
            "pH = -log10(H / 1)",
            lambda H: acidity(H),
            lambda y, H: 10 ** (-y) == H,
            {
                "incorrect_logarithm": ("Used natural logarithm", lambda H: -s.log(H)),
                "exponent_high": ("Overestimated dilution tenfold", lambda H: acidity(H) + 1),
                "exponent_low": ("Underestimated dilution tenfold", lambda H: acidity(H) - 1),
            },
        ),
        NumericalTemplate(
            "chemistry_equilibrium",
            "Equilibrium",
            11,
            "hard",
            "For A + B ⇌ C, equilibrium concentrations are A = {A}, B = {B}, C = {C}. Find the concentration quotient Kc using molar concentrations.",
            {
                "A": pick("mol/L", 0.01, 0.05, 0.1, 0.2, 0.4, 0.5, 0.8),
                "B": pick("mol/L", 0.01, 0.05, 0.1, 0.2, 0.4, 0.5, 0.8),
                "C": pick("mol/L", 0.01, 0.05, 0.1, 0.2, 0.4, 0.5, 0.8),
            },
            "L/mol",
            "Kc = C / (A × B)",
            lambda A, B, C: C / (A * B),
            lambda y, A, B, C: y * A * B == C,
            {
                "inverted_formula": ("Reversed reaction", lambda A, B, C: A * B / C),
                "added_reactants": ("Added concentrations", lambda A, B, C: C / (A + B)),
                "omitted_reactant": ("Left out B", lambda A, B, C: C / A),
            },
        ),
        NumericalTemplate(
            "chemistry_cell_potential",
            "Electrochemistry",
            12,
            "medium",
            "Standard reduction potentials are {cathode} at the cathode and {anode} at the anode. Find the standard galvanic cell emf.",
            {
                "cathode": pick("V", 0.34, 0.8, 0, -0.44),
                "anode": pick("V", -0.76, -0.44, -0.13, 0.34),
            },
            "V",
            "E = cathode - anode",
            lambda cathode, anode: cathode - anode,
            lambda y, cathode, anode: y + anode == cathode,
            {
                "sign_error": ("Reversed electrodes", lambda cathode, anode: anode - cathode),
                "added_potentials": (
                    "Added reduction potentials",
                    lambda cathode, anode: anode + cathode,
                ),
                "incorrect_electron_count": (
                    "Doubled an intensive potential",
                    lambda cathode, anode: 2 * (cathode - anode),
                ),
            },
            lambda cathode, anode: cathode > anode,
        ),
        NumericalTemplate(
            "chemistry_electrolysis",
            "Electrochemistry",
            12,
            "hard",
            "A constant current of {I} flows for {t}. The electron count per metal ion is {z} and metal molar mass is {M}. Find deposited mass at 100% efficiency using F = 96500 C/mol.",
            {
                "I": Variable("A", 1, 10),
                "t": Variable("s", 60, 3600),
                "M": pick("g/mol", 63.5, 108, 27),
                "z": pick("dimensionless", 1, 2, 3),
            },
            "g",
            "mass = I × t × M / (z × 96500)",
            lambda I, t, M, z: deposit(I, t, M, z),
            lambda y, I, t, M, z: y * z * 96500 / M == t * I,
            {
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
            lambda I, t, M, z: (2 * M, z) in {(127, 2), (216, 1), (54, 3)},
        ),
    ]
)
