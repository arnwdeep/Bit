"""Faster-Whisper speech-to-text engine for BIT."""

from __future__ import annotations

import threading
from typing import Any

import numpy as np

from bit.config.settings import BitSettings
from bit.utils.logging_setup import get_logger

logger = get_logger("voice.stt")


class SpeechToText:
    """Thread-safe Faster-Whisper transcription wrapper."""

    def __init__(self, settings: BitSettings) -> None:
        self._settings = settings
        self._model: Any = None
        self._lock = threading.RLock()
        self._load_error: str = ""

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    @property
    def load_error(self) -> str:
        return self._load_error

    def ensure_loaded(self) -> bool:
        """Lazily load the Faster-Whisper model."""
        with self._lock:
            if self._model is not None:
                return True
            try:
                from faster_whisper import WhisperModel

                logger.info(
                    "Loading Faster-Whisper model '%s' (%s/%s)...",
                    self._settings.whisper_model,
                    self._settings.whisper_device,
                    self._settings.whisper_compute_type,
                )
                self._model = WhisperModel(
                    self._settings.whisper_model,
                    device=self._settings.whisper_device,
                    compute_type=self._settings.whisper_compute_type,
                )
                self._load_error = ""
                return True
            except Exception as exc:
                self._load_error = str(exc)
                logger.warning("Could not load Faster-Whisper model: %s", exc)
                return False

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000) -> str:
        """Transcribe a 1D mono numpy audio array into text."""
        if audio.size == 0:
            return ""
        if not self.ensure_loaded():
            return ""

        if np.issubdtype(audio.dtype, np.integer):
            samples = audio.astype(np.float32) / 32768.0
        else:
            samples = audio.astype(np.float32)

        # Faster-Whisper expects 16 kHz mono float32
        if sample_rate != 16000 and samples.size > 1:
            duration = samples.size / float(sample_rate)
            target_len = max(1, int(duration * 16000))
            samples = np.interp(
                np.linspace(0, samples.size - 1, target_len),
                np.arange(samples.size),
                samples,
            ).astype(np.float32)

        with self._lock:
            try:
                segments, _info = self._model.transcribe(
                    samples,
                    language="en",
                    beam_size=1,
                    vad_filter=True,
                )
                text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
                return text
            except Exception as exc:
                logger.error("STT transcription error: %s", exc)
                return ""
