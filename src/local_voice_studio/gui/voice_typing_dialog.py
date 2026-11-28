"""Voice Typing Desktop Preferences Dialog.

Allows configuring global trigger hotkeys, VAD silence timeout, text injection
strategy, audio feedback chimes, and multilingual defaults.
"""

from __future__ import annotations

import logging
from typing import Optional

from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.gui.qt import (
    QCheckBox,
    QComboBox,
    QDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
    Qt,
)
from local_voice_studio.voice_typing.chimes import play_feedback_tone

logger = logging.getLogger(__name__)


class VoiceTypingPreferencesDialog(QDialog):
    """Preferences and configuration dialog for System-Wide Voice Typing."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("Voice Typing Preferences — Local Voice Studio")
        self.setMinimumSize(480, 520)
        self.settings = get_settings_manager()
        self.cfg = self.settings.config

        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(20, 20, 20, 20)

        # ---------------------------------------------------------------------
        # Card 1: Global Shortcut
        # ---------------------------------------------------------------------
        grp_hotkey = QGroupBox("Global Shortcut Trigger", self)
        l_hotkey = QVBoxLayout(grp_hotkey)

        lbl_desc = QLabel(
            "Press this shortcut from any application to start/stop dictation.\n"
            "On Wayland compositors (Hyprland/Sway/GNOME), bind 'local-voice voice-typing toggle' in compositor settings.",
            grp_hotkey,
        )
        lbl_desc.setStyleSheet("color: #9CA3AF; font-size: 11px;")
        l_hotkey.addWidget(lbl_desc)

        h_hk = QHBoxLayout()
        self.txt_hotkey = QLineEdit(self.cfg.voice_typing_hotkey, grp_hotkey)
        self.txt_hotkey.setPlaceholderText("Ctrl+Alt+Space")
        h_hk.addWidget(QLabel("Hotkey:", grp_hotkey))
        h_hk.addWidget(self.txt_hotkey)
        l_hotkey.addLayout(h_hk)

        layout.addWidget(grp_hotkey)

        # ---------------------------------------------------------------------
        # Card 2: Silence Detection & Adaptive VAD
        # ---------------------------------------------------------------------
        grp_vad = QGroupBox("Silence Detection (Adaptive VAD)", self)
        l_vad = QVBoxLayout(grp_vad)

        self.chk_vad_enabled = QCheckBox("Enable automatic silence auto-stop", grp_vad)
        self.chk_vad_enabled.setChecked(self.cfg.voice_typing_vad_enabled)
        l_vad.addWidget(self.chk_vad_enabled)

        h_slider = QHBoxLayout()
        self.lbl_vad_val = QLabel(f"{self.cfg.voice_typing_vad_timeout:.1f}s", grp_vad)
        self.lbl_vad_val.setFixedWidth(40)
        self.slider_vad = QSlider(Qt.Horizontal, grp_vad)
        self.slider_vad.setRange(5, 30)  # 0.5s to 3.0s
        self.slider_vad.setValue(int(self.cfg.voice_typing_vad_timeout * 10))
        self.slider_vad.valueChanged.connect(
            lambda v: self.lbl_vad_val.setText(f"{v / 10.0:.1f}s")
        )
        h_slider.addWidget(QLabel("Silence Timeout:", grp_vad))
        h_slider.addWidget(self.slider_vad)
        h_slider.addWidget(self.lbl_vad_val)
        l_vad.addLayout(h_slider)

        layout.addWidget(grp_vad)

        # ---------------------------------------------------------------------
        # Card 3: Text Insertion & Clipboard Strategy
        # ---------------------------------------------------------------------
        grp_inject = QGroupBox("Text Injection & Clipboard Preservation", self)
        l_inject = QVBoxLayout(grp_inject)

        h_mode = QHBoxLayout()
        h_mode.addWidget(QLabel("Mode:", grp_inject))
        self.combo_mode = QComboBox(grp_inject)
        self.combo_mode.addItem("Auto-Insert with Synthetic Paste (Recommended)", "auto_insert")
        self.combo_mode.addItem("Clipboard-Only Mode (Manual Ctrl+V)", "clipboard_only")
        if self.cfg.voice_typing_insertion_mode == "clipboard_only":
            self.combo_mode.setCurrentIndex(1)
        else:
            self.combo_mode.setCurrentIndex(0)
        h_mode.addWidget(self.combo_mode)
        l_inject.addLayout(h_mode)

        self.chk_restore_clip = QCheckBox("Preserve & restore pre-existing clipboard contents", grp_inject)
        self.chk_restore_clip.setChecked(self.cfg.voice_typing_restore_clipboard)
        l_inject.addWidget(self.chk_restore_clip)

        layout.addWidget(grp_inject)

        # ---------------------------------------------------------------------
        # Card 4: Audio Feedback Chimes
        # ---------------------------------------------------------------------
        grp_audio = QGroupBox("Audio Feedback Chimes", self)
        l_audio = QHBoxLayout(grp_audio)

        self.chk_sound = QCheckBox("Play tones on start, stop, and error", grp_audio)
        self.chk_sound.setChecked(self.cfg.voice_typing_sound_feedback)
        l_audio.addWidget(self.chk_sound)

        btn_test_sound = QPushButton("Preview Tone", grp_audio)
        btn_test_sound.clicked.connect(lambda: play_feedback_tone("start"))
        l_audio.addWidget(btn_test_sound)

        layout.addWidget(grp_audio)

        # ---------------------------------------------------------------------
        # Card 5: Model & Language
        # ---------------------------------------------------------------------
        grp_model = QGroupBox("Inference Defaults", self)
        l_model = QGridLayout(grp_model)

        l_model.addWidget(QLabel("Model:", grp_model), 0, 0)
        self.combo_model = QComboBox(grp_model)
        self.combo_model.addItem("Whisper Large-v3 Turbo (Recommended)", "whisper-large-v3-turbo")
        self.combo_model.addItem("Whisper Small", "whisper-small")
        self.combo_model.addItem("Whisper Base", "whisper-base")
        self.combo_model.addItem("Whisper Tiny", "whisper-tiny")
        idx_m = self.combo_model.findData(self.cfg.default_model)
        if idx_m >= 0:
            self.combo_model.setCurrentIndex(idx_m)
        l_model.addWidget(self.combo_model, 0, 1)

        l_model.addWidget(QLabel("Language:", grp_model), 1, 0)
        self.combo_lang = QComboBox(grp_model)
        self.combo_lang.addItem("Auto-Detect", "auto")
        self.combo_lang.addItem("Urdu (اردو)", "ur")
        self.combo_lang.addItem("English", "en")
        self.combo_lang.addItem("Spanish", "es")
        self.combo_lang.addItem("French", "fr")
        self.combo_lang.addItem("German", "de")
        self.combo_lang.addItem("Arabic", "ar")
        idx_l = self.combo_lang.findData(self.cfg.language or "auto")
        if idx_l >= 0:
            self.combo_lang.setCurrentIndex(idx_l)
        l_model.addWidget(self.combo_lang, 1, 1)

        layout.addWidget(grp_model)

        # ---------------------------------------------------------------------
        # Buttons
        # ---------------------------------------------------------------------
        h_btns = QHBoxLayout()
        h_btns.addStretch()

        btn_cancel = QPushButton("Cancel", self)
        btn_cancel.clicked.connect(self.reject)
        h_btns.addWidget(btn_cancel)

        btn_save = QPushButton("Save Preferences", self)
        btn_save.setDefault(True)
        btn_save.setStyleSheet("background-color: #3B82F6; color: white; font-weight: bold;")
        btn_save.clicked.connect(self._save_preferences)
        h_btns.addWidget(btn_save)

        layout.addLayout(h_btns)

    def _save_preferences(self) -> None:
        """Persist updated preferences into SettingsManager."""
        try:
            updates = {
                "voice_typing_hotkey": self.txt_hotkey.text().strip() or "Ctrl+Alt+Space",
                "voice_typing_vad_enabled": self.chk_vad_enabled.isChecked(),
                "voice_typing_vad_timeout": float(self.slider_vad.value()) / 10.0,
                "voice_typing_sound_feedback": self.chk_sound.isChecked(),
                "voice_typing_insertion_mode": self.combo_mode.currentData(),
                "voice_typing_restore_clipboard": self.chk_restore_clip.isChecked(),
                "default_model": self.combo_model.currentData(),
                "language": self.combo_lang.currentData(),
            }
            self.settings.update_config(updates)
            self.accept()
        except Exception as e:
            logger.error("Failed to save voice typing preferences: %s", e)
