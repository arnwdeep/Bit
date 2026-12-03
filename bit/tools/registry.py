"""Structured tool registry and dispatcher for BIT."""

from __future__ import annotations

from typing import Any, Callable

from pydantic import BaseModel, Field

from bit.memory.store import MemoryStore
from bit.security.emergency import EmergencyStopController, EmergencyStoppedError
from bit.security.policy import SecurityError
from bit.tools.browser import BrowserController
from bit.tools.desktop import DesktopController
from bit.utils.logging_setup import get_logger

logger = get_logger("tools.registry")


class ToolResult(BaseModel):
    """Structured result returned by any BIT tool invocation."""

    success: bool
    tool_name: str
    message: str
    data: dict[str, Any] = Field(default_factory=dict)


class ToolRegistry:
    """Dispatches structured AI/command tool requests safely without shell execution."""

    def __init__(
        self,
        desktop: DesktopController,
        browser: BrowserController,
        memory: MemoryStore,
        emergency_stop: EmergencyStopController,
    ) -> None:
        self._desktop = desktop
        self._browser = browser
        self._memory = memory
        self._emergency = emergency_stop

        self._handlers: dict[str, Callable[[dict[str, Any]], ToolResult]] = {
            "open_application": self._open_application,
            "close_application": self._close_application,
            "search_files": self._search_files,
            "open_folder": self._open_folder,
            "create_folder": self._create_folder,
            "create_text_file": self._create_text_file,
            "type_text": self._type_text,
            "control_volume": self._control_volume,
            "take_screenshot": self._take_screenshot,
            "keyboard_mouse_action": self._keyboard_mouse_action,
            "browser_open_url": self._browser_open_url,
            "browser_search": self._browser_search,
            "browser_extract_info": self._browser_extract_info,
            "browser_fill_form": self._browser_fill_form,
            "memory_save_note": self._memory_save_note,
            "memory_save_preference": self._memory_save_preference,
            "memory_query": self._memory_query,
        }

    @property
    def available_tools(self) -> list[str]:
        return sorted(self._handlers.keys())

    def execute(self, tool_name: str, arguments: dict[str, Any] | None = None) -> ToolResult:
        """Validate and run a registered tool safely."""
        args = arguments or {}
        try:
            self._emergency.check()
            handler = self._handlers.get(tool_name)
            if not handler:
                logger.warning("Rejected unknown or forbidden tool '%s'", tool_name)
                return ToolResult(
                    success=False,
                    tool_name=tool_name,
                    message=f"Tool '{tool_name}' is not permitted or does not exist.",
                )
            return handler(args)
        except EmergencyStoppedError as exc:
            return ToolResult(success=False, tool_name=tool_name, message=f"Stopped: {exc}")
        except SecurityError as exc:
            return ToolResult(success=False, tool_name=tool_name, message=f"Security policy blocked action: {exc}")
        except Exception as exc:
            logger.exception("Tool '%s' failed: %s", tool_name, exc)
            return ToolResult(success=False, tool_name=tool_name, message=f"Action failed: {exc}")

    def _open_application(self, args: dict[str, Any]) -> ToolResult:
        res = self._desktop.open_application(str(args.get("app_name", "")))
        return ToolResult(success=True, tool_name="open_application", message=f"Opened {res['app']}.", data=res)

    def _close_application(self, args: dict[str, Any]) -> ToolResult:
        res = self._desktop.close_application(str(args.get("app_name", "")))
        if res.get("cancelled"):
            return ToolResult(success=False, tool_name="close_application", message="Close application cancelled by user.", data=res)
        return ToolResult(
            success=True,
            tool_name="close_application",
            message=f"Closed {res['closed']} process(es) for {res['app']}.",
            data=res,
        )

    def _search_files(self, args: dict[str, Any]) -> ToolResult:
        res = self._desktop.search_files(
            query=str(args.get("query", "")),
            directory=args.get("directory"),
        )
        count = len(res["matches"])
        return ToolResult(
            success=True,
            tool_name="search_files",
            message=f"Found {count} matching file(s).",
            data=res,
        )

    def _open_folder(self, args: dict[str, Any]) -> ToolResult:
        res = self._desktop.open_folder(str(args.get("path", "")))
        return ToolResult(success=True, tool_name="open_folder", message=f"Opened folder {res['folder']}.", data=res)

    def _create_folder(self, args: dict[str, Any]) -> ToolResult:
        res = self._desktop.create_folder(str(args.get("path", "")))
        return ToolResult(success=True, tool_name="create_folder", message=f"Created folder {res['folder']}.", data=res)

    def _create_text_file(self, args: dict[str, Any]) -> ToolResult:
        res = self._desktop.create_text_file(
            path=str(args.get("path", "")),
            content=str(args.get("content", "")),
        )
        if res.get("cancelled"):
            return ToolResult(success=False, tool_name="create_text_file", message="File overwrite cancelled by user.", data=res)
        return ToolResult(success=True, tool_name="create_text_file", message=f"Saved file {res['path']}.", data=res)

    def _type_text(self, args: dict[str, Any]) -> ToolResult:
        res = self._desktop.type_text(
            text=str(args.get("text", "")),
            target_window=args.get("target_window"),
        )
        if res.get("cancelled"):
            return ToolResult(success=False, tool_name="type_text", message="Typing cancelled by user.", data=res)
        return ToolResult(success=True, tool_name="type_text", message=f"Typed {res['characters']} characters.", data=res)

    def _control_volume(self, args: dict[str, Any]) -> ToolResult:
        res = self._desktop.control_volume(
            action=str(args.get("action", "get")),
            level=args.get("level"),
        )
        lvl = res.get("level")
        msg = f"Volume {res['action']}" + (f" ({lvl}%)" if lvl is not None else "") + "."
        return ToolResult(success=True, tool_name="control_volume", message=msg, data=res)

    def _take_screenshot(self, args: dict[str, Any]) -> ToolResult:
        res = self._desktop.take_screenshot(filename=args.get("filename"))
        return ToolResult(success=True, tool_name="take_screenshot", message=f"Screenshot saved to {res['path']}.", data=res)

    def _keyboard_mouse_action(self, args: dict[str, Any]) -> ToolResult:
        res = self._desktop.keyboard_mouse_action(
            action=str(args.get("action", "")),
            keys=args.get("keys"),
            x=args.get("x"),
            y=args.get("y"),
            clicks=int(args.get("clicks", 1)),
        )
        if res.get("cancelled"):
            return ToolResult(success=False, tool_name="keyboard_mouse_action", message="Input action cancelled by user.", data=res)
        return ToolResult(success=True, tool_name="keyboard_mouse_action", message=f"Executed {res['action']}.", data=res)

    def _browser_open_url(self, args: dict[str, Any]) -> ToolResult:
        res = self._browser.open_url(str(args.get("url", "")))
        return ToolResult(success=True, tool_name="browser_open_url", message=f"Opened {res['title'] or res['url']}.", data=res)

    def _browser_search(self, args: dict[str, Any]) -> ToolResult:
        res = self._browser.search(str(args.get("query", "")))
        return ToolResult(
            success=True,
            tool_name="browser_search",
            message=f"Found {len(res['results'])} web results for '{res['query']}'.",
            data=res,
        )

    def _browser_extract_info(self, args: dict[str, Any]) -> ToolResult:
        res = self._browser.extract_info(url=args.get("url"))
        return ToolResult(
            success=True,
            tool_name="browser_extract_info",
            message=f"Extracted content from {res['title'] or res['url']}.",
            data=res,
        )

    def _browser_fill_form(self, args: dict[str, Any]) -> ToolResult:
        res = self._browser.fill_form(
            fields=dict(args.get("fields", {})),
            submit=bool(args.get("submit", False)),
            url=args.get("url"),
        )
        if res.get("cancelled"):
            return ToolResult(success=False, tool_name="browser_fill_form", message="Form action cancelled by user.", data=res)
        return ToolResult(
            success=True,
            tool_name="browser_fill_form",
            message=f"Filled {res['filled']} form field(s) (submitted={res['submitted']}).",
            data=res,
        )

    def _memory_save_note(self, args: dict[str, Any]) -> ToolResult:
        note = self._memory.add_note(
            title=str(args.get("title", "Note")),
            content=str(args.get("content", "")),
            tags=list(args.get("tags", []) or []),
        )
        return ToolResult(
            success=True,
            tool_name="memory_save_note",
            message=f"Saved note '{note.title}'.",
            data=note.model_dump(),
        )

    def _memory_save_preference(self, args: dict[str, Any]) -> ToolResult:
        pref = self._memory.set_preference(
            key=str(args.get("key", "")),
            value=str(args.get("value", "")),
            category=str(args.get("category", "general")),
        )
        return ToolResult(
            success=True,
            tool_name="memory_save_preference",
            message=f"Saved preference '{pref.key}'.",
            data=pref.model_dump(),
        )

    def _memory_query(self, args: dict[str, Any]) -> ToolResult:
        query = str(args.get("query", "")).strip()
        notes = [n.model_dump() for n in self._memory.list_notes(query=query, limit=10)]
        prefs = [
            p.model_dump()
            for p in self._memory.list_preferences()
            if query.lower() in p.key.lower() or query.lower() in p.value.lower()
        ]
        return ToolResult(
            success=True,
            tool_name="memory_query",
            message=f"Found {len(notes)} note(s) and {len(prefs)} preference(s).",
            data={"notes": notes, "preferences": prefs},
        )
