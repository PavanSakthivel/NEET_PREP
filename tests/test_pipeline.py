"""Unit tests for NCERT ingestion, embeddings, retrieval SQL, and evaluation."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittest import mock

from app.services.embeddings import _prefixes, to_pgvector
from app.services.retrieval import HYBRID_SQL, hybrid_search
from scripts import ingest_ncert
from scripts.eval_retrieval import first_rank
from scripts.ingest_ncert import (
    SECTION_RE,
    Line,
    extract_lines,
    _collapse_repeat,
    _decode_shifted,
    _repair_control_chars,
    chunk_section,
    split_sections,
)


class TestShiftedFontDecoding(unittest.TestCase):
    def test_full_shift_kech202(self) -> None:
        raw = "tKH QDPLQJ RI WKH RUJDQLF FRPSRXQGV\x11 \x0bdna\x0c"
        self.assertEqual(
            _decode_shifted(raw, mode="full"),
            "The naming of the organic compounds. (DNA)",
        )

    def test_partial_shift_kech104_preserves_lowercase(self) -> None:
        raw = "indeSendent atom in nature\x0f e[FeSt noble gases\x11 +oweYer\x0f"
        self.assertEqual(
            _decode_shifted(raw, mode="partial"),
            "independent atom in nature, except noble gases. However,",
        )

    def test_partial_shift_preserves_subscript_digit_and_decodes_shifted_subscripts(self) -> None:
        # Subscript '2' in BeF2 is unshifted; subscript '\x16' in NH3 is shifted '3'.
        self.assertEqual(_decode_shifted("%e)", mode="partial"), "BeF")
        self.assertEqual(_decode_shifted("2", mode="partial", is_subscript=True), "2")
        self.assertEqual(_decode_shifted("\x16", mode="partial", is_subscript=True), "3")
        # Non-subscript '2' at start of a word is shifted 'O' ("Obviously").
        self.assertEqual(_decode_shifted("2bYiously", mode="partial", is_subscript=False), "Obviously")
        # Real parentheses (both 0x0b/0x0c and balanced '(g)') must stay parentheses.
        self.assertEqual(_decode_shifted("H2\x0bg\x0c, H2(g), and (leFtron", mode="partial"), "H2(g), H2(g), and Electron")

    def test_repair_control_chars_leaves_normal_ascii_untouched(self) -> None:
        self.assertEqual(_repair_control_chars("and so on\x11 \x0b1\x0c"), "and so on. (1)")
        self.assertEqual(_repair_control_chars("Normal H2O, CO2 (pH = 7)."), "Normal H2O, CO2 (pH = 7).")


class TestSectionsAndChunking(unittest.TestCase):
    def test_summary_kept_and_exercises_stopped(self) -> None:
        lines = [
            Line("1.1 First Section", size=12.0, bold=True, page=1),
            Line("This is a regular body paragraph with enough words to establish body font size.", size=10.0, bold=False, page=1),
            Line("Summary", size=12.0, bold=True, page=2),
            Line("High yield NCERT summary revision bullet point with sufficient length.", size=10.0, bold=False, page=2),
            Line("Exercises", size=12.0, bold=True, page=3),
            Line("1.1 What is an exercise question that should be excluded?", size=10.0, bold=False, page=3),
        ]
        sections = split_sections(lines)
        titles = [t for t, _ in sections]
        self.assertEqual(titles, ["1.1 First Section", "Summary"])
        self.assertIn("High yield", sections[1][1][0].text)

    def test_chunk_section_sentence_cut_and_short_merge(self) -> None:
        # 330 words total: expect sentence boundary cut + overlap without tiny trailing stub.
        words = [(f"word{i}." if i % 20 == 19 else f"word{i}", 10 + i // 100) for i in range(330)]
        chunks = chunk_section(words)
        # The cut lands at word 320, leaving 10 new words: merged, not a near-duplicate chunk.
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0][0], 10)
        self.assertEqual(len(chunks[0][1].split()), 330)

    def test_chunk_section_short_tail_merges_with_default_overlap(self) -> None:
        # Regression: with the default 40-word overlap a 21-word tail used to become its own
        # 61-word chunk that was two-thirds a copy of the previous chunk.
        words = [(f"w{i}.", 1) for i in range(341)]
        chunks = chunk_section(words)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0][1].split()[-1], "w340.")

    def test_chunk_section_long_tail_keeps_its_own_chunk(self) -> None:
        words = [(f"w{i}.", 1) for i in range(400)]
        chunks = chunk_section(words)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[1][1].split()[0], "w280.")  # 40-word overlap kept

    def test_chunk_section_short_merge_does_not_duplicate_overlap(self) -> None:
        # When OVERLAP_WORDS < MIN_WORDS, a short tail merges only non-overlapping words.
        words = [(f"w{i}.", 1) for i in range(330)]
        with mock.patch.object(ingest_ncert, "OVERLAP_WORDS", 5):
            chunks = chunk_section(words)
        self.assertEqual(len(chunks), 1)
        tokens = chunks[0][1].split()
        self.assertEqual(len(tokens), 330)
        self.assertEqual(tokens[-1], "w329.")


class TestEmbeddingsAndRetrieval(unittest.TestCase):
    def test_prefixes_exclude_bge_m3(self) -> None:
        self.assertEqual(_prefixes("nomic-embed-text"), ("search_document: ", "search_query: "))
        self.assertNotEqual(_prefixes("bge-large-en-v1.5")[1], "")
        self.assertEqual(_prefixes("bge-m3"), ("", ""))

    def test_pgvector_literal(self) -> None:
        self.assertEqual(to_pgvector([0.5, -1.25]), "[0.5000000,-1.2500000]")

    def test_hybrid_sql_guards_present(self) -> None:
        self.assertIn("embedding IS NOT NULL", HYBRID_SQL)
        self.assertIn("embedding_model", HYBRID_SQL)
        self.assertIn("tsvector_to_array", HYBRID_SQL)
        self.assertIn("ts_rank(c.content_tsv, t.term_tsq, 32)", HYBRID_SQL)

    def test_hybrid_search_pool_floor_and_ef_search_restore(self) -> None:
        executed: list[tuple[str, object]] = []

        class FakeCursor:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def execute(self, sql, params=None):
                executed.append((sql, params))
                return self

            def fetchone(self):
                return {"val": "40"}

            def fetchall(self):
                return []

        class FakeConn:
            autocommit = False

            def cursor(self, **kw):
                return FakeCursor()

        hybrid_search(FakeConn(), "test query", subject="physics", k=45, pool=30, qvec_override=[0.1, 0.2])
        # Pool must be raised to at least k (45), and ef_search must be widened then restored to 40.
        set_calls = [p for sql, p in executed if "set_config('hnsw.ef_search'" in sql]
        self.assertEqual(set_calls, [("180",), ("40",)])
        main_params = next(p for sql, p in executed if "WITH q_terms" in sql)
        self.assertEqual(main_params["pool"], 45)


class TestEvalFirstRank(unittest.TestCase):
    def test_null_section_title_does_not_crash(self) -> None:
        gold = {"chapter_code": "kebo101", "page": "4", "section": "1.1 Diversity"}
        results = [
            {"chapter_code": "kebo101", "page_number": 9, "section_title": None},
            {"chapter_code": "kebo101", "page_number": 5, "section_title": None},
        ]
        self.assertEqual(first_rank(results, gold, strict=True), 2)
        self.assertEqual(first_rank(results, gold, strict=False), 1)

    def test_same_section_matches_across_pages(self) -> None:
        gold = {"chapter_code": "kebo101", "page": "4", "section": "1.1 Diversity"}
        results = [{"chapter_code": "kebo101", "page_number": 8, "section_title": "1.1 DIVERSITY"}]
        self.assertEqual(first_rank(results, gold, strict=True), 1)


class TestAlsoOkLocations(unittest.TestCase):
    RESULTS = [
        {"chapter_code": "kech203", "page_number": 316, "section_title": "9.4.4 Properties"},
        {"chapter_code": "lech203", "page_number": 231, "section_title": "8.2.1 Preparation"},
    ]
    GOLD = {"chapter_code": "lech203", "page": "231", "section": "8.2.1 Preparation", "also_ok": ""}

    def test_main_location_only(self) -> None:
        self.assertEqual(first_rank(self.RESULTS, dict(self.GOLD), strict=True), 2)

    def test_alternative_ranked_higher_wins(self) -> None:
        gold = dict(self.GOLD, also_ok="kech203:316")
        self.assertEqual(first_rank(self.RESULTS, gold, strict=True), 1)

    def test_main_ranked_higher_wins(self) -> None:
        gold = dict(self.GOLD, chapter_code="kech203", page="316", section="", also_ok="lech203:231")
        self.assertEqual(first_rank(self.RESULTS, gold, strict=True), 1)

    def test_alternative_on_wrong_page_ignored(self) -> None:
        gold = dict(self.GOLD, also_ok="kech203:100")
        self.assertEqual(first_rank(self.RESULTS, gold, strict=True), 2)

    def test_alternative_without_page_matches_any_page(self) -> None:
        gold = dict(self.GOLD, also_ok="kech203")
        self.assertEqual(first_rank(self.RESULTS, gold, strict=True), 1)

    def test_codes_are_case_insensitive(self) -> None:
        gold = dict(self.GOLD, chapter_code="LECH203", also_ok="KECH203:316")
        self.assertEqual(first_rank(self.RESULTS, gold, strict=True), 1)
        gold = dict(self.GOLD, chapter_code="LECH203")
        self.assertEqual(first_rank(self.RESULTS, gold, strict=True), 2)


class TestHeadingCleanup(unittest.TestCase):
    def test_calculation_line_is_not_a_heading(self) -> None:
        self.assertIsNone(SECTION_RE.match("3.30 ×103 mol NH3 (g) ×17 0 . g NH g"))
        self.assertIsNotNone(SECTION_RE.match("4.4 Some Important Compounds of Transition Elements"))

    def test_fake_bold_heading_is_extracted_once(self) -> None:
        import tempfile

        import pymupdf

        doc = pymupdf.open()
        page = doc.new_page(width=595, height=842)
        # Heading drawn three times with sub-point offsets (fake bold), then body text.
        for dx, dy in [(0, 0), (0.4, 0), (0, 0.4)]:
            page.insert_text((60 + dx, 200 + dy), "4.4 Some Important Compounds", fontsize=14)
        body = "Transition metals form many important compounds with oxygen and halogens in nature."
        for i in range(12):
            page.insert_text((60, 240 + 16 * i), body, fontsize=10)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fake_bold.pdf"
            doc.save(path)
            doc.close()
            lines, _toc = extract_lines(path)
        headings = [ln.text for ln in lines if "Important Compounds" in ln.text]
        self.assertEqual(headings, ["4.4 Some Important Compounds"])

    def test_word_level_fake_bold_spans_are_deduplicated(self) -> None:
        import tempfile

        import pymupdf

        doc = pymupdf.open()
        page = doc.new_page(width=595, height=842)
        for word, base_x in [("4.4", 60), ("Some", 85), ("Important", 130), ("Compounds", 210)]:
            for dx in (0.0, 0.15, 0.30, 0.45):
                page.insert_text((base_x + dx, 200), word, fontsize=14)
        body = "Transition metals form many important compounds with oxygen and halogens in nature."
        for i in range(12):
            page.insert_text((60, 240 + 16 * i), body, fontsize=10)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fake_bold_words.pdf"
            doc.save(path)
            doc.close()
            lines, _toc = extract_lines(path)
        joined = " ".join(ln.text for ln in lines[:4])
        self.assertIn("4.4", joined)
        self.assertEqual(joined.count("Some"), 1)
        self.assertEqual(joined.count("Important"), 1)
        self.assertEqual(joined.count("Compounds"), 1)

    def test_collapse_repeat_handles_real_ncert_fake_bold_headings(self) -> None:
        self.assertEqual(
            _collapse_repeat(
                "Some Some Important Important Important Important Important "
                "Compounds of Compounds of Compounds of Compounds of Compounds of "
                "Transition Transition Transition Transition Transition Elements Elements Elements"
            ),
            "Some Important Compounds of Transition Elements",
        )
        self.assertEqual(
            _collapse_repeat(
                "9.10 .10 .10 .10 .10 Importance Importance Importance "
                "ofofofofof Diazonium Diazonium Salts in Salts in Synthesis Synthesis"
            ),
            "9.10 Importance of Diazonium Salts in Synthesis",
        )
        self.assertEqual(
            _collapse_repeat(
                "14.2.1 Respiratory Volumes and Respiratory V olumes and olumes and olumes and "
                "Capacities Capacities Capacities"
            ),
            "14.2.1 Respiratory Volumes and Capacities",
        )


if __name__ == "__main__":
    unittest.main()
