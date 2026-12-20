"""Statement-type questions: parsing, option choice in code, and the LLM judging step."""
from __future__ import annotations

import unittest

from app.tracks.statements import (
    _asks_for_false,
    answer_statements,
    choose_option,
    normalise_label,
    parse_statement_question,
)

from .helpers import FakeLLM, chunk, judgements

TWO = (
    "Given below are two statements: Statement I : Cleistogamous flowers are invariably autogamous "
    "Statement II : Cleistogamy is disadvantageous as there is no chance for cross pollination "
    "In the light of the above statements, choose the correct answer from the options given below :"
)
TWO_OPTS = {
    "A": "Both Statement I and Statement II are correct",
    "B": "Both Statement I and Statement II are incorrect",
    "C": "Statement I is correct but Statement II is incorrect",
    "D": "Statement I is incorrect but Statement II is correct",
}
LABELLED = (
    "Which of the following statements are correct? A. Inside a conductor, the electrostatic field is zero. "
    "B. Electric field at the surface of a charged conductor does not depend on its surface charge density. "
    "C. The interior of a charged conductor can have no excess charge in the static situation. "
    "D. At the surface of a charged conductor, the electrostatic field must be normal to the surface. "
    "E. The electrostatic potential is zero everywhere inside a charged conductor. "
    "Choose the correct answer from the options given below:"
)
LABELLED_OPTS = {"A": "A, B and D only", "B": "A, C and E only", "C": "A, C and D only", "D": "C, D and E only"}
AR = (
    "Assertion (A): Aldehydes are oxidised by Tollens' reagent. "
    "Reason (R): Ketones are oxidised only under vigorous conditions."
)
AR_OPTS = {
    "A": "Both (A) and (R) are true and (R) is the correct explanation of (A)",
    "B": "Both (A) and (R) are true but (R) is not the correct explanation of (A)",
    "C": "(A) is true but (R) is false",
    "D": "(A) is false but (R) is true",
}


