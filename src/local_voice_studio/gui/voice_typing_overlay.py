"""Non-Focus Stealing Floating HUD Pill Overlay for System-Wide Voice Typing.

Implements all 5 lifecycle visual states (Listening, Transcribing, Inserted,
Copied to Clipboard, Error) with 5-bar VU metering, Nastaliq typography support,
and strict focus immunity.
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from local_voice_studio.core.recorder import AudioLevelInfo
from local_voice_studio.gui.qt import (
    QApplication,
    QColor,
    QHBoxLayout,
    QLabel,
    QPainter,
    QPen,
    QPoint,
    QTimer,
    QWidget,
    Qt,
)
from local_voice_studio.voice_typing.service import (
    VoiceTypingService,
    VoiceTypingState,
    get_voice_typing_service,
)

logger = logging.getLogger(__name__)


class MiniVuMeter(QWidget):
    """5-bar dynamic RMS audio visualizer for the floating pill."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedSize(36, 18)
        self._level: float = 0.0  # 0.0 to 1.0

    def set_level(self, level: float) -> None:
        self._level = max(0.0, min(1.0, level))
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        bar_count = 5
        bar_gap = 2
        bar_width = int((w - (bar_count - 1) * bar_gap) / bar_count)

        for i in range(bar_count):
            threshold = (i + 1) / bar_count
            bar_h = int(h * (0.3 + 0.7 * min(1.0, self._level / threshold))) if self._level >= (i / bar_count) else int(h * 0.25)
            x = i * (bar_width + bar_gap)
            y = h - bar_h

            if i >= 4:
                color = QColor("#EF4444")  # Peak red
            elif i >= 3:
                color = QColor("#F59E0B")  # Warning amber
            else:
                color = QColor("#3B82F6")  # Active blue

            painter.setBrush(color)
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(x, y, bar_width, bar_h, 1, 1)


