from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class UsageCounters:
    minute_requests: int = 0
    minute_tokens: int = 0
    day_requests: int = 0
    day_tokens: int = 0
    day_neurons: int = 0
    month_requests: int = 0
    month_tokens: int = 0
    month_credits_usd: float = 0.0
    success_count: int = 0
    failure_count: int = 0


@dataclass
class CircuitState:
    failure_count: int = 0
    success_count: int = 0
    opened_at: Optional[datetime] = None
    cooldown_until: Optional[datetime] = None
    reason: Optional[str] = None
    last_error_class: Optional[str] = None
    last_status_code: Optional[int] = None

    def active(self, now: Optional[datetime] = None) -> bool:
        now = now or utc_now()
        if self.cooldown_until is None:
            return False
        if now >= self.cooldown_until:
            self.cooldown_until = None
            self.reason = None
            return False
        return True


@dataclass
class RouterState:
    usage: dict[str, UsageCounters] = field(default_factory=dict)
    circuits: dict[str, CircuitState] = field(default_factory=dict)

    def usage_for(self, key: str) -> UsageCounters:
        return self.usage.setdefault(key, UsageCounters())

    def circuit_for(self, key: str) -> CircuitState:
        return self.circuits.setdefault(key, CircuitState())

    def is_cooling_down(self, key: str) -> bool:
        return self.circuit_for(key).active()

    def to_public_dict(self) -> dict:
        return {
            "usage": {
                key: {
                    "minute_requests": value.minute_requests,
                    "day_requests": value.day_requests,
                    "month_requests": value.month_requests,
                    "success_count": value.success_count,
                    "failure_count": value.failure_count,
                }
                for key, value in self.usage.items()
            },
            "circuits": {
                key: {
                    "failure_count": value.failure_count,
                    "success_count": value.success_count,
                    "cooldown_until": value.cooldown_until.isoformat() if value.cooldown_until else None,
                    "reason": value.reason,
                    "last_error_class": value.last_error_class,
                    "last_status_code": value.last_status_code,
                }
                for key, value in self.circuits.items()
            },
        }

