"""Unit tests for the Track A answer layer (app/tracks/recall.py). No DB or Ollama needed:
the LLM and the retriever are replaced by fakes.

Run: uv run python -m unittest tests.test_answer -v
"""
from __future__ import annotations

import json
import unittest
from decimal import Decimal
from unittest.mock import patch

from app.tracks import recall as R
from app.tracks.numerical import is_numerical_question
from scripts.eval_answers import (
    extract_stem_and_options,
    grade_result,
    parse_answer_letter,
)
from scripts.eval_refusals import classify_refusal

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

    def chat(self, messages, *, json_mode=False, temperature=0.1, seed=None, json_schema=None):
        self.calls.append({
            "messages": messages,
            "json_schema": json_schema,
            "temperature": temperature,
            "seed": seed,
        })
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def payload(**kw) -> str:
    base = {"reasoning": "checked", "answer": "because", "selected_option": "3", "cited_passages": [1], "covered": True}
    base.update(kw)
    return json.dumps(base)


def run(reply, options=OPTS, question="Double fertilisation is exhibited by", subject=None, passages=None, k=5,
        reasoning=False, temperature=0.1, seed=None):
    pas = passages if passages is not None else [passage(i) for i in range(1, 6)]
    seen = {}

    def retriever(conn, q, subject=None, k=5):
        seen.update(q=q, subject=subject, k=k)
        return pas

    llm = reply if isinstance(reply, FakeLLM) else FakeLLM(reply)
    res = R.answer_question(
        None, question, options=options, subject=subject, k=k, llm=llm, retriever=retriever,
        reasoning=reasoning, temperature=temperature, seed=seed,
    )
    return res, llm, seen


class AnswerLimitTests(unittest.TestCase):
    def limit(self, n):
        return patch.object(R.settings, "local_llm_max_answer_chars", n)

    def test_off_means_todays_schema_and_untouched_text(self):
        with self.limit(None):
            self.assertNotIn("maxLength", json.dumps(R._response_schema(True, True)))
            self.assertEqual(R._trim_cut_text("One. Two and"), "One. Two and")

    def test_limit_applies_to_mcq_reasoning_open_and_crunch_questions(self):
        with self.limit(50):
            props = R._response_schema(True, True)["properties"]
            self.assertEqual((props["answer"]["maxLength"], props["reasoning"]["maxLength"]), (50, 50))
            self.assertEqual(R._response_schema(False, False)["properties"]["answer"]["maxLength"], 50)

    def test_option_repair_request_keeps_the_limit(self):
        with self.limit(50):
            _, llm, _ = run(FakeLLM(payload(selected_option=None), payload()))
        self.assertEqual(len(llm.calls), 2)
        for call in llm.calls:
            self.assertEqual(call["json_schema"]["properties"]["answer"]["maxLength"], 50)

    def test_trim(self):
        cases = {
            "Force is 1.5 N here. The rest was cu": "Force is 1.5 N here.",
            "Charge is 1.5 C and it incre": "Charge is 1.5 C and it...",
            "It widens. But then... in a majori": "It widens.",
            "Both hold. Monocots, e.g. maize and whe": "Both hold.",
            "- first point\n- second poi": "- first point",
            "no full stop anywhere in thi": "no full stop anywhere in...",
        }
        for text, expected in cases.items():
            with self.limit(len(text)):
                self.assertEqual(R._trim_cut_text(text), expected)

    def test_text_below_the_limit_is_never_trimmed(self):
        with self.limit(500):
            self.assertEqual(R._trim_cut_text("One. Two without a stop"), "One. Two without a stop")

    def test_refusal_text_is_unchanged_with_a_limit(self):
        with self.limit(10):
            res, _, _ = run(payload(covered=False, selected_option=None, cited_passages=[], answer="Not covere"))
        self.assertEqual(res.answer, "Not covered in NCERT.")


