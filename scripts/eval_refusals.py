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
from app.tracks.recall import answer_question

NEGATIVE = ROOT / "data" / "eval" / "negative.csv"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", type=Path, default=NEGATIVE)
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--model", help="override Ollama model name")
    ap.add_argument("--reasoning", action="store_true", help="add the reasoning step (A/B check)")
    ap.add_argument("--show-passages", action="store_true", help="print the top retrieved passage for each question")
    args = ap.parse_args()

    with args.gold.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    client = OllamaClient(model=args.model) if args.model else OllamaClient()
    refused: Counter = Counter()
    total: Counter = Counter()
    leaks: list[tuple[dict, object]] = []

    try:
        with psycopg.connect(settings.database_url) as conn:
            for i, row in enumerate(rows, start=1):
                t0 = time.perf_counter()
                res = answer_question(conn, row["question"], k=args.k, llm=client, reasoning=args.reasoning)
                dt = time.perf_counter() - t0
                total[row["kind"]] += 1
                if not res.covered:
                    refused[row["kind"]] += 1
                else:
                    leaks.append((row, res))
                tag = "REFUSED" if not res.covered else "ANSWERED"
                opt = f" ({res.selected_option})" if res.selected_option else ""
                print(f"[{i:>2}/{len(rows)}] {tag:<8}{opt:<4} {dt:4.1f}s  {row['id']}")
                if args.show_passages and res.retrieved_passages:
                    top = res.retrieved_passages[0]
                    print(f"      top passage: {top['chapter_code']} p.{top['page_number']} "
                          f"{top['content'][:120]!r}")
    except (EmbeddingError, LLMError) as exc:
        sys.exit(f"\nAborted: {exc}")

    n = sum(total.values())
    print(f"\nModel: {client.model}  |  reasoning={args.reasoning}")
    print(f"Refusal rate: {sum(refused.values())}/{n} ({sum(refused.values()) / n:.0%})")
    for kind in total:
        print(f"  {kind:<22} {refused[kind]}/{total[kind]}")
    if leaks:
        print(f"\n--- {len(leaks)} answered (should have refused) ---")
        for row, res in leaks:
            print(f"\n{row['id']}: {row['question']}")
            print(f"  Answer: {res.answer[:260]}")
            print("  Cited:  " + " ; ".join(c.format_short() for c in res.citations))


if __name__ == "__main__":
    main()
