"""Application entry point for BIT."""

from __future__ import annotations

import argparse
import sys

from PySide6.QtWidgets import QApplication

from bit.config.settings import get_settings
from bit.core.assistant import BitAssistant
from bit.gui.main_window import BitMainWindow


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="BIT — Personal Windows 11 AI Desktop Assistant")
    parser.add_argument("--no-voice", action="store_true", help="Disable microphone and speech output on startup")
    parser.add_argument("--debug", action="store_true", help="Enable DEBUG log level")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    settings = get_settings()
    if args.no_voice:
        settings.voice_enabled = False
    if args.debug:
        settings.log_level = "DEBUG"

    app = QApplication(sys.argv)
    app.setApplicationName("BIT")
    app.setOrganizationName("BIT Assistant")

    assistant = BitAssistant(settings)
    window = BitMainWindow(assistant, auto_start=True)
    window.show()

    exit_code = app.exec()
    assistant.shutdown()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
