import contextlib
import io
import json
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from llm_routekit.cli import main as cli_main
from llm_routekit.config import ServerConfig
from llm_routekit.models import ChatRequest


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


if __name__ == "__main__":
    unittest.main()
