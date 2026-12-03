"""Interruptible Text-to-Speech (Piper and pyttsx3) for BIT."""

from __future__ import annotations

import os
import subprocess
import tempfile
import threading
import wave
from pathlib import Path
from typing import Callable

import numpy as np

from bit.config.settings import BitSettings, TTSEngine
from bit.security.emergency import EmergencyStopController
from bit.utils.logging_setup import get_logger

logger = get_logger("voice.tts")


class TextToSpeech:
    """Synthesizes BIT responses and supports immediate barge-in interruption."""

    def __init__(
        self,
        settings: BitSettings,
        emergency_stop: EmergencyStopController,
    ) -> None:
        self._settings = settings
        self._emergency = emergency_stop
        self._speak_lock = threading.Lock()
        self._interrupt_event = threading.Event()
        self._speaking = False
        self._emergency.register_abort_hook(self.stop)

    @property
    def is_speaking(self) -> bool:
        return self._speaking

    def stop(self) -> None:
        """Interrupt active speech playback immediately."""
        self._interrupt_event.set()
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:
            pass

    def speak(
        self,
        text: str,
        on_start: Callable[[], None] | None = None,
        on_end: Callable[[], None] | None = None,
    ) -> bool:
        """Speak text synchronously with interrupt support. Returns True if completed without interruption."""
        clean = text.strip()
        if not clean or self._emergency.is_stopped:
            return False

        with self._speak_lock:
            self._interrupt_event.clear()
            self._speaking = True
            if on_start:
                on_start()
            try:
                wav_path = self._synthesize_to_wav(clean)
                if wav_path is not None:
                    try:
                        return self._play_wav_interruptible(wav_path)
                    finally:
                        try:
                            wav_path.unlink(missing_ok=True)
                        except OSError:
                            pass
                return self._speak_direct_pyttsx3(clean)
            except Exception as exc:
                logger.warning("TTS playback failed: %s", exc)
                return False
            finally:
                self._speaking = False
                if on_end:
                    on_end()

    def _synthesize_to_wav(self, text: str) -> Path | None:
        fd, tmp_name = tempfile.mkstemp(prefix="bit_tts_", suffix=".wav")
        os.close(fd)
        wav_path = Path(tmp_name)

        if self._settings.tts_engine == TTSEngine.PIPER:
            if self._synthesize_piper(text, wav_path):
                return wav_path

        if self._synthesize_pyttsx3_wav(text, wav_path):
            return wav_path

        try:
            wav_path.unlink(missing_ok=True)
        except OSError:
            pass
        return None

    def _synthesize_piper(self, text: str, output_wav: Path) -> bool:
        exe = self._settings.piper_exe_path.strip()
        model = self._settings.piper_model_path.strip()
        if not exe or not model or not Path(exe).exists() or not Path(model).exists():
            return False
        try:
            subprocess.run(
                [exe, "--model", model, "--output_file", str(output_wav)],
                input=text.encode("utf-8"),
                capture_output=True,
                shell=False,
                timeout=20,
                check=True,
            )
            return output_wav.exists() and output_wav.stat().st_size > 44
        except Exception as exc:
            logger.warning("Piper TTS failed; falling back to pyttsx3 (%s)", exc)
            return False

    def _synthesize_pyttsx3_wav(self, text: str, output_wav: Path) -> bool:
        try:
            import comtypes
            import pyttsx3

            comtypes.CoInitialize()
            try:
                engine = pyttsx3.init()
                engine.setProperty("rate", self._settings.tts_rate)
                engine.setProperty("volume", self._settings.tts_volume)
                engine.save_to_file(text, str(output_wav))
                engine.runAndWait()
                engine.stop()
            finally:
                comtypes.CoUninitialize()
            return output_wav.exists() and output_wav.stat().st_size > 44
        except Exception as exc:
            logger.debug("pyttsx3 WAV synthesis unavailable (%s)", exc)
            return False

    def _speak_direct_pyttsx3(self, text: str) -> bool:
        try:
            import comtypes
            import pyttsx3

            comtypes.CoInitialize()
            try:
                engine = pyttsx3.init()
                engine.setProperty("rate", self._settings.tts_rate)
                engine.setProperty("volume", self._settings.tts_volume)
                engine.say(text)
                engine.runAndWait()
                engine.stop()
            finally:
                comtypes.CoUninitialize()
            return not self._interrupt_event.is_set() and not self._emergency.is_stopped
        except Exception as exc:
            logger.warning("Direct pyttsx3 speech failed: %s", exc)
            return False

    def _play_wav_interruptible(self, wav_path: Path) -> bool:
        import sounddevice as sd

        with wave.open(str(wav_path), "rb") as wf:
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            raw = wf.readframes(wf.getnframes())

        dtype = np.int16 if sampwidth == 2 else np.uint8
        audio = np.frombuffer(raw, dtype=dtype)
        if channels > 1:
            audio = audio.reshape(-1, channels)

        if self._interrupt_event.is_set() or self._emergency.is_stopped:
            return False

        sd.play(audio, samplerate=framerate, blocking=False)
        duration = (len(audio) / float(framerate)) if framerate else 0.0
        elapsed = 0.0
        step = 0.05
        while elapsed < duration + 0.15:
            if self._interrupt_event.is_set() or self._emergency.is_stopped:
                sd.stop()
                return False
            threading.Event().wait(step)
            elapsed += step
        return True
