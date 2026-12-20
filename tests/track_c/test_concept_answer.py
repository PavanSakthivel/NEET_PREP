"""Track C answer layer and the app.answer dispatcher."""
from __future__ import annotations

import json
import unittest

from app.answer import answer
from app.router import route_question
from app.tracks.concept import (
    answer_concept,
    direct_lookup,
    is_compound_product_question,
    table_passage,
)
from app.tracks.concept_table import load_table
from app.tracks.numerical import NUMERICAL_MSG

from .helpers import FakeLLM, answer_json, chunk, judgements, retriever_of

NAME_OPTS = {"A": "Stephen reaction", "B": "Rosenmund reduction", "C": "Etard reaction", "D": "Clemmensen reduction"}


class DirectLookupTests(unittest.TestCase):
    table = load_table()

    def test_name_the_reaction_from_stem_reagent(self):
        q = "Hydrogenation of an acyl chloride over Pd-BaSO4 to give an aldehyde is known as"
        letter, row, kind = direct_lookup(q, NAME_OPTS, self.table)
        self.assertEqual((letter, row.id, kind), ("B", "rosenmund", "name_the_reaction"))

    def test_which_reagent(self):
        q = "Which reagent is used in Clemmensen reduction?"
        opts = {"A": "NH2NH2, KOH", "B": "Zn-Hg / conc. HCl", "C": "LiAlH4", "D": "H2, Pd-BaSO4"}
        letter, row, kind = direct_lookup(q, opts, self.table)
        self.assertEqual((letter, row.id, kind), ("B", "clemmensen", "which_reagent"))

    def test_negated_question_is_not_looked_up(self):
        q = "Which reaction is NOT used to prepare aldehydes from acyl chloride with Pd-BaSO4?"
        self.assertIsNone(direct_lookup(q, NAME_OPTS, self.table))

    def test_ambiguous_stem_is_not_looked_up(self):
        # CHCl3 is a cue for both Reimer-Tiemann and carbylamine.
        q = "Heating with CHCl3 and KOH is known as"
        opts = {"A": "Reimer-Tiemann reaction", "B": "Carbylamine reaction", "C": "Etard reaction", "D": "Wurtz reaction"}
        self.assertIsNone(direct_lookup(q, opts, self.table))

    def test_unknown_option_blocks_name_lookup(self):
        # CHCl3 fits Reimer-Tiemann (an option) and carbylamine (named differently, not known).
        q = "Reaction of a primary amine with CHCl3 and alcoholic KOH is known as"
        opts = {"A": "Reimer-Tiemann reaction", "B": "Gabriel synthesis", "C": "Hoffmann bromamide degradation",
                "D": "Hofmann isonitrile synthesis"}
        self.assertIsNone(direct_lookup(q, opts, self.table))

    def test_bare_hcl_does_not_match_clemmensen_reagents(self):
        q = "Which reagent is used in Clemmensen reduction?"
        opts = {"A": "HCl", "B": "Amalgamated zinc and concentrated hydrochloric acid", "C": "LiAlH4", "D": "PCC"}
        self.assertIsNone(direct_lookup(q, opts, self.table))

    def test_reaction_named_in_the_stem_is_never_the_answer(self):
        opts = {"A": "Clemmensen reduction", "B": "Wolff-Kishner reduction", "C": "Rosenmund reduction", "D": "Etard reaction"}
        for q in [
            "Which reaction can replace Clemmensen reduction when the ketone is acid-sensitive?",
            "Which reaction gives the same product as Clemmensen reduction, which uses Zn-Hg?",
        ]:
            self.assertIsNone(direct_lookup(q, opts, self.table), q)

    def test_markovnikov_reagent_is_not_hbr_with_peroxide(self):
        q = "Which reagent is used in Markovnikov addition?"
        opts = {"A": "Br2/CCl4", "B": "HCl", "C": "HBr + peroxide", "D": "O3"}
        self.assertEqual(direct_lookup(q, opts, self.table)[0], "B")
        self.assertIsNone(direct_lookup(q, {**opts, "B": "KMnO4"}, self.table))

    def test_compound_product_detection(self):
        yes = [
            "What is the major product when propene reacts with HBr?",
            "What is the major product when phenol reacts with bromine water?",
            "Acetophenone on treatment with Zn-Hg/HCl gives",
            "2-methylpropan-2-ol with HCl forms",
            "CH3CHO with dilute NaOH gives",
        ]
        no = [
            "Which reagent is used in Etard reaction?",
            "A block sliding down an inclined plane gives",
            "The compound that gives a positive carbylamine test is",
            "Clemmensen reduction of ketones gives",
            "Which method forms ethers?",
        ]
        for q in yes:
            self.assertTrue(is_compound_product_question(q), q)
        for q in no:
            self.assertFalse(is_compound_product_question(q), q)


