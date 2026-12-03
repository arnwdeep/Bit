"""GUI tests for BIT PySide6 desktop interface."""

from __future__ import annotations

from pathlib import Path

from bit.config.settings import BitSettings
from bit.core.assistant import BitAssistant
from bit.gui.dialogs import SecurityConfirmationDialog
from bit.gui.main_window import BitMainWindow
from bit.security.policy import ActionRisk, ConfirmationRequest
from bit.utils.events import AssistantState


def test_main_window_controls_and_panels(qtbot, tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir(parents=True, exist_ok=True)
    settings = BitSettings(
        _env_file=None,
        BIT_VOICE_ENABLED=False,
        BIT_DB_PATH=tmp_path / "bit.db",
        BIT_LOG_DIR=tmp_path / "logs",
        BIT_SCREENSHOT_DIR=tmp_path / "shots",
        BIT_ALLOWED_DIRECTORIES=str(allowed),
    )
    assistant = BitAssistant(settings, enable_voice=False, configure_logging=False)
    window = BitMainWindow(assistant, auto_start=False)
    qtbot.addWidget(window)

    assert "BIT" in window.windowTitle()
    assert window.orb.state == AssistantState.IDLE

    # Emergency stop & resume button toggle
    window.top_bar._stop_btn.click()
    assert assistant.emergency_stop.is_stopped is True
    qtbot.waitUntil(lambda: window.top_bar._stop_btn.text() == "RESUME BIT")

    window.top_bar._stop_btn.click()
    assert assistant.emergency_stop.is_stopped is False
    qtbot.waitUntil(lambda: window.top_bar._stop_btn.text() == "EMERGENCY STOP")

    # Mute toggle
    window.mic_widget._mute_btn.click()
    assert assistant.voice.is_muted is True

    # Tabs present: Conversation, Memory, Settings
    assert window.tabs.count() == 3
    window.memory_panel.refresh_all()

    window.close()


from PySide6.QtWidgets import QLabel


def test_security_confirmation_dialog(qtbot) -> None:
    req = ConfirmationRequest(
        action_name="browser_submit",
        summary="Submit checkout form?",
        details="URL: https://example.com",
        risk=ActionRisk.HIGH,
    )
    dlg = SecurityConfirmationDialog(req)
    qtbot.addWidget(dlg)
    labels_text = " ".join(lbl.text() for lbl in dlg.findChildren(QLabel))
    assert "HIGH" in labels_text
    assert "browser_submit" in labels_text
    dlg.reject()
