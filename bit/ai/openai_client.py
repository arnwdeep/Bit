"""OpenAI cloud AI client wrapper for BIT."""

from __future__ import annotations

import json
from typing import Any

from bit.ai.models import AIResponse, ProviderKind, ToolCallRequest
from bit.config.settings import BitSettings
from bit.utils.logging_setup import get_logger

logger = get_logger("ai.openai")


class OpenAIClientError(RuntimeError):
    """Raised when the OpenAI API call fails or is unconfigured."""


class OpenAIClient:
    """Thin resilient wrapper over the official OpenAI Python SDK."""

    def __init__(self, settings: BitSettings) -> None:
        self._settings = settings
        self._client: Any = None

    @property
    def is_configured(self) -> bool:
        return self._settings.has_openai_key

    def _get_client(self) -> Any:
        api_key = self._settings.get_openai_api_key_value()
        if not api_key:
            raise OpenAIClientError("OpenAI API key is not configured.")
        if self._client is None:
            try:
                from openai import OpenAI
            except ImportError as exc:
                raise OpenAIClientError("The 'openai' package is not installed.") from exc
            self._client = OpenAI(
                api_key=api_key,
                timeout=self._settings.openai_timeout_seconds,
            )
        return self._client

    def reset_client(self) -> None:
        """Reset cached client (e.g. after settings update)."""
        self._client = None

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
    ) -> AIResponse:
        """Send a chat completion request to OpenAI and normalize tool calls."""
        client = self._get_client()
        target_model = model or self._settings.openai_model
        kwargs: dict[str, Any] = {
            "model": target_model,
            "messages": messages,
            "temperature": 0.4,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        try:
            completion = client.chat.completions.create(**kwargs)
        except Exception as exc:
            # Never expose raw API key details in exceptions
            raise OpenAIClientError(f"OpenAI request failed: {type(exc).__name__}") from exc

        choice = completion.choices[0]
        message = choice.message
        reply_text = (message.content or "").strip()

        parsed_calls: list[ToolCallRequest] = []
        raw_calls = getattr(message, "tool_calls", None) or []
        for call in raw_calls:
            fn = getattr(call, "function", None)
            if not fn:
                continue
            raw_args = getattr(fn, "arguments", "{}") or "{}"
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except json.JSONDecodeError:
                args = {}
            parsed_calls.append(
                ToolCallRequest(
                    id=str(getattr(call, "id", "")),
                    tool_name=str(getattr(fn, "name", "")),
                    arguments=args if isinstance(args, dict) else {},
                )
            )

        return AIResponse(
            reply_text=reply_text,
            provider_used=ProviderKind.CLOUD,
            model_used=target_model,
            tool_calls=parsed_calls,
        )