class VoiceTypingOverlay(QWidget):
    """Stadium-shaped floating HUD overlay with zero focus stealing."""

    def __init__(
        self,
        service: Optional[VoiceTypingService] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.service = service or get_voice_typing_service()

        # ---------------------------------------------------------------------
        # CRITICAL WINDOW FLAGS & ATTRIBUTES: Zero Focus Stealing Guarantees
        # ---------------------------------------------------------------------
        self.setWindowFlags(
            Qt.WindowStaysOnTopHint
            | Qt.FramelessWindowHint
            | Qt.WindowDoesNotAcceptFocus
            | Qt.Tool
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_X11DoNotAcceptFocus, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self._base_width = 280
        self._base_height = 44
        self.setFixedSize(self._base_width, self._base_height)

        # Elapsed timer
        self._start_time: float = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._on_timer_tick)

        # Auto-hide timer for completed states
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide_overlay)

        # Spinner animation angle
        self._spinner_angle: int = 0
        self._spinner_timer = QTimer(self)
        self._spinner_timer.setInterval(50)
        self._spinner_timer.timeout.connect(self._on_spinner_tick)

        # Pulse timer for recording dot
        self._pulse_alpha: int = 255
        self._pulse_dir: int = -10
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(40)
        self._pulse_timer.timeout.connect(self._on_pulse_tick)

        self._init_ui()

        # Connect service callbacks
        self.service.add_state_listener(self.on_state_changed)
        self.service.add_level_listener(self.on_audio_level)

    def _init_ui(self) -> None:
        self.root_layout = QHBoxLayout(self)
        self.root_layout.setContentsMargins(14, 6, 14, 6)
        self.root_layout.setSpacing(10)

        # Indicator Icon / Dot
        self.lbl_icon = QLabel(self)
        self.lbl_icon.setFixedSize(14, 14)
        self.lbl_icon.setStyleSheet("background-color: #EF4444; border-radius: 7px;")

        # VU Meter
        self.vu_meter = MiniVuMeter(self)

        # Primary Status & Monospace Timer Label
        self.lbl_primary = QLabel("00:00.0", self)
        self.lbl_primary.setStyleSheet(
            "color: #F3F4F6; font-family: monospace; font-size: 13px; font-weight: bold;"
        )

        # Secondary Badge (Model / Status / Latency)
        self.lbl_badge = QLabel("Turbo (Beam 1)", self)
        self.lbl_badge.setStyleSheet(
            "color: #9CA3AF; font-size: 11px; background: rgba(255, 255, 255, 0.08); "
            "padding: 2px 6px; border-radius: 4px;"
        )

        self.root_layout.addWidget(self.lbl_icon)
        self.root_layout.addWidget(self.vu_meter)
        self.root_layout.addWidget(self.lbl_primary)
        self.root_layout.addStretch()
        self.root_layout.addWidget(self.lbl_badge)

    def paintEvent(self, event) -> None:
        """Paint obsidian glass background with rounded pill borders."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        rect = self.rect()
        # Translucent Obsidian Glass
        bg_color = QColor(24, 27, 32, 230)
        border_color = QColor(255, 255, 255, 30)

        # State-specific accent borders
        st = self.service.state
        if st == VoiceTypingState.LISTENING:
            border_color = QColor(239, 68, 68, 80)
        elif st == VoiceTypingState.TRANSCRIBING:
            border_color = QColor(59, 130, 246, 80)
        elif st == VoiceTypingState.INSERTED:
            border_color = QColor(16, 185, 129, 100)
        elif st == VoiceTypingState.COPIED_TO_CLIPBOARD:
            border_color = QColor(6, 182, 212, 100)
        elif st == VoiceTypingState.ERROR:
            border_color = QColor(244, 63, 94, 120)

        radius = int(self.height() / 2)
        painter.setBrush(bg_color)
        painter.setPen(QPen(border_color, 1.2))
        painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), radius, radius)

    def show_in_bottom_center(self) -> None:
        """Position the pill 64px above the bottom edge of the active display screen."""
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = geo.x() + int((geo.width() - self.width()) / 2)
            y = geo.y() + geo.height() - self.height() - 64
            self.move(QPoint(x, y))

        self.show()

    def hide_overlay(self) -> None:
        self._timer.stop()
        self._spinner_timer.stop()
        self._pulse_timer.stop()
        self.hide()

    def on_state_changed(self, state: VoiceTypingState, message: Optional[str] = None) -> None:
        """Handle state transitions and update visuals on the Qt thread."""
        QTimer.singleShot(0, lambda: self._apply_state(state, message))

    def _apply_state(self, state: VoiceTypingState, message: Optional[str] = None) -> None:
        is_urdu = self.service.language == "ur"
        target_h = 52 if is_urdu else 44
        if self.height() != target_h:
            self.setFixedHeight(target_h)

        if state == VoiceTypingState.LISTENING:
            self.show_in_bottom_center()
            self._start_time = time.time()
            self._timer.start()
            self._pulse_timer.start()
            self._spinner_timer.stop()
            self._hide_timer.stop()

            self.vu_meter.show()
            self.lbl_icon.show()
            self.lbl_icon.setStyleSheet(
                f"background-color: rgba(239, 68, 68, {self._pulse_alpha}); border-radius: 7px;"
            )
            self.lbl_primary.setText("00:00.0")
            model_badge = "Turbo (Beam 1)" if "turbo" in self.service.model_key.lower() else "Whisper"
            if self.service.language:
                model_badge += f" [{self.service.language.upper()}]"
            self.lbl_badge.setText(model_badge)
            self.lbl_badge.setStyleSheet(
                "color: #9CA3AF; font-size: 11px; background: rgba(255, 255, 255, 0.08); "
                "padding: 2px 6px; border-radius: 4px;"
            )

        elif state == VoiceTypingState.TRANSCRIBING:
            self.show_in_bottom_center()
            self._timer.stop()
            self._pulse_timer.stop()
            self._spinner_timer.start()
            self._hide_timer.stop()

            self.vu_meter.hide()
            self.lbl_icon.show()
            self.lbl_icon.setStyleSheet("background-color: #3B82F6; border-radius: 7px;")
            self.lbl_primary.setText("Transcribing...")
            self.lbl_badge.setText("Fast CPU")
            self.lbl_badge.setStyleSheet(
                "color: #60A5FA; font-size: 11px; background: rgba(59, 130, 246, 0.15); "
                "padding: 2px 6px; border-radius: 4px;"
            )

        elif state == VoiceTypingState.INSERTED:
            self._timer.stop()
            self._spinner_timer.stop()
            self._pulse_timer.stop()

            self.vu_meter.hide()
            self.lbl_icon.show()
            self.lbl_icon.setStyleSheet("background-color: #10B981; border-radius: 7px;")
            self.lbl_primary.setText(message or "✓ Inserted")
            self.lbl_badge.setText("Success")
            self.lbl_badge.setStyleSheet(
                "color: #34D399; font-size: 11px; background: rgba(16, 185, 129, 0.15); "
                "padding: 2px 6px; border-radius: 4px;"
            )
            # Hold for 500ms then auto-hide
            self._hide_timer.start(500)

        elif state == VoiceTypingState.COPIED_TO_CLIPBOARD:
            self._timer.stop()
            self._spinner_timer.stop()
            self._pulse_timer.stop()

            self.vu_meter.hide()
            self.lbl_icon.show()
            self.lbl_icon.setStyleSheet("background-color: #06B6D4; border-radius: 7px;")
            self.lbl_primary.setText("📋 Copied to Clipboard")
            self.lbl_badge.setText("Ctrl+V")
            self.lbl_badge.setStyleSheet(
                "color: #22D3EE; font-size: 11px; background: rgba(6, 182, 212, 0.15); "
                "padding: 2px 6px; border-radius: 4px;"
            )
            # Hold for 700ms then auto-hide
            self._hide_timer.start(700)

        elif state == VoiceTypingState.ERROR:
            self._timer.stop()
            self._spinner_timer.stop()
            self._pulse_timer.stop()

            self.vu_meter.hide()
            self.lbl_icon.show()
            self.lbl_icon.setStyleSheet("background-color: #F43F5E; border-radius: 7px;")
            self.lbl_primary.setText(message or "Error")
            self.lbl_badge.setText("Failed")
            self.lbl_badge.setStyleSheet(
                "color: #FB7185; font-size: 11px; background: rgba(244, 63, 94, 0.15); "
                "padding: 2px 6px; border-radius: 4px;"
            )
            # Hold for 1200ms then auto-hide
            self._hide_timer.start(1200)

        elif state == VoiceTypingState.IDLE:
            self.hide_overlay()

        self.update()

    def on_audio_level(self, info: AudioLevelInfo) -> None:
        if self.service.state == VoiceTypingState.LISTENING:
            QTimer.singleShot(0, lambda: self.vu_meter.set_level(info.normalized))

    def _on_timer_tick(self) -> None:
        if self.service.state == VoiceTypingState.LISTENING:
            elapsed = time.time() - self._start_time
            mins = int(elapsed // 60)
            secs = int(elapsed % 60)
            tenths = int((elapsed * 10) % 10)
            self.lbl_primary.setText(f"{mins:02d}:{secs:02d}.{tenths}")

    def _on_pulse_tick(self) -> None:
        self._pulse_alpha += self._pulse_dir
        if self._pulse_alpha <= 120:
            self._pulse_alpha = 120
            self._pulse_dir = 10
        elif self._pulse_alpha >= 255:
            self._pulse_alpha = 255
            self._pulse_dir = -10
        self.lbl_icon.setStyleSheet(
            f"background-color: rgba(239, 68, 68, {self._pulse_alpha}); border-radius: 7px;"
        )

    def _on_spinner_tick(self) -> None:
        self._spinner_angle = (self._spinner_angle + 30) % 360
        self.update()
