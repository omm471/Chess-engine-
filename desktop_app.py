import os
# === JOHNNY_WIN7_QT_FLAGS ===
import os as _jc_qt_os
if _jc_qt_os.name == "nt" and not _jc_qt_os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS"):
    _jc_qt_os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
        "--disable-gpu --disable-gpu-compositing --disable-dev-shm-usage "
        "--disable-extensions --disable-background-networking "
        "--renderer-process-limit=1 --js-flags=--max-old-space-size=128 "
        "--disk-cache-size=10485760"
    )
# === END_JOHNNY_WIN7_QT_FLAGS ===
# -*- coding: utf-8 -*-
"""
Johnny Chess — Unified Pure Native Desktop Launcher
Calls the exact same Pure Native (PyQt5 WebEngine) + Firefox Web engine in `app.py`.
"""
import app as jc_app

if __name__ == "__main__":
    jc_app.run_johnny_chess()
