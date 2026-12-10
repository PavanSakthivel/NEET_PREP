"""Unit tests for the Track A answer layer (app/tracks/recall.py). No DB or Ollama needed:
the LLM and the retriever are replaced by fakes.

Run: uv run python -m unittest tests.test_answer -v
"""
from __future__ import annotations

import json
import unittest
from decimal import Decimal

from app.tracks import recall as R
from scripts.eval_answers import (
    extract_stem_and_options,
    grade_result,
    parse_answer_letter,
)

OPTS = {"A": "algae", "B": "fungi", "C": "angiosperms", "D": "gymnosperms"}


def passage(i: int, subject: str = "biology", score: float = 0.03) -> dict:
    return {
        "chunk_id": i, "subject": subject, "class_level": 11, "chapter_code": "kebo103",
        "chapter_title": "Plant Kingdom", "section_title": f"3.{i} Sec", "page_number": 30 + i,
        "content": f"passage text {i}", "score": score,
    }


class FakeLLM:
    model = "fake"

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []

    def chat(self, messages, *, json_mode=False, temperature=0.1, json_schema=None):
        self.calls.append({"messages": messages, "json_schema": json_schema})
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def payload(**kw) -> str:
    base = {"answer": "because", "selected_option": "C", "cited_passages": [1], "covered": True}
    base.update(kw)
    return json.dumps(base)


def run(reply, options=OPTS, question="Double fertilisation is exhibited by", subject=None, passages=None, k=5):
    pas = passages if passages is not None else [passage(i) for i in range(1, 6)]
    seen = {}

    def retriever(conn, q, subject=None, k=5):
        seen.update(q=q, subject=subject, k=k)
        return pas

    llm = reply if isinstance(reply, FakeLLM) else FakeLLM(reply)
    res = R.answer_question(None, question, options=options, subject=subject, k=k, llm=llm, retriever=retriever)
    return res, llm, seen


class QueryTests(unittest.TestCase):
    def test_search_query_has_all_options_and_no_labels(self):
        q = R.build_search_query("Stem?", OPTS)
        self.assertEqual(q, "Stem? algae / fungi / angiosperms / gymnosperms")

    def test_prompt_keeps_labels(self):
        self.assertIn("(C) angiosperms", R.format_prompt_question("Stem?", OPTS))

    def test_strip_labels_keeps_text(self):
        self.assertEqual(R.strip_option_labels("Which? (A) foo (B) bar"), "Which? foo bar")

    def test_assertion_label_not_stripped(self):
        self.assertEqual(R.strip_option_labels("Assertion (A): x is true"), "Assertion (A): x is true")

    def test_multi_statement_stem_labels_preserved(self):
        raw = "Select correct: A. Statement one. B. Statement two. (A) A only (B) B only"
        cleaned = R.strip_option_labels(raw)
        self.assertIn("A. Statement one.", cleaned)
        self.assertIn("B. Statement two.", cleaned)
        self.assertNotIn("(A)", cleaned)
        self.assertIn("A only", cleaned)

    def test_is_mcq_avoids_single_parenthetical_false_positives(self):
        self.assertFalse(R._is_mcq("Explain Vitamin (A) deficiency.", None))
        self.assertFalse(R._is_mcq("Assertion (A): DNA is genetic material.", None))
        self.assertTrue(R._is_mcq("Which? (A) foo (B) bar (C) baz (D) qux", None))
        self.assertTrue(R._is_mcq("Which?", OPTS))