class AnswerConceptTests(unittest.TestCase):
    table = load_table()

    def _route(self, q, opts=None, subject="chemistry"):
        return route_question(q, opts, subject, table=self.table)

    def test_direct_lookup_needs_no_llm_and_cites_the_table_row(self):
        q = "Hydrogenation of an acyl chloride over Pd-BaSO4 to give an aldehyde is known as"
        llm = FakeLLM(answer_json())
        res = answer_concept(None, q, route=self._route(q, NAME_OPTS), options=NAME_OPTS,
                             llm=llm, retriever=retriever_of([]), table=self.table)
        self.assertEqual(res.selected_option, "B")
        self.assertEqual(res.label, "table_unreviewed")
        self.assertEqual(res.method, "table_lookup")
        self.assertEqual(res.citations[0].chapter_code, "lech203")
        self.assertEqual(res.citations[0].page_number, self.table.get("rosenmund").source.page)
        self.assertEqual(llm.calls, [])

    def test_llm_path_shows_table_rows_first_and_marks_track_c(self):
        q = "Benzaldehyde and acetophenone in presence of dilute NaOH undergo which reaction?"
        opts = {"A": "Cannizzaro reaction", "B": "Cross aldol condensation", "C": "Aldol reaction", "D": "Etard reaction"}
        llm = FakeLLM(answer_json(option="2", cited=(2,)))
        res = answer_concept(None, q, route=self._route(q, opts), options=opts, llm=llm,
                             retriever=retriever_of([chunk(i) for i in range(1, 6)]), table=self.table)
        self.assertTrue(res.covered)
        self.assertEqual((res.selected_option, res.track, res.label), ("B", "C", "ai_assisted"))
        user_msg = llm.calls[0]["messages"][1]["content"]
        self.assertIn("Cannizzaro reaction:", user_msg.split("[5]")[0])
        self.assertIn("NCERT Chemistry Class 12", user_msg)
        self.assertEqual(sum(1 for p in res.retrieved_passages if p.get("table_row")), 4)

    def test_compound_product_question_is_answered_but_labelled_unverified(self):
        q = "What is the major product when propene reacts with HBr in the presence of peroxide?"
        llm = FakeLLM(answer_json(option=None, cited=(1,)))
        res = answer_concept(None, q, route=self._route(q), llm=llm,
                             retriever=retriever_of([chunk(1)]), table=self.table)
        self.assertEqual(res.label, "ai_unverified")
        self.assertIn("not been verified", res.warning)

    def test_physics_answers_are_never_labelled_as_compound_predictions(self):
        q = "A body moving down an inclined plane of ethanol-coated glass gives which motion?"
        llm = FakeLLM(answer_json(option=None))
        res = answer_concept(None, q, route=self._route(q, subject="physics"), llm=llm,
                             retriever=retriever_of([chunk(1, "physics")]), table=self.table)
        self.assertEqual(res.label, "ai_assisted")

    def test_mode_reaches_the_statement_handler(self):
        q = ("Given below are two statements: Statement I : Lucas test distinguishes alcohols. "
             "Statement II : Tertiary alcohols react slowest. In the light of the above statements choose")
        opts = {"A": "Both Statement I and Statement II are correct", "B": "Both Statement I and Statement II are incorrect",
                "C": "Statement I is correct but Statement II is incorrect", "D": "Statement I is incorrect but Statement II is correct"}
        llm = FakeLLM(judgements(("I", "true", 1), ("II", "false", 1)))
        res = answer_concept(None, q, route=self._route(q, opts), options=opts, mode="crunch", llm=llm,
                             retriever=retriever_of([chunk(1)]), table=self.table)
        self.assertEqual((res.selected_option, res.mode), ("C", "crunch"))

    def test_statement_question_goes_to_statement_handler(self):
        q = ("Given below are two statements: Statement I : In Lucas test, tertiary alcohols give turbidity immediately. "
             "Statement II : Primary alcohols give turbidity at room temperature. In the light of the above statements choose")
        opts = {"A": "Both Statement I and Statement II are correct", "B": "Both Statement I and Statement II are incorrect",
                "C": "Statement I is correct but Statement II is incorrect", "D": "Statement I is incorrect but Statement II is correct"}
        llm = FakeLLM(judgements(("I", "true", 1), ("II", "false", 1)))
        res = answer_concept(None, q, route=self._route(q, opts), options=opts, llm=llm,
                             retriever=retriever_of([chunk(1)]), table=self.table)
        self.assertEqual(res.selected_option, "C")
        self.assertTrue(res.citations[0].chapter_code.startswith("lech"))

    PHYSICS_OPTS = {"A": "reverse bias only", "B": "both biases", "C": "forward current", "D": "forward bias only"}

    def test_physics_conceptual_question_uses_reasoning(self):
        q = "The increase in the width of the depletion region in a p-n junction diode is due to"
        llm = FakeLLM(answer_json(option="1"))
        answer_concept(None, q, route=self._route(q, self.PHYSICS_OPTS, "physics"), options=self.PHYSICS_OPTS,
                       llm=llm, retriever=retriever_of([chunk(1, "physics")]), table=self.table)
        self.assertIn("reasoning", llm.calls[0]["json_schema"]["properties"])

    def test_organic_question_does_not_use_reasoning(self):
        q = "Benzaldehyde and acetophenone in presence of dilute NaOH undergo which reaction?"
        opts = {"A": "Cannizzaro reaction", "B": "Cross aldol condensation", "C": "Aldol reaction", "D": "Etard reaction"}
        llm = FakeLLM(answer_json(option="2"))
        answer_concept(None, q, route=self._route(q, opts), options=opts, llm=llm,
                       retriever=retriever_of([chunk(1)]), table=self.table)
        self.assertNotIn("reasoning", llm.calls[0]["json_schema"]["properties"])

    # NEET 2022 Ph2 q129: the checker judges option 2 true but names no passage, even when asked.
    VESSELS = "Two vessels have the same base area. Then the correct statement among the following is :"
    VESSEL_OPTS = {"A": "Vessel B weighs twice that of A.", "B": "Pressure on the base of A and B is same.",
                   "C": "Pressure on the base of A and B is not same.", "D": "Both vessels A and B weigh the same."}

    def _vessels(self, *replies):
        llm = FakeLLM(*replies)
        res = answer_concept(None, self.VESSELS, route=self._route(self.VESSELS, self.VESSEL_OPTS, "physics"),
                             options=self.VESSEL_OPTS, llm=llm, retriever=retriever_of([chunk(1, "physics")]),
                             table=self.table)
        return res, llm

    def test_uncited_option_falls_back_to_the_cited_answer(self):
        uncited = judgements(("S1", "not_covered", None), ("S2", "true", None), ("S3", "false", None), ("S4", "false", None))
        res, llm = self._vessels(uncited, uncited, answer_json(option="2"))
        self.assertEqual((res.covered, res.selected_option, res.track), (True, "B", "C"))
        self.assertTrue(res.citations)
        self.assertTrue(res.warning.startswith("cited_answer_after_statement_check"))
        self.assertEqual(len(llm.calls), 4)  # check, repair, worked (no quote), cited
        self.assertEqual(res.method, "cited_llm")

    def test_method_does_not_depend_on_the_reasoning_text(self):
        # The LLM's own reasoning can look like the statement checker's output.
        reply = json.dumps({"reasoning": "Option 1: TRUE [1]", "answer": "because", "selected_option": "1",
                            "cited_passages": [1], "covered": True})
        opts = {"A": "Scattering", "B": "Refraction", "C": "Diffraction", "D": "Polarisation"}
        res = answer(None, "Why does the sky look blue?", options=opts, subject="physics", llm=FakeLLM(reply),
                     retriever=retriever_of([chunk(1, "physics")]))
        self.assertTrue(res.reasoning.startswith("Option 1: "))
        self.assertEqual(res.method, "cited_llm")

    def test_fallback_still_refuses_without_support(self):
        uncited = judgements(("S1", "not_covered", None), ("S2", "true", None), ("S3", "false", None), ("S4", "false", None))
        res, _ = self._vessels(uncited, uncited, answer_json(option=None, cited=(), covered=False))
        self.assertFalse(res.covered)
        self.assertIsNone(res.selected_option)

    def test_nothing_judged_falls_back_to_the_cited_answer(self):
        # Real runs (NEET 2018 q122, 2023 q127): every statement "not_covered", yet the cited answer is right.
        nothing = judgements(*((f"S{i}", "not_covered", None) for i in range(1, 5)))
        res, _ = self._vessels(nothing, answer_json(option="2"))
        self.assertEqual((res.covered, res.selected_option, res.method), (True, "B", "cited_llm"))
        self.assertTrue(res.citations)

    def test_partly_judged_statements_still_refuse(self):
        some = judgements(("S1", "false", 1), *((f"S{i}", "not_covered", None) for i in range(2, 5)))
        res, llm = self._vessels(some, answer_json(option="2"))
        self.assertFalse(res.covered)
        self.assertEqual((res.method, len(llm.calls)), ("statement_check", 1))

    def test_table_passage_shape_matches_retrieved_chunks(self):
        p = table_passage(self.table.get("hvz"))
        for key in ("subject", "class_level", "chapter_code", "chapter_title", "section_title", "page_number", "content"):
            self.assertIn(key, p)
        self.assertEqual((p["subject"], p["class_level"]), ("chemistry", 12))


