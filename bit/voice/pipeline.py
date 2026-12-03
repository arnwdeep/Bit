"""Continuous voice pipeline orchestrating wake-word, speech capture, STT, TTS, and barge-in."""

from __future__ import annotations

import threading
from typing import Callable

import numpy as np

from bit.config.settings import BitSettings
from bit.security.emergency import EmergencyStopController
from bit.utils.events import AssistantState, EventBus, EventType
from bit.utils.logging_setup import get_logger
from bit.voice.audio import AudioCapture, SAMPLE_RATE, compute_rms
from bit.voice.stt import SpeechToText
from bit.voice.tts import TextToSpeech
from bit.voice.wake_word import WakeWordDetector

logger = get_logger("voice.pipeline")


class VoicePipeline:
    """Runs always-listening 'Hey BIT' wake-word detection, STT, and interruptible TTS."""

    def __init__(
        self,
        settings: BitSettings,
        emergency_stop: EmergencyStopController,
        event_bus: EventBus,
        on_transcript: Callable[[str], None],
        audio_capture: AudioCapture | None = None,
        stt: SpeechToText | None = None,
        tts: TextToSpeech | None = None,
        wake_detector: WakeWordDetector | None = None,
    ) -> None:
        self._settings = settings
        self._emergency = emergency_stop
        self._event_bus = event_bus
        self._on_transcript = on_transcript

        self._audio = audio_capture or AudioCapture(
            device_index=settings.mic_device_index,
            event_bus=event_bus,
        )
        self._stt = stt or SpeechToText(settings)
        self._tts = tts or TextToSpeech(settings, emergency_stop)
        self._wake = wake_detector or WakeWordDetector(settings, stt=self._stt)

        self._running = False
        self._voice_enabled = settings.voice_enabled
        self._muted = False
        self._push_to_talk_event = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_muted(self) -> bool:
        return self._muted

    @property
    def is_voice_enabled(self) -> bool:
        return self._voice_enabled

    @property
    def mic_available(self) -> bool:
        return self._audio.is_available

    def start(self) -> bool:
        """Start continuous listening background thread."""
        if self._running:
            return True
        if not self._voice_enabled:
            logger.info("Voice pipeline disabled in settings.")
            return False

        mic_ok = self._audio.start()
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="bit-voice-loop", daemon=True)
        self._thread.start()
        return mic_ok

    def stop(self) -> None:
        """Stop voice pipeline and release audio hardware."""
        self._running = False
        self._tts.stop()
        self._audio.stop()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def set_muted(self, muted: bool) -> None:
        """Mute or unmute microphone input."""
        self._muted = muted
        self._audio.set_muted(muted)
        if muted:
            self._event_bus.publish(EventType.STATE_CHANGED, state=AssistantState.MUTED.value)
        elif not self._emergency.is_stopped:
            self._event_bus.publish(EventType.STATE_CHANGED, state=AssistantState.IDLE.value)

    def set_voice_enabled(self, enabled: bool) -> None:
        """Enable or disable voice activation."""
        self._voice_enabled = enabled
        if not enabled and self._running:
            self.stop()
        elif enabled and not self._running:
            self.start()

    def trigger_push_to_talk(self) -> None:
        """Immediately enter command listening mode without waiting for wake word."""
        if self._muted or self._emergency.is_stopped:
            return
        if self._tts.is_speaking:
            self._tts.stop()
        self._push_to_talk_event.set()

    def interrupt_speaking(self) -> None:
        """Stop BIT mid-speech."""
        self._tts.stop()

    def speak_async(self, text: str) -> None:
        """Speak response on a background thread so voice loop can monitor for barge-in."""
        if not self._voice_enabled or self._emergency.is_stopped:
            return

        def _worker() -> None:
            self._tts.speak(
                text,
                on_start=lambda: self._event_bus.publish(
                    EventType.STATE_CHANGED, state=AssistantState.SPEAKING.value
                ),
                on_end=lambda: (
                    self._event_bus.publish(
                        EventType.STATE_CHANGED,
                        state=(
                            AssistantState.STOPPED.value
                            if self._emergency.is_stopped
                            else (AssistantState.MUTED.value if self._muted else AssistantState.IDLE.value)
                        ),
                    )
                ),
            )

        threading.Thread(target=_worker, name="bit-tts-speaker", daemon=True).start()

    def _loop(self) -> None:
        logger.info("Voice pipeline loop started (wake_backend=%s)", self._wake.backend_name)
        while self._running:
            if self._emergency.is_stopped or self._muted or not self._voice_enabled:
                threading.Event().wait(0.1)
                continue

            frame = self._audio.read_frame(timeout=0.1)
            if frame is None:
                continue

            # Support voice barge-in if user speaks loudly while BIT is speaking
            if self._tts.is_speaking:
                barge_threshold = max(self._settings.silence_threshold * 3.0, 0.045)
                if compute_rms(frame) >= barge_threshold:
                    logger.info("Barge-in detected; interrupting BIT speech.")
                    self._tts.stop()
                else:
                    continue

            if self._push_to_talk_event.is_set():
                self._push_to_talk_event.clear()
                self._capture_and_dispatch_command()
                continue

            triggered, remainder = self._wake.process_frame(frame)
            if triggered:
                self._event_bus.publish(EventType.WAKE_DETECTED, phrase=self._settings.wake_phrase)
                if remainder:
                    self._dispatch_transcript(remainder)
                else:
                    self._capture_and_dispatch_command()

    def _capture_and_dispatch_command(self) -> None:
        self._event_bus.publish(EventType.STATE_CHANGED, state=AssistantState.LISTENING.value)
        audio = self._record_until_silence()
        if audio.size == 0 or self._emergency.is_stopped or self._muted:
            self._event_bus.publish(EventType.STATE_CHANGED, state=AssistantState.IDLE.value)
            return

        self._event_bus.publish(EventType.STATE_CHANGED, state=AssistantState.THINKING.value)
        transcript = self._stt.transcribe(audio, sample_rate=SAMPLE_RATE)
        if transcript:
            self._dispatch_transcript(transcript)
        else:
            self._event_bus.publish(EventType.STATE_CHANGED, state=AssistantState.IDLE.value)

    def _dispatch_transcript(self, transcript: str) -> None:
        logger.info("Voice command recognized: %s", transcript)
        self._on_transcript(transcript)

    def _record_until_silence(self, max_seconds: float = 12.0) -> np.ndarray:
        """Record speech frames until trailing silence or max duration."""
        frames: list[np.ndarray] = []
        silent_frames = 0
        speech_started = False
        frames_for_silence = max(5, int(self._settings.silence_duration_sec / 0.08))
        max_frames = int(max_seconds / 0.08)

        for _ in range(max_frames):
            if not self._running or self._emergency.is_stopped or self._muted:
                break
            frame = self._audio.read_frame(timeout=0.15)
            if frame is None:
                continue
            frames.append(frame)
            rms = compute_rms(frame)
            if rms >= self._settings.silence_threshold:
                speech_started = True
                silent_frames = 0
            elif speech_started:
                silent_frames += 1
                if silent_frames >= frames_for_silence:
                    break
            elif len(frames) >= int(3.5 / 0.08):
                # User stayed silent after wake word
                break

        if not speech_started or not frames:
            return np.array([], dtype=np.int16)
        return np.concatenate(frames)
