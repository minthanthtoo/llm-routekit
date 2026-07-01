from __future__ import annotations

import json
import urllib.request
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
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
        contents = []
        for message in request.messages:
            if message.role == "system":
                system_parts.append({"text": message.content})
            else:
                role = "model" if message.role == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": message.content}]})
        payload: dict[str, Any] = {"contents": contents or [{"role": "user", "parts": [{"text": ""}]}]}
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
        if "{key}" in self.base_url:
            return self.base_url.format(model=model, key=api_key)
        if "{model}" in self.base_url:
            formatted = self.base_url.format(model=model)
            return _append_key_if_missing(formatted, api_key)
        joiner = "&" if "?" in self.base_url else "?"
        return f"{self.base_url}{joiner}{urlencode({'key': api_key})}"


def _extract_text(body: Mapping[str, Any]) -> str:
    candidates = body.get("candidates") or []
    parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
    if not parts:
        return ""
    return str(parts[0].get("text", ""))


def _append_key_if_missing(url: str, api_key: str) -> str:
    split = urlsplit(url)
    query = parse_qs(split.query)
    if "key" in query:
        return url
    joiner = "&" if split.query else ""
    query_string = split.query + joiner + urlencode({"key": api_key})
    return urlunsplit((split.scheme, split.netloc, split.path, query_string, split.fragment))
