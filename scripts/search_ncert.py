#!/usr/bin/env python
"""Try hybrid retrieval (dense + keyword, merged with Reciprocal Rank Fusion).

Usage (from the project root):
    uv run python scripts/search_ncert.py "What is the function of ribosomes?"
    uv run python scripts/search_ncert.py "Hardy-Weinberg principle" --subject biology -k 5
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psycopg

from app.config import settings
from app.services.retrieval import hybrid_search


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--subject", choices=["biology", "chemistry", "physics"])
    ap.add_argument("-k", type=int, default=5)
    args = ap.parse_args()

    with psycopg.connect(settings.database_url) as conn:
        rows = hybrid_search(conn, args.question, subject=args.subject, k=args.k)

    if not rows:
        print("No results. Has ingestion run?")
        return
    for i, r in enumerate(rows, start=1):
        print(f"\n#{i}  score={r['score']:.4f}  NCERT {r['subject'].title()} Class {r['class_level']}, "
              f"{r['chapter_title']} > {r['section_title']}, p. {r['page_number']}")
        content = r["content"]
        print("   " + content[:300].replace("\n", " ") + ("..." if len(content) > 300 else ""))


if __name__ == "__main__":
    main()
