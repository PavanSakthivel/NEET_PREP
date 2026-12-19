"""Check every quote in the Track C reaction table against the NCERT chapter PDFs.

Each chapter is parsed with the SAME functions as ingestion (extract_lines, split_sections,
dedupe_lines), so the page numbers and section titles found here are the ones stored on the
chunks in the database. A quote is matched after `squash` (lowercase alphanumerics only), which
makes it immune to PDF line breaks, hyphenation and quote/dash variants.

  uv run python scripts/verify_reactions.py            # fail if a quote is missing or a page/section drifted
  uv run python scripts/verify_reactions.py --fix      # write the found page and section into the YAML
  uv run python scripts/verify_reactions.py --docs-root D:/NEET_CHATBOT_DOCS

Exit status is 1 if any quote is missing, ambiguous or (without --fix) out of date.
"""
from __future__ import annotations

import argparse
import bisect
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.tracks.concept_table import TABLE_PATH, Reaction, squash  # noqa: E402
from scripts.ingest_ncert import dedupe_lines, extract_lines, split_sections  # noqa: E402

MANIFEST = ROOT / "data" / "ncert" / "manifest.json"


@dataclass
class ChapterText:
    """Squashed chapter text with, for each character, the printed page and section title."""

    text: str
    starts: list[int]  # character offset where each run (one line) starts
    pages: list[int]
    sections: list[str]

    def locate(self, offset: int) -> tuple[int, str]:
        i = bisect.bisect_right(self.starts, offset) - 1
        return self.pages[i], self.sections[i]


def load_chapter(entry: dict, docs_root: Path) -> ChapterText:
    lines, toc = extract_lines(docs_root / entry["file"], entry.get("page_start"))
    parts: list[str] = []
    starts: list[int] = []
    pages: list[int] = []
    sections: list[str] = []
    pos = 0
    for title, section_lines in split_sections(lines, toc):
        for line in dedupe_lines(section_lines):
            s = squash(line.text)
            if not s:
                continue
            starts.append(pos)
            pages.append(line.page)
            sections.append(title)
            parts.append(s)
            pos += len(s)
    return ChapterText("".join(parts), starts, pages, sections)


def find_quote(ch: ChapterText, quote: str) -> tuple[str, tuple[int, str] | None, int]:
    """Return (status, (page, section) of the quote's first character, count)."""
    needle = squash(quote)
    first = ch.text.find(needle)
    if first == -1:
        return "missing", None, 0
    count = ch.text.count(needle)
    return ("ok" if count == 1 else "ambiguous"), ch.locate(first), count


def read_header(path: Path) -> str:
    header = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            header.append(line)
        else:
            break
    return "\n".join(header).rstrip() + "\n\n"


def dump_rows(rows: list[dict]) -> str:
    chunks = [
        yaml.safe_dump([r], sort_keys=False, allow_unicode=True, width=10_000).rstrip()
        for r in rows
    ]
    return "\n\n".join(chunks) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--table", type=Path, default=TABLE_PATH)
    ap.add_argument("--docs-root", type=Path, default=settings.docs_root)
    ap.add_argument("--fix", action="store_true", help="write found page/section into the table")
    args = ap.parse_args()

    manifest = {c["chapter_code"]: c for c in json.loads(MANIFEST.read_text("utf-8"))["chapters"]}
    raw_rows = yaml.safe_load(args.table.read_text(encoding="utf-8"))
    rows = [Reaction.model_validate(r) for r in raw_rows]  # schema check first

    chapters: dict[str, ChapterText] = {}
    problems = drift = checked = 0
    for raw, row in zip(raw_rows, rows, strict=True):
        targets = [("source", raw["source"])] + [
            (f"extra_sources[{i}]", s) for i, s in enumerate(raw.get("extra_sources") or [])
        ]
        for label, src in targets:
            code = src["chapter"]
            if code not in manifest:
                print(f"FAIL {row.id} {label}: unknown chapter {code}")
                problems += 1
                continue
            if code not in chapters:
                pdf = args.docs_root / manifest[code]["file"]
                if not pdf.exists():
                    print(f"FAIL cannot read {pdf} (set --docs-root)")
                    return 1
                chapters[code] = load_chapter(manifest[code], args.docs_root)
            status, where, count = find_quote(chapters[code], src["quote"])
            checked += 1
            if status == "missing":
                print(f"FAIL {row.id} {label}: quote not found in {code}: {src['quote'][:70]!r}")
                problems += 1
                continue
            if status == "ambiguous":
                print(f"FAIL {row.id} {label}: quote occurs {count} times in {code}; lengthen it")
                problems += 1
                continue
            page, section = where
            if (src.get("page"), src.get("section")) != (page, section):
                drift += 1
                print(
                    f"{'FIX ' if args.fix else 'DRIFT'} {row.id} {label}: "
                    f"p.{src.get('page')} {src.get('section')!r} -> p.{page} {section!r}"
                )
                if args.fix:
                    src["page"], src["section"] = page, section

    if args.fix and drift:
        args.table.write_text(read_header(args.table) + dump_rows(raw_rows), encoding="utf-8")
    verified = sum(r.verified for r in rows)
    print(
        f"\n{len(rows)} rows, {checked} quotes checked, {problems} problems, "
        f"{drift} page/section {'fixed' if args.fix else 'mismatches'}; "
        f"{verified}/{len(rows)} rows marked verified by a reviewer."
    )
    return 1 if problems or (drift and not args.fix) else 0


if __name__ == "__main__":
    sys.exit(main())
