"""Animated futuristic BIT status core widget."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from bit.gui.theme import COLORS
from bit.utils.events import AssistantState


class BitStatusOrb(QWidget):
    """Holographic animated orb showing BIT's live listening/thinking/speaking/stopped state."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(190, 210)
        self._state = AssistantState.IDLE
        self._mic_level = 0.0
        self._phase = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(40)  # 25 FPS smooth animation
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    @property
    def state(self) -> AssistantState:
        return self._state

    def set_state(self, state: AssistantState | str) -> None:
        if isinstance(state, str):
            try:
                state = AssistantState(state.lower())
            except ValueError:
                state = AssistantState.IDLE
        self._state = state
        self.update()

    def set_mic_level(self, level: float) -> None:
        self._mic_level = max(0.0, min(1.0, float(level)))

    def _tick(self) -> None:
        speed = {
            AssistantState.IDLE: 0.05,
            AssistantState.LISTENING: 0.14,
            AssistantState.THINKING: 0.22,
            AssistantState.SPEAKING: 0.18,
            AssistantState.MUTED: 0.02,
            AssistantState.STOPPED: 0.0,
            AssistantState.ERROR: 0.08,
        }.get(self._state, 0.05)
        self._phase = (self._phase + speed) % (math.tau * 100)
        self.update()

    def _state_color(self) -> QColor:
        mapping = {
            AssistantState.IDLE: COLORS["cyan"],
            AssistantState.LISTENING: "#00F5D4",
            AssistantState.THINKING: COLORS["amber"],
            AssistantState.SPEAKING: COLORS["emerald"],
            AssistantState.MUTED: COLORS["slate"],
            AssistantState.STOPPED: COLORS["crimson"],
            AssistantState.ERROR: COLORS["crimson"],
        }
        return QColor(mapping.get(self._state, COLORS["cyan"]))

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        cx = w / 2.0
        cy = (h - 26) / 2.0
        base_r = min(w, h - 30) * 0.32

        color = self._state_color()
        pulse = math.sin(self._phase) * 0.5 + 0.5
        mic_boost = self._mic_level * 14.0 if self._state == AssistantState.LISTENING else 0.0
        speak_boost = pulse * 10.0 if self._state == AssistantState.SPEAKING else 0.0

        # Outer radial glow
        glow_r = base_r * 1.65 + mic_boost + speak_boost
        grad = QRadialGradient(QPointF(cx, cy), glow_r)
        glow_col = QColor(color)
        glow_col.setAlpha(75 if self._state != AssistantState.STOPPED else 55)
        grad.setColorAt(0.0, glow_col)
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(grad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), glow_r, glow_r)

        # Rotating arc ring
        outer_r = base_r * 1.25 + mic_boost * 0.4
        arc_rect = QRectF(cx - outer_r, cy - outer_r, outer_r * 2, outer_r * 2)
        pen_outer = QPen(color, 2.5)
        painter.setPen(pen_outer)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        start_deg = int((self._phase * 55) % 360) * 16
        span_deg = 120 * 16 if self._state == AssistantState.THINKING else 260 * 16
        painter.drawArc(arc_rect, start_deg, span_deg)

        if self._state == AssistantState.THINKING:
            painter.drawArc(arc_rect, start_deg + 180 * 16, 120 * 16)

        # Inner core ring
        core_r = base_r * (0.88 + 0.08 * pulse) + speak_boost * 0.35
        core_fill = QColor(color)
        core_fill.setAlpha(38)
        painter.setBrush(core_fill)
        painter.setPen(QPen(color, 2.0))
        painter.drawEllipse(QPointF(cx, cy), core_r, core_r)

        # BIT emblem text
        painter.setPen(QColor(COLORS["text_primary"]))
        painter.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        painter.drawText(QRectF(cx - core_r, cy - 16, core_r * 2, 32), Qt.AlignmentFlag.AlignCenter, "BIT")

        # State label below orb
        painter.setPen(color)
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        label = self._state.value.upper()
        painter.drawText(QRectF(0, h - 24, w, 22), Qt.AlignmentFlag.AlignCenter, label)
