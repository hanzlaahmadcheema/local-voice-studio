"""GUI entrypoint for Local Voice Studio."""

from __future__ import annotations

import sys
from local_voice_studio.gui.main_window import MainWindow
from local_voice_studio.gui.qt import QApplication


def main():
    """Launch the Qt desktop graphical interface."""
    app = QApplication(sys.argv)
    app.setApplicationName("Local Voice Studio")
    app.setOrganizationName("Local Voice Studio")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
