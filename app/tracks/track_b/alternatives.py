"""Additional mistakes for inputs where the primary strategies coincide."""

from .registry import cosine, root


def alternatives(key: str, args: tuple):
    if key == "physics_work":
        force, d, theta = args
        scale = force * d
        yield (
            "sine_projection",
            "Used sine instead of cosine",
            scale * cosine(90 - theta),
        )
        yield "opposing_force", "Assumed the force directly opposes motion", -scale
        yield (
            "half_product",
            "Used half the unprojected force-distance product",
            scale / 2,
        )
        yield "perpendicular", "Assumed perpendicular motion", 0
    elif key == "physics_kinetic_energy":
        mass, v = args
        yield "unit_speed", "Assumed unit speed", mass / 2
        yield "mass_only", "Reported the mass as energy", mass
        yield "weight", "Reported weight using g = 10", 10 * mass
    elif key == "physics_ohms_law":
        _current, r = args
        yield "resistance_only", "Reported resistance as voltage", r
        yield "conductance", "Reported reciprocal resistance", 1 / r
        yield "two_resistors", "Used two equal resistors in series at 1 A", 2 * r
        yield "parallel_pair", "Used two equal resistors in parallel at 1 A", r / 2
    elif key in {"physics_final_velocity", "physics_displacement"}:
        u, a, t = args
        if a == 0:
            gravity_term = 10 * t if key == "physics_final_velocity" else 5 * t**2
            yield (
                "assumed_free_fall",
                "Used free fall from rest with g = 10 instead of zero acceleration",
                gravity_term,
            )
        yield "initial_only", "Reported the initial velocity", u
        yield "acceleration_only", "Reported acceleration alone", a
        yield "duration_only", "Reported the elapsed time", t
        yield "reversed_initial", "Reported the reversed initial velocity", -u
        yield "opposite_acceleration", "Reported the negative of the acceleration", -a
        yield "time_squared", "Reported the square of the time", t * t
        yield "halved_time", "Reported half the time", t / 2
        yield "half_initial", "Halved the initial velocity", u / 2
        yield "half_acceleration", "Halved the acceleration", a / 2
    elif key == "physics_average_velocity":
        u, v = args
        yield "initial_only", "Used only the initial velocity", u
        yield "change", "Reported the velocity change", v - u
        yield "speed_mean", "Averaged speed magnitudes", (abs(u) + abs(v)) / 2
    elif key == "physics_velocity_displacement":
        u, a, d = args
        yield (
            "reversed_acceleration",
            "Reversed acceleration before taking the root",
            root(u * u - 2 * a * d),
        )
        yield "initial_only", "Used the initial speed", u
        yield "extra_two", "Doubled the acceleration term", root(u * u + 4 * a * d)
        yield (
            "sum_magnitudes",
            "Added speed magnitudes outside the radical",
            u + root(abs(2 * a * d)),
        )
    elif key in {"physics_parallel_resistance", "physics_series_resistance"}:
        r1, r2 = args
        yield (
            "extra_resistor",
            "Counted a third resistor equal to the first in series",
            2 * r1 + r2,
        )
        yield "difference", "Subtracted instead of combining resistances", abs(r1 - r2)
    elif key in {"chemistry_molarity", "chemistry_molality"}:
        n, amount = args
        yield "doubled_solute", "Counted the solute twice", 2 * n / amount
        yield "halved_solute", "Used half the amount of solute", n / (2 * amount)
    elif key == "chemistry_cell_potential":
        cathode, anode = args
        yield "cathode_only", "Used only the cathode potential", cathode
        yield "half_emf", "Divided the emf by two electrons", (cathode - anode) / 2
