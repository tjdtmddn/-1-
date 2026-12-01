import os
import sys


def launch() -> int:
    os.environ.setdefault("ANDROID_OPENSSL_SUFFIX", "_3")
    from PySide6.QtGui import QGuiApplication

    # Qt's Android paths require the application to exist before storage is imported.
    application = QGuiApplication(sys.argv)
    application.setApplicationName("DailyMission")

    from app import main

    return main()


if __name__ == "__main__":
    raise SystemExit(launch())
