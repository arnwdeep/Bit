"""Thread-safe emergency stop controller for halting BIT operations immediately."""

from __future__ import annotations

import threading
from typing import Callable

from bit.utils.events import AssistantState, EventBus, EventType
from bit.utils.logging_setup import get_logger

logger = get_logger("security.emergency")


class EmergencyStoppedError(RuntimeError):
    """Raised when an operation is aborted due to an active emergency stop."""


class EmergencyStopController:
    """Coordinates immediate cancellation across voice, AI, and automation subsystems."""

    def __init__(self, event_bus: EventBus | None = None) -> None:
        self._stop_event = threading.Event()
        self._lock = threading.RLock()
        self._reason: str = ""
        self._callbacks: list[Callable[[], None]] = []
        self._event_bus = event_bus

    @property
    def is_stopped(self) -> bool:
        """Return True when emergency stop is currently engaged."""
        return self._stop_event.is_set()

    @property
    def reason(self) -> str:
        """Return the reason given for the current emergency stop."""
        with self._lock:
            return self._reason

    def register_abort_hook(self, callback: Callable[[], None]) -> None:
        """Register a zero-arg callback invoked immediately when emergency stop triggers."""
        with self._lock:
            if callback not in self._callbacks:
                self._callbacks.append(callback)

    def unregister_abort_hook(self, callback: Callable[[], None]) -> None:
        """Remove a previously registered abort hook."""
        with self._lock:
            if callback in self._callbacks:
                self._callbacks.remove(callback)

    def trigger(self, reason: str = "User triggered emergency stop") -> None:
        """Engage emergency stop and invoke all registered abort hooks."""
        with self._lock:
            self._reason = reason
            self._stop_event.set()
            hooks = list(self._callbacks)
        logger.warning("EMERGENCY STOP ENGAGED: %s", reason)
        for hook in hooks:
            try:
                hook()
            except Exception as exc:
                logger.error("Abort hook raised error during emergency stop: %s", exc)
        if self._event_bus is not None:
            self._event_bus.publish(EventType.EMERGENCY_STOP, reason=reason)
            self._event_bus.publish(EventType.STATE_CHANGED, state=AssistantState.STOPPED.value, reason=reason)

    def reset(self) -> None:
        """Clear emergency stop so BIT can resume normal operation."""
        with self._lock:
            was_stopped = self._stop_event.is_set()
            self._stop_event.clear()
            self._reason = ""
        if was_stopped:
            logger.info("Emergency stop cleared; BIT ready to resume.")
            if self._event_bus is not None:
                self._event_bus.publish(EventType.STATE_CHANGED, state=AssistantState.IDLE.value)

    def check(self) -> None:
        """Raise EmergencyStoppedError if emergency stop is currently engaged."""
        if self._stop_event.is_set():
            raise EmergencyStoppedError(self.reason or "Emergency stop is active.")
