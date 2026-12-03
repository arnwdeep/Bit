"""Hybrid AI Brain router combining Cloud (OpenAI), Local (Ollama), and deterministic fallback."""

from __future__ import annotations

import re
from typing import Any

from bit.ai.models import AIResponse, ProviderHealth, ProviderKind, ToolCallRequest
from bit.ai.ollama_client import OllamaClient, OllamaClientError
from bit.ai.openai_client import OpenAIClient, OpenAIClientError
from bit.ai.prompts import BIT_TOOLS_SCHEMA, build_system_prompt
from bit.config.settings import AIMode, BitSettings
from bit.utils.events import EventBus, EventType
from bit.utils.logging_setup import get_logger

logger = get_logger("ai.router")

PRIVATE_OR_LOCAL_CUES = (
    "private",
    "offline",
    "local",
    "password",
    "personal note",
    "my note",
    "open ",
    "close ",
    "launch ",
    "volume",
    "mute",
    "unmute",
    "screenshot",
    "create folder",
    "create file",
    "search files",
    "find file",
    "open folder",
)

COMPLEX_CLOUD_CUES = (
    "analyze",
    "architect",
    "compare",
    "explain in detail",
    "research",
    "write a comprehensive",
    "refactor",
    "debug",
    "strategy",
    "summarize",
    "plan",
)


