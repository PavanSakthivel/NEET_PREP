"""Question-bank generation (table + NCERT chunk) and the OpenAI-compatible verifier client."""
from __future__ import annotations

import json
import unittest
from collections import Counter

import httpx

from app.services import llm as llm_mod
from app.services.llm import LLMError, OpenAICompatClient
from app.tracks.concept_bank import (
    _Draft,
    draft_problems,
    generate_from_chunk,
    is_proper_name,
    table_questions,
)
from app.tracks.concept_table import load_table, squash

from .helpers import FakeLLM

PASSAGE = (
    "Aldehydes and ketones having at least one alpha-hydrogen undergo a reaction in the presence of dilute "
    "alkali as catalyst to form beta-hydroxy aldehydes or beta-hydroxy ketones, respectively. This is known "
    "as Aldol reaction. Aldehydes which do not have an alpha-hydrogen atom undergo self oxidation and "
    "reduction reaction on heating with concentrated alkali."
)
CHUNK = {"subject": "chemistry", "chapter_code": "lech203", "page_number": 241,
         "section_title": "8.4 Chemical Reactions", "chunk_index": 40, "content": PASSAGE}
GOOD_DRAFT = {
    "question": "Aldehydes without an alpha-hydrogen, on heating with concentrated alkali, undergo",
    "options": ["Aldol reaction", "Self oxidation and reduction", "Wurtz reaction", "Hydration"],
    "answer": "2",
    "supporting_quote": "Aldehydes which do not have an alpha-hydrogen atom undergo self oxidation and reduction reaction",
    "skip": False,
}


def check(answer="2", one=True, quote=GOOD_DRAFT["supporting_quote"]):
    return json.dumps({"answer": answer, "exactly_one_correct": one, "supporting_quote": quote, "problem": ""})


class TableQuestionTests(unittest.TestCase):
    table = load_table()
    qs = table_questions(table)

    def test_volume_and_balanced_keys(self):
        self.assertGreaterEqual(len(self.qs), 80)
        counts = Counter(q.answer for q in self.qs)
        self.assertLessEqual(max(counts.values()) - min(counts.values()), 1)

    def test_key_is_the_rows_own_text_and_options_are_distinct(self):
        for q in self.qs:
            row = self.table.get(q.table_row)
            key_text = q.options[q.answer]
            expected = {"name_the_reaction": row.name, "which_reagent": ", ".join(row.reagents),
                        "what_outcome": row.product}[q.template]
            self.assertEqual(key_text, expected, q.id)
            self.assertEqual(len({squash(o) for o in q.options.values()}), 4, q.id)
            self.assertEqual(set(q.distractor_notes), {"A", "B", "C", "D"} - {q.answer})

    def test_no_distractor_shares_a_reagent_with_the_key(self):
        for q in (x for x in self.qs if x.template == "which_reagent"):
            row = self.table.get(q.table_row)
            keys = {squash(r) for r in row.reagents}
            for letter, text in q.options.items():
                if letter != q.answer:
                    self.assertFalse(keys & {squash(p) for p in text.split(", ")}, q.id)

    def test_names_are_proper_and_stem_does_not_give_away_the_answer(self):
        for q in (x for x in self.qs if x.template == "name_the_reaction"):
            for option in q.options.values():
                row = self.table.by_name(option)
                self.assertIsNotNone(row, option)
                self.assertTrue(is_proper_name(row), option)
            self.assertNotIn(squash(q.options[q.answer]), squash(q.question))

    def test_every_template_is_about_a_proper_name(self):
        for q in self.qs:
            self.assertTrue(is_proper_name(self.table.get(q.table_row)), q.question)

    def test_unreviewed_rows_give_unverified_questions(self):
        self.assertTrue(all(q.trust == "unverified" for q in self.qs))  # no row reviewed yet
        row = self.table.get("etard").model_copy(update={"verified": True})
        from app.tracks.concept_table import ReactionTable
        t = ReactionTable([row if r.id == "etard" else r for r in self.table.rows])
        etard = [q for q in table_questions(t) if q.table_row == "etard"]
        self.assertTrue(etard and all(q.trust == "verified" for q in etard))

    def test_deterministic(self):
        again = table_questions(self.table)
        self.assertEqual([q.model_dump() for q in again], [q.model_dump() for q in self.qs])


