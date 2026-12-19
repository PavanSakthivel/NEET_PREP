import pytest

from app.tracks.track_b.computation import (
    generate_question,
    solve_template,
    validate_question,
)


@pytest.mark.parametrize(
    "name,data,answer",
    [
        ("kinetic_energy", {"mass": 5, "velocity": 4}, "40 J"),
        ("final_velocity", {"u": 2, "a": -3, "t": 2}, "-4 m/s"),
        ("ohms_law", {"I": 3, "R": 4}, "12 V"),
        ("potential_energy", {"mass": 2, "h": 3, "g": 9.8}, "58.8 J"),
    ],
)
def test_core(name, data, answer):
    key = "physics_" + name
    assert solve_template(key, data).answer == answer
    for i in range(10):
        q = generate_question(key, i)
        assert validate_question(q) and q == generate_question(key, i)
    with pytest.raises(ValueError):
        solve_template(key, dict(data, extra=0))
    with pytest.raises(ValueError):
        solve_template(key, dict.fromkeys(data, -999))
