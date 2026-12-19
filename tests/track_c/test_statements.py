"""Statement-type questions: parsing, option choice in code, and the LLM judging step."""
from __future__ import annotations

import unittest

from app.tracks.statements import answer_statements, choose_option, parse_statement_question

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

    def test_unparseable_options_mean_not_handled(self):
        self.assertIsNone(parse_statement_question(TWO, {**TWO_OPTS, "D": "Cannot be determined"}))
        self.assertIsNone(parse_statement_question("What is the SI unit of force?", {"A": "N", "B": "J", "C": "W", "D": "Pa"}))


class ChooseTests(unittest.TestCase):
    def test_unique_match(self):
        sq = parse_statement_question(LABELLED, LABELLED_OPTS)
        v = {"A": True, "B": False, "C": True, "D": True, "E": False}
        self.assertEqual(choose_option(sq, v), "C")

    def test_undecided_statement_refuses(self):
        sq = parse_statement_question(LABELLED, LABELLED_OPTS)
        v = {"A": True, "B": False, "C": True, "D": None, "E": False}
        self.assertIsNone(choose_option(sq, v))

    def test_pattern_matching_no_option_refuses(self):
        sq = parse_statement_question(LABELLED, LABELLED_OPTS)
        self.assertIsNone(choose_option(sq, {k: True for k in "ABCDE"}))

    def test_assertion_reason_uses_explanation_verdict(self):
        sq = parse_statement_question(AR, AR_OPTS)
        self.assertEqual(choose_option(sq, {"A": True, "R": True}, explains=False), "B")
        self.assertEqual(choose_option(sq, {"A": True, "R": True}, explains=True), "A")
        self.assertIsNone(choose_option(sq, {"A": True, "R": True}, explains=None))
        self.assertEqual(choose_option(sq, {"A": True, "R": False}), "C")

    def test_option_statements_pick_the_single_false_one(self):
        opts = {"A": "One true statement.", "B": "Two true statement.", "C": "Three false statement.", "D": "Four true statement."}
        sq = parse_statement_question("Which of the following statements is incorrect?", opts)
        self.assertEqual(choose_option(sq, {"1": True, "2": True, "3": False, "4": True}), "C")
        self.assertIsNone(choose_option(sq, {"1": True, "2": False, "3": False, "4": True}))


class AnswerStatementsTests(unittest.TestCase):
    def test_answers_from_verdicts_with_citations(self):
        sq = parse_statement_question(TWO, TWO_OPTS)
        llm = FakeLLM(judgements(("I", "true", 1), ("II", "false", 2)))
        res = answer_statements(llm, sq, [chunk(1), chunk(2)])
        self.assertTrue(res.covered)
        self.assertEqual(res.selected_option, "C")
        self.assertEqual(res.track, "C")
        self.assertEqual({c.passage_num for c in res.citations}, {1, 2})
        schema = llm.calls[0]["json_schema"]
        self.assertEqual(schema["properties"]["judgements"]["items"]["properties"]["label"]["enum"], ["I", "II"])

    def test_verdict_without_valid_passage_counts_as_undecided(self):
        sq = parse_statement_question(TWO, TWO_OPTS)
        llm = FakeLLM(judgements(("I", "true", 1), ("II", "false", 9)))
        res = answer_statements(llm, sq, [chunk(1), chunk(2)])
        self.assertFalse(res.covered)
        self.assertEqual(res.warning, "statement_check_undecided")

    def test_bad_json_twice_refuses(self):
        sq = parse_statement_question(TWO, TWO_OPTS)
        res = answer_statements(FakeLLM("not json"), sq, [chunk(1)])
        self.assertFalse(res.covered)
        self.assertIsNone(res.selected_option)


if __name__ == "__main__":
    unittest.main()
