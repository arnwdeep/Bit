"""Top control bar with BIT branding, Cloud/Local AI status, voice toggle, progress, and emergency stop."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from bit.gui.theme import COLORS


class TopControlBar(QFrame):
    """Header bar with AI provider badges, voice toggle, task progress, and Emergency Stop."""

    voice_toggled = Signal(bool)
    emergency_stop_clicked = Signal()
    resume_clicked = Signal()

    def __init__(self, voice_enabled: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("CardPanel")
        self._stopped = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 10)
        outer.setSpacing(8)

        top_row = QHBoxLayout()
        title = QLabel("BIT")
        title.setStyleSheet(f"font-size: 17pt; font-weight: 800; color: {COLORS['cyan']}; letter-spacing: 2px;")
        top_row.addWidget(title)

        subtitle = QLabel("Personal Windows 11 AI Assistant")
        subtitle.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9.5pt; padding-top: 4px;")
        top_row.addWidget(subtitle)
        top_row.addStretch()

        self._cloud_badge = QLabel("Cloud: Checking")
        self._cloud_badge.setStyleSheet(self._badge_style(COLORS["slate"]))
        top_row.addWidget(self._cloud_badge)

        self._local_badge = QLabel("Local: Checking")
        self._local_badge.setStyleSheet(self._badge_style(COLORS["slate"]))
        top_row.addWidget(self._local_badge)

        self._voice_btn = QPushButton("Voice: ON" if voice_enabled else "Voice: OFF")
        self._voice_btn.setCheckable(True)
        self._voice_btn.setChecked(voice_enabled)
        self._voice_btn.toggled.connect(self._on_voice_toggled)
        top_row.addWidget(self._voice_btn)

        self._stop_btn = QPushButton("EMERGENCY STOP")
        self._stop_btn.setObjectName("EmergencyStopButton")
        self._stop_btn.clicked.connect(self._on_stop_or_resume)
        top_row.addWidget(self._stop_btn)

        outer.addLayout(top_row)

        progress_row = QHBoxLayout()
        self._task_label = QLabel("Ready")
        self._task_label.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        progress_row.addWidget(self._task_label)

        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setFixedWidth(220)
        progress_row.addWidget(self._progress_bar)
        outer.addLayout(progress_row)

    @staticmethod
    def _badge_style(color: str) -> str:
        return (
            f"color: {color}; border: 1px solid {color}; border-radius: 10px; "
            f"padding: 3px 10px; font-size: 8.5pt; font-weight: 700; background-color: #0B111C;"
        )

    def _on_voice_toggled(self, checked: bool) -> None:
        self._voice_btn.setText("Voice: ON" if checked else "Voice: OFF")
        self.voice_toggled.emit(checked)

    def _on_stop_or_resume(self) -> None:
        if self._stopped:
            self.resume_clicked.emit()
        else:
            self.emergency_stop_clicked.emit()

    def set_emergency_stopped(self, stopped: bool) -> None:
        self._stopped = stopped
        if stopped:
            self._stop_btn.setText("RESUME BIT")
            self._stop_btn.setObjectName("ResumeButton")
        else:
            self._stop_btn.setText("EMERGENCY STOP")
            self._stop_btn.setObjectName("EmergencyStopButton")
        self._stop_btn.style().unpolish(self._stop_btn)
        self._stop_btn.style().polish(self._stop_btn)

    def update_provider_status(
        self,
        *,
        cloud_configured: bool | None = None,
        local_available: bool | None = None,
        active_provider: str | None = None,
        active_model: str | None = None,
    ) -> None:
        if cloud_configured is not None:
            if cloud_configured:
                self._cloud_badge.setText("Cloud: OpenAI Ready")
                self._cloud_badge.setStyleSheet(self._badge_style(COLORS["cyan"]))
            else:
                self._cloud_badge.setText("Cloud: No Key")
                self._cloud_badge.setStyleSheet(self._badge_style(COLORS["slate"]))

        if local_available is not None:
            if local_available:
                self._local_badge.setText("Local: Ollama Online")
                self._local_badge.setStyleSheet(self._badge_style(COLORS["emerald"]))
            else:
                self._local_badge.setText("Local: Offline")
                self._local_badge.setStyleSheet(self._badge_style(COLORS["amber"]))

        if active_provider and active_model:
            if active_provider == "cloud":
                self._cloud_badge.setText(f"Cloud: {active_model}")
                self._cloud_badge.setStyleSheet(self._badge_style(COLORS["cyan"]))
            elif active_provider == "local":
                self._local_badge.setText(f"Local: {active_model}")
                self._local_badge.setStyleSheet(self._badge_style(COLORS["emerald"]))

    def update_task_progress(self, progress: int, status: str) -> None:
        self._progress_bar.setValue(max(0, min(100, int(progress))))
        self._task_label.setText(status)
