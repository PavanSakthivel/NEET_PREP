#!/usr/bin/env python
"""Evaluate Track A answer accuracy and citation alignment on real NEET PYQs.

Reads data/eval/pyq_gold.csv (by default rows where keep=y and answer_ok=y),
passes labeled (A)-(D) options to app/tracks/recall.py (which strips labels
only for hybrid_search), and scores:
  - overall accuracy & answered-only accuracy (separating wrong guesses from safe refusals)
  - valid structured JSON output rate
  - citation alignment against gold chapter/section/page/also_ok locations
  - median and p95 latency

Usage (from the project root; DB and Ollama must be running):
    uv run python scripts/eval_answers.py --show-wrong
    uv run python scripts/eval_answers.py --use-subject --show-wrong
    uv run python scripts/eval_answers.py --limit 5 --show-wrong    # quick trial
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psycopg

from app.config import settings
from app.services.embeddings import EmbeddingError
from app.services.llm import LLMError, OllamaClient
from app.tracks.recall import AnswerResult, answer_question
from scripts.eval_retrieval import first_rank

GOLD = ROOT / "data" / "eval" / "pyq_gold.csv"
LAST_RUN = ROOT / "data" / "eval" / "last_answer_run.jsonl"

_ANSWER_LETTER_RE = re.compile(r"^\s*\(?([A-Da-d])\)?")


def parse_answer_letter(answer_text: str) -> str | None:
    """Extract 'C' from '(C) angiosperms'."""
    m = _ANSWER_LETTER_RE.match(answer_text or "")
    return m.group(1).upper() if m else None


def extract_stem_and_options(row: dict) -> tuple[str, dict[str, str]]:
    """Recover the clean stem and {A, B, C, D} options dict from a pyq_gold.csv row."""
    options = {
        "A": (row.get("opt_a") or "").strip(),
        "B": (row.get("opt_b") or "").strip(),
        "C": (row.get("opt_c") or "").strip(),
        "D": (row.get("opt_d") or "").strip(),
    }
    raw_q = (row.get("question") or "").strip()
    if all(options.values()):
        suffix = " " + " / ".join(options[k] for k in ("A", "B", "C", "D"))
        if raw_q.endswith(suffix):
            return raw_q[: -len(suffix)].strip(), options
    return raw_q, options


def load_pyq_gold(path: Path, *, subject: str | None = None, include_broken: bool = False) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    kept = [r for r in rows if (r.get("keep") or "y").strip().lower() not in {"n", "no", "0", "false"}]
    if not include_broken:
        kept = [r for r in kept if (r.get("answer_ok") or "y").strip().lower() not in {"n", "no", "0", "false"}]
    if subject:
        kept = [r for r in kept if (r.get("subject") or "").strip().lower() == subject]
    print(f"PYQ answer eval set: {len(kept)} questions (from {len(rows)} rows in {path.name})")
    return kept


def grade_result(result: AnswerResult, row: dict) -> dict:
    """Grade one AnswerResult against its gold row."""
    expected = parse_answer_letter(row.get("answer", ""))
    if not result.valid_json:
        verdict = "error"
    elif not result.covered:
        verdict = "abstained"
    elif result.selected_option == expected:
        verdict = "correct"
    else:
        verdict = "wrong"

    cited_dicts = [c.model_dump() for c in result.citations]
    cite_rank = first_rank(cited_dicts, row, strict=True) if cited_dicts else None
    return {
        "id": row["id"],
        "subject": row["subject"],
        "expected": expected,
        "predicted": result.selected_option,
        "covered": result.covered,
        "verdict": verdict,
        "valid_json": result.valid_json,
        "cited_gold": cite_rank is not None,
        "citations": [c.format_short() for c in result.unique_citations()],
        "answer": result.answer,
        "reasoning": result.reasoning,
        "warning": result.warning,
    }


def summarise_group(label: str, records: list[dict]) -> str:
    n = len(records)
    if n == 0:
        return f"{label:<12} (no questions)"
    correct = sum(1 for r in records if r["verdict"] == "correct")
    wrong = sum(1 for r in records if r["verdict"] == "wrong")
    abstained = sum(1 for r in records if r["verdict"] == "abstained")
    errors = sum(1 for r in records if r["verdict"] == "error")
    answered = correct + wrong
    acc_all = correct / n
    acc_ans = (correct / answered) if answered else 0.0
    cite_ok = sum(1 for r in records if r["cited_gold"]) / n
    err_note = f"  err={errors:<2}" if errors else ""
    return (
        f"{label:<12} n={n:<3} acc={acc_all:6.1%} ({correct}/{n})  "
        f"answered_acc={acc_ans:6.1%} ({correct}/{answered})  "
        f"wrong={wrong:<2} abstain={abstained:<2}{err_note}  cite_gold={cite_ok:6.1%}"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", type=Path, default=GOLD)
    ap.add_argument("--subject", choices=["biology", "chemistry", "physics"])
    ap.add_argument("--use-subject", action="store_true", help="soft-boost the paper's subject (not a hard filter)")
    ap.add_argument("--mode", choices=["simple", "crunch"], default="simple")
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--model", help="override Ollama model name")
    ap.add_argument("--temperature", type=float, default=0.0, help="LLM sampling temperature (default 0.0 for reproducibility)")
    ap.add_argument("--seed", type=int, default=42, help="Ollama random seed (default 42 for reproducibility)")
    ap.add_argument("--limit", type=int, help="evaluate only the first N questions")
    ap.add_argument("--include-broken", action="store_true", help="include rows marked answer_ok=n")
    ap.add_argument("--show-wrong", action="store_true", help="print details of wrong and abstained questions")
    ap.add_argument("--reasoning", action="store_true",
                    help="add the free-form reasoning step before the choice (off by default; A/B check)")
    args = ap.parse_args()

    if not args.gold.exists():
        sys.exit(f"{args.gold} not found.")
    rows = load_pyq_gold(args.gold, subject=args.subject, include_broken=args.include_broken)
    if args.limit:
        rows = rows[: args.limit]
    if not rows:
        sys.exit("No questions match those filters.")

    client = OllamaClient(model=args.model) if args.model else OllamaClient()
    records: list[dict] = []
    by_subject: dict[str, list[dict]] = defaultdict(list)
    latencies: list[float] = []
    LAST_RUN.parent.mkdir(parents=True, exist_ok=True)

    try:
        with psycopg.connect(settings.database_url) as conn, LAST_RUN.open("w", encoding="utf-8") as out:
            for i, row in enumerate(rows, start=1):
                stem, options = extract_stem_and_options(row)
                t0 = time.perf_counter()
                result = answer_question(
                    conn,
                    stem,
                    options=options,
                    subject=row["subject"] if args.use_subject else None,
                    mode=args.mode,
                    k=args.k,
                    llm=client,
                    reasoning=args.reasoning,
                    temperature=args.temperature,
                    seed=args.seed,
                )
                dt = time.perf_counter() - t0
                latencies.append(dt)
                rec = grade_result(result, row)
                rec["latency_s"] = round(dt, 2)
                records.append(rec)
                by_subject[row["subject"]].append(rec)
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                out.flush()
                tag = {"correct": "OK ", "wrong": "ERR", "abstained": "ABS", "error": "BAD"}[rec["verdict"]]
                print(
                    f"[{i:>2}/{len(rows)}] {tag}  exp={rec['expected']} got={rec['predicted'] or '-'}  "
                    f"cite={'Y' if rec['cited_gold'] else 'N'}  {dt:4.1f}s  {row['id']}"
                )
    except (EmbeddingError, LLMError) as exc:
        sys.exit(f"\nAborted: {exc}")

    valid_json_rate = sum(1 for r in records if r["valid_json"]) / len(records)
    sorted_lat = sorted(latencies)
    p50 = statistics.median(sorted_lat)
    p95 = sorted_lat[max(0, math.ceil(0.95 * len(sorted_lat)) - 1)]

    print(
        f"\nModel: {client.model}  |  mode={args.mode}  |  k={args.k}  |  "
        f"subject_boost={args.use_subject}  |  reasoning={args.reasoning}  |  "
        f"temp={args.temperature}  |  seed={args.seed}\n"
    )
    print(summarise_group("OVERALL", records))
    print("\nBy subject:")
    for subj in sorted(by_subject):
        print("  " + summarise_group(subj, by_subject[subj]))
    print(f"\nValid JSON: {valid_json_rate:.1%}   Latency: median={p50:.1f}s  p95={p95:.1f}s")

    if args.show_wrong:
        bad = [r for r in records if r["verdict"] != "correct"]
        if bad:
            print(f"\n--- {len(bad)} wrong / abstained ---")
            for r in bad:
                print(f"\n{r['id']} [{r['verdict'].upper()}] expected=({r['expected']}) got=({r['predicted'] or '-'})")
                print(f"  Answer: {r['answer'][:260]}")
                if r.get("reasoning"):
                    print(f"  Reason: {r['reasoning'][:500]}")
                if r["citations"]:
                    print("  Cited:  " + " ; ".join(r["citations"]))
                if r["warning"]:
                    print(f"  Warn:   {r['warning']}")
    print(f"\nPer-question results saved to {LAST_RUN}")


if __name__ == "__main__":
    main()
