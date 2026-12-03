"""End-to-end integration tests for BitAssistant."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from bit.ai.models import AIResponse, ProviderKind, ToolCallRequest
from bit.ai.router import HybridAIRouter
from bit.config.settings import AIMode, BitSettings
from bit.core.assistant import BitAssistant


class _StubOpenAI:
    is_configured = False

    def chat(self, messages: list[dict[str, Any]], tools: Any = None, model: str | None = None) -> AIResponse:
        raise RuntimeError("unused")


class _StubOllama:
    def list_models(self, timeout: float = 2.0) -> list[str]:
        return ["llama3.2"]

    def is_available(self, timeout: float = 2.0) -> bool:
        return True

    def chat(self, messages: list[dict[str, Any]], tools: Any = None, model: str | None = None) -> AIResponse:
        user_msg = messages[-1]["content"]
        if "create folder" in user_msg.lower():
            return AIResponse(
                reply_text="Creating that folder inside your workspace.",
                provider_used=ProviderKind.LOCAL,
                model_used="llama3.2",
                tool_calls=[
                    ToolCallRequest(
                        tool_name="create_folder",
                        arguments={"path": "workspace_sub"},
                    )
                ],
            )
        return AIResponse(
            reply_text="BIT is online and ready.",
            provider_used=ProviderKind.LOCAL,
            model_used="llama3.2",
        )


def test_assistant_end_to_end_tools_memory_and_stop(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir(parents=True, exist_ok=True)
    settings = BitSettings(
        _env_file=None,
        BIT_AI_MODE=AIMode.LOCAL,
        BIT_VOICE_ENABLED=False,
        BIT_DB_PATH=tmp_path / "bit.db",
        BIT_LOG_DIR=tmp_path / "logs",
        BIT_SCREENSHOT_DIR=tmp_path / "shots",
        BIT_ALLOWED_DIRECTORIES=str(allowed),
    )
    router = HybridAIRouter(settings, openai_client=_StubOpenAI(), ollama_client=_StubOllama())
    assistant = BitAssistant(
        settings,
        ai_router=router,
        enable_voice=False,
        confirmation_handler=lambda req: True,
        configure_logging=False,
    )
    try:
        # 1. Conversational turn
        r1 = assistant.process_command("Hello BIT", speak_response=False)
        assert "BIT is online" in r1.reply_text
        assert r1.provider_used == ProviderKind.LOCAL

        # 2. Tool execution turn (folder inside allowlisted directory)
        r2 = assistant.process_command("Create folder workspace_sub", speak_response=False)
        assert len(r2.tool_results) == 1
        assert r2.tool_results[0].success is True
        assert (allowed / "workspace_sub").is_dir()

        # 3. Custom command shortcut
        assistant.memory.upsert_custom_command(
            trigger_phrase="quick note",
            action_description="Save a quick note",
            target_tool="memory_save_note",
            parameters={"title": "Quick", "content": "Captured via custom command"},
        )
        r3 = assistant.process_command("quick note", speak_response=False)
        assert len(r3.tool_results) == 1
        assert len(assistant.memory.list_notes(query="Captured")) == 1

        # 4. Emergency stop blocks execution until resumed
        assistant.emergency_stop_now("Test halt")
        r4 = assistant.process_command("Hello BIT", speak_response=False)
        assert r4.stopped is True

        assistant.resume_from_stop()
        r5 = assistant.process_command("Hello BIT", speak_response=False)
        assert r5.stopped is False
    finally:
        assistant.shutdown()