class ParseTests(unittest.TestCase):
    def test_two_statements(self):
        sq = parse_statement_question(TWO, TWO_OPTS)
        self.assertEqual(sq.kind, "two_statements")
        self.assertEqual([lab for lab, _ in sq.statements], ["I", "II"])
        self.assertTrue(sq.statements[1][1].endswith("cross pollination"))
        self.assertEqual(sq.option_truths["C"], {"I": True, "II": False})

    def test_labelled_with_combination_options(self):
        sq = parse_statement_question(LABELLED, LABELLED_OPTS)
        self.assertEqual(sq.kind, "labelled")
        self.assertEqual([lab for lab, _ in sq.statements], list("ABCDE"))
        self.assertEqual(sq.option_truths["C"], {"A": True, "B": False, "C": True, "D": True, "E": False})

    def test_lowercase_paren_labels_and_only_prefix(self):
        stem = "Phenotypes possible: (a) Haemophilic son. (b) Carrier daughter. (c) Normal son. (d) Haemophilic daughter. Choose the most appropriate answer:"
        sq = parse_statement_question(stem, {"A": "(b) and (d) only", "B": "(a) and (b) only", "C": "(b) and (c) only", "D": "(a) and (d) only"})
        self.assertEqual(sq.option_truths["C"], {"a": False, "b": True, "c": True, "d": False})
        sq2 = parse_statement_question(
            "Carbonyls have A. Metal-metal linkage B. Terminal CO groups C. Bridging CO groups D. Zero oxidation state Choose the correct answer",
            {"A": "Only A, B, C", "B": "Only B, C, D", "C": "Only A, C, D", "D": "Only A, B, D"},
        )
        self.assertEqual(sq2.option_truths["D"], {"A": True, "B": True, "C": False, "D": True})

    def test_assertion_reason(self):
        sq = parse_statement_question(AR, AR_OPTS)
        self.assertEqual(sq.kind, "assertion_reason")
        self.assertEqual(sq.option_explains, {"A": True, "B": False, "C": None, "D": None})

    def test_assertion_reason_with_full_words_in_options(self):
        opts = {
            "A": "Both Assertion (A) and Reason (R) are true and Reason (R) is the correct explanation of Assertion (A).",
            "B": "Both Assertion (A) and Reason (R) are true but Reason (R) is not the correct explanation of Assertion (A).",
            "C": "Assertion (A) is true but Reason (R) is false.",
            "D": "Assertion (A) is false but Reason (R) is true.",
        }
        sq = parse_statement_question(AR, opts)
        self.assertIsNotNone(sq)
        self.assertEqual(sq.option_truths["C"], {"A": True, "R": False})
        self.assertEqual(sq.option_explains["B"], False)

    def test_count_question(self):
        stem = "A. Statement one here. B. Statement two here. C. Statement three here. How many of the above statements are correct?"
        sq = parse_statement_question(stem, {"A": "One", "B": "Two", "C": "Three", "D": "Zero"})
        self.assertEqual(sq.kind, "count")
        self.assertEqual(sq.option_counts, {"A": 1, "B": 2, "C": 3, "D": 0})

    def test_option_statements_polarity(self):
        opts = {"A": "Enzymes are biocatalysts here.", "B": "Enzymes lower activation energy.",
                "C": "Enzymes are polysaccharides always.", "D": "Enzymes are very specific."}
        self.assertFalse(parse_statement_question("The incorrect statement regarding enzymes is", opts).polarity)
        self.assertTrue(parse_statement_question("Which of the following statements is correct?", opts).polarity)
        q = "If G were larger, which of the following is not correct?"
        self.assertFalse(parse_statement_question(q, opts).polarity)

    def test_not_inside_a_statement_does_not_flip_the_question(self):
        stem = ("Identify the set of correct statements: A. Vallisneria flowers produce nectar. "
                "B. Water lily flowers are not pollinated by water. C. Pollen is protected from wetting. "
                "Choose the correct answer from the options given below.")
        sq = parse_statement_question(stem, {"A": "A and B only", "B": "B and C only", "C": "A and C only", "D": "A, B and C"})
        self.assertEqual(sq.option_truths["B"], {"A": False, "B": True, "C": True})

    def test_count_question_asking_for_incorrect_ones(self):
        stem = "A. One here. B. Two here. C. Three here. How many of the above statements are incorrect?"
        sq = parse_statement_question(stem, {"A": "One", "B": "Two", "C": "Three", "D": "Zero"})
        self.assertFalse(sq.polarity)
        self.assertEqual(choose_option(sq, {"A": True, "B": False, "C": True}), "A")  # one incorrect

    def test_closing_question_is_split_from_the_last_statement(self):
        stem = "Consider these. A. Copper is a conductor. B. Glass is an insulator. C. Silicon is a metal. "
        opts = {"A": "A and B only", "B": "C only", "C": "A and C only", "D": "B only"}
        verdicts = {"A": True, "B": True, "C": False}
        for closing in [
            "Which of the above statements are incorrect?",
            "Which of these statements is incorrect?",
            "Which of the statements given above is incorrect?",
            "Which statements are not correct?",
            "Identify the incorrect statements.",
            "Find the incorrect statement.",
            "The incorrect statement is",
        ]:
            sq = parse_statement_question(stem + closing, opts)
            self.assertIsNotNone(sq, closing)
            self.assertEqual(sq.statements[-1][1], "Silicon is a metal", closing)
            self.assertEqual(choose_option(sq, verdicts), "B", closing)
        sq = parse_statement_question(stem + "Which of these statements are correct?", opts)
        self.assertEqual(choose_option(sq, verdicts), "A")

    def test_count_closing_question_with_these(self):
        stem = "A. One here. B. Two here. C. Three here. How many of these statements are incorrect?"
        sq = parse_statement_question(stem, {"A": "One", "B": "Two", "C": "Three", "D": "Zero"})
        self.assertFalse(sq.polarity)
        self.assertEqual(choose_option(sq, {"A": True, "B": True, "C": False}), "A")

    def test_unrecognised_closing_question_is_not_handled(self):
        opts = {"A": "A and B only", "B": "C only", "C": "A and C only", "D": "B only"}
        stem = "A. Copper conducts. B. Glass insulates. C. Silicon is a metal. "
        self.assertIsNone(parse_statement_question(stem + "Among these, what is incorrect?", opts))
        self.assertIsNone(parse_statement_question(stem + "Now list every one that is false", opts))

    def test_lowercase_which_inside_a_statement_is_kept(self):
        stem = "Select the correct ones: A. One here. B. Two here. C. It is a medium in which the wave slows."
        sq = parse_statement_question(stem, {"A": "A only", "B": "B only", "C": "C only", "D": "A and B only"})
        self.assertEqual(sq.statements[-1][1], "It is a medium in which the wave slows")

    def test_asks_for_false_reads_the_instruction_not_conditions(self):
        self.assertTrue(_asks_for_false(
            "Which of the following is NOT true about conductors? Choose the correct answer from the options given below:"))
        self.assertTrue(_asks_for_false("Identify the incorrect statements. Choose the correct answer from the options below"))
        self.assertTrue(_asks_for_false("All of the following are correct except"))
        self.assertFalse(_asks_for_false("Which of the following statements is true when T is not constant?"))
        self.assertFalse(_asks_for_false("Select the correct statements. Choose the correct answer from the options given below:"))

    def test_normalise_label(self):
        labels = ["S1", "S2", "S3", "S4"]
        for raw in ("S2", "s2", "S 2", "2", "(2)", "Statement S2", "Statement 2", 2):
            self.assertEqual(normalise_label(raw, labels), "S2", raw)
        self.assertEqual(normalise_label("(c)", ["a", "b", "c"]), "c")
        self.assertEqual(normalise_label("Assertion", ["A", "R"]), "A")
        self.assertEqual(normalise_label("Statement II", ["I", "II"]), "II")
        self.assertIsNone(normalise_label("7", labels))

    def test_unparseable_options_mean_not_handled(self):
        self.assertIsNone(parse_statement_question(TWO, {**TWO_OPTS, "D": "Cannot be determined"}))
        self.assertIsNone(parse_statement_question("What is the SI unit of force?", {"A": "N", "B": "J", "C": "W", "D": "Pa"}))


