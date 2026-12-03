"""Security policy enforcement: allowlists, path validation, and confirmation gates."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from bit.config.settings import BitSettings
from bit.utils.logging_setup import get_logger

logger = get_logger("security.policy")


class SecurityError(PermissionError):
    """Raised when an action violates BIT's security policy."""


class ActionRisk(str, Enum):
    """Risk classification for assistant actions."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    FORBIDDEN = "forbidden"


class ConfirmationRequest(BaseModel):
    """Details presented to the user before executing a sensitive action."""

    action_name: str
    summary: str
    details: str = ""
    risk: ActionRisk = ActionRisk.MEDIUM
    parameters: dict[str, Any] = Field(default_factory=dict)


ConfirmationHandler = Callable[[ConfirmationRequest], bool]


# Canonical mapping from friendly app aliases to safe Windows executable targets.
APP_CATALOG: dict[str, dict[str, Any]] = {
    "notepad": {"exe": "notepad.exe", "process_names": ["notepad.exe"]},
    "calc": {"exe": "calc.exe", "process_names": ["CalculatorApp.exe", "calc.exe"]},
    "calculator": {"exe": "calc.exe", "process_names": ["CalculatorApp.exe", "calc.exe"]},
    "mspaint": {"exe": "mspaint.exe", "process_names": ["mspaint.exe"]},
    "paint": {"exe": "mspaint.exe", "process_names": ["mspaint.exe"]},
    "explorer": {"exe": "explorer.exe", "process_names": ["explorer.exe"]},
    "file explorer": {"exe": "explorer.exe", "process_names": ["explorer.exe"]},
    "msedge": {"exe": "msedge.exe", "process_names": ["msedge.exe"]},
    "edge": {"exe": "msedge.exe", "process_names": ["msedge.exe"]},
    "chrome": {"exe": "chrome.exe", "process_names": ["chrome.exe"]},
    "google chrome": {"exe": "chrome.exe", "process_names": ["chrome.exe"]},
    "firefox": {"exe": "firefox.exe", "process_names": ["firefox.exe"]},
    "code": {"exe": "code.exe", "process_names": ["Code.exe", "code.exe"]},
    "vscode": {"exe": "code.exe", "process_names": ["Code.exe", "code.exe"]},
    "vs code": {"exe": "code.exe", "process_names": ["Code.exe", "code.exe"]},
    "winword": {"exe": "winword.exe", "process_names": ["WINWORD.EXE"]},
    "word": {"exe": "winword.exe", "process_names": ["WINWORD.EXE"]},
    "excel": {"exe": "excel.exe", "process_names": ["EXCEL.EXE"]},
    "spotify": {"exe": "spotify.exe", "process_names": ["Spotify.exe"]},
    "vlc": {"exe": "vlc.exe", "process_names": ["vlc.exe"]},
}

APP_ALIASES: dict[str, str] = {
    "calculator": "calc",
    "paint": "mspaint",
    "file explorer": "explorer",
    "edge": "msedge",
    "google chrome": "chrome",
    "vscode": "code",
    "vs code": "code",
    "word": "winword",
}

SENSITIVE_FILENAME_PATTERNS = {
    ".env",
    ".env.local",
    ".env.production",
    "id_rsa",
    "id_ed25519",
}

SENSITIVE_EXTENSIONS = {".pem", ".key", ".pfx", ".p12", ".kdbx"}

CONSEQUENTIAL_BROWSER_KEYWORDS = (
    "purchase",
    "buy",
    "checkout",
    "pay",
    "order",
    "submit",
    "delete",
    "remove account",
    "change password",
    "transfer",
    "confirm payment",
    "place order",
    "send",
)


class SecurityPolicy:
    """Enforces allowlists, path sandboxing, and explicit user confirmations."""

    def __init__(
        self,
        settings: BitSettings,
        confirmation_handler: ConfirmationHandler | None = None,
    ) -> None:
        self._settings = settings
        self._confirmation_handler = confirmation_handler

    def set_confirmation_handler(self, handler: ConfirmationHandler | None) -> None:
        """Set or replace the interactive confirmation callback."""
        self._confirmation_handler = handler

    def validate_path(self, raw_path: str | Path, *, allow_sensitive_read: bool = False) -> Path:
        """Resolve a path and ensure it resides inside an allowlisted directory."""
        if not raw_path or not str(raw_path).strip():
            raise SecurityError("Path cannot be empty.")

        candidate = Path(raw_path).expanduser()
        if not candidate.is_absolute():
            # Anchor relative paths to the first allowlisted directory (or workspace)
            allowed = self._settings.allowed_directories
            base = allowed[-1] if allowed else Path.cwd()
            candidate = base / candidate

        try:
            resolved = candidate.resolve(strict=False)
        except OSError as exc:
            raise SecurityError(f"Invalid path '{raw_path}': {exc}") from exc

        allowed_dirs = self._settings.allowed_directories
        if not any(self._is_within(resolved, base) for base in allowed_dirs):
            logger.warning("Blocked path outside allowlisted directories: %s", resolved)
            raise SecurityError(
                f"Access denied: '{resolved}' is outside BIT's allowlisted directories."
            )

        if not allow_sensitive_read:
            name_lower = resolved.name.lower()
            if name_lower in SENSITIVE_FILENAME_PATTERNS or resolved.suffix.lower() in SENSITIVE_EXTENSIONS:
                logger.warning("Blocked access to sensitive file: %s", resolved.name)
                raise SecurityError(f"Access denied: '{resolved.name}' is protected by security policy.")

        return resolved

    @staticmethod
    def _is_within(target: Path, parent: Path) -> bool:
        try:
            return target.is_relative_to(parent.resolve(strict=False))
        except (OSError, ValueError):
            return False

    def resolve_allowed_app(self, app_name: str) -> tuple[str, dict[str, Any]]:
        """Validate an application name against the allowlist and return (canonical_key, metadata)."""
        cleaned = app_name.strip().lower()
        canonical = APP_ALIASES.get(cleaned, cleaned)
        allowed = set(self._settings.allowed_apps)
        if canonical not in allowed and cleaned not in allowed:
            logger.warning("Blocked unapproved application request: %s", app_name)
            raise SecurityError(
                f"Application '{app_name}' is not in BIT's approved applications list."
            )
        meta = APP_CATALOG.get(canonical) or APP_CATALOG.get(cleaned)
        if not meta:
            raise SecurityError(
                f"Application '{app_name}' has no safe executable mapping in BIT's catalog."
            )
        return canonical, meta

    def validate_url(self, url: str) -> str:
        """Allow only standard http/https URLs for browser navigation."""
        cleaned = url.strip()
        if not cleaned:
            raise SecurityError("URL cannot be empty.")
        if "://" not in cleaned and "." in cleaned and not cleaned.startswith("/"):
            cleaned = f"https://{cleaned}"
        parsed = urlparse(cleaned)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
            logger.warning("Blocked unsafe or malformed URL: %s", url)
            raise SecurityError("Only valid http:// or https:// URLs are permitted.")
        return cleaned

    def assess_action_risk(self, action_name: str, parameters: dict[str, Any] | None = None) -> ActionRisk:
        """Determine risk level and whether user confirmation is needed."""
        params = parameters or {}
        if action_name in {"run_shell", "exec", "eval", "shell_command"}:
            return ActionRisk.FORBIDDEN

        if action_name in {"delete_file", "delete_folder", "modify_file", "overwrite_file"}:
            return ActionRisk.HIGH

        if action_name in {"browser_submit", "browser_fill_form", "browser_click"}:
            text_blob = " ".join(str(v).lower() for v in params.values())
            if action_name == "browser_submit" or any(kw in text_blob for kw in CONSEQUENTIAL_BROWSER_KEYWORDS):
                return ActionRisk.HIGH
            if action_name == "browser_fill_form":
                return ActionRisk.MEDIUM
            return ActionRisk.LOW

        if action_name in {"type_text", "close_app", "hotkey"}:
            return ActionRisk.MEDIUM

        return ActionRisk.LOW

    def requires_confirmation(self, action_name: str, parameters: dict[str, Any] | None = None) -> bool:
        """Return True if the action must be confirmed by the user before execution."""
        risk = self.assess_action_risk(action_name, parameters)
        if risk == ActionRisk.FORBIDDEN:
            return True
        if risk == ActionRisk.HIGH:
            if action_name in {"delete_file", "delete_folder"} and not self._settings.confirm_file_delete:
                return False
            if action_name in {"browser_submit", "browser_fill_form", "browser_click"} and not self._settings.confirm_browser_submit:
                return False
            return True
        if action_name == "type_text":
            return self._settings.confirm_typing
        if action_name == "browser_fill_form":
            return self._settings.confirm_browser_submit
        if action_name == "close_app":
            return True
        return False

    def request_confirmation(self, request: ConfirmationRequest) -> bool:
        """Ask the user for confirmation; fail-closed (returns False) if no handler exists."""
        if request.risk == ActionRisk.FORBIDDEN:
            logger.warning("Blocked forbidden action: %s", request.action_name)
            return False
        if self._confirmation_handler is None:
            logger.warning(
                "Confirmation denied for '%s': no confirmation handler registered.",
                request.action_name,
            )
            return False
        try:
            approved = bool(self._confirmation_handler(request))
            logger.info(
                "User confirmation for '%s': %s",
                request.action_name,
                "APPROVED" if approved else "DENIED",
            )
            return approved
        except Exception as exc:
            logger.error("Confirmation handler error for '%s': %s", request.action_name, exc)
            return False