class WorkedAnswerTests(unittest.TestCase):
    """Questions that need steps are worked through first, guarded by a real NCERT quote."""

    Q = "A tall pea plant is crossed with a dwarf one. What are the offspring?"
    TEXT = "In the F1 generation all the progeny plants were tall, like one of the parents."

    def ask(self, *replies, question=Q, options=OPTS):
        pas = [passage(1), {**passage(2), "content": f"Intro. {self.TEXT} More text."}]
        return run(FakeLLM(*replies), options=options, question=question, passages=pas)

    def worked(self, quote=TEXT, option="(2) fungi"):
        return json.dumps({"quote": quote, "reasoning": "steps", "selected_option": option, "answer": "All tall."})

    def test_which_questions_need_working(self):
        for q in (self.Q, "If DNA contained sulfur, what would have been the outcome?",
                  "What will be the possible phenotypes?"):
            self.assertTrue(R.needs_working(q), q)
        for q in ("Which hormone is secreted by the corpus luteum?", "Optic chiasma is where nerves crossed over",
                  "Which disease occurs if vitamin D is low?"):
            self.assertFalse(R.needs_working(q), q)

    def test_passage_is_cited_from_the_quote(self):
        res, llm, _ = self.ask(self.worked())
        self.assertEqual((res.covered, res.selected_option, res.answer), (True, "B", "All tall."))
        self.assertEqual([c.passage_num for c in res.citations], [2])
        choices = llm.calls[0]["json_schema"]["properties"]["selected_option"]["enum"]
        self.assertEqual(choices, ["(1) algae", "(2) fungi", "(3) angiosperms", "(4) gymnosperms"])
        self.assertEqual(len(llm.calls), 1)

    def test_small_copying_slip_is_accepted(self):
        res, _, _ = self.ask(self.worked(quote=self.TEXT.replace("plants were", "plants  was").upper()))
        self.assertEqual(res.selected_option, "B")

    def test_invented_short_or_empty_quote_falls_back(self):
        for quote in ("", "g = GM/R^2", "Relaxin is secreted by the corpus luteum during late pregnancy."):
            res, llm, _ = self.ask(self.worked(quote=quote), payload(selected_option="3"))
            self.assertEqual((res.selected_option, len(llm.calls)), ("C", 2), quote)

    def test_fallback_can_still_refuse(self):
        res, _, _ = self.ask(self.worked(quote=""), payload(covered=False, selected_option=None, cited_passages=[]))
        self.assertFalse(res.covered)
        self.assertEqual(res.answer, R.NOT_COVERED_MSG)

    def test_broken_reply_falls_back_without_a_retry(self):
        res, llm, _ = self.ask('{"quote": "cut', payload())
        self.assertEqual((res.selected_option, len(llm.calls)), ("C", 2))

    def test_recall_and_open_questions_are_not_worked(self):
        for kw in ({"question": "Double fertilisation is exhibited by"}, {"options": None}):
            _, llm, _ = self.ask(payload(), **kw)
            self.assertNotIn("quote", llm.calls[0]["json_schema"]["properties"])


