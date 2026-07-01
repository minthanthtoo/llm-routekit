from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from typing import Mapping, Optional

from .config import BUILTIN_PROVIDERS, RouterConfig
from .errors import (
    AllRoutesCoolingDown,
    ModelNotFoundError,
    NoRouteAvailable,
    ProviderRequestError,
    ProviderServerError,
    QuotaExceededError,
    RateLimitError,
    TransientProviderError,
)
from .models import (
    ChatRequest,
    ChatResponse,
    ModelDefinition,
    ModelMetrics,
    ProviderDefinition,
    QuotaPolicy,
    RejectedRoute,
    RouteCandidate,
    RouteInfo,
    RoutePlan,
)
from .providers import GeminiProvider, NullProvider, OpenAICompatibleProvider, ProviderAdapter
from .secrets import SecretBinding
from .state import RouterState, utc_now


class Router:
    def __init__(
        self,
        config: RouterConfig,
        *,
        providers: Optional[Mapping[str, ProviderAdapter]] = None,
        state: Optional[RouterState] = None,
    ) -> None:
        self.config = config
        self.state = state or RouterState()
        self.providers: dict[str, ProviderAdapter] = dict(providers or {})
        for provider in config.providers:
            self.providers.setdefault(provider.id, _default_adapter(provider))

    @classmethod
    def from_env(cls) -> "Router":
        return cls(RouterConfig.from_env())

    def list_providers(self) -> list[ProviderDefinition]:
        return list(self.config.providers)

    def list_models(self, provider: Optional[str] = None) -> list[ModelDefinition]:
        models = list(self.config.models)
        if provider:
            models = [model for model in models if model.provider_id == provider]
        return models

    def plan(self, request: ChatRequest) -> RoutePlan:
        candidates, rejected = self._build_candidates(request)
        scored: list[RouteCandidate] = []
        cooling = 0
        for candidate in candidates:
            route = candidate.public_route()
            if self.state.is_cooling_down(route.state_key()):
                cooling += 1
                rejected.append(RejectedRoute(candidate.provider.id, candidate.model.id, "cooling_down"))
                continue
            quota_allowed, quota_score = self._quota_availability(candidate, request)
            if not quota_allowed:
                rejected.append(RejectedRoute(candidate.provider.id, candidate.model.id, "quota_reserved"))
                continue
            score = self._score(candidate, quota_score)
            scored.append(replace(candidate, score=score, quota_availability=quota_score))

        scored.sort(key=lambda item: (-(item.score or 0), -(item.quota_availability or 0), item.provider.id, item.model.id, item.credential_fingerprint))
        routes = [item.public_route() for item in scored]
        primary = routes[0] if routes else None
        fallbacks = tuple(routes[1 : 1 + self.config.policy.fallback_count])
        summary = {
            "candidates": len(candidates),
            "eligible": len(routes),
            "rejected": len(rejected),
            "cooling_down": cooling,
        }
        return RoutePlan(primary=primary, fallbacks=fallbacks, rejected=tuple(rejected), summary=summary)

    def chat(self, request: ChatRequest) -> ChatResponse:
        plan = self.plan(request)
        routes = tuple(route for route in (plan.primary, *plan.fallbacks) if route is not None)
        if not routes:
            if plan.summary.get("cooling_down"):
                raise AllRoutesCoolingDown("All matching routes are cooling down.")
            raise NoRouteAvailable("No route available.")

        last_error: Optional[ProviderRequestError] = None
        for route in routes:
            adapter = self.providers[route.provider_id]
            secret = self._secret_for(route)
            try:
                response = adapter.chat(request, route, secret.resolve(), timeout_s=self.config.timeout_s)
                self._record_success(route, request)
                return response
            except Exception as exc:
                error = adapter.classify_error(exc, provider_id=route.provider_id, model_id=route.model_id)
                last_error = error
                self._record_failure(route, request, error)
                if isinstance(error, ModelNotFoundError):
                    continue
                if isinstance(error, (RateLimitError, QuotaExceededError, TransientProviderError, ProviderServerError)):
                    continue
                continue
        if last_error:
            raise last_error
        raise NoRouteAvailable("No route available.")

    def _build_candidates(self, request: ChatRequest) -> tuple[list[RouteCandidate], list[RejectedRoute]]:
        rejected: list[RejectedRoute] = []
        candidates: list[RouteCandidate] = []
        provider_map = {provider.id: provider for provider in self.config.providers}
        for model in self.config.models:
            provider = provider_map.get(model.provider_id)
            if not provider:
                rejected.append(RejectedRoute(model.provider_id, model.id, "provider_not_configured"))
                continue
            if request.provider and provider.id != request.provider:
                continue
            if request.model and model.id != request.model:
                continue
            reason = self._reject_reason(provider, model, request)
            if reason:
                rejected.append(RejectedRoute(provider.id, model.id, reason))
                continue
            secrets = [secret for secret in self.config.credentials if secret.provider_id == provider.id]
            if provider.requires_api_key:
                secrets = [secret for secret in secrets if secret.fingerprint != "unresolved"]
            if not secrets and not provider.requires_api_key:
                secrets = [SecretBinding(provider_id=provider.id, source="none", label="no-key")]
            for secret in secrets:
                candidates.append(
                    RouteCandidate(
                        provider=provider,
                        model=model,
                        credential_label=secret.safe_label,
                        credential_fingerprint=secret.fingerprint,
                        quota=self._quota_for(provider.id, model.id),
                        metrics=ModelMetrics(),
                    )
                )
        return candidates, rejected

    def _reject_reason(self, provider: ProviderDefinition, model: ModelDefinition, request: ChatRequest) -> Optional[str]:
        policy = self.config.policy
        if provider.id in policy.avoid_providers:
            return "provider_avoided"
        if model.id in policy.avoid_models:
            return "model_avoided"
        if policy.min_context_tokens and model.context_tokens and model.context_tokens < policy.min_context_tokens:
            return "context_too_small"
        for capability in policy.required_capabilities:
            if not model.capabilities.get(capability, False):
                return f"missing_capability:{capability}"
        adapter = self.providers.get(provider.id)
        if adapter and hasattr(adapter, "supports") and not adapter.supports(model, request):  # type: ignore[attr-defined]
            return "provider_does_not_support_request"
        return None

    def _quota_for(self, provider_id: str, model_id: str) -> Optional[QuotaPolicy]:
        fallback = None
        for quota in self.config.quotas:
            if quota.provider_id != provider_id:
                continue
            if quota.model_id == model_id:
                return quota
            if quota.model_id == "*":
                fallback = quota
        return fallback

    def _quota_availability(self, candidate: RouteCandidate, request: ChatRequest) -> tuple[bool, float]:
        quota = candidate.quota
        if quota is None:
            return True, 0.55
        route = candidate.public_route()
        usage = self.state.usage_for(route.state_key())
        tokens = request.estimated_tokens()
        reserve = self.config.policy.reserve_quota_fraction
        checks = [
            _remaining_ratio(quota.rpm, usage.minute_requests, 1, reserve),
            _remaining_ratio(quota.tpm, usage.minute_tokens, tokens, reserve),
            _remaining_ratio(quota.rpd, usage.day_requests, 1, reserve),
            _remaining_ratio(quota.tpd, usage.day_tokens, tokens, reserve),
            _remaining_ratio(quota.monthly_requests, usage.month_requests, 1, reserve),
            _remaining_ratio(quota.monthly_tokens, usage.month_tokens, tokens, reserve),
            _remaining_ratio(quota.daily_neurons, usage.day_neurons, 0, reserve),
            _remaining_ratio(quota.monthly_credits_usd, usage.month_credits_usd, 0, reserve),
        ]
        known = [item for item in checks if item is not None]
        if any(item < 0 for item in known):
            return False, 0.0
        if not known:
            return True, 0.55
        return True, min(known)

    def _score(self, candidate: RouteCandidate, quota_score: float) -> float:
        metrics = candidate.metrics
        quality = 0.50 if metrics.quality is None else metrics.quality
        latency = 0.45 if metrics.latency is None else metrics.latency
        speed = 0.45 if metrics.speed is None else metrics.speed
        reliability = 0.55 if metrics.reliability is None else metrics.reliability
        score = quality * 0.25 + quota_score * 0.25 + latency * 0.20 + speed * 0.15 + reliability * 0.15
        if candidate.provider.id in self.config.policy.preferred_providers:
            score += 0.05
        if candidate.model.id in self.config.policy.preferred_models:
            score += 0.04
        if candidate.quota and candidate.quota.confidence == "high":
            score += 0.03
        elif candidate.quota is None:
            score -= 0.08
        return round(score, 6)

    def _secret_for(self, route: RouteInfo) -> SecretBinding:
        for secret in self.config.credentials:
            if secret.provider_id == route.provider_id and secret.safe_label == route.credential_label and secret.fingerprint == route.credential_fingerprint:
                return secret
        if route.provider_id == "null":
            return SecretBinding(provider_id="null", source="none", label="no-key")
        raise NoRouteAvailable(f"No credential binding found for provider {route.provider_id}.")

    def _record_success(self, route: RouteInfo, request: ChatRequest) -> None:
        usage = self.state.usage_for(route.state_key())
        tokens = request.estimated_tokens()
        usage.minute_requests += 1
        usage.day_requests += 1
        usage.month_requests += 1
        usage.minute_tokens += tokens
        usage.day_tokens += tokens
        usage.month_tokens += tokens
        usage.success_count += 1
        circuit = self.state.circuit_for(route.state_key())
        circuit.success_count += 1
        circuit.cooldown_until = None
        circuit.reason = None

    def _record_failure(self, route: RouteInfo, request: ChatRequest, error: ProviderRequestError) -> None:
        usage = self.state.usage_for(route.state_key())
        usage.failure_count += 1
        circuit = self.state.circuit_for(route.state_key())
        circuit.failure_count += 1
        circuit.last_error_class = error.__class__.__name__
        circuit.last_status_code = error.status_code
        now = utc_now()
        if isinstance(error, RateLimitError):
            cooldown = error.retry_after_s or self.config.rate_limit_cooldown_s
        elif isinstance(error, QuotaExceededError):
            cooldown = error.retry_after_s or 6 * 3600.0
        elif isinstance(error, ProviderServerError):
            cooldown = 120.0
        elif isinstance(error, TransientProviderError):
            cooldown = 5.0
        else:
            cooldown = 0.0
        if cooldown:
            circuit.opened_at = now
            circuit.cooldown_until = now + timedelta(seconds=min(cooldown, 24 * 3600.0))
            circuit.reason = error.error_type


def _remaining_ratio(total: Optional[float], used: float, cost: float, reserve_fraction: float) -> Optional[float]:
    if total is None:
        return None
    usable = max(0.0, total * (1.0 - reserve_fraction))
    if used + cost > usable:
        return -1.0
    return max(0.0, (usable - used - cost) / max(1.0, usable))


def _default_adapter(provider: ProviderDefinition) -> ProviderAdapter:
    if provider.id == "null":
        return NullProvider("{prompt}")
    if provider.api_style == "gemini":
        return GeminiProvider(base_url=provider.base_url or BUILTIN_PROVIDERS["gemini"].base_url or "")
    if provider.api_style == "openai-compatible":
        return OpenAICompatibleProvider(provider_id=provider.id, base_url=provider.base_url or "https://api.openai.com/v1")
    return NullProvider()

