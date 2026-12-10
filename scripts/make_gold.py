#!/usr/bin/env python
"""Draft a gold set of test questions from the chunks already in the database.

For each chapter it picks a few chunks (spread over different sections), asks the
local LLM to write ONE exam-style question that the chunk answers, and records
the chunk's chapter and page as the answer location.

The LLM only drafts. You review the CSV (open it in Excel) and set `keep` to n
for questions that are vague, wrong, or need a figure. Edit the question text
freely. Then scripts/eval_retrieval.py scores the search against the file.

Usage (from the project root; Ollama and the DB must be running):
    uv run python scripts/make_gold.py                      # ~3 questions per chapter
    uv run python scripts/make_gold.py --per-chapter 5
    uv run python scripts/make_gold.py --subject physics --limit 10   # quick trial

Re-running continues where it stopped: chunks that already have a row are skipped.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx
import psycopg
from psycopg.rows import dict_row

from app.config import settings

OUT = ROOT / "data" / "eval" / "gold.csv"
FIELDS = ["id", "keep", "split", "subject", "chapter_code", "page", "section", "question", "passage_preview"]

MIN_WORDS = 100  # skip very short chunks: too little to ask a good question about

SYSTEM = (
    "You write exam questions for NEET UG (Indian medical entrance) preparation. "
    "You are given one passage from an NCERT textbook. Write exactly ONE question that "
    "this passage answers. Rules: the question must make sense on its own, without the "
    "passage in front of the reader; never say 'the passage', 'the text' or 'the given'; "
    "do not copy a sentence from the passage word for word; do not ask about figures, "
    "tables or exercises; ask about a concept, definition, reason, process or property "
    "that a student would actually look up. Keep it SHORT (under 20 words) and about ONE "
    "concept, the way a student would type it into a search box, e.g. 'What is binomial "
    "nomenclature?' or 'Why does the cell membrane act as a selectively permeable barrier?'. "
    "Never combine two questions with 'and' or 'and how'. Never use words like 'described', "
    "'mentioned', 'above', 'following' or 'implicit'. Reply as JSON: {\"question\": \"...\"}"
)

BAD_PHRASES = re.compile(
    r"\b(passage|the text|given text|according to the (text|passage)|figure|fig\.|table"
    r"|described|mentioned|above|following|implicit)\b",
    re.I,
)
MAX_QUESTION_WORDS = 28


def pick_chunks(conn, per_chapter: int, subject: str | None, rng: random.Random) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT chapter_code, subject, section_title, page_number, chunk_index, content
            FROM ncert_chunks
            WHERE (%(s)s::text IS NULL OR subject = %(s)s)
            ORDER BY chapter_code, chunk_index
            """,
            {"s": subject},
        )
        rows = cur.fetchall()

    by_chapter: dict[str, list[dict]] = {}
    for r in rows:
        if len(r["content"].split()) >= MIN_WORDS:
            by_chapter.setdefault(r["chapter_code"], []).append(r)

    picked: list[dict] = []
    for code in sorted(by_chapter):
        pool = by_chapter[code][:]
        rng.shuffle(pool)
        chosen, seen_sections = [], set()
        # first pass: one chunk per distinct section, so questions cover the chapter
        for r in pool:
            if len(chosen) == per_chapter:
                break
            if r["section_title"] not in seen_sections:
                chosen.append(r)
                seen_sections.add(r["section_title"])
        # second pass: top up if the chapter has fewer sections than requested
        for r in pool:
            if len(chosen) == per_chapter:
                break
            if r not in chosen:
                chosen.append(r)
        picked.extend(sorted(chosen, key=lambda r: r["chunk_index"]))
    return picked


def ask_llm(passage: str) -> str | None:
    url = f"{settings.local_llm_base_url.rstrip('/')}/api/chat"
    body = {
        "model": settings.local_llm_model,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.3},
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Passage:\n{passage}"},
        ],
    }
    try:
        resp = httpx.post(url, json=body, timeout=300.0)
        resp.raise_for_status()
        q = json.loads(resp.json()["message"]["content"]).get("question", "").strip()
    except (httpx.HTTPError, json.JSONDecodeError, KeyError, AttributeError) as exc:
        print(f"    ! LLM call failed: {exc}")
        return None
    if not (25 <= len(q) <= 300) or not q.endswith("?") or BAD_PHRASES.search(q):
        return None
    if len(q.split()) > MAX_QUESTION_WORDS or re.search(r",? and (how|why|what|which)\b", q, re.I):
        return None  # too long, or two questions stuck together
    return q


