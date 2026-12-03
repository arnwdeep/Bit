"""Centralized logging configuration with automatic secret redaction."""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path


class SecretRedactionFilter(logging.Filter):
    """Logging filter that masks API keys, bearer tokens, and explicit secrets."""

    _PATTERNS: list[tuple[re.Pattern[str], str]] = [
        (re.compile(r"sk-(?:proj-|svcacct-)?[A-Za-z0-9_\-]{12,}"), "sk-***REDACTED***"),
        (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]{8,}", re.IGNORECASE), r"\1***REDACTED***"),
        (
            re.compile(r"(OPENAI_API_KEY\s*[=:]\s*)[^\s,;\"']+", re.IGNORECASE),
            r"\1***REDACTED***",
        ),
        (
            re.compile(r"([\"']?(?:api_key|secret|token|password)[\"']?\s*[=:]\s*[\"']?)[^\"'\s,}]+", re.IGNORECASE),
            r"\1***REDACTED***",
        ),
    ]

    def __init__(self, explicit_secrets: list[str] | None = None) -> None:
        super().__init__()
        self._explicit_secrets = [s for s in (explicit_secrets or []) if s and len(s) >= 6]

    def add_secret(self, secret: str | None) -> None:
        """Register an additional runtime secret string to redact."""
        if secret and len(secret) >= 6 and secret not in self._explicit_secrets:
            self._explicit_secrets.append(secret)

    def redact_text(self, text: str) -> str:
        """Return text with all recognized secrets redacted."""
        result = text
        for secret in self._explicit_secrets:
            if secret in result:
                result = result.replace(secret, "***REDACTED***")
        for pattern, replacement in self._PATTERNS:
            result = pattern.sub(replacement, result)
        return result

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self.redact_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    self.redact_text(arg) if isinstance(arg, str) else arg for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: (self.redact_text(v) if isinstance(v, str) else v)
                    for k, v in record.args.items()
                }
        return True


def setup_logging(
    log_dir: Path | str = Path("logs"),
    level: str = "INFO",
    explicit_secrets: list[str] | None = None,
    console: bool = True,
) -> logging.Logger:
    """Configure the root 'bit' logger with rotating file and optional console output."""
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)
    log_file = log_path / "bit.log"

    logger = logging.getLogger("bit")
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)
    logger.propagate = False

    # Close and clear existing handlers cleanly on re-initialization
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass

    redactor = SecretRedactionFilter(explicit_secrets=explicit_secrets)
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redactor)
    logger.addHandler(file_handler)

    if console:
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(numeric_level)
        stream_handler.setFormatter(formatter)
        stream_handler.addFilter(redactor)
        logger.addHandler(stream_handler)

    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced child logger under 'bit'."""
    if name == "bit" or name.startswith("bit."):
        return logging.getLogger(name)
    return logging.getLogger(f"bit.{name}")
