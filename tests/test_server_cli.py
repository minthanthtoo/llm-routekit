import contextlib
import io
import json
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from llm_routekit.cli import main as cli_main
from llm_routekit.config import RouterConfig, ServerConfig
from llm_routekit.models import ChatRequest
from llm_routekit.router import Router


class ServerCliTests(unittest.TestCase):
    def test_server_default_loopback(self):
        self.assertEqual(ServerConfig.from_env().host, "127.0.0.1")

    def test_chat_request_from_prompt(self):
        request = ChatRequest.from_dict({"prompt": "hello"})
        self.assertEqual(request.text_prompt(), "hello")

    def test_cli_plan_json(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli_main(["plan", "--provider", "null", "--model", "null-echo", "--prompt", "hello", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["primary"]["provider_id"], "null")

    def test_cli_invalid_provider_fails(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = cli_main(["plan", "--provider", "does-not-exist", "--model", "x", "--prompt", "hello", "--json"])
        self.assertNotEqual(code, 0)
        self.assertIn("Unknown provider", stderr.getvalue())

    def test_cli_invalid_null_model_fails(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = cli_main(["chat", "--provider", "null", "--model", "no-such-model", "--prompt", "hello", "--json"])
        self.assertNotEqual(code, 0)

    def test_status_public_shape_is_aggregate(self):
        router = Router(RouterConfig.for_testing())
        status = {"status": "ok", "providers": len(router.list_providers()), "models": len(router.list_models())}
        self.assertEqual(status, {"status": "ok", "providers": 1, "models": 1})
        self.assertNotIn("usage", status)


if __name__ == "__main__":
    unittest.main()
