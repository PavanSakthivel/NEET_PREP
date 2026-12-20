#!/usr/bin/env python
"""Audit generated Track C questions by hand and score the audit (plan, Sections 11-12).

  sample  Write a stratified random sample (by source and trust label) to a CSV with empty
          audit columns: key_correct, single_best, ncert_aligned (y/n), notes.
  score   Read the filled CSV and report the wrong-key rate (target below 5%), how often the
          automatic "verified" label agreed with the human audit, and a 95% interval.

    uv run python scripts/audit_trackc_questions.py sample --n 60
    uv run python scripts/audit_trackc_questions.py score data/track_c/audit/audit_sample.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "data" / "track_c" / "generated"
AUDIT = ROOT / "data" / "track_c" / "audit" / "audit_sample.csv"
FIELDS = [
    "id", "source", "trust", "subject", "chapter_code", "page", "question", "A", "B", "C", "D",
    "key", "explanation", "auto_problems", "key_correct", "single_best", "ncert_aligned", "notes",
]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def load_generated() -> list[dict]:
    out = []
    for path in sorted(GEN.glob("*.jsonl")):
        for line in path.read_text("utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                if not rec.get("skipped"):
                    out.append(rec)
    return out


def cmd_sample(args) -> None:
    recs = load_generated()
    if not recs:
        sys.exit(f"No generated questions under {GEN}. Run generate_trackc_questions.py first.")
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in recs:
        groups[(r["source"], r["trust"])].append(r)
    rng = random.Random(args.seed)
    per = max(1, args.n // len(groups))
    picked = []
    for key in sorted(groups):
        pool = groups[key]
        picked += rng.sample(pool, min(per, len(pool)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in picked:
            ref = r["ncert_reference"]
            w.writerow({
                "id": r["id"], "source": r["source"], "trust": r["trust"], "subject": r["subject"],
                "chapter_code": r["chapter_code"], "page": ref.get("page"), "question": r["question"],
                **{k: r["options"][k] for k in "ABCD"}, "key": r["answer"],
                "explanation": r["explanation"],
                "auto_problems": "; ".join(r.get("verification", {}).get("problems", [])),
            })
    print(f"Wrote {len(picked)} questions to {args.out}: " + ", ".join(
        f"{s}/{t}={min(per, len(groups[(s, t)]))}" for s, t in sorted(groups)))
    print("Fill key_correct, single_best and ncert_aligned with y or n, then run: score")


def cmd_score(args) -> None:
    with args.csv.open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if (r.get("key_correct") or "").strip()]
    if not rows:
        sys.exit("No audited rows (key_correct is empty everywhere).")
    yes = lambda r, k: (r.get(k) or "").strip().lower() in {"y", "yes", "1", "true"}  # noqa: E731
    by: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by[f"{r['source']}/{r['trust']}"].append(r)
        by["ALL"].append(r)
    print(f"{'group':<24} {'n':>3}  wrong-key  95% interval      single-best  NCERT-aligned")
    for g in sorted(by, key=lambda x: (x == "ALL", x)):
        rs = by[g]
        wrong = sum(not yes(r, "key_correct") for r in rs)
        lo, hi = wilson(wrong, len(rs))
        sb = sum(yes(r, "single_best") for r in rs) / len(rs)
        al = sum(yes(r, "ncert_aligned") for r in rs) / len(rs)
        print(f"{g:<24} {len(rs):>3}  {wrong / len(rs):8.1%}  [{lo:5.1%}, {hi:5.1%}]   {sb:9.1%}  {al:12.1%}")
    ver = [r for r in rows if r["trust"] == "verified"]
    good = lambda r: yes(r, "key_correct") and yes(r, "single_best")  # noqa: E731
    if ver:
        print(f"\n'verified' label precision: {sum(good(r) for r in ver) / len(ver):.1%} "
              f"of auto-verified questions passed the audit ({len(ver)} audited)")
    unv = [r for r in rows if r["trust"] == "unverified"]
    if unv:
        print(f"'unverified' questions that were actually fine: {sum(good(r) for r in unv) / len(unv):.1%} "
              f"({len(unv)} audited)")
    print("Plan target: wrong-key rate below 5% for generated MCQs (Section 12).")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--n", type=int, default=60)
    s.add_argument("--seed", type=int, default=3)
    s.add_argument("--out", type=Path, default=AUDIT)
    sc = sub.add_parser("score")
    sc.add_argument("csv", type=Path, nargs="?", default=AUDIT)
    args = ap.parse_args()
    {"sample": cmd_sample, "score": cmd_score}[args.cmd](args)


if __name__ == "__main__":
    main()
