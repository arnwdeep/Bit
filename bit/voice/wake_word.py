"""Wake-word detection for 'Hey BIT' supporting openWakeWord and Faster-Whisper phrase spotting."""

from __future__ import annotations

import re
import time
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np

from bit.config.settings import BitSettings, WakeWordBackend
from bit.voice.audio import SAMPLE_RATE, compute_rms
from bit.voice.stt import SpeechToText
from bit.utils.logging_setup import get_logger

logger = get_logger("voice.wake_word")

WAKE_VARIANTS = (
    "hey bit",
    "hey, bit",
    "hey b i t",
    "hey b.i.t",
    "heybeat",
    "hey bet",
    "hi bit",
    "ok bit",
)


def match_wake_phrase(transcript: str, wake_phrase: str = "Hey BIT") -> tuple[bool, str]:
    """Check if transcript contains the 'Hey BIT' wake phrase and return (matched, remainder)."""
    cleaned = transcript.strip()
    if not cleaned:
        return False, ""

    lower = cleaned.lower()
    normalized = re.sub(r"[^\w\s]", " ", lower)
    normalized = re.sub(r"\s+", " ", normalized).strip()

    candidates = [wake_phrase.lower().strip()]
    for variant in WAKE_VARIANTS:
        v_norm = re.sub(r"[^\w\s]", " ", variant)
        v_norm = re.sub(r"\s+", " ", v_norm).strip()
        if v_norm and v_norm not in candidates:
            candidates.append(v_norm)

    for cand in candidates:
        pattern = re.compile(rf"\b{re.escape(cand)}\b", re.IGNORECASE)
        match = pattern.search(normalized)
        if match:
            # Extract trailing command after wake phrase from original cleaned text when possible
            orig_match = re.search(rf"{re.escape(cand)}[\s,.:;!?-]*", lower, re.IGNORECASE)
            if orig_match:
                remainder = cleaned[orig_match.end() :].strip(" ,.:;!?-")
            else:
                remainder = normalized[match.end() :].strip()
            return True, remainder

    return False, ""


class WakeWordDetector:
    """Detects 'Hey BIT' continuously using openWakeWord (if model configured) or rolling Whisper phrase spotter."""

    def __init__(self, settings: BitSettings, stt: SpeechToText | None = None) -> None:
        self._settings = settings
        self._stt = stt
        self._oww_model: Any = None
        self._backend_used: str = "uninitialized"
        self._ring: deque[np.ndarray] = deque(maxlen=22)  # ~1.76s @ 80ms frames
        self._last_eval_time = 0.0
        self._last_trigger_time = 0.0
        self._cooldown_seconds = 2.0
        self._init_backend()

    @property
    def backend_name(self) -> str:
        return self._backend_used

    def _init_backend(self) -> None:
        pref = self._settings.wake_word_backend
        model_path_str = self._settings.wake_word_model_path.strip()
        model_path = Path(model_path_str) if model_path_str else None

        if pref in {WakeWordBackend.AUTO, WakeWordBackend.OPENWAKEWORD}:
            if model_path and model_path.exists():
                try:
                    from openwakeword.model import Model

                    self._oww_model = Model(wakeword_models=[str(model_path)])
                    self._backend_used = "openwakeword"
                    logger.info("Loaded custom openWakeWord model for '%s': %s", self._settings.wake_phrase, model_path)
                    return
                except Exception as exc:
                    logger.warning("Failed loading openWakeWord model '%s': %s", model_path, exc)

        # Fallback / default: energy-gated rolling Whisper phrase spotter for "Hey BIT"
        self._backend_used = "whisper_phrase"
        logger.info(
            "Using local Faster-Whisper phrase spotter for '%s' (configure BIT_WAKE_WORD_MODEL_PATH for custom openWakeWord ONNX).",
            self._settings.wake_phrase,
        )

    def reset(self) -> None:
        """Clear rolling buffers."""
        self._ring.clear()
        if self._oww_model is not None:
            try:
                self._oww_model.reset()
            except Exception:
                pass

    def process_frame(self, frame: np.ndarray) -> tuple[bool, str]:
        """Feed one 80ms 16kHz int16 frame. Returns (triggered, inline_command_remainder)."""
        now = time.monotonic()
        if (now - self._last_trigger_time) < self._cooldown_seconds:
            return False, ""

        if self._oww_model is not None:
            scores = self._oww_model.predict(frame)
            if any(score >= self._settings.wake_word_threshold for score in scores.values()):
                self._last_trigger_time = now
                self.reset()
                return True, ""
            return False, ""

        # Energy-gated rolling phrase detection for "Hey BIT"
        self._ring.append(frame)
        rms = compute_rms(frame)
        if rms < self._settings.silence_threshold:
            return False, ""

        if len(self._ring) < 8 or (now - self._last_eval_time) < 0.75:
            return False, ""

        if self._stt is None:
            return False, ""

        self._last_eval_time = now
        audio_chunk = np.concatenate(list(self._ring))
        transcript = self._stt.transcribe(audio_chunk, sample_rate=SAMPLE_RATE)
        matched, remainder = match_wake_phrase(transcript, self._settings.wake_phrase)
        if matched:
            self._last_trigger_time = now
            self.reset()
            logger.info("Wake phrase '%s' detected (transcript='%s')", self._settings.wake_phrase, transcript)
            return True, remainder
        return False, ""
