"""Continuous microphone audio capture with RMS meter and mute support."""

from __future__ import annotations

import queue
import threading
import time
from typing import Any

import numpy as np

from bit.utils.events import EventBus, EventType
from bit.utils.logging_setup import get_logger

logger = get_logger("voice.audio")

SAMPLE_RATE = 16000
FRAME_SAMPLES = 1280  # 80 ms @ 16 kHz (native frame size for openWakeWord)


def compute_rms(frame: np.ndarray) -> float:
    """Compute normalized RMS energy in [0.0, 1.0] for an audio frame."""
    if frame.size == 0:
        return 0.0
    if np.issubdtype(frame.dtype, np.integer):
        data = frame.astype(np.float32) / 32768.0
    else:
        data = frame.astype(np.float32)
    return float(np.sqrt(np.mean(np.square(data))))


class AudioCapture:
    """Non-blocking sounddevice microphone capture feeding 16 kHz mono int16 frames."""

    def __init__(
        self,
        device_index: int | None = None,
        event_bus: EventBus | None = None,
        sample_rate: int = SAMPLE_RATE,
        frame_samples: int = FRAME_SAMPLES,
    ) -> None:
        self._device_index = device_index
        self._event_bus = event_bus
        self.sample_rate = sample_rate
        self.frame_samples = frame_samples
        self._queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=100)
        self._stream: Any = None
        self._running = False
        self._muted = False
        self._available = False
        self._last_meter_emit = 0.0
        self._lock = threading.RLock()

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_muted(self) -> bool:
        return self._muted

    @property
    def is_available(self) -> bool:
        return self._available

    def set_muted(self, muted: bool) -> None:
        with self._lock:
            self._muted = muted
        if self._event_bus:
            self._event_bus.publish(EventType.MIC_ACTIVE, active=self._running and not muted, muted=muted)
            if muted:
                self._event_bus.publish(EventType.MIC_LEVEL, level=0.0)

    def start(self) -> bool:
        """Open and start microphone input stream. Returns False if no mic is available."""
        with self._lock:
            if self._running:
                return True
            try:
                import sounddevice as sd

                self._stream = sd.InputStream(
                    samplerate=self.sample_rate,
                    channels=1,
                    dtype="int16",
                    blocksize=self.frame_samples,
                    device=self._device_index,
                    callback=self._audio_callback,
                )
                self._stream.start()
                self._running = True
                self._available = True
                logger.info("Microphone stream started (%d Hz, block=%d)", self.sample_rate, self.frame_samples)
                if self._event_bus:
                    self._event_bus.publish(EventType.MIC_ACTIVE, active=not self._muted, muted=self._muted)
                return True
            except Exception as exc:
                self._running = False
                self._available = False
                logger.warning("Microphone unavailable; running without live audio input (%s)", exc)
                if self._event_bus:
                    self._event_bus.publish(EventType.MIC_ACTIVE, active=False, muted=self._muted, error=str(exc))
                return False

    def stop(self) -> None:
        """Close the microphone input stream."""
        with self._lock:
            self._running = False
            if self._stream is not None:
                try:
                    self._stream.stop()
                    self._stream.close()
                except Exception:
                    pass
                self._stream = None
        if self._event_bus:
            self._event_bus.publish(EventType.MIC_ACTIVE, active=False, muted=self._muted)
            self._event_bus.publish(EventType.MIC_LEVEL, level=0.0)

    def read_frame(self, timeout: float = 0.1) -> np.ndarray | None:
        """Read next audio frame from queue, or None on timeout."""
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def clear_queue(self) -> None:
        """Drain buffered frames."""
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    def _audio_callback(self, indata: np.ndarray, frames: int, time_info: Any, status: Any) -> None:
        if not self._running:
            return
        if self._muted:
            return
        pcm = np.copy(indata[:, 0]) if indata.ndim > 1 else np.copy(indata)
        rms = compute_rms(pcm)

        now = time.monotonic()
        if self._event_bus and (now - self._last_meter_emit) >= 0.08:
            self._last_meter_emit = now
            self._event_bus.publish(EventType.MIC_LEVEL, level=min(1.0, rms * 6.0), rms=rms)

        try:
            self._queue.put_nowait(pcm)
        except queue.Full:
            try:
                self._queue.get_nowait()
                self._queue.put_nowait(pcm)
            except queue.Empty:
                pass
