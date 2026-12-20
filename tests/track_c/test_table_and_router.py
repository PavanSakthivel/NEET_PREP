"""The curated reaction table, name/cue matching and the A/B/C router."""
from __future__ import annotations

import unittest

from app.router import route_question
from app.tracks.concept_table import Reaction, ReactionTable, load_table, name_key, squash
from scripts.verify_reactions import ChapterText, find_quote


class TableTests(unittest.TestCase):
    table = load_table()

    def test_loads_with_unique_ids_and_aliases(self):
        self.assertGreaterEqual(len(self.table), 60)
        self.assertEqual(len({r.id for r in self.table.rows}), len(self.table))

    def test_every_source_has_a_located_page_and_section(self):
        # verify_reactions.py --fix fills these from the PDFs; a row without them cannot be cited.
        for row in self.table.rows:
            for src in [row.source, *row.extra_sources]:
                self.assertIsNotNone(src.page, row.id)
                self.assertTrue(src.section, row.id)

    def test_categories_have_confusion_partners(self):
        lonely = [r.id for r in self.table.rows if not self.table.same_category(r)]
        self.assertLessEqual(len(lonely), 8, lonely)

    def test_name_key_ignores_case_apostrophes_hyphens_and_generic_words(self):
        self.assertEqual(name_key("Tollens' reagent"), name_key("tollen's test"))
        self.assertEqual(name_key("Reimer-Tiemann reaction"), name_key("reimer tiemann"))
        self.assertEqual(name_key("Clemmensen reduction"), "clemmensen")

    def test_squash_is_immune_to_line_breaks_and_dashes(self):
        self.assertEqual(squash("zinc-\namalgam – conc.  HCl"), squash("zinc amalgam conc HCl"))

    def test_by_name_exact_and_fuzzy(self):
        self.assertEqual(self.table.by_name("Cannizaro reaction").id, "cannizzaro")
        self.assertEqual(self.table.by_name("HVZ reaction").id, "hvz")
        self.assertIsNone(self.table.by_name("photosynthesis"))

    def test_mentioned_in_prefers_longer_names(self):
        ids = [r.id for r in self.table.mentioned_in("The Gattermann-Koch reaction gives")]
        self.assertEqual(ids, ["gattermann_koch"])
        ids = [r.id for r in self.table.mentioned_in("Kolbe electrolysis of sodium acetate")]
        self.assertEqual(ids, ["kolbe_electrolysis"])

    def test_typographic_apostrophes(self):
        self.assertEqual(name_key("Baeyer’s reagent"), name_key("Baeyer's reagent"))
        self.assertEqual([r.id for r in self.table.mentioned_in("Grignard’s reagent is")], ["grignard_reagent"])

    def test_second_reaction_found_even_if_misspelled(self):
        ids = [r.id for r in self.table.mentioned_in("Compare Aldol reaction and Reimer Tieman reaction")]
        self.assertEqual(ids, ["aldol", "reimer_tiemann"])
        ids = [r.id for r in self.table.mentioned_in("Compare Lucas test and Baeyer’s reagent")]
        self.assertEqual(ids, ["lucas_test", "baeyer_reagent"])

    def test_mentioned_in_catches_misspellings(self):
        self.assertEqual([r.id for r in self.table.mentioned_in("Reimer Tieman reaction gives")], ["reimer_tiemann"])

    def test_descriptive_names_do_not_match_ordinary_text(self):
        # "Reduction of carboxylic acids" must not match an acid-strength question.
        self.assertEqual(self.table.mentioned_in("The correct order of strengths of the carboxylic acids is"), [])

    def test_cue_matching_is_token_and_case_aware(self):
        self.assertEqual([r.id for r in self.table.cue_matches("Toluene with CrO2Cl2 gives")], ["etard"])
        self.assertEqual([r.id for r in self.table.cue_matches("treated with Zn-Hg/HCl")], ["clemmensen"])
        self.assertEqual(self.table.cue_matches("a naive question about nails"), [])

    def test_strong_only_skips_plain_word_cues(self):
        self.assertEqual(self.table.cue_matches("heated with soda lime", strong_only=True), [])
        self.assertEqual([r.id for r in self.table.cue_matches("heated with soda lime")], ["decarboxylation"])

    def test_reagent_split_inside_brackets_is_rejected(self):
        raw = self.table.get("markovnikov").model_dump()
        with self.assertRaises(ValueError):
            Reaction.model_validate({**raw, "reagents": ["HX (HCl", "HBr", "HI)"]})

    def test_alias_collision_is_rejected(self):
        a = self.table.get("wurtz").model_copy(update={"id": "copy", "aliases": ["Wurtz"]})
        with self.assertRaises(ValueError):
            ReactionTable([self.table.get("wurtz"), a])


class VerifyQuoteTests(unittest.TestCase):
    def test_find_quote_reports_page_section_and_ambiguity(self):
        ch = ChapterText(
            text=squash("Alpha beta gamma.") + squash("Delta epsilon zeta.") + squash("Alpha beta gamma."),
            starts=[0, 14, 31], pages=[10, 11, 12], sections=["1 One", "2 Two", "3 Three"],
        )
        self.assertEqual(find_quote(ch, "Delta epsilon"), ("ok", (11, "2 Two"), 1))
        self.assertEqual(find_quote(ch, "Alpha beta")[0], "ambiguous")
        self.assertEqual(find_quote(ch, "Omega")[0], "missing")


class RouterTests(unittest.TestCase):
    def test_numerical_goes_to_track_b(self):
        r = route_question("Calculate the molarity of 2 mol NaOH in 500 mL solution.", None, "chemistry")
        self.assertEqual(r.track, "B")

    def test_named_reaction_goes_to_track_c(self):
        r = route_question("Which reagent is used in Clemmensen reduction?", None, "chemistry")
        self.assertEqual((r.track, r.reason), ("C", "named_reaction"))
        self.assertEqual([x.id for x in r.reactions], ["clemmensen"])

    def test_formula_cue_routes_even_without_subject(self):
        r = route_question("Toluene on treatment with CrO2Cl2 followed by hydrolysis gives", None, None)
        self.assertEqual((r.track, r.reason), ("C", "reagent_cue"))

    def test_physics_conceptual_goes_to_track_c(self):
        r = route_question("Why does the sky appear blue?", None, "physics")
        self.assertEqual((r.track, r.reason), ("C", "physics_conceptual"))

    def test_biology_stays_in_track_a_even_with_a_chemistry_word(self):
        r = route_question("Ozone in the stratosphere absorbs harmful UV radiation. Which layer?", None, "biology")
        self.assertEqual(r.track, "A")

    def test_physical_and_inorganic_chemistry_are_not_misrouted(self):
        # Real PYQ wordings that used to hit plain-word cues.
        for q in [
            "Mixture of chloroform and acetone forms a solution with negative deviation from Raoult's law due to",
            "Which of the following statement is not correct about diborane?",
            "Identify the incorrect statement related to PCl5 from the following",
            "Which of the following is not correct about carbon monoxide?",
        ]:
            self.assertEqual(route_question(q, None, "chemistry").track, "A", q)

    def test_inorganic_recall_goes_to_track_a(self):
        self.assertEqual(route_question("Which noble gas is used in balloons?", None, "chemistry").track, "A")


if __name__ == "__main__":
    unittest.main()