class ChunkQuestionTests(unittest.TestCase):
    def test_verified_when_second_model_agrees(self):
        q = generate_from_chunk(FakeLLM(json.dumps(GOOD_DRAFT), model="qwen"), CHUNK,
                                verifier=FakeLLM(check(), model="groq-model"))
        self.assertEqual(q.trust, "verified")
        self.assertEqual(q.answer, "B")
        self.assertEqual((q.ncert_reference.page, q.chunk_index), (241, 40))
        self.assertEqual(q.verification["verifier"], "groq-model")

    def test_unverified_when_verifier_disagrees(self):
        q = generate_from_chunk(FakeLLM(json.dumps(GOOD_DRAFT)), CHUNK, verifier=FakeLLM(check(answer="1")))
        self.assertEqual(q.trust, "unverified")
        self.assertIn("verifier chose 1", " ".join(q.verification["problems"]))

    def test_unverified_when_verifier_quote_is_invented(self):
        q = generate_from_chunk(FakeLLM(json.dumps(GOOD_DRAFT)), CHUNK,
                                verifier=FakeLLM(check(quote="Cannizzaro reaction is named after an Italian chemist.")))
        self.assertEqual(q.trust, "unverified")

    def test_unverified_without_verifier(self):
        q = generate_from_chunk(FakeLLM(json.dumps(GOOD_DRAFT)), CHUNK, verifier=None)
        self.assertEqual(q.trust, "unverified")

    def test_bad_draft_is_not_sent_to_verifier(self):
        bad = {**GOOD_DRAFT, "supporting_quote": "A sentence that is not in the passage at all, made up."}
        verifier = FakeLLM(check())
        q = generate_from_chunk(FakeLLM(json.dumps(bad)), CHUNK, verifier=verifier)
        self.assertEqual(q.trust, "unverified")
        self.assertEqual(verifier.calls, [])

    def test_skip_and_garbage(self):
        self.assertIsNone(generate_from_chunk(FakeLLM(json.dumps({**GOOD_DRAFT, "skip": True})), CHUNK, verifier=None))
        self.assertIsNone(generate_from_chunk(FakeLLM("no json here"), CHUNK, verifier=None))

    def test_draft_checks(self):
        d = _Draft.model_validate({**GOOD_DRAFT, "options": ["All of the above", "b", "c", "d"]})
        self.assertIn("uses all/none of the above", draft_problems(d, PASSAGE))
        d = _Draft.model_validate({**GOOD_DRAFT, "options": ["x", "x", "y", "z"]})
        self.assertIn("options are not distinct", draft_problems(d, PASSAGE))
        d = _Draft.model_validate({**GOOD_DRAFT, "question": "What is the major product when propene reacts with HBr?",
                                   "options": ["1-bromopropane", "2-bromopropane", "propane", "propanol"]})
        self.assertIn("asks for the product of a specific compound (out of scope)", draft_problems(d, PASSAGE))
        d = _Draft.model_validate({**GOOD_DRAFT, "question": "Calculate the molarity of 2 mol solute in 500 mL",
                                   "options": ["2 M", "4 M", "1 M", "0.5 M"]})
        self.assertIn("numerical question (belongs to Track B)", draft_problems(d, PASSAGE))


class OpenAICompatClientTests(unittest.TestCase):
    def setUp(self):
        self.requests: list[dict] = []
        self._old = llm_mod._client

    def tearDown(self):
        llm_mod._client = self._old

    def _client(self, handler) -> OpenAICompatClient:
        def wrapped(request: httpx.Request):
            self.requests.append({"url": str(request.url), "json": json.loads(request.content or b"{}"),
                                  "auth": request.headers.get("authorization")})
            return handler(request, len(self.requests))
        llm_mod._client = httpx.Client(transport=httpx.MockTransport(wrapped))
        return OpenAICompatClient(model="m", base_url="https://api.example/v1", api_key="k", min_interval_s=0)

    @staticmethod
    def ok(text: str) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

    def test_sends_schema_and_auth(self):
        c = self._client(lambda req, n: self.ok('{"a": 1}'))
        self.assertEqual(c.chat([{"role": "user", "content": "hi"}], json_schema={"type": "object"}), '{"a": 1}')
        r = self.requests[0]
        self.assertEqual(r["url"], "https://api.example/v1/chat/completions")
        self.assertEqual(r["auth"], "Bearer k")
        self.assertEqual(r["json"]["response_format"]["type"], "json_schema")

    def test_falls_back_when_schema_format_is_rejected(self):
        c = self._client(lambda req, n: httpx.Response(400, text="unsupported") if n == 1 else self.ok("{}"))
        c.chat([{"role": "user", "content": "hi"}], json_schema={"type": "object"})
        self.assertEqual(self.requests[1]["json"]["response_format"], {"type": "json_object"})

    def test_retries_rate_limit(self):
        c = self._client(lambda req, n: httpx.Response(429, headers={"retry-after": "0"}) if n < 3 else self.ok("x"))
        self.assertEqual(c.chat([{"role": "user", "content": "hi"}]), "x")
        self.assertEqual(len(self.requests), 3)

    def test_gives_up_after_retries(self):
        c = self._client(lambda req, n: httpx.Response(429, headers={"retry-after": "0"}))
        c.max_retries = 1
        with self.assertRaises(LLMError):
            c.chat([{"role": "user", "content": "hi"}])

    def test_rejected_format_is_not_retried_on_later_calls(self):
        c = self._client(lambda req, n: httpx.Response(400, text="no schema")
                         if "json_schema" in json.dumps(json.loads(req.content)) else self.ok("{}"))
        c.chat([{"role": "user", "content": "a"}], json_schema={"type": "object"})
        c.chat([{"role": "user", "content": "b"}], json_schema={"type": "object"})
        self.assertEqual(len(self.requests), 3)  # schema rejected once, then json_object twice

    def test_requires_key_and_model(self):
        with self.assertRaises(LLMError):
            OpenAICompatClient(model="m", base_url="https://x", api_key="")
        with self.assertRaises(LLMError):
            OpenAICompatClient(model="", base_url="https://x", api_key="k")


if __name__ == "__main__":
    unittest.main()
