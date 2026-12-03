"""Safe Windows 11 desktop automation tools for BIT."""

from __future__ import annotations

import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil

from bit.config.settings import BitSettings
from bit.memory.store import MemoryStore
from bit.security.emergency import EmergencyStopController
from bit.security.policy import ActionRisk, ConfirmationRequest, SecurityError, SecurityPolicy
from bit.utils.logging_setup import get_logger

logger = get_logger("tools.desktop")

# Well-known Windows installation paths for allowlisted apps when not on PATH.
WINDOWS_KNOWN_APP_PATHS: dict[str, list[str]] = {
    "msedge": [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ],
    "chrome": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ],
    "firefox": [
        r"C:\Program Files\Mozilla Firefox\firefox.exe",
        r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
    ],
    "code": [
        str(Path.home() / "AppData" / "Local" / "Programs" / "Microsoft VS Code" / "Code.exe"),
        r"C:\Program Files\Microsoft VS Code\Code.exe",
    ],
    "spotify": [
        str(Path.home() / "AppData" / "Roaming" / "Spotify" / "Spotify.exe"),
    ],
    "vlc": [
        r"C:\Program Files\VideoLAN\VLC\vlc.exe",
        r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe",
    ],
}

FRIENDLY_FOLDERS: dict[str, Path] = {
    "desktop": Path.home() / "Desktop",
    "documents": Path.home() / "Documents",
    "downloads": Path.home() / "Downloads",
}


