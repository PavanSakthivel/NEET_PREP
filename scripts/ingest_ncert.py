#!/usr/bin/env python
"""Ingest NCERT chapter PDFs into the ncert_chunks table.

Pipeline: PDF -> clean lines (headers/footers removed) -> sections (5.2, 5.2.1 ...)
-> chunks (~320 words, 40-word overlap, never crossing a section) -> embeddings
(Ollama) -> Postgres (pgvector + tsvector).

Re-running a chapter replaces its chunks, so it is safe to run again after changes.

Usage (from the project root):
    uv run python scripts/ingest_ncert.py --dry-run             # parse + chunk only, no DB/Ollama
    uv run python scripts/ingest_ncert.py --chapter kebo101     # one chapter
    uv run python scripts/ingest_ncert.py --subject biology     # one subject
    uv run python scripts/ingest_ncert.py                       # everything included in the manifest
"""
from __future__ import annotations

import argparse
import contextlib
import json
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pymupdf as fitz  # PyMuPDF (the old "fitz" import name is deprecated)

from app.config import settings

MANIFEST = ROOT / "data" / "ncert" / "manifest.json"
PREVIEW = ROOT / "data" / "ncert" / "chunks_preview.jsonl"
MIGRATIONS_DIR = ROOT / "db" / "migrations"

MAX_WORDS = 320  # ~400 tokens
OVERLAP_WORDS = 40
MIN_WORDS = 25  # chunks shorter than this are merged into the previous one
MARGIN = 0.06  # top/bottom fraction of the page treated as header/footer

SECTION_RE = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){1,2})\.?\s+([A-Za-z].{1,100})$")  # title must start with a letter: "3.30 ×103 mol" is not a heading
STOP_RE = re.compile(r"^(exercises?|additional exercises)\s*$", re.I)
NOISE_RE = re.compile(r"^(reprint\s*\d{4}.*|\d{1,3}|(chapter|unit)\s+\w{1,8})$", re.I)
BOLD_FLAG = 16
BOLD_FONT_RE = re.compile(r"bold|demi|black|heavy", re.I)  # NCERT Chemistry uses Bookman-Demi
SYMBOL_FONT_RE = re.compile(r"symbol|wingding|webding|cmmi|cmsy|cmex", re.I)


@dataclass
class Line:
    text: str
    size: float
    bold: bool
    page: int


@dataclass
class Chunk:
    subject: str
    class_level: int
    chapter_code: str
    chapter_title: str
    section_title: str
    page_number: int
    chunk_index: int
    content: str


# ---------------------------------------------------------------- parsing

PAGE_NUM_ZONE = 0.12  # printed page numbers can sit up to ~12% from the page's top/bottom edge
SECTION_NUM_ONLY = re.compile(r"^\d{1,2}(?:\.\d{1,2}){1,2}\.?$")  # a bare "8.5.2"
TOC_PAGES = 4  # a chapter's own contents list is on one of its first pages


def _squash(s: str) -> str:
    """Letters and digits only, upper-cased: lets "WHATISA CELL?" == "What is a Cell?"."""
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def merge_section_numbers(entries: list[dict]) -> list[dict]:
    """Join a bare section number ("8.5.2") with the title printed beside it ("Cell Wall").

    Some books typeset the number and the title as two separate text lines on
    the same row, so a heading never shows up as one "8.5.2 Cell Wall" line and
    heading detection misses it.
    """
    partner: dict[int, int] = {}
    taken: set[int] = set()
    for i, e in enumerate(entries):
        if not SECTION_NUM_ONLY.match(e["text"]):
            continue
        best = None
        for j, o in enumerate(entries):
            if j == i or j in taken or SECTION_NUM_ONLY.match(o["text"]):
                continue
            if abs(o["y0"] - e["y0"]) <= 3 and o["x0"] > e["x0"]:
                if best is None or o["x0"] < entries[best]["x0"]:
                    best = j
        if best is not None:
            partner[i] = best
            taken.add(best)
    merged: list[dict] = []
    for i, e in enumerate(entries):
        if i in taken:
            continue
        if i in partner:
            o = entries[partner[i]]
            e = {
                **e,
                "text": f"{e['text'].rstrip('.')} {o['text']}",
                "size": max(e["size"], o["size"]),
                "bold": e["bold"] and o["bold"],
                "tx0": o["x0"],
            }
        merged.append(e)
    return merged


