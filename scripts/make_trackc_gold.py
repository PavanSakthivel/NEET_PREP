#!/usr/bin/env python
"""Build the Track C answer-accuracy set from real NEET PYQs (official answer keys).

Two strata, matching the plan's Track C scope:
  - organic chemistry: every usable chemistry PYQ that the router sends to Track C (it names a
    reaction, test or reagent from data/track_c/reactions.yaml);
  - physics conceptual: a year-balanced sample of usable, non-numerical physics PYQs.

"Usable" means the text survived PDF extraction: four readable options, one official answer,
no gaps where a formula image was, and no reaction scheme or figure the text depends on.

Output: data/eval/trackc_gold.csv (same id format as pyq_gold.csv). Rows start with
answer_ok=y; set answer_ok=n for any row whose text lost something the answer depends on.
The committed file was reviewed by hand (three rows set to answer_ok=n on 2026-12-19: a
missing equation, a leaked page footer, a lens-power numerical). Rebuilding picks a different
physics sample, so compare eval runs only on the same file.
The split column alternates dev/test by a hash of the id, so it is stable across rebuilds.

    uv run python scripts/make_trackc_gold.py
    uv run python scripts/make_trackc_gold.py --physics 60 --docs-root D:/NEET_CHATBOT_DOCS
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.router import route_question  # noqa: E402
from scripts.make_pyq_gold import NUMERIC_OPT_RE, parse_paper, usable  # noqa: E402

OUT = ROOT / "data" / "eval" / "trackc_gold.csv"
FIELDS = [
    "id", "subject", "stratum", "route_reason", "reactions", "split", "answer_ok",
    "question", "answer", "opt_a", "opt_b", "opt_c", "opt_d", "year", "paper",
]
# The question depends on a drawn scheme, structure or figure that is not in the text.
NEEDS_FIGURE = re.compile(
    r"\b(?:above|following|given|this) (?:reaction|conversion|sequence|transformation|"
    r"compound|structure|scheme|figure|graph|diagram|circuit)s?\b|reaction sequence|"
    r"\bidentify (?:A|X|Y|Z|the compound)\b|\bmatch (?:the )?list|\blist-i\b|\bcolumn\b|"
    r"\bas shown\b|\bshown (?:in|below)\b|\bgiven (?:electrical )?network\b|\bfollowing table\b",
    re.IGNORECASE,
)
# A symbol or number that was an image left a visible gap: "into -type", "B. -rays",
# "from the levels to the level", empty list items "D. E.".
LOST_SYMBOL = re.compile(
    r"(?:^|\s)-(?:type|rays?|particles?)\b|\bthe levels? to the levels?\b|\b[A-E]\.\s+[A-E]\.\s"
    r"|\b(?:described|given|represented) by (?:is|are|as)\b",
    re.IGNORECASE,
)
# The paper's page footer leaked into an option ("Out of syllabus 28 questions These ...").
FOOTER_LEAK = re.compile(r"out of syllabus|questions are on topics|no longer in the current syllabus", re.IGNORECASE)
# A numeric answer with a sign or unit that make_pyq_gold's NUMERIC_OPT_RE misses ("+5 D").
SIGNED_NUMBER = re.compile(r"^[+\-−]?\s*\d[\d.]*\s*[A-Za-zΩµ°%/^-]{0,6}$")
MATCHING_OPTION = re.compile(r"^[PQRSA-D]\s*-\s*[IV]+\b")
# Checked by hand on 2026-12-19: the statements these questions refer to were images.
MANUAL_EXCLUDE = {"pyq2016-neet2016phase1-q95", "pyq2021-neet2021-q137"}


def paper_id(pdf: Path) -> tuple[str, str]:
    year = pdf.parent.name
    name = re.sub(r"[^a-z0-9]", "", pdf.stem.lower().replace("question paper with answer key", ""))
    return year, name


def readable(q: dict) -> bool:
    if q["subject"] not in {"chemistry", "physics"} or not q["answer"] or "," in q["answer"]:
        return False
    if len(q["options"]) != 4 or q["has_hole"] or len(q["stem"]) < 15:
        return False
    opts = [q["options"][k] for k in "ABCD"]
    if any(len(o.strip()) < 1 for o in opts) or len({o.lower() for o in opts}) < 4:
        return False
    if sum(bool(NUMERIC_OPT_RE.match(o) or SIGNED_NUMBER.match(o.strip())) for o in opts) >= 3:
        return False  # numerical: Track B
    if any(FOOTER_LEAK.search(o) for o in opts) or FOOTER_LEAK.search(q["stem"]):
        return False
    if NEEDS_FIGURE.search(q["stem"]) or LOST_SYMBOL.search(q["stem"]):
        return False
    if any(MATCHING_OPTION.match(o) or LOST_SYMBOL.search(o) for o in opts):
        return False
    text = q["stem"] + " " + " ".join(opts)
    if sum(1 for c in text if 0xE000 <= ord(c) <= 0xF8FF) > 2:
        return False
    return sum(c.isalpha() for c in text) / max(len(text), 1) >= 0.55


def split_of(qid: str) -> str:
    return "dev" if int(hashlib.sha1(qid.encode()).hexdigest(), 16) % 2 == 0 else "test"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--docs-root", type=Path, default=settings.docs_root)
    ap.add_argument("--physics", type=int, default=40, help="physics conceptual questions to sample")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    pdfs = sorted((args.docs_root / "PYQS").rglob("*.pdf"))
    if not pdfs:
        sys.exit(f"No PYQ papers under {args.docs_root / 'PYQS'}")

    organic, physics = [], defaultdict(list)
    for pdf in pdfs:
        year, paper = paper_id(pdf)
        for q in parse_paper(pdf):
            if not readable(q):
                continue
            route = route_question(q["stem"], q["options"], q["subject"])
            row = {
                "id": f"pyq{year}-{paper}-q{q['num']}",
                "subject": q["subject"],
                "route_reason": route.reason,
                "reactions": ";".join(r.id for r in route.reactions),
                "answer_ok": "y",
                "question": q["stem"],
                "answer": f"({q['answer']}) {q['options'][q['answer']]}",
                "opt_a": q["options"]["A"], "opt_b": q["options"]["B"],
                "opt_c": q["options"]["C"], "opt_d": q["options"]["D"],
                "year": year, "paper": paper,
            }
            if row["id"] in MANUAL_EXCLUDE:
                continue
            row["split"] = split_of(row["id"])
            if q["subject"] == "chemistry" and route.track == "C":
                organic.append({**row, "stratum": "organic"})
            elif q["subject"] == "physics" and route.track == "C" and usable(q):
                physics[year].append({**row, "stratum": "physics_conceptual"})

    # Order each year's pool by a hash of the question id (not a shuffled list), so a filter
    # that drops one question does not reshuffle which other questions are picked.
    picked: list[dict] = []
    years = sorted(physics)
    pools = {
        y: sorted(physics[y], key=lambda r: hashlib.sha1(f"{args.seed}:{r['id']}".encode()).hexdigest(),
                  reverse=True)
        for y in years
    }
    while len(picked) < args.physics and any(pools.values()):
        for y in years:
            if pools[y] and len(picked) < args.physics:
                picked.append(pools[y].pop())

    rows = organic + sorted(picked, key=lambda r: r["id"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(
        f"Wrote {len(rows)} questions to {args.out}: {len(organic)} organic chemistry, "
        f"{len(picked)} physics conceptual (from {sum(len(v) for v in physics.values())} usable). "
        "Review the rows and set answer_ok=n where extraction lost something."
    )


if __name__ == "__main__":
    main()
