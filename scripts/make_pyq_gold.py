#!/usr/bin/env python
"""Build a gold set of REAL exam questions (NEET PYQs) for retrieval evaluation.

1. Parses every PYQ paper in DOCS_ROOT/PYQS (ExamGOAL format): question text,
   options, subject and correct answer (from the answer key on the last pages).
2. Keeps questions that a textbook passage can answer: drops match-the-list,
   numerical problems, questions whose options are images, and out-of-syllabus.
3. Picks a balanced sample across subjects and years.
4. Searches NCERT for each one (question + correct answer) and writes the top 3
   candidate passages next to it, so you only have to confirm or correct.

Output: data/eval/pyq_gold.csv. Every row starts with keep=n (unreviewed). For
each row: look at the candidates, put the right chapter_code/page/section in
the main columns (they are pre-filled with candidate 1), then set keep=y. If
the answer appears in more than one place (e.g. Class 11 and Class 12), list
the extra places in also_ok as  chapter_code:page;chapter_code:page

Columns: `question` is the stem plus the four option texts without labels (what
search uses); opt_a..opt_d keep the options separately so the answer step can show
them labelled (A)-(D). Set answer_ok=n when a formula/statement went missing in
extraction and the question can no longer be answered from its text (it still
works for retrieval scoring).

This parser is only a sampler for the gold set. It reads plain page text, which
is fine here. Do NOT reuse it to fill the production `pyqs` table: that needs
right-margin clipping, (y, x) sorting for two-column options, and extraction of
stem/option images into pyqs.media.

Then score it:
    uv run python scripts/eval_retrieval.py --gold data/eval/pyq_gold.csv --show-misses

Usage (from the project root; DB + Ollama must be running for the search step):
    uv run python scripts/make_pyq_gold.py                  # 60 questions
    uv run python scripts/make_pyq_gold.py --n 90
    uv run python scripts/make_pyq_gold.py --no-search      # parse only, no candidates
"""
from __future__ import annotations

import argparse
import csv
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pymupdf as fitz

from app.config import settings

OUT = ROOT / "data" / "eval" / "pyq_gold.csv"
FIELDS = [
    "id", "keep", "split", "subject", "chapter_code", "page", "section", "also_ok",
    "question", "answer", "answer_ok", "opt_a", "opt_b", "opt_c", "opt_d", "year", "paper",
    "cand1", "cand2", "cand3",
]
SUBJECTS = {"biology", "chemistry", "physics"}
DEFAULT_MIX = {"biology": 0.45, "chemistry": 0.275, "physics": 0.275}

# Lines that belong to the PDF's layout or adverts, not to the question.
JUNK_RE = re.compile(
    r"^(ExamGOAL|P Y Q P D F|MCQ \(.*\)|Open solution|Solution|Keep practising on the ExamGOAL app"
    r"|Chapter-wise PYQs.*|Google Play|GET IT ON|.*pdf\.questions\.examgoal\.com.*"
    r"|Numerical|Integer.*)$"
)
QSTART_RE = re.compile(r"^Q(\d+)\.$")
OPTION_RE = re.compile(r"^\(([A-D])\)\s*(.*)$")
KEY_RE = re.compile(r"^(\d+)\.\s*([A-D](?:\s*,\s*[A-D])*)\s*$")
KEY_HEAD_RE = re.compile(r"^(Biology|Chemistry|Physics|Out of syllabus|Botany|Zoology)$", re.I)

# Question types a single textbook passage cannot answer well.
SKIP_RE = re.compile(
    r"match (the )?list|match the following|match column|list\s*-?\s*i\b|column\s*-?\s*i\b"
    r"|calculate|find the (value|ratio|magnitude)|what is the value|how many|how much|ratio of"
    r"|graph|figure|diagram|see fig|\bplot\b|following reaction|in the reaction|reaction sequence"
    r"|\bA\.\s*B\.\s*C\.",
    re.I,
)
FOOTER_RE = re.compile(r"\s*(Solutions:\s*questions\.examside\.com|(Biology|Chemistry|Physics|Out of syllabus)\s+\d+\s+questions).*$")
# Signs that an inline formula was an image and left a gap: "of  is", "for Å is .", "[Given: ]", "( )"
HOLE_RE = re.compile(r"\s{2,}|\s[.,;](\s|$)|\(\s*\)|\[\s*\]|Given\s*:?\s*[\],]|\bof\s+is\b")
NUMERIC_OPT_RE = re.compile(r"^[\d.\s×x^\-–−/():,]+[a-zA-Zµ°Å%/\s.-]{0,16}$")
COMBO_OPT_RE = re.compile(r"^[A-E\s,()and&only]+$|^\(?[a-e]\)?[\s,()a-e and only]*$|^[ivx\s,()and only]+$")
UNIT_RE = re.compile(r"\d\s*(m/s|ms|kg|cm|mm|nm|ohm|Ω|V\b|A\b|J\b|K\b|N\b|Hz|W\b|°|mol|atm|g\b|L\b|%)")


