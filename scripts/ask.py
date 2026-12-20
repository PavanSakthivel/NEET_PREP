#!/usr/bin/env python
"""Ask a NEET question and get an NCERT-cited answer (routed to Track A, B or C).

Usage (from the project root; DB and Ollama must be running):
    uv run python scripts/ask.py "What is binomial nomenclature?"
    uv run python scripts/ask.py "Double fertilisation is exhibited by (A) algae (B) fungi (C) angiosperms (D) gymnosperms" --subject biology
    uv run python scripts/ask.py "Why does water act as a good coolant?" --mode crunch --show-passages
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psycopg

from app.config import settings
from app.services.embeddings import EmbeddingError
from app.services.llm import LLMError, OllamaClient
from app.answer import answer


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("question", help="Open-ended question or MCQ (with or without (A)-(D) options)")
    ap.add_argument("--subject", choices=["biology", "chemistry", "physics"],
                    help="soft boost for this subject (never a hard filter: NCERT often answers in another subject's book)")
    ap.add_argument("--mode", choices=["simple", "crunch"], default="simple")
    ap.add_argument("-k", type=int, default=5, help="number of NCERT passages to retrieve")
    ap.add_argument("--model", help="override Ollama model name (defaults to LOCAL_LLM_MODEL)")
    ap.add_argument("--temperature", type=float, default=0.1, help="LLM sampling temperature (default 0.1)")
    ap.add_argument("--seed", type=int, default=None, help="optional Ollama random seed for reproducible output")
    ap.add_argument("--show-passages", action="store_true", help="print retrieved NCERT passages")
    ap.add_argument("--json", action="store_true", dest="as_json", help="print raw JSON output")
    ap.add_argument("--reasoning", action="store_true",
                    help="have the model check each statement/option before choosing (slower; off by default)")
    args = ap.parse_args()

    client = OllamaClient(model=args.model) if args.model else OllamaClient()
    t0 = time.perf_counter()
    try:
        with psycopg.connect(settings.database_url) as conn:
            result = answer(
                conn,
                args.question,
                subject=args.subject,
                mode=args.mode,
                k=args.k,
                llm=client,
                reasoning=args.reasoning,
                temperature=args.temperature,
                seed=args.seed,
            )
    except (EmbeddingError, LLMError) as exc:
        sys.exit(f"Error: {exc}")
    elapsed = time.perf_counter() - t0

    if args.as_json:
        print(json.dumps(result.model_dump(exclude={"retrieved_passages"}), indent=2, ensure_ascii=False))
        return

    print(
        f"Track: {result.track}  |  Label: {result.label}  |  Model: {result.model}  |  "
        f"Mode: {result.mode}  |  Covered: {result.covered}  |  {elapsed:.1f}s"
    )
    if result.selected_option:
        print(f"\nOption: ({result.selected_option})")
    print(f"\n{result.answer}")

    if result.reasoning:
        print(f"\nReasoning: {result.reasoning}")

    unique_cites = result.unique_citations()
    if unique_cites:
        print("\nCitations:")
        for c in unique_cites:
            print(f"  [{c.passage_num}] {c.format_short()}")
    elif result.covered and result.track != "B":
        print("\nCitations: (none returned)")

    if result.warning:
        print(f"\nWarning: {result.warning}")

    if args.show_passages and result.retrieved_passages:
        print(f"\n--- Retrieved passages (query: {result.search_query!r}) ---")
        for i, r in enumerate(result.retrieved_passages, start=1):
            # Track C table rows have no retrieval score.
            score = f"score={float(r['score']):.4f}" if r.get("score") is not None else "table row"
            print(
                f"\n[{i}] {score}  NCERT {r['subject'].title()} Class {r['class_level']}, "
                f"{r['chapter_title']} > {r['section_title']}, p. {r['page_number']}"
            )
            snippet = r["content"][:280].replace("\n", " ")
            print("    " + snippet + ("..." if len(r["content"]) > 280 else ""))


if __name__ == "__main__":
    main()
