"""SQLite persistent memory store for BIT."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bit.memory.models import (
    AppUsageRecord,
    CustomCommand,
    MemoryNote,
    MemoryPreference,
    TaskRecord,
)
from bit.utils.logging_setup import get_logger

logger = get_logger("memory.store")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class MemoryStore:
    """Thread-safe SQLite repository for preferences, notes, tasks, apps, and custom commands."""

    def __init__(self, db_path: Path | str = Path("data/bit_memory.db")) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'general',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_input TEXT NOT NULL,
                    intent_summary TEXT NOT NULL,
                    provider_used TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result_summary TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_usage (
                    app_name TEXT PRIMARY KEY,
                    launch_count INTEGER NOT NULL DEFAULT 1,
                    last_used_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS custom_commands (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trigger_phrase TEXT NOT NULL UNIQUE,
                    action_description TEXT NOT NULL,
                    target_tool TEXT NOT NULL DEFAULT '',
                    parameters_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                """
            )
            self._conn.commit()

    def close(self) -> None:
        """Close the SQLite connection."""
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------------
    # Preferences
    # ------------------------------------------------------------------
    def set_preference(self, key: str, value: str, category: str = "general") -> MemoryPreference:
        now = _now_iso()
        pref = MemoryPreference(key=key.strip(), value=value, category=category.strip() or "general", updated_at=now)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO preferences (key, value, category, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    category = excluded.category,
                    updated_at = excluded.updated_at
                """,
                (pref.key, pref.value, pref.category, pref.updated_at),
            )
            self._conn.commit()
        return pref

    def get_preference(self, key: str) -> MemoryPreference | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM preferences WHERE key = ?", (key.strip(),)).fetchone()
        if not row:
            return None
        return MemoryPreference(
            key=row["key"],
            value=row["value"],
            category=row["category"],
            updated_at=row["updated_at"],
        )

    def list_preferences(self, category: str | None = None) -> list[MemoryPreference]:
        with self._lock:
            if category:
                rows = self._conn.execute(
                    "SELECT * FROM preferences WHERE category = ? ORDER BY key ASC", (category,)
                ).fetchall()
            else:
                rows = self._conn.execute("SELECT * FROM preferences ORDER BY key ASC").fetchall()
        return [
            MemoryPreference(
                key=r["key"],
                value=r["value"],
                category=r["category"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def delete_preference(self, key: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM preferences WHERE key = ?", (key.strip(),))
            self._conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Notes
    # ------------------------------------------------------------------
    def add_note(self, title: str, content: str, tags: list[str] | None = None) -> MemoryNote:
        now = _now_iso()
        clean_tags = [t.strip() for t in (tags or []) if t.strip()]
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO notes (title, content, tags_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (title.strip(), content.strip(), json.dumps(clean_tags), now, now),
            )
            self._conn.commit()
            note_id = cur.lastrowid
        return MemoryNote(
            id=note_id,
            title=title.strip(),
            content=content.strip(),
            tags=clean_tags,
            created_at=now,
            updated_at=now,
        )

    def update_note(
        self,
        note_id: int,
        title: str | None = None,
        content: str | None = None,
        tags: list[str] | None = None,
    ) -> MemoryNote | None:
        existing = self.get_note(note_id)
        if not existing:
            return None
        new_title = title.strip() if title is not None else existing.title
        new_content = content.strip() if content is not None else existing.content
        new_tags = [t.strip() for t in tags if t.strip()] if tags is not None else existing.tags
        now = _now_iso()
        with self._lock:
            self._conn.execute(
                """
                UPDATE notes SET title = ?, content = ?, tags_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_title, new_content, json.dumps(new_tags), now, note_id),
            )
            self._conn.commit()
        return MemoryNote(
            id=note_id,
            title=new_title,
            content=new_content,
            tags=new_tags,
            created_at=existing.created_at,
            updated_at=now,
        )

    def get_note(self, note_id: int) -> MemoryNote | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
        if not row:
            return None
        return self._row_to_note(row)

    def list_notes(self, query: str = "", limit: int = 100) -> list[MemoryNote]:
        with self._lock:
            if query.strip():
                like = f"%{query.strip()}%"
                rows = self._conn.execute(
                    """
                    SELECT * FROM notes
                    WHERE title LIKE ? OR content LIKE ? OR tags_json LIKE ?
                    ORDER BY updated_at DESC LIMIT ?
                    """,
                    (like, like, like, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM notes ORDER BY updated_at DESC LIMIT ?", (limit,)
                ).fetchall()
        return [self._row_to_note(r) for r in rows]

    def delete_note(self, note_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
            self._conn.commit()
            return cur.rowcount > 0

    @staticmethod
    def _row_to_note(row: sqlite3.Row) -> MemoryNote:
        try:
            tags = json.loads(row["tags_json"])
        except json.JSONDecodeError:
            tags = []
        return MemoryNote(
            id=row["id"],
            title=row["title"],
            content=row["content"],
            tags=tags if isinstance(tags, list) else [],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    # ------------------------------------------------------------------
    # Tasks History
    # ------------------------------------------------------------------
    def record_task(
        self,
        user_input: str,
        intent_summary: str,
        provider_used: str = "local",
        status: str = "completed",
        result_summary: str = "",
    ) -> TaskRecord:
        now = _now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO tasks (user_input, intent_summary, provider_used, status, result_summary, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_input, intent_summary, provider_used, status, result_summary, now),
            )
            self._conn.commit()
            task_id = cur.lastrowid
        return TaskRecord(
            id=task_id,
            user_input=user_input,
            intent_summary=intent_summary,
            provider_used=provider_used,
            status=status,
            result_summary=result_summary,
            created_at=now,
        )

    def list_tasks(self, limit: int = 50) -> list[TaskRecord]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM tasks ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            TaskRecord(
                id=r["id"],
                user_input=r["user_input"],
                intent_summary=r["intent_summary"],
                provider_used=r["provider_used"],
                status=r["status"],
                result_summary=r["result_summary"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def delete_task(self, task_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def clear_tasks(self) -> int:
        with self._lock:
            cur = self._conn.execute("DELETE FROM tasks")
            self._conn.commit()
            return cur.rowcount

    # ------------------------------------------------------------------
    # Frequently Used Applications
    # ------------------------------------------------------------------
    def record_app_usage(self, app_name: str) -> AppUsageRecord:
        clean = app_name.strip().lower()
        now = _now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO app_usage (app_name, launch_count, last_used_at)
                VALUES (?, 1, ?)
                ON CONFLICT(app_name) DO UPDATE SET
                    launch_count = app_usage.launch_count + 1,
                    last_used_at = excluded.last_used_at
                """,
                (clean, now),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM app_usage WHERE app_name = ?", (clean,)).fetchone()
        return AppUsageRecord(
            app_name=row["app_name"],
            launch_count=row["launch_count"],
            last_used_at=row["last_used_at"],
        )

    def list_frequent_apps(self, limit: int = 20) -> list[AppUsageRecord]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM app_usage ORDER BY launch_count DESC, last_used_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            AppUsageRecord(
                app_name=r["app_name"],
                launch_count=r["launch_count"],
                last_used_at=r["last_used_at"],
            )
            for r in rows
        ]

    def delete_app_usage(self, app_name: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM app_usage WHERE app_name = ?", (app_name.strip().lower(),))
            self._conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Custom Commands
    # ------------------------------------------------------------------
    def upsert_custom_command(
        self,
        trigger_phrase: str,
        action_description: str,
        target_tool: str = "",
        parameters: dict[str, Any] | None = None,
    ) -> CustomCommand:
        phrase = trigger_phrase.strip().lower()
        now = _now_iso()
        params = parameters or {}
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO custom_commands (trigger_phrase, action_description, target_tool, parameters_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(trigger_phrase) DO UPDATE SET
                    action_description = excluded.action_description,
                    target_tool = excluded.target_tool,
                    parameters_json = excluded.parameters_json
                """,
                (phrase, action_description.strip(), target_tool.strip(), json.dumps(params), now),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM custom_commands WHERE trigger_phrase = ?", (phrase,)
            ).fetchone()
        return self._row_to_command(row)

    def find_custom_command(self, user_text: str) -> CustomCommand | None:
        normalized = user_text.strip().lower()
        for cmd in self.list_custom_commands():
            if cmd.trigger_phrase == normalized or normalized.startswith(cmd.trigger_phrase):
                return cmd
        return None

    def list_custom_commands(self) -> list[CustomCommand]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM custom_commands ORDER BY trigger_phrase ASC"
            ).fetchall()
        return [self._row_to_command(r) for r in rows]

    def delete_custom_command(self, command_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM custom_commands WHERE id = ?", (command_id,))
            self._conn.commit()
            return cur.rowcount > 0

    @staticmethod
    def _row_to_command(row: sqlite3.Row) -> CustomCommand:
        try:
            params = json.loads(row["parameters_json"])
        except json.JSONDecodeError:
            params = {}
        return CustomCommand(
            id=row["id"],
            trigger_phrase=row["trigger_phrase"],
            action_description=row["action_description"],
            target_tool=row["target_tool"],
            parameters=params if isinstance(params, dict) else {},
            created_at=row["created_at"],
        )

    # ------------------------------------------------------------------
    # Context Builder for AI Brain
    # ------------------------------------------------------------------
    def build_context_snippet(self, max_notes: int = 5, max_tasks: int = 5) -> str:
        """Summarize relevant persistent memory for injection into AI system context."""
        sections: list[str] = []

        prefs = self.list_preferences()
        if prefs:
            pref_lines = [f"- {p.key}: {p.value}" for p in prefs[:15]]
            sections.append("User Preferences:\n" + "\n".join(pref_lines))

        notes = self.list_notes(limit=max_notes)
        if notes:
            note_lines = [f"- [{n.id}] {n.title}: {n.content[:140]}" for n in notes]
            sections.append("Recent Notes:\n" + "\n".join(note_lines))

        apps = self.list_frequent_apps(limit=5)
        if apps:
            app_lines = [f"- {a.app_name} ({a.launch_count}x)" for a in apps]
            sections.append("Frequently Used Apps:\n" + "\n".join(app_lines))

        commands = self.list_custom_commands()
        if commands:
            cmd_lines = [f"- '{c.trigger_phrase}' -> {c.action_description}" for c in commands[:10]]
            sections.append("Custom Commands:\n" + "\n".join(cmd_lines))

        tasks = self.list_tasks(limit=max_tasks)
        if tasks:
            task_lines = [f"- {t.intent_summary} ({t.status})" for t in tasks]
            sections.append("Recent Tasks:\n" + "\n".join(task_lines))

        return "\n\n".join(sections)
