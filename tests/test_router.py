import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from llm_routekit import ChatRequest, ModelDefinition, ProviderDefinition, QuotaPolicy, Router, RouterConfig, SecretBinding
from llm_routekit.errors import RateLimitError
from llm_routekit.models import ChatResponse
from llm_routekit.providers import NullProvider


class RouteByModelProvider(NullProvider):
    def chat(self, request, route, api_key="", *, timeout_s=60.0):
        if route.model_id == "first":
            raise RateLimitError("limited key=local-secret", provider_id=route.provider_id, model_id=route.model_id)
        return ChatResponse(text="fallback-ok", route=route)


def config_with_secret() -> RouterConfig:
    provider = ProviderDefinition(id="test", name="Test", api_style="null", requires_api_key=True)
    return RouterConfig(
        providers=(provider,),
        models=(
            ModelDefinition(provider_id="test", id="first"),
            ModelDefinition(provider_id="test", id="second"),
        ),
        credentials=(SecretBinding(provider_id="test", source="value", value="local-secret", label="test-key"),),
        quotas=(QuotaPolicy(provider_id="test", model_id="*", rpm=10, tpm=10000, confidence="high"),),
    )


class RouterTests(unittest.TestCase):
    def test_plan_does_not_expose_secret(self):
        router = Router(config_with_secret(), providers={"test": NullProvider("ok")})
        plan = router.plan(ChatRequest.user("hello", provider="test"))
        text = repr(plan.to_dict())
        self.assertNotIn("local-secret", text)
        self.assertIn("credential_fingerprint", text)

    def test_fallback_after_rate_limit(self):
        router = Router(config_with_secret(), providers={"test": RouteByModelProvider("ok")})
        response = router.chat(ChatRequest.user("hello", provider="test"))
        self.assertEqual(response.text, "fallback-ok")
        self.assertEqual(response.route.model_id, "second")

    def test_quota_reserve_blocks_after_usage(self):
        config = RouterConfig.for_testing()
        router = Router(config, providers={"null": NullProvider("ok")})
        request = ChatRequest.user("hello", provider="null", model="null-echo")
        for _ in range(900):
            router.state.usage_for("null::null-echo::nokey").minute_requests += 1
        plan = router.plan(request)
        self.assertIsNone(plan.primary)
        self.assertEqual(plan.rejected[0].reason, "quota_reserved")

    def test_testing_router_chat(self):
        router = Router(RouterConfig.for_testing(), providers={"null": NullProvider("{prompt}")})
        response = router.chat(ChatRequest.user("echo me", provider="null", model="null-echo"))
        self.assertEqual(response.text, "echo me")


if __name__ == "__main__":
    unittest.main()
