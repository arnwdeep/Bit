"""Unit tests for Hybrid AI Brain routing and failover."""

from __future__ import annotations

from typing import Any

from bit.ai.models import AIResponse, ProviderKind
from bit.ai.ollama_client import OllamaClientError
from bit.ai.openai_client import OpenAIClientError
from bit.ai.router import HybridAIRouter
from bit.config.settings import AIMode, BitSettings


class _StubOpenAI:
    def __init__(self, configured: bool = True, fail: bool = False) -> None:
        self.is_configured = configured
        self.fail = fail
        self.calls: int = 0

    def chat(self, messages: list[dict[str, Any]], tools: Any = None, model: str | None = None) -> AIResponse:
        self.calls += 1
        if self.fail:
            raise OpenAIClientError("Simulated OpenAI outage")
        return AIResponse(
            reply_text="Cloud response from BIT",
            provider_used=ProviderKind.CLOUD,
            model_used="gpt-4o-mini",
        )


class _StubOllama:
    def __init__(self, available: bool = True, fail: bool = False) -> None:
        self.available = available
        self.fail = fail
        self.calls: int = 0

    def list_models(self, timeout: float = 2.0) -> list[str]:
        return ["llama3.2"] if self.available else []

    def is_available(self, timeout: float = 2.0) -> bool:
        return self.available

    def chat(self, messages: list[dict[str, Any]], tools: Any = None, model: str | None = None) -> AIResponse:
        self.calls += 1
        if self.fail:
            raise OllamaClientError("Simulated Ollama offline")
        return AIResponse(
            reply_text="Local response from BIT",
            provider_used=ProviderKind.LOCAL,
            model_used="llama3.2",
        )


def test_auto_routing_prefers_local_for_simple_and_cloud_for_complex() -> None:
    settings = BitSettings(_env_file=None, BIT_AI_MODE=AIMode.AUTO)
    router = HybridAIRouter(settings, openai_client=_StubOpenAI(), ollama_client=_StubOllama())

    provider_simple, _ = router.choose_primary_provider("open notepad")
    assert provider_simple == ProviderKind.LOCAL

    provider_complex, _ = router.choose_primary_provider(
        "Please analyze and compare distributed consensus architectures in detail for a multi-region system."
    )
    assert provider_complex == ProviderKind.CLOUD


def test_graceful_failover_cloud_to_local() -> None:
    settings = BitSettings(_env_file=None, BIT_AI_MODE=AIMode.CLOUD)
    cloud = _StubOpenAI(configured=True, fail=True)
    local = _StubOllama(available=True, fail=False)
    router = HybridAIRouter(settings, openai_client=cloud, ollama_client=local)

    resp = router.generate("Summarize quantum computing")
    assert resp.provider_used == ProviderKind.LOCAL
    assert resp.failed_over is True
    assert cloud.calls == 1
    assert local.calls == 1


def test_graceful_failover_local_to_cloud() -> None:
    settings = BitSettings(_env_file=None, BIT_AI_MODE=AIMode.LOCAL)
    cloud = _StubOpenAI(configured=True, fail=False)
    local = _StubOllama(available=False, fail=True)
    router = HybridAIRouter(settings, openai_client=cloud, ollama_client=local)

    resp = router.generate("Explain async IO")
    assert resp.provider_used == ProviderKind.CLOUD
    assert resp.failed_over is True


def test_deterministic_fallback_when_both_offline() -> None:
    settings = BitSettings(_env_file=None, BIT_AI_MODE=AIMode.AUTO)
    cloud = _StubOpenAI(configured=False, fail=True)
    local = _StubOllama(available=False, fail=True)
    router = HybridAIRouter(settings, openai_client=cloud, ollama_client=local)

    resp = router.generate("open calculator")
    assert resp.provider_used == ProviderKind.DETERMINISTIC
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].tool_name == "open_application"
    assert resp.tool_calls[0].arguments["app_name"] == "calculator"
