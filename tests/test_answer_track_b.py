"""Track B wired into app.answer: calculations are computed or refused, never sent to the LLM."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from app.answer import NOT_COMPUTED_MSG, answer, answer_numerical

TYPED = Path(__file__).resolve().parents[1] / "data" / "track_b" / "typed.json"


class NoLLM:
    model = "must-not-be-called"

    def chat(self, *args, **kwargs):
        raise AssertionError("a calculation reached the language model")


def no_search(*args, **kwargs):
    raise AssertionError("a calculation reached retrieval")


def ask(question, **kw):
    return answer(None, question, llm=NoLLM(), retriever=no_search, **kw)


class TrackBTests(unittest.TestCase):
    def test_every_supported_example_is_solved_without_the_llm(self):
        for row in json.loads(TYPED.read_text(encoding="utf8")):
            if "template" in row:
                res = ask(row["question"])
                self.assertEqual((res.covered, res.track, res.method, res.label),
                                 (True, "B", "computed", "computed"), row["question"])
                self.assertEqual(res.selected_option, row["option"], row["question"])
                self.assertEqual(res.citations, [])

    def test_options_as_a_dict_and_steps_shown(self):
        opts = {"A": "100 J", "B": "1000 J", "C": "500 J", "D": "10 J"}
        res = ask("A body of mass 5 kg moves at 72 km/h. Calculate kinetic energy.", options=opts, subject="physics")
        self.assertEqual(res.selected_option, "B")
        self.assertIn("Final answer: 1000 J", res.answer)

    def test_wrong_subject_does_not_block_a_calculation(self):
        self.assertTrue(ask("Find KE for 5000 g moving at 20 m/s.", subject="chemistry").covered)

    def test_unsolved_calculations_refuse_with_the_reason(self):
        for q in ("A block of mass 5 kg is pulled with a force of 20 N. Calculate the acceleration.",
                  "Find kinetic energy of a 5 kg body."):
            res = ask(q)
            self.assertFalse(res.covered, q)
            self.assertTrue(res.answer.startswith(NOT_COMPUTED_MSG))
            self.assertTrue(res.warning.startswith("numerical_question"))
        self.assertIn("Supply velocity", res.answer)

    def test_no_matching_option_refuses(self):
        opts = {"A": "1 J", "B": "2 J", "C": "3 J", "D": "4 J"}
        res = ask("Find KE for 5 kg moving at 20 m/s.", options=opts)
        self.assertEqual((res.covered, res.selected_option), (False, None))

    def test_theory_is_left_alone(self):
        for q in ("What is kinetic energy?", "What is the pH of blood?", "How many chromosomes do humans have?",
                  "What is the relationship between boiling point elevation and molality?"):
            self.assertIsNone(answer_numerical(q), q)


if __name__ == "__main__":
    unittest.main()