class DispatcherTests(unittest.TestCase):
    def test_tracks(self):
        llm = FakeLLM(answer_json(option=None))
        bio = answer(None, "What is double fertilisation?", subject="biology", llm=llm, retriever=retriever_of([chunk(1, "biology")]))
        self.assertEqual(bio.track, "A")
        num = answer(None, "Calculate the molarity of 2 mol NaOH dissolved in 500 mL of solution.", subject="chemistry",
                     llm=llm, retriever=retriever_of([chunk(1)]))
        self.assertEqual((num.track, num.answer, num.covered), ("B", NUMERICAL_MSG, False))
        phy = answer(None, "Why does the sky look blue?", subject="physics", llm=llm, retriever=retriever_of([chunk(1, "physics")]))
        self.assertEqual(phy.track, "C")

    def test_inline_options_are_split_before_routing(self):
        llm = FakeLLM(answer_json())
        res = answer(None, "Which reagent is used in Clemmensen reduction? (A) NH2NH2, KOH (B) Zn-Hg / conc. HCl (C) LiAlH4 (D) PCC",
                     subject="chemistry", llm=llm, retriever=retriever_of([chunk(1)]))
        self.assertEqual((res.track, res.selected_option, res.model), ("C", "B", "track-c-table"))


if __name__ == "__main__":
    unittest.main()
