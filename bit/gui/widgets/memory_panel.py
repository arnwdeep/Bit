"""Persistent memory inspector, editor, and deletion panel."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from bit.memory.store import MemoryStore


class MemoryPanel(QWidget):
    """Allows the user to inspect, add, edit, and delete BIT SQLite memories."""

    def __init__(self, memory: MemoryStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._memory = memory

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        top_bar = QHBoxLayout()
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Filter notes...")
        self._search_input.textChanged.connect(self.refresh_all)
        top_bar.addWidget(self._search_input, 1)

        refresh_btn = QPushButton("Refresh Memory")
        refresh_btn.clicked.connect(self.refresh_all)
        top_bar.addWidget(refresh_btn)
        layout.addLayout(top_bar)

        self._tabs = QTabWidget()
        layout.addWidget(self._tabs, 1)

        self._setup_notes_tab()
        self._setup_prefs_tab()
        self._setup_commands_tab()
        self._setup_history_tab()

        self.refresh_all()

    def _setup_notes_tab(self) -> None:
        tab = QWidget()
        v = QVBoxLayout(tab)
        self._notes_table = QTableWidget(0, 4)
        self._notes_table.setHorizontalHeaderLabels(["ID", "Title", "Content", "Tags"])
        self._notes_table.horizontalHeader().setStretchLastSection(True)
        v.addWidget(self._notes_table, 1)

        btns = QHBoxLayout()
        add_btn = QPushButton("Add Note")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self._add_note)
        edit_btn = QPushButton("Edit Selected")
        edit_btn.clicked.connect(self._edit_note)
        del_btn = QPushButton("Delete Selected")
        del_btn.clicked.connect(self._delete_note)
        btns.addWidget(add_btn)
        btns.addWidget(edit_btn)
        btns.addWidget(del_btn)
        btns.addStretch()
        v.addLayout(btns)
        self._tabs.addTab(tab, "Notes")

    def _setup_prefs_tab(self) -> None:
        tab = QWidget()
        v = QVBoxLayout(tab)
        self._prefs_table = QTableWidget(0, 3)
        self._prefs_table.setHorizontalHeaderLabels(["Key", "Value", "Category"])
        self._prefs_table.horizontalHeader().setStretchLastSection(True)
        v.addWidget(self._prefs_table, 1)

        btns = QHBoxLayout()
        add_btn = QPushButton("Set Preference")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self._add_pref)
        del_btn = QPushButton("Delete Selected")
        del_btn.clicked.connect(self._delete_pref)
        btns.addWidget(add_btn)
        btns.addWidget(del_btn)
        btns.addStretch()
        v.addLayout(btns)
        self._tabs.addTab(tab, "Preferences")

    def _setup_commands_tab(self) -> None:
        tab = QWidget()
        v = QVBoxLayout(tab)
        self._cmds_table = QTableWidget(0, 4)
        self._cmds_table.setHorizontalHeaderLabels(["ID", "Trigger Phrase", "Action Description", "Tool"])
        self._cmds_table.horizontalHeader().setStretchLastSection(True)
        v.addWidget(self._cmds_table, 1)

        btns = QHBoxLayout()
        add_btn = QPushButton("Add Custom Command")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self._add_custom_command)
        del_btn = QPushButton("Delete Selected")
        del_btn.clicked.connect(self._delete_custom_command)
        btns.addWidget(add_btn)
        btns.addWidget(del_btn)
        btns.addStretch()
        v.addLayout(btns)
        self._tabs.addTab(tab, "Custom Commands")

    def _setup_history_tab(self) -> None:
        tab = QWidget()
        v = QVBoxLayout(tab)
        self._apps_table = QTableWidget(0, 3)
        self._apps_table.setHorizontalHeaderLabels(["App", "Launches", "Last Used"])
        self._apps_table.horizontalHeader().setStretchLastSection(True)
        self._apps_table.setMaximumHeight(160)
        v.addWidget(self._apps_table)

        self._tasks_table = QTableWidget(0, 4)
        self._tasks_table.setHorizontalHeaderLabels(["ID", "Input", "Provider", "Status"])
        self._tasks_table.horizontalHeader().setStretchLastSection(True)
        v.addWidget(self._tasks_table, 1)

        btns = QHBoxLayout()
        clear_btn = QPushButton("Clear Task History")
        clear_btn.clicked.connect(self._clear_tasks)
        btns.addWidget(clear_btn)
        btns.addStretch()
        v.addLayout(btns)
        self._tabs.addTab(tab, "Apps & Tasks")

    def refresh_all(self) -> None:
        query = self._search_input.text().strip()
        notes = self._memory.list_notes(query=query)
        self._notes_table.setRowCount(len(notes))
        for r, n in enumerate(notes):
            self._notes_table.setItem(r, 0, QTableWidgetItem(str(n.id or "")))
            self._notes_table.setItem(r, 1, QTableWidgetItem(n.title))
            self._notes_table.setItem(r, 2, QTableWidgetItem(n.content))
            self._notes_table.setItem(r, 3, QTableWidgetItem(", ".join(n.tags)))

        prefs = self._memory.list_preferences()
        self._prefs_table.setRowCount(len(prefs))
        for r, p in enumerate(prefs):
            self._prefs_table.setItem(r, 0, QTableWidgetItem(p.key))
            self._prefs_table.setItem(r, 1, QTableWidgetItem(p.value))
            self._prefs_table.setItem(r, 2, QTableWidgetItem(p.category))

        cmds = self._memory.list_custom_commands()
        self._cmds_table.setRowCount(len(cmds))
        for r, c in enumerate(cmds):
            self._cmds_table.setItem(r, 0, QTableWidgetItem(str(c.id or "")))
            self._cmds_table.setItem(r, 1, QTableWidgetItem(c.trigger_phrase))
            self._cmds_table.setItem(r, 2, QTableWidgetItem(c.action_description))
            self._cmds_table.setItem(r, 3, QTableWidgetItem(c.target_tool))

        apps = self._memory.list_frequent_apps()
        self._apps_table.setRowCount(len(apps))
        for r, a in enumerate(apps):
            self._apps_table.setItem(r, 0, QTableWidgetItem(a.app_name))
            self._apps_table.setItem(r, 1, QTableWidgetItem(str(a.launch_count)))
            self._apps_table.setItem(r, 2, QTableWidgetItem(a.last_used_at[:19]))

        tasks = self._memory.list_tasks()
        self._tasks_table.setRowCount(len(tasks))
        for r, t in enumerate(tasks):
            self._tasks_table.setItem(r, 0, QTableWidgetItem(str(t.id or "")))
            self._tasks_table.setItem(r, 1, QTableWidgetItem(t.user_input))
            self._tasks_table.setItem(r, 2, QTableWidgetItem(t.provider_used))
            self._tasks_table.setItem(r, 3, QTableWidgetItem(t.status))

    def _add_note(self) -> None:
        title, ok = QInputDialog.getText(self, "New Note", "Title:")
        if not ok or not title.strip():
            return
        content, ok2 = QInputDialog.getMultiLineText(self, "New Note", "Content:")
        if not ok2:
            return
        self._memory.add_note(title=title, content=content)
        self.refresh_all()

    def _edit_note(self) -> None:
        row = self._notes_table.currentRow()
        if row < 0:
            return
        note_id = int(self._notes_table.item(row, 0).text())
        old_title = self._notes_table.item(row, 1).text()
        old_content = self._notes_table.item(row, 2).text()
        title, ok = QInputDialog.getText(self, "Edit Note", "Title:", text=old_title)
        if not ok:
            return
        content, ok2 = QInputDialog.getMultiLineText(self, "Edit Note", "Content:", text=old_content)
        if not ok2:
            return
        self._memory.update_note(note_id, title=title, content=content)
        self.refresh_all()

    def _delete_note(self) -> None:
        row = self._notes_table.currentRow()
        if row < 0:
            return
        note_id = int(self._notes_table.item(row, 0).text())
        self._memory.delete_note(note_id)
        self.refresh_all()

    def _add_pref(self) -> None:
        key, ok = QInputDialog.getText(self, "Set Preference", "Preference Key:")
        if not ok or not key.strip():
            return
        val, ok2 = QInputDialog.getText(self, "Set Preference", "Value:")
        if not ok2:
            return
        self._memory.set_preference(key=key, value=val)
        self.refresh_all()

    def _delete_pref(self) -> None:
        row = self._prefs_table.currentRow()
        if row < 0:
            return
        key = self._prefs_table.item(row, 0).text()
        self._memory.delete_preference(key)
        self.refresh_all()

    def _add_custom_command(self) -> None:
        phrase, ok = QInputDialog.getText(self, "Custom Command", "Trigger Phrase:")
        if not ok or not phrase.strip():
            return
        desc, ok2 = QInputDialog.getText(self, "Custom Command", "Action Description:")
        if not ok2:
            return
        self._memory.upsert_custom_command(trigger_phrase=phrase, action_description=desc)
        self.refresh_all()

    def _delete_custom_command(self) -> None:
        row = self._cmds_table.currentRow()
        if row < 0:
            return
        cmd_id = int(self._cmds_table.item(row, 0).text())
        self._memory.delete_custom_command(cmd_id)
        self.refresh_all()

    def _clear_tasks(self) -> None:
        if QMessageBox.question(self, "Clear History", "Delete all recorded task history?") == QMessageBox.StandardButton.Yes:
            self._memory.clear_tasks()
            self.refresh_all()
