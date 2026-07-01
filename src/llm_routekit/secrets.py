from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from typing import Iterable, Optional

from .errors import NoKeysConfigured


def fingerprint_secret(value: str, length: int = 12) -> str:
    if not value:
        return "nokey"
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


@dataclass(frozen=True)
class SecretBinding:
    provider_id: str
    source: str = "env"
    env: Optional[str] = None
    value: Optional[str] = None
    label: Optional[str] = None

    def resolve(self) -> str:
        if self.source == "env":
            if not self.env:
                raise NoKeysConfigured(f"No env var configured for provider {self.provider_id}.")
            value = os.environ.get(self.env, "")
        elif self.source == "value":
            value = self.value or ""
        elif self.source == "none":
            value = ""
        else:
            raise NoKeysConfigured(f"Unsupported secret source for provider {self.provider_id}.")
        if self.source != "none" and not value:
            raise NoKeysConfigured(f"No key configured for provider {self.provider_id}.")
        return value

    @property
    def safe_label(self) -> str:
        if self.label:
            return self.label
        if self.env:
            return f"env:{self.env}"
        return self.source

    @property
    def fingerprint(self) -> str:
        if self.source == "none":
            return "nokey"
        try:
            return fingerprint_secret(self.resolve())
        except NoKeysConfigured:
            return "unresolved"

    def public_id(self) -> str:
        return f"{self.safe_label}:{self.fingerprint}"

    def __repr__(self) -> str:
        return (
            f"SecretBinding(provider_id={self.provider_id!r}, source={self.source!r}, "
            f"label={self.safe_label!r}, fingerprint={self.fingerprint!r})"
        )


def env_bindings(provider_id: str, env_names: Iterable[str]) -> list[SecretBinding]:
    bindings: list[SecretBinding] = []
    seen: set[str] = set()
    for env in env_names:
        if env in seen:
            continue
        seen.add(env)
        if os.environ.get(env):
            bindings.append(SecretBinding(provider_id=provider_id, source="env", env=env, label=env))
    return bindings