class ChooseTests(unittest.TestCase):
    def test_unique_match(self):
        sq = parse_statement_question(LABELLED, LABELLED_OPTS)
        v = {"A": True, "B": False, "C": True, "D": True, "E": False}
        self.assertEqual(choose_option(sq, v), "C")

    def test_elimination_with_undecided_statements(self):
        # Real run (NEET 2026 q176): A, C, D decided true, B and E undecided -> only C fits.
        sq = parse_statement_question(LABELLED, LABELLED_OPTS)
        v = {"A": True, "B": None, "C": True, "D": True, "E": None}
        self.assertEqual(choose_option(sq, v), "C")

    def test_undecided_statement_refuses_when_two_options_fit(self):
        sq = parse_statement_question(LABELLED, LABELLED_OPTS)
        v = {"A": True, "B": None, "C": None, "D": None, "E": False}
        self.assertIsNone(choose_option(sq, v))  # "A, B and D only" and "A, C and D only" both fit

    def test_nothing_decided_refuses(self):
        sq = parse_statement_question(LABELLED, LABELLED_OPTS)
        self.assertIsNone(choose_option(sq, {k: None for k in "ABCDE"}))

    def test_two_statements_with_one_undecided_refuses(self):
        sq = parse_statement_question(TWO, TWO_OPTS)
        self.assertIsNone(choose_option(sq, {"I": True, "II": None}))
        self.assertEqual(choose_option(sq, {"I": False, "II": False}), "B")

    def test_count_uses_the_possible_range(self):
        stem = "A. One here. B. Two here. C. Three here. D. Four here. How many of the above are correct?"
        sq = parse_statement_question(stem, {"A": "One", "B": "Two", "C": "Three", "D": "Four"})
        self.assertEqual(choose_option(sq, {"A": True, "B": True, "C": True, "D": None}), None)  # 3 or 4
        self.assertEqual(choose_option(sq, {"A": True, "B": True, "C": False, "D": False}), "B")

    def test_pattern_matching_no_option_refuses(self):
        sq = parse_statement_question(LABELLED, LABELLED_OPTS)
        self.assertIsNone(choose_option(sq, {k: True for k in "ABCDE"}))

    def test_assertion_reason_uses_explanation_verdict(self):
        sq = parse_statement_question(AR, AR_OPTS)
        self.assertEqual(choose_option(sq, {"A": True, "R": True}, explains=False), "B")
        self.assertEqual(choose_option(sq, {"A": True, "R": True}, explains=True), "A")
        self.assertIsNone(choose_option(sq, {"A": True, "R": True}, explains=None))  # A or B
        self.assertEqual(choose_option(sq, {"A": True, "R": False}), "C")

    def test_option_statements_pick_the_single_false_one(self):
        opts = {"A": "One true statement.", "B": "Two true statement.", "C": "Three false statement.", "D": "Four true statement."}
        sq = parse_statement_question("Which of the following statements is incorrect?", opts)
        self.assertEqual([lab for lab, _ in sq.statements], ["S1", "S2", "S3", "S4"])
        self.assertEqual(choose_option(sq, {"S1": True, "S2": True, "S3": False, "S4": True}), "C")
        self.assertIsNone(choose_option(sq, {"S1": True, "S2": False, "S3": False, "S4": True}))

    def test_option_statements_with_undecided_options(self):
        opts = {"A": "First option statement here.", "B": "Second option statement here.",
                "C": "Third option statement here.", "D": "Fourth option statement here."}
        sq = parse_statement_question("Which of the following statements is correct?", opts)
        # Real run (NEET 2022 Ph2 q129): option 2 confirmed correct, 3 incorrect, 1 and 4 undecided.
        self.assertEqual(choose_option(sq, {"S1": None, "S2": True, "S3": False, "S4": None}), "B")
        # Three ruled out, one undecided: the undecided one is the only possible answer.
        self.assertEqual(choose_option(sq, {"S1": False, "S2": False, "S3": None, "S4": False}), "C")
        # Two undecided and none confirmed: refuse.
        self.assertIsNone(choose_option(sq, {"S1": False, "S2": None, "S3": None, "S4": False}))


