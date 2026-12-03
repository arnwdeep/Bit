"""Visible microphone activity indicator, live audio meter, and voice controls."""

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


class MicStatusWidget(QFrame):
    """Displays visible microphone state, live level meter, mute, and push-to-talk controls."""

    mute_toggled = Signal(bool)
    push_to_talk_clicked = Signal()
    interrupt_clicked = Signal()

    def __init__(self, wake_phrase: str = "Hey BIT", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("CardPanel")
        self._muted = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        self._dot = QLabel("●")
        self._dot.setStyleSheet(f"color: {COLORS['slate']}; font-size: 13pt;")
        header.addWidget(self._dot)

        self._status_lbl = QLabel("Mic: Initializing...")
        self._status_lbl.setStyleSheet("font-weight: 600;")
        header.addWidget(self._status_lbl, 1)

        wake_lbl = QLabel(f'Wake: "{wake_phrase}"')
        wake_lbl.setStyleSheet(f"color: {COLORS['cyan']}; font-size: 9pt;")
        header.addWidget(wake_lbl)
        layout.addLayout(header)

        self._level_bar = QProgressBar()
        self._level_bar.setRange(0, 100)
        self._level_bar.setValue(0)
        self._level_bar.setTextVisible(False)
        self._level_bar.setFixedHeight(10)
        layout.addWidget(self._level_bar)

        btn_row = QHBoxLayout()
        self._ptt_btn = QPushButton("Listen Now")
        self._ptt_btn.setObjectName("PrimaryButton")
        self._ptt_btn.clicked.connect(self.push_to_talk_clicked.emit)
        btn_row.addWidget(self._ptt_btn)

        self._mute_btn = QPushButton("Mute Mic")
        self._mute_btn.setCheckable(True)
        self._mute_btn.toggled.connect(self._on_mute_toggled)
        btn_row.addWidget(self._mute_btn)

        self._stop_tts_btn = QPushButton("Stop Speaking")
        self._stop_tts_btn.clicked.connect(self.interrupt_clicked.emit)
        btn_row.addWidget(self._stop_tts_btn)

        layout.addLayout(btn_row)

    def _on_mute_toggled(self, checked: bool) -> None:
        self._muted = checked
        self._mute_btn.setText("Unmute Mic" if checked else "Mute Mic")
        self.mute_toggled.emit(checked)

    def set_mic_active(self, active: bool, muted: bool = False, error: str = "") -> None:
        if muted:
            self._dot.setStyleSheet(f"color: {COLORS['amber']}; font-size: 13pt;")
            self._status_lbl.setText("Mic: Muted")
            self._level_bar.setValue(0)
        elif active:
            self._dot.setStyleSheet(f"color: {COLORS['emerald']}; font-size: 13pt;")
            self._status_lbl.setText("Mic: Live (Listening)")
        elif error:
            self._dot.setStyleSheet(f"color: {COLORS['crimson']}; font-size: 13pt;")
            self._status_lbl.setText("Mic: Unavailable")
        else:
            self._dot.setStyleSheet(f"color: {COLORS['slate']}; font-size: 13pt;")
            self._status_lbl.setText("Mic: Standby")

        if self._mute_btn.isChecked() != muted:
            self._mute_btn.blockSignals(True)
            self._mute_btn.setChecked(muted)
            self._mute_btn.setText("Unmute Mic" if muted else "Mute Mic")
            self._mute_btn.blockSignals(False)

    def set_level(self, level: float) -> None:
        pct = max(0, min(100, int(level * 100)))
        self._level_bar.setValue(pct)
