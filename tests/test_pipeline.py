"""Unit tests for NCERT ingestion, embeddings, retrieval SQL, and evaluation."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.embeddings import _prefixes, to_pgvector
from app.services.retrieval import HYBRID_SQL
from scripts.eval_retrieval import first_rank
from scripts.ingest_ncert import (
    Line,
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
        self.assertEqual(len(chunks), 2)
        self.assertTrue(chunks[0][1].endswith("."))
        self.assertEqual(chunks[0][0], 10)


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


if __name__ == "__main__":
    unittest.main()