class QueryTests(unittest.TestCase):
    def test_search_query_has_all_options_and_no_labels(self):
        q = R.build_search_query("Stem?", OPTS)
        self.assertEqual(q, "Stem? algae / fungi / angiosperms / gymnosperms")

    def test_prompt_numbers_options(self):
        p = R.format_prompt_question("Stem?", OPTS)
        self.assertIn("(3) angiosperms", p)
        self.assertNotIn("(C)", p)

    def test_split_inline_options(self):
        stem, opts = R.split_inline_options("Double fertilisation is exhibited by (A) algae (B) fungi (C) angiosperms (D) gymnosperms")
        self.assertEqual(stem, "Double fertilisation is exhibited by")
        self.assertEqual(opts, OPTS)

    def test_split_inline_numbered_options(self):
        _, opts = R.split_inline_options("Pick one (1) algae (2) fungi (3) angiosperms (4) gymnosperms")
        self.assertEqual(opts, OPTS)

    def test_split_inline_right_paren_options(self):
        stem, opts = R.split_inline_options("Pick one A) algae B) fungi C) angiosperms D) gymnosperms")
        self.assertEqual(stem, "Pick one")
        self.assertEqual(opts, OPTS)
        _, num_opts = R.split_inline_options("Pick one 1) algae 2) fungi 3) angiosperms 4) gymnosperms")
        self.assertEqual(num_opts, OPTS)

    def test_split_takes_last_run_and_keeps_lowercase_items(self):
        q = "Phenotypes? (a) son (b) daughter (c) both (d) none. Choose: (A) (a) and (b) (B) (b) only (C) (c) only (D) (d) only"
        stem, opts = R.split_inline_options(q)
        self.assertTrue(stem.endswith("Choose:"))
        self.assertIn("(a) son", stem)
        self.assertEqual(opts["A"], "(a) and (b)")
        self.assertEqual(opts["D"], "(d) only")

    def test_split_needs_all_four(self):
        self.assertIsNone(R.split_inline_options("Vitamin (A) and vitamin (B) deficiency causes what?")[1])

    def test_free_text_search_keeps_parentheses(self):
        self.assertEqual(R.build_search_query("Explain Vitamin (A) deficiency."), "Explain Vitamin (A) deficiency.")

    def test_inline_mcq_search_query_has_no_labels(self):
        self.assertEqual(
            R.build_search_query("Which? (A) foo (B) bar (C) baz (D) qux"), "Which? foo / bar / baz / qux"
        )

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

    def test_option_number_mapped_to_letter(self):
        for raw in ("3", "(3)", "Option 3", 3):
            res, _, _ = run(payload(selected_option=raw))
            self.assertEqual(res.selected_option, "C", raw)

    def test_option_letter_rejected_as_ambiguous(self):
        # "C" could mean statement C; after a failed repair the MCQ is not shown as answered
        res, llm, _ = run(payload(selected_option="C"))
        self.assertFalse(res.covered)
        self.assertIsNone(res.selected_option)
        self.assertEqual(res.answer, R.NO_OPTION_MSG)
        self.assertEqual(len(llm.calls), 2)

    def test_statement_letters_in_stem_do_not_leak_into_answer(self):
        # q176-style: statements A-E in the stem, options numbered in the prompt
        q = "Which are correct? A. x. B. y. C. z. D. w. E. v."
        opts = {"A": "A, B and D only", "B": "A, C and E only", "C": "A, C and D only", "D": "C, D and E only"}
        res, llm, _ = run(payload(selected_option="3"), options=opts, question=q)
        self.assertEqual(res.selected_option, "C")
        user = llm.calls[0]["messages"][1]["content"]
        self.assertIn("(3) A, C and D only", user)
        self.assertIn("NOT options", llm.calls[0]["messages"][0]["content"])

    def test_reasoning_off_by_default(self):
        llm = FakeLLM(payload())
        R.answer_question(None, "Q?", options=OPTS, llm=llm, retriever=lambda c, q, **kw: [passage(1)])
        self.assertNotIn("reasoning", llm.calls[0]["json_schema"]["properties"])
        self.assertEqual(list(llm.calls[0]["json_schema"]["properties"])[0], "answer")

    def test_reasoning_field_first_in_schema_and_returned(self):
        res, llm, _ = run(payload(reasoning="A TRUE [1]; B FALSE [2]"), reasoning=True)
        schema = llm.calls[0]["json_schema"]
        self.assertEqual(list(schema["properties"])[:3], ["reasoning", "answer", "selected_option"])
        self.assertEqual(schema["properties"]["selected_option"]["anyOf"][0]["enum"], ["1", "2", "3", "4"])
        self.assertEqual(res.reasoning, "A TRUE [1]; B FALSE [2]")
        self.assertIn("TRUE or FALSE", llm.calls[0]["messages"][0]["content"])

    def test_no_reasoning_drops_field(self):
        llm = FakeLLM(payload())
        pas = [passage(1)]
        R.answer_question(None, "Q?", options=OPTS, llm=llm, retriever=lambda c, q, **kw: pas, reasoning=False)
        self.assertNotIn("reasoning", llm.calls[0]["json_schema"]["properties"])
        self.assertNotIn("TRUE or FALSE", llm.calls[0]["messages"][0]["content"])

    def test_open_question_schema_has_no_reasoning_or_option(self):
        _, llm, _ = run(payload(selected_option=None), options=None, question="What is binomial nomenclature?")
        props = llm.calls[0]["json_schema"]["properties"]
        self.assertNotIn("reasoning", props)
        self.assertEqual(props["selected_option"], {"type": "null"})

    def test_inline_options_are_parsed_when_options_missing(self):
        res, llm, seen = run(payload(selected_option="2"), options=None,
                             question="Which? (A) foo (B) bar (C) baz (D) qux")
        self.assertEqual(res.selected_option, "B")
        self.assertEqual(seen["q"], "Which? foo / bar / baz / qux")
        self.assertIn("(2) bar", llm.calls[0]["messages"][1]["content"])

    def test_missing_option_repaired_by_second_call(self):
        llm = FakeLLM(payload(selected_option=None), payload(selected_option="3", answer="fixed"))
        res, llm, _ = run(llm)
        self.assertTrue(res.covered)
        self.assertEqual(res.selected_option, "C")
        self.assertEqual(res.answer, "fixed")
        self.assertEqual(len(llm.calls), 2)
        self.assertIn("did not choose an option", llm.calls[1]["messages"][-1]["content"])

    def test_missing_option_after_repair_is_not_covered(self):
        res, llm, _ = run(payload(selected_option="angiosperms"))
        self.assertFalse(res.covered)
        self.assertEqual(res.answer, R.NO_OPTION_MSG)
        self.assertIn("even after a repair", res.warning)
        self.assertEqual(len(llm.calls), 2)

    def test_repair_that_refuses_is_not_covered(self):
        llm = FakeLLM(payload(selected_option=None), payload(selected_option=None, covered=False, answer=""))
        res, _, _ = run(llm)
        self.assertFalse(res.covered)
        self.assertEqual(res.answer, R.NOT_COVERED_MSG)
        self.assertIsNone(res.warning)

    def test_temperature_and_seed_forwarded(self):
        _, llm, _ = run(payload(), temperature=0.0, seed=42)
        self.assertEqual(llm.calls[0]["temperature"], 0.0)
        self.assertEqual(llm.calls[0]["seed"], 42)

    def test_unique_citations_deduplicates_same_page_chunks(self):
        p1 = passage(1)
        p2 = {**passage(1), "chunk_id": 2}
        p3 = passage(3)
        res, _, _ = run(payload(cited_passages=[1, 2, 3]), passages=[p1, p2, p3])
        self.assertEqual([c.passage_num for c in res.citations], [1, 2, 3])
        self.assertEqual([c.passage_num for c in res.unique_citations()], [1, 3])

    def test_repair_keeps_original_citations_if_new_ones_invalid(self):
        llm = FakeLLM(payload(selected_option=None, cited_passages=[2]),
                      payload(selected_option="1", cited_passages=[99]))
        res, _, _ = run(llm)
        self.assertEqual(res.selected_option, "A")
        self.assertEqual([c.passage_num for c in res.citations], [2])

    def test_uncited_and_no_option_skips_repair(self):
        res, llm, _ = run(payload(selected_option=None, cited_passages=[]))
        self.assertFalse(res.covered)
        self.assertEqual(res.answer, R.NOT_COVERED_MSG)
        self.assertEqual(len(llm.calls), 1)

    def test_invalid_and_duplicate_citations_dropped(self):
        res, _, _ = run(payload(cited_passages=[2, 9, 2, 0]))
        self.assertEqual([c.passage_num for c in res.citations], [2])

    def test_uncited_answer_is_not_covered(self):
        res, _, _ = run(payload(cited_passages=[99]))
        self.assertFalse(res.covered)
        self.assertEqual(res.answer, R.NOT_COVERED_MSG)
        self.assertIsNone(res.selected_option)
        self.assertIn("without citing", res.warning)

    def test_refusal_never_shows_ungrounded_model_text(self):
        res, _, _ = run(payload(covered=False, selected_option=None, cited_passages=[],
                                answer="Metformin belongs to the Biguanides drug class."))
        self.assertFalse(res.covered)
        self.assertEqual(res.answer, R.NOT_COVERED_MSG)
        self.assertIn("Biguanides", res.warning or "")

    def test_model_says_not_covered(self):
        res, _, _ = run(payload(covered=False, selected_option=None, cited_passages=[], answer=""))
        self.assertFalse(res.covered)
        self.assertEqual(res.answer, R.NOT_COVERED_MSG)

    def test_fenced_json_accepted(self):
        res, _, _ = run("```json\n" + payload(selected_option="4", cited_passages=[3]) + "\n```")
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
        res_ok, _, _ = run(payload(selected_option="3", cited_passages=[1]))
        g_ok = grade_result(res_ok, row)
        self.assertEqual(g_ok["verdict"], "correct")
        self.assertTrue(g_ok["cited_gold"])

        res_err, _, _ = run("not json")
        g_err = grade_result(res_err, row)
        self.assertEqual(g_err["verdict"], "error")
        self.assertFalse(g_err["valid_json"])

        res_abs, _, _ = run(payload(covered=False, selected_option=None, cited_passages=[]))
        self.assertEqual(grade_result(res_abs, row)["verdict"], "abstained")

    def test_classify_refusal_separates_invalid_json_from_refusal(self):
        res_ref, _, _ = run(payload(covered=False, selected_option=None, cited_passages=[]))
        self.assertEqual(classify_refusal(res_ref), "refused")

        res_leak, _, _ = run(payload(covered=True, selected_option="1", cited_passages=[1]))
        self.assertEqual(classify_refusal(res_leak), "leaked")

        res_err, _, _ = run("not json")
        self.assertEqual(classify_refusal(res_err), "error")


