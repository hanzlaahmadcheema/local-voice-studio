"""Qt Abstraction Layer.

Prefers PySide6 (LGPLv3) to ensure MIT license compatibility (AUD-001),
with graceful fallback to PyQt6 if PySide6 is unavailable.
"""

from __future__ import annotations


try:
    from PySide6 import QtCore, QtGui, QtWidgets
    from PySide6.QtCore import QPoint, QRect, QSize, Qt, QThread, QTimer, Signal, Slot
    from PySide6.QtGui import QAction, QColor, QFont, QIcon, QKeySequence, QPainter, QPen, QPixmap
    from PySide6.QtWidgets import (
        QApplication,
        QCheckBox,
        QComboBox,
        QDialog,
        QFileDialog,
        QFrame,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QLineEdit,
        QMainWindow,
        QMessageBox,
        QProgressBar,
        QPushButton,
        QScrollArea,
        QSlider,
        QSplitter,
        QStatusBar,
        QStyle,
        QTableWidget,
        QTableWidgetItem,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )

    QT_LIB = "PySide6"

except ImportError:
    from PyQt6 import QtCore, QtGui, QtWidgets
    from PyQt6.QtCore import QPoint, QRect, QSize, Qt, QThread, QTimer
    from PyQt6.QtCore import pyqtSignal as Signal
    from PyQt6.QtCore import pyqtSlot as Slot
    from PyQt6.QtGui import QAction, QColor, QFont, QIcon, QKeySequence, QPainter, QPen, QPixmap
    from PyQt6.QtWidgets import (
        QApplication,
        QCheckBox,
        QComboBox,
        QDialog,
        QFileDialog,
        QFrame,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QLineEdit,
        QMainWindow,
        QMessageBox,
        QProgressBar,
        QPushButton,
        QScrollArea,
        QSlider,
        QSplitter,
        QStatusBar,
        QStyle,
        QTableWidget,
        QTableWidgetItem,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )

    QT_LIB = "PyQt6"

__all__ = [
    "QtCore",
    "QtGui",
    "QtWidgets",
    "QApplication",
    "QMainWindow",
    "QWidget",
    "QLabel",
    "QPushButton",
    "QTextEdit",
    "QLineEdit",
    "QComboBox",
    "QProgressBar",
    "QSlider",
    "QDialog",
    "QFileDialog",
    "QMessageBox",
    "QVBoxLayout",
    "QHBoxLayout",
    "QGridLayout",
    "QFrame",
    "QGroupBox",
    "QSplitter",
    "QScrollArea",
    "QTableWidget",
    "QTableWidgetItem",
    "QHeaderView",
    "QCheckBox",
    "QStatusBar",
    "QStyle",
    "QAction",
    "QIcon",
    "QFont",
    "QColor",
    "QPainter",
    "QPen",
    "QPixmap",
    "QRect",
    "QSize",
    "QPoint",
    "QKeySequence",
    "QTimer",
    "QThread",
    "Signal",
    "Slot",
    "Qt",
    "QT_LIB",
]
