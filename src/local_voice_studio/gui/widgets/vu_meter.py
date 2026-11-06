"""Custom 60 FPS Audio VU Meter widget with instantaneous peak hold and decay ballistics."""

from __future__ import annotations

from local_voice_studio.gui.qt import (
    QColor,
    QFont,
    QPainter,
    QPen,
    QRect,
    QSize,
    QTimer,
    QWidget,
)


class AudioVUMeter(QWidget):
    """High-resolution audio peak and RMS level visualizer.

    Color Zones:
    - -60 to -12 dBFS: Emerald Green (#10B981) - Nominal speech
    - -12 to -3 dBFS: Amber Gold (#F59E0B) - Hot / dynamic speech
    - -3 to 0 dBFS: Coral Red (#EF4444) - Clipping danger zone
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(QSize(200, 36))
        self.setMaximumHeight(48)

        self._rms_level: float = 0.0      # 0.0 to 1.0
        self._target_level: float = 0.0   # 0.0 to 1.0
        self._peak_level: float = 0.0     # 0.0 to 1.0
        self._peak_decay: float = 0.008   # Peak hold drop speed per tick
        self._dbfs: float = -100.0

        # Animation timer (60 FPS ~ 16ms)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._on_animation_tick)
        self._timer.start(16)

    def set_level(self, normalized_level: float, dbfs: float, peak_level: float = 0.0):
        """Update live audio metrics from recorder callback."""
        self._target_level = max(0.0, min(1.0, normalized_level))
        self._dbfs = dbfs

        current_peak = max(self._target_level, peak_level)
        if current_peak > self._peak_level:
            self._peak_level = min(1.0, current_peak)

    def reset(self):
        """Reset meters to silence."""
        self._rms_level = 0.0
        self._target_level = 0.0
        self._peak_level = 0.0
        self._dbfs = -100.0
        self.update()

    def _on_animation_tick(self):
        """Smooth meter ballistics: fast attack, smooth exponential decay."""
        # Fast attack (0.35 factor), smooth decay (0.15 factor)
        if self._target_level > self._rms_level:
            self._rms_level += (self._target_level - self._rms_level) * 0.45
        else:
            self._rms_level += (self._target_level - self._rms_level) * 0.18

        # Decay peak hold
        if self._peak_level > 0.0:
            self._peak_level = max(0.0, self._peak_level - self._peak_decay)

        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        width = self.width()
        height = self.height()

        # Background track
        track_rect = QRect(0, 0, width, height)
        painter.fillRect(track_rect, QColor("#12141A"))

        # Outer border
        pen = QPen(QColor("#262A33"))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawRect(0, 0, width - 1, height - 1)

        # Usable meter area
        meter_x = 4
        meter_y = 4
        meter_w = width - 8
        meter_h = height - 8

        # Total discrete LED segments (e.g. 36 segments)
        num_segments = 36
        gap = 2
        seg_w = max(2, (meter_w - (num_segments - 1) * gap) // num_segments)

        active_segments = int(round(self._rms_level * num_segments))
        peak_segment = int(round(self._peak_level * num_segments))

        for i in range(num_segments):
            x = meter_x + i * (seg_w + gap)
            rect = QRect(x, meter_y, seg_w, meter_h)

            ratio = (i + 1) / num_segments

            # Determine segment color zone
            if ratio < 0.70:
                # Green zone (-60 to -12 dBFS)
                active_color = QColor("#10B981")
                dim_color = QColor("#0A281E")
            elif ratio < 0.90:
                # Amber zone (-12 to -3 dBFS)
                active_color = QColor("#F59E0B")
                dim_color = QColor("#2F200A")
            else:
                # Red clipping zone (-3 to 0 dBFS)
                active_color = QColor("#EF4444")
                dim_color = QColor("#361111")

            if i < active_segments:
                painter.fillRect(rect, active_color)
            elif i == peak_segment and peak_segment > 0:
                # Peak hold needle
                painter.fillRect(rect, QColor("#FFFFFF"))
            else:
                painter.fillRect(rect, dim_color)

        # Numerical readout overlay on the right
        painter.setPen(QColor("#9CA3AF"))
        font = QFont("JetBrains Mono", 9)
        font.setBold(True)
        painter.setFont(font)

        db_text = f"{self._dbfs:4.1f} dB" if self._dbfs > -90.0 else "-inf dB"
        painter.drawText(width - 70, height - 10, db_text)
