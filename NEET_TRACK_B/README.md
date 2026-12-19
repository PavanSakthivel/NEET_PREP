# NEET Track B

A standalone, CPU-only generator and structured solver for 15 Physics and 10 Physical Chemistry question types. All arithmetic runs locally. A seed replays a question on the same code revision and locked environment. No model, retrieval, network service, GPU, database or container participates in solving.

## Windows quick start

Install Python 3.11 or newer and uv. In PowerShell, enter the folder containing this README. The initial sync needs access to packages or a populated uv cache.

```powershell
uv sync --locked
uv run python scripts/generate_numerical.py --list
uv run python scripts/generate_numerical.py --template physics_kinetic_energy
uv run python scripts/generate_numerical.py --template physics_ohms_law --seed 42 --show-solution
uv run python scripts/generate_numerical.py --subject physics --count 10
uv run python scripts/generate_numerical.py --subject chemistry --count 10
uv run python scripts/generate_numerical.py --subject physics --count 5 --json
uv run python scripts/generate_numerical.py --subject physics --count 5 --show-solution
```

Use a UTF-8 terminal. JSON is an array. Keep `--show-solution` for teachers or post-submission review. For subject mode add `--difficulty easy`, `medium` or `hard`. Template batches increment a supplied seed. Subject batches draw templates with replacement.

## Python

Run `uv run python` here to prevent import collisions with the parent app.

```python
from app.tracks import computation as b

q = b.generate_question("physics_kinetic_energy", seed=42)
assert b.validate_question(q)
print(q.student())
result = b.solve_template(
    "physics_kinetic_energy", {"mass": {"value": 5000, "unit": "g"}, "velocity": 4}
)
print(result.answer, result.formula_latex)
batch = b.generate_questions("chemistry", 5, seed=9)
print(b.get_template("chemistry_ph").inputs)
```

Bare numbers use the [catalog](docs/FORMULA_CATALOG.md) units. Use decimal strings for exact decimal input. The engine supports only the documented domains. A question's full JSON via `q.model_dump_json(by_alias=True)` contains private grading data.

## Verification

```powershell
uv run pytest -v
uv run ruff check .
uv run ruff format --check .
uv run python scripts/evaluate_templates.py --samples 1000
```

The evaluation separates seeded samples from unique given tuples and question stems. It records label frequencies, candidate collisions, retries and endpoint hits. A separate reachability audit probes every declared choice and integer against other fields? endpoints or choices. The last command replaces [the evaluation report](docs/TEST_REPORT.md). Preserve the supplied report before a smaller trial. See [architecture](docs/ARCHITECTURE.md), [authoring](docs/TEMPLATE_GUIDE.md) and [integration](docs/INTEGRATION.md).

## Layout

- `app/tracks/base.py` contains Pydantic v2 records, Pint conversions and template types.
- `app/tracks/registry.py` groups trusted SymPy formulas, checks and misconception strategies.
- `app/tracks/alternatives.py` supplies additional misconceptions when primary options coincide.
- `app/tracks/computation.py` handles generation, structured solving, formatting and validation.
- `scripts/` holds the CLI, catalog builder and audit. `tests/` holds fast pytest and Hypothesis tests.
- `pyproject.toml` and `uv.lock` specify runtime and development dependencies including Ruff.
