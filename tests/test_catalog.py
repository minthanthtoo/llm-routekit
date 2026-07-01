import contextlib
import io
import json
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from llm_routekit.cli import main as cli_main
from llm_routekit.config import BUILTIN_PROVIDERS, DEFAULT_MODELS, RouterConfig
from llm_routekit.router import Router


class CatalogTests(unittest.TestCase):
    def test_builtin_non_gemini_providers(self):
        self.assertIn("openai", BUILTIN_PROVIDERS)
        self.assertIn("groq", BUILTIN_PROVIDERS)
        self.assertIn("openrouter", BUILTIN_PROVIDERS)
        self.assertIn("local-openai", BUILTIN_PROVIDERS)
        self.assertEqual(BUILTIN_PROVIDERS["groq"].api_style, "openai-compatible")
        self.assertFalse(BUILTIN_PROVIDERS["local-openai"].requires_api_key)

    def test_all_builtin_lists_models(self):
        router = Router(RouterConfig.all_builtin())
        providers = {provider.id for provider in router.list_providers()}
        models = {(model.provider_id, model.id) for model in router.list_models()}
        self.assertTrue({"null", "gemini", "openai", "groq", "openrouter", "local-openai"}.issubset(providers))
        for provider_id, model_id in DEFAULT_MODELS.items():
            self.assertIn((provider_id, model_id), models)

    def test_cli_providers_human_readable(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli_main(["providers"])
        self.assertEqual(code, 0)
        output = stdout.getvalue()
        self.assertIn("openai", output)
        self.assertIn("groq", output)
        self.assertIn("openrouter", output)

    def test_cli_models_json(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli_main(["models", "--provider", "groq", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["models"], [{"provider_id": "groq", "id": DEFAULT_MODELS["groq"]}])


if __name__ == "__main__":
    unittest.main()

