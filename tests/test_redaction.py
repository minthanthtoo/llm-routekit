import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from llm_routekit.models import ChatResponse, RouteInfo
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

    def test_redacts_json_style_fields(self):
        text = redact('{"client_secret":"local-secret","password":"local-password"}')
        self.assertNotIn("local-secret", text)
        self.assertNotIn("local-password", text)

    def test_redacts_client_secret_query_param(self):
        text = redact_url("https://example.test/callback?client_secret=local-secret&ok=1")
        self.assertNotIn("local-secret", text)

    def test_raw_response_serialization_is_redacted(self):
        route = RouteInfo(
            provider_id="null",
            provider_name="Null",
            model_id="null-echo",
            credential_label="safe",
            credential_fingerprint="nokey",
        )
        response = ChatResponse(text="ok", route=route, raw={"client_secret": "local-secret"})
        self.assertNotIn("local-secret", repr(response.to_dict()))


if __name__ == "__main__":
    unittest.main()
