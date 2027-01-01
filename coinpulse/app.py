"""Application entry point for CoinPulse."""

from __future__ import annotations

import signal
import sys

from PyQt6.QtCore import QTimer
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
    # Pre-warm DeFiLlama chain/protocol TVL in background for Markets detail enrichment
    QTimer.singleShot(1500, lambda: (window.defi_client.fetch_chains(), window.defi_client.fetch_protocols()))

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
