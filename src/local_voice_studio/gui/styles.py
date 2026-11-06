"""Dark studio visual styling, color palette, and Urdu typography for Local Voice Studio."""

DARK_THEME_QSS = """
/* =========================================================================
   Local Voice Studio - Studio Dark Theme (WCAG AA Compliant)
   ========================================================================= */

QMainWindow, QDialog {
    background-color: #0F1115;
    color: #F3F4F6;
}

QWidget {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
    color: #F3F4F6;
}

/* Toolbars, Menus & Headers */
QMenuBar {
    background-color: #14171D;
    color: #F3F4F6;
    border-bottom: 1px solid #262A33;
    padding: 2px 4px;
}

QMenuBar::item:selected {
    background-color: #1E232B;
    border-radius: 4px;
}

QMenu {
    background-color: #181B20;
    color: #F3F4F6;
    border: 1px solid #262A33;
    padding: 4px;
    border-radius: 6px;
}

QMenu::item:selected {
    background-color: #262A33;
    border-radius: 4px;
}

/* Card Frames & Panels */
QFrame.panel {
    background-color: #181B20;
    border: 1px solid #262A33;
    border-radius: 8px;
    padding: 12px;
}

QGroupBox {
    background-color: #181B20;
    border: 1px solid #262A33;
    border-radius: 8px;
    margin-top: 14px;
    padding-top: 10px;
    font-weight: 600;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 14px;
    padding: 0 4px;
    color: #9CA3AF;
}

/* Labels */
QLabel {
    color: #F3F4F6;
}

QLabel.subtext {
    color: #9CA3AF;
    font-size: 12px;
}

QLabel.badge {
    background-color: #1E232B;
    color: #3B82F6;
    border: 1px solid #262A33;
    border-radius: 4px;
    padding: 3px 8px;
    font-weight: 600;
    font-size: 11px;
}

QLabel.timer {
    font-family: "JetBrains Mono", "Fira Code", monospace;
    font-size: 26px;
    font-weight: 700;
    color: #F3F4F6;
}

/* Buttons */
QPushButton {
    background-color: #1E232B;
    color: #F3F4F6;
    border: 1px solid #333842;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 500;
    min-height: 20px;
}

QPushButton:hover {
    background-color: #282E38;
    border-color: #4B5563;
}

QPushButton:pressed {
    background-color: #181B20;
}

QPushButton:disabled {
    background-color: #14171D;
    color: #4B5563;
    border-color: #1E232B;
}

/* Primary Action Button (Electric Blue) */
QPushButton.primary-btn {
    background-color: #2563EB;
    border: 1px solid #3B82F6;
    color: #FFFFFF;
    font-weight: 600;
}

QPushButton.primary-btn:hover {
    background-color: #1D4ED8;
    border-color: #60A5FA;
}

/* Record Button (Red Alert) */
QPushButton.record-btn {
    background-color: #DC2626;
    border: 1px solid #EF4444;
    color: #FFFFFF;
    font-weight: 700;
    font-size: 14px;
    padding: 10px 20px;
}

QPushButton.record-btn:hover {
    background-color: #B91C1C;
    border-color: #F87171;
}

/* Inputs & Combos */
QLineEdit, QComboBox, QTextEdit {
    background-color: #12141A;
    color: #F3F4F6;
    border: 1px solid #262A33;
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: #2563EB;
}

QLineEdit:focus, QComboBox:focus, QTextEdit:focus {
    border: 1px solid #3B82F6;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #181B20;
    color: #F3F4F6;
    border: 1px solid #262A33;
    selection-background-color: #2563EB;
    padding: 4px;
}

/* Transcript Rich Editor */
QTextEdit.transcript-editor {
    font-size: 14px;
    line-height: 1.6;
    border: 1px solid #262A33;
    border-radius: 6px;
    background-color: #12141A;
    padding: 12px;
}

/* Urdu Script Font Fallbacks */
.urdu-text {
    font-family: "Noto Nastaliq Urdu", "Jameel Noori Nastaleeq", "Noto Sans Arabic", "Arial", sans-serif;
    font-size: 17px;
    line-height: 1.85;
}

/* Sliders */
QSlider::groove:horizontal {
    height: 6px;
    background: #262A33;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background: #3B82F6;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #F3F4F6;
    width: 14px;
    height: 14px;
    margin: -4px 0;
    border-radius: 7px;
}

QSlider::handle:horizontal:hover {
    background: #60A5FA;
}

/* Progress Bars */
QProgressBar {
    background-color: #12141A;
    border: 1px solid #262A33;
    border-radius: 6px;
    text-align: center;
    color: #F3F4F6;
    font-weight: 600;
    font-size: 11px;
    height: 18px;
}

QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 5px;
}

/* Table Widget for Batch Queue */
QTableWidget {
    background-color: #12141A;
    border: 1px solid #262A33;
    gridline-color: #1E232B;
    border-radius: 6px;
    selection-background-color: #1E293B;
}

QHeaderView::section {
    background-color: #181B20;
    color: #9CA3AF;
    font-weight: 600;
    padding: 6px;
    border: none;
    border-bottom: 1px solid #262A33;
}

/* Status Bar */
QStatusBar {
    background-color: #14171D;
    color: #9CA3AF;
    border-top: 1px solid #262A33;
}
"""
