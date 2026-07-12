"""Application entry point."""

from __future__ import annotations

import sys

from PySide6 import QtWidgets

from .main_window import MainWindow


def main():
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("SongStitch")
    _apply_dark_theme(app)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


def _apply_dark_theme(app):
    from PySide6 import QtGui
    from PySide6.QtCore import Qt

    app.setStyle("Fusion")
    p = QtGui.QPalette()
    p.setColor(QtGui.QPalette.Window, QtGui.QColor(37, 37, 38))
    p.setColor(QtGui.QPalette.WindowText, Qt.white)
    p.setColor(QtGui.QPalette.Base, QtGui.QColor(30, 30, 30))
    p.setColor(QtGui.QPalette.AlternateBase, QtGui.QColor(45, 45, 48))
    p.setColor(QtGui.QPalette.Text, Qt.white)
    p.setColor(QtGui.QPalette.Button, QtGui.QColor(53, 53, 55))
    p.setColor(QtGui.QPalette.ButtonText, Qt.white)
    p.setColor(QtGui.QPalette.Highlight, QtGui.QColor(52, 152, 219))
    p.setColor(QtGui.QPalette.HighlightedText, Qt.white)
    app.setPalette(p)


if __name__ == "__main__":
    main()
