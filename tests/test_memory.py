"""Unit tests for BIT SQLite persistent memory."""

from __future__ import annotations

from pathlib import Path

from bit.memory.store import MemoryStore


def test_memory_crud_all_tables(tmp_path: Path) -> None:
    store = MemoryStore(tmp_path / "memory.db")
    try:
        # Preferences
        pref = store.set_preference("theme", "dark", category="ui")
        assert pref.value == "dark"
        assert store.get_preference("theme").value == "dark"
        store.set_preference("theme", "neon-cyan", category="ui")
        assert store.get_preference("theme").value == "neon-cyan"
        assert len(store.list_preferences("ui")) == 1
        assert store.delete_preference("theme") is True
        assert store.get_preference("theme") is None

        # Notes
        note = store.add_note("Shopping List", "Buy coffee beans", tags=["personal", "errands"])
        assert note.id is not None
        updated = store.update_note(note.id, content="Buy espresso beans and oat milk")
        assert updated is not None
        assert "espresso" in updated.content
        assert len(store.list_notes(query="espresso")) == 1
        assert store.delete_note(note.id) is True
        assert store.get_note(note.id) is None

        # App Usage
        u1 = store.record_app_usage("notepad")
        u2 = store.record_app_usage("notepad")
        assert u1.launch_count == 1
        assert u2.launch_count == 2
        assert store.list_frequent_apps()[0].app_name == "notepad"
        assert store.delete_app_usage("notepad") is True

        # Custom Commands
        cmd = store.upsert_custom_command(
            trigger_phrase="morning brief",
            action_description="Open browser to tech news",
            target_tool="browser_open",
            parameters={"url": "https://news.ycombinator.com"},
        )
        assert cmd.id is not None
        found = store.find_custom_command("Morning brief please")
        assert found is not None
        assert found.target_tool == "browser_open"
        assert store.delete_custom_command(cmd.id) is True

        # Tasks
        task = store.record_task(
            user_input="Open notepad",
            intent_summary="open_app(notepad)",
            provider_used="local",
            status="completed",
            result_summary="Opened Notepad",
        )
        assert task.id is not None
        assert len(store.list_tasks()) == 1
        assert store.delete_task(task.id) is True
    finally:
        store.close()


def test_memory_context_snippet(tmp_path: Path) -> None:
    store = MemoryStore(tmp_path / "memory.db")
    try:
        store.set_preference("city", "Seattle")
        store.add_note("Project BIT", "Keep everything modular")
        store.record_app_usage("code")
        snippet = store.build_context_snippet()
        assert "city: Seattle" in snippet
        assert "Project BIT" in snippet
        assert "code (1x)" in snippet
    finally:
        store.close()
