# NEET Study Prototype

Applied AI & Systems prototype for NEET UG preparation featuring:
- **Three-Track Engine:** Track A (Recall — NCERT Hybrid RAG), Track B (Computation — `sympy` + `pint` parametric templates), Track C (Concept — NCERT RAG + curated named-reaction table).
- **Hybrid Search:** PostgreSQL + `pgvector` + `tsvector` inside Docker Compose.
- **PYQ-Only Mock Exams:** Enforced at the database level (`mock_questions.question_id` -> `pyqs.question_id`).

## Project Structure

```
neet-study-prototype/
├── app/
│   ├── main.py              # FastAPI entrypoint
│   ├── config.py            # Settings loaded from .env
│   ├── routes/              # Web & API routes
│   ├── services/            # Retrieval, PYQ, Mock, Mistake, FSRS services
│   ├── tracks/              # Track A (Recall), Track B (Computation), Track C (Concept)
│   └── templates/           # Jinja2 + HTMX + Alpine.js + Tailwind + KaTeX
├── db/
│   └── init.sql             # Postgres + pgvector schema
├── data/
│   ├── ncert/               # manifest.json & NCERT metadata
│   ├── pyqs/                # Parsed PYQ JSON/media
│   └── media/               # Extracted stem & option images
├── scripts/                 # PDF inspection & ingestion pipelines
├── tests/                   # Automated template, mock-scoring & retrieval tests
├── docker-compose.yml
└── pyproject.toml
```

## Quick Start

1. Copy `.env.example` to `.env` and verify `DOCS_ROOT=D:/NEET_CHATBOT_DOCS`.
2. Start PostgreSQL (`pgvector`):
   ```bash
   docker compose up -d db
   ```
3. Run the FastAPI app:
   ```bash
   uvicorn app.main:app --reload
   ```


## Track B numerical practice

Run `uv run python scripts/generate_numerical.py --list` from the repository root to browse 25 Physics and Physical Chemistry templates. See the [Track B guide](docs/track_b/README.md) for generation, solving and evaluation.

Run tests for both tracks with `uv run --locked --extra dev pytest`.

`app.answer.answer` tries Track B's solver before anything else, so single-step calculations are answered in code with steps. Calculations it cannot solve are refused with the reason, never sent to the language model.

## Track C concept questions

Physics conceptual and organic named-reaction / reagent recall. Answer any question through the router with `app.answer.answer(conn, question, options=..., subject=...)`. See the [Track C guide](docs/track_c/README.md) for the reaction table, the statement handler, question generation with a free-tier verifier, and evaluation.
