"""Central BIT orchestrator integrating Hybrid AI, tools, memory, security, and voice."""

from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from pydantic import BaseModel, Field

from bit.ai.models import AIResponse, ProviderHealth, ProviderKind
from bit.ai.router import HybridAIRouter
from bit.config.settings import BitSettings
from bit.memory.store import MemoryStore
from bit.security.emergency import EmergencyStopController, EmergencyStoppedError
from bit.security.policy import ConfirmationHandler, SecurityPolicy
from bit.tools.browser import BrowserController
from bit.tools.desktop import DesktopController
from bit.tools.registry import ToolRegistry, ToolResult
from bit.utils.events import AssistantState, EventBus, EventType
from bit.utils.logging_setup import get_logger, setup_logging
from bit.voice.pipeline import VoicePipeline

logger = get_logger("core.assistant")


class AssistantTurnResult(BaseModel):
    """Complete result of one user instruction processed by BIT."""

    user_text: str
    reply_text: str
    provider_used: ProviderKind
    model_used: str
    failed_over: bool = False
    tool_results: list[ToolResult] = Field(default_factory=list)
    stopped: bool = False


class BitAssistant:
    """Top-level facade coordinating all BIT subsystems."""

    def __init__(
        self,
        settings: BitSettings,
        *,
        ai_router: HybridAIRouter | None = None,
        enable_voice: bool | None = None,
        confirmation_handler: ConfirmationHandler | None = None,
        configure_logging: bool = True,
    ) -> None:
        self.settings = settings
        self.settings.ensure_runtime_directories()

        if configure_logging:
            secrets = [s for s in [settings.get_openai_api_key_value()] if s]
            setup_logging(
                log_dir=settings.log_dir,
                level=settings.log_level,
                explicit_secrets=secrets,
            )

        self.event_bus = EventBus()
        self.emergency_stop = EmergencyStopController(event_bus=self.event_bus)
        self.memory = MemoryStore(settings.db_path)
        self.security = SecurityPolicy(settings, confirmation_handler=confirmation_handler)

        self.desktop = DesktopController(settings, self.security, self.memory, self.emergency_stop)
        self.browser = BrowserController(settings, self.security, self.emergency_stop)
        self.tools = ToolRegistry(self.desktop, self.browser, self.memory, self.emergency_stop)
        self.ai_router = ai_router or HybridAIRouter(settings, event_bus=self.event_bus)

        if enable_voice is not None:
            self.settings.voice_enabled = enable_voice

        self.voice = VoicePipeline(
            settings=self.settings,
            emergency_stop=self.emergency_stop,
            event_bus=self.event_bus,
            on_transcript=self._on_voice_transcript,
        )

        self._history: list[dict[str, str]] = []
        self._history_lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bit-core")
        self._started = False

    def start(self) -> ProviderHealth:
        """Start background voice listener (if enabled) and probe AI providers."""
        self._started = True
        self.event_bus.publish(EventType.STATE_CHANGED, state=AssistantState.IDLE.value)
        if self.settings.voice_enabled:
            self.voice.start()
        return self.refresh_provider_health()

    def refresh_provider_health(self) -> ProviderHealth:
        """Probe Cloud and Local AI availability and broadcast status."""
        return self.ai_router.check_health()

    def set_confirmation_handler(self, handler: ConfirmationHandler | None) -> None:
        """Attach or replace the interactive user confirmation handler."""
        self.security.set_confirmation_handler(handler)

    def _on_voice_transcript(self, transcript: str) -> None:
        self.submit_command_async(transcript, speak_response=True)

    def submit_command_async(self, user_text: str, speak_response: bool = True) -> Future[AssistantTurnResult]:
        """Queue a command for asynchronous execution on BIT's core worker thread."""
        return self._executor.submit(self.process_command, user_text, speak_response)

    def process_command(self, user_text: str, speak_response: bool = True) -> AssistantTurnResult:
        """Process a user command end-to-end: memory, AI routing, tools, logging, and TTS."""
        cleaned = user_text.strip()
        if not cleaned:
            return AssistantTurnResult(
                user_text="",
                reply_text="I didn't catch any instruction.",
                provider_used=ProviderKind.DETERMINISTIC,
                model_used="bit-rule-engine",
            )

        if self.emergency_stop.is_stopped:
            msg = "BIT is currently halted by Emergency Stop. Click 'Resume BIT' to continue."
            self.event_bus.publish(EventType.ASSISTANT_MESSAGE, text=msg, provider="system", model="safety")
            return AssistantTurnResult(
                user_text=cleaned,
                reply_text=msg,
                provider_used=ProviderKind.DETERMINISTIC,
                model_used="safety-gate",
                stopped=True,
            )

        self.event_bus.publish(EventType.USER_MESSAGE, text=cleaned)
        self.event_bus.publish(EventType.STATE_CHANGED, state=AssistantState.THINKING.value)
        self.event_bus.publish(EventType.TASK_PROGRESS, progress=15, status="Analyzing instruction...")

        tool_results: list[ToolResult] = []
        try:
            self.emergency_stop.check()

            # Check user-defined custom commands first
            custom_cmd = self.memory.find_custom_command(cleaned)
            if custom_cmd and custom_cmd.target_tool:
                self.event_bus.publish(
                    EventType.TASK_PROGRESS,
                    progress=55,
                    status=f"Running custom command '{custom_cmd.trigger_phrase}'...",
                )
                res = self.tools.execute(custom_cmd.target_tool, custom_cmd.parameters)
                tool_results.append(res)
                reply = res.message
                ai_resp = AIResponse(
                    reply_text=reply,
                    provider_used=ProviderKind.DETERMINISTIC,
                    model_used="custom-command",
                )
            else:
                effective_prompt = cleaned
                if custom_cmd:
                    effective_prompt = f"{cleaned}\n(Custom command hint: {custom_cmd.action_description})"

                memory_context = self.memory.build_context_snippet()
                with self._history_lock:
                    history_snapshot = list(self._history)

                self.event_bus.publish(EventType.TASK_PROGRESS, progress=35, status="Consulting Hybrid AI...")
                ai_resp = self.ai_router.generate(
                    user_text=effective_prompt,
                    history=history_snapshot,
                    memory_context=memory_context,
                )

                total_calls = len(ai_resp.tool_calls)
                for idx, call in enumerate(ai_resp.tool_calls):
                    self.emergency_stop.check()
                    pct = 45 + int(((idx + 1) / max(1, total_calls)) * 45)
                    self.event_bus.publish(
                        EventType.TASK_PROGRESS,
                        progress=pct,
                        status=f"Executing {call.tool_name}...",
                    )
                    res = self.tools.execute(call.tool_name, call.arguments)
                    tool_results.append(res)

                reply = self._compose_final_reply(ai_resp, tool_results)

            self.emergency_stop.check()

            with self._history_lock:
                self._history.append({"role": "user", "content": cleaned})
                self._history.append({"role": "assistant", "content": reply})
                if len(self._history) > 24:
                    self._history = self._history[-24:]

            intent_label = (
                ", ".join(r.tool_name for r in tool_results)
                if tool_results
                else "conversation"
            )
            self.memory.record_task(
                user_input=cleaned,
                intent_summary=intent_label,
                provider_used=ai_resp.provider_used.value,
                status="completed",
                result_summary=reply[:240],
            )

            self.event_bus.publish(EventType.TASK_PROGRESS, progress=100, status="Completed")
            self.event_bus.publish(
                EventType.ASSISTANT_MESSAGE,
                text=reply,
                provider=ai_resp.provider_used.value,
                model=ai_resp.model_used,
                failed_over=ai_resp.failed_over,
                tool_results=[r.model_dump() for r in tool_results],
            )

            if speak_response and self.settings.voice_enabled and self.voice.is_running:
                self.voice.speak_async(reply)
            else:
                state = AssistantState.MUTED if self.voice.is_muted else AssistantState.IDLE
                self.event_bus.publish(EventType.STATE_CHANGED, state=state.value)

            return AssistantTurnResult(
                user_text=cleaned,
                reply_text=reply,
                provider_used=ai_resp.provider_used,
                model_used=ai_resp.model_used,
                failed_over=ai_resp.failed_over,
                tool_results=tool_results,
            )

        except EmergencyStoppedError as exc:
            msg = f"Operation aborted: {exc}"
            self.memory.record_task(
                user_input=cleaned,
                intent_summary="aborted",
                provider_used="safety",
                status="stopped",
                result_summary=msg,
            )
            self.event_bus.publish(EventType.TASK_PROGRESS, progress=0, status="Emergency Stopped")
            self.event_bus.publish(EventType.ASSISTANT_MESSAGE, text=msg, provider="system", model="safety")
            return AssistantTurnResult(
                user_text=cleaned,
                reply_text=msg,
                provider_used=ProviderKind.DETERMINISTIC,
                model_used="safety-gate",
                tool_results=tool_results,
                stopped=True,
            )
        except Exception as exc:
            logger.exception("Unhandled error processing command: %s", exc)
            msg = f"I encountered an error while processing that request: {exc}"
            self.event_bus.publish(EventType.STATE_CHANGED, state=AssistantState.ERROR.value)
            self.event_bus.publish(EventType.TASK_PROGRESS, progress=0, status="Error")
            self.event_bus.publish(EventType.ASSISTANT_MESSAGE, text=msg, provider="system", model="error")
            return AssistantTurnResult(
                user_text=cleaned,
                reply_text=msg,
                provider_used=ProviderKind.DETERMINISTIC,
                model_used="error",
                tool_results=tool_results,
            )

    @staticmethod
    def _compose_final_reply(ai_resp: AIResponse, tool_results: list[ToolResult]) -> str:
        if not tool_results:
            return ai_resp.reply_text or "Done."

        tool_messages = [r.message for r in tool_results if r.message]
        # Append concise search result highlights if browser_search ran
        for r in tool_results:
            if r.tool_name == "browser_search" and r.success and r.data.get("results"):
                top = r.data["results"][:3]
                bullets = "\n".join(f"- {item.get('title', 'Result')}: {item.get('url', '')}" for item in top)
                tool_messages.append(bullets)
            elif r.tool_name == "search_files" and r.success and r.data.get("matches"):
                top_files = "\n".join(f"- {p}" for p in r.data["matches"][:5])
                tool_messages.append(top_files)

        joined_tools = "\n".join(tool_messages)
        if ai_resp.reply_text and ai_resp.reply_text.lower() not in joined_tools.lower():
            return f"{ai_resp.reply_text}\n{joined_tools}".strip()
        return joined_tools or ai_resp.reply_text or "Task completed."

    def emergency_stop_now(self, reason: str = "User activated Emergency Stop") -> None:
        """Immediately halt TTS, voice, browser, and active tasks."""
        self.emergency_stop.trigger(reason)
        self.event_bus.publish(EventType.TASK_PROGRESS, progress=0, status="EMERGENCY STOP ACTIVE")

    def resume_from_stop(self) -> None:
        """Clear emergency stop and restore ready state."""
        self.emergency_stop.reset()
        self.event_bus.publish(EventType.TASK_PROGRESS, progress=0, status="Ready")

    def shutdown(self) -> None:
        """Gracefully tear down all BIT subsystems."""
        logger.info("Shutting down BIT assistant...")
        try:
            self.voice.stop()
        except Exception:
            pass
        try:
            self.browser.close()
        except Exception:
            pass
        try:
            self._executor.shutdown(wait=False)
        except Exception:
            pass
        try:
            self.memory.close()
        except Exception:
            pass
