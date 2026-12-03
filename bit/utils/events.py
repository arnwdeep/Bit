"""Thread-safe event bus and assistant state models."""

from __future__ import annotations

import threading
from collections import defaultdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable

from pydantic import BaseModel, Field


class AssistantState(str, Enum):
    """Visual and operational states for BIT."""

    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    MUTED = "muted"
    STOPPED = "stopped"
    ERROR = "error"


class EventType(str, Enum):
    """Types of events emitted across BIT subsystems."""

    STATE_CHANGED = "state_changed"
    MIC_LEVEL = "mic_level"
    MIC_ACTIVE = "mic_active"
    WAKE_DETECTED = "wake_detected"
    USER_MESSAGE = "user_message"
    ASSISTANT_MESSAGE = "assistant_message"
    TASK_PROGRESS = "task_progress"
    PROVIDER_STATUS = "provider_status"
    LOG_NOTICE = "log_notice"
    EMERGENCY_STOP = "emergency_stop"


class AssistantEvent(BaseModel):
    """Structured event passed on the EventBus."""

    event_type: EventType
    payload: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


EventCallback = Callable[[AssistantEvent], None]


class EventBus:
    """Lightweight thread-safe publish/subscribe bus."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._subscribers: dict[EventType | None, list[EventCallback]] = defaultdict(list)

    def subscribe(self, callback: EventCallback, event_type: EventType | None = None) -> None:
        """Subscribe to a specific EventType or all events (event_type=None)."""
        with self._lock:
            if callback not in self._subscribers[event_type]:
                self._subscribers[event_type].append(callback)

    def unsubscribe(self, callback: EventCallback, event_type: EventType | None = None) -> None:
        """Remove a previously registered callback."""
        with self._lock:
            if callback in self._subscribers[event_type]:
                self._subscribers[event_type].remove(callback)

    def publish(self, event_type: EventType, **payload: Any) -> AssistantEvent:
        """Emit an event synchronously to matching subscribers."""
        event = AssistantEvent(event_type=event_type, payload=payload)
        with self._lock:
            callbacks = list(self._subscribers[event_type]) + list(self._subscribers[None])
        for cb in callbacks:
            try:
                cb(event)
            except Exception:
                # Never allow a UI/subscriber error to crash the worker emitting events
                pass
        return event
