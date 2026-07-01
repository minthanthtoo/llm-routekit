import os

from llm_routekit import ChatRequest, ModelDefinition, ProviderDefinition, Router, RouterConfig, SecretBinding
from llm_routekit.providers import OpenAICompatibleProvider


provider = ProviderDefinition(
    id="custom-openai",
    name="Custom OpenAI-Compatible",
    api_style="openai-compatible",
    base_url="https://api.example.invalid/v1",
    env_vars=("CUSTOM_OPENAI_API_KEY",),
)
config = RouterConfig(
    providers=(provider,),
    models=(ModelDefinition(provider_id="custom-openai", id="example-model"),),
    credentials=(
        SecretBinding(provider_id="custom-openai", source="env", env="CUSTOM_OPENAI_API_KEY", label="CUSTOM_OPENAI_API_KEY"),
    ),
)

router = Router(
    config,
    providers={"custom-openai": OpenAICompatibleProvider(provider_id="custom-openai", base_url=provider.base_url or "")},
)

if os.environ.get("CUSTOM_OPENAI_API_KEY"):
    response = router.chat(ChatRequest.user("hello", provider="custom-openai", model="example-model"))
    print(response.text)
else:
    print("Set CUSTOM_OPENAI_API_KEY, provider.base_url, and the model id for a real OpenAI-compatible endpoint.")
