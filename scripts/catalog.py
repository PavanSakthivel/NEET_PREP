import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.tracks.track_b import computation as engine  # noqa: E402

conditions = {
    "velocity_displacement": "Nonnegative radicand. No stationary start with nonpositive acceleration.",
    "thin_lens": "Nonzero f and u + f.",
    "spherical_mirror": "Nonzero f and u − f.",
    "lens_power": "Nonzero focal length in cm.",
    "cell_potential": "Cathode potential exceeds anode potential.",
    "dilution": "Final volume exceeds initial volume.",
    "electrolysis": "Practice (M, z) pairs are (63.5, 2), (108, 1), (27, 3).",
    "mass_percentage": "Solute mass below total mass.",
}
lines = [
    "# Formula catalog",
    "",
    "All entries have unverified NCERT references. Section and page are unknown. Ranges include both endpoints. Lists give the allowed values. Braces mark input fields. All signed distances follow the Cartesian convention. Ranges describe sampling only. See ARCHITECTURE.md for solver domains. Generation also rejects option collisions.",
    "",
]
for key in engine.INDEX:
    t = engine.get_template(key)
    lines += [
        f"## {key}",
        "",
        f"Class {t.grade} · {t.chapter} · {t.difficulty}",
        "",
        t.wording.strip(),
        "",
        f"**{t.formula}** in {t.unit or 'dimensionless units'}",
        "",
    ]
    for name, v in t.inputs.items():
        domain = (
            ", ".join(map(str, v.choices)) if v.choices else f"{v.low:g} to {v.high:g}"
        )
        lines.append(f"- {name} ({v.unit}) — {domain}")
    lines += ["", conditions.get(key.split("_", 1)[1], ""), ""]
Path(__file__).resolve().parents[1].joinpath(
    "docs/track_b/FORMULA_CATALOG.md"
).write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
