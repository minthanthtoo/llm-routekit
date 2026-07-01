from __future__ import annotations

import json
import socket
import ssl
import urllib.error
from typing import Any, Optional, Protocol

from ..errors import (
    AuthenticationError,
    MalformedProviderResponse,
    ModelNotFoundError,
    PermissionDeniedError,
    ProviderRequestError,
    ProviderServerError,
    RateLimitError,
    TransientProviderError,
)
from ..models import ChatRequest, ChatResponse, ModelDefinition, RouteInfo
from ..redaction import redact


class ProviderAdapter(Protocol):
    provider_id: str

    def list_models(self) -> list[ModelDefinition]:
        ...

    def chat(self, request: ChatRequest, route: RouteInfo, api_key: str, *, timeout_s: float = 60.0) -> ChatResponse:
        ...

    def classify_error(self, exc: Exception, *, provider_id: Optional[str] = None, model_id: Optional[str] = None) -> ProviderRequestError:
        ...


class BaseProvider:
    provider_id = "base"

    def list_models(self) -> list[ModelDefinition]:
        return []

    def supports(self, model: ModelDefinition, request: ChatRequest) -> bool:
        return bool(model.capabilities.get("chat", True))

    def classify_error(self, exc: Exception, *, provider_id: Optional[str] = None, model_id: Optional[str] = None) -> ProviderRequestError:
        provider = provider_id or self.provider_id
        if isinstance(exc, ProviderRequestError):
            return exc
        if isinstance(exc, urllib.error.HTTPError):
            body = ""
            try:
                body = exc.read().decode("utf-8", "replace")
            except Exception:
                body = ""
            retry_after = _retry_after(getattr(exc, "headers", None))
            message = redact(f"Provider HTTP {exc.code}: {body or exc.reason}")
            if exc.code == 401:
                return AuthenticationError(message, provider_id=provider, model_id=model_id, status_code=exc.code, retry_after_s=retry_after)
            if exc.code == 403:
                if "quota" in body.lower() or "rate" in body.lower():
                    return RateLimitError(message, provider_id=provider, model_id=model_id, status_code=exc.code, retry_after_s=retry_after)
                return PermissionDeniedError(message, provider_id=provider, model_id=model_id, status_code=exc.code, retry_after_s=retry_after)
            if exc.code == 404:
                return ModelNotFoundError(message, provider_id=provider, model_id=model_id, status_code=exc.code)
            if exc.code == 429:
                return RateLimitError(message, provider_id=provider, model_id=model_id, status_code=exc.code, retry_after_s=retry_after)
            if exc.code in {408, 409, 425}:
                return TransientProviderError(message, provider_id=provider, model_id=model_id, status_code=exc.code, retry_after_s=retry_after)
            if exc.code in {500, 502, 503, 504}:
                return ProviderServerError(message, provider_id=provider, model_id=model_id, status_code=exc.code, retry_after_s=retry_after)
            return ProviderRequestError(message, provider_id=provider, model_id=model_id, status_code=exc.code, retry_after_s=retry_after)
        if isinstance(exc, (urllib.error.URLError, socket.timeout, TimeoutError, ssl.SSLError)):
            return TransientProviderError(redact(str(exc)), provider_id=provider, model_id=model_id)
        if isinstance(exc, (json.JSONDecodeError, KeyError, IndexError, TypeError)):
            return MalformedProviderResponse(redact(str(exc)), provider_id=provider, model_id=model_id)
        return ProviderRequestError(redact(str(exc)), provider_id=provider, model_id=model_id)


def _retry_after(headers: Any) -> Optional[float]:
    if not headers:
        return None
    try:
        value = headers.get("Retry-After")
    except Exception:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None