def page_texts(pdf: Path) -> list[str]:
    with fitz.open(pdf) as doc:
        return [p.get_text() for p in doc]


def parse_paper(pdf: Path) -> list[dict]:
    pages = page_texts(pdf)
    lines = [ln.strip() for pg in pages for ln in pg.splitlines()]

    # Answer key: everything after the "Answer Key" line.
    try:
        k0 = max(i for i, ln in enumerate(lines) if ln == "Answer Key")
    except ValueError:
        return []
    key: dict[int, tuple[str, str]] = {}
    subject = None
    for ln in lines[k0 + 1:]:
        if KEY_HEAD_RE.match(ln):
            subject = ln.lower()
            subject = "biology" if subject in {"botany", "zoology"} else subject
            continue
        m = KEY_RE.match(ln)
        if m and subject:
            key[int(m.group(1))] = (subject, m.group(2).replace(" ", ""))

    # Questions: from each "Q12." line up to the next one (or the answer key).
    questions: list[dict] = []
    cur: dict | None = None
    for ln in lines[:k0]:
        m = QSTART_RE.match(ln)
        if m:
            if cur:
                questions.append(cur)
            cur = {"num": int(m.group(1)), "lines": []}
        elif cur is not None and ln and not JUNK_RE.match(ln):
            ln = FOOTER_RE.sub("", ln)
            if ln:
                cur["lines"].append(ln)
    if cur:
        questions.append(cur)

    out = []
    for q in questions:
        subj, ans = key.get(q["num"], (None, None))
        stem_lines, options, current = [], {}, None
        for ln in q["lines"]:
            m = OPTION_RE.match(ln)
            if m:
                current = m.group(1)
                options[current] = m.group(2)
            elif current:
                options[current] = (options[current] + " " + ln).strip()
            else:
                stem_lines.append(ln)
        has_hole = any(HOLE_RE.search(" " + ln + " ") for ln in q["lines"])
        out.append({
            "num": q["num"], "subject": subj, "answer": ans, "has_hole": has_hole,
            "stem": " ".join(stem_lines).strip(), "options": options,
        })
    return out


def usable(q: dict) -> bool:
    """Can one NCERT passage answer this? (Track A: recall questions)."""
    if q["subject"] not in SUBJECTS or not q["answer"] or "," in q["answer"]:
        return False  # out of syllabus, missing key, or several answers accepted
    if len(q["options"]) != 4:
        return False
    opts = list(q["options"].values())
    if any(len(o) < 2 for o in opts):
        return False  # options are images / formulas that did not extract
    if len(set(o.lower() for o in opts)) < 4:
        return False  # identical options = the real options were images
    if q["has_hole"]:
        return False  # a formula/symbol was an image and left a gap in the text
    if sum(bool(NUMERIC_OPT_RE.match(o)) for o in opts) >= 3:
        return False  # numerical answer: Track B, not retrieval
    if sum(bool(COMBO_OPT_RE.match(o)) for o in opts) >= 3 and not re.search(r"(^|\s)(A\.|\(a\)|\(i\)|I\.)\s", q["stem"]):
        return False  # "A, B and C only" options but the statements themselves are missing
    text = q["stem"] + " " + " ".join(opts)
    if len(q["stem"]) < 15 or SKIP_RE.search(text):
        return False
    if len(UNIT_RE.findall(text)) >= 2:
        return False  # numerical problem: Track B, not retrieval
    letters = sum(c.isalpha() for c in text)
    if letters / max(len(text), 1) < 0.6:
        return False  # mostly symbols/digits: equations, garbled text
    if sum(1 for c in text if 0xE000 <= ord(c) <= 0xF8FF) > 2:
        return False  # private-use glyphs = unreadable symbol font
    return True