class AnswerStatementsTests(unittest.TestCase):
    def test_answers_from_verdicts_with_citations(self):
        sq = parse_statement_question(TWO, TWO_OPTS)
        llm = FakeLLM(judgements(("I", "true", 1), ("II", "false", 2)))
        res = answer_statements(llm, sq, [chunk(1), chunk(2)])
        self.assertTrue(res.covered)
        self.assertEqual(res.selected_option, "C")
        self.assertEqual(res.track, "C")
        self.assertEqual(res.method, "statement_check")
        self.assertEqual({c.passage_num for c in res.citations}, {1, 2})
        schema = llm.calls[0]["json_schema"]
        self.assertEqual(schema["properties"]["judgements"]["items"]["properties"]["label"]["enum"], ["I", "II"])

    def test_verdict_without_valid_passage_counts_as_undecided(self):
        sq = parse_statement_question(TWO, TWO_OPTS)
        llm = FakeLLM(judgements(("I", "true", 1), ("II", "false", 9)))
        res = answer_statements(llm, sq, [chunk(1), chunk(2)])
        self.assertFalse(res.covered)
        self.assertTrue(res.warning.startswith("statement_check_undecided"))

    def test_statement_labels_never_look_like_passage_numbers(self):
        opts = {"A": "First option statement here.", "B": "Second option statement here.",
                "C": "Third option statement here.", "D": "Fourth option statement here."}
        sq = parse_statement_question("Which of the following statements is correct?", opts)
        llm = FakeLLM(judgements(("S1", "false", 1), ("S2", "true", 2), ("S3", "false", 1), ("S4", "false", 2)))
        res = answer_statements(llm, sq, [chunk(1), chunk(2)])
        self.assertEqual(res.selected_option, "B")
        user = llm.calls[0]["messages"][1]["content"]
        statements_part = user.split("Judge each of these statements:")[1]
        self.assertNotIn("[1]", statements_part)
        self.assertIn("Statement S2: Second option statement here.", statements_part)
        self.assertIn("Option 2: correct [2]", res.answer)

    def test_partial_answer_is_marked_as_elimination(self):
        sq = parse_statement_question(LABELLED, LABELLED_OPTS)
        llm = FakeLLM(judgements(("A", "true", 1), ("B", "not_covered", None), ("C", "true", 1),
                                 ("D", "true", 2), ("E", "not_covered", None)))
        res = answer_statements(llm, sq, [chunk(1), chunk(2)])
        self.assertEqual((res.selected_option, res.warning), ("C", "statement_check_by_elimination"))
        self.assertIn("Chosen by elimination", res.answer)

    def test_bad_json_twice_is_an_error_not_an_abstention(self):
        sq = parse_statement_question(TWO, TWO_OPTS)
        res = answer_statements(FakeLLM("not json"), sq, [chunk(1)])
        self.assertFalse(res.covered)
        self.assertIsNone(res.selected_option)
        self.assertFalse(res.valid_json)
        self.assertTrue(res.warning.startswith("statement_check_bad_json"))

    def test_uncited_verdicts_get_one_repair_request(self):
        # Real run (NEET 2022 Ph2 q129): verdicts given with "passage": null.
        opts = {"A": "Vessel B weighs twice that of A.", "B": "Pressure on the base of A and B is same.",
                "C": "Pressure on the base of A and B is not same.", "D": "Both vessels A and B weigh the same."}
        sq = parse_statement_question("Then the correct statement among the following is :", opts)
        first = judgements(("S1", "not_covered", None), ("S2", "true", None), ("S3", "false", None), ("S4", "false", None))
        second = judgements(("S1", "not_covered", None), ("S2", "true", 2), ("S3", "false", 2), ("S4", "false", None))
        llm = FakeLLM(first, second)
        res = answer_statements(llm, sq, [chunk(1), chunk(2)])
        self.assertEqual(len(llm.calls), 2)
        self.assertIn("S2, S3, S4", llm.calls[1]["messages"][-1]["content"])
        self.assertEqual(res.selected_option, "B")  # S2 true and cited; others ruled out or open
        self.assertEqual(res.warning, "statement_check_by_elimination")

    def test_still_uncited_after_repair_stays_undecided(self):
        sq = parse_statement_question(TWO, TWO_OPTS)
        reply = judgements(("I", "true", None), ("II", "false", None))
        llm = FakeLLM(reply, reply)
        res = answer_statements(llm, sq, [chunk(1)])
        self.assertFalse(res.covered)
        self.assertEqual(len(llm.calls), 2)
        self.assertIn("repair:", res.warning)

    def test_cited_verdicts_need_no_repair(self):
        sq = parse_statement_question(TWO, TWO_OPTS)
        llm = FakeLLM(judgements(("I", "true", 1), ("II", "false", 1)))
        answer_statements(llm, sq, [chunk(1)])
        self.assertEqual(len(llm.calls), 1)

    def test_loose_labels_are_accepted(self):
        sq = parse_statement_question(TWO, TWO_OPTS)
        llm = FakeLLM(judgements(("Statement I", "true", 1), ("(II)", "false", 1)))
        self.assertEqual(answer_statements(llm, sq, [chunk(1)]).selected_option, "C")

    def test_undecided_result_keeps_the_raw_reply_and_mode(self):
        sq = parse_statement_question(TWO, TWO_OPTS)
        llm = FakeLLM(judgements(("I", "not_covered", None), ("II", "not_covered", None)))
        res = answer_statements(llm, sq, [chunk(1)], mode="crunch")
        self.assertIn("raw:", res.warning)
        self.assertIn("not_covered", res.warning)
        self.assertEqual(res.mode, "crunch")


if __name__ == "__main__":
    unittest.main()
