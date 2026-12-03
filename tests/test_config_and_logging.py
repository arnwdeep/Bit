"""Unit tests for BIT configuration and logging with secret redaction."""

from __future__ import annotations

import logging
from pathlib import Path

from bit.config.settings import AIMode, BitSettings, TTSEngine
from bit.utils.logging_setup import SecretRedactionFilter, setup_logging


def test_settings_defaults_and_allowlists(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("BIT_AI_MODE", raising=False)

    settings = BitSettings(
        _env_file=None,
        BIT_DB_PATH=tmp_path / "bit.db",
        BIT_LOG_DIR=tmp_path / "logs",
        BIT_ALLOWED_DIRECTORIES=f"{tmp_path / 'docs'};{tmp_path / 'work'}",
        BIT_ALLOWED_APPS="notepad;calc;code",
    )

    assert settings.assistant_name == "BIT"
    assert settings.wake_phrase == "Hey BIT"
    assert settings.ai_mode == AIMode.AUTO
    assert settings.tts_engine == TTSEngine.PYTTSX3
    assert not settings.has_openai_key
    assert settings.allowed_apps == ["notepad", "calc", "code"]
    assert len(settings.allowed_directories) == 2
    assert settings.allowed_directories[0] == (tmp_path / "docs").resolve()


def test_settings_never_leaks_api_key_in_safe_summary(tmp_path: Path) -> None:
    secret = "sk-test-1234567890abcdef123456"
    settings = BitSettings(
        _env_file=None,
        OPENAI_API_KEY=secret,
        BIT_DB_PATH=tmp_path / "bit.db",
        BIT_LOG_DIR=tmp_path / "logs",
    )
    summary = settings.safe_summary()
    assert summary["openai_configured"] is True
    assert secret not in str(summary)


def test_logging_redacts_secrets(tmp_path: Path) -> None:
    secret = "sk-proj-supersecretkeyvalue123456789"
    log_dir = tmp_path / "logs"
    logger = setup_logging(log_dir=log_dir, level="DEBUG", explicit_secrets=[secret], console=False)

    logger.info("Connecting with key %s and Bearer abcdef123456789", secret)
    logger.warning("OPENAI_API_KEY=sk-other9876543210987654")

    for handler in list(logger.handlers):
        handler.flush()
        handler.close()
        logger.removeHandler(handler)

    content = (log_dir / "bit.log").read_text(encoding="utf-8")
    assert secret not in content
    assert "abcdef123456789" not in content
    assert "sk-other9876543210987654" not in content
    assert "***REDACTED***" in content


def test_secret_redaction_filter_direct() -> None:
    filt = SecretRedactionFilter(explicit_secrets=["my-custom-secret-token"])
    record = logging.LogRecord(
        name="bit.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Token is my-custom-secret-token and sk-1234567890abcdef",
        args=(),
        exc_info=None,
    )
    assert filt.filter(record)
    assert "my-custom-secret-token" not in record.msg
    assert "sk-1234567890abcdef" not in record.msg
