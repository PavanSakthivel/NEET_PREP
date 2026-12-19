"""Track C answer layer and the app.answer dispatcher."""
from __future__ import annotations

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
