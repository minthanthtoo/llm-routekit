from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

from .redaction import redact, redact_object


@dataclass(frozen=True)
class ProviderDefinition:
    id: str
    name: str
    api_style: str
    base_url: Optional[str] = None
    requires_api_key: bool = True
    env_vars: tuple[str, ...] = ()
    status: str = "active"


@dataclass(frozen=True)
class ModelDefinition:
    provider_id: str
    id: str
    aliases: tuple[str, ...] = ()
    capabilities: Mapping[str, bool] = field(default_factory=lambda: {"chat": True})
    context_tokens: Optional[int] = None


@dataclass(frozen=True)
class QuotaPolicy:
    provider_id: str
    model_id: str = "*"
    rpm: Optional[float] = None
    rpd: Optional[float] = None
    tpm: Optional[float] = None
    tph: Optional[float] = None
    tpd: Optional[float] = None
    monthly_requests: Optional[float] = None
    monthly_tokens: Optional[float] = None
    daily_credits_usd: Optional[float] = None
    monthly_credits_usd: Optional[float] = None
    daily_neurons: Optional[float] = None
    concurrent_requests: Optional[float] = None
    source_type: str = "user-configured"
    confidence: str = "medium"


@dataclass(frozen=True)
class ModelMetrics:
    quality: Optional[float] = None
    latency: Optional[float] = None
    speed: Optional[float] = None
    reliability: Optional[float] = None


@dataclass(frozen=True)
class RoutingPolicy:
    reserve_quota_fraction: float = 0.10
    fallback_count: int = 3
    preferred_providers: tuple[str, ...] = ()
    preferred_models: tuple[str, ...] = ()
    avoid_providers: tuple[str, ...] = ()
    avoid_models: tuple[str, ...] = ()
    required_capabilities: tuple[str, ...] = ("chat",)
    min_context_tokens: Optional[int] = None


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str

    def to_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}


@dataclass(frozen=True)
class ChatRequest:
    messages: tuple[ChatMessage, ...]
    provider: Optional[str] = None
    model: Optional[str] = None
    temperature: Optional[float] = None
    max_output_tokens: Optional[int] = None
    estimated_input_tokens: Optional[int] = None
    estimated_output_tokens: Optional[int] = None
    metadata: Mapping[str, Any] = field(default_factory=dict)
    include_raw: bool = False

    @classmethod
    def user(cls, prompt: str, **kwargs: Any) -> "ChatRequest":
        return cls(messages=(ChatMessage("user", prompt),), **kwargs)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ChatRequest":
        messages = payload.get("messages")
        if messages is None and "prompt" in payload:
            messages = [{"role": "user", "content": str(payload.get("prompt") or "")}]
        parsed = tuple(ChatMessage(str(item.get("role", "user")), str(item.get("content", ""))) for item in messages or [])
        return cls(
            messages=parsed,
            provider=payload.get("provider"),
            model=payload.get("model"),
            temperature=payload.get("temperature"),
            max_output_tokens=payload.get("max_output_tokens"),
            estimated_input_tokens=payload.get("estimated_input_tokens"),
            estimated_output_tokens=payload.get("estimated_output_tokens"),
            include_raw=bool(payload.get("include_raw", False)),
        )

    def text_prompt(self) -> str:
        return "\n".join(message.content for message in self.messages if message.content)

    def estimated_tokens(self) -> int:
        if self.estimated_input_tokens is not None or self.estimated_output_tokens is not None:
            return int(self.estimated_input_tokens or 0) + int(self.estimated_output_tokens or 0)
        return max(1, len(self.text_prompt()) // 4 + int(self.max_output_tokens or 256))


@dataclass(frozen=True)
class RouteInfo:
    provider_id: str
    provider_name: str
    model_id: str
    credential_label: str
    credential_fingerprint: str
    score: Optional[float] = None
    quota_availability: Optional[float] = None

    def state_key(self) -> str:
        return f"{self.provider_id}::{self.model_id}::{self.credential_fingerprint}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "provider_name": self.provider_name,
            "model_id": self.model_id,
            "credential_label": redact(self.credential_label),
            "credential_fingerprint": self.credential_fingerprint,
            "score": self.score,
            "quota_availability": self.quota_availability,
        }


@dataclass(frozen=True)
class RouteCandidate:
    provider: ProviderDefinition
    model: ModelDefinition
    credential_label: str
    credential_fingerprint: str
    quota: Optional[QuotaPolicy] = None
    metrics: ModelMetrics = field(default_factory=ModelMetrics)
    score: Optional[float] = None
    quota_availability: Optional[float] = None

    def public_route(self) -> RouteInfo:
        return RouteInfo(
            provider_id=self.provider.id,
            provider_name=self.provider.name,
            model_id=self.model.id,
            credential_label=self.credential_label,
            credential_fingerprint=self.credential_fingerprint,
            score=self.score,
            quota_availability=self.quota_availability,
        )


@dataclass(frozen=True)
class RejectedRoute:
    provider_id: str
    model_id: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        return {"provider_id": self.provider_id, "model_id": self.model_id, "reason": self.reason}


@dataclass(frozen=True)
class RoutePlan:
    primary: Optional[RouteInfo]
    fallbacks: tuple[RouteInfo, ...] = ()
    rejected: tuple[RejectedRoute, ...] = ()
    summary: Mapping[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "primary": self.primary.to_dict() if self.primary else None,
            "fallbacks": [route.to_dict() for route in self.fallbacks],
            "rejected": [route.to_dict() for route in self.rejected],
            "summary": dict(self.summary),
        }


@dataclass(frozen=True)
class Usage:
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None

    def to_dict(self) -> dict[str, Optional[int]]:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass(frozen=True)
class ChatResponse:
    text: str
    route: RouteInfo
    usage: Optional[Usage] = None
    finish_reason: Optional[str] = None
    raw: Optional[Mapping[str, Any]] = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "text": self.text,
            "route": self.route.to_dict(),
        }
        if self.usage:
            payload["usage"] = self.usage.to_dict()
        if self.finish_reason:
            payload["finish_reason"] = self.finish_reason
        if self.raw is not None:
            payload["raw"] = redact_object(dict(self.raw))
        return payload
