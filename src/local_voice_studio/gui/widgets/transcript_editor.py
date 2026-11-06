"""Interactive Transcript Editor widget with timestamp toggling, Urdu RTL layout, and search."""

from __future__ import annotations

import re
from typing import Optional

from local_voice_studio.core.exporter import format_timestamp
from local_voice_studio.gui.qt import (
    QApplication,
    QCheckBox,
    QFont,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    Signal,
)
from local_voice_studio.models.base import TranscriptionResult


class TranscriptEditorWidget(QWidget):
    """Interactive transcript viewer & editor with search, RTL typography, and timecode syncing."""

    seek_requested = Signal(float)  # Emits target timestamp in seconds for audio playback seek

    def __init__(self, parent=None):
        super().__init__(parent)

        self._result: Optional[TranscriptionResult] = None
        self._show_timestamps: bool = True
        self._is_urdu_mode: bool = False

        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Toolbar: Search, Timestamps Toggle, Urdu Mode Toggle, Copy
        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)

        # Search bar
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search in transcript (Ctrl+F)...")
        self.search_input.textChanged.connect(self._on_search_text_changed)
        toolbar.addWidget(self.search_input, stretch=2)

        # Timestamps toggle checkbox
        self.ts_checkbox = QCheckBox("Timestamps")
        self.ts_checkbox.setChecked(True)
        self.ts_checkbox.stateChanged.connect(self._on_toggle_timestamps)
        toolbar.addWidget(self.ts_checkbox)

        # RTL / Urdu mode toggle
        self.rtl_checkbox = QCheckBox("RTL (اردو)")
        self.rtl_checkbox.setChecked(False)
        self.rtl_checkbox.stateChanged.connect(self._on_toggle_rtl)
        toolbar.addWidget(self.rtl_checkbox)

        # Copy button
        self.copy_btn = QPushButton("Copy")
        self.copy_btn.setToolTip("Copy transcript to clipboard")
        self.copy_btn.clicked.connect(self._on_copy_to_clipboard)
        toolbar.addWidget(self.copy_btn)

        layout.addLayout(toolbar)

        # Main Text Editor
        self.text_editor = QTextEdit()
        self.text_editor.setProperty("class", "transcript-editor")
        self.text_editor.setPlaceholderText("Transcript will appear here once audio is processed...")
        self.text_editor.selectionChanged.connect(self._on_cursor_selection_changed)
        layout.addWidget(self.text_editor)

        # Word count & segment count footer
        self.footer_label = QLabel("Words: 0 | Segments: 0")
        self.footer_label.setProperty("class", "subtext")
        layout.addWidget(self.footer_label)

    def set_transcription_result(self, result: TranscriptionResult):
        """Populate editor with structured transcription result."""
        self._result = result

        # Auto-detect Urdu language
        is_urdu = result.language == "ur" or bool(re.search(r"[\u0600-\u06FF]", result.text))
        self.rtl_checkbox.setChecked(is_urdu)
        self._apply_text_render()

    def get_current_text(self) -> str:
        """Return the current editable text."""
        return self.text_editor.toPlainText()

    def clear(self):
        """Clear the editor content."""
        self._result = None
        self.text_editor.clear()
        self.footer_label.setText("Words: 0 | Segments: 0")

    def _on_toggle_timestamps(self, state):
        self._show_timestamps = self.ts_checkbox.isChecked()
        self._apply_text_render()

    def _on_toggle_rtl(self, state):
        self._is_urdu_mode = self.rtl_checkbox.isChecked()
        if self._is_urdu_mode:
            self.text_editor.setLayoutDirection(self.text_editor.layoutDirection().RightToLeft)
            font = QFont("Noto Nastaliq Urdu", 14)
            self.text_editor.setFont(font)
        else:
            self.text_editor.setLayoutDirection(self.text_editor.layoutDirection().LeftToRight)
            font = QFont("-apple-system", 11)
            self.text_editor.setFont(font)

    def _apply_text_render(self):
        if not self._result:
            return

        if self._show_timestamps and self._result.segments:
            lines = []
            for seg in self._result.segments:
                tc = f"[{format_timestamp(seg.start, '.')} --> {format_timestamp(seg.end, '.')}]"
                lines.append(f"{tc} {seg.text.strip()}")
            content = "\n\n".join(lines)
        else:
            content = self._result.text.strip()

        self.text_editor.setPlainText(content)

        word_count = len(self._result.text.split())
        seg_count = len(self._result.segments)
        self.footer_label.setText(
            f"Words: {word_count} | Segments: {seg_count} | Language: {self._result.language.upper()} "
            f"| Duration: {self._result.duration:.2f}s | RTF: {self._result.real_time_factor:.2f}"
        )

    def _on_copy_to_clipboard(self):
        text = self.get_current_text()
        if text:
            clipboard = QApplication.clipboard()
            clipboard.setText(text)
            self.copy_btn.setText("Copied!")
            from local_voice_studio.gui.qt import QTimer
            QTimer.singleShot(1500, lambda: self.copy_btn.setText("Copy"))

    def _on_search_text_changed(self, search_term: str):
        """Highlight search occurrences within editor."""
        # Simple find integration
        if not search_term:
            return
        self.text_editor.find(search_term)

    def _on_cursor_selection_changed(self):
        """Check if user clicked a timestamp tag [HH:MM:SS.mmm --> HH:MM:SS.mmm] to seek."""
        cursor = self.text_editor.textCursor()
        block_text = cursor.block().text()
        match = re.search(r"\[(\d{2}):(\d{2}):(\d{2})\.(\d{3})", block_text)
        if match:
            h, m, s, ms = map(int, match.groups())
            total_sec = h * 3600 + m * 60 + s + ms / 1000.0
            self.seek_requested.emit(total_sec)
