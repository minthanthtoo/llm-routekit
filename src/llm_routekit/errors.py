from __future__ import annotations

from typing import Optional

from .redaction import redact


class RouterError(Exception):
    """Base class for router failures."""


class ConfigurationError(RouterError):
    """Raised when router configuration is invalid."""


class NoProviderConfigured(ConfigurationError):
    """Raised when no provider is configured."""


class NoKeysConfigured(ConfigurationError):
    """Raised when a provider requires a key and none is configured."""


class NoModelsConfigured(ConfigurationError):
    """Raised when no models are configured."""


class NoRouteAvailable(RouterError):
    """Raised when planning cannot produce a route."""


class QuotaReserved(NoRouteAvailable):
    """Raised when all routes are blocked by quota reserve policy."""


class AllRoutesCoolingDown(NoRouteAvailable):
    """Raised when all matching routes are cooling down."""


class ProviderRequestError(RouterError):
    """Normalized provider request failure."""

    error_type = "provider_failed"

    def __init__(
        self,
        message: str,
        *,
        provider_id: Optional[str] = None,
        model_id: Optional[str] = None,
        status_code: Optional[int] = None,
        retry_after_s: Optional[float] = None,
    ) -> None:
        super().__init__(redact(message))
        self.provider_id = provider_id
        self.model_id = model_id
        self.status_code = status_code
        self.retry_after_s = retry_after_s

    def to_public_dict(self) -> dict:
        payload = {
            "error": self.error_type,
            "message": redact(str(self)),
        }
        if self.provider_id:
            payload["provider"] = self.provider_id
        if self.model_id:
            payload["model"] = self.model_id
        if self.status_code is not None:
            payload["status_code"] = self.status_code
        if self.retry_after_s is not None:
            payload["retry_after_s"] = int(self.retry_after_s)
        return payload


class AuthenticationError(ProviderRequestError):
    error_type = "authentication_failed"


class PermissionDeniedError(ProviderRequestError):
    error_type = "permission_denied"


class RateLimitError(ProviderRequestError):
    error_type = "rate_limited"


class QuotaExceededError(ProviderRequestError):
    error_type = "quota_exceeded"


class ModelNotFoundError(ProviderRequestError):
    error_type = "model_not_found"


class UnsupportedCapabilityError(ProviderRequestError):
    error_type = "unsupported_capability"


class TransientProviderError(ProviderRequestError):
    error_type = "transient_provider_error"


class ProviderServerError(ProviderRequestError):
    error_type = "provider_server_error"


class MalformedProviderResponse(ProviderRequestError):
    error_type = "malformed_provider_response"

