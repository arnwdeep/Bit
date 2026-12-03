"""Runtime settings panel for BIT."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from bit.config.settings import AIMode, BitSettings, TTSEngine


class SettingsPanel(QWidget):
    """Allows editing hybrid AI, voice, and security allowlist settings at runtime."""

    settings_applied = Signal()

    def __init__(self, settings: BitSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings

        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(12)

        # AI Settings
        ai_group = QGroupBox("Hybrid AI Brain")
        ai_form = QFormLayout(ai_group)

        self._ai_mode = QComboBox()
        for mode in AIMode:
            self._ai_mode.addItem(mode.value, mode)
        self._ai_mode.setCurrentText(settings.ai_mode.value)
        ai_form.addRow("Routing Mode:", self._ai_mode)

        self._openai_model = QLineEdit(settings.openai_model)
        ai_form.addRow("OpenAI Model:", self._openai_model)

        self._ollama_url = QLineEdit(settings.ollama_base_url)
        ai_form.addRow("Ollama URL:", self._ollama_url)

        self._ollama_model = QLineEdit(settings.ollama_model)
        ai_form.addRow("Ollama Model:", self._ollama_model)
        layout.addWidget(ai_group)

        # Voice Settings
        voice_group = QGroupBox("Voice & Wake Word")
        voice_form = QFormLayout(voice_group)

        self._wake_phrase = QLineEdit(settings.wake_phrase)
        voice_form.addRow("Wake Phrase:", self._wake_phrase)

        self._tts_engine = QComboBox()
        for engine in TTSEngine:
            self._tts_engine.addItem(engine.value, engine)
        self._tts_engine.setCurrentText(settings.tts_engine.value)
        voice_form.addRow("TTS Engine:", self._tts_engine)

        self._silence_threshold = QDoubleSpinBox()
        self._silence_threshold.setRange(0.001, 0.5)
        self._silence_threshold.setSingleStep(0.005)
        self._silence_threshold.setDecimals(3)
        self._silence_threshold.setValue(settings.silence_threshold)
        voice_form.addRow("Mic Silence Threshold:", self._silence_threshold)
        layout.addWidget(voice_group)

        # Security Settings
        sec_group = QGroupBox("Security & Allowlists")
        sec_form = QFormLayout(sec_group)

        self._allowed_apps = QLineEdit(";".join(settings.allowed_apps))
        sec_form.addRow("Allowed Apps (;):", self._allowed_apps)

        self._allowed_dirs = QLineEdit(";".join(str(p) for p in settings.allowed_directories))
        sec_form.addRow("Allowed Dirs (;):", self._allowed_dirs)

        self._confirm_typing = QCheckBox("Require confirmation before typing into apps")
        self._confirm_typing.setChecked(settings.confirm_typing)
        sec_form.addRow(self._confirm_typing)

        self._confirm_browser = QCheckBox("Require confirmation before filling/submitting web forms")
        self._confirm_browser.setChecked(settings.confirm_browser_submit)
        sec_form.addRow(self._confirm_browser)

        self._confirm_delete = QCheckBox("Require confirmation before deleting or overwriting files")
        self._confirm_delete.setChecked(settings.confirm_file_delete)
        sec_form.addRow(self._confirm_delete)
        layout.addWidget(sec_group)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        apply_btn = QPushButton("Apply Settings")
        apply_btn.setObjectName("PrimaryButton")
        apply_btn.clicked.connect(self._apply)
        btn_row.addWidget(apply_btn)
        layout.addLayout(btn_row)
        layout.addStretch()

        scroll.setWidget(container)
        outer.addWidget(scroll)

    def _apply(self) -> None:
        self._settings.ai_mode = self._ai_mode.currentData()
        self._settings.openai_model = self._openai_model.text().strip() or "gpt-4o-mini"
        self._settings.ollama_base_url = self._ollama_url.text().strip() or "http://localhost:11434"
        self._settings.ollama_model = self._ollama_model.text().strip() or "llama3.2"
        self._settings.wake_phrase = self._wake_phrase.text().strip() or "Hey BIT"
        self._settings.tts_engine = self._tts_engine.currentData()
        self._settings.silence_threshold = float(self._silence_threshold.value())

        apps = [a.strip().lower() for a in self._allowed_apps.text().split(";") if a.strip()]
        if apps:
            self._settings.set_allowed_apps(apps)

        dirs = [d.strip() for d in self._allowed_dirs.text().split(";") if d.strip()]
        if dirs:
            self._settings.set_allowed_directories(dirs)

        self._settings.confirm_typing = self._confirm_typing.isChecked()
        self._settings.confirm_browser_submit = self._confirm_browser.isChecked()
        self._settings.confirm_file_delete = self._confirm_delete.isChecked()

        self.settings_applied.emit()
        QMessageBox.information(self, "BIT Settings", "Settings updated for current session.")
