import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from llm_routekit.redaction import REDACTED, redact, redact_mapping, redact_url


class RedactionTests(unittest.TestCase):
    def test_redacts_query_key(self):
        text = redact_url("https://example.test/v1/chat?key=local-secret&model=x")
        self.assertIn("key=", text)
        self.assertNotIn("local-secret", text)

    def test_redacts_bearer_and_assignments(self):
        text = redact("Authorization: Bearer local-secret-token api_key=local-secret")
        self.assertNotIn("local-secret-token", text)
        self.assertNotIn("local-secret", text)
        self.assertIn(REDACTED, text)

    def test_redacts_mapping(self):
        safe = redact_mapping({"api_key": "local-secret", "nested": {"token": "local-secret-2"}})
        self.assertEqual(safe["api_key"], REDACTED)
        self.assertEqual(safe["nested"]["token"], REDACTED)


if __name__ == "__main__":
    unittest.main()
