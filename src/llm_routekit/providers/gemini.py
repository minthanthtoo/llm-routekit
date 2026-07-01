from __future__ import annotations

import json
import urllib.request
from urllib.parse import urlencode
from typing import Any, Mapping, Optional

from ..models import ChatRequest, ChatResponse, ModelDefinition, RouteInfo
from .base import BaseProvider


class GeminiProvider(BaseProvider):
    provider_id = "gemini"

    def __init__(
        self,
        *,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
    ) -> None:
        self.base_url = base_url

    def list_models(self) -> list[ModelDefinition]:
        return []

    def chat(self, request: ChatRequest, route: RouteInfo, api_key: str, *, timeout_s: float = 60.0) -> ChatResponse:
        system_parts = []
        user_parts = []
        for message in request.messages:
            if message.role == "system":
                system_parts.append({"text": message.content})
            else:
                user_parts.append({"text": message.content})
        payload: dict[str, Any] = {"contents": [{"role": "user", "parts": user_parts or [{"text": ""}]}]}
        if system_parts:
            payload["systemInstruction"] = {"parts": system_parts}
        if request.temperature is not None:
            payload["generationConfig"] = {"temperature": request.temperature}
        url = self._build_url(route.model_id, api_key)
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        text = _extract_text(body)
        raw: Optional[Mapping[str, Any]] = body if request.include_raw else None
        return ChatResponse(text=text, route=route, raw=raw)

    def _build_url(self, model: str, api_key: str) -> str:
        if "{model}" in self.base_url or "{key}" in self.base_url:
            return self.base_url.format(model=model, key=api_key)
        joiner = "&" if "?" in self.base_url else "?"
        return f"{self.base_url}{joiner}{urlencode({'key': api_key})}"


def _extract_text(body: Mapping[str, Any]) -> str:
    candidates = body.get("candidates") or []
    parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
    if not parts:
        return ""
    return str(parts[0].get("text", ""))

