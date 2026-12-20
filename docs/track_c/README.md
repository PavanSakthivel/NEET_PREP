# Track C: concept questions

Track C answers and generates **physics conceptual** and **organic named-reaction / reagent recall**
questions (plan, Section 5). Its safeguards are a curated, NCERT-anchored reaction table, code
(not the LLM) choosing options wherever possible, and no "predict the product" generation.

## How a question is answered

`app/answer.py` is the single entry point. `app/router.py` picks the track:

| Rule (in order) | Track |
|---|---|
| Calculation question (`is_numerical_question`) | B (solved in code, or refused; `app/answer.py`) |
| Names a reaction/test/reagent in the table, or a formula cue such as `CrO2Cl2`, `Zn-Hg` (not for biology/physics) | C |
| Subject is physics | C |
| Anything else | A |

The subject comes from the caller (chapter picked in the UI, PYQ paper section). It is never guessed.

Inside Track C (`app/tracks/concept.py`):

1. **Table lookup, no LLM.** "Name the reaction" (the stem's reagents point to exactly one option)
   and "which reagent" (the stem names one reaction, exactly one option has its reagent). Skipped for
   negated questions ("NOT", "incorrect") and when a cue fits more than one option.
2. **Statement questions** (`app/tracks/statements.py`): Statement I/II, Assertion–Reason, labelled
   statements with "A, C and D only", "how many are correct", and "which statement is incorrect".
   The LLM gives one verdict per statement, each tied to a passage; **code** picks the option. If a
   statement is not decided by a passage, or no single option fits, it refuses. If it cannot judge
   any statement at all, step 3 answers instead.
3. **Cited answer** through Track A's layer, with the matching table rows shown as the first passages.
   Physics questions (and, in Track A, genetic crosses and "what would happen if" questions) are
   **worked through first**: the model copies the deciding NCERT sentence, reasons in a few lines and
   picks an option. Code checks the sentence really is in a retrieved passage; if not, the normal
   cited answer runs. Real textbook sentences can still be off the point, so this is not proof.

Every result carries `track` and `label`:

| label | meaning |
|---|---|
| `table_verified` / `table_unreviewed` | answered in code from a table row (reviewed or not yet) |
| `ai_assisted` | LLM answer grounded in cited NCERT passages |
| `ai_unverified` | asks for the product of a specific compound: answered through RAG, shown with a warning |

## The reaction table

`data/track_c/reactions.yaml`: 62 rows (named reactions, tests, reagents, rules) from Class 11
organic chemistry and hydrocarbons and Class 12 organic chapters. Each row has an exact NCERT sentence
(`source.quote`). Pages and sections are filled by the checker, not by hand:

```bash
uv run python scripts/verify_reactions.py          # fails if a quote is missing or a page drifted
uv run python scripts/verify_reactions.py --fix    # write the pages/sections found in the PDFs
```

The checker parses the PDFs with the ingestion code, so its pages and section titles are identical to
the chunk citations in the database (including the parser's odd section names).

**Review step (needed before any table content counts as verified):** read each row against its cited
page and set `verified: true`. Until then table answers are labelled `table_unreviewed` and table
questions are `unverified`.

## Question bank

```bash
uv run python scripts/generate_trackc_questions.py table          # ~106 questions, keys from the table
uv run python scripts/generate_trackc_questions.py models         # list verifier models
uv run python scripts/generate_trackc_questions.py chunks --stratum organic --per-chapter 5
uv run python scripts/generate_trackc_questions.py chunks --stratum physics --per-chapter 3
```

- **Table questions**: name the reaction, which reagents, what is obtained. Wrong options come from
  the same category first (Clemmensen vs Wolff–Kishner); options that could also be right are never used.
- **Chunk questions**: the local model writes one MCQ per NCERT chunk and copies the supporting
  sentence; a second model on a free-tier API answers it blind. `verified` only if the answers agree,
  the verifier says exactly one option is correct, and both quotes are in the chunk.
- Set `VERIFIER_BASE_URL`, `VERIFIER_API_KEY` and `VERIFIER_MODEL` in `.env` (see `.env.example`;
  Groq and Gemini both work). Only NCERT text and generated questions are sent, never student data.
- The chunks command is resumable after a free-tier daily limit.

Audit a sample by hand (plan target: wrong-key rate below 5%):

```bash
uv run python scripts/audit_trackc_questions.py sample --n 60
# fill key_correct / single_best / ncert_aligned with y or n in data/track_c/audit/audit_sample.csv
uv run python scripts/audit_trackc_questions.py score
```

## Evaluation

`data/eval/trackc_gold.csv`: 51 real PYQs with official keys (11 organic, 40 physics conceptual), split
dev/test by a hash of the id. Rebuild with `scripts/make_trackc_gold.py`.

```bash
uv run python scripts/eval_trackc.py --route-only                                   # no DB/LLM
uv run python scripts/eval_trackc.py --show-wrong                                   # DB + Ollama
uv run python scripts/eval_trackc.py --gold data/eval/trackc_gold.csv --gold data/eval/pyq_gold.csv
uv run python scripts/eval_trackc.py --split test                                   # once, at the end
```

It runs **Track A alone** and the **routed engine** on the same questions and reports accuracy,
answered-only accuracy, wrong answers and abstentions per stratum, plus which questions changed.

## Tests

```bash
uv run --extra dev pytest tests/track_c -q
```

No database, Ollama or network needed (fake LLM, retriever and HTTP transport).

## Limits

- Structures, mechanisms and drawn reaction schemes are out of scope; questions that depend on them
  are refused or answered from text only.
- Physics conceptual questions use the same retrieval as Track A plus the statement handler; there
  is no physics table. They are worked through first, which is slower per question.
  Derivation-style questions remain a limit of small local models.
- Table lookups rarely fire on real PYQs (their wording is free-form). They mainly serve generated
  practice and simple student questions; PYQs go through the cited path with table rows first.
