#!/usr/bin/env python
"""Scan DOCS_ROOT for NCERT chapter PDFs and write data/ncert/manifest.json.

NCERT chapter files follow a naming code, for example:
    kebo101.pdf  -> Class 11 (k), Biology (bo), part 1, chapter 01
    leph203.pdf  -> Class 12 (l), Physics (ph), part 2, chapter 03
    kech105.pdf  -> Class 11, Chemistry, part 1, chapter 05
Files such as kebo1ps.pdf (front matter) or kech1an.pdf (answers) are skipped.

Chapter titles are guessed from the largest text on page 1. REVIEW THE MANIFEST
before ingesting: fix titles, and set "include": false for anything you don't want.
Re-running keeps titles and include flags you have already edited.

Usage (from the project root):
    uv run python scripts/build_manifest.py
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pymupdf as fitz  # PyMuPDF (the old "fitz" import name is deprecated)

from app.config import settings

MANIFEST = ROOT / "data" / "ncert" / "manifest.json"

NCERT_RE = re.compile(r"^(?P<cls>[kl])e(?P<subj>bo|ph|ch)(?P<part>\d)(?P<ch>\d{2})$", re.I)
SUBJECTS = {"bo": "biology", "ph": "physics", "ch": "chemistry"}
CLASSES = {"k": 11, "l": 12}

# Lines that should never be mistaken for a chapter title, even if they are
# big and bold: unit/chapter labels, table and figure captions, numbered
# section headings (e.g. "5.2.2 Bar magnet..."), and page-number-only lines.
# (?: ... )(?:\s|$) rather than \b guards against "Chapter8" / "Unit1" /
# "Unit10", where \b alone does not fire between a letter and a digit.
TITLE_SKIP = re.compile(
    r"^(chapter|unit)(\s|\d|$)"
    r"|^\d+(\.\d+)*\.?\s"  # "5.2.2 ...", "9.1 ..."
    r"|^(table|fig\.?|figure)\b"
    r"|^reprint",
    re.I,
)
PRIVATE_USE = re.compile(r"[\ue000-\uf8ff]")  # custom/symbol fonts with no real text mapping


def _line_text(spans: list[dict]) -> str:
    """Join a line's spans into text, inserting a space wherever two spans
    are visually separated but share no space character between them.

    Some NCERT title-page layouts place each word in its own text run with
    no literal space glyph, positioned purely by coordinates. Concatenating
    spans directly then produces "Thelivingworld" instead of "The Living World".
    """
    spans = sorted(spans, key=lambda s: s["bbox"][0])
    out = ""
    prev_x1 = None
    prev_size = spans[0]["size"] if spans else 10.0
    for s in spans:
        gap = (s["bbox"][0] - prev_x1) if prev_x1 is not None else 0.0
        if prev_x1 is not None and gap > 0.15 * prev_size and not out.endswith(" "):
            out += " "
        out += s["text"]
        prev_x1 = s["bbox"][2]
        prev_size = s["size"]
    return re.sub(r"\s+", " ", out).strip()


def guess_title(pdf_path: Path, scan_pages: int = 4) -> str | None:
    """Find the chapter title by its font size, not its page position.

    NCERT chapters often open with a unit-divider or table-of-contents page
    before the actual title page, so the biggest text on page 1 is not
    reliably the chapter title. Scan the first few pages instead and take
    the single largest piece of bold text found anywhere in them.

    Returns None (rather than a guess) when the result looks unreliable,
    so the manifest can flag it for manual review instead of silently
    storing garbage.
    """
    try:
        with fitz.open(pdf_path) as doc:
            pages = [doc[i].get_text("dict") for i in range(min(scan_pages, doc.page_count))]
    except Exception as exc:  # noqa: BLE001
        print(f"  ! could not open {pdf_path.name}: {exc}")
        return None
    lines: list[tuple[float, bool, str]] = []
    for data in pages:
        for block in data["blocks"]:
            if block.get("type") != 0:
                continue
            for line in block["lines"]:
                spans = [s for s in line["spans"] if s["text"].strip()]
                if not spans:
                    continue
                text = _line_text(spans)
                if len(text) < 3 or TITLE_SKIP.search(text):
                    continue
                size = max(s["size"] for s in spans)
                bold = all(("bold" in s["font"].lower()) for s in spans)
                lines.append((size, bold, text))
    if not lines:
        return None
    # Prefer bold candidates (real titles are set in bold); fall back to any text.
    bold_lines = [l for l in lines if l[1]] or lines
    biggest = max(size for size, _, _ in bold_lines)
    parts = [t for size, _, t in bold_lines if size >= biggest - 0.5]
    title = " ".join(parts[:3])
    if PRIVATE_USE.search(title):
        return None  # custom symbol font: text is unrecoverable garbage
    return title.title() if title.isupper() else title


PAGE_NUM_ZONE = 0.12  # printed page numbers sit within ~12% of the page's top/bottom edge


def read_pdf_pages(pdf_path: Path) -> tuple[int, int | None]:
    """Return (PDF page count, book page number of the PDF's first page or None).

    Chapter PDFs are slices of one printed book, so "book page = PDF position +
    one constant offset". The offset is read from the page numbers printed on
    the pages (most common value wins). Returns None when too few are found
    (some books carry no printed numbers at all).
    """
    try:
        with fitz.open(pdf_path) as doc:
            found: list[tuple[int, int]] = []
            for i, page in enumerate(doc):
                if i >= 12:  # a handful of pages is plenty to read the offset
                    break
                h = page.rect.height
                hit = None
                for block in page.get_text("dict")["blocks"]:
                    if block.get("type") != 0 or hit is not None:
                        continue
                    for ln in block["lines"]:
                        t = "".join(s["text"] for s in ln["spans"]).strip()
                        y0, y1 = ln["bbox"][1], ln["bbox"][3]
                        if (y1 < h * PAGE_NUM_ZONE or y0 > h * (1 - PAGE_NUM_ZONE)) and re.fullmatch(r"\d{1,4}", t) and 0 < int(t) < 2000:
                            hit = int(t)
                            break
                if hit is not None:
                    found.append((i, hit))
            n = doc.page_count
    except Exception as exc:  # noqa: BLE001
        print(f"  ! could not read pages of {pdf_path.name}: {exc}")
        return 0, None
    if found:
        offset, support = Counter(p - i for i, p in found).most_common(1)[0]
        if support >= 2:
            return n, offset
    return n, None


NEEDS_REVIEW = re.compile(
    r"\d"  # any digit left in the title is suspicious
    r"|^(table|fig)\b",
    re.I,
)


def needs_review(title: str | None) -> bool:
    if not title:
        return True
    if NEEDS_REVIEW.search(title):
        return True
    if " " not in title and len(title) > 15:  # likely still run-together words
        return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--refresh-titles",
        action="store_true",
        help="re-guess every chapter_title, overwriting any you (or a previous guess) already set",
    )
    ap.add_argument(
        "--refresh-pages",
        action="store_true",
        help="re-detect page_start for every chapter (ignoring previously saved values except source=manual)",
    )
    args = ap.parse_args()

    docs_root = Path(settings.docs_root)
    if not docs_root.exists():
        sys.exit(f"DOCS_ROOT not found: {docs_root}  (set DOCS_ROOT in .env)")

    existing: dict[str, dict] = {}
    if MANIFEST.exists():
        for entry in json.loads(MANIFEST.read_text(encoding="utf-8"))["chapters"]:
            existing[entry["chapter_code"]] = entry

    chapters, skipped, flagged = [], [], []
    for pdf in sorted(docs_root.rglob("*.pdf")):
        m = NCERT_RE.match(pdf.stem)
        if not m:
            skipped.append(str(pdf.relative_to(docs_root)))
            continue
        code = pdf.stem.lower()
        old = existing.get(code, {})
        kept_title = None if args.refresh_titles else old.get("chapter_title")
        title = kept_title or guess_title(pdf)
        entry = {
            "chapter_code": code,
            "file": str(pdf.relative_to(docs_root)).replace("\\", "/"),
            "subject": SUBJECTS[m["subj"].lower()],
            "class_level": CLASSES[m["cls"].lower()],
            "book_part": int(m["part"]),
            "chapter_in_part": int(m["ch"]),
            "chapter_title": title or "",
            "include": old.get("include", True),
        }
        pdf_pages, detected = read_pdf_pages(pdf)
        entry["pdf_pages"] = pdf_pages
        old_page = old.get("page_start")
        old_src = old.get("page_start_source")
        if old_src == "manual" or (not args.refresh_pages and old_page is not None and old_page != detected and old_src == "detected"):
            # Preserve hand-edited page_start even if page_start_source wasn't flipped to "manual".
            entry["page_start"] = old_page
            entry["page_start_source"] = "manual"
        else:
            entry["page_start"] = detected
            entry["page_start_source"] = "detected" if detected is not None else None
        chapters.append(entry)
        flag = " <-- CHECK THIS" if needs_review(title) else ""
        if flag:
            flagged.append(code)
        print(f"  {code}: {entry['subject']} {entry['class_level']} - {title!r}{flag}")

    # Chapters whose PDF carries no printed page numbers: infer the start page
    # from the previous chapter of the same book part (start + its page count).
    # Chapter PDFs tile the printed book exactly, so this is exact whenever the
    # first chapter's start is right. Where numbers WERE detected, cross-check.
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for e in chapters:
        groups[(e["subject"], e["class_level"], e["book_part"])].append(e)
    inferred, mismatched = [], []
    for g in groups.values():
        g.sort(key=lambda e: e["chapter_in_part"])
        for idx, e in enumerate(g):
            prev = g[idx - 1] if idx else None
            expected = prev["page_start"] + prev["pdf_pages"] if prev and prev["page_start"] is not None else None
            if e["page_start"] is None:
                old = existing.get(e["chapter_code"], {})
                old_page = old.get("page_start")
                old_src = old.get("page_start_source")
                inferred_page = expected if expected is not None else 1
                if not args.refresh_pages and old_page is not None and old_page != inferred_page and old_src in {"inferred", "assumed"}:
                    # Preserve a hand-edited page_start on an inferred/assumed chapter.
                    e["page_start"] = old_page
                    e["page_start_source"] = "manual"
                else:
                    e["page_start"] = inferred_page
                    e["page_start_source"] = "inferred" if expected is not None else "assumed"
                    inferred.append(e["chapter_code"])
            elif expected is not None and expected != e["page_start"] and e["page_start_source"] == "detected":
                mismatched.append((e["chapter_code"], e["page_start"], expected))

    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(
        json.dumps({"chapters": chapters}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\nWrote {len(chapters)} chapters to {MANIFEST.relative_to(ROOT)}")
    if inferred:
        print(f"\n{len(inferred)} chapters have no printed page numbers; start page inferred from the previous chapter:")
        print("  " + ", ".join(f"{c}(p{next(x['page_start'] for x in chapters if x['chapter_code'] == c)})" for c in inferred))
    if mismatched:
        print("\nStart page differs from 'previous chapter + its length' (normal at the start of a new book part):")
        for code, got, expected in mismatched:
            print(f"  - {code}: printed {got}, expected {expected}")
    if flagged:
        print(
            f"\n{len(flagged)} of {len(chapters)} titles look unreliable (empty, contain digits, "
            f"or run-together words) and need a manual look in manifest.json:"
        )
        for code in flagged:
            print(f"  - {code}")
        print(
            "Open the PDF for each, find its real chapter title, and type it into "
            "the chapter_title field by hand."
        )
    if skipped:
        print(f"\nSkipped {len(skipped)} PDFs that don't match the NCERT chapter naming code:")
        for name in skipped[:20]:
            print(f"  - {name}")
        if len(skipped) > 20:
            print(f"  ... and {len(skipped) - 20} more")
        print("Add any real chapters among them to the manifest by hand.")


if __name__ == "__main__":
    main()