class NumericalGuardTests(unittest.TestCase):
    def test_detects_calculation_questions(self):
        for q in (
            "A block of mass 5 kg is pulled with a force of 20 N. Calculate the acceleration.",
            "The wavelength of light is 500 nm. Find the frequency.",
            "What is the pH of a 0.01 M HCl solution?",
            "The physical quantity that has the same dimensional formula as pressure is",
        ):
            self.assertTrue(is_numerical_question(q), q)

    def test_dimension_question_with_named_options_is_recall(self):
        opts = {"A": "Coefficient of viscosity", "B": "Force", "C": "Momentum", "D": "Young's modulus of elasticity"}
        q = "The physical quantity that has the same dimensional formula as pressure is"
        self.assertFalse(is_numerical_question(q, opts))

    def test_dimension_question_with_formula_options_is_numerical(self):
        q = "The dimensional formula of pressure is"
        for opts in (
            {"A": "[ML^-1T^-2]", "B": "[MLT^-2]", "C": "[ML^2T^-2]", "D": "[M^0LT^-1]"},
            {"A": "MLT-2", "B": "ML-1T-2", "C": "ML2T-2", "D": "MT-2"},
        ):
            self.assertTrue(is_numerical_question(q, opts), opts)

    def test_numeric_options_count_as_a_signal(self):
        opts = {"A": "11 MR2/32", "B": "9 MR2/32", "C": "13 MR2/32", "D": "15 MR2/32"}
        self.assertTrue(is_numerical_question("Disc of radius 2 m and mass 3 kg has moment of inertia", opts))

    def test_recall_questions_with_numbers_are_not_blocked(self):
        for q in (
            "How many chromosomes does a human cell have?",
            "Which year was the structure of DNA discovered?",
            "Double fertilisation is exhibited by",
            "Which one of the following statements is correct? A. x B. y",
        ):
            self.assertFalse(is_numerical_question(q), q)

    def test_answer_question_refuses_without_retrieval_or_llm(self):
        llm = FakeLLM(payload())
        called = []

        def retriever(conn, q, subject=None, k=5):
            called.append(q)
            return [passage(1)]

        res = R.answer_question(
            None, "A block of mass 5 kg is pulled with a force of 20 N. Calculate the acceleration.",
            llm=llm, retriever=retriever,
        )
        self.assertFalse(res.covered)
        self.assertEqual(res.warning, "numerical_question")
        self.assertEqual(res.citations, [])
        self.assertEqual(llm.calls, [])
        self.assertEqual(called, [])
        self.assertEqual(classify_refusal(res), "refused")


if __name__ == "__main__":
    unittest.main()