def as_question(q: dict) -> str:
    """What a student would paste: the stem plus the four options, labels stripped."""
    return q["stem"] + " " + " / ".join(q["options"][k] for k in "ABCD")


def search_text(q: dict) -> str:
    """Used only to find candidate passages: stem + the correct option."""
    return q["stem"] + " " + q["options"][q["answer"]]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60, help="how many questions to sample")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--no-search", action="store_true", help="skip the candidate search (no DB needed)")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    if args.out.exists():
        sys.exit(f"{args.out} already exists: not overwriting your review. "
                 "Delete or rename it to generate a new one.")
    args.out.parent.mkdir(parents=True, exist_ok=True)

    pyq_root = Path(settings.docs_root) / "PYQS"
    papers = sorted(pyq_root.rglob("*.pdf"))
    if not papers:
        sys.exit(f"No PDFs under {pyq_root}")

    pool: dict[str, list[dict]] = defaultdict(list)
    stats = Counter()
    for pdf in papers:
        year = pdf.parent.name
        qs = parse_paper(pdf)
        ok = [q for q in qs if usable(q)]
        stats["parsed"] += len(qs)
        stats["usable"] += len(ok)
        print(f"{pdf.name}: {len(qs)} questions, {len(ok)} usable")
        for q in ok:
            q["year"], q["paper"] = year, pdf.stem.replace(" Question Paper with Answer Key", "")
            pool[q["subject"]].append(q)

    rng = random.Random(args.seed)
    picked: list[dict] = []
    for subj, share in DEFAULT_MIX.items():
        want = round(args.n * share)
        # spread over papers: round-robin through papers in random order
        by_paper: dict[str, list[dict]] = defaultdict(list)
        for q in pool[subj]:
            by_paper[q["paper"]].append(q)
        for lst in by_paper.values():
            rng.shuffle(lst)
        order = sorted(by_paper)
        rng.shuffle(order)
        chosen: list[dict] = []
        while len(chosen) < want and any(by_paper[p] for p in order):
            for p in order:
                if by_paper[p] and len(chosen) < want:
                    chosen.append(by_paper[p].pop())
        picked.extend(chosen)
    print(f"\nParsed {stats['parsed']}, usable {stats['usable']} "
          f"(bio {len(pool['biology'])}, chem {len(pool['chemistry'])}, phys {len(pool['physics'])}); "
          f"picked {len(picked)}")

    rows = []
    conn = None
    if not args.no_search:
        import psycopg

        from app.services.retrieval import hybrid_search
        conn = psycopg.connect(settings.database_url)
    try:
        for i, q in enumerate(picked, start=1):
            row = {
                "id": f"pyq{q['year']}-{re.sub(r'[^a-z0-9]+', '', q['paper'].lower())[-12:]}-q{q['num']}",
                "keep": "n", "split": "real", "subject": q["subject"],
                "chapter_code": "", "page": "", "section": "", "also_ok": "",
                "question": as_question(q), "answer": f"({q['answer']}) {q['options'][q['answer']]}",
                "answer_ok": "y",
                "opt_a": q["options"]["A"], "opt_b": q["options"]["B"],
                "opt_c": q["options"]["C"], "opt_d": q["options"]["D"],
                "year": q["year"], "paper": q["paper"], "cand1": "", "cand2": "", "cand3": "",
            }
            if conn is not None:
                res = hybrid_search(conn, search_text(q), subject=q["subject"], k=3)
                for j, r in enumerate(res, start=1):
                    row[f"cand{j}"] = (f"{r['chapter_code']} p.{r['page_number']} | {r['section_title']} | "
                                       + r["content"][:220].replace("\n", " "))
                if res:
                    row["chapter_code"] = res[0]["chapter_code"]
                    row["page"] = res[0]["page_number"]
                    row["section"] = res[0]["section_title"]
            rows.append(row)
            print(f"[{i}/{len(picked)}] {q['subject'][:4]} {q['year']}: {q['stem'][:80]}")
    finally:
        if conn is not None:
            conn.close()

    with args.out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"\nWrote {len(rows)} questions to {args.out}")
    print("Review: confirm/correct chapter_code, page, section (pre-filled from cand1), "
          "add also_ok if needed, then set keep=y.")


if __name__ == "__main__":
    main()
