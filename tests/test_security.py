"""Unit tests for BIT security policy and emergency stop controller."""

from __future__ import annotations

from pathlib import Path

import pytest

from bit.config.settings import BitSettings
from bit.security.emergency import EmergencyStopController, EmergencyStoppedError
from bit.security.policy import ActionRisk, ConfirmationRequest, SecurityError, SecurityPolicy


def _make_settings(tmp_path: Path) -> BitSettings:
    allowed = tmp_path / "allowed"
    allowed.mkdir(parents=True, exist_ok=True)
    return BitSettings(
        _env_file=None,
        BIT_ALLOWED_DIRECTORIES=str(allowed),
        BIT_ALLOWED_APPS="notepad;calc;msedge",
    )


def test_path_validation_allows_inside_and_blocks_outside(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    policy = SecurityPolicy(settings)

    inside = tmp_path / "allowed" / "notes" / "todo.txt"
    validated = policy.validate_path(inside)
    assert validated == inside.resolve()

    outside = tmp_path / "outside" / "secret.txt"
    with pytest.raises(SecurityError):
        policy.validate_path(outside)

    traversal = tmp_path / "allowed" / ".." / "outside" / "escape.txt"
    with pytest.raises(SecurityError):
        policy.validate_path(traversal)


def test_path_validation_blocks_sensitive_files(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    policy = SecurityPolicy(settings)

    env_file = tmp_path / "allowed" / ".env"
    with pytest.raises(SecurityError):
        policy.validate_path(env_file)

    key_file = tmp_path / "allowed" / "private.pem"
    with pytest.raises(SecurityError):
        policy.validate_path(key_file)


def test_app_allowlist_and_aliases(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    policy = SecurityPolicy(settings)

    canonical, meta = policy.resolve_allowed_app("Calculator")
    assert canonical == "calc"
    assert meta["exe"] == "calc.exe"

    with pytest.raises(SecurityError):
        policy.resolve_allowed_app("powershell")

    with pytest.raises(SecurityError):
        policy.resolve_allowed_app("cmd")


def test_url_validation(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    policy = SecurityPolicy(settings)

    assert policy.validate_url("example.com") == "https://example.com"
    assert policy.validate_url("https://python.org/docs") == "https://python.org/docs"

    with pytest.raises(SecurityError):
        policy.validate_url("file:///C:/Windows/System32/cmd.exe")

    with pytest.raises(SecurityError):
        policy.validate_url("javascript:alert(1)")


def test_confirmation_fail_closed_and_handler(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    policy = SecurityPolicy(settings)

    req = ConfirmationRequest(
        action_name="type_text",
        summary="Type text into Notepad",
        risk=ActionRisk.MEDIUM,
    )
    # Fail closed when no handler exists
    assert policy.request_confirmation(req) is False

    # Forbidden actions always denied even if handler returns True
    policy.set_confirmation_handler(lambda r: True)
    forbidden_req = ConfirmationRequest(
        action_name="run_shell",
        summary="Run shell",
        risk=ActionRisk.FORBIDDEN,
    )
    assert policy.request_confirmation(forbidden_req) is False
    assert policy.request_confirmation(req) is True


def test_emergency_stop_controller() -> None:
    stop = EmergencyStopController()
    called: list[str] = []
    stop.register_abort_hook(lambda: called.append("aborted"))

    assert not stop.is_stopped
    stop.check()

    stop.trigger("Manual halt")
    assert stop.is_stopped
    assert called == ["aborted"]
    assert stop.reason == "Manual halt"

    with pytest.raises(EmergencyStoppedError):
        stop.check()

    stop.reset()
    assert not stop.is_stopped
    stop.check()
