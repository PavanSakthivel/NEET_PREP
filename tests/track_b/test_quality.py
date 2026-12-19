from itertools import product
from random import Random

import pytest

from app.tracks.track_b import computation as e


@pytest.mark.parametrize("key", e.list_templates())
def test_domain_witnesses(key):
    """Exercise every allowed discrete tuple and both ends of every interval."""
    t = e.get_template(key)
    domains = [v.choices or (v.low, v.high) for v in t.inputs.values()]
    remaining = {
        name: set(domain) for name, domain in zip(t.inputs, domains, strict=True)
    }
    for raw in product(*domains):
        givens = {
            k: e.GivenValue(value=x, unit=v.unit)
            for (k, v), x in zip(t.inputs.items(), raw, strict=True)
        }
        args = tuple(v.read(givens[k]) for k, v in t.inputs.items())
        if not t.condition(*args):
            continue
        q = e.assemble(t, givens, args, Random(0), e.GenerationStats())
        assert q is not None and e.validate_question(q), raw
        for k, g in givens.items():
            remaining[k].discard(g.value)
    assert not any(remaining.values()), remaining


@pytest.mark.parametrize(
    "key",
    [
        k
        for k in e.list_templates()
        if any(v.choices for v in e.get_template(k).inputs.values())
    ],
)
def test_seeded_choices(key):
    missing = {
        name: set(v.choices)
        for name, v in e.get_template(key).inputs.items()
        if v.choices
    }
    for seed in range(300):
        q = e.generate_question(key, seed)
        assert e.validate_question(q)
        for name, choices in missing.items():
            choices.discard(q.givens[name].value)
        if not any(missing.values()):
            return
    pytest.fail(str(missing))


@pytest.mark.parametrize(
    "field",
    [
        "track",
        "subject",
        "chapter",
        "difficulty",
        "template_id",
        "formula",
        "formula_latex",
        "question",
        "answer",
        "unit",
        "exact",
        "steps",
        "steps.0",
        "steps.1",
        "steps.2",
        "steps.3",
        "reference.subject",
        "reference.grade",
        "reference.chapter",
        "reference.page",
        "reference.section",
        "reference.formula",
        "reference.verified",
        "wrong.explanation",
        "wrong.unit",
        "wrong.value",
        "wrong.tag",
    ],
)
def test_corrupt_feedback(field):
    q = e.generate_question("physics_work", 2)
    group, _, name = field.partition(".")
    if group == "reference":
        update = {
            "ncert_reference": q.ncert_reference.model_copy(
                update={
                    name: {"grade": 12, "page": 1, "verified": True}.get(name, "bad")
                }
            )
        }
    elif group == "wrong":
        wrong = q.distractors.copy()
        label = next(iter(wrong))
        wrong[label] = wrong[label].model_copy(update={name: "bad"})
        update = {"distractors": wrong}
    elif group == "steps":
        steps = q.steps.copy()
        if name:
            steps[int(name)] = "0 = 1"
        else:
            steps.clear()
        update = {"steps": steps}
    else:
        update = {field: "bad"}
    assert not e.validate_question(q.model_copy(update=update))


def test_track():
    data = {"mass": 1, "velocity": 2}
    assert e.solve_template("physics_kinetic_energy", data).track == "B"
    solved = e.solve_supported("physics_kinetic_energy", data)
    assert solved["track"] == solved["result"]["track"] == "B"


def test_counters():
    stats = e.GenerationStats()
    for seed in range(40):
        q = e.generate_question("physics_work", seed, stats=stats)
        assert len(set(q.options.values())) == 4
    assert stats.collisions > 0 and stats.retries == 0
    for seed in range(40):
        e.generate_question("chemistry_electrolysis", seed, stats=stats)
    assert stats.retries == stats.invalid_inputs > 0


def test_stationary_displacement():
    stats = e.GenerationStats()
    q = e.generate_question("physics_displacement", 257, stats=stats)
    assert [q.givens[k].value for k in ("u", "a", "t")] == [0, 0, 1]
    assert e.validate_question(q) and q.answer == "0 m"
    assert stats.retries == 0 and stats.exhausted_pools == 0
    assert "assumed_free_fall" in {d.tag for d in q.distractors.values()}
