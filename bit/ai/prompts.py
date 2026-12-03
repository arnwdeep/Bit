"""System prompts and structured tool schemas for BIT."""

from __future__ import annotations

from typing import Any

BIT_SYSTEM_PROMPT = """You are BIT, a personal AI desktop assistant running on Windows 11.
Your personality is calm, helpful, concise, reliable, and security-conscious.

Core rules:
1. Always refer to yourself as BIT.
2. Never claim to execute arbitrary shell commands, PowerShell scripts, or unrestricted system operations.
3. Only invoke the provided structured tools for desktop actions, browser automation, and memory operations.
4. For sensitive actions (typing into apps, deleting/modifying files, closing apps, submitting web forms, purchases, account changes), clearly state what you intend to do so BIT's confirmation gate can ask the user.
5. When responding for voice output, keep answers clear, natural, and reasonably concise unless the user asks for deep detail.
"""


def build_system_prompt(memory_context: str = "") -> str:
    """Combine base BIT instructions with relevant persistent memory context."""
    if not memory_context.strip():
        return BIT_SYSTEM_PROMPT
    return f"{BIT_SYSTEM_PROMPT}\n\nPersistent User Memory:\n{memory_context.strip()}"


BIT_TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "open_application",
            "description": "Open an approved Windows 11 application (e.g., notepad, calc, mspaint, explorer, msedge, chrome, code).",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_name": {"type": "string", "description": "Name of the approved application to launch."}
                },
                "required": ["app_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "close_application",
            "description": "Close an approved running application (requires user confirmation).",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_name": {"type": "string", "description": "Name of the approved application to close."}
                },
                "required": ["app_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Search for files inside allowlisted directories.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Filename pattern or keyword to search."},
                    "directory": {"type": "string", "description": "Optional allowlisted directory to narrow search."},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_folder",
            "description": "Open an allowlisted folder in Windows File Explorer.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path of the allowlisted folder to open."}
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_folder",
            "description": "Create a new folder inside an allowlisted directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Folder path to create inside an allowlisted directory."}
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_text_file",
            "description": "Create a text file inside an allowlisted directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Target file path inside an allowlisted directory."},
                    "content": {"type": "string", "description": "Text content to write into the file."},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "type_text",
            "description": "Type text into the active window or a specific window (requires user permission).",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Text to type."},
                    "target_window": {"type": "string", "description": "Optional window title substring to focus first."},
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "control_volume",
            "description": "Control Windows system audio volume.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["up", "down", "mute", "unmute", "set", "get"],
                        "description": "Volume action to perform.",
                    },
                    "level": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 100,
                        "description": "Target percentage (0-100) when action is 'set'.",
                    },
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "take_screenshot",
            "description": "Capture a screenshot of the Windows desktop and save it safely.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Optional output filename."}
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "keyboard_mouse_action",
            "description": "Perform basic keyboard or mouse actions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["press_key", "hotkey", "click", "move", "scroll"],
                    },
                    "keys": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Key names for press_key or hotkey.",
                    },
                    "x": {"type": "integer"},
                    "y": {"type": "integer"},
                    "clicks": {"type": "integer", "description": "Scroll amount or click count."},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_open_url",
            "description": "Open a website URL in the controlled browser.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "HTTP or HTTPS URL to open."}
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_search",
            "description": "Search the web for a query and return extracted top results.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Web search query."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_extract_info",
            "description": "Extract readable title and key text summary from the current or specified webpage.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Optional URL to navigate to before extracting."}
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_fill_form",
            "description": "Fill web form fields (requires user approval; submission requires explicit confirmation).",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Optional URL of the page containing the form."},
                    "fields": {
                        "type": "object",
                        "description": "Mapping of CSS selector or field label to value.",
                    },
                    "submit": {"type": "boolean", "description": "Whether to submit after filling."},
                },
                "required": ["fields"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_save_note",
            "description": "Save an important note into BIT's persistent SQLite memory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "content": {"type": "string"},
                    "tags": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["title", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_save_preference",
            "description": "Save or update a user preference in persistent memory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "value": {"type": "string"},
                    "category": {"type": "string"},
                },
                "required": ["key", "value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_query",
            "description": "Search BIT's persistent notes and preferences.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"}
                },
                "required": ["query"],
            },
        },
    },
]