# ---- scrambled-font repair -------------------------------------------------
# Several NCERT Chemistry PDFs embed fonts whose ToUnicode tables are shifted
# by -29:
#   - Full shift (e.g. kech202 Bookman-Light): every lowercase/punctuation char
#     with ord <= 93 is shifted by -29, and capitals are stored as a-z.
#   - Partial shift (e.g. kech104 BookmanOldStyle): lowercase a-z stays normal,
#     while capitals/punctuation/selected letters (ord <= 93) are shifted by -29
#     (except standalone subscript digits like the '2' in BeF2).
#   - Isolated control-char shifts (e.g. kech201, kech203): a few spans carry
#     shifted punctuation/digit control codes (0x0b..0x1e) inside otherwise
#     normal fonts.
# Detection scans the entire document (not just the first few pages) and only
# activates when decoding demonstrably turns scrambled text into clean English.
_COMMON_WORDS = frozenset(
    "the of and a to in is that it as are for with be by on this which from or an at can has "
    "have not its these their was were when into than other such more also one two used "
    "between each they there how what".split()
)
_SHIFTED_CTRL_CHARS = frozenset(("\x0b", "\x0c", "\x0f", "\x10", "\x11"))
_PARTIAL_GARBAGE_RE = re.compile(r"[\x0b\x0c\x0f\x10\x11]|[a-z][F-Z\[\\\]][a-z]")


_PARTIAL_LOWER_MAP = {"F": "c", "M": "j", "N": "k", "S": "p", "Y": "v", "[": "x", "]": "z"}
_PARTIAL_UPPER_MAP = {
    "$": "A", "%": "B", "&": "C", "'": "D", "(": "E", ")": "F",
    "*": "G", "+": "H", "/": "L", ":": "W", ";": "X",
    "0": "M", "1": "N", "2": "O", "3": "P", "4": "Q",
    "5": "R", "6": "S", "7": "T", "8": "U", "9": "V",
}


def _decode_partial(text: str, *, is_subscript: bool = False) -> str:
    """Single-pass context-aware -29 decoder for partial-shifted fonts (e.g. kech104).

    Inspects original characters so real parentheses decoded from 0x0b/0x0c are
    never re-decoded as shifted 'E'/'F', while original '(' / ')' decode cleanly
    (e.g. '(leFtron' -> 'Electron', '%e)' -> 'BeF', '\\x0bg\\x0c' -> '(g)').
    """
    if is_subscript and text.strip().isdigit():
        return text
    n = len(text)
    out = list(text)

    def _is_word_char(idx: int) -> bool:
        if idx < 0 or idx >= n:
            return False
        c = text[idx]
        return c.islower() or c in _PARTIAL_LOWER_MAP

    # Mark short balanced parentheticals like "(g)", "(s)", "(l)", "(aq)", "(i)" so
    # literal '(' / ')' around state symbols are not mistaken for shifted 'E' / 'F'.
    paren_keep: set[int] = set()
    for m in re.finditer(r"\([A-Za-z0-9]{1,3}\)", text):
        paren_keep.add(m.start())
        paren_keep.add(m.end() - 1)

    for i, ch in enumerate(text):
        if i in paren_keep:
            continue
        o = ord(ch)
        if 11 <= o <= 30:
            # Unambiguous shifted punctuation/digits (0x0b..0x1e -> ()+,-./0-9:;).
            out[i] = chr(o + 29)
        elif ch in _PARTIAL_LOWER_MAP:
            # Decode F/N/S/Y/[/] when touching a lowercase/shifted-lowercase char
            # (preserves standalone element symbols like F, N, S).
            if ch in ("[", "]") or _is_word_char(i - 1) or _is_word_char(i + 1):
                out[i] = _PARTIAL_LOWER_MAP[ch]
        elif ch in _PARTIAL_UPPER_MAP:
            prev_c = text[i - 1] if i > 0 else ""
            next_c = text[i + 1] if i + 1 < n else ""
            if ch.isdigit():
                # Digits 0-9 are shifted capitals when starting a word ("7he", "2bYiously")
                # or inside a shifted acronym ("96(35" -> "VSEPR", "1+\x16" -> "NH3"), not in numbers.
                prev_sym = (i - 1 not in paren_keep) and prev_c in _PARTIAL_UPPER_MAP and not prev_c.isdigit()
                next_sym = (i + 1 not in paren_keep) and next_c in _PARTIAL_UPPER_MAP and not next_c.isdigit()
                if _is_word_char(i + 1) or prev_sym or next_sym:
                    out[i] = _PARTIAL_UPPER_MAP[ch]
            else:
                if (
                    _is_word_char(i + 1)
                    or prev_c in _PARTIAL_UPPER_MAP
                    or next_c in _PARTIAL_UPPER_MAP
                    or (ch in ("$", "%", "&", "'", ")", "*", "+") and (prev_c.isalpha() or next_c.isdigit()))
                ):
                    out[i] = _PARTIAL_UPPER_MAP[ch]
    return "".join(out)