class HybridAIRouter:
    """Selects between Cloud (OpenAI) and Local (Ollama) with graceful failover."""

    def __init__(
        self,
        settings: BitSettings,
        openai_client: OpenAIClient | None = None,
        ollama_client: OllamaClient | None = None,
        event_bus: EventBus | None = None,
    ) -> None:
        self._settings = settings
        self._openai = openai_client or OpenAIClient(settings)
        self._ollama = ollama_client or OllamaClient(settings)
        self._event_bus = event_bus

    def check_health(self) -> ProviderHealth:
        """Probe current availability of Cloud and Local AI providers."""
        local_models = self._ollama.list_models(timeout=1.5)
        local_ok = bool(local_models) or self._ollama.is_available(timeout=1.5)
        cloud_configured = self._openai.is_configured
        health = ProviderHealth(
            cloud_configured=cloud_configured,
            cloud_available=cloud_configured,
            local_available=local_ok,
            active_cloud_model=self._settings.openai_model,
            active_local_model=self._settings.ollama_model,
            local_models=local_models,
        )
        if self._event_bus:
            self._event_bus.publish(EventType.PROVIDER_STATUS, **health.model_dump())
        return health

    def choose_primary_provider(self, user_text: str) -> tuple[ProviderKind, str]:
        """Decide whether Cloud or Local AI should be attempted first."""
        mode = self._settings.ai_mode
        if mode == AIMode.LOCAL:
            return ProviderKind.LOCAL, "Configured for local-only / local-first mode."
        if mode == AIMode.CLOUD:
            if self._openai.is_configured:
                return ProviderKind.CLOUD, "Configured for cloud-first mode."
            return ProviderKind.LOCAL, "Cloud requested, but OpenAI API key is not configured; using local."

        # AUTO mode: intelligent hybrid routing
        lower = user_text.strip().lower()
        if any(cue in lower for cue in PRIVATE_OR_LOCAL_CUES) and len(lower) < 120:
            return ProviderKind.LOCAL, "Simple or private local task routed to Ollama."

        if len(lower.split()) >= 18 or any(cue in lower for cue in COMPLEX_CLOUD_CUES):
            if self._openai.is_configured:
                return ProviderKind.CLOUD, "Complex reasoning task routed to OpenAI cloud."
            return ProviderKind.LOCAL, "Complex task fell back to local Ollama (no OpenAI key)."

        if self._ollama.is_available(timeout=0.8):
            return ProviderKind.LOCAL, "General query routed locally for speed and privacy."
        if self._openai.is_configured:
            return ProviderKind.CLOUD, "Local Ollama unavailable; routing to OpenAI cloud."
        return ProviderKind.LOCAL, "Defaulting to local route."

    def generate(
        self,
        user_text: str,
        history: list[dict[str, str]] | None = None,
        memory_context: str = "",
        tools: list[dict[str, Any]] | None = BIT_TOOLS_SCHEMA,
    ) -> AIResponse:
        """Route a user request through Cloud/Local AI with automatic failover."""
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": build_system_prompt(memory_context)}
        ]
        if history:
            messages.extend(history[-10:])
        messages.append({"role": "user", "content": user_text})

        primary, reason = self.choose_primary_provider(user_text)
        secondary = ProviderKind.CLOUD if primary == ProviderKind.LOCAL else ProviderKind.LOCAL

        # Fast deterministic shortcut when no external AI providers are configured/running
        # or if primary & secondary both fail.
        errors: list[str] = []

        for attempt_idx, provider in enumerate((primary, secondary)):
            try:
                if provider == ProviderKind.CLOUD:
                    if not self._openai.is_configured:
                        raise OpenAIClientError("OpenAI API key not configured.")
                    resp = self._openai.chat(messages=messages, tools=tools)
                    resp.routing_reason = reason if attempt_idx == 0 else f"Failed over to Cloud ({'; '.join(errors)})"
                    resp.failed_over = attempt_idx > 0
                    resp.error_note = "; ".join(errors)
                    self._publish_active_provider(resp)
                    return resp

                if provider == ProviderKind.LOCAL:
                    resp = self._ollama.chat(messages=messages, tools=tools)
                    resp.routing_reason = reason if attempt_idx == 0 else f"Failed over to Local ({'; '.join(errors)})"
                    resp.failed_over = attempt_idx > 0
                    resp.error_note = "; ".join(errors)
                    self._publish_active_provider(resp)
                    return resp
            except (OpenAIClientError, OllamaClientError) as exc:
                err_msg = f"{provider.value}: {exc}"
                errors.append(err_msg)
                logger.warning("AI provider attempt failed (%s)", err_msg)

        # Deterministic offline fallback so core BIT commands work even without Ollama or OpenAI
        logger.info("Both AI providers unavailable; using deterministic local command parser.")
        fallback = self.deterministic_fallback(user_text, error_note="; ".join(errors))
        self._publish_active_provider(fallback)
        return fallback

    def _publish_active_provider(self, response: AIResponse) -> None:
        if self._event_bus:
            self._event_bus.publish(
                EventType.PROVIDER_STATUS,
                active_provider=response.provider_used.value,
                active_model=response.model_used,
                failed_over=response.failed_over,
                cloud_configured=self._openai.is_configured,
            )

    @staticmethod
    def deterministic_fallback(user_text: str, error_note: str = "") -> AIResponse:
        """Parse common desktop/browser/memory commands locally when AI backends are offline."""
        text = user_text.strip()
        lower = text.lower()

        def _resp(reply: str, calls: list[ToolCallRequest] | None = None) -> AIResponse:
            return AIResponse(
                reply_text=reply,
                provider_used=ProviderKind.DETERMINISTIC,
                model_used="bit-rule-engine",
                tool_calls=calls or [],
                routing_reason="Offline deterministic command parser",
                failed_over=bool(error_note),
                error_note=error_note,
            )

        if match := re.match(r"^(?:open|launch|start)\s+(?:app\s+)?(.+)$", lower):
            target = match.group(1).strip()
            if "." in target and " " not in target and target.startswith(("http", "www.")):
                return _resp(
                    f"Opening {target} in browser.",
                    [ToolCallRequest(tool_name="browser_open_url", arguments={"url": target})],
                )
            if target in {"folder", "documents", "desktop", "downloads"} or "\\" in target or "/" in target:
                return _resp(
                    f"Opening folder {target}.",
                    [ToolCallRequest(tool_name="open_folder", arguments={"path": target})],
                )
            return _resp(
                f"Opening {target}.",
                [ToolCallRequest(tool_name="open_application", arguments={"app_name": target})],
            )

        if match := re.match(r"^(?:close|quit|exit)\s+(.+)$", lower):
            target = match.group(1).strip()
            return _resp(
                f"Requesting permission to close {target}.",
                [ToolCallRequest(tool_name="close_application", arguments={"app_name": target})],
            )

        if "screenshot" in lower:
            return _resp(
                "Taking a screenshot now.",
                [ToolCallRequest(tool_name="take_screenshot", arguments={})],
            )

        if "mute" in lower and "unmute" not in lower:
            return _resp(
                "Muting system volume.",
                [ToolCallRequest(tool_name="control_volume", arguments={"action": "mute"})],
            )

        if "unmute" in lower:
            return _resp(
                "Unmuting system volume.",
                [ToolCallRequest(tool_name="control_volume", arguments={"action": "unmute"})],
            )

        if match := re.search(r"(?:set\s+)?volume(?:\s+to)?\s+(\d{1,3})", lower):
            level = max(0, min(100, int(match.group(1))))
            return _resp(
                f"Setting volume to {level}%.",
                [ToolCallRequest(tool_name="control_volume", arguments={"action": "set", "level": level})],
            )

        if "volume up" in lower or "increase volume" in lower:
            return _resp(
                "Increasing volume.",
                [ToolCallRequest(tool_name="control_volume", arguments={"action": "up"})],
            )

        if "volume down" in lower or "decrease volume" in lower:
            return _resp(
                "Decreasing volume.",
                [ToolCallRequest(tool_name="control_volume", arguments={"action": "down"})],
            )

        if match := re.match(r"^(?:search(?:\s+the\s+web)?\s+for|google|look\s+up)\s+(.+)$", lower):
            query = text[match.start(1):].strip()
            return _resp(
                f"Searching the web for '{query}'.",
                [ToolCallRequest(tool_name="browser_search", arguments={"query": query})],
            )

        if match := re.match(r"^(?:find|search)\s+files?\s+(?:named\s+|for\s+)?(.+)$", lower):
            query = text[match.start(1):].strip()
            return _resp(
                f"Searching allowlisted directories for '{query}'.",
                [ToolCallRequest(tool_name="search_files", arguments={"query": query})],
            )

        if match := re.match(r"^(?:take\s+a\s+note|save\s+note|note)\s*:?\s*(.+)$", lower):
            content = text[match.start(1):].strip()
            return _resp(
                "Saving that note to BIT memory.",
                [
                    ToolCallRequest(
                        tool_name="memory_save_note",
                        arguments={"title": content[:40], "content": content},
                    )
                ],
            )

        return _resp(
            "I couldn't reach OpenAI or local Ollama right now. "
            "Configure an OPENAI_API_KEY in .env or start Ollama locally for full conversational reasoning, "
            "or ask me to open apps, control volume, take screenshots, manage files, or search the web."
        )
