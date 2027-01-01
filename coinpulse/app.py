"""Application entry point for CoinPulse."""

from __future__ import annotations

import signal
import sys

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from .models import AppStore
from .realtime import RealtimeEngine
from .widgets.main_window import MainWindow


def main() -> int:
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    app = QApplication(sys.argv)
    app.setApplicationName("CoinPulse")
    app.setOrganizationName("CoinPulse")
    app.setDesktopFileName("coinpulse")
    icon = QIcon.fromTheme("coinpulse")
    if not icon.isNull():
        app.setWindowIcon(icon)

    store = AppStore()
    engine = RealtimeEngine(store)
    window = MainWindow(store, engine)
    window.show()
    engine.start()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
