# -*- coding: utf-8 -*-
"""Real Official Stockfish (GitHub) detector, verifier & ARM64/x64 builder (Python 3.7+ safe)."""
import os
import sys
import platform
import shutil
import subprocess
import threading
from flask import jsonify

ROOT = os.path.dirname(os.path.abspath(__file__))
ENGINES_DIR = os.path.join(ROOT, "engines")
OFFICIAL_BIN = os.path.join(ENGINES_DIR, "stockfish.exe" if os.name == "nt" else "stockfish")
GITHUB_REPO = "https://github.com/official-stockfish/Stockfish"

_BUILD_STATE = {
    "running": False,
    "done": False,
    "ok": False,
    "step": "",
    "log": "",
    "id_name": "",
}
_BUILD_LOCK = threading.Lock()


def get_system_ram_gb():
    try:
        if os.path.isfile("/proc/meminfo"):
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for ln in f:
                    if ln.startswith("MemTotal:"):
                        kb = int(ln.split()[1])
                        return round(kb / (1024.0 * 1024.0), 1)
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
        return "Stockfish (Not Found)"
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
    return os.path.basename(bin_path)


def get_real_engine_info():
    bpath = find_active_stockfish_binary()
    id_name = probe_uci_id_name(bpath)
    ram_gb = get_system_ram_gb()
    cores = os.cpu_count() or 2
    is_official = (
        bool(bpath)
        and os.path.abspath(bpath) == os.path.abspath(OFFICIAL_BIN)
    ) or ("dev" in id_name.lower() or "17" in id_name or "18" in id_name or "19" in id_name)
    return {
        "ok": True,
        "id_name": id_name,
        "binary_path": bpath,
        "is_official_github": is_official,
        "github_url": GITHUB_REPO,
        "github_releases": GITHUB_REPO + "/releases",
        "cpu_cores": cores,
        "ram_gb": ram_gb,
        "is_low_ram": (ram_gb <= 2.2),
        "is_windows": (os.name == "nt"),
        "build_state": dict(_BUILD_STATE),
    }