def assign_splits(path: Path, test_fraction: float, seed: int) -> None:
    """Stratify an existing gold CSV into dev/test splits per subject without regenerating questions."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fieldnames = list(reader.fieldnames or FIELDS)
    if "split" not in fieldnames:
        idx = fieldnames.index("keep") + 1 if "keep" in fieldnames else 0
        fieldnames.insert(idx, "split")
    by_subj: dict[str, list[dict]] = {}
    for r in rows:
        if (r.get("keep") or "y").strip().lower() not in {"n", "no", "0", "false"}:
            by_subj.setdefault(r["subject"], []).append(r)
        else:
            r["split"] = ""
    rng = random.Random(seed)
    counts = {"dev": 0, "test": 0}
    for subj in sorted(by_subj):
        group = by_subj[subj][:]
        rng.shuffle(group)
        n_test = max(1, round(len(group) * test_fraction))
        for i, r in enumerate(group):
            sp = "test" if i < n_test else "dev"
            r["split"] = sp
            counts[sp] += 1
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    print(f"Assigned stratified splits in {path}: dev={counts['dev']}, test={counts['test']}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-chapter", type=int, default=3)
    ap.add_argument("--subject", choices=["biology", "chemistry", "physics"])
    ap.add_argument("--limit", type=int, help="stop after this many NEW questions (for a quick trial)")
    ap.add_argument("--seed", type=int, default=7, help="same seed = same chunks picked every run")
    ap.add_argument("--test-fraction", type=float, default=0.25, help="held-out test fraction for split column")
    ap.add_argument("--assign-splits", action="store_true", help="add/refresh dev/test splits on an existing CSV and exit")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    if args.assign_splits:
        if not args.out.exists():
            sys.exit(f"{args.out} not found.")
        assign_splits(args.out, args.test_fraction, args.seed)
        return

    args.out.parent.mkdir(parents=True, exist_ok=True)
    done: set[str] = set()
    existing_fields: list[str] | None = None
    if args.out.exists():
        with args.out.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            existing_fields = list(reader.fieldnames or FIELDS)
            done = {row["id"] for row in reader}

    with psycopg.connect(settings.database_url) as conn:
        chunks = pick_chunks(conn, args.per_chapter, args.subject, random.Random(args.seed))
    todo = [c for c in chunks if f"{c['chapter_code']}-{c['chunk_index']}" not in done]
    if args.limit:
        todo = todo[: args.limit]
    print(f"{len(chunks)} chunks picked, {len(done)} already done, {len(todo)} to write")

    new_file = not args.out.exists()
    fieldnames = FIELDS if new_file else (existing_fields or FIELDS)
    split_rng = random.Random(args.seed + 101)
    made = skipped = 0
    with args.out.open("a" if not new_file else "w", encoding="utf-8-sig" if new_file else "utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        if new_file:
            w.writeheader()
        for n, c in enumerate(todo, start=1):
            q = ask_llm(c["content"]) or ask_llm(c["content"])  # one retry
            gid = f"{c['chapter_code']}-{c['chunk_index']}"
            if not q:
                skipped += 1
                print(f"[{n}/{len(todo)}] {gid}: no usable question, skipped")
                continue
            split_val = "test" if split_rng.random() < args.test_fraction else "dev"
            w.writerow({
                "id": gid, "keep": "y", "split": split_val, "subject": c["subject"],
                "chapter_code": c["chapter_code"], "page": c["page_number"],
                "section": c["section_title"], "question": q,
                "passage_preview": c["content"][:200].replace("\n", " "),
            })
            f.flush()
            made += 1
            print(f"[{n}/{len(todo)}] {gid}: {q}")

    print(f"\nWrote {made} questions to {args.out} ({skipped} skipped).")
    print("Next: open it in Excel, set keep=n on weak questions, then run scripts/eval_retrieval.py")


if __name__ == "__main__":
    main()
