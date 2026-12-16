# -*- coding: utf-8 -*-
"""Read-only Real Stockfish auto-detector for Android/Termux & Windows 7 32-bit (Python 3.7+ safe)."""
import os
import shutil
import subprocess
from flask import jsonify

ROOT = os.path.dirname(os.path.abspath(__file__))
ENGINES_DIR = os.path.join(ROOT, "engines")
OFFICIAL_BIN = os.path.join(ENGINES_DIR, "stockfish.exe" if os.name == "nt" else "stockfish")


def get_system_ram_gb():
    try:
        if os.path.isfile("/proc/meminfo"):
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for ln in f:
                    if ln.startswith("MemTotal:"):
                        return round(int(ln.split()[1]) / (1024.0 * 1024.0), 1)
    except Exception:
        pass
    try:
        import ctypes
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        st = MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
        return round(st.ullTotalPhys / (1024.0 ** 3), 1)
    except Exception:
        return 4.0


def find_active_stockfish_binary():
    cands = [
        OFFICIAL_BIN,
        os.path.join(ROOT, "stockfish.exe"),
        os.path.join(ROOT, "stockfish"),
        os.environ.get("STOCKFISH_PATH", ""),
        shutil.which("stockfish") or "",
        "/data/data/com.termux/files/usr/bin/stockfish",
        "/usr/games/stockfish",
        "/usr/bin/stockfish",
    ]
    for p in cands:
        if p and os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return ""


def probe_uci_id_name(bin_path):
    if not bin_path or not os.path.isfile(bin_path):
        return "Stockfish"
    try:
        p = subprocess.Popen(
            [bin_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
        )
        out, _ = p.communicate("uci\nquit\n", timeout=3)
        for ln in (out or "").splitlines():
            if ln.startswith("id name "):
                return ln[len("id name "):].strip()
    except Exception:
        pass
    return "Stockfish"


def get_real_engine_info():
    bpath = find_active_stockfish_binary()
    id_name = probe_uci_id_name(bpath)
    ram_gb = get_system_ram_gb()
    cores = os.cpu_count() or 2
    return {
        "ok": True,
        "id_name": id_name,
        "binary_path": bpath,
        "cpu_cores": cores,
        "ram_gb": ram_gb,
        "is_low_ram": (ram_gb <= 2.2),
        "is_windows": (os.name == "nt"),
    }


def register_stockfish_official_routes(app):
    if os.path.isfile(OFFICIAL_BIN):
        os.environ["PATH"] = ENGINES_DIR + os.pathsep + os.environ.get("PATH", "")
        os.environ["STOCKFISH_PATH"] = OFFICIAL_BIN

    @app.route("/api/engine/real_info", methods=["GET"])
    def api_engine_real_info():
        return jsonify(get_real_engine_info())
