"""Local Ollama AI client wrapper for BIT."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from bit.ai.models import AIResponse, ProviderKind, ToolCallRequest
from bit.config.settings import BitSettings
from bit.utils.logging_setup import get_logger

logger = get_logger("ai.ollama")


class OllamaClientError(RuntimeError):
    """Raised when local Ollama inference fails or is unreachable."""


class OllamaClient:
    """HTTP client for local Ollama inference via /api/chat and /api/tags."""

    def __init__(self, settings: BitSettings) -> None:
        self._settings = settings

    @property
    def base_url(self) -> str:
        return self._settings.ollama_base_url.rstrip("/")

    def list_models(self, timeout: float = 2.0) -> list[str]:
        """Return locally installed Ollama model names, or empty list if unreachable."""
        try:
            with httpx.Client(base_url=self.base_url, timeout=timeout) as client:
                resp = client.get("/api/tags")
                resp.raise_for_status()
                data = resp.json()
            models = data.get("models", [])
            return [str(m.get("name", "")) for m in models if m.get("name")]
        except Exception:
            return []

    def is_available(self, timeout: float = 2.0) -> bool:
        """Return True if Ollama server responds on /api/tags."""
        try:
            with httpx.Client(base_url=self.base_url, timeout=timeout) as client:
                resp = client.get("/api/tags")
                return resp.status_code == 200
        except Exception:
            return False

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
    ) -> AIResponse:
        """Send a chat request to local Ollama and parse any structured tool calls."""
        target_model = model or self._settings.ollama_model
        payload: dict[str, Any] = {
            "model": target_model,
            "messages": messages,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools

        try:
            with httpx.Client(
                base_url=self.base_url,
                timeout=self._settings.ollama_timeout_seconds,
            ) as client:
                resp = client.post("/api/chat", json=payload)
                # Some smaller/older Ollama models reject the 'tools' field with 400; retry without tools
                if resp.status_code == 400 and "tools" in payload:
                    payload.pop("tools", None)
                    resp = client.post("/api/chat", json=payload)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            raise OllamaClientError(f"Ollama request failed: {exc}") from exc

        message = data.get("message", {}) or {}
        reply_text = str(message.get("content", "") or "").strip()

        parsed_calls: list[ToolCallRequest] = []
        for idx, call in enumerate(message.get("tool_calls", []) or []):
            fn = call.get("function", {}) or {}
            name = str(fn.get("name", "")).strip()
            if not name:
                continue
            raw_args = fn.get("arguments", {})
            if isinstance(raw_args, str):
                try:
                    raw_args = json.loads(raw_args)
                except json.JSONDecodeError:
                    raw_args = {}
            parsed_calls.append(
                ToolCallRequest(
                    id=f"ollama_{idx}",
                    tool_name=name,
                    arguments=raw_args if isinstance(raw_args, dict) else {},
                )
            )

        if not parsed_calls and reply_text:
            parsed_calls = self._extract_inline_tool_json(reply_text)

        return AIResponse(
            reply_text=reply_text,
            provider_used=ProviderKind.LOCAL,
            model_used=target_model,
            tool_calls=parsed_calls,
        )

    @staticmethod
    def _extract_inline_tool_json(text: str) -> list[ToolCallRequest]:
        """Extract JSON tool call objects if a local model emits inline JSON instead of tool_calls."""
        match = re.search(r"```json\s*(\{.*?\})\s*```", text, re.DOTALL)
        candidate = match.group(1) if match else ""
        if not candidate:
            return []
        try:
            obj = json.loads(candidate)
        except json.JSONDecodeError:
            return []
        if isinstance(obj, dict) and "tool_name" in obj:
            args = obj.get("arguments", {})
            return [
                ToolCallRequest(
                    id="ollama_inline_0",
                    tool_name=str(obj["tool_name"]),
                    arguments=args if isinstance(args, dict) else {},
                )
            ]
        return []
