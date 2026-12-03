"""Security confirmation dialog and thread-safe GUI prompt bridge."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from bit.gui.theme import COLORS
from bit.security.emergency import EmergencyStopController
from bit.security.policy import ActionRisk, ConfirmationRequest


class SecurityConfirmationDialog(QDialog):
    """Modal dialog asking the user to approve or deny a sensitive BIT action."""

    def __init__(self, request: ConfirmationRequest, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("BIT Security Confirmation")
        self.setModal(True)
        self.setMinimumWidth(460)

        risk_color = {
            ActionRisk.LOW: COLORS["cyan"],
            ActionRisk.MEDIUM: COLORS["amber"],
            ActionRisk.HIGH: COLORS["crimson"],
            ActionRisk.FORBIDDEN: COLORS["crimson"],
        }.get(request.risk, COLORS["amber"])

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        badge = QLabel(f"RISK LEVEL: {request.risk.value.upper()}  |  ACTION: {request.action_name}")
        badge.setStyleSheet(
            f"color: {risk_color}; font-weight: 700; padding: 6px 10px; "
            f"border: 1px solid {risk_color}; border-radius: 6px; background-color: #121826;"
        )
        layout.addWidget(badge)

        summary_lbl = QLabel(request.summary)
        summary_lbl.setWordWrap(True)
        summary_lbl.setStyleSheet("font-size: 11.5pt; font-weight: 600;")
        layout.addWidget(summary_lbl)

        if request.details:
            details_box = QPlainTextEdit()
            details_box.setReadOnly(True)
            details_box.setPlainText(request.details)
            details_box.setMaximumHeight(130)
            layout.addWidget(details_box)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        deny_btn = QPushButton("Deny")
        deny_btn.clicked.connect(self.reject)
        btn_row.addWidget(deny_btn)

        approve_btn = QPushButton("Approve Action")
        approve_btn.setObjectName("PrimaryButton")
        approve_btn.setDefault(False)
        approve_btn.clicked.connect(self.accept)
        btn_row.addWidget(approve_btn)

        layout.addLayout(btn_row)


class GuiConfirmationBridge(QObject):
    """Marshals background thread confirmation requests safely to the Qt main thread."""

    _prompt_signal = Signal(object, object, object)

    def __init__(self, emergency_stop: EmergencyStopController, parent_widget: QWidget | None = None) -> None:
        super().__init__(parent_widget)
        self._parent_widget = parent_widget
        self._emergency = emergency_stop
        self._prompt_signal.connect(self._show_dialog, Qt.ConnectionType.QueuedConnection)

    def request(self, req: ConfirmationRequest) -> bool:
        """Block worker thread until user approves/denies on GUI thread (or emergency stop engages)."""
        if self._emergency.is_stopped:
            return False

        done_event = threading.Event()
        result_holder: dict[str, bool] = {"approved": False}

        def _abort_wait() -> None:
            result_holder["approved"] = False
            done_event.set()

        self._emergency.register_abort_hook(_abort_wait)
        try:
            self._prompt_signal.emit(req, done_event, result_holder)
            while not done_event.wait(timeout=0.15):
                if self._emergency.is_stopped:
                    return False
            return result_holder["approved"]
        finally:
            self._emergency.unregister_abort_hook(_abort_wait)

    def _show_dialog(
        self,
        req: ConfirmationRequest,
        done_event: threading.Event,
        result_holder: dict[str, bool],
    ) -> None:
        try:
            dlg = SecurityConfirmationDialog(req, parent=self._parent_widget)
            result_holder["approved"] = dlg.exec() == QDialog.DialogCode.Accepted
        except Exception:
            result_holder["approved"] = False
        finally:
            done_event.set()
