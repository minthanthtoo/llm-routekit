from __future__ import annotations

from ..models import ChatRequest, ChatResponse, ModelDefinition, RouteInfo, Usage
from .base import BaseProvider


class NullProvider(BaseProvider):
    provider_id = "null"

    def __init__(self, response_text: str = "ok", *, fail: Exception | None = None) -> None:
        self.response_text = response_text
        self.fail = fail

    def list_models(self) -> list[ModelDefinition]:
        return [ModelDefinition(provider_id="null", id="null-echo")]

    def supports(self, model: ModelDefinition, request: ChatRequest) -> bool:
        if model.provider_id == "null":
            return model.id == "null-echo"
        return True

    def chat(self, request: ChatRequest, route: RouteInfo, api_key: str = "", *, timeout_s: float = 60.0) -> ChatResponse:
        if self.fail:
            raise self.fail
        text = self.response_text
        if text == "{prompt}":
            text = request.text_prompt()
        return ChatResponse(
            text=text,
            route=route,
            usage=Usage(input_tokens=max(1, len(request.text_prompt()) // 4), output_tokens=max(1, len(text) // 4)),
        )
