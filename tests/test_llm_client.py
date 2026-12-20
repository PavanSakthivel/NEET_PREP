"""OllamaClient request body: no Ollama needed, the HTTP call is stubbed."""
from __future__ import annotations

import unittest
from unittest.mock import patch

import httpx

from app.config import settings
from app.services.llm import OllamaClient


class ThinkSettingTests(unittest.TestCase):
    def _body(self, think: bool | None) -> dict:
        reply = httpx.Response(
            200, json={"message": {"content": "{}"}}, request=httpx.Request("POST", "http://test")
        )
        with patch.object(settings, "local_llm_think", think), patch.object(
            OllamaClient, "_post", return_value=reply
        ) as post:
            OllamaClient(model="m").chat([], json_schema={"type": "object"})
        return post.call_args.args[1]

    def test_think_is_not_sent_by_default(self):
        self.assertNotIn("think", self._body(None))

    def test_think_false_is_sent_with_the_schema(self):
        body = self._body(False)
        self.assertIs(body["think"], False)
        self.assertEqual(body["format"], {"type": "object"})


class NumPredictTests(unittest.TestCase):
    def _options(self, value: int | None) -> dict:
        reply = httpx.Response(
            200, json={"message": {"content": "{}"}}, request=httpx.Request("POST", "http://test")
        )
        with patch.object(settings, "local_llm_num_predict", value), patch.object(
            OllamaClient, "_post", return_value=reply
        ) as post:
            OllamaClient(model="m").chat([])
        return post.call_args.args[1]["options"]

    def test_sent_only_when_set(self):
        self.assertNotIn("num_predict", self._options(None))
        self.assertEqual(self._options(1024)["num_predict"], 1024)

    def test_schema_rejection_is_logged_before_falling_back(self):
        request = httpx.Request("POST", "http://test")
        replies = [httpx.Response(400, text="bad schema", request=request),
                   httpx.Response(200, json={"message": {"content": "{}"}}, request=request)]
        with patch.object(OllamaClient, "_post", side_effect=replies), self.assertLogs(
            "app.services.llm", "WARNING"
        ) as logs:
            OllamaClient(model="m").chat([], json_schema={"type": "object"})
        self.assertIn("bad schema", logs.output[0])


if __name__ == "__main__":
    unittest.main()
