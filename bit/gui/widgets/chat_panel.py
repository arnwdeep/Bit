"""Conversation history and text command input widget."""

from __future__ import annotations

import html

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from bit.gui.theme import COLORS


class ChatPanel(QWidget):
    """Displays conversation history, provider tags, quick actions, and command input."""

    command_submitted = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        self._history = QTextBrowser()
        self._history.setOpenExternalLinks(False)
        self._history.setStyleSheet(
            f"background-color: {COLORS['bg_input']}; border: 1px solid {COLORS['border']}; "
            f"border-radius: 10px; padding: 10px;"
        )
        layout.addWidget(self._history, 1)

        # Quick action chips
        chips_row = QHBoxLayout()
        for label, cmd in (
            ("Screenshot", "take a screenshot"),
            ("Open Notepad", "open notepad"),
            ("Volume 50%", "set volume to 50"),
            ("Search Web", "search the web for Windows 11 productivity tips"),
        ):
            chip = QPushButton(label)
            chip.setStyleSheet("font-size: 8.5pt; padding: 4px 10px;")
            chip.clicked.connect(lambda _=False, c=cmd: self.command_submitted.emit(c))
            chips_row.addWidget(chip)
        chips_row.addStretch()
        layout.addLayout(chips_row)

        input_row = QHBoxLayout()
        self._input = QLineEdit()
        self._input.setPlaceholderText('Type a command for BIT (or say "Hey BIT")...')
        self._input.returnPressed.connect(self._submit)
        input_row.addWidget(self._input, 1)

        send_btn = QPushButton("Send")
        send_btn.setObjectName("PrimaryButton")
        send_btn.clicked.connect(self._submit)
        input_row.addWidget(send_btn)
        layout.addLayout(input_row)

        self.append_system_notice("BIT initialized. Say 'Hey BIT' or type a command below.")

    def _submit(self) -> None:
        text = self._input.text().strip()
        if not text:
            return
        self._input.clear()
        self.command_submitted.emit(text)

    def append_user_message(self, text: str) -> None:
        safe = html.escape(text).replace("\n", "<br>")
        block = (
            f"<div style='margin: 8px 0; text-align: right;'>"
            f"<span style='color:{COLORS['cyan']}; font-weight:700; font-size:9pt;'>YOU</span><br>"
            f"<span style='background-color:#15253D; padding:6px 10px; border-radius:8px; "
            f"display:inline-block; color:{COLORS['text_primary']};'>{safe}</span>"
            f"</div>"
        )
        self._history.append(block)

    def append_assistant_message(
        self,
        text: str,
        provider: str = "local",
        model: str = "",
        failed_over: bool = False,
    ) -> None:
        safe = html.escape(text).replace("\n", "<br>")
        tag = f"{provider.upper()}" + (f" / {html.escape(model)}" if model else "")
        if failed_over:
            tag += " (failover)"
        block = (
            f"<div style='margin: 8px 0;'>"
            f"<span style='color:{COLORS['emerald']}; font-weight:700; font-size:9pt;'>BIT</span> "
            f"<span style='color:{COLORS['text_muted']}; font-size:8pt;'>[{tag}]</span><br>"
            f"<span style='color:{COLORS['text_primary']};'>{safe}</span>"
            f"</div>"
        )
        self._history.append(block)

    def append_system_notice(self, text: str) -> None:
        safe = html.escape(text)
        self._history.append(
            f"<div style='margin: 6px 0; color:{COLORS['text_muted']}; font-size:9pt;'><i>{safe}</i></div>"
        )
