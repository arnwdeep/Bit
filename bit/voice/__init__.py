"""Voice interaction package for BIT (audio I/O, wake-word, STT, TTS, pipeline)."""

from bit.voice.audio import AudioCapture, compute_rms
from bit.voice.pipeline import VoicePipeline
from bit.voice.stt import SpeechToText
from bit.voice.tts import TextToSpeech
from bit.voice.wake_word import WakeWordDetector, match_wake_phrase

__all__ = [
    "AudioCapture",
    "SpeechToText",
    "TextToSpeech",
    "VoicePipeline",
    "WakeWordDetector",
    "compute_rms",
    "match_wake_phrase",
]
