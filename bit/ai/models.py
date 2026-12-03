"""Pydantic models for Hybrid AI Brain routing and responses."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ProviderKind(str, Enum):
    """AI provider backend used for a response."""

    CLOUD = "cloud"
    LOCAL = "local"
    DETERMINISTIC = "deterministic"


class ToolCallRequest(BaseModel):
    """Structured tool invocation requested by the AI brain."""

    id: str = ""
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class AIResponse(BaseModel):
    """Unified response returned by Cloud, Local, or fallback deterministic brain."""

    reply_text: str = ""
    provider_used: ProviderKind
    model_used: str
    tool_calls: list[ToolCallRequest] = Field(default_factory=list)
    routing_reason: str = ""
    failed_over: bool = False
    error_note: str = ""


class ProviderHealth(BaseModel):
    """Live availability snapshot for Cloud and Local AI providers."""

    cloud_configured: bool = False
    cloud_available: bool = False
    local_available: bool = False
    active_cloud_model: str = ""
    active_local_model: str = ""
    local_models: list[str] = Field(default_factory=list)