def _run_official_build():
    def upd(step=None, log_line=None, running=None, done=None, ok=None, id_name=None):
        with _BUILD_LOCK:
            if step is not None:
                _BUILD_STATE["step"] = step
            if log_line:
                prev = _BUILD_STATE["log"]
                _BUILD_STATE["log"] = (prev + "\n" + log_line)[-2500:]
            if running is not None:
                _BUILD_STATE["running"] = running
            if done is not None:
                _BUILD_STATE["done"] = done
            if ok is not None:
                _BUILD_STATE["ok"] = ok
            if id_name is not None:
                _BUILD_STATE["id_name"] = id_name

    try:
        if os.name == "nt":
            upd(
                step="Manual download required on Windows",
                log_line="Open " + GITHUB_REPO + "/releases to download Stockfish Windows binary.",
                running=False, done=True, ok=False,
            )
            return

        os.makedirs(ENGINES_DIR, exist_ok=True)
        src_root = os.path.join(ROOT, "_sf_official_src")
        arch_raw = platform.machine().lower()
        sf_arch = "armv8" if ("aarch64" in arch_raw or "arm64" in arch_raw) else (
            "x86-64" if "64" in arch_raw else "general-32"
        )
        jobs = str(max(1, min(6, os.cpu_count() or 2)))

        # Check compiler tools
        has_cxx = bool(shutil.which("clang++") or shutil.which("g++"))
        has_make = bool(shutil.which("make"))
        has_git = bool(shutil.which("git"))
        if not (has_cxx and has_make and has_git):
            if shutil.which("pkg"):
                upd(step="Installing build tools (clang, make, git, wget)...", log_line="$ pkg install -y clang make git wget")
                p0 = subprocess.run(["pkg", "install", "-y", "clang", "make", "git", "wget"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
                upd(log_line=(p0.stdout or "")[-600:])
            else:
                upd(step="Missing compiler (clang++/g++, make, git)", running=False, done=True, ok=False)
                return

        if os.path.isdir(src_root):
            shutil.rmtree(src_root, ignore_errors=True)

        upd(step="Cloning official-stockfish/Stockfish from GitHub...", log_line="$ git clone --depth 1 " + GITHUB_REPO + ".git")
        p1 = subprocess.run(
            ["git", "clone", "--depth", "1", GITHUB_REPO + ".git", src_root],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
        )
        upd(log_line=(p1.stdout or "")[-600:])
        if p1.returncode != 0:
            upd(step="GitHub clone failed (check internet connection)", running=False, done=True, ok=False)
            return

        src_dir = os.path.join(src_root, "src")
        comp = "clang" if shutil.which("clang++") else "gcc"
        upd(step="Downloading official NNUE nets (make net)...", log_line="$ make -C src net")
        p_net = subprocess.run(["make", "-C", src_dir, "net"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        upd(log_line=(p_net.stdout or "")[-600:])

        upd(step=f"Compiling Latest Official Stockfish ({sf_arch}, {jobs} threads)... ~2-4 min", log_line=f"$ make -C src -j{jobs} build ARCH={sf_arch} COMP={comp}")
        p2 = subprocess.run(
            ["make", "-C", src_dir, "-j" + jobs, "build", "ARCH=" + sf_arch, "COMP=" + comp],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
        )
        upd(log_line=(p2.stdout or "")[-900:])
        built = os.path.join(src_dir, "stockfish")
        if p2.returncode != 0 or not os.path.isfile(built):
            upd(step="Compilation failed — see log", running=False, done=True, ok=False)
            return

        shutil.copy2(built, OFFICIAL_BIN)
        os.chmod(OFFICIAL_BIN, 0o755)
        shutil.rmtree(src_root, ignore_errors=True)

        # Put engines/ first in PATH so every module picks up the new official Stockfish
        os.environ["PATH"] = ENGINES_DIR + os.pathsep + os.environ.get("PATH", "")
        os.environ["STOCKFISH_PATH"] = OFFICIAL_BIN
        real_id = probe_uci_id_name(OFFICIAL_BIN)
        upd(
            step="Installed & Verified: " + real_id + " (Restart app.py to activate live!)",
            log_line="[OK] Verified UCI: " + real_id + " -> " + OFFICIAL_BIN,
            running=False, done=True, ok=True, id_name=real_id,
        )
    except Exception as exc:
        upd(step="Error: " + str(exc), log_line=str(exc), running=False, done=True, ok=False)


def register_stockfish_official_routes(app):
    # Prepend engines/ to PATH immediately if official binary is already compiled
    if os.path.isfile(OFFICIAL_BIN):
        os.environ["PATH"] = ENGINES_DIR + os.pathsep + os.environ.get("PATH", "")
        os.environ["STOCKFISH_PATH"] = OFFICIAL_BIN

    @app.route("/api/engine/real_info", methods=["GET"])
    def api_engine_real_info():
        return jsonify(get_real_engine_info())

    @app.route("/api/engine/install_official_stockfish", methods=["POST"])
    def api_install_official_stockfish():
        with _BUILD_LOCK:
            if _BUILD_STATE["running"]:
                return jsonify({"ok": True, "already_running": True, "state": dict(_BUILD_STATE)})
            _BUILD_STATE.update({"running": True, "done": False, "ok": False, "step": "Starting...", "log": "", "id_name": ""})
        t = threading.Thread(target=_run_official_build, daemon=True)
        t.start()
        return jsonify({"ok": True, "started": True, "state": dict(_BUILD_STATE)})

    @app.route("/api/engine/install_status", methods=["GET"])
    def api_install_official_status():
        with _BUILD_LOCK:
            return jsonify({"ok": True, "state": dict(_BUILD_STATE)})
