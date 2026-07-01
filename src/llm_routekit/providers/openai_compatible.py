from __future__ import annotations

import json
import urllib.request
from typing import Any, Mapping, Optional

from ..models import ChatRequest, ChatResponse, ModelDefinition, RouteInfo, Usage
from .base import BaseProvider


class OpenAICompatibleProvider(BaseProvider):
    provider_id = "openai"

    def __init__(self, *, provider_id: str = "openai", base_url: str = "https://api.openai.com/v1") -> None:
        self.provider_id = provider_id
        self.base_url = base_url.rstrip("/")

    def list_models(self) -> list[ModelDefinition]:
        return []

    def chat(self, request: ChatRequest, route: RouteInfo, api_key: str, *, timeout_s: float = 60.0) -> ChatResponse:
        payload: dict[str, Any] = {
            "model": route.model_id,
            "messages": [message.to_dict() for message in request.messages],
        }
        if request.temperature is not None:
            payload["temperature"] = request.temperature
        if request.max_output_tokens is not None:
            payload["max_tokens"] = request.max_output_tokens
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        choice = (body.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        text = message.get("content") or ""
        usage = _usage(body.get("usage") or {})
        raw: Optional[Mapping[str, Any]] = body if request.include_raw else None
        return ChatResponse(text=text, route=route, usage=usage, finish_reason=choice.get("finish_reason"), raw=raw)


def _usage(payload: Mapping[str, Any]) -> Usage:
    return Usage(
        input_tokens=payload.get("prompt_tokens"),
        output_tokens=payload.get("completion_tokens"),
        total_tokens=payload.get("total_tokens"),
    )