def _decode_shifted(text: str, *, mode: str = "full", is_subscript: bool = False) -> str:
    """Undo the -29 character shift for either 'full' or 'partial' shifted fonts."""
    if mode == "partial":
        return _decode_partial(text, is_subscript=is_subscript)
    out = []
    for ch in text:
        o = ord(ch)
        if o == 32:
            out.append(" ")  # real spaces are not shifted
        elif 97 <= o <= 122:
            out.append(chr(o - 32))  # full shift stores capitals as lowercase letters
        elif o <= 93:
            out.append(chr(o + 29))  # shifted by -29
        else:
            out.append(ch)
    return "".join(out)


def _repair_control_chars(text: str) -> str:
    """Decode isolated shifted punctuation/digit control codes (0x0b..0x1e) in
    otherwise normal non-Symbol fonts without touching ordinary ASCII text."""
    if not any(11 <= ord(ch) <= 30 for ch in text):
        return text
    return "".join(chr(ord(ch) + 29) if 11 <= ord(ch) <= 30 else ch for ch in text)


def _english_score(text: str) -> float:
    words = re.findall(r"[A-Za-z]+", text.lower())
    return sum(w in _COMMON_WORDS for w in words) / len(words) if len(words) >= 40 else 0.0


def _partial_garbage_count(text: str) -> int:
    return len(_PARTIAL_GARBAGE_RE.findall(text))


def detect_shifted_fonts(page_dicts: list[dict]) -> dict[str, str]:
    """Return {font_name: 'full' | 'partial'} for scrambled fonts across all pages."""
    text_by_font: dict[str, list[str]] = defaultdict(list)
    span_counts: Counter[str] = Counter()
    ctrl_counts: Counter[str] = Counter()

    for data in page_dicts:
        for block in data["blocks"]:
            if block.get("type") != 0:
                continue
            for ln in block.get("lines", []):
                for sp in ln["spans"]:
                    t = sp["text"]
                    if not t.strip():
                        continue
                    f = sp["font"]
                    text_by_font[f].append(t)
                    span_counts[f] += 1
                    if any(ch in _SHIFTED_CTRL_CHARS for ch in t):
                        ctrl_counts[f] += 1

    modes: dict[str, str] = {}
    for font, parts in text_by_font.items():
        if SYMBOL_FONT_RE.search(font):
            continue
        raw = " ".join(parts)[:40000]
        if sum(c.isalpha() for c in raw) < 200:
            continue
        before = _english_score(raw)
        after_full = _english_score(_decode_shifted(raw, mode="full"))
        if before < 0.06 and after_full >= 0.2:
            modes[font] = "full"

    # Italic / small-caps variants of a full-scrambled font are scrambled the same way,
    # even when they hold too few ordinary words to pass the test above on their own.
    full_fonts = [f for f, m in modes.items() if m == "full"]
    for font in text_by_font:
        if font not in modes and not SYMBOL_FONT_RE.search(font) and any(font.startswith(f) for f in full_fonts):
            modes[font] = "full"

    # Partial-shifted fonts (e.g. kech104 BookmanOldStyle): lowercase stays mostly
    # English, so check for widespread shifted punctuation control codes + garbage drop.
    for font, parts in text_by_font.items():
        if font in modes or SYMBOL_FONT_RE.search(font):
            continue
        if ctrl_counts[font] < 50 or ctrl_counts[font] / max(span_counts[font], 1) < 0.05:
            continue
        raw = " ".join(parts)[:40000]
        decoded = _decode_shifted(raw, mode="partial")
        g_before = _partial_garbage_count(raw)
        g_after = _partial_garbage_count(decoded)
        if g_before >= 20 and g_after <= g_before * 0.25 and _english_score(decoded) >= 0.2:
            modes[font] = "partial"

    return modes


