#!/usr/bin/env python
"""Score the search against the gold set (data/eval/gold.csv).

For every kept question it runs the real hybrid search and checks where the
correct passage lands. A result counts as correct ("strict") when it is in the
same chapter and either in the same section or within +/-1 page of the gold page (chunks can straddle a page
break). "Chapter" is the looser check: right chapter, any page.

Numbers reported:
    hit@1   correct passage is the top result
    hit@k   correct passage is somewhere in the top k (default 5)
    MRR     average of 1/rank of the correct passage (1.0 = always first)

Usage (from the project root):
    uv run python scripts/eval_retrieval.py
    uv run python scripts/eval_retrieval.py -k 5 --show-misses
    uv run python scripts/eval_retrieval.py --use-subject     # pass the subject filter, as the app may

Every run is saved to data/eval/last_run.jsonl, so you can compare before/after a change.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psycopg

from app.config import settings
from app.services.retrieval import POOL_MULTIPLIER, boost_subject, hybrid_search

GOLD = ROOT / "data" / "eval" / "gold.csv"
LAST_RUN = ROOT / "data" / "eval" / "last_run.jsonl"
PAGE_TOLERANCE = 1


def load_gold(path: Path, split: str | None = None) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    kept = [r for r in rows if (r.get("keep") or "y").strip().lower() not in {"n", "no", "0", "false"}]
    dropped = len(rows) - len(kept)
    if split:
        kept = [r for r in kept if (r.get("split") or "").strip().lower() == split]
        print(f"Gold set ({split} split): {len(kept)} kept questions ({dropped} total marked n)")
    else:
        print(f"Gold set: {len(kept)} kept questions ({dropped} marked n)")
    return kept


def _also_ok(gold: dict) -> list[tuple[str, int | None]]:
    """Extra correct locations from the optional also_ok column:
    "lech203:231;kech203" -> [("lech203", 231), ("kech203", None)]."""
    out = []
    for part in (gold.get("also_ok") or "").replace(",", ";").split(";"):
        part = part.strip()
        if not part:
            continue
        code, _, pg = part.partition(":")
        out.append((code.strip().lower(), int(float(pg)) if pg.strip() else None))
    return out


def first_rank(results: list[dict], gold: dict, strict: bool) -> int | None:
    """1-based rank of the first correct result, or None. The main location
    (chapter_code/page/section) or any location in also_ok counts."""
    alts = _also_ok(gold)
    if alts:
        for i, r in enumerate(results, start=1):
            for code, pg in alts:
                if r["chapter_code"].lower() == code and (
                    not strict or pg is None or abs((r["page_number"] or 0) - pg) <= PAGE_TOLERANCE
                ):
                    main = _first_rank_main(results[: i - 1], gold, strict)
                    return main if main is not None else i
    return _first_rank_main(results, gold, strict)


def _first_rank_main(results: list[dict], gold: dict, strict: bool) -> int | None:
    """1-based rank of the first result matching the main gold location, or None."""
    page = int(float(gold["page"])) if gold.get("page") not in (None, "") else None
    section = (gold.get("section") or "").strip().lower()
    for i, r in enumerate(results, start=1):
        if r["chapter_code"].lower() != (gold.get("chapter_code") or "").strip().lower():
            continue
        if not strict or page is None:
            return i
        # Strict: same section (a long section spans several pages), or close in page.
        res_section = (r.get("section_title") or "").strip().lower()
        if section and res_section == section:
            return i
        if abs((r["page_number"] or 0) - page) <= PAGE_TOLERANCE:
            return i
    return None


def summarise(label: str, ranks: list[int | None], k: int) -> str:
    n = len(ranks)
    if n == 0:
        return f"{label:<14} (no questions)"
    h1 = sum(1 for r in ranks if r == 1) / n
    hk = sum(1 for r in ranks if r is not None) / n
    mrr = sum(1 / r for r in ranks if r) / n
    return f"{label:<14} n={n:<4} hit@1={h1:6.1%}  hit@{k}={hk:6.1%}  MRR={mrr:.3f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", type=Path, default=GOLD)
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--split", choices=["dev", "test", "real"], help="evaluate only dev or held-out test split")
    subj_group = ap.add_mutually_exclusive_group()
    subj_group.add_argument("--use-subject", action="store_true", help="hard-filter the search by the question's subject")
    subj_group.add_argument("--soft-subject", action="store_true", help="soft-boost the question's subject (matches Track A recall.py)")
    ap.add_argument("--show-misses", action="store_true", help="list questions where the strict hit@k failed")
    args = ap.parse_args()

    if not args.gold.exists():
        sys.exit(f"{args.gold} not found. Run scripts/make_gold.py first.")
    gold = load_gold(args.gold, split=args.split)
    if not gold:
        sys.exit("No kept questions match those filters in the gold set.")

    strict_all: list[int | None] = []
    chapter_all: list[int | None] = []
    by_subject: dict[str, list[int | None]] = defaultdict(list)
    by_split: dict[str, list[int | None]] = defaultdict(list)
    misses: list[tuple[dict, list[dict]]] = []
    LAST_RUN.parent.mkdir(parents=True, exist_ok=True)

    with psycopg.connect(settings.database_url) as conn, LAST_RUN.open("w", encoding="utf-8") as out:
        for n, g in enumerate(gold, start=1):
            if args.soft_subject:
                pool_k = args.k * POOL_MULTIPLIER
                results = boost_subject(
                    hybrid_search(conn, g["question"], subject=None, k=pool_k),
                    g["subject"],
                    args.k,
                )
            else:
                results = hybrid_search(
                    conn, g["question"], subject=g["subject"] if args.use_subject else None, k=args.k
                )
            s, c = first_rank(results, g, True), first_rank(results, g, False)
            strict_all.append(s)
            chapter_all.append(c)
            by_subject[g["subject"]].append(s)
            split_name = (g.get("split") or "").strip().lower()
            if split_name:
                by_split[split_name].append(s)
            if s is None:
                misses.append((g, results))
            out.write(json.dumps({
                "id": g["id"], "split": split_name or None, "question": g["question"],
                "strict_rank": s, "chapter_rank": c,
                "top": [[r["chapter_code"], r["page_number"], r["section_title"]] for r in results],
            }, ensure_ascii=False) + "\n")
            if n % 25 == 0:
                print(f"  ...{n}/{len(gold)}")

    subj_mode = "soft" if args.soft_subject else ("hard" if args.use_subject else "none")
    print(f"\nEmbedding model: {settings.embedding_model}   k={args.k}   subject mode: {subj_mode}\n")
    print(summarise("STRICT (page)", strict_all, args.k))
    print(summarise("CHAPTER only", chapter_all, args.k))
    if len(by_split) > 1:
        print("\nStrict, by split:")
        for sp in sorted(by_split):
            print("  " + summarise(sp, by_split[sp], args.k))
    print("\nStrict, by subject:")
    for subj in sorted(by_subject):
        print("  " + summarise(subj, by_subject[subj], args.k))

    if args.show_misses and misses:
        print(f"\n--- {len(misses)} misses (correct passage not in top {args.k}) ---")
        for g, results in misses:
            print(f"\nQ: {g['question']}")
            print(f"   expected: {g['chapter_code']} p.{g['page']}  ({g['section']})")
            for i, r in enumerate(results[:3], start=1):
                print(f"   got #{i}: {r['chapter_code']} p.{r['page_number']}  {r['section_title']}")
    print(f"\nPer-question results saved to {LAST_RUN}")


if __name__ == "__main__":
    main()
