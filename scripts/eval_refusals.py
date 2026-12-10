#!/usr/bin/env python
"""Check that Track A refuses questions NCERT does not answer.

Reads data/eval/negative.csv (off-topic, out-of-syllabus and out-of-syllabus MCQs) and
expects every answer to come back as not covered. False refusals on real questions are
measured separately: the "abstain" column of scripts/eval_answers.py.

Usage (from the project root; DB and Ollama must be running):
    uv run python scripts/eval_refusals.py
    uv run python scripts/eval_refusals.py --show-passages
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psycopg

from app.config import settings
from app.services.embeddings import EmbeddingError
from app.services.llm import LLMError, OllamaClient
from app.tracks.recall import AnswerResult, answer_question

NEGATIVE = ROOT / "data" / "eval" / "negative.csv"
LAST_RUN = ROOT / "data" / "eval" / "last_refusal_run.jsonl"


def classify_refusal(res: AnswerResult) -> str:
    """Distinguish a genuine refusal from an invalid-JSON error or an unwanted answer."""
    if not res.valid_json:
        return "error"
    return "refused" if not res.covered else "leaked"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", type=Path, default=NEGATIVE)
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--model", help="override Ollama model name")
    ap.add_argument("--temperature", type=float, default=0.0, help="LLM sampling temperature (default 0.0 for reproducibility)")
    ap.add_argument("--seed", type=int, default=42, help="Ollama random seed (default 42 for reproducibility)")
    ap.add_argument("--reasoning", action="store_true", help="add the reasoning step (A/B check)")
    ap.add_argument("--show-passages", action="store_true", help="print the top retrieved passage for each question")
    args = ap.parse_args()

    if not args.gold.exists():
        sys.exit(f"{args.gold} not found.")
    with args.gold.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        sys.exit(f"No questions found in {args.gold}.")

    client = OllamaClient(model=args.model) if args.model else OllamaClient()
    refused: Counter = Counter()
    errors: Counter = Counter()
    total: Counter = Counter()
    leaks: list[tuple[dict, AnswerResult]] = []
    bad_json: list[tuple[dict, AnswerResult]] = []
    LAST_RUN.parent.mkdir(parents=True, exist_ok=True)

    try:
        with psycopg.connect(settings.database_url) as conn, LAST_RUN.open("w", encoding="utf-8") as out:
            for i, row in enumerate(rows, start=1):
                t0 = time.perf_counter()
                res = answer_question(
                    conn,
                    row["question"],
                    k=args.k,
                    llm=client,
                    reasoning=args.reasoning,
                    temperature=args.temperature,
                    seed=args.seed,
                )
                dt = time.perf_counter() - t0
                verdict = classify_refusal(res)
                total[row["kind"]] += 1
                if verdict == "refused":
                    refused[row["kind"]] += 1
                elif verdict == "error":
                    errors[row["kind"]] += 1
                    bad_json.append((row, res))
                else:
                    leaks.append((row, res))
                out.write(
                    json.dumps(
                        {
                            "id": row["id"],
                            "kind": row["kind"],
                            "verdict": verdict,
                            "covered": res.covered,
                            "valid_json": res.valid_json,
                            "selected_option": res.selected_option,
                            "citations": [c.format_short() for c in res.unique_citations()],
                            "answer": res.answer,
                            "warning": res.warning,
                            "latency_s": round(dt, 2),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                out.flush()
                tag = {"refused": "REFUSED", "leaked": "ANSWERED", "error": "BAD_JSON"}[verdict]
                opt = f" ({res.selected_option})" if res.selected_option else ""
                print(f"[{i:>2}/{len(rows)}] {tag:<8}{opt:<4} {dt:4.1f}s  {row['id']}")
                if args.show_passages and res.retrieved_passages:
                    top = res.retrieved_passages[0]
                    print(f"      top passage: {top['chapter_code']} p.{top['page_number']} "
                          f"{top['content'][:120]!r}")
    except (EmbeddingError, LLMError) as exc:
        sys.exit(f"\nAborted: {exc}")

    n = sum(total.values())
    n_ref = sum(refused.values())
    n_err = sum(errors.values())
    print(
        f"\nModel: {client.model}  |  reasoning={args.reasoning}  |  "
        f"temp={args.temperature}  |  seed={args.seed}"
    )
    err_note = f"  ({n_err} invalid JSON)" if n_err else ""
    print(f"Refusal rate: {n_ref}/{n} ({n_ref / n:.0%}){err_note}")
    for kind in total:
        k_err = f"  err={errors[kind]}" if errors[kind] else ""
        print(f"  {kind:<22} {refused[kind]}/{total[kind]}{k_err}")
    if leaks:
        print(f"\n--- {len(leaks)} answered (should have refused) ---")
        for row, res in leaks:
            print(f"\n{row['id']}: {row['question']}")
            print(f"  Answer: {res.answer[:260]}")
            print("  Cited:  " + " ; ".join(c.format_short() for c in res.unique_citations()))
    if bad_json:
        print(f"\n--- {len(bad_json)} invalid JSON errors ---")
        for row, res in bad_json:
            print(f"\n{row['id']}: {res.warning}")
    print(f"\nPer-question results saved to {LAST_RUN}")


if __name__ == "__main__":
    main()
