"""Pydantic models for BIT persistent memory records."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class MemoryPreference(BaseModel):
    """Key-value user preference stored in SQLite."""

    key: str
    value: str
    category: str = "general"
    updated_at: str = Field(default_factory=_utc_now_iso)


class MemoryNote(BaseModel):
    """Important note saved by the user or assistant."""

    id: int | None = None
    title: str
    content: str
    tags: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=_utc_now_iso)
    updated_at: str = Field(default_factory=_utc_now_iso)


class TaskRecord(BaseModel):
    """Historical log of a task handled by BIT."""

    id: int | None = None
    user_input: str
    intent_summary: str
    provider_used: str = "local"
    status: str = "completed"
    result_summary: str = ""
    created_at: str = Field(default_factory=_utc_now_iso)


class AppUsageRecord(BaseModel):
    """Tracks frequently used applications."""

    app_name: str
    launch_count: int = 1
    last_used_at: str = Field(default_factory=_utc_now_iso)


class CustomCommand(BaseModel):
    """User-defined shortcut command mapping a trigger phrase to a tool or prompt."""

    id: int | None = None
    trigger_phrase: str
    action_description: str
    target_tool: str = ""
    parameters: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=_utc_now_iso)
