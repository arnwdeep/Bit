"""Unit tests for BIT voice pipeline, wake-phrase matching, barge-in, and mute/stop."""

from __future__ import annotations

import numpy as np

from bit.config.settings import BitSettings
from bit.security.emergency import EmergencyStopController
from bit.utils.events import EventBus, EventType
from bit.voice.pipeline import VoicePipeline
from bit.voice.wake_word import match_wake_phrase


def test_wake_phrase_matching_and_inline_command() -> None:
    matched, rem = match_wake_phrase("Hey BIT")
    assert matched is True
    assert rem == ""

    matched2, rem2 = match_wake_phrase("Hey BIT, open notepad please")
    assert matched2 is True
    assert rem2 == "open notepad please"

    matched3, _ = match_wake_phrase("What is the weather today?")
    assert matched3 is False


class _FakeTTS:
    def __init__(self) -> None:
        self.is_speaking = False
        self.stop_called = 0
        self.spoken: list[str] = []

    def stop(self) -> None:
        self.stop_called += 1
        self.is_speaking = False

    def speak(self, text: str, on_start=None, on_end=None) -> bool:
        self.spoken.append(text)
        return True


class _FakeAudio:
    def __init__(self) -> None:
        self.is_available = True
        self.muted = False

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        pass

    def set_muted(self, muted: bool) -> None:
        self.muted = muted

    def read_frame(self, timeout: float = 0.1):
        return None


def test_voice_pipeline_mute_and_interrupt() -> None:
    settings = BitSettings(_env_file=None, BIT_VOICE_ENABLED=False)
    emergency = EmergencyStopController()
    bus = EventBus()
    events: list[str] = []
    bus.subscribe(lambda e: events.append(e.event_type.value))

    fake_tts = _FakeTTS()
    fake_audio = _FakeAudio()
    pipeline = VoicePipeline(
        settings=settings,
        emergency_stop=emergency,
        event_bus=bus,
        on_transcript=lambda t: None,
        audio_capture=fake_audio,  # type: ignore[arg-type]
        tts=fake_tts,  # type: ignore[arg-type]
    )

    pipeline.set_muted(True)
    assert pipeline.is_muted is True
    assert fake_audio.muted is True
    assert EventType.STATE_CHANGED.value in events

    fake_tts.is_speaking = True
    pipeline.interrupt_speaking()
    assert fake_tts.stop_called == 1