def _decode_span(span: dict, shifted_modes: dict[str, str], body_size: float) -> str:
    font = span["font"]
    text = span["text"]
    mode = shifted_modes.get(font)
    if mode is not None:
        is_sub = span["size"] < body_size * 0.75
        return _decode_shifted(text, mode=mode, is_subscript=is_sub)
    if not SYMBOL_FONT_RE.search(font):
        return _repair_control_chars(text)
    return text


def extract_lines(pdf_path: Path, page_start: int | None = None) -> tuple[list[Line], dict[str, str]]:
    """Extract text lines (headers, footers and page numbers removed) plus the
    chapter's own contents list as {section number: properly spaced title}.

    Header/footer removal uses two defenses, since a fixed margin alone isn't
    enough: some books print a running header (e.g. the chapter title) well
    outside the usual margin band. So besides the margin, any line of text that
    recurs at the same y-position across many pages is treated as a header or
    footer and dropped everywhere.
    """
    # Read all pages once so font-shift detection scans the entire chapter with no double pass.
    with fitz.open(pdf_path) as doc:
        page_heights = [page.rect.height for page in doc]
        page_dicts = [page.get_text("dict", sort=True) for page in doc]

    shifted_modes = detect_shifted_fonts(page_dicts)
    raw_body_sizes = [
        sp["size"]
        for data in page_dicts
        for block in data["blocks"]
        if block.get("type") == 0
        for ln in block["lines"]
        for sp in ln["spans"]
        if len(sp["text"].strip()) > 20
    ]
    approx_body = statistics.median(raw_body_sizes) if raw_body_sizes else 10.0

    # Pass 1: collect raw candidate lines per page.
    raw_pages: list[list[dict]] = []
    printed_pages: list[int | None] = []
    for height, data in zip(page_heights, page_dicts):
        top, bottom = height * MARGIN, height * (1 - MARGIN)
        num_top, num_bottom = height * PAGE_NUM_ZONE, height * (1 - PAGE_NUM_ZONE)
        printed_page: int | None = None
        entries: list[dict] = []
        seen_spans: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for block in data["blocks"]:
            if block.get("type") != 0:
                continue
            for ln in block["lines"]:
                kept_spans: list[dict] = []
                decoded_parts: list[str] = []
                for s in ln["spans"]:
                    dec = _decode_span(s, shifted_modes, approx_body)
                    stripped = dec.strip()
                    if not stripped:
                        decoded_parts.append(dec)
                        continue
                    sx0, sy0 = s["bbox"][0], s["bbox"][1]
                    if any(abs(sx0 - px) < 2.5 and abs(sy0 - py) < 2.5 for px, py in seen_spans[stripped]):
                        continue  # fake bold: identical span redrawn at a sub-point offset
                    seen_spans[stripped].append((sx0, sy0))
                    kept_spans.append(s)
                    decoded_parts.append(dec)
                if not kept_spans:
                    continue
                text = re.sub(r"\s+", " ", "".join(decoded_parts)).strip()
                if not text:
                    continue
                x0, y0, y1 = ln["bbox"][0], ln["bbox"][1], ln["bbox"][3]
                # The printed page number (what a student sees in the book).
                if (y1 < num_top or y0 > num_bottom) and re.fullmatch(r"\d{1,4}", text) and 0 < int(text) < 2000:
                    if printed_page is None:
                        printed_page = int(text)
                    continue
                if y1 < top or y0 > bottom:  # header / footer margin zone
                    continue
                if NOISE_RE.match(text):
                    continue
                if any(e["text"] == text and abs(e["x0"] - x0) < 2.5 and abs(e["y0"] - y0) < 2.5 for e in entries):
                    continue  # fake bold: full line redrawn with a sub-point offset
                entries.append(
                    {
                        "text": text,
                        "x0": x0,
                        "y0": y0,
                        "size": round(max(s["size"] for s in kept_spans), 1),
                        "bold": all((s["flags"] & BOLD_FLAG) or BOLD_FONT_RE.search(s["font"]) for s in kept_spans),
                    }
                )
        raw_pages.append(entries)
        printed_pages.append(printed_page)

    # Pass 2: find (text, approx y-position) pairs that recur across many
    # pages -- a running header/footer repeats verbatim at a fixed spot.
    n_pages = len(raw_pages)
    occurrences: dict[tuple[str, int], set[int]] = defaultdict(set)
    for page_idx, entries in enumerate(raw_pages):
        for e in entries:
            occurrences[(e["text"], round(e["y0"] / 8))].add(page_idx)
    threshold = max(3, n_pages // 3)
    recurring = {key for key, pages in occurrences.items() if len(pages) >= threshold}

    # Book pages are consecutive, so one offset (printed number minus PDF position)
    # holds for the whole chapter. Use the most common offset to fill pages with
    # no printed number (chapter openers) and to override a misread number.
    if page_start is not None:
        # The manifest says which book page this PDF starts on (detected from the
        # PDF or inferred from the previous chapter by build_manifest.py).
        printed_pages = [page_start + i for i in range(n_pages)]
    else:
        detected = [(i, p) for i, p in enumerate(printed_pages) if p is not None]
        if detected:
            offset, support = Counter(p - i for i, p in detected).most_common(1)[0]
            if support >= 2:
                printed_pages = [i + offset if i + offset > 0 else None for i in range(n_pages)]

    sizes = [e["size"] for entries in raw_pages for e in entries if len(e["text"]) > 40]
    body = statistics.median(sizes) if sizes else 10.0

    # Pass 3: drop recurring text, join "8.5.2" + "Cell Wall" rows, and pull the
    # chapter's contents list out of the text (it is a source of clean titles).
    lines: list[Line] = []
    toc: dict[str, str] = {}
    for page_idx, entries in enumerate(raw_pages):
        entries = [e for e in entries if (e["text"], round(e["y0"] / 8)) not in recurring]
        entries = merge_section_numbers(entries)
        page_number = printed_pages[page_idx] or (page_idx + 1)
        consumed: set[int] = set()
        for k, e in enumerate(entries):
            if k in consumed:
                continue
            m = SECTION_RE.match(e["text"])
            if page_idx < TOC_PAGES and m and e["size"] <= body - 0.5:
                title = m.group(2)
                if "tx0" in e:  # a contents entry can wrap onto a second line ("An Overview of" / "Cell")
                    last_y = e["y0"]
                    for k2 in range(k + 1, len(entries)):
                        o = entries[k2]
                        if (
                            k2 not in consumed
                            and 0 < o["y0"] - last_y <= 18
                            and abs(o["size"] - e["size"]) <= 0.3
                            and o["x0"] >= e["tx0"] - 2
                            and len(o["text"]) < 50
                            and not SECTION_RE.match(o["text"])
                            and not SECTION_NUM_ONLY.match(o["text"])
                        ):
                            title += " " + o["text"]
                            consumed.add(k2)
                            last_y = o["y0"]
                toc[m.group(1).rstrip(".")] = title
                continue
            lines.append(Line(text=e["text"], size=e["size"], bold=e["bold"], page=page_number))
    return lines, toc


def body_font_size(lines: list[Line]) -> float:
    sizes = [l.size for l in lines if len(l.text) > 40]
    return statistics.median(sizes) if sizes else 10.0


def is_heading(line: Line, body: float) -> re.Match | None:
    cleaned = _collapse_repeat(line.text)
    m = SECTION_RE.match(cleaned)
    if not m or len(cleaned.split()) > 16:
        return None
    if line.bold or line.size > body + 0.4:
        return m
    return None


def _collapse_repeat(text: str, section_num: str = "") -> str:
    """Clean fake-bold repetitions in a heading even when PyMuPDF merged the
    overlapping draws into a single span.

    Handles:
      - whole-heading repeat: 'Meiosis I Meiosis I' -> 'Meiosis I'
      - glued short-word repeats: 'ofofofofof' -> 'of'
      - repeated section-number tails: '9.10' + '.10 .10 .10 Importance' -> 'Importance'
      - repeated word/phrase runs: 'Some Some Important Important ... Compounds of Compounds of ...'
      - split-initial repeats: 'Respiratory Volumes and Respiratory V olumes and olumes and'
    """
    if section_num and "." in section_num:
        tail = "." + section_num.split(".")[-1]
        text = re.sub(rf"^(?:{re.escape(tail)}\s+)+", "", text)
    else:
        # Handle full heading line starting with "9.10 .10 .10 .10 Importance..."
        m_num = re.match(r"^(\d{1,2}(?:\.\d{1,2}){1,2})\s+(.*)$", text)
        if m_num:
            tail = "." + m_num.group(1).split(".")[-1]
            rest = re.sub(rf"^(?:{re.escape(tail)}\s+)+", "", m_num.group(2))
            text = f"{m_num.group(1)} {rest}"

    # Collapse glued 3+ copies of a short word inside one token (e.g. "ofofofofof" -> "of").
    text = re.sub(r"\b([A-Za-z]{2,5})\1{2,}\b", r"\1", text)

    # Collapse repeated adjacent n-word phrases at any offset (longest first, down to single words).
    for n in (4, 3, 2, 1):
        words = text.split()
        out: list[str] = []
        i = 0
        while i < len(words):
            if i + 2 * n <= len(words) and [w.lower() for w in words[i : i + n]] == [w.lower() for w in words[i + n : i + 2 * n]]:
                phrase = words[i : i + n]
                key = [w.lower() for w in phrase]
                out.extend(phrase)
                i += n
                while i + n <= len(words) and [w.lower() for w in words[i : i + n]] == key:
                    i += n
            else:
                out.append(words[i])
                i += 1
        text = " ".join(out)

    # Re-join a single letter split off a repeated word ("V olumes" -> "Volumes"), then dedupe again.
    fixed_split = re.sub(r"\b([A-Z])\s+([a-z]{3,})\b", lambda m: m.group(1) + m.group(2) if (m.group(1) + m.group(2)).lower() in text.lower() else m.group(0), text)
    if fixed_split != text:
        text = _collapse_repeat(fixed_split)

    # Whole-heading repeat fallback ("Meiosis I Meiosis I" -> "Meiosis I").
    w = text.split()
    half = len(w) // 2
    if len(w) % 2 == 0 and half >= 1 and [x.lower() for x in w[:half]] == [x.lower() for x in w[half:]]:
        return " ".join(w[:half])
    return text


def dedupe_lines(lines: list[Line]) -> list[Line]:
    """Drop a line identical to the one just before it. Diagram labels are often
    extracted several times in a row ("Prophase I:" x5); that adds noise, not meaning."""
    out: list[Line] = []
    for ln in lines:
        if out and ln.text == out[-1].text and len(ln.text) >= 3:
            continue
        # a short label line followed by a line that starts with that same label
        if out and len(out[-1].text) <= 40 and ln.text.startswith(out[-1].text + " "):
            out.pop()
        out.append(ln)
    return out


def _continues_heading(head: Line, nxt: Line, body: float) -> bool:
    """Is `nxt` the wrapped second line of the heading `head`?

    Same weight and (at least) the same size as the heading, so ordinary body
    text never qualifies, and not itself the start of another numbered section.
    """
    return (
        nxt.bold == head.bold
        and head.size - 0.3 <= nxt.size < body * 1.5
        and not SECTION_RE.match(nxt.text)
        and len(nxt.text.split()) <= 12
    )


SUMMARY_RE = re.compile(r"^summary\s*$", re.I)


def split_sections(lines: list[Line], toc: dict[str, str] | None = None) -> list[tuple[str, list[Line]]]:
    toc = toc or {}
    body = body_font_size(lines)
    sections: list[tuple[str, list[Line]]] = []
    title, buf = "Introduction", []
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if STOP_RE.match(line.text) and (line.bold or line.size >= body):
            break  # end-of-chapter exercises are not study text
        if SUMMARY_RE.match(line.text) and (line.bold or line.size >= body):
            if buf:
                sections.append((title, buf))
            title, buf = "Summary", []
            continue
        m = is_heading(line, body)
        if not m and line.size >= body * 1.5:
            continue  # chapter title / unit banner: already stored as chapter_title
        if m:
            if buf:
                sections.append((title, buf))
            num, name = m.group(1).rstrip("."), m.group(2)
            while i < len(lines) and _continues_heading(line, lines[i], body):
                name += " " + lines[i].text  # heading wrapped onto a second line
                i += 1
            name = _collapse_repeat(name, section_num=num)
            # Big headings are often set in a small-caps font with the spaces lost
            # ("WHATISA CELL?"). The contents list has the clean version: use it
            # when it is the same text once spaces and case are ignored.
            if num in toc and _squash(toc[num]) == _squash(name):
                title = f"{num} {toc[num]}"
            else:
                title = f"{num} {name}"
            buf = []
            continue
        buf.append(line)
    if buf:
        sections.append((title, buf))
    return sections


# ---------------------------------------------------------------- chunking

def words_with_pages(lines: list[Line]) -> list[tuple[str, int]]:
    words: list[tuple[str, int]] = []
    for line in lines:
        for i, w in enumerate(line.text.split()):
            # Re-join words hyphenated across a line break: "photo-" + "synthesis"
            if i == 0 and words and words[-1][0].endswith("-") and w[:1].islower():
                prev, page = words.pop()
                words.append((prev[:-1] + w, page))
            else:
                words.append((w, line.page))
    return words


def chunk_section(words: list[tuple[str, int]]) -> list[tuple[int, str]]:
    """Return (page, text) chunks, preferring to cut at sentence ends."""
    chunks: list[tuple[int, str]] = []
    start = 0
    prev_end = 0
    while start < len(words):
        end = min(start + MAX_WORDS, len(words))
        if end < len(words):
            # Look back for a sentence end in the last ~third of the window.
            for j in range(end, start + int(MAX_WORDS * 0.6), -1):
                if words[j - 1][0].endswith((".", "?", "!")):
                    end = j
                    break
        piece = words[start:end]
        # Count only the words this piece adds: after the first chunk every piece starts with
        # OVERLAP_WORDS repeated words, so len(piece) is never below MIN_WORDS and a short tail
        # would become a near-duplicate chunk of the previous one.
        if chunks and end - prev_end < MIN_WORDS:
            # Append only the non-overlapping tail so overlap words are not duplicated.
            tail = " ".join(w for w, _ in words[prev_end:end])
            if tail:
                page, prev = chunks.pop()
                chunks.append((page, prev + " " + tail))
        else:
            text = " ".join(w for w, _ in piece)
            chunks.append((piece[0][1], text))
        if end >= len(words):
            break
        prev_end = end
        start = max(end - OVERLAP_WORDS, start + 1)
    return chunks


def alpha_ratio(text: str) -> float:
    """Fraction of non-space characters that are letters.

    Catches chunks dominated by garbled equations: PDF text extraction can
    scramble formulas (fractions, superscripts, symbols) into nonsense like
    "2 1 5 4 2 2 R M G v 2/1 5 3 2 R M G v", where real letters are a small
    minority among digits and symbols. Ordinary prose, even NEET-dense with
    chemical formulas or numbers, stays well above this.
    """
    stripped = re.sub(r"\s+", "", text)
    if not stripped:
        return 0.0
    return sum(c.isalpha() for c in stripped) / len(stripped)


MIN_ALPHA_RATIO = 0.45


def build_chunks(entry: dict, pdf_path: Path) -> tuple[list[Chunk], list[tuple[str, int, float, str]]]:
    """Returns (chunks, dropped_items). Dropped items are (section_title, page, alpha_ratio, preview)
    for chunks dominated by garbled equation text rather than usable prose."""
    lines, toc = extract_lines(pdf_path, entry.get("page_start"))
    out: list[Chunk] = []
    dropped: list[tuple[str, int, float, str]] = []
    for section_title, section_lines in split_sections(lines, toc):
        for page, text in chunk_section(words_with_pages(dedupe_lines(section_lines))):
            ratio = alpha_ratio(text)
            if ratio < MIN_ALPHA_RATIO:
                dropped.append((section_title, page, ratio, text[:120]))
                continue
            out.append(
                Chunk(
                    subject=entry["subject"],
                    class_level=entry["class_level"],
                    chapter_code=entry["chapter_code"],
                    chapter_title=entry["chapter_title"],
                    section_title=section_title,
                    page_number=page,
                    chunk_index=len(out),
                    content=text,
                )
            )
    return out, dropped


def embedding_text(c: Chunk) -> str:
    # Chapter and section context helps retrieval; the stored content stays clean.
    return f"{c.chapter_title} > {c.section_title}\n{c.content}"


# ---------------------------------------------------------------- database

def store(conn, chunks: list[Chunk], vectors: list[list[float]], chapter_code: str) -> None:
    from app.services.embeddings import to_pgvector

    rows = [
        (
            c.subject, c.class_level, c.chapter_code, c.chapter_title, c.section_title,
            c.page_number, c.chunk_index, c.content, to_pgvector(v), settings.embedding_model,
        )
        for c, v in zip(chunks, vectors)
    ]
    with conn.transaction():
        conn.execute("DELETE FROM ncert_chunks WHERE chapter_code = %s", (chapter_code,))
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO ncert_chunks
                    (subject, class_level, chapter_code, chapter_title, section_title,
                     page_number, chunk_index, content, embedding, embedding_model)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::vector, %s)
                """,
                rows,
            )


def check_model_consistency(conn, allow_mixed: bool) -> None:
    others = conn.execute(
        "SELECT DISTINCT embedding_model FROM ncert_chunks "
        "WHERE embedding_model IS NOT NULL AND embedding_model <> %s",
        (settings.embedding_model,),
    ).fetchall()
    if others and not allow_mixed:
        names = ", ".join(r[0] for r in others)
        sys.exit(
            f"The database already has vectors from: {names}. You are embedding with "
            f"{settings.embedding_model}. Mixing models breaks retrieval. Re-ingest everything "
            f"with one model (TRUNCATE ncert_chunks first), or pass --allow-mixed if you know why."
        )


def apply_migrations(conn) -> None:
    for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
        conn.execute(sql_file.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--subject", choices=["biology", "chemistry", "physics"])
    ap.add_argument("--chapter", help="chapter_code from the manifest, e.g. kebo101")
    ap.add_argument("--dry-run", action="store_true", help="parse and chunk only; write a preview file")
    ap.add_argument("--show-dropped", action="store_true", help="print details of chunks dropped by alpha_ratio")
    ap.add_argument("--allow-mixed", action="store_true", help="allow vectors from different models")
    args = ap.parse_args()

    if not MANIFEST.exists():
        sys.exit("No manifest found. Run: uv run python scripts/build_manifest.py")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    docs_root = Path(settings.docs_root)

    entries = [e for e in manifest["chapters"] if e.get("include", True)]
    if args.subject:
        entries = [e for e in entries if e["subject"] == args.subject]
    if args.chapter:
        entries = [e for e in entries if e["chapter_code"] == args.chapter.lower()]
    if not entries:
        sys.exit("No chapters match those filters.")

    total, t0 = 0, time.time()
    with contextlib.ExitStack() as stack:
        conn = None
        preview = None
        if not args.dry_run:
            import psycopg
            from app.services.embeddings import embed_documents  # noqa: F401  (fail early if broken)

            conn = stack.enter_context(psycopg.connect(settings.database_url, autocommit=True))
            apply_migrations(conn)
            check_model_consistency(conn, args.allow_mixed)
        else:
            PREVIEW.parent.mkdir(parents=True, exist_ok=True)
            preview = stack.enter_context(PREVIEW.open("w", encoding="utf-8"))

        for n, entry in enumerate(entries, start=1):
            pdf_path = docs_root / entry["file"]
            if not pdf_path.exists():
                print(f"[{n}/{len(entries)}] {entry['chapter_code']}: MISSING {pdf_path}")
                continue
            chunks, dropped = build_chunks(entry, pdf_path)
            sections = len({c.section_title for c in chunks})
            label = f"[{n}/{len(entries)}] {entry['chapter_code']} {entry['chapter_title'][:40]!r}"
            drop_note = f", dropped {len(dropped)} low-alpha" if dropped else ""
            if not chunks:
                print(f"{label}: no text found (scanned PDF? needs OCR){drop_note}")
                continue

            if args.dry_run:
                for c in chunks:
                    preview.write(json.dumps(asdict(c), ensure_ascii=False) + "\n")
                print(f"{label}: {len(chunks)} chunks, {sections} sections{drop_note}")
            else:
                from app.services.embeddings import embed_documents

                vectors = embed_documents([embedding_text(c) for c in chunks])
                store(conn, chunks, vectors, entry["chapter_code"])
                print(f"{label}: stored {len(chunks)} chunks, {sections} sections{drop_note}")

            if dropped and (args.show_dropped or args.dry_run):
                for sec, pg, ratio, snippet in dropped:
                    print(f"    - dropped p.{pg} ({sec}) alpha={ratio:.2f}: {snippet!r}")
            total += len(chunks)

    print(f"\nDone: {total} chunks from {len(entries)} chapters in {time.time() - t0:.0f}s")
    if args.dry_run:
        print(f"Preview written to {PREVIEW.relative_to(ROOT)} - open it and check sections and pages.")


if __name__ == "__main__":
    main()
