# -*- coding: utf-8 -*-
"""
Johnny Chess — Unified Pure Native Desktop Launcher
Uses the EXACT SAME modern UI, chess_classifier (v5.1), Smart Analysis, HD Badges,
Coach Reasoning, and Stockfish backend as `app.py` (replaces the old separate Tkinter UI).

- Run normally (`desktop_app.py` or `JohnnyChess.exe`):
    Opens Dedicated Native App Window (Zero Tabs, Zero URL Bar, Zero CMD Window)
- Run with `--firefox` (`JohnnyChess.exe --firefox`):
    Opens the exact same UI in normal Firefox Web Browser
"""

import sys
import threading
import logging

import app as jc_app


def main():
    jc_app._reset_launch_log()
    use_normal_firefox = ('--firefox' in sys.argv) or ('--browser' in sys.argv)
    jc_app._log_launch(
        "Unified Launch | frozen=%s | firefox_mode=%s | app_dir=%s"
        % (jc_app.IS_FROZEN, use_normal_firefox, jc_app.APP_DIR)
    )

    existing_port = jc_app._find_running_server_port(5000, 6)
    if existing_port is not None:
        jc_app._log_launch("Reusing existing server on port %s" % existing_port)
        jc_app._open_desktop_app_window(
            existing_port, force_normal_firefox=use_normal_firefox, is_owner=False
        )
        sys.exit(0)

    jc_app._boot_initial_engine()
    jc_app._log_launch(
        "Engine state: %s | path=%s"
        % (jc_app.engine_state["real_name"], jc_app.engine_state["path"])
    )
    port = jc_app._pick_free_port(5000)
    jc_app._log_launch("Serving on http://127.0.0.1:%s" % port)

    threading.Thread(
        target=jc_app._open_desktop_app_window,
        args=(port, use_normal_firefox, True),
        daemon=True,
    ).start()

    try:
        logging.getLogger("waitress.queue").setLevel(logging.ERROR)
        logging.getLogger("waitress").setLevel(logging.ERROR)
        from waitress import serve
        serve(jc_app.app, host="127.0.0.1", port=port, threads=2, channel_timeout=120)
    except ImportError:
        jc_app.app.run(host="127.0.0.1", port=port, debug=False)


if __name__ == "__main__":
    main()
