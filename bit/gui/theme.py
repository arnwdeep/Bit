"""Futuristic dark theme palette and QSS stylesheet for BIT."""

from __future__ import annotations

COLORS = {
    "bg_root": "#080C14",
    "bg_panel": "#0F1624",
    "bg_card": "#151F32",
    "bg_input": "#0B111C",
    "border": "#1F2E47",
    "border_glow": "#00E5FF",
    "text_primary": "#E8F1FF",
    "text_muted": "#8FA6C9",
    "cyan": "#00E5FF",
    "emerald": "#00E676",
    "amber": "#FFB300",
    "crimson": "#FF3B5C",
    "slate": "#4B5E7A",
}

BIT_STYLESHEET = f"""
QMainWindow, QWidget {{
    background-color: {COLORS["bg_root"]};
    color: {COLORS["text_primary"]};
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 10pt;
}}

QFrame#CardPanel, QGroupBox {{
    background-color: {COLORS["bg_panel"]};
    border: 1px solid {COLORS["border"]};
    border-radius: 12px;
}}

QGroupBox {{
    margin-top: 12px;
    padding-top: 14px;
    font-weight: 600;
    color: {COLORS["cyan"]};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}}

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: {COLORS["bg_input"]};
    border: 1px solid {COLORS["border"]};
    border-radius: 8px;
    padding: 6px 10px;
    color: {COLORS["text_primary"]};
    selection-background-color: {COLORS["cyan"]};
    selection-color: #051018;
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{
    border: 1px solid {COLORS["cyan"]};
}}

QPushButton {{
    background-color: {COLORS["bg_card"]};
    border: 1px solid {COLORS["border"]};
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
    color: {COLORS["text_primary"]};
}}

QPushButton:hover {{
    border-color: {COLORS["cyan"]};
    background-color: #1A2840;
}}

QPushButton:pressed {{
    background-color: #101A2B;
}}

QPushButton#PrimaryButton {{
    background-color: #005B73;
    border: 1px solid {COLORS["cyan"]};
    color: #FFFFFF;
}}

QPushButton#PrimaryButton:hover {{
    background-color: #007896;
}}

QPushButton#EmergencyStopButton {{
    background-color: #4A0D1B;
    border: 1px solid {COLORS["crimson"]};
    color: #FFD6DE;
    font-weight: 700;
    padding: 8px 16px;
}}

QPushButton#EmergencyStopButton:hover {{
    background-color: #701328;
}}

QPushButton#ResumeButton {{
    background-color: #0B4A2A;
    border: 1px solid {COLORS["emerald"]};
    color: #D8FFE8;
    font-weight: 700;
    padding: 8px 16px;
}}

QTabWidget::pane {{
    border: 1px solid {COLORS["border"]};
    border-radius: 10px;
    background-color: {COLORS["bg_panel"]};
    top: -1px;
}}

QTabBar::tab {{
    background-color: {COLORS["bg_root"]};
    color: {COLORS["text_muted"]};
    border: 1px solid {COLORS["border"]};
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 8px 18px;
    margin-right: 4px;
    font-weight: 600;
}}

QTabBar::tab:selected {{
    background-color: {COLORS["bg_panel"]};
    color: {COLORS["cyan"]};
    border-color: {COLORS["cyan"]};
}}

QTableWidget {{
    background-color: {COLORS["bg_input"]};
    border: 1px solid {COLORS["border"]};
    border-radius: 8px;
    gridline-color: {COLORS["border"]};
}}

QHeaderView::section {{
    background-color: {COLORS["bg_card"]};
    color: {COLORS["cyan"]};
    border: none;
    border-bottom: 1px solid {COLORS["border"]};
    padding: 6px;
    font-weight: 600;
}}

QProgressBar {{
    background-color: {COLORS["bg_input"]};
    border: 1px solid {COLORS["border"]};
    border-radius: 6px;
    text-align: center;
    height: 14px;
    font-size: 8.5pt;
}}

QProgressBar::chunk {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0091EA, stop:1 #00E5FF);
    border-radius: 5px;
}}

QScrollBar:vertical {{
    background: {COLORS["bg_root"]};
    width: 8px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical {{
    background: {COLORS["border"]};
    border-radius: 4px;
    min-height: 24px;
}}
"""
