"""Configuration system for BIT using Pydantic Settings and python-dotenv."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AIMode(str, Enum):
    """Hybrid AI routing mode."""

    AUTO = "auto"
    CLOUD = "cloud"
    LOCAL = "local"


class TTSEngine(str, Enum):
    """Supported text-to-speech engines."""

    PYTTSX3 = "pyttsx3"
    PIPER = "piper"


class WakeWordBackend(str, Enum):
    """Supported wake-word detection backends."""

    AUTO = "auto"
    OPENWAKEWORD = "openwakeword"
    WHISPER_PHRASE = "whisper_phrase"


def default_allowed_directories(project_root: Path | None = None) -> list[Path]:
    """Return safe default directories on Windows 11."""
    home = Path.home()
    root = project_root or Path.cwd()
    candidates = [
        home / "Desktop",
        home / "Documents",
        home / "Downloads",
        root / "workspace",
    ]
    resolved: list[Path] = []
    for path in candidates:
        try:
            resolved.append(path.resolve())
        except OSError:
            resolved.append(path)
    return resolved


DEFAULT_ALLOWED_APPS: list[str] = [
    "notepad",
    "calc",
    "calculator",
    "mspaint",
    "explorer",
    "msedge",
    "chrome",
    "firefox",
    "code",
    "winword",
    "excel",
    "spotify",
    "vlc",
]


def _parse_semicolon_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [item.strip() for item in value.split(";") if item.strip()]
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


class BitSettings(BaseSettings):
    """Validated runtime configuration for BIT."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # Identity
    assistant_name: str = Field(default="BIT", alias="BIT_ASSISTANT_NAME")
    wake_phrase: str = Field(default="Hey BIT", alias="BIT_WAKE_PHRASE")

    # Hybrid AI
    ai_mode: AIMode = Field(default=AIMode.AUTO, alias="BIT_AI_MODE")
    openai_api_key: SecretStr | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")
    openai_timeout_seconds: float = Field(default=30.0, ge=1.0, le=180.0, alias="OPENAI_TIMEOUT_SECONDS")

    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field(default="llama3.2", alias="OLLAMA_MODEL")
    ollama_timeout_seconds: float = Field(default=45.0, ge=1.0, le=300.0, alias="OLLAMA_TIMEOUT_SECONDS")

    # Voice pipeline
    voice_enabled: bool = Field(default=True, alias="BIT_VOICE_ENABLED")
    wake_word_backend: WakeWordBackend = Field(default=WakeWordBackend.AUTO, alias="BIT_WAKE_WORD_BACKEND")
    wake_word_model_path: str = Field(default="", alias="BIT_WAKE_WORD_MODEL_PATH")
    wake_word_threshold: float = Field(default=0.5, ge=0.05, le=0.99, alias="BIT_WAKE_WORD_THRESHOLD")
    whisper_model: str = Field(default="base.en", alias="BIT_WHISPER_MODEL")
    whisper_device: str = Field(default="cpu", alias="BIT_WHISPER_DEVICE")
    whisper_compute_type: str = Field(default="int8", alias="BIT_WHISPER_COMPUTE_TYPE")
    tts_engine: TTSEngine = Field(default=TTSEngine.PYTTSX3, alias="BIT_TTS_ENGINE")
    piper_exe_path: str = Field(default="", alias="BIT_PIPER_EXE_PATH")
    piper_model_path: str = Field(default="", alias="BIT_PIPER_MODEL_PATH")
    tts_rate: int = Field(default=185, ge=80, le=350, alias="BIT_TTS_RATE")
    tts_volume: float = Field(default=0.9, ge=0.0, le=1.0, alias="BIT_TTS_VOLUME")
    mic_device_index: int | None = Field(default=None, alias="BIT_MIC_DEVICE_INDEX")
    silence_threshold: float = Field(default=0.015, ge=0.001, le=0.5, alias="BIT_SILENCE_THRESHOLD")
    silence_duration_sec: float = Field(default=1.2, ge=0.3, le=5.0, alias="BIT_SILENCE_DURATION_SEC")

    # Security & Allowlists (stored as raw string or list to avoid pydantic-settings JSON decode issues on env strings)
    allowed_directories_raw: str = Field(default="", alias="BIT_ALLOWED_DIRECTORIES")
    allowed_apps_raw: str = Field(
        default=";".join(DEFAULT_ALLOWED_APPS),
        alias="BIT_ALLOWED_APPS",
    )
    confirm_typing: bool = Field(default=True, alias="BIT_CONFIRM_TYPING")
    confirm_browser_submit: bool = Field(default=True, alias="BIT_CONFIRM_BROWSER_SUBMIT")
    confirm_file_delete: bool = Field(default=True, alias="BIT_CONFIRM_FILE_DELETE")

    # Storage & Logging
    db_path: Path = Field(default=Path("data/bit_memory.db"), alias="BIT_DB_PATH")
    log_dir: Path = Field(default=Path("logs"), alias="BIT_LOG_DIR")
    log_level: str = Field(default="INFO", alias="BIT_LOG_LEVEL")
    screenshot_dir: Path = Field(default=Path("data/screenshots"), alias="BIT_SCREENSHOT_DIR")

    # Browser Automation
    browser_headless: bool = Field(default=False, alias="BIT_BROWSER_HEADLESS")
    browser_default_search_engine: str = Field(
        default="https://duckduckgo.com/?q=",
        alias="BIT_BROWSER_DEFAULT_SEARCH_ENGINE",
    )

    @field_validator("openai_api_key", mode="before")
    @classmethod
    def _empty_secret_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("mic_device_index", mode="before")
    @classmethod
    def _empty_int_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = value.strip().upper()
        return upper if upper in allowed else "INFO"

    @property
    def allowed_directories(self) -> list[Path]:
        """Return resolved allowlisted directories."""
        items = _parse_semicolon_list(self.allowed_directories_raw)
        if not items:
            return default_allowed_directories()
        resolved: list[Path] = []
        for item in items:
            p = Path(item).expanduser()
            try:
                resolved.append(p.resolve())
            except OSError:
                resolved.append(p)
        return resolved

    def set_allowed_directories(self, dirs: list[str | Path]) -> None:
        """Update allowed directories from a list."""
        self.allowed_directories_raw = ";".join(str(Path(d)) for d in dirs if str(d).strip())

    @property
    def allowed_apps(self) -> list[str]:
        """Return normalized lowercase allowlisted app keys."""
        items = _parse_semicolon_list(self.allowed_apps_raw)
        return [item.lower() for item in items] if items else list(DEFAULT_ALLOWED_APPS)

    def set_allowed_apps(self, apps: list[str]) -> None:
        """Update allowed applications from a list."""
        self.allowed_apps_raw = ";".join(a.strip().lower() for a in apps if a.strip())

    @property
    def has_openai_key(self) -> bool:
        """Return True if a non-empty OpenAI API key is configured."""
        return bool(self.openai_api_key and self.openai_api_key.get_secret_value().strip())

    def get_openai_api_key_value(self) -> str | None:
        """Return the raw OpenAI API key string only for API client initialization."""
        if not self.openai_api_key:
            return None
        val = self.openai_api_key.get_secret_value().strip()
        return val or None

    def ensure_runtime_directories(self) -> None:
        """Create required data, log, screenshot, and workspace directories."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        workspace = Path.cwd() / "workspace"
        workspace.mkdir(parents=True, exist_ok=True)

    def safe_summary(self) -> dict[str, Any]:
        """Return configuration dictionary safe for logging and UI inspection."""
        return {
            "assistant_name": self.assistant_name,
            "wake_phrase": self.wake_phrase,
            "ai_mode": self.ai_mode.value,
            "openai_configured": self.has_openai_key,
            "openai_model": self.openai_model,
            "ollama_base_url": self.ollama_base_url,
            "ollama_model": self.ollama_model,
            "voice_enabled": self.voice_enabled,
            "tts_engine": self.tts_engine.value,
            "allowed_apps_count": len(self.allowed_apps),
            "allowed_directories": [str(p) for p in self.allowed_directories],
        }


def get_settings(env_file: str | Path | None = ".env") -> BitSettings:
    """Load environment variables and return validated BitSettings."""
    if env_file and Path(env_file).exists():
        load_dotenv(dotenv_path=env_file, override=False)
    return BitSettings(_env_file=env_file if env_file and Path(env_file).exists() else None)
