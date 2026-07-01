from __future__ import annotations

from dataclasses import dataclass, field
import os
from typing import Iterable, Optional

from .models import ModelDefinition, ProviderDefinition, QuotaPolicy, RoutingPolicy
from .secrets import SecretBinding, env_bindings


BUILTIN_PROVIDERS = {
    "null": ProviderDefinition(
        id="null",
        name="Null Provider",
        api_style="null",
        base_url=None,
        requires_api_key=False,
        env_vars=(),
        status="local-only",
    ),
    "gemini": ProviderDefinition(
        id="gemini",
        name="Google Gemini",
        api_style="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        requires_api_key=True,
        env_vars=("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_GENERATIVE_AI_API_KEY"),
    ),
    "openai": ProviderDefinition(
        id="openai",
        name="OpenAI Compatible",
        api_style="openai-compatible",
        base_url="https://api.openai.com/v1",
        requires_api_key=True,
        env_vars=("OPENAI_API_KEY",),
    ),
    "groq": ProviderDefinition(
        id="groq",
        name="Groq",
        api_style="openai-compatible",
        base_url="https://api.groq.com/openai/v1",
        requires_api_key=True,
        env_vars=("GROQ_API_KEY",),
    ),
    "openrouter": ProviderDefinition(
        id="openrouter",
        name="OpenRouter",
        api_style="openai-compatible",
        base_url="https://openrouter.ai/api/v1",
        requires_api_key=True,
        env_vars=("OPENROUTER_API_KEY",),
    ),
    "local-openai": ProviderDefinition(
        id="local-openai",
        name="Local OpenAI-Compatible",
        api_style="openai-compatible",
        base_url="http://127.0.0.1:11434/v1",
        requires_api_key=False,
        env_vars=(),
        status="local-only",
    ),
}

DEFAULT_MODELS = {
    "null": "null-echo",
    "gemini": "gemini-2.0-flash",
    "openai": "gpt-4o-mini",
    "groq": "llama-3.1-8b-instant",
    "openrouter": "openrouter/auto",
    "local-openai": "llama3.1",
}


@dataclass(frozen=True)
class RouterConfig:
    providers: tuple[ProviderDefinition, ...]
    models: tuple[ModelDefinition, ...]
    credentials: tuple[SecretBinding, ...] = ()
    quotas: tuple[QuotaPolicy, ...] = ()
    policy: RoutingPolicy = field(default_factory=RoutingPolicy)
    transient_retries: int = 1
    timeout_s: float = 60.0
    rate_limit_cooldown_s: float = 60.0
    second_rate_limit_cooldown_s: float = 3 * 3600.0

    @classmethod
    def for_testing(cls) -> "RouterConfig":
        return cls(
            providers=(BUILTIN_PROVIDERS["null"],),
            models=(ModelDefinition(provider_id="null", id="null-echo", context_tokens=4096),),
            credentials=(SecretBinding(provider_id="null", source="none", label="no-key"),),
            quotas=(QuotaPolicy(provider_id="null", model_id="*", rpm=1000, tpm=1_000_000, confidence="high"),),
        )

    @classmethod
    def from_env(
        cls,
        *,
        provider_ids: Optional[Iterable[str]] = None,
        model_ids: Optional[Iterable[str]] = None,
    ) -> "RouterConfig":
        ids = tuple(provider_ids or _csv(os.environ.get("LLM_ROUTE_PROVIDERS")) or ("null",))
        providers = tuple(BUILTIN_PROVIDERS[item] for item in ids if item in BUILTIN_PROVIDERS)
        models: list[ModelDefinition] = []
        requested_models = tuple(model_ids or _csv(os.environ.get("LLM_ROUTE_MODELS")) or ())
        if requested_models:
            for model in requested_models:
                if "/" in model:
                    provider_id, model_id = model.split("/", 1)
                else:
                    provider_id, model_id = ids[0], model
                models.append(ModelDefinition(provider_id=provider_id, id=model_id))
        else:
            models.extend(ModelDefinition(provider_id=provider.id, id=DEFAULT_MODELS.get(provider.id, "default")) for provider in providers)

        credentials: list[SecretBinding] = []
        for provider in providers:
            if provider.requires_api_key:
                credentials.extend(env_bindings(provider.id, provider.env_vars))
            else:
                credentials.append(SecretBinding(provider_id=provider.id, source="none", label="no-key"))
        return cls(providers=providers, models=tuple(models), credentials=tuple(credentials))

    @classmethod
    def all_builtin(cls) -> "RouterConfig":
        providers = tuple(BUILTIN_PROVIDERS.values())
        models = tuple(
            ModelDefinition(provider_id=provider.id, id=DEFAULT_MODELS.get(provider.id, "default"))
            for provider in providers
        )
        credentials = tuple(
            SecretBinding(provider_id=provider.id, source="none", label="no-key")
            for provider in providers
            if not provider.requires_api_key
        )
        return cls(providers=providers, models=models, credentials=credentials)


@dataclass(frozen=True)
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8090

    @classmethod
    def from_env(cls) -> "ServerConfig":
        host = os.environ.get("LLM_ROUTE_HOST", "127.0.0.1")
        try:
            port = int(os.environ.get("LLM_ROUTE_PORT", "8090"))
        except ValueError:
            port = 8090
        return cls(host=host, port=port)


def _csv(value: Optional[str]) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(item.strip() for item in value.split(",") if item.strip())
