import os
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtCore import QObject, QEvent

from .themes import set_palette
from PySide6.QtWidgets import QApplication, QAbstractSpinBox, QComboBox, QLineEdit


class InputWheelGuard(QObject):
    def eventFilter(self, target, event):
        if event.type() == QEvent.Type.Wheel and (
            isinstance(target, (QAbstractSpinBox, QComboBox)) or
            isinstance(target, QLineEdit) and isinstance(target.parentWidget(), (QAbstractSpinBox, QComboBox))
        ):
            event.ignore()
            parent = target.parentWidget()
            if parent is not None:
                QApplication.sendEvent(parent, event)
            return True
        return False


def configure_app(app):
    if not hasattr(app, '_input_wheel_guard'):
        app._input_wheel_guard = InputWheelGuard(app)
        app.installEventFilter(app._input_wheel_guard)
    app.setApplicationName("GTLeaderboard")
    app.setStyle("Fusion")
    set_palette(app, False)
    # The offscreen Windows backend doesn't discover system fonts automatically.
    directory = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for filename in ("malgun.ttf", "malgunbd.ttf", "ARIALNB.TTF", "arialbd.ttf"):
        path = directory / filename
        if path.is_file():
            QFontDatabase.addApplicationFont(str(path))
    app.setFont(QFont("Malgun Gothic", 10))
