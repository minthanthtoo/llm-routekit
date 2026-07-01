import io
import unittest
import urllib.error
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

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


if __name__ == "__main__":
    unittest.main()
