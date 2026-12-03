"""Unit tests for BIT desktop, browser, and tool registry."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from bit.config.settings import BitSettings
from bit.memory.store import MemoryStore
from bit.security.emergency import EmergencyStopController
from bit.security.policy import SecurityPolicy
from bit.tools.browser import BrowserController
from bit.tools.desktop import DesktopController
from bit.tools.registry import ToolRegistry


def _build_stack(tmp_path: Path, approve: bool = True):
    allowed = tmp_path / "allowed"
    allowed.mkdir(parents=True, exist_ok=True)
    settings = BitSettings(
        _env_file=None,
        BIT_ALLOWED_DIRECTORIES=str(allowed),
        BIT_ALLOWED_APPS="notepad;calc;msedge",
        BIT_DB_PATH=tmp_path / "bit.db",
        BIT_SCREENSHOT_DIR=tmp_path / "screenshots",
    )
    emergency = EmergencyStopController()
    security = SecurityPolicy(settings, confirmation_handler=lambda req: approve)
    memory = MemoryStore(settings.db_path)
    desktop = DesktopController(settings, security, memory, emergency)
    browser = BrowserController(settings, security, emergency)
    registry = ToolRegistry(desktop, browser, memory, emergency)
    return settings, security, memory, desktop, browser, registry, emergency


def test_desktop_folder_file_search_and_security(tmp_path: Path) -> None:
    _, _, memory, _, browser, registry, _ = _build_stack(tmp_path, approve=False)
    try:
        folder = tmp_path / "allowed" / "projects"
        res_folder = registry.execute("create_folder", {"path": str(folder)})
        assert res_folder.success
        assert folder.is_dir()

        file_path = folder / "readme.txt"
        res_file = registry.execute("create_text_file", {"path": str(file_path), "content": "Hello BIT"})
        assert res_file.success
        assert file_path.read_text(encoding="utf-8") == "Hello BIT"

        # Overwrite requires confirmation (approve=False here)
        res_overwrite = registry.execute("create_text_file", {"path": str(file_path), "content": "New"})
        assert not res_overwrite.success
        assert file_path.read_text(encoding="utf-8") == "Hello BIT"

        # Search finds the file
        res_search = registry.execute("search_files", {"query": "readme"})
        assert res_search.success
        assert str(file_path.resolve()) in res_search.data["matches"]

        # Outside allowed directory is blocked
        outside = tmp_path / "outside.txt"
        res_blocked = registry.execute("create_text_file", {"path": str(outside), "content": "x"})
        assert not res_blocked.success
        assert "Security policy blocked" in res_blocked.message
    finally:
        browser.close()
        memory.close()


def test_desktop_open_app_records_usage_and_blocks_shell(tmp_path: Path) -> None:
    _, _, memory, _, browser, registry, _ = _build_stack(tmp_path, approve=True)
    try:
        with patch("bit.tools.desktop.subprocess.Popen") as popen_mock:
            popen_mock.return_value = SimpleNamespace(pid=4321)
            res = registry.execute("open_application", {"app_name": "Notepad"})
            assert res.success
            assert res.data["pid"] == 4321
            assert popen_mock.call_args.kwargs.get("shell") is False

        apps = memory.list_frequent_apps()
        assert len(apps) == 1
        assert apps[0].app_name == "notepad"

        # Unapproved / shell tool rejected
        res_bad = registry.execute("run_shell", {"command": "whoami"})
        assert not res_bad.success
    finally:
        browser.close()
        memory.close()


def test_type_text_requires_confirmation_and_screenshot_saves(tmp_path: Path) -> None:
    _, security, memory, _, browser, registry, _ = _build_stack(tmp_path, approve=False)
    try:
        res_denied = registry.execute("type_text", {"text": "Hello"})
        assert not res_denied.success
        assert "cancelled" in res_denied.message.lower()

        security.set_confirmation_handler(lambda req: True)
        with patch("pyautogui.write") as write_mock:
            res_ok = registry.execute("type_text", {"text": "Hello BIT"})
            assert res_ok.success
            write_mock.assert_called()

        fake_img = MagicMock(width=1920, height=1080)
        with patch("pyautogui.screenshot", return_value=fake_img):
            res_shot = registry.execute("take_screenshot", {"filename": "check.png"})
            assert res_shot.success
            fake_img.save.assert_called_once()
    finally:
        browser.close()
        memory.close()


def test_browser_fill_form_requires_approval_and_blocks_bad_url(tmp_path: Path) -> None:
    _, _, memory, _, browser, registry, _ = _build_stack(tmp_path, approve=False)
    try:
        bad_url = registry.execute("browser_open_url", {"url": "file:///C:/Windows/win.ini"})
        assert not bad_url.success
        assert "Security policy blocked" in bad_url.message

        form_denied = registry.execute(
            "browser_fill_form",
            {"url": "https://example.com", "fields": {"#name": "BIT"}, "submit": True},
        )
        assert not form_denied.success
        assert "cancelled" in form_denied.message.lower()
    finally:
        browser.close()
        memory.close()


def test_memory_tools_via_registry(tmp_path: Path) -> None:
    _, _, memory, _, browser, registry, _ = _build_stack(tmp_path, approve=True)
    try:
        r1 = registry.execute("memory_save_note", {"title": "Meeting", "content": "Review BIT architecture"})
        assert r1.success
        r2 = registry.execute("memory_save_preference", {"key": "voice", "value": "calm"})
        assert r2.success
        r3 = registry.execute("memory_query", {"query": "BIT"})
        assert r3.success
        assert len(r3.data["notes"]) == 1
    finally:
        browser.close()
        memory.close()