class DesktopController:
    """Executes allowlisted Windows 11 desktop actions with security & abort checks."""

    def __init__(
        self,
        settings: BitSettings,
        security: SecurityPolicy,
        memory: MemoryStore,
        emergency_stop: EmergencyStopController,
    ) -> None:
        self._settings = settings
        self._security = security
        self._memory = memory
        self._emergency = emergency_stop

    def _resolve_executable(self, canonical_key: str, exe_name: str) -> str:
        found = shutil.which(exe_name)
        if found:
            return found
        for candidate in WINDOWS_KNOWN_APP_PATHS.get(canonical_key, []):
            if Path(candidate).exists():
                return candidate
        return exe_name

    def open_application(self, app_name: str) -> dict[str, Any]:
        """Launch an allowlisted Windows application without shell execution."""
        self._emergency.check()
        canonical, meta = self._security.resolve_allowed_app(app_name)
        exe_target = self._resolve_executable(canonical, meta["exe"])

        try:
            proc = subprocess.Popen([exe_target], shell=False)
        except OSError as exc:
            raise RuntimeError(f"Could not launch '{canonical}' ({exe_target}): {exc}") from exc

        usage = self._memory.record_app_usage(canonical)
        logger.info("Opened approved application '%s' (pid=%s)", canonical, proc.pid)
        return {
            "app": canonical,
            "executable": exe_target,
            "pid": proc.pid,
            "launch_count": usage.launch_count,
        }

    def close_application(self, app_name: str) -> dict[str, Any]:
        """Close an allowlisted running application after user confirmation."""
        self._emergency.check()
        canonical, meta = self._security.resolve_allowed_app(app_name)
        target_names = {n.lower() for n in meta.get("process_names", [meta["exe"]])}

        req = ConfirmationRequest(
            action_name="close_app",
            summary=f"Close running application '{canonical}'?",
            details=f"Matching processes: {', '.join(sorted(target_names))}",
            risk=ActionRisk.MEDIUM,
            parameters={"app_name": canonical},
        )
        if not self._security.request_confirmation(req):
            return {"closed": 0, "cancelled": True, "app": canonical}

        terminated = 0
        for proc in psutil.process_iter(["pid", "name"]):
            self._emergency.check()
            pname = (proc.info.get("name") or "").lower()
            if pname in target_names:
                try:
                    proc.terminate()
                    terminated += 1
                except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
                    logger.warning("Could not terminate %s (pid=%s): %s", pname, proc.info.get("pid"), exc)

        logger.info("Closed %d process(es) for '%s'", terminated, canonical)
        return {"closed": terminated, "cancelled": False, "app": canonical}

    def search_files(
        self,
        query: str,
        directory: str | None = None,
        limit: int = 25,
    ) -> dict[str, Any]:
        """Search for files matching query inside allowlisted directories."""
        self._emergency.check()
        clean_query = query.strip().lower()
        if not clean_query:
            raise ValueError("Search query cannot be empty.")

        if directory:
            roots = [self._resolve_folder_input(directory)]
        else:
            roots = [d for d in self._settings.allowed_directories if d.exists()]

        matches: list[str] = []
        for root in roots:
            if not root.exists() or not root.is_dir():
                continue
            for dirpath, _dirnames, filenames in os.walk(root):
                self._emergency.check()
                for fname in filenames:
                    if clean_query in fname.lower():
                        candidate = Path(dirpath) / fname
                        try:
                            validated = self._security.validate_path(candidate)
                            matches.append(str(validated))
                        except SecurityError:
                            continue
                        if len(matches) >= limit:
                            return {"query": query, "matches": matches, "truncated": True}

        return {"query": query, "matches": matches, "truncated": False}

    def _resolve_folder_input(self, raw: str) -> Path:
        key = raw.strip().lower()
        if key == "workspace":
            target = Path.cwd() / "workspace"
        elif key in FRIENDLY_FOLDERS:
            target = FRIENDLY_FOLDERS[key]
        else:
            target = Path(raw)
        return self._security.validate_path(target)

    def open_folder(self, path: str) -> dict[str, Any]:
        """Open an allowlisted folder in Windows Explorer."""
        self._emergency.check()
        folder = self._resolve_folder_input(path)
        if not folder.exists() or not folder.is_dir():
            raise FileNotFoundError(f"Folder does not exist: {folder}")
        subprocess.Popen(["explorer.exe", str(folder)], shell=False)
        logger.info("Opened folder in Explorer: %s", folder)
        return {"folder": str(folder)}

    def create_folder(self, path: str) -> dict[str, Any]:
        """Create a folder inside an allowlisted directory."""
        self._emergency.check()
        folder = self._security.validate_path(path)
        folder.mkdir(parents=True, exist_ok=True)
        logger.info("Created folder: %s", folder)
        return {"folder": str(folder), "created": True}

    def create_text_file(self, path: str, content: str) -> dict[str, Any]:
        """Create a text file inside an allowlisted directory (confirming overwrites)."""
        self._emergency.check()
        target = self._security.validate_path(path)
        if target.exists():
            req = ConfirmationRequest(
                action_name="overwrite_file",
                summary=f"Overwrite existing file '{target.name}'?",
                details=f"Target path: {target}",
                risk=ActionRisk.HIGH,
                parameters={"path": str(target)},
            )
            if not self._security.request_confirmation(req):
                return {"path": str(target), "written": False, "cancelled": True}

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        logger.info("Wrote text file (%d chars): %s", len(content), target)
        return {"path": str(target), "written": True, "bytes": len(content.encode("utf-8"))}

    def type_text(self, text: str, target_window: str | None = None) -> dict[str, Any]:
        """Type text into the active or specified window after user approval."""
        self._emergency.check()
        if self._security.requires_confirmation("type_text", {"text": text, "target_window": target_window}):
            preview = text[:80] + ("..." if len(text) > 80 else "")
            req = ConfirmationRequest(
                action_name="type_text",
                summary="Allow BIT to type text into application?",
                details=f"Target window: {target_window or 'Active window'}\nText: {preview}",
                risk=ActionRisk.MEDIUM,
                parameters={"target_window": target_window or "", "length": len(text)},
            )
            if not self._security.request_confirmation(req):
                return {"typed": False, "cancelled": True}

        if target_window:
            self._focus_window(target_window)

        import pyautogui

        pyautogui.FAILSAFE = True
        # Type in small chunks so emergency stop can interrupt long text quickly
        chunk_size = 25
        for idx in range(0, len(text), chunk_size):
            self._emergency.check()
            pyautogui.write(text[idx : idx + chunk_size], interval=0.01)

        logger.info("Typed %d characters into window (%s)", len(text), target_window or "active")
        return {"typed": True, "characters": len(text)}

    @staticmethod
    def _focus_window(title_substring: str) -> None:
        try:
            from pywinauto import Desktop

            desktop = Desktop(backend="uia")
            for win in desktop.windows():
                title = win.window_text() or ""
                if title_substring.lower() in title.lower():
                    win.set_focus()
                    return
        except Exception as exc:
            logger.warning("Could not focus window '%s': %s", title_substring, exc)

    def control_volume(self, action: str, level: int | None = None) -> dict[str, Any]:
        """Control Windows 11 system master volume via CoreAudio (pycaw) or key fallback."""
        self._emergency.check()
        act = action.strip().lower()
        if act not in {"up", "down", "mute", "unmute", "set", "get"}:
            raise ValueError(f"Unsupported volume action: {action}")

        try:
            return self._control_volume_pycaw(act, level)
        except Exception as exc:
            logger.warning("CoreAudio pycaw volume control unavailable (%s); using media key fallback.", exc)
            return self._control_volume_keys(act, level)

    @staticmethod
    def _control_volume_pycaw(action: str, level: int | None) -> dict[str, Any]:
        import comtypes
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        comtypes.CoInitialize()
        try:
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = interface.QueryInterface(IAudioEndpointVolume)

            if action == "get":
                pct = round(volume.GetMasterVolumeLevelScalar() * 100)
                muted = bool(volume.GetMute())
                return {"action": action, "level": pct, "muted": muted}
            if action == "mute":
                volume.SetMute(1, None)
            elif action == "unmute":
                volume.SetMute(0, None)
            elif action == "set":
                target = max(0, min(100, int(level if level is not None else 50)))
                volume.SetMasterVolumeLevelScalar(target / 100.0, None)
            elif action == "up":
                current = volume.GetMasterVolumeLevelScalar()
                volume.SetMasterVolumeLevelScalar(min(1.0, current + 0.1), None)
            elif action == "down":
                current = volume.GetMasterVolumeLevelScalar()
                volume.SetMasterVolumeLevelScalar(max(0.0, current - 0.1), None)

            pct = round(volume.GetMasterVolumeLevelScalar() * 100)
            muted = bool(volume.GetMute())
            logger.info("System volume updated (%s): %d%% muted=%s", action, pct, muted)
            return {"action": action, "level": pct, "muted": muted}
        finally:
            comtypes.CoUninitialize()

    @staticmethod
    def _control_volume_keys(action: str, level: int | None) -> dict[str, Any]:
        import pyautogui

        if action == "mute":
            pyautogui.press("volumemute")
        elif action == "unmute":
            pyautogui.press("volumemute")
        elif action == "up":
            for _ in range(3):
                pyautogui.press("volumeup")
        elif action == "down":
            for _ in range(3):
                pyautogui.press("volumedown")
        elif action == "set":
            # Approximate fallback only when COM endpoint is unavailable
            return {"action": action, "level": level, "fallback": True, "note": "Exact level requires CoreAudio endpoint."}
        return {"action": action, "fallback": True}

    def take_screenshot(self, filename: str | None = None) -> dict[str, Any]:
        """Capture a desktop screenshot into BIT's configured screenshot directory."""
        self._emergency.check()
        self._settings.screenshot_dir.mkdir(parents=True, exist_ok=True)
        if filename:
            safe_name = Path(filename).name
            if not safe_name.lower().endswith(".png"):
                safe_name = f"{safe_name}.png"
        else:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_name = f"bit_screenshot_{stamp}.png"

        output_path = (self._settings.screenshot_dir / safe_name).resolve()

        import pyautogui

        img = pyautogui.screenshot()
        img.save(output_path)
        logger.info("Saved screenshot: %s", output_path)
        return {"path": str(output_path), "width": img.width, "height": img.height}

    def keyboard_mouse_action(
        self,
        action: str,
        keys: list[str] | None = None,
        x: int | None = None,
        y: int | None = None,
        clicks: int = 1,
    ) -> dict[str, Any]:
        """Perform bounded keyboard or mouse input actions."""
        self._emergency.check()
        act = action.strip().lower()

        if act == "hotkey":
            req = ConfirmationRequest(
                action_name="hotkey",
                summary=f"Send keyboard shortcut {' + '.join(keys or [])}?",
                risk=ActionRisk.MEDIUM,
                parameters={"keys": keys or []},
            )
            if not self._security.request_confirmation(req):
                return {"executed": False, "cancelled": True}

        import pyautogui

        pyautogui.FAILSAFE = True

        if act == "press_key":
            if not keys:
                raise ValueError("No key specified for press_key.")
            pyautogui.press(keys[0])
            return {"executed": True, "action": act, "key": keys[0]}

        if act == "hotkey":
            if not keys:
                raise ValueError("No keys specified for hotkey.")
            pyautogui.hotkey(*keys)
            return {"executed": True, "action": act, "keys": keys}

        if act == "click":
            pyautogui.click(x=x, y=y, clicks=max(1, min(3, clicks)))
            return {"executed": True, "action": act, "x": x, "y": y}

        if act == "move":
            if x is None or y is None:
                raise ValueError("Both x and y coordinates are required for move.")
            pyautogui.moveTo(x, y, duration=0.2)
            return {"executed": True, "action": act, "x": x, "y": y}

        if act == "scroll":
            pyautogui.scroll(clicks)
            return {"executed": True, "action": act, "clicks": clicks}

        raise ValueError(f"Unsupported keyboard/mouse action: {action}")
