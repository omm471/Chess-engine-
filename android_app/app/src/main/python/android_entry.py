# -*- coding: utf-8 -*-
import os
import sys
import traceback

_SERVER_STARTED = False


def start_server(workspace_dir, stockfish_path):
    global _SERVER_STARTED
    if _SERVER_STARTED:
        return "ALREADY_RUNNING"
    _SERVER_STARTED = True

    try:
        os.makedirs(workspace_dir, exist_ok=True)
        if workspace_dir not in sys.path:
            sys.path.insert(0, workspace_dir)
        os.chdir(workspace_dir)

        os.environ["JOHNNY_DATA_DIR"] = workspace_dir
        os.environ["JOHNNY_ANDROID_MODE"] = "1"

        if stockfish_path and os.path.isfile(stockfish_path):
            os.environ["STOCKFISH_PATH"] = stockfish_path
            os.environ["JOHNNY_ANDROID_SF_PATH"] = stockfish_path
            eng_dir = os.path.join(workspace_dir, "engines")
            os.makedirs(eng_dir, exist_ok=True)
            link_path = os.path.join(eng_dir, "stockfish")
            try:
                if os.path.islink(link_path) or os.path.exists(link_path):
                    os.remove(link_path)
                os.symlink(stockfish_path, link_path)
            except Exception:
                pass

        try:
            import engine_reasoning_connector as erc
            if stockfish_path and os.path.isfile(stockfish_path):
                _orig_find = getattr(erc, "_find_sf_binary", None)
                def _android_find_sf():
                    if os.path.isfile(stockfish_path):
                        return stockfish_path
                    return _orig_find() if callable(_orig_find) else ""
                erc._find_sf_binary = _android_find_sf
        except Exception:
            pass

        import app as jc_app
        from waitress import serve
        serve(jc_app.app, host="127.0.0.1", port=5000, threads=16, channel_timeout=60)
        return "STOPPED"
    except Exception:
        _SERVER_STARTED = False
        return "ERR:\n" + traceback.format_exc()
