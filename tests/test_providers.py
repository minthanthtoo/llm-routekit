import io
import json
import unittest
import urllib.error
from pathlib import Path
import sys
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from llm_routekit.models import ChatMessage, ChatRequest, RouteInfo
from llm_routekit.providers import GeminiProvider, OpenAICompatibleProvider


class ProviderTests(unittest.TestCase):
    def test_gemini_url_redacted_by_classifier(self):
        provider = GeminiProvider()
        exc = urllib.error.HTTPError(
            "https://example.test/v1?key=local-secret",
            429,
            "rate limited",
            {},
            io.BytesIO(b'{"error":"key=local-secret"}'),
        )
        error = provider.classify_error(exc, provider_id="gemini", model_id="x")
        self.assertNotIn("local-secret", str(error))
        self.assertEqual(error.error_type, "rate_limited")

    def test_openai_bearer_redacted_by_classifier(self):
        provider = OpenAICompatibleProvider()
        error = provider.classify_error(RuntimeError("Authorization: Bearer local-secret-token"))
        self.assertNotIn("local-secret-token", str(error))

    def test_gemini_default_url_appends_key_and_preserves_roles(self):
        provider = GeminiProvider()
        captured = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self):
                return b'{"candidates":[{"content":{"parts":[{"text":"ok"}]}}]}'

        def fake_urlopen(req, timeout=60.0):
            captured["url"] = req.full_url
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return FakeResponse()

        route = RouteInfo("gemini", "Gemini", "gemini-2.0-flash", "fake", "abc")
        request = ChatRequest(
            messages=(
                ChatMessage("system", "be brief"),
                ChatMessage("user", "hello"),
                ChatMessage("assistant", "hi"),
                ChatMessage("user", "continue"),
            )
        )
        with mock.patch("urllib.request.urlopen", fake_urlopen):
            response = provider.chat(request, route, "fake-key")
        self.assertEqual(response.text, "ok")
        self.assertIn("key=fake-key", captured["url"])
        self.assertEqual([item["role"] for item in captured["body"]["contents"]], ["user", "model", "user"])
        self.assertIn("systemInstruction", captured["body"])

    def test_openai_compatible_omits_empty_auth_header(self):
        provider = OpenAICompatibleProvider(provider_id="local-openai", base_url="http://127.0.0.1:11434/v1")
        captured = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self):
                return b'{"choices":[{"message":{"content":"ok"},"finish_reason":"stop"}]}'

        def fake_urlopen(req, timeout=60.0):
            captured["headers"] = dict(req.header_items())
            return FakeResponse()

        route = RouteInfo("local-openai", "Local", "llama3.1", "no-key", "nokey")
        with mock.patch("urllib.request.urlopen", fake_urlopen):
            provider.chat(ChatRequest.user("hello"), route, "")
        self.assertNotIn("Authorization", captured["headers"])


if __name__ == "__main__":
    unittest.main()
