"""Main PySide6 desktop window for BIT."""

from __future__ import annotations

import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from bit.core.assistant import BitAssistant
from bit.gui.dialogs import GuiConfirmationBridge
from bit.gui.theme import BIT_STYLESHEET, COLORS
from bit.gui.widgets import (
    BitStatusOrb,
    ChatPanel,
    MemoryPanel,
    MicStatusWidget,
    SettingsPanel,
    TopControlBar,
)
from bit.utils.events import AssistantEvent, AssistantState, EventType


class BitMainWindow(QMainWindow):
    """Futuristic Windows 11 desktop interface for BIT."""

    _event_signal = Signal(object)

    def __init__(self, assistant: BitAssistant, *, auto_start: bool = True) -> None:
        super().__init__()
        self._assistant = assistant
        self.setWindowTitle("BIT — Personal Windows 11 AI Assistant")
        self.resize(1140, 740)
        self.setMinimumSize(940, 620)
        self.setStyleSheet(BIT_STYLESHEET)

        self._confirmation_bridge = GuiConfirmationBridge(assistant.emergency_stop, self)
        self._assistant.set_confirmation_handler(self._confirmation_bridge.request)

        self._build_ui()

        self._event_signal.connect(self._handle_event, Qt.ConnectionType.QueuedConnection)
        self._assistant.event_bus.subscribe(self._on_bus_event)

        if auto_start:
            self._start_assistant_async()

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QVBoxLayout(root)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(10)

        # Top Bar
        self.top_bar = TopControlBar(voice_enabled=self._assistant.settings.voice_enabled)
        self.top_bar.voice_toggled.connect(self._on_voice_toggled)
        self.top_bar.emergency_stop_clicked.connect(self._on_emergency_stop)
        self.top_bar.resume_clicked.connect(self._on_resume)
        main_layout.addWidget(self.top_bar)

        # Body Split: Left Status Column + Right Tabbed Workspace
        body = QHBoxLayout()
        body.setSpacing(12)

        left_col = QVBoxLayout()
        left_col.setSpacing(10)

        orb_card = QFrame()
        orb_card.setObjectName("CardPanel")
        orb_layout = QVBoxLayout(orb_card)
        self.orb = BitStatusOrb()
        orb_layout.addWidget(self.orb)
        left_col.addWidget(orb_card)

        self.mic_widget = MicStatusWidget(wake_phrase=self._assistant.settings.wake_phrase)
        self.mic_widget.mute_toggled.connect(self._on_mute_toggled)
        self.mic_widget.push_to_talk_clicked.connect(self._assistant.voice.trigger_push_to_talk)
        self.mic_widget.interrupt_clicked.connect(self._assistant.voice.interrupt_speaking)
        left_col.addWidget(self.mic_widget)

        activity_card = QFrame()
        activity_card.setObjectName("CardPanel")
        act_layout = QVBoxLayout(activity_card)
        act_layout.setContentsMargins(10, 10, 10, 10)
        act_lbl = QLabel("Recent Actions")
        act_lbl.setStyleSheet(f"color: {COLORS['cyan']}; font-weight: 700; font-size: 9pt;")
        act_layout.addWidget(act_lbl)
        self.activity_log = QPlainTextEdit()
        self.activity_log.setReadOnly(True)
        self.activity_log.setMaximumBlockCount(100)
        self.activity_log.setStyleSheet("font-family: Consolas, monospace; font-size: 8.5pt;")
        act_layout.addWidget(self.activity_log, 1)
        left_col.addWidget(activity_card, 1)

        left_container = QWidget()
        left_container.setFixedWidth(310)
        left_container.setLayout(left_col)
        body.addWidget(left_container)

        # Right Workspace Tabs
        self.tabs = QTabWidget()
        self.chat_panel = ChatPanel()
        self.chat_panel.command_submitted.connect(self._on_command_submitted)
        self.tabs.addTab(self.chat_panel, "Conversation")

        self.memory_panel = MemoryPanel(self._assistant.memory)
        self.tabs.addTab(self.memory_panel, "Memory")

        self.settings_panel = SettingsPanel(self._assistant.settings)
        self.settings_panel.settings_applied.connect(self._on_settings_applied)
        self.tabs.addTab(self.settings_panel, "Settings")

        body.addWidget(self.tabs, 1)
        main_layout.addLayout(body, 1)

    def _start_assistant_async(self) -> None:
        threading.Thread(target=self._assistant.start, name="bit-startup", daemon=True).start()

    def _on_bus_event(self, event: AssistantEvent) -> None:
        self._event_signal.emit(event)

    def _handle_event(self, event: AssistantEvent) -> None:
        p = event.payload
        et = event.event_type

        if et == EventType.STATE_CHANGED:
            self.orb.set_state(str(p.get("state", "idle")))
        elif et == EventType.MIC_LEVEL:
            lvl = float(p.get("level", 0.0))
            self.orb.set_mic_level(lvl)
            self.mic_widget.set_level(lvl)
        elif et == EventType.MIC_ACTIVE:
            self.mic_widget.set_mic_active(
                active=bool(p.get("active", False)),
                muted=bool(p.get("muted", False)),
                error=str(p.get("error", "")),
            )
        elif et == EventType.WAKE_DETECTED:
            self._log_activity(f"Wake phrase detected: {p.get('phrase', 'Hey BIT')}")
        elif et == EventType.USER_MESSAGE:
            self.chat_panel.append_user_message(str(p.get("text", "")))
        elif et == EventType.ASSISTANT_MESSAGE:
            self.chat_panel.append_assistant_message(
                text=str(p.get("text", "")),
                provider=str(p.get("provider", "local")),
                model=str(p.get("model", "")),
                failed_over=bool(p.get("failed_over", False)),
            )
            self.memory_panel.refresh_all()
            self._log_activity(f"Reply via {p.get('provider', 'local')} ({p.get('model', '')})")
        elif et == EventType.TASK_PROGRESS:
            self.top_bar.update_task_progress(
                progress=int(p.get("progress", 0)),
                status=str(p.get("status", "")),
            )
        elif et == EventType.PROVIDER_STATUS:
            self.top_bar.update_provider_status(
                cloud_configured=p.get("cloud_configured"),
                local_available=p.get("local_available"),
                active_provider=p.get("active_provider"),
                active_model=p.get("active_model"),
            )
        elif et == EventType.EMERGENCY_STOP:
            self.top_bar.set_emergency_stopped(True)
            self.orb.set_state(AssistantState.STOPPED)
            self._log_activity(f"EMERGENCY STOP: {p.get('reason', '')}")

    def _on_command_submitted(self, text: str) -> None:
        self._log_activity(f"Command: {text[:60]}")
        self._assistant.submit_command_async(text, speak_response=self._assistant.settings.voice_enabled)

    def _on_voice_toggled(self, enabled: bool) -> None:
        self._assistant.settings.voice_enabled = enabled
        self._assistant.voice.set_voice_enabled(enabled)
        self._log_activity(f"Voice activation {'enabled' if enabled else 'disabled'}")

    def _on_mute_toggled(self, muted: bool) -> None:
        self._assistant.voice.set_muted(muted)
        self._log_activity(f"Microphone {'muted' if muted else 'unmuted'}")

    def _on_emergency_stop(self) -> None:
        self._assistant.emergency_stop_now()
        self.top_bar.set_emergency_stopped(True)
        self.orb.set_state(AssistantState.STOPPED)

    def _on_resume(self) -> None:
        self._assistant.resume_from_stop()
        self.top_bar.set_emergency_stopped(False)
        self._log_activity("BIT resumed from Emergency Stop")

    def _on_settings_applied(self) -> None:
        self._log_activity("Runtime settings updated")
        threading.Thread(
            target=self._assistant.refresh_provider_health,
            name="bit-health-refresh",
            daemon=True,
        ).start()

    def _log_activity(self, msg: str) -> None:
        self.activity_log.appendPlainText(msg)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._assistant.event_bus.unsubscribe(self._on_bus_event)
        self._assistant.shutdown()
        super().closeEvent(event)