class AnswerTests(unittest.TestCase):
    def test_happy_path(self):
        res, llm, _ = run(payload())
        self.assertTrue(res.covered)
        self.assertEqual(res.selected_option, "C")
        self.assertEqual([c.passage_num for c in res.citations], [1])
        self.assertIsNone(res.warning)
        self.assertIsNotNone(llm.calls[0]["json_schema"])

    def test_option_letter_normalised(self):
        res, _, _ = run(payload(selected_option="(c)"))
        self.assertEqual(res.selected_option, "C")

    def test_bad_option_text_keeps_covered_but_warns(self):
        res, _, _ = run(payload(selected_option="angiosperms"))
        self.assertTrue(res.covered)
        self.assertIsNone(res.selected_option)
        self.assertIn("option letter", res.warning)

    def test_invalid_and_duplicate_citations_dropped(self):
        res, _, _ = run(payload(cited_passages=[2, 9, 2, 0]))
        self.assertEqual([c.passage_num for c in res.citations], [2])

    def test_uncited_answer_is_not_covered(self):
        res, _, _ = run(payload(cited_passages=[99]))
        self.assertFalse(res.covered)
        self.assertEqual(res.answer, R.NOT_COVERED_MSG)
        self.assertIsNone(res.selected_option)
        self.assertIn("without citing", res.warning)

    def test_model_says_not_covered(self):
        res, _, _ = run(payload(covered=False, selected_option=None, cited_passages=[], answer=""))
        self.assertFalse(res.covered)
        self.assertEqual(res.answer, R.NOT_COVERED_MSG)

    def test_fenced_json_accepted(self):
        res, _, _ = run("```json\n" + payload(selected_option="D", cited_passages=[3]) + "\n```")
        self.assertEqual(res.selected_option, "D")

    def test_retry_then_success(self):
        llm = FakeLLM("not json", payload())
        res, llm, _ = run(llm)
        self.assertTrue(res.covered)
        self.assertEqual(len(llm.calls), 2)

    def test_invalid_json_twice(self):
        res, llm, _ = run("garbage")
        self.assertFalse(res.covered)
        self.assertFalse(res.valid_json)
        self.assertEqual(res.answer, R.ERROR_MSG)
        self.assertEqual(len(llm.calls), 2)

    def test_no_passages(self):
        res, llm, _ = run(payload(), passages=[])
        self.assertFalse(res.covered)
        self.assertEqual(llm.calls, [])

    def test_open_question_has_no_option(self):
        res, _, _ = run(payload(selected_option="B"), options=None, question="What is binomial nomenclature?")
        self.assertTrue(res.covered)
        self.assertIsNone(res.selected_option)

    def test_crunch_mode_uses_bullet_prompt(self):
        llm = FakeLLM(payload(selected_option=None))
        R.answer_question(
            None,
            "What is binomial nomenclature?",
            mode="crunch",
            llm=llm,
            retriever=lambda conn, q, **kw: [passage(1)],
        )
        self.assertIn("bullet", llm.calls[0]["messages"][0]["content"].lower())


class SubjectTests(unittest.TestCase):
    def test_subject_is_never_a_hard_filter(self):
        _, _, seen = run(payload(), subject="physics")
        self.assertIsNone(seen["subject"])
        self.assertEqual(seen["k"], 5 * R.POOL_MULTIPLIER)

    def test_no_subject_fetches_exactly_k(self):
        _, _, seen = run(payload())
        self.assertEqual(seen["k"], 5)

    def test_soft_boost_reorders_and_handles_decimal_scores(self):
        pool = [passage(1, "biology", Decimal("0.0300")), passage(2, "physics", Decimal("0.0290"))]
        out = R._boost_subject(pool, "physics", 2)
        self.assertEqual([p["chunk_id"] for p in out], [2, 1])

    def test_boost_does_not_hide_a_much_better_hit(self):
        pool = [passage(1, "biology", 0.0328), passage(2, "physics", 0.0143)]
        out = R._boost_subject(pool, "physics", 2)
        self.assertEqual(out[0]["chunk_id"], 1)

    def test_boost_truncates_to_k(self):
        pool = [passage(i, "biology", 0.03 - i * 0.001) for i in range(1, 8)]
        self.assertEqual(len(R._boost_subject(pool, "physics", 3)), 3)


class EvalAnswersHelperTests(unittest.TestCase):
    def test_parse_answer_letter(self):
        self.assertEqual(parse_answer_letter("(C) angiosperms"), "C")
        self.assertEqual(parse_answer_letter("b"), "B")
        self.assertIsNone(parse_answer_letter(""))

    def test_extract_stem_and_options(self):
        row = {
            "question": "Double fertilisation is exhibited by algae / fungi / angiosperms / gymnosperms.",
            "opt_a": "algae",
            "opt_b": "fungi",
            "opt_c": "angiosperms",
            "opt_d": "gymnosperms.",
        }
        stem, opts = extract_stem_and_options(row)
        self.assertEqual(stem, "Double fertilisation is exhibited by")
        self.assertEqual(opts["C"], "angiosperms")

    def test_grade_result_verdicts_and_gold_citation(self):
        row = {
            "id": "pyq2017-neet2017-q40",
            "subject": "biology",
            "chapter_code": "kebo103",
            "page": "31",
            "section": "3.1 Sec",
            "also_ok": "lebo101:18",
            "answer": "(C) angiosperms",
        }
        res_ok, _, _ = run(payload(selected_option="C", cited_passages=[1]))
        g_ok = grade_result(res_ok, row)
        self.assertEqual(g_ok["verdict"], "correct")
        self.assertTrue(g_ok["cited_gold"])

        res_err, _, _ = run("not json")
        g_err = grade_result(res_err, row)
        self.assertEqual(g_err["verdict"], "error")
        self.assertFalse(g_err["valid_json"])

        res_abs, _, _ = run(payload(covered=False, selected_option=None, cited_passages=[]))
        self.assertEqual(grade_result(res_abs, row)["verdict"], "abstained")


if __name__ == "__main__":
    unittest.main()
