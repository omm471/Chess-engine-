# === JOHNNY_OFFICIAL_SF_PATH_PREFER ===
import os as _jc_os
_jc_eng_dir = _jc_os.path.join(_jc_os.path.dirname(_jc_os.path.abspath(__file__)), "engines")
_jc_eng_bin = _jc_os.path.join(_jc_eng_dir, "stockfish.exe" if _jc_os.name == "nt" else "stockfish")
if _jc_os.path.isfile(_jc_eng_bin):
    _jc_os.environ["PATH"] = _jc_eng_dir + _jc_os.pathsep + _jc_os.environ.get("PATH", "")
    _jc_os.environ["STOCKFISH_PATH"] = _jc_eng_bin
# === END_JOHNNY_OFFICIAL_SF_PATH_PREFER ===
# --- JOHNNY_WIN7_NO_CMD_PATCH ---
import os as _os, subprocess as _sp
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
if _os.name == "nt" and hasattr(_sp, "CREATE_NO_WINDOW"):
    _orig_popen = _sp.Popen
    class _NoWindowPopen(_orig_popen):
        def __init__(self, *args, **kwargs):
            kwargs["creationflags"] = kwargs.get("creationflags", 0) | _sp.CREATE_NO_WINDOW
            super().__init__(*args, **kwargs)
    _sp.Popen = _NoWindowPopen
# --- END_JOHNNY_WIN7_PATCH ---
import re
import os
import sys
import math
import time
import socket
import random
import shutil
import atexit
import subprocess
import threading
import tempfile
import uuid
import urllib.request
import urllib.parse
import zipfile
import webbrowser
from datetime import datetime

# Safe stdout/stderr when compiled with --windowed (Zero CMD window)
if getattr(sys, 'frozen', False):
    try:
        if sys.stdout is None:
            sys.stdout = open(os.devnull, 'w')
        if sys.stderr is None:
            sys.stderr = open(os.devnull, 'w')
    except Exception:
        pass

try:
    import ujson as json
except ImportError:
    import json

# ============================================================================
# 32-BIT / 1GB RAM PC + ZERO-CMD PYINSTALLER STANDALONE CONFIGURATION
# ============================================================================
OFFLINE_MODE = True

try:
    import requests
except ImportError:
    requests = None

if OFFLINE_MODE:
    requests = None

import chess
import chess.engine
from flask import Flask, render_template, request, jsonify, send_from_directory, Response

try:
    import chess_classifier
except ImportError:
    chess_classifier = None

try:
    import custom_personality_engine
except Exception:
    custom_personality_engine = None

try:
    import polyglot_book_manager
except Exception:
    polyglot_book_manager = None

try:
    import gm_openings_repertoire
except Exception:
    gm_openings_repertoire = None

try:
    import maia_engine
except Exception:
    maia_engine = None

IS_FROZEN = getattr(sys, 'frozen', False)
BUNDLE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(sys.executable)) if IS_FROZEN else os.path.dirname(os.path.abspath(__file__))

# === JC_V49_EARLY_DOWNLOADS_RESTORE ===
def _jc_v49_dir_writable(path):
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".jc_write_test")
        with open(probe, "w", encoding="utf-8") as _pf:
            _pf.write("ok")
        try:
            os.remove(probe)
        except Exception:
            pass
        return True
    except Exception:
        return False

def _jc_v49_backup_dir():
    cands = []
    if os.name == "nt":
        try:
            import winreg as _wr49
            with _wr49.OpenKey(_wr49.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders") as _k:
                _dl, _ = _wr49.QueryValueEx(_k, "{374DE290-123F-4565-9164-39C4925E467B}")
                if _dl and os.path.isdir(_dl):
                    cands.append(os.path.join(_dl, "JohnnyChess_Backup"))
        except Exception:
            pass
        cands.append(os.path.join(os.path.expanduser("~"), "Downloads", "JohnnyChess_Backup"))
        cands.append(os.path.join(os.path.expanduser("~"), "Documents", "JohnnyChess_Backup"))
    else:
        cands.append("/sdcard/Download/JohnnyChess_Backup")
        cands.append("/storage/emulated/0/Download/JohnnyChess_Backup")
        cands.append(os.path.join(os.path.expanduser("~"), "Downloads", "JohnnyChess_Backup"))
        cands.append(os.path.join(os.path.expanduser("~"), "JohnnyChess_Backup"))
    for _c in cands:
        if _c and _jc_v49_dir_writable(_c):
            return _c
    return ""

def _jc_v49_restore_on_boot(target_dir):
    if not target_dir:
        return
    bdir = _jc_v49_backup_dir()
    legacy_dirs = []
    if os.name == "nt":
        legacy_dirs.append(os.path.join(os.path.expanduser("~"), "Documents", "JohnnyChessData"))
    src_dirs = [d for d in ([bdir] + legacy_dirs) if d and os.path.isdir(d) and os.path.abspath(d) != os.path.abspath(target_dir)]
    if not src_dirs:
        return
    marker = os.path.join(target_dir, ".jc_local_synced_ts")
    is_fresh_install = not os.path.isfile(marker)
    restored_any = False
    try:
        import shutil as _sh49
        for sdir in src_dirs:
            for fn in sorted(os.listdir(sdir)):
                if fn.startswith(".") or fn.endswith(".tmp"):
                    continue
                if not (fn.endswith(".db") or fn in ("hw_config.json", "engine_hw_config.json", "user_profile.json", "match_vault.json", "saved_matches_local.json")):
                    continue
                src = os.path.join(sdir, fn)
                dst = os.path.join(target_dir, fn)
                if not os.path.isfile(src) or os.path.getsize(src) <= 0:
                    continue
                need = False
                if is_fresh_install:
                    need = True
                elif not os.path.isfile(dst):
                    need = True
                elif os.path.getsize(dst) < 4096 and os.path.getsize(src) > os.path.getsize(dst):
                    need = True
                if need:
                    try:
                        _sh49.copy2(src, dst)
                        restored_any = True
                    except Exception:
                        pass
            if restored_any:
                break
        if is_fresh_install or restored_any:
            try:
                with open(marker, "w", encoding="utf-8") as _mf:
                    _mf.write(str(int(time.time())))
            except Exception:
                pass
    except Exception:
        pass

try:
    if "APP_DIR" in globals() and APP_DIR:
        _jc_v49_restore_on_boot(APP_DIR)
except Exception:
    pass
# === END_JC_V49_EARLY_DOWNLOADS_RESTORE ===


TEMPLATE_DIR = os.path.join(BUNDLE_DIR, 'templates')
if not os.path.isdir(TEMPLATE_DIR):
    TEMPLATE_DIR = os.path.join(APP_DIR, 'templates')

STATIC_DIR = os.path.join(BUNDLE_DIR, 'static')
if not os.path.isdir(STATIC_DIR):
    STATIC_DIR = os.path.join(APP_DIR, 'static')

app = Flask(__name__, template_folder=TEMPLATE_DIR, static_folder=STATIC_DIR)
engine_lock = threading.Lock()
_analysis_epoch_lock = threading.Lock()
_analysis_epoch = 0
_engine_strength_limited = False

_net_check_lock = threading.Lock()
_cloud_offline_until = 0.0
_cloud_online_until = 0.0


def _bump_analysis_epoch():
    global _analysis_epoch
    with _analysis_epoch_lock:
        _analysis_epoch += 1
        return _analysis_epoch


def _get_analysis_epoch():
    return _analysis_epoch


def _mark_cloud_offline(seconds=25.0):
    global _cloud_offline_until, _cloud_online_until
    now = time.time()
    with _net_check_lock:
        _cloud_offline_until = max(_cloud_offline_until, now + seconds)
        _cloud_online_until = 0.0


def _is_internet_reachable():
    """Fast zero-DNS TCP reachability probe so Auto-Offline never hangs on Android/Win7 DNS."""
    global _cloud_offline_until, _cloud_online_until
    now = time.time()
    if now < _cloud_offline_until:
        return False
    if now < _cloud_online_until:
        return True
    for host, port, tout in (("1.1.1.1", 443, 0.40), ("8.8.8.8", 53, 0.35)):
        s = None
        try:
            s = socket.create_connection((host, port), timeout=tout)
            s.close()
            with _net_check_lock:
                _cloud_online_until = time.time() + 12.0
                _cloud_offline_until = 0.0
            return True
        except OSError:
            if s is not None:
                try:
                    s.close()
                except Exception:
                    pass
    _mark_cloud_offline(25.0)
    return False

# ============================================================================
# BASE PATHS (WRITABLE USER DATA INSIDE C:\Program Files\JohnnyChess)
# ============================================================================
BOARDS_DIR = os.path.join(STATIC_DIR, 'boards')
JS_DIR = os.path.join(STATIC_DIR, 'js')
ENGINES_DIR = os.path.join(APP_DIR, 'engines')
BUNDLED_ENGINES_DIR = os.path.join(BUNDLE_DIR, 'engines')

os.makedirs(ENGINES_DIR, exist_ok=True)
try:
    os.makedirs(BOARDS_DIR, exist_ok=True)
    os.makedirs(JS_DIR, exist_ok=True)
except Exception:
    pass

LOCAL_MATCHES_FILE = os.path.join(APP_DIR, 'saved_matches_local.json')
HW_CONFIG_FILE = os.path.join(APP_DIR, 'engine_hw_config.json')

OPENINGS_CACHE_FILE = os.path.join(APP_DIR, 'eco_openings_full.json')
if not os.path.exists(OPENINGS_CACHE_FILE):
    OPENINGS_CACHE_FILE = os.path.join(BUNDLE_DIR, 'eco_openings_full.json')

OPENING_FEN_INDEX = {}
_opening_index_ready = False


def _build_opening_fen_index_bg():
    global OPENING_FEN_INDEX, _opening_index_ready
    if chess_classifier is None:
        return
    data = []
    if os.path.exists(OPENINGS_CACHE_FILE):
        try:
            with open(OPENINGS_CACHE_FILE, 'r', encoding='utf-8') as f:
                loaded = json.load(f)
            if isinstance(loaded, list):
                data = loaded
        except Exception:
            data = []
    try:
        OPENING_FEN_INDEX = chess_classifier.build_opening_fen_index(data)
        _opening_index_ready = True
    except Exception:
        pass


threading.Thread(target=_build_opening_fen_index_bg, daemon=True).start()

SUPABASE_URL = "https://fgywwlynrzwmjjiezqbj.supabase.co"
SUPABASE_KEY = "sb_publishable_L1C1cD_0p6L9qg0k4qHCZQ_UkJy_cGe"
SUPABASE_HEADERS = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json"
}

# ============================================================================
# OFFLINE BOARD THEMES EXTRACTOR
# ============================================================================
possible_zips = [
    os.path.join(STATIC_DIR, 'chessthemes.zip'),
    os.path.join(APP_DIR, 'chessthemes.zip'),
    os.path.join(BUNDLE_DIR, 'chessthemes.zip'),
    os.path.abspath('chessthemes.zip')
]

needs_extraction = not os.path.exists(os.path.join(BOARDS_DIR, 'a.png'))

if needs_extraction:
    found_zip = None
    for zp in possible_zips:
        if os.path.exists(zp):
            found_zip = zp
            break

    if found_zip:
        try:
            os.makedirs(BOARDS_DIR, exist_ok=True)
            with zipfile.ZipFile(found_zip, 'r') as zf:
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    fname = os.path.basename(member.filename)
                    if not fname:
                        continue
                    target_file = os.path.join(BOARDS_DIR, fname.lower())
                    with zf.open(member) as src, open(target_file, 'wb') as dst:
                        shutil.copyfileobj(src, dst)
        except Exception:
            pass

if os.path.exists(BOARDS_DIR):
    for root_d, _, files in os.walk(BOARDS_DIR):
        if root_d == BOARDS_DIR:
            continue
        for f in files:
            src_p = os.path.join(root_d, f)
            dst_p = os.path.join(BOARDS_DIR, f.lower())
            if not os.path.exists(dst_p):
                try:
                    shutil.copy2(src_p, dst_p)
                except Exception:
                    pass

    for char in ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j']:
        target_png = os.path.join(BOARDS_DIR, f"{char}.png")
        if not os.path.exists(target_png):
            for alt_ext in ['.jpg', '.jpeg', '.webp', '.PNG', '.JPG', '.JPEG']:
                cand = os.path.join(BOARDS_DIR, f"{char}{alt_ext}")
                if os.path.exists(cand):
                    try:
                        shutil.copy2(cand, target_png)
                    except Exception:
                        pass
                    break

# ============================================================================
# SOUND DIRECTORY & CROSS-PLATFORM 32-BIT ENGINE DETECTION
# ============================================================================
SOUND_DIR = os.path.join(STATIC_DIR, 'sounds')
for cand_sound_dir in [
    os.path.join(STATIC_DIR, 'sounds'),
    os.path.join(STATIC_DIR, 'sound'),
    os.path.join(APP_DIR, 'sounds'),
    os.path.join(APP_DIR, 'sound'),
    os.path.join(BUNDLE_DIR, 'sounds')
]:
    if os.path.exists(cand_sound_dir):
        SOUND_DIR = cand_sound_dir
        break

IGNORED_ENGINE_EXTS = ('.txt', '.md', '.json', '.zip', '.7z', '.gz', '.tar', '.py', '.sh', '.bat', '.yml', '.yaml')


def _scan_dir_for_engine(folder):
    if not os.path.isdir(folder):
        return ""
    for name in ("stockfish.exe", "stockfish"):
        cand = os.path.join(folder, name)
        if os.path.isfile(cand):
            return cand
    for fname in sorted(os.listdir(folder)):
        low = fname.lower()
        if low.endswith(IGNORED_ENGINE_EXTS):
            continue
        fpath = os.path.join(folder, fname)
        if os.path.isfile(fpath) and "stockfish" in low:
            return fpath
    for fname in sorted(os.listdir(folder)):
        low = fname.lower()
        if low.endswith(IGNORED_ENGINE_EXTS):
            continue
        fpath = os.path.join(folder, fname)
        if os.path.isfile(fpath):
            return fpath
    return ""


def find_default_engine():
    found = _scan_dir_for_engine(ENGINES_DIR)
    if found:
        return found
    if BUNDLED_ENGINES_DIR != ENGINES_DIR:
        found = _scan_dir_for_engine(BUNDLED_ENGINES_DIR)
        if found:
            return found
    for name in ("stockfish.exe", "stockfish"):
        cand = os.path.join(APP_DIR, name)
        if os.path.isfile(cand):
            return cand
    sys_sf = shutil.which("stockfish")
    if sys_sf and os.path.exists(sys_sf):
        return sys_sf
    for path in ["/usr/games/stockfish", "/usr/bin/stockfish", "/usr/local/bin/stockfish"]:
        if os.path.exists(path):
            return path
    return ""


DEFAULT_ENGINE_PATH = find_default_engine()

PRESET_NAMES = {
    "sf19": "Stockfish 19 (Next-Gen NNUE)",
    "sf18": "Stockfish 18 (Ultra Tactical)",
    "sf17": "Stockfish 17.1 (NNUE)",
    "sf16": "Stockfish 16 (Pro)",
    "sf15": "Stockfish 15 (Classical)",
    "sf14": "Stockfish 14 (Sharp)"
}

MAX_SAFE_HASH = 256
MAX_SAFE_THREADS = 4

# === JC_P4_HW_CAPS ===  (JC_P4_PHASE4)
_JC_RAM_CACHE = {}


def _jc_total_ram_gb():
    """Physical RAM in GB (Termux /proc/meminfo or Windows GlobalMemoryStatusEx). Cached."""
    if "gb" in _JC_RAM_CACHE:
        return _JC_RAM_CACHE["gb"]
    gb = 4.0
    try:
        if os.path.isfile("/proc/meminfo"):
            with open("/proc/meminfo", "r") as _mf:
                for _ln in _mf:
                    if _ln.startswith("MemTotal:"):
                        gb = int(_ln.split()[1]) / (1024.0 * 1024.0)
                        break
        elif os.name == "nt":
            import ctypes

            class _JC_MEMSTAT(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            _st = _JC_MEMSTAT()
            _st.dwLength = ctypes.sizeof(_JC_MEMSTAT)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(_st))
            if _st.ullTotalPhys:
                gb = _st.ullTotalPhys / (1024.0 ** 3)
    except Exception:
        pass
    _JC_RAM_CACHE["gb"] = gb
    return gb


def _jc_hw_caps():
    """(max_threads, max_hash_mb, tier) by RAM. low<=2.2GB (Win7 1GB PC), mid<=4.5, high<=6.5, xl (8GB phones)."""
    try:
        ov = float(os.environ.get("JOHNNY_RAM_GB", "") or 0)
    except Exception:
        ov = 0.0
    gb = ov if ov > 0 else _jc_total_ram_gb()
    try:
        cores = max(1, int(os.environ.get("JOHNNY_CORES", "") or os.cpu_count() or 1))
    except Exception:
        cores = 1
    if gb <= 2.2:
        return (1 if gb <= 1.2 else min(2, cores)), 16, "low"
    if gb <= 4.5:
        return min(2, cores), 64, "mid"
    if gb <= 5.2:
        return min(MAX_SAFE_THREADS, cores), MAX_SAFE_HASH, "high"
    return max(1, min(8, cores)), 512, "xl"


def _jc_safe_int(v, default):
    try:
        return int(float(v))
    except Exception:
        return default


def _jc_clamp_hw(threads, hash_mb):
    mt, mh, _tier = _jc_hw_caps()
    return max(1, min(mt, _jc_safe_int(threads, 1))), max(16, min(mh, _jc_safe_int(hash_mb, 32)))
# === END_JC_P4_HW_CAPS ===

def _jc_smart_default_hw():
    """Auto-pick smooth defaults by device RAM/cores (1C/16MB on 1GB PC; 4C/256MB on 8GB phone)."""
    gb = _jc_total_ram_gb()
    try:
        cores = max(1, int(os.environ.get("JOHNNY_CORES", "") or os.cpu_count() or 1))
    except Exception:
        cores = 1
    if gb <= 2.2:
        return 1, 16, False, "low"
    if gb <= 4.5:
        return min(2, cores), 64, True, "mid"
    if gb <= 5.2:
        return min(4, cores), 128, True, "high"
    return min(4, cores), 256, True, "xl"

def _jc_clean_engine_name(raw_name, preset_key=""):
    if preset_key and preset_key in PRESET_NAMES:
        return PRESET_NAMES[preset_key]
    rn = str(raw_name or "").strip()
    if not rn or "dev-" in rn.lower() or "nogit" in rn.lower():
        return PRESET_NAMES.get("sf19", "Stockfish 19 (Next-Gen NNUE)")
    return rn

_jc_def_t, _jc_def_h, _jc_def_nnue, _jc_def_tier = _jc_smart_default_hw()

engine_state = {
    "path": DEFAULT_ENGINE_PATH,
    "protocol": "uci",
    "real_name": PRESET_NAMES.get("sf19", "Stockfish 19 (Next-Gen NNUE)"),
    "preset": "sf19",
    "hash": _jc_def_h,
    "threads": _jc_def_t,
    "use_nnue": _jc_def_nnue,
    "last_nps": 0,
    "last_depth": 0,
    "last_seldepth": 0
}

if os.path.exists(HW_CONFIG_FILE):
    try:
        with open(HW_CONFIG_FILE, 'r', encoding='utf-8') as f:
            saved_hw = json.load(f)
            _jc_t0, _jc_h0 = _jc_clamp_hw(saved_hw.get("threads", _jc_def_t), saved_hw.get("hash", _jc_def_h))
            _jc_preset0 = saved_hw.get("preset", "sf19")
            if _jc_def_tier in ("high", "xl") and not saved_hw.get("user_manual_hw"):
                if _jc_t0 <= 1 and _jc_h0 <= 32:
                    _jc_t0, _jc_h0 = _jc_def_t, _jc_def_h
                if _jc_preset0 == "sf15":
                    _jc_preset0 = "sf19"
            engine_state["hash"] = _jc_h0
            engine_state["threads"] = _jc_t0
            engine_state["use_nnue"] = bool(saved_hw.get("use_nnue", _jc_def_nnue))
            saved_path = saved_hw.get("path", "")
            if saved_path:
                if os.path.isfile(saved_path):
                    engine_state["path"] = saved_path
                else:
                    for base in (APP_DIR, BUNDLE_DIR):
                        rel_saved = os.path.join(base, saved_path)
                        if os.path.isfile(rel_saved):
                            engine_state["path"] = rel_saved
                            break
            engine_state["preset"] = _jc_preset0
    except Exception:
        pass


def save_hw_config():
    try:
        with open(HW_CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump({
                "path": engine_state["path"],
                "preset": engine_state["preset"],
                "hash": engine_state["hash"],
                "threads": engine_state["threads"],
                "use_nnue": engine_state["use_nnue"],
                "user_manual_hw": bool(engine_state.get("user_manual_hw", False))
            }, f)
    except Exception:
        pass


def _popen_engine_proto(bin_path, mode):
    fn = chess.engine.SimpleEngine.popen_uci if mode == "uci" else chess.engine.SimpleEngine.popen_xboard
    attempts = []
    if os.name == 'nt' and hasattr(subprocess, 'CREATE_NO_WINDOW'):
        attempts.append({"timeout": 8.0, "creationflags": subprocess.CREATE_NO_WINDOW, "stderr": subprocess.DEVNULL})
        attempts.append({"timeout": 8.0, "creationflags": subprocess.CREATE_NO_WINDOW})
    else:
        attempts.append({"timeout": 8.0, "stderr": subprocess.DEVNULL})
    attempts.append({"timeout": 8.0})
    last_err = None
    for kw in attempts:
        try:
            return fn(bin_path, **kw)
        except TypeError as te:
            last_err = te
            continue
    raise last_err if last_err else RuntimeError("Engine spawn failed")


def open_any_chess_engine(bin_path):
    if not bin_path or not os.path.exists(bin_path):
        raise RuntimeError(f"Engine binary not found: {bin_path}")
    if os.name != 'nt':
        try:
            os.chmod(bin_path, 0o755)
        except Exception:
            pass
    low_name = os.path.basename(bin_path).lower()
    prefer_xboard = any(k in low_name for k in ["phalanx", "fairymax", "xphalanx", "crafty", "gnuchess"])
    order = ("xboard", "uci") if prefer_xboard else ("uci", "xboard")
    last_err = None
    for proto_mode in order:
        try:
            return _popen_engine_proto(bin_path, proto_mode), proto_mode
        except Exception as e:
            last_err = e
    raise RuntimeError(f"Cannot load binary: {last_err}")


engine = None
proto = "uci"


def _cleanup_engine():
    global engine, _engine_strength_limited
    if engine is not None:
        try:
            engine.quit()
        except Exception:
            pass
        engine = None
    _engine_strength_limited = False


atexit.register(_cleanup_engine)


def _reset_analysis_strength(eng):
    """Ensure AI ELO limiting never leaks into analysis calls."""
    global _engine_strength_limited
    if eng is None or not _engine_strength_limited:
        return
    try:
        opts = eng.options
        cfg = {}
        if "UCI_LimitStrength" in opts:
            cfg["UCI_LimitStrength"] = False
        if "Skill Level" in opts:
            cfg["Skill Level"] = 20
        if cfg:
            eng.configure(cfg)
    except Exception:
        pass
    _engine_strength_limited = False


def apply_hardware_settings_to_engine():
    applied = {}
    # Respect user Manual/RAM-tier caps via _jc_hw_caps() below
    # JC_P4_HW_APPLY: RAM-tier caps (replaces blanket 16MB Hash), per-option isolation, honest reporting
    _t_cap, _h_cap, _tier = _jc_hw_caps()
    _ct, _ch = _jc_clamp_hw(engine_state.get("threads", 1), engine_state.get("hash", 32))
    engine_state["threads"] = _ct
    engine_state["hash"] = _ch
    if engine is None:
        save_hw_config()
        return applied
    errors = {}
    try:
        opts = engine.options
    except Exception:
        opts = {}
    for t_key in ["Threads", "Number of Threads", "cores"]:
        if t_key in opts:
            try:
                t_opt = opts[t_key]
                max_t = min(_t_cap, getattr(t_opt, 'max', _t_cap) or _t_cap)
                t_val = max(1, min(max_t, int(engine_state["threads"])))
                engine.configure({t_key: t_val})
                applied["Threads"] = t_val
                engine_state["threads"] = t_val
            except Exception as _te:
                errors["Threads"] = str(_te)
            break
    if "Hash" in opts:
        try:
            h_opt = opts["Hash"]
            max_h = min(_h_cap, getattr(h_opt, 'max', _h_cap) or _h_cap)
            h_val = max(16, min(max_h, int(engine_state["hash"])))
            if _tier == "low":
                # 1GB / <=2GB Win7: hard 16MB so Stockfish can never starve the OS
                engine.configure({"Hash": min(int(h_val), 16)})
                h_val = min(int(h_val), 16)
            else:
                engine.configure({"Hash": int(h_val)})
            applied["Hash"] = h_val
            engine_state["hash"] = h_val
        except Exception as _he:
            errors["Hash"] = str(_he)
    if "Use NNUE" in opts:
        try:
            engine.configure({"Use NNUE": bool(engine_state["use_nnue"])})
            applied["Use NNUE"] = bool(engine_state["use_nnue"])
        except Exception as _ne:
            errors["Use NNUE"] = str(_ne)
    engine_state["applied_hw"] = {"applied": dict(applied), "errors": errors, "tier": _tier, "caps": [_t_cap, _h_cap]}
    engine_state["_hw_sig"] = _jc_hw_sig()
    save_hw_config()
    return applied


def _jc_hw_sig():
    return (id(engine), engine_state.get("threads"), engine_state.get("hash"), bool(engine_state.get("use_nnue")))


def _jc_reassert_user_hw(opts=None):
    """Re-apply the user's Threads/Hash/Use NNUE ONLY if the engine process was replaced/changed."""
    try:
        if engine is None or engine_state.get("protocol") != "uci":
            return
        if engine_state.get("_hw_sig") == _jc_hw_sig():
            return
        apply_hardware_settings_to_engine()
    except Exception:
        pass


def _boot_initial_engine():
    global engine, proto
    try:
        if engine_state["path"]:
            engine, proto = open_any_chess_engine(engine_state["path"])
        elif DEFAULT_ENGINE_PATH:
            engine_state["path"] = DEFAULT_ENGINE_PATH
            engine, proto = open_any_chess_engine(DEFAULT_ENGINE_PATH)
    except Exception:
        try:
            if DEFAULT_ENGINE_PATH and DEFAULT_ENGINE_PATH != engine_state["path"]:
                engine_state["path"] = DEFAULT_ENGINE_PATH
                engine, proto = open_any_chess_engine(DEFAULT_ENGINE_PATH)
        except Exception:
            pass

    if engine is not None:
        engine_state["protocol"] = proto
        engine_state["real_name"] = _jc_clean_engine_name(engine.id.get("name", "Stockfish"), engine_state.get("preset", "sf19"))
        with engine_lock:
            apply_hardware_settings_to_engine()
    else:
        engine_state["real_name"] = "No Engine Found (Put 32-bit stockfish.exe in engines/)"


def ensure_Engine_Loaded(req_path, req_preset):
    global engine, DEFAULT_ENGINE_PATH
    if not DEFAULT_ENGINE_PATH or not os.path.exists(DEFAULT_ENGINE_PATH):
        DEFAULT_ENGINE_PATH = find_default_engine()

    target_path = req_path.strip() if req_path else ""
    if target_path and not os.path.exists(target_path):
        for base in (APP_DIR, BUNDLE_DIR):
            rel_target = os.path.join(base, target_path)
            if os.path.exists(rel_target):
                target_path = rel_target
                break
    if not target_path or not os.path.exists(target_path):
        target_path = DEFAULT_ENGINE_PATH

    if target_path and (engine is None or target_path != engine_state["path"]):
        try:
            new_eng, new_proto = open_any_chess_engine(target_path)
            if engine is not None:
                try:
                    engine.quit()
                except Exception:
                    pass
            engine = new_eng
            engine_state["path"] = target_path
            engine_state["protocol"] = new_proto
            apply_hardware_settings_to_engine()
        except Exception:
            pass

    if engine is not None:
        if req_preset:
            engine_state["preset"] = req_preset
            engine_state["real_name"] = _jc_clean_engine_name(engine.id.get("name", ""), req_preset)
        else:
            engine_state["real_name"] = _jc_clean_engine_name(engine.id.get("name", ""), engine_state.get("preset", "sf19"))


ELO_CONFIG = {
    "400":  {"skill": 0,  "uci_elo": 400,  "depth": 1,  "multipv": 5, "weights": [10, 20, 25, 25, 20], "random_blunder": 0.40},
    "600":  {"skill": 1,  "uci_elo": 600,  "depth": 2,  "multipv": 5, "weights": [15, 25, 25, 20, 15], "random_blunder": 0.28},
    "850":  {"skill": 3,  "uci_elo": 850,  "depth": 3,  "multipv": 4, "weights": [25, 30, 25, 20],     "random_blunder": 0.18},
    "1000": {"skill": 4,  "uci_elo": 1000, "depth": 4,  "multipv": 4, "weights": [35, 30, 20, 15],     "random_blunder": 0.12},
    "1200": {"skill": 6,  "uci_elo": 1200, "depth": 5,  "multipv": 3, "weights": [45, 35, 20],         "random_blunder": 0.06},
    "1500": {"skill": 9,  "uci_elo": 1500, "depth": 8,  "multipv": 3, "weights": [60, 25, 15],         "random_blunder": 0.03},
    "1800": {"skill": 12, "uci_elo": 1800, "depth": 11, "multipv": 2, "weights": [75, 25],             "random_blunder": 0.0},
    "2000": {"skill": 15, "uci_elo": 2000, "depth": 14, "multipv": 1, "weights": [100],                "random_blunder": 0.0},
    "2300": {"skill": 18, "uci_elo": 2300, "depth": 18, "multipv": 1, "weights": [100],                "random_blunder": 0.0},
    "2500": {"skill": 20, "uci_elo": 2850, "depth": 22, "multipv": 1, "weights": [100],                "random_blunder": 0.0},
    "2800": {"skill": 20, "uci_elo": 3100, "depth": 26, "multipv": 1, "weights": [100],                "random_blunder": 0.0}
}


def score_to_cp_and_winpct(sc):
    if sc.is_mate():
        m = sc.mate()
        cp_val = (10000 - abs(m) * 100) if m > 0 else (-10000 + abs(m) * 100)
        win_pct = 99.5 if m > 0 else 0.5
        text = f"M{m}" if m > 0 else f"-M{abs(m)}"
    else:
        cp_val = sc.score() or 0
        win_pct = 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * cp_val)) - 1.0)
        win_pct = max(1.0, min(99.0, win_pct))
        text = f"{cp_val / 100.0:+.1f}"
    return cp_val, round(win_pct, 1), text


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/ping_johnny', methods=['GET'])
def ping_johnny():
    return jsonify({'status': 'ok', 'app': 'johnny_chess'})


@app.route('/shutdown_server', methods=['POST'])
def shutdown_server():
    def _exit_soon():
        time.sleep(0.35)
        _cleanup_engine()
        _cleanup_chessis_bot()
        os._exit(0)
    threading.Thread(target=_exit_soon, daemon=True).start()
    return jsonify({'status': 'stopping'})


@app.route('/static/boards/<path:filename>')
def serve_board_theme_file(filename):
    direct = os.path.join(BOARDS_DIR, filename.lower())
    if os.path.exists(direct):
        return send_from_directory(BOARDS_DIR, filename.lower())

    base_name = os.path.splitext(filename)[0].lower()
    if os.path.exists(BOARDS_DIR):
        for f in os.listdir(BOARDS_DIR):
            if os.path.splitext(f)[0].lower() == base_name:
                return send_from_directory(BOARDS_DIR, f)
    return send_from_directory(BOARDS_DIR, filename)


# ============================================================================
# DEVICE-SCOPED ARCHIVE (LOCAL JSON + OPTIONAL SUPABASE SYNC)
# ============================================================================
vault_storage_lock = threading.RLock()


def archive_device_id():
    value = request.args.get('device_id') if request.method == 'GET' else request.form.get('device_id')
    if not isinstance(value, str) or not 8 <= len(value) <= 128:
        return None
    if any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in value):
        return None
    return value


def get_local_matches():
    with vault_storage_lock:
        if os.path.exists(LOCAL_MATCHES_FILE):
            with open(LOCAL_MATCHES_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if not isinstance(data, list):
                raise ValueError('Local archive must be a list; refusing to overwrite it.')
            return data
        return []


def save_local_matches(matches_list):
    with vault_storage_lock:
        counts, kept = {}, []
        for item in matches_list:
            owner = item.get('device_id') if isinstance(item, dict) else None
            if isinstance(owner, str) and owner:
                counts[owner] = counts.get(owner, 0) + 1
                if counts[owner] > 60:
                    continue
            kept.append(item)
        folder = os.path.dirname(LOCAL_MATCHES_FILE) or '.'
        os.makedirs(folder, exist_ok=True)
        handle, temp_path = tempfile.mkstemp(prefix='.matches-', suffix='.tmp', dir=folder)
        try:
            with os.fdopen(handle, 'w', encoding='utf-8') as f:
                json.dump(kept, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp_path, LOCAL_MATCHES_FILE)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)


def owned_archive_rows(rows, device_id):
    if not isinstance(rows, list):
        return []
    return [m for m in rows if isinstance(m, dict) and m.get('device_id') == device_id]


def archive_schema_missing(response):
    try:
        error = response.json()
        text = str(error).lower()
        return response.status_code >= 400 and 'device_id' in text and (
            '42703' in text or 'pgrst204' in text or 'does not exist' in text or 'schema cache' in text)
    except Exception:
        return False


def device_archive_matches(device_id):
    cloud = []
    if requests is not None:
        try:
            res = requests.get(
                f'{SUPABASE_URL}/rest/v1/matches', headers=SUPABASE_HEADERS,
                params={'device_id': 'eq.' + device_id, 'select': '*', 'order': 'id.desc', 'limit': 50}, timeout=1.5)
            if res.status_code == 200:
                cloud = owned_archive_rows(res.json(), device_id)
        except Exception:
            pass
    local = [m for m in get_local_matches() if isinstance(m, dict)]  # Shared local archive (Firefox + Pure Native)
    combined, seen_ids, seen_pgns = [], set(), set()
    for match in local + cloud:
        mid = str(match.get('id', ''))
        pgn = (match.get('pgn') or '').strip()
        sig = pgn if len(pgn) > 10 else f"{match.get('date')}_{match.get('white')}_{match.get('black')}"
        if (mid and mid in seen_ids) or sig in seen_pgns:
            continue
        if mid:
            seen_ids.add(mid)
        seen_pgns.add(sig)
        combined.append(match)
    return combined


@app.route('/save_match', methods=['POST'])
def save_match():
    device_id = archive_device_id()
    if not device_id:
        return jsonify({'status': 'error', 'message': 'A valid device_id is required.'}), 400
    match_id = request.form.get('id', '').strip()
    if match_id in ('null', 'undefined', '0'):
        match_id = ''
    user_local_date = request.form.get('date', '').strip() or datetime.now().strftime('%d %b %Y • %I:%M %p')
    match_payload = {
        'device_id': device_id, 'date': user_local_date,
        'white': request.form.get('white', 'White'), 'black': request.form.get('black', 'Black'),
        'result': request.form.get('result', 'Match Over'),
        'w_acc': request.form.get('w_acc', '--%'), 'b_acc': request.form.get('b_acc', '--%'),
        'opening': request.form.get('opening', 'Standard'),
        'pgn': request.form.get('pgn', ''), 'fen': request.form.get('fen', ''), 'analysis_json': request.form.get('analysis_json', '')
    }
    with vault_storage_lock:
        try:
            local = get_local_matches()
        except Exception:
            return jsonify({'status': 'error', 'message': 'Local archive could not be read.'}), 500
        existing = next((m for m in owned_archive_rows(local, device_id)
                         if str(m.get('id')) == match_id), None) if match_id else None
        if match_id and existing is None and any(isinstance(m, dict) and str(m.get('id')) == match_id for m in local):
            return jsonify({'status': 'error', 'message': 'Match not found for this device.'}), 404
        assigned_id = match_id or ('local_' + uuid.uuid4().hex)
        cloud_synced = False
        numeric_id = bool(match_id and match_id.isdigit() and int(match_id) > 0)
        if requests is not None:
            try:
                headers = {**SUPABASE_HEADERS, 'Prefer': 'return=representation'}
                if numeric_id:
                    res = requests.patch(
                        f'{SUPABASE_URL}/rest/v1/matches', headers=headers,
                        params={'id': 'eq.' + match_id, 'device_id': 'eq.' + device_id},
                        json=match_payload, timeout=5)
                    if res.status_code in (200, 204):
                        rows = owned_archive_rows(res.json() if res.text else [], device_id)
                        if rows:
                            assigned_id = str(rows[0]['id'])
                            cloud_synced = True
                        elif existing is None:
                            return jsonify({'status': 'error', 'message': 'Match not found for this device.'}), 404
                    elif existing is None:
                        return jsonify({'status': 'error', 'message': 'Match ownership could not be verified.'}), 503
                else:
                    res = requests.post(f'{SUPABASE_URL}/rest/v1/matches', headers=headers,
                                        json=match_payload, timeout=5)
                    if res.status_code in (200, 201):
                        rows = owned_archive_rows(res.json(), device_id)
                        if rows:
                            assigned_id = str(rows[0]['id'])
                            cloud_synced = True
            except Exception:
                if numeric_id and existing is None:
                    return jsonify({'status': 'error', 'message': 'Match ownership could not be verified.'}), 503
        elif numeric_id and existing is None:
            return jsonify({'status': 'error', 'message': 'Match ownership could not be verified.'}), 503
        if not match_payload.get('analysis_json') and existing and existing.get('analysis_json'):
            match_payload['analysis_json'] = existing.get('analysis_json')
        match_payload['id'] = assigned_id
        local = [m for m in local if not (isinstance(m, dict) and m.get('device_id') == device_id
                 and str(m.get('id')) in {match_id, assigned_id})]
        local.insert(0, match_payload)
        try:
            save_local_matches(local)
        except Exception:
            if not cloud_synced:
                return jsonify({'status': 'error', 'message': 'The match could not be saved.'}), 500
    return jsonify({'status': ('updated' if existing else 'saved') if cloud_synced else 'saved_locally',
                    'id': assigned_id, 'device_id': device_id, 'cloud_synced': cloud_synced})


@app.route('/get_matches', methods=['POST', 'GET'])
def get_matches():
    device_id = archive_device_id()
    if not device_id:
        return jsonify({'matches': []})
    try:
        return jsonify({'matches': device_archive_matches(device_id)})
    except Exception:
        return jsonify({'status': 'error', 'matches': [], 'message': 'Archive unavailable.'}), 500


def delete_device_cloud_matches(device_id, match_id=None):
    if requests is None:
        return True
    params = {'device_id': 'eq.' + device_id}
    if match_id is not None:
        if not match_id.isdigit():
            return True
        params['id'] = 'eq.' + match_id
    try:
        res = requests.delete(f'{SUPABASE_URL}/rest/v1/matches', headers=SUPABASE_HEADERS,
                              params=params, timeout=5)
        return res.status_code in (200, 204) or archive_schema_missing(res)
    except Exception:
        return False


@app.route('/delete_match', methods=['POST'])
def delete_match():
    device_id = archive_device_id()
    if not device_id:
        return jsonify({'status': 'error', 'message': 'A valid device_id is required.'}), 400
    match_id = request.form.get('id', '').strip()
    if not match_id:
        return jsonify({'status': 'error', 'message': 'No match ID provided.'}), 400
    with vault_storage_lock:
        try:
            local = get_local_matches()
            if not delete_device_cloud_matches(device_id, match_id):
                return jsonify({'status': 'error', 'message': 'Cloud deletion was not confirmed. Please retry.'}), 503
            save_local_matches([m for m in local if not (isinstance(m, dict) and
                m.get('device_id') == device_id and str(m.get('id')) == match_id)])
        except Exception:
            return jsonify({'status': 'error', 'message': 'Match deletion failed.'}), 500
    return jsonify({'status': 'deleted'})


@app.route('/delete_all_matches', methods=['POST'])
def delete_all_matches():
    device_id = archive_device_id()
    if not device_id:
        return jsonify({'status': 'error', 'message': 'A valid device_id is required.'}), 400
    with vault_storage_lock:
        try:
            local = get_local_matches()
            if not delete_device_cloud_matches(device_id):
                return jsonify({'status': 'error', 'message': 'Cloud deletion was not confirmed. Please retry.'}), 503
            save_local_matches([m for m in local if not (isinstance(m, dict) and m.get('device_id') == device_id)])
        except Exception:
            return jsonify({'status': 'error', 'message': 'Archive deletion failed.'}), 500
    return jsonify({'status': 'cleared'})


@app.route('/api/export_all_pgn', methods=['GET'])
def export_all_pgn():
    device_id = archive_device_id()
    if not device_id:
        return jsonify({'status': 'success', 'count': 0, 'multi_pgn': ''})
    try:
        matches = device_archive_matches(device_id)
    except Exception:
        return jsonify({'status': 'error', 'count': 0, 'multi_pgn': '', 'message': 'Archive unavailable.'}), 500
    all_pgns = [r.get('pgn', '').strip() for r in matches if r.get('pgn', '').strip()]
    return jsonify({'status': 'success', 'count': len(all_pgns), 'multi_pgn': '\n\n\n'.join(all_pgns)})



# ============================================================================
# CHESSIS MASTER BUNDLE FINAL (VERBATIM chessis_engine.py - ZERO MODIFICATIONS)
# ============================================================================
CHESSIS_BUNDLE_DIR = os.path.join(APP_DIR, "Chessis_Master_Bundle")
if not os.path.isdir(CHESSIS_BUNDLE_DIR):
    CHESSIS_BUNDLE_DIR = os.path.join(BUNDLE_DIR, "Chessis_Master_Bundle")

CHESSIS_ASSETS_DIR = os.path.join(CHESSIS_BUNDLE_DIR, "assets")
CHESSIS_AUDIO_DIR = os.path.join(CHESSIS_BUNDLE_DIR, "audio")
CHESSIS_MANIFEST_PATH = os.path.join(CHESSIS_BUNDLE_DIR, "manifest.json")

if os.path.isdir(CHESSIS_BUNDLE_DIR) and CHESSIS_BUNDLE_DIR not in sys.path:
    sys.path.insert(0, CHESSIS_BUNDLE_DIR)

try:
    from chessis_engine import (
        ChessisBotEngine,
        CHESSIS_BOTS,
        CHESSIS_BOTS_LIST,
        find_stockfish_binary,
        compute_bot_engine_profile,
        detect_device_profile,
        compute_book_delay_ms,
        select_polyglot_book_for_bot,
        query_polyglot_book,
        evaluate_move_tags,
    )
except Exception as _chessis_final_err:
    ChessisBotEngine = None
    CHESSIS_BOTS = {}
    CHESSIS_BOTS_LIST = []
    find_stockfish_binary = None
    compute_bot_engine_profile = None
    detect_device_profile = None
    compute_book_delay_ms = None
    select_polyglot_book_for_bot = None
    query_polyglot_book = None
    evaluate_move_tags = None

chessis_bot_lock = threading.Lock()
_chessis_bot_engine = None
_chessis_manifest_cache = None
_chessis_piece_zip_cache = {}
_chessis_piece_cache_lock = threading.Lock()

CHESSIS_ENGINE_PRESET_FILES = {
    "sf13": "lib_sf13.so",
    "sf18": "lib_sf18.so",
    "sf19": "lib_sf19.so",
}


def _load_chessis_manifest():
    global _chessis_manifest_cache
    if _chessis_manifest_cache is not None:
        return _chessis_manifest_cache
    if os.path.isfile(CHESSIS_MANIFEST_PATH):
        with open(CHESSIS_MANIFEST_PATH, "r", encoding="utf-8") as mf:
            data = json.load(mf)
        for _b in data.get("bots", []):
            try:
                if int(_b.get("elo", 0) or 0) > 3000:
                    _b["elo"] = 3000
            except Exception:
                pass
        _chessis_manifest_cache = data
        return _chessis_manifest_cache
    return {"bots": [], "piece_themes": {}, "audio_packs": {}}


def _cleanup_chessis_bot():
    global _chessis_bot_engine
    with chessis_bot_lock:
        if _chessis_bot_engine is not None:
            try:
                _chessis_bot_engine.close()
            except Exception:
                pass
            _chessis_bot_engine = None


atexit.register(_cleanup_chessis_bot)
if maia_engine is not None:
    atexit.register(maia_engine.close_maia_engine)


def _engine_label_from_path(path_str):
    low = os.path.basename(path_str or "").lower()
    if "sf19" in low:
        return "Stockfish 19"
    if "sf18" in low:
        return "Stockfish 18"
    if "sf13" in low:
        return "Stockfish 13"
    return "Stockfish"


def _is_chessis_sf_alive(eng):
    """Verify the Stockfish subprocess is alive and responds to UCI isready/readyok."""
    if eng is None or eng.sf is None:
        return False
    if eng.sf.poll() is not None:
        return False
    try:
        eng.sf.stdin.write("isready\n")
        eng.sf.stdin.flush()
        while True:
            line = eng.sf.stdout.readline()
            if not line:
                return False
            if "readyok" in line:
                return True
    except Exception:
        return False


def _safe_close_chessis_sf(eng):
    """Close Chessis Stockfish subprocess quietly without writing to an already-dead stdin pipe."""
    if eng is None or eng.sf is None:
        return
    proc = eng.sf
    if proc.poll() is not None:
        for stream in (proc.stdout, proc.stderr, proc.stdin):
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass
        eng.sf = None
        return
    try:
        eng.close()
    except Exception:
        eng.sf = None


def _probe_chessis_sf_can_search(eng):
    """Real 1-ply UCI search probe ('position startpos' + 'go depth 1').
    Catches stripped lib_sf19.so / lib_sf18.so binaries that reply 'readyok'
    but crash immediately on 'go' because external .nnue weight files are absent.
    """
    if not _is_chessis_sf_alive(eng):
        return False
    try:
        eng.sf.stdin.write("position startpos\ngo depth 1\n")
        eng.sf.stdin.flush()
        while True:
            line = eng.sf.stdout.readline()
            if not line:
                return False
            if line.strip().startswith("bestmove"):
                return True
    except Exception:
        return False


def _ensure_chessis_engine_alive(eng, force_fallback=False, safe_threads=2, safe_hash=32):
    """Self-heal dead/BrokenPipeError Stockfish binaries and verify with a real 'go depth 1' probe.
    Priority:
      1. Installed full system/local Stockfish with embedded NNUE (e.g. Termux latest stockfish or Win7 32-bit stockfish.exe)
      2. Bundled classical-capable lib_sf13.so (Use NNUE = false, 100% offline verified)
      3. Bundled lib_sf19.so / lib_sf18.so only if .nnue weights are present and pass search probe
    """
    if eng is None:
        return False
    if not force_fallback and _probe_chessis_sf_can_search(eng):
        return True

    saved_bot_id = eng.bot_id
    is_low_pc = False
    if custom_personality_engine is not None and hasattr(custom_personality_engine, "clamp_safe_engine_resources"):
        safe_threads, safe_hash, meta = custom_personality_engine.clamp_safe_engine_resources(
            safe_threads, safe_hash, dual_engine=True
        )
        is_low_pc = bool(meta.get("low_spec_pc", False))
    else:
        safe_threads = min(int(safe_threads or 2), 2)
        safe_hash = min(int(safe_hash or 32), 32)

    candidates = []
    local_sf = _scan_dir_for_engine(ENGINES_DIR) or find_default_engine()
    if local_sf:
        candidates.append((local_sf, not is_low_pc))
        candidates.append((local_sf, False))
    sys_sf = shutil.which("stockfish")
    if sys_sf and sys_sf != local_sf:
        candidates.append((sys_sf, not is_low_pc))
        candidates.append((sys_sf, False))

    candidates.extend([
        ("lib_sf13.so", False),
        ("lib_sf19.so", True),
        ("lib_sf18.so", True),
    ])

    seen = set()
    for cand_name, cand_nnue in candidates:
        key = (cand_name, cand_nnue)
        if key in seen:
            continue
        seen.add(key)
        try:
            _safe_close_chessis_sf(eng)
            eng.stockfish_path = None
            eng.configure_engine(
                engine_name=cand_name,
                use_nnue=cand_nnue,
                threads=safe_threads,
                hash_mb=safe_hash,
            )
            if _probe_chessis_sf_can_search(eng):
                if saved_bot_id and saved_bot_id in CHESSIS_BOTS:
                    eng.switch_bot(saved_bot_id)
                return True
        except Exception:
            _safe_close_chessis_sf(eng)
            continue
    return False


def _get_or_init_chessis_engine(bot_id=None, dual_engine=False):
    """Initialize or reuse the single managed verbatim ChessisBotEngine with RAM guard
    and real 'go depth 1' verification (prefers latest installed NNUE Stockfish on Termux,
    auto-clamps to 1C/16MB on Win7 32-bit 1GB RAM).
    """
    global _chessis_bot_engine
    if ChessisBotEngine is None:
        raise RuntimeError("Chessis_Master_Bundle/chessis_engine.py could not be imported.")

    requested_id = bot_id if (bot_id and bot_id in CHESSIS_BOTS) else None

    if _chessis_bot_engine is None:
        initial_id = requested_id or (
            "bot_04_natural_mara"
            if "bot_04_natural_mara" in CHESSIS_BOTS
            else (CHESSIS_BOTS_LIST[0]["id"] if CHESSIS_BOTS_LIST else "bot_04_natural_mara")
        )
        # Prefer latest native Stockfish (e.g. Termux /usr/bin/stockfish or engines/stockfish.exe)
        preferred_sf = _scan_dir_for_engine(ENGINES_DIR) or shutil.which("stockfish") or find_default_engine()
        try:
            _chessis_bot_engine = ChessisBotEngine(
                stockfish_path=preferred_sf if preferred_sf else None,
                bot_id=initial_id,
                auto_hardware=True,
            )
        except (OSError, BrokenPipeError, RuntimeError):
            _chessis_bot_engine = ChessisBotEngine(
                bot_id=initial_id,
                auto_hardware=False,
            )
        _t_cap_b, _h_cap_b, _tier_b = _jc_hw_caps()
        safe_t, safe_h = _jc_clamp_hw(
            engine_state.get("threads", getattr(_chessis_bot_engine, "threads", 2)),
            engine_state.get("hash", getattr(_chessis_bot_engine, "hash_mb", 64)),
        )
        if True:
            try:
                _chessis_bot_engine.configure_engine(
                    threads=safe_t,
                    hash_mb=safe_h,
                    use_nnue=(False if _tier_b == "low" else engine_state.get("use_nnue", getattr(_chessis_bot_engine, "use_nnue", True))),
                )
            except (BrokenPipeError, OSError, EOFError, RuntimeError):
                pass
        if not _probe_chessis_sf_can_search(_chessis_bot_engine):
            _ensure_chessis_engine_alive(_chessis_bot_engine, force_fallback=True, safe_threads=2, safe_hash=32)
    else:
        if not _is_chessis_sf_alive(_chessis_bot_engine):
            _ensure_chessis_engine_alive(_chessis_bot_engine, force_fallback=True, safe_threads=2, safe_hash=32)
        if requested_id is not None and _chessis_bot_engine.bot_id != requested_id:
            try:
                _chessis_bot_engine.switch_bot(requested_id)
            except (BrokenPipeError, OSError, EOFError):
                _ensure_chessis_engine_alive(_chessis_bot_engine, force_fallback=True, safe_threads=2, safe_hash=32)
                _chessis_bot_engine.switch_bot(requested_id)

    return _chessis_bot_engine


def _get_manifest_bot(bot_id):
    manifest = _load_chessis_manifest()
    for b in manifest.get("bots", []):
        if b.get("id") == bot_id:
            return b
    return CHESSIS_BOTS.get(bot_id, {})


def _build_hardware_response(eng=None):
    _dt, _dh, _dn, _dtier = _jc_smart_default_hw()
    _smart_ram_mb = int(round(_jc_total_ram_gb() * 1024))
    _smart_cores = max(1, int(os.cpu_count() or 1))
    _smart_rec = {"threads": _dt, "hash_mb": _dh, "use_nnue": _dn, "engine_pref": "lib_sf19.so"}
    if eng is not None:
        hw = dict(eng.hardware_profile or {})
        active = {
            "engine_path": eng.stockfish_path,
            "engine_label": _engine_label_from_path(eng.stockfish_path),
            "threads": eng.threads,
            "hash_mb": eng.hash_mb,
            "use_nnue": eng.use_nnue,
            "depth_override": eng.depth_override,
            "movetime_override": eng.movetime_override,
            "active_bot_id": eng.bot_id,
        }
    else:
        hw = detect_device_profile() if detect_device_profile else {}
        rec = hw.get("recommended", {})
        active = {
            "engine_path": engine_state.get("path") or rec.get("engine_pref", ""),
            "engine_label": engine_state.get("real_name") or _engine_label_from_path(rec.get("engine_pref", "")),
            "threads": engine_state.get("threads", rec.get("threads", 1)),
            "hash_mb": engine_state.get("hash", rec.get("hash_mb", 16)),
            "use_nnue": engine_state.get("use_nnue", rec.get("use_nnue", False)),
            "depth_override": None,
            "movetime_override": None,
            "active_bot_id": None,
        }
    if not isinstance(hw, dict):
        hw = {}
    hw["ram_mb"] = max(int(hw.get("ram_mb") or 0), _smart_ram_mb)
    hw["cores"] = max(int(hw.get("cores") or 0), _smart_cores)
    hw["tier"] = "high" if _dtier in ("high", "xl") else ("mid" if _dtier == "mid" else "low")
    hw["recommended"] = _smart_rec
    active["engine_label"] = _jc_clean_engine_name(active.get("engine_label"), engine_state.get("preset", "sf19")).split("(")[0].strip()
    return {"status": "ok", "hardware": hw, "active_config": active, "maia": (maia_engine.maia_status() if maia_engine is not None else {"available": False})}


def _explain_bot_move(eng, fen_before, uci_move, bot_cfg, prev_uci, opening_en, lang="en"):
    """Localize opening name and summarize move reasoning via eng.explainer."""
    safe_lang = "hi" if str(lang or "en").lower().startswith("hi") else "en"
    opening_loc = opening_en or ""
    if opening_en and getattr(eng, "explainer", None):
        try:
            opening_loc = eng.explainer.translate_opening(opening_en, lang=safe_lang)
        except Exception:
            opening_loc = opening_en

    reasoning = ""
    if evaluate_move_tags and getattr(eng, "explainer", None):
        try:
            purposes, penalties, _ = evaluate_move_tags(
                fen_before, uci_move, bot_cfg["elo"], bot_cfg["style"], prev_uci
            )
            reasoning = eng.explainer.summarize_reasoning(purposes, penalties, lang=safe_lang)
        except Exception:
            reasoning = ""
    return opening_loc, reasoning


@app.route('/bundle/assets/<path:filename>')
def serve_bundle_assets(filename):
    if os.path.isdir(CHESSIS_ASSETS_DIR):
        return send_from_directory(CHESSIS_ASSETS_DIR, filename)
    return ('', 404)


@app.route('/bundle/audio/<path:filename>')
def serve_bundle_audio(filename):
    if os.path.isdir(CHESSIS_AUDIO_DIR):
        return send_from_directory(CHESSIS_AUDIO_DIR, filename)
    return ('', 404)



_CHESSIS_OPENINGS_DB_CACHE = None

def _load_chessis_openings_db():
    """Load real Chessis opening database (moves, ECO, name, games, W%, B%, D%, style)
    from Chessis_Master_Bundle/assets/openings_with_fens.txt, supplemented by eco_openings_full.json."""
    global _CHESSIS_OPENINGS_DB_CACHE
    if _CHESSIS_OPENINGS_DB_CACHE is not None:
        return _CHESSIS_OPENINGS_DB_CACHE

    entries = []
    style_map = {"A": "Aggressive", "D": "Defensive", "N": "Natural"}
    base_dir = os.path.dirname(os.path.abspath(__file__))

    # 1. Authentic Chessis real stats file
    txt_path = os.path.join(base_dir, "Chessis_Master_Bundle", "assets", "openings_with_fens.txt")
    if os.path.exists(txt_path):
        try:
            with open(txt_path, "r", encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    parts = line.split("|")
                    if len(parts) < 8:
                        continue
                    moves = [m for m in parts[0].strip().split() if m]
                    title = parts[1].strip()
                    eco = ""
                    name = title
                    m_eco = re.match(r'^([A-E]\d\d)\s*[:\-]\s*(.+)$', title)
                    if m_eco:
                        eco = m_eco.group(1).upper()
                        name = m_eco.group(2).strip()
                    try:
                        games_cnt = int(parts[3].strip())
                    except Exception:
                        games_cnt = 0
                    try:
                        w_pct = round(float(parts[4].strip()), 1)
                    except Exception:
                        w_pct = 48.0
                    try:
                        b_pct = round(float(parts[5].strip()), 1)
                    except Exception:
                        b_pct = 38.0
                    d_pct = round(max(0.0, 100.0 - w_pct - b_pct), 1)
                    st_code = parts[7].strip().upper()
                    style = style_map.get(st_code, "Natural")
                    entries.append({
                        "eco": eco,
                        "name": name,
                        "moves": moves,
                        "games": games_cnt,
                        "stats": {"w": w_pct, "d": d_pct, "b": b_pct},
                        "style": style,
                        "source": "chessis_db"
                    })
        except Exception:
            pass

    # 2. Secondary fallback: eco_openings_full.json
    json_path = os.path.join(base_dir, "eco_openings_full.json")
    if os.path.exists(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, list):
                for row in raw:
                    if isinstance(row, list) and len(row) >= 3:
                        eco = str(row[0] or "").strip().upper()
                        name = str(row[1] or "").strip()
                        moves = [m for m in str(row[2] or "").strip().split() if m]
                        low = name.lower()
                        if any(k in low for k in ("gambit", "attack", "sharp", "sicilian", "dragon")):
                            st = "Aggressive"
                            w_p, d_p, b_p = 51.2, 8.6, 40.2
                        elif any(k in low for k in ("french", "caro-kann", "slav", "berlin", "london", "defense")):
                            st = "Defensive"
                            w_p, d_p, b_p = 44.8, 19.4, 35.8
                        else:
                            st = "Natural"
                            w_p, d_p, b_p = 48.0, 16.5, 35.5
                        entries.append({
                            "eco": eco,
                            "name": name,
                            "moves": moves,
                            "games": 0,
                            "stats": {"w": w_p, "d": d_p, "b": b_p},
                            "style": st,
                            "source": "eco_db"
                        })
        except Exception:
            pass

    _CHESSIS_OPENINGS_DB_CACHE = entries
    return entries


@app.route('/api/opening-preview', methods=['POST'])
def api_opening_preview():
    payload = request.get_json(silent=True) or request.form or {}
    opening_text = str(payload.get("opening_text") or "").strip()
    history_san = payload.get("history_san") or []
    if isinstance(history_san, str):
        try:
            history_san = json.loads(history_san)
        except Exception:
            history_san = [s for s in history_san.split() if s.strip()]
    history_san = [str(s).strip() for s in history_san if str(s).strip()]

    entries = _load_chessis_openings_db()
    matched = None

    # 1. Exact/strong match by ECO + Opening Name (preferring real chessis_db entries with games > 0)
    if opening_text and "starting position" not in opening_text.lower():
        clean_txt = opening_text.strip()
        eco_q = ""
        name_q = clean_txt
        m_eco = re.match(r'^([A-E]\d\d)\s*[:\-]\s*(.+)$', clean_txt)
        if m_eco:
            eco_q = m_eco.group(1).upper()
            name_q = m_eco.group(2).strip()
        name_low = name_q.lower()

        best_score = -1
        for item in entries:
            nl = item["name"].lower()
            score = 0
            if nl == name_low:
                score += 120
            elif name_low in nl or nl in name_low:
                score += 65
            if eco_q and item["eco"] == eco_q:
                score += 35
            if score > 0:
                if item["source"] == "chessis_db":
                    score += 30
                    if item["games"] > 100:
                        score += 10
                if history_san:
                    pref = 0
                    for a, b in zip(history_san, item["moves"]):
                        if a == b:
                            pref += 1
                        else:
                            break
                    score += pref * 9
                if score > best_score and score >= 65:
                    best_score = score
                    matched = item

    # 2. Fallback: longest prefix match against history_san (preferring chessis_db)
    if matched is None and history_san:
        best_rank = (-1, -1)
        for item in entries:
            mvs = item["moves"]
            if mvs and len(mvs) <= len(history_san) and mvs == history_san[:len(mvs)]:
                rank = (len(mvs), 1 if item["source"] == "chessis_db" else 0, item["games"])
                if rank > best_rank:
                    best_rank = rank
                    matched = item

    if matched is None:
        if history_san:
            eco = "A00"
            name = opening_text or "Current Opening Line"
            moves = history_san[:16]
            style = "Natural"
            stats = {"w": 48.0, "d": 16.0, "b": 36.0}
            games_cnt = 0
        else:
            eco = "A00"
            name = "Starting Position"
            moves = []
            style = "Natural"
            stats = {"w": 52.0, "d": 10.0, "b": 38.0}
            games_cnt = 0
    else:
        eco = matched["eco"]
        name = matched["name"]
        moves = matched["moves"]
        style = matched["style"]
        stats = matched["stats"]
        games_cnt = matched["games"]

    board = chess.Board()
    fens = [board.fen()]
    valid_moves = []
    for san in moves:
        try:
            mv = board.parse_san(san)
            board.push(mv)
            valid_moves.append(san)
            fens.append(board.fen())
        except Exception:
            break

    return jsonify({
        "eco": eco,
        "name": name,
        "moves_san": valid_moves,
        "fens": fens,
        "style": style,
        "stats": stats,
        "games": games_cnt
    })



def _build_maia_roster():
    if maia_engine is None:
        return []
    st = maia_engine.maia_status()
    if not st.get("available"):
        return []
    avatars = [
        "bots/bot-02-luna.svg", "bots/bot-03-theo.svg", "bots/bot-04-mara.svg",
        "bots/bot-05-idris.svg", "bots/bot-06-yuki.svg", "bots/bot-07-dane.svg",
        "bots/bot-08-zara.svg", "bots/bot-09-anton.svg", "bots/bot-10-nikola-rs.svg",
    ]
    roster = []
    for idx, elo in enumerate(st.get("weights_elos") or []):
        roster.append({
            "id": f"maia_{elo}",
            "index": 35 + idx,
            "name": f"Maia {elo}",
            "elo": int(elo),
            "style": "natural",
            "tier": "maia",
            "flag": "🧠",
            "svg": avatars[idx % len(avatars)],
            "full_strength": False,
            "is_maia": True,
        })
    return roster


def _resolve_bot_entry(bot_id):
    if bot_id and str(bot_id).startswith("maia_"):
        for mb in _build_maia_roster():
            if mb["id"] == bot_id:
                return mb
    return CHESSIS_BOTS.get(bot_id)


def _is_position_tactical_for_clock(board):
    try:
        if board.is_check():
            return True
        caps = 0
        checks = 0
        for mv in board.legal_moves:
            if board.is_capture(mv):
                caps += 1
            if board.gives_check(mv):
                checks += 1
            if caps >= 4 or checks >= 2:
                return True
    except Exception:
        pass
    return False


def _compute_human_time_plan_ms(remaining_ms, increment_ms, is_infinite, slider_ms, time_mgmt_mode="human_smart", is_book=False, is_tactical=False, ply=0):
    mode = str(time_mgmt_mode or "human_smart").strip().lower()
    base = max(250, min(5000, int(slider_ms or 1500)))

    if mode == "fast":
        target = random.randint(240, 420)
        if not is_infinite and remaining_ms is not None and remaining_ms <= 15000:
            target = min(target, max(90, int(remaining_ms // 45)))
        return target

    if not is_infinite and remaining_ms is not None and remaining_ms > 0:
        inc = max(0, int(increment_ms or 0))
        rem = max(500, int(remaining_ms))
        if rem <= 5000:
            return max(80, min(160, rem // 25 + inc // 2))
        if rem <= 15000:
            return max(120, min(320, rem // 40 + int(inc * 0.50)))
        if rem <= 35000:
            base = min(base, max(240, min(680, rem // 45 + int(inc * 0.65))))
        elif rem <= 70000:
            base = min(base, max(350, min(950, int(rem / 65.0 + inc * 0.70))))
        else:
            max_safe = max(base, min(4200, int(rem / 85.0 + inc * 0.85)))
            base = min(base, max_safe)

    if mode == "strict_slider":
        return int(round(base * random.uniform(0.94, 1.06)))

    if is_book:
        mult = random.uniform(0.50, 0.72) if ply <= 6 else random.uniform(0.62, 0.85)
    elif is_tactical:
        mult = random.uniform(1.20, 1.65)
    elif ply <= 16:
        mult = random.uniform(0.85, 1.12)
    else:
        mult = random.uniform(0.92, 1.28)

    cap_hi = 4500 if is_infinite else (min(4200, int(remaining_ms * 0.08)) if remaining_ms else 3500)
    return max(160, min(cap_hi, int(round(base * mult))))


def _compute_clock_budget_ms(remaining_ms, increment_ms, is_infinite, slider_ms):
    if is_infinite or remaining_ms is None or remaining_ms <= 0:
        return None
    return _compute_human_time_plan_ms(remaining_ms, increment_ms, False, slider_ms, "human_smart", False, False, 18)


@app.route('/api/maia-status', methods=['GET'])
def api_maia_status():
    if maia_engine is None:
        return jsonify({"available": False, "reason": "maia_engine module not loaded"})
    return jsonify(maia_engine.maia_status())

@app.route('/api/books-status', methods=['GET'])
def api_books_status():
    if polyglot_book_manager is None:
        return jsonify({"count": 0, "books": []})
    return jsonify(polyglot_book_manager.book_inventory_summary())


@app.route('/api/manifest', methods=['GET'])
def api_chessis_manifest():
    data = dict(_load_chessis_manifest())
    st = maia_engine.maia_status() if maia_engine is not None else {"available": False}
    data["maia_available"] = bool(st.get("available"))
    data["maia_status"] = st
    return jsonify(data)


@app.route('/api/hardware', methods=['GET'])
def api_chessis_hardware():
    with chessis_bot_lock:
        eng = _chessis_bot_engine
    return jsonify(_build_hardware_response(eng))


@app.route('/api/engine-config', methods=['POST'])
def api_chessis_engine_config():
    payload = request.get_json(silent=True) or request.form.to_dict() or {}
    req_bot_id = payload.get("bot_id") or None
    dual_engine = bool(payload.get("dual_engine", False)) or (engine is not None)
    recovered_from_oom = False
    mem_meta = {}
    try:
        with chessis_bot_lock:
            eng = _get_or_init_chessis_engine(req_bot_id, dual_engine=dual_engine)
            if payload.get("auto_hardware") is True:
                rec = eng.hardware_profile.get("recommended", {})
                req_t, req_h, req_nnue, _ = _jc_smart_default_hw()
                eng_name = shutil.which("stockfish") or _scan_dir_for_engine(ENGINES_DIR) or rec.get("engine_pref")
                depth_ov = 0
                mt_ov = 0
            else:
                raw_eng = payload.get("engine_name")
                eng_name = CHESSIS_ENGINE_PRESET_FILES.get(str(raw_eng).lower(), raw_eng) if raw_eng else None
                if eng_name == "auto":
                    eng_name = shutil.which("stockfish") or _scan_dir_for_engine(ENGINES_DIR) or eng.hardware_profile.get("recommended", {}).get("engine_pref")
                req_t = payload.get("threads", getattr(eng, "threads", 2))
                req_h = payload.get("hash_mb", getattr(eng, "hash_mb", 32))
                req_nnue = payload.get("use_nnue")
                depth_ov = payload.get("depth_override")
                mt_ov = payload.get("movetime_override")

            _t_cap_c, _h_cap_c, _tier_c = _jc_hw_caps()
            safe_t, safe_h = _jc_clamp_hw(req_t, req_h)
            mem_meta = {"tier": _tier_c, "max_threads": _t_cap_c, "max_hash_mb": _h_cap_c, "low_spec_pc": (_tier_c == "low")}
            if _tier_c == "low":
                req_nnue = False
            engine_state["threads"] = safe_t
            engine_state["hash"] = safe_h
            if req_nnue is not None:
                engine_state["use_nnue"] = bool(req_nnue)
            save_hw_config()

            try:
                eng.configure_engine(
                    engine_name=eng_name,
                    threads=safe_t,
                    hash_mb=safe_h,
                    use_nnue=req_nnue,
                    depth_override=depth_ov,
                    movetime_override=mt_ov,
                )
                if not _probe_chessis_sf_can_search(eng):
                    raise BrokenPipeError("Engine failed search probe (missing .nnue or OOM)")
            except (BrokenPipeError, OSError, EOFError, RuntimeError):
                recovered_from_oom = True
                _ensure_chessis_engine_alive(eng, force_fallback=True, safe_threads=2, safe_hash=32)

            resp = _build_hardware_response(eng)
            resp["memory_guard"] = mem_meta
            resp["recovered_from_oom"] = recovered_from_oom
        return jsonify(resp)
    except Exception as exc:
        return jsonify({"status": "error", "error": str(exc)}), 500


@app.route('/api/piece/<theme>/<piece_code>')
def api_chessis_piece(theme, piece_code):
    """Serve piece SVGs/PNGs directly from assets/pieces/<theme>.zip using manifest.json naming/ext."""
    safe_theme = os.path.basename(theme)
    code_clean = os.path.splitext(os.path.basename(piece_code))[0]
    if len(code_clean) != 2 or code_clean[0].lower() not in ("w", "b") or code_clean[1].lower() not in ("k", "q", "r", "b", "n", "p"):
        return ('', 404)

    manifest = _load_chessis_manifest()
    piece_themes_map = manifest.get("piece_themes", {})
    theme_info = piece_themes_map.get(safe_theme)
    if not theme_info:
        for fb in ("cburnett", "chessis", "merida"):
            if fb in piece_themes_map:
                safe_theme = fb
                theme_info = piece_themes_map[fb]
                break
    if not theme_info:
        return ('', 404)

    naming = theme_info.get("naming", "lower")
    ext = theme_info.get("ext", "svg").lower()
    if naming == "mixed":
        target_name = f"{code_clean[0].lower()}{code_clean[1].upper()}.{ext}"
    else:
        target_name = f"{code_clean.lower()}.{ext}"

    mime = "image/png" if ext == "png" else "image/svg+xml"
    zip_rel = theme_info.get("zip", f"assets/pieces/{safe_theme}.zip")
    zip_path = os.path.join(CHESSIS_BUNDLE_DIR, zip_rel)

    with _chessis_piece_cache_lock:
        theme_cache = _chessis_piece_zip_cache.get(safe_theme)
        if theme_cache is None:
            theme_cache = {}
            if os.path.isfile(zip_path):
                with zipfile.ZipFile(zip_path, "r") as zf:
                    for member in zf.namelist():
                        base = os.path.basename(member)
                        if base:
                            theme_cache[base] = zf.read(member)
                            theme_cache[base.lower()] = theme_cache[base]
            _chessis_piece_zip_cache[safe_theme] = theme_cache

    data = theme_cache.get(target_name) or theme_cache.get(target_name.lower())
    if data is not None:
        resp = Response(data, mimetype=mime)
        resp.headers["Cache-Control"] = "public, max-age=86400"
        return resp
    return ('', 404)


@app.route('/api/new-game', methods=['POST'])
def api_chessis_new_game():
    payload = request.get_json(silent=True) or request.form or {}
    bot_id = payload.get("bot_id") or None
    try:
        with chessis_bot_lock:
            maia_bot = _resolve_bot_entry(bot_id) if (bot_id and str(bot_id).startswith("maia_")) else None
            eng = _get_or_init_chessis_engine(None if maia_bot else bot_id)
            if bot_id and bot_id in CHESSIS_BOTS:
                eng.switch_bot(bot_id)
            eng.new_game()
            if polyglot_book_manager is not None:
                polyglot_book_manager.reset_game_book_selection()
            if gm_openings_repertoire is not None:
                gm_openings_repertoire.reset_game_opening_target()
            bot_meta = maia_bot if maia_bot else _get_manifest_bot(eng.bot_id)
            profile = compute_bot_engine_profile(CHESSIS_BOTS[eng.bot_id]) if compute_bot_engine_profile else {}
            hw_resp = _build_hardware_response(eng)
        return jsonify({
            "status": "ok",
            "bot": bot_meta,
            "engine_profile": profile,
            "hardware": hw_resp["hardware"],
            "active_config": hw_resp["active_config"],
        })
    except Exception as exc:
        return jsonify({"status": "error", "error": str(exc)}), 500



def _apply_rookie_humanizer(board, chosen_move, bot_cfg):
    """For sub-1000 rookie bots (Kanya 400, Min-jun 550, Ren 650, Youssef 850, Bea 950),
    Stockfish's UCI_Elo floor is 1320 so even Skill Level 0 plays too accurately.
    This adds authentic beginner-level inaccuracies/blunders scaled strictly by bot ELO."""
    if not isinstance(bot_cfg, dict):
        return chosen_move
    elo = int(bot_cfg.get("elo", 1500) or 1500)
    if elo > 950:
        return chosen_move

    legal = list(board.legal_moves)
    if len(legal) <= 1:
        return chosen_move

    # Probability of replacing Stockfish's 1320-floor move with a beginner-like move
    if elo <= 450:
        mistake_prob = 0.48
    elif elo <= 600:
        mistake_prob = 0.34
    elif elo <= 750:
        mistake_prob = 0.24
    else:
        mistake_prob = 0.14

    if random.random() > mistake_prob:
        return chosen_move

    # Pick a realistic non-best beginner move (prefer quiet/pawn/loose moves, avoid immediate checkmate-in-1 if obvious)
    alt = [m for m in legal if m != chosen_move]
    if not alt:
        return chosen_move
    quiet = [m for m in alt if not board.is_capture(m) and not board.gives_check(m)]
    pool = quiet if (quiet and random.random() < 0.72) else alt
    return random.choice(pool)




def _apply_personality_contempt(board, chosen_move, bot_cfg):
    """Pillar 3 Contempt: Aggressive bots (<2500) avoid premature repetition draws if a strong non-repeating move exists."""
    try:
        style = str(bot_cfg.get("style", "natural")).lower()
        elo = int(bot_cfg.get("elo", 1500) or 1500)
        if style != "aggressive" or elo >= 2500 or chosen_move is None:
            return chosen_move
        b_test = board.copy(stack=True)
        b_test.push(chosen_move)
        if b_test.is_repetition(2) or b_test.can_claim_threefold_repetition():
            # Pick a sharp attacking alternative (check or capture) that doesn't repeat
            alts = []
            for mv in board.legal_moves:
                if mv == chosen_move:
                    continue
                bt = board.copy(stack=True)
                bt.push(mv)
                if bt.is_repetition(2):
                    continue
                score = 0
                if board.is_capture(mv):
                    score += 3
                if bt.is_check():
                    score += 4
                alts.append((score, mv))
            if alts:
                alts.sort(key=lambda x: x[0], reverse=True)
                if alts[0][0] >= 3:
                    return alts[0][1]
    except Exception:
        pass
    return chosen_move


def _compute_position_complexity_ms(board, base_ms=0):
    """Pillar 4 Human Feel: Sharp tactical positions (many captures/checks) get subtle natural think pacing."""
    try:
        caps = 0
        checks = 0
        for mv in board.legal_moves:
            if board.is_capture(mv):
                caps += 1
            if board.gives_check(mv):
                checks += 1
        tactical = caps + checks * 2
        if tactical >= 10:
            return max(base_ms, 1400)
        if tactical >= 5:
            return max(base_ms, 950)
    except Exception:
        pass
    return base_ms


def _build_uci_position_cmd(fen, history_san=None):
    # Reconstruct full move history so Stockfish natively knows every repeated position!
    if history_san and isinstance(history_san, list):
        try:
            b = chess.Board()
            uci_moves = []
            for san in history_san:
                mv = b.parse_san(str(san).strip())
                uci_moves.append(mv.uci())
                b.push(mv)
            if b.fen().split(" ")[:2] == str(fen).strip().split(" ")[:2]:
                return "position startpos moves " + " ".join(uci_moves)
        except Exception:
            pass
    return f"position fen {fen}"


def _query_chessis_sf_multipv(
    eng,
    fen,
    multipv=1,
    depth=12,
    movetime_ms=800,
    full_strength=True,
    skill_level=20,
    limit_strength=False,
    uci_elo=2850,
    history_san=None,
):
    """Query verbatim ChessisBotEngine Stockfish subprocess in Multi-PV mode with automatic
    BrokenPipeError / OOM respawn (2C/32MB) and single clean retry.
    """
    for attempt in range(2):
        if not _is_chessis_sf_alive(eng):
            _ensure_chessis_engine_alive(eng, force_fallback=True, safe_threads=2, safe_hash=32)
        try:
            opts = getattr(eng, "uci_options_supported", set()) or set()
            if "multipv" in opts:
                eng._send(f"setoption name MultiPV value {max(1, int(multipv))}")
            if full_strength:
                if "skill level" in opts:
                    eng._send("setoption name Skill Level value 20")
                if "uci_limitstrength" in opts:
                    eng._send("setoption name UCI_LimitStrength value false")
            else:
                if "skill level" in opts:
                    eng._send(f"setoption name Skill Level value {int(skill_level)}")
                if "uci_limitstrength" in opts:
                    eng._send(f"setoption name UCI_LimitStrength value {'true' if limit_strength else 'false'}")
                if limit_strength and "uci_elo" in opts:
                    eng._send(f"setoption name UCI_Elo value {int(uci_elo)}")

            eng._send("isready")
            eng._wait_for("readyok")
            eng._send(_build_uci_position_cmd(fen, history_san))
            eng._send(f"go depth {int(depth)} movetime {int(movetime_ms)}")

            pv_map = {}
            best_fallback = None
            while True:
                line = eng.sf.stdout.readline()
                if not line:
                    raise BrokenPipeError("Stockfish stdout closed unexpectedly (OOM/BrokenPipe)")
                s = line.strip()
                if s.startswith("info ") and " pv " in s:
                    parts = s.split()
                    pv_idx = int(parts[parts.index("multipv") + 1]) if "multipv" in parts else 1
                    mv_uci = parts[parts.index("pv") + 1]
                    cp = 0
                    if "score" in parts:
                        si = parts.index("score")
                        if si + 2 < len(parts):
                            if parts[si + 1] == "cp":
                                cp = int(parts[si + 2])
                            elif parts[si + 1] == "mate":
                                m = int(parts[si + 2])
                                cp = (100000 - abs(m) * 100) if m > 0 else (-100000 + abs(m) * 100)
                    pv_map[pv_idx] = (mv_uci, cp)
                elif s.startswith("bestmove"):
                    toks = s.split()
                    if len(toks) >= 2 and toks[1] != "(none)":
                        best_fallback = toks[1]
                    break

            ordered = [pv_map[k] for k in sorted(pv_map.keys())]
            if not ordered and best_fallback:
                ordered = [(best_fallback, 0)]
            return ordered
        except (BrokenPipeError, OSError, EOFError, RuntimeError):
            if attempt == 0:
                _ensure_chessis_engine_alive(eng, force_fallback=True, safe_threads=2, safe_hash=32)
            else:
                raise
    return []


def _sanity_check_gm_book_move(eng, board, cand_move, max_loss_cp=25):
    """Strict Stockfish depth-12 / <=900ms sanity check for 3000+ / full_strength bots
    (Kasimir 3300): rejects ANY book move that loses > max_loss_cp cp vs Stockfish #1
    so Kasimir NEVER plays an opening blunder or dubious sideline (e.g. 10. Ng5??).
    """
    try:
        ref = _query_chessis_sf_multipv(
            eng, board.fen(), multipv=2, depth=12, movetime_ms=650, full_strength=True
        )
        if not ref:
            return False
        best_cp = ref[0][1]
        cand_uci = cand_move.uci()
        for uci, cp in ref:
            if uci == cand_uci:
                return (best_cp - cp) <= max_loss_cp
        b_next = board.copy(stack=False)
        b_next.push(cand_move)
        after = _query_chessis_sf_multipv(
            eng, b_next.fen(), multipv=1, depth=11, movetime_ms=350, full_strength=True
        )
        if not after:
            return False
        cand_cp = -after[0][1]
        return (best_cp - cand_cp) <= max_loss_cp
    except Exception:
        return False


def _query_gm_polyglot_move(fen, bot_cfg, max_plies, current_ply, history_san, recent_keys=None, eng=None):
    """High-ELO GM book lookup:
    - 2700+ / full_strength (Kasimir 3300): komodo.bin ONLY, exit early at ply 8,
      strict <= 25 cp Stockfish Depth-12 sanity check on every book move from ply 2+.
    - 2200–2699: Elo2400.bin allowed ONLY up to ply 4; after ply 4 strictly komodo.bin.
    """
    elo = int(bot_cfg.get("elo", 2500) or 2500)
    is_super_gm = bool(bot_cfg.get("full_strength")) or elo >= 2700
    eff_max = min(max_plies, 8) if is_super_gm else max_plies
    if current_ply >= eff_max:
        return None
    try:
        from chess import polyglot as _polyglot
        board = chess.Board(fen)
        books_dir = os.path.join(CHESSIS_BUNDLE_DIR, "assets", "books")
        if not os.path.isdir(books_dir):
            return None

        if is_super_gm:
            book_order = ["komodo.bin"]
        elif current_ply <= 4:
            book_order = ["komodo.bin", "Elo2400.bin"]
        else:
            book_order = ["komodo.bin"]

        for bk in book_order:
            bpath = os.path.join(books_dir, bk)
            if not os.path.isfile(bpath):
                continue
            with _polyglot.open_reader(bpath) as reader:
                entries = sorted(list(reader.find_all(board)), key=lambda e: e.weight, reverse=True)
            if not entries:
                continue
            top_w = entries[0].weight
            min_ratio = 0.30 if is_super_gm else 0.15
            min_w = max(1, int(top_w * min_ratio))
            good = [e for e in entries if e.weight >= min_w and e.move in board.legal_moves]
            if is_super_gm:
                good = good[:2]
            if not good:
                good = [e for e in entries if e.move in board.legal_moves][:2]
            if not good:
                continue
            if recent_keys and current_ply <= 2 and len(good) > 1:
                non_rep = [
                    e for e in good
                    if (" ".join(list(history_san) + [board.san(e.move)])) not in recent_keys
                ]
                if non_rep:
                    good = non_rep
            weights = [max(1, int(e.weight)) for e in good]
            chosen = random.choices(good, weights=weights, k=1)[0]

            if (elo >= 3000 or bool(bot_cfg.get("full_strength"))) and eng is not None and current_ply >= 2:
                if not _sanity_check_gm_book_move(eng, board, chosen.move):
                    return None
            return chosen.move.uci()
    except Exception:
        return None
    return None


@app.route('/api/bot-move', methods=['POST'])
def api_chessis_bot_move():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        payload = request.form.to_dict() if request.form else {}

    fen = payload.get("fen")
    history_san = payload.get("history_san") or []
    if isinstance(history_san, str):
        try:
            history_san = json.loads(history_san)
        except Exception:
            history_san = [s for s in history_san.split() if s.strip()]
    bot_id = payload.get("bot_id") or None
    bot_side = payload.get("bot_side", "")
    lang = payload.get("lang", "en")
    opening_mode = str(payload.get("opening_mode") or "variety").strip().lower()
    dual_engine = bool(payload.get("dual_engine", False))
    user_think_ms = payload.get("user_think_ms")
    if user_think_ms is not None:
        try:
            user_think_ms = int(user_think_ms)
        except Exception:
            user_think_ms = None
    req_think_ms = payload.get("think_time_ms")
    try:
        req_think_ms = int(float(req_think_ms)) if req_think_ms is not None else None
    except Exception:
        req_think_ms = None
    req_depth = payload.get("depth")
    try:
        req_depth = int(float(req_depth)) if req_depth is not None else None
    except Exception:
        req_depth = None

    if not fen:
        return jsonify({"error": "Missing FEN"}), 400

    try:
        board = chess.Board(fen)
    except Exception as exc:
        return jsonify({"error": f"Invalid FEN: {exc}"}), 400

    if board.is_game_over():
        return jsonify({"move_uci": None, "move_san": None, "opening_name": None, "source": None, "delay_ms": 0, "game_over": True})

    if not bot_side:
        bot_side = "WHITE" if board.turn == chess.WHITE else "BLACK"
    else:
        bot_side = "WHITE" if str(bot_side).strip().upper() in ("W", "WHITE") else "BLACK"

    rem_raw = payload.get("remaining_ms")
    try:
        remaining_ms = int(float(rem_raw)) if rem_raw is not None else None
    except Exception:
        remaining_ms = None
    inc_raw = payload.get("increment_ms")
    try:
        increment_ms = int(float(inc_raw)) if inc_raw is not None else 0
    except Exception:
        increment_ms = 0
    is_infinite = bool(payload.get("is_infinite", True))
    time_mgmt_mode = str(payload.get("time_mgmt_mode") or "human_smart").strip().lower()
    clock_budget_ms = _compute_clock_budget_ms(remaining_ms, increment_ms, is_infinite, req_think_ms)
    slider_ms = clock_budget_ms if clock_budget_ms is not None else (req_think_ms or user_think_ms)

    try:
        with chessis_bot_lock:
            eng = _get_or_init_chessis_engine(bot_id, dual_engine=dual_engine)
            if bot_id and bot_id in CHESSIS_BOTS and eng.bot_id != bot_id:
                try:
                    eng.switch_bot(bot_id)
                except (BrokenPipeError, OSError, EOFError):
                    _ensure_chessis_engine_alive(eng, force_fallback=True, safe_threads=2, safe_hash=32)
                    eng.switch_bot(bot_id)

            maia_direct = _resolve_bot_entry(bot_id) if (bot_id and str(bot_id).startswith("maia_")) else None
            bot_cfg = maia_direct if maia_direct else CHESSIS_BOTS[eng.bot_id]
            bot_meta = maia_direct if maia_direct else _get_manifest_bot(eng.bot_id)
            profile = compute_bot_engine_profile(bot_cfg) if compute_bot_engine_profile else {}
            max_book_plies = int(profile.get("max_book_plies", 12))
            bot_elo_num = int(bot_cfg.get("elo", 1500) or 1500)
            if bot_elo_num <= 500:
                max_book_plies = min(max_book_plies, 1)
            elif bot_elo_num <= 700:
                max_book_plies = min(max_book_plies, 2)
            elif bot_elo_num <= 950:
                max_book_plies = min(max_book_plies, 3)
            elif bool(bot_cfg.get("is_maia")):
                max_book_plies = min(max_book_plies, 2)
            elif bool(bot_cfg.get("full_strength")) or bot_elo_num >= 2700:
                max_book_plies = min(max_book_plies, 8)

            current_ply = len(history_san)
            prev_uci = getattr(eng, "prev_bot_uci", None)
            skip_book = (opening_mode == "exact" and bool(bot_cfg.get("full_strength")))
            is_gm_tier = bool(bot_cfg.get("full_strength")) or bot_elo_num >= 2400

            def _make_book_response(book_move, opening_en, book_type, book_meta=None):
                canonical_san = board.san(book_move)
                opening_loc, reasoning = _explain_bot_move(
                    eng, fen, book_move.uci(), bot_cfg, prev_uci, opening_en, lang
                )
                if isinstance(book_meta, dict) and book_meta.get("book_file"):
                    bk_tag = f"{book_meta['book_file']} ({book_meta.get('freq_pct', 0)}% theory)"
                    reasoning = f"{bk_tag} • {reasoning}" if reasoning else bk_tag
                chat_rx = (
                    custom_personality_engine.generate_bot_chat_reaction(board, book_move, bot_cfg, source="book")
                    if custom_personality_engine is not None else None
                )
                eng.prev_bot_uci = book_move.uci()
                if custom_personality_engine is not None and hasattr(custom_personality_engine, "compute_dynamic_think_delay_ms"):
                    delay_ms = custom_personality_engine.compute_dynamic_think_delay_ms(
                        board, book_move, "book", user_think_ms=slider_ms
                    )
                else:
                    delay_ms = compute_book_delay_ms(slider_ms) if compute_book_delay_ms else 950
                delay_ms = _compute_human_time_plan_ms(
                    remaining_ms, increment_ms, is_infinite, req_think_ms or user_think_ms or 1500,
                    time_mgmt_mode=time_mgmt_mode, is_book=True, is_tactical=False, ply=current_ply
                )
                return jsonify({
                    "move_uci": book_move.uci(),
                    "engine_proof": "Opening Book",
                    "move_san": canonical_san,
                    "opening_name": opening_en or None,
                    "opening_name_localized": opening_loc or None,
                    "reasoning": reasoning,
                    "chat": chat_rx,
                    "source": "book",
                    "book_type": book_type,
                    "delay_ms": delay_ms,
                    "bot": bot_meta,
                })

            # Stage 1: REAL Polyglot (.bin) Opening Book Phase (Style-Mapped + Anti-Repeat + Zero Hardcoding)
            if not skip_book and current_ply < max_book_plies:
                if polyglot_book_manager is not None and bot_elo_num >= 1050:
                    _sc_cap = 70 if opening_mode == "variety" else 25
                    _sc_fn = (lambda b_chk, mv_chk: _sanity_check_gm_book_move(eng, b_chk, mv_chk, max_loss_cp=_sc_cap)) if (is_gm_tier or bot_elo_num >= 2600) else None
                    real_mv, real_bk, real_meta = polyglot_book_manager.pick_real_polyglot_move(
                        board=board,
                        bot_cfg=bot_cfg,
                        history_san=list(history_san),
                        max_plies=max_book_plies,
                        opening_mode=opening_mode,
                        sanity_check_fn=_sc_fn,
                    )
                    if real_mv is not None and real_mv in board.legal_moves:
                        canonical_san = board.san(real_mv)
                        opening_en = eng.lookup_opening_name(list(history_san) + [canonical_san]) or ""
                        return _make_book_response(real_mv, opening_en, f"polyglot:{real_bk}", book_meta=real_meta)

                if bot_elo_num < 2500 and not bot_cfg.get("full_strength"):
                    san, opening_name = eng.get_opening_san(history_san, bot_side)
                    if san:
                        try:
                            book_move = board.parse_san(san)
                            if book_move in board.legal_moves:
                                canonical_san = board.san(book_move)
                                opening_en = opening_name or eng.lookup_opening_name(list(history_san) + [canonical_san]) or ""
                                return _make_book_response(book_move, opening_en, "repertoire")
                        except Exception:
                            pass

            # Stage 2M (Maia-1 Neural Human-Like Bots): 1050-1950 ELO on 64-bit / Termux
            chosen_move = None
            eval_cp = None
            search_engine_used = "stockfish_nnue"
            personality_used = str(bot_cfg.get("style", "natural"))
            if (
                maia_engine is not None
                and 1050 <= bot_elo_num <= 1550
                and not bool(bot_cfg.get("full_strength"))
            ):
                try:
                    m_mv, maia_elo = maia_engine.pick_maia_move(board, bot_elo_num)
                    if m_mv is not None and m_mv in board.legal_moves:
                        chosen_move = m_mv
                        search_engine_used = f"maia_{maia_elo}"
                except Exception:
                    chosen_move = None

            # Stage 2A (Pillar 1 & 2): <= 1300 ELO -> Custom Negamax + Alpha-Beta + Quiescence Engine

            if (
                chosen_move is None
                and custom_personality_engine is not None
                and bot_elo_num <= 1300
                and not bool(bot_cfg.get("full_strength"))
            ):
                try:
                    ab_move, ab_cp, ab_meta = custom_personality_engine.pick_move_alpha_beta_personality(
                        board.copy(stack=True),
                        elo=bot_elo_num,
                        style=str(bot_cfg.get("style", "natural")),
                        time_budget_ms=170,
                        bot_cfg=bot_cfg,
                    )
                    if ab_move is not None and ab_move in board.legal_moves:
                        chosen_move = ab_move
                        eval_cp = ab_cp
                        search_engine_used = "alpha_beta_quiescence"
                        personality_used = ab_meta.get("personality", personality_used)
                except Exception:
                    chosen_move = None

            # Stage 2B (Pillar 2 & 3): 1551-2850 ELO -> Calibrated Stockfish Multi-PV + Target-Loss Personality
            if (
                chosen_move is None
                and 1301 <= bot_elo_num <= 2850
                and not bool(bot_cfg.get("full_strength"))
                and custom_personality_engine is not None
                and hasattr(custom_personality_engine, "select_multipv_personality_move")
            ):
                if hasattr(custom_personality_engine, "get_calibrated_elo_profile"):
                    cal_d, mpv_n = custom_personality_engine.get_calibrated_elo_profile(bot_elo_num)[:2]
                else:
                    cal_d, mpv_n = 10, 4
                eff_d = min(cal_d, req_depth) if (req_depth and bot_elo_num < 2400) else cal_d
                eff_t = max(250, min(1600, slider_ms or 700))
                sf_cands = _query_chessis_sf_multipv(
                    eng,
                    fen=fen,
                    multipv=mpv_n,
                    depth=eff_d,
                    movetime_ms=eff_t,
                    full_strength=True,
                    skill_level=20,
                    limit_strength=False,
                    history_san=history_san,
                )
                if sf_cands:
                    p_mv, p_cp, p_name = custom_personality_engine.select_multipv_personality_move(
                        board, sf_cands, bot_cfg, ply=current_ply
                    )
                    if p_mv is not None and p_mv in board.legal_moves:
                        chosen_move = p_mv
                        eval_cp = p_cp
                        search_engine_used = "stockfish_multipv_personality"
                        personality_used = p_name

            # Stage 2C (Pillar 2): 2300–3300 Master/GM -> Pure Full-Strength Stockfish NNUE, Zero Noise
            if chosen_move is None:
                is_full = bool(bot_cfg.get("full_strength")) or bot_elo_num >= 2300
                base_gm_ms = 2000 if bool(bot_cfg.get("full_strength")) else 1200
                target_ms = max(100, min(clock_budget_ms, 5000)) if clock_budget_ms is not None else (max(100, min(5000, req_think_ms)) if req_think_ms else base_gm_ms)
                if bool(bot_cfg.get("full_strength")):
                    target_d = max(28, min(32, (req_depth or 20) + 10))
                elif bot_elo_num >= 2300:
                    target_d = max(16, min(26, req_depth or 18))
                else:
                    target_d = max(8, min(16, req_depth or 12))

                sf_cands = _query_chessis_sf_multipv(
                    eng,
                    fen=fen,
                    multipv=1,
                    depth=target_d,
                    movetime_ms=target_ms,
                    full_strength=is_full,
                    skill_level=int(profile.get("skill_level", 20)),
                    limit_strength=(not is_full),
                    uci_elo=int(profile.get("uci_elo", 2850)),
                    history_san=history_san,
                )
                if sf_cands:
                    try:
                        cand = chess.Move.from_uci(sf_cands[0][0])
                        if cand in board.legal_moves:
                            chosen_move = cand
                            eval_cp = sf_cands[0][1]
                    except Exception:
                        chosen_move = None

            if chosen_move is None:
                legal = list(board.legal_moves)
                if not legal:
                    return jsonify({"move_uci": None, "move_san": None, "opening_name": None, "source": "engine", "delay_ms": 0, "bot": bot_meta})
                chosen_move = legal[0]

            eng.prev_bot_uci = chosen_move.uci()
            move_san = board.san(chosen_move)
            post_opening = eng.lookup_opening_name(list(history_san) + [move_san]) or ""
            opening_loc, reasoning = _explain_bot_move(
                eng, fen, chosen_move.uci(), bot_cfg, prev_uci, post_opening, lang
            )
            chat_rx = (
                custom_personality_engine.generate_bot_chat_reaction(
                    board, chosen_move, bot_cfg, source="engine", eval_cp=eval_cp
                )
                if custom_personality_engine is not None else None
            )
            if custom_personality_engine is not None and hasattr(custom_personality_engine, "compute_dynamic_think_delay_ms"):
                delay_ms = custom_personality_engine.compute_dynamic_think_delay_ms(
                    board, chosen_move, "engine", user_think_ms=slider_ms, eval_cp=eval_cp
                )
            else:
                delay_ms = _compute_position_complexity_ms(board, 0)

            delay_ms = _compute_human_time_plan_ms(
                remaining_ms, increment_ms, is_infinite, req_think_ms or user_think_ms or 1500,
                time_mgmt_mode=time_mgmt_mode, is_book=False,
                is_tactical=_is_position_tactical_for_clock(board), ply=current_ply
            )
            _proof_lbl = (
                f"MAIA-{search_engine_used.split('_')[1]} (Lc0 Neural)"
                if str(search_engine_used).startswith("maia_")
                else (
                    "Alpha-Beta+Q (Python)"
                    if search_engine_used == "alpha_beta_quiescence"
                    else (
                        "Stockfish Multi-PV"
                        if search_engine_used == "stockfish_multipv_personality"
                        else "Stockfish NNUE"
                    )
                )
            )
            return jsonify({
                "move_uci": chosen_move.uci(),
                "engine_proof": _proof_lbl,
                "maia_moves_played": (maia_engine.maia_status().get("moves_played", 0) if maia_engine is not None else 0),
                "move_san": move_san,
                "opening_name": post_opening or None,
                "opening_name_localized": opening_loc or None,
                "reasoning": reasoning,
                "chat": chat_rx,
                "personality": personality_used,
                "eval_cp": eval_cp,
                "source": "engine",
                "search_engine": search_engine_used,
                "delay_ms": delay_ms,
                "bot": bot_meta,
            })
    except Exception as exc:
        return jsonify({"error": str(exc), "move_uci": None}), 500


@app.route('/sound/<path:filename>')
def serve_sound(filename):
    direct = os.path.join(SOUND_DIR, filename)
    if os.path.exists(direct):
        return send_from_directory(SOUND_DIR, filename)
    if os.path.exists(SOUND_DIR):
        files = os.listdir(SOUND_DIR)
        base_req = os.path.splitext(filename)[0].lower()
        aliases = {
            "game-end": ["game-end", "game_end", "gameover", "checkmate", "win"],
            "notify": ["notify", "popup", "achievement", "lesson-pass"],
            "move-self": ["move-self", "move"],
            "capture": ["capture", "takes"],
            "move-check": ["move-check", "check"],
            "castle": ["castle"],
            "promote": ["promote"],
            "game-start": ["game-start", "start"],
            "illegal": ["illegal", "error"],
            "tenseconds": ["tenseconds", "clock"]
        }
        for cand in aliases.get(base_req, [base_req]):
            for f in files:
                if cand in f.lower():
                    return send_from_directory(SOUND_DIR, f)
    return ('', 204)


@app.route('/eco_book', methods=['GET'])
def get_eco_book():
    if os.path.exists(OPENINGS_CACHE_FILE):
        try:
            with open(OPENINGS_CACHE_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return jsonify({"count": len(data), "openings": data})
        except Exception:
            pass
    return jsonify({"count": 0, "openings": []})


@app.route('/ai_move', methods=['POST'])
def ai_move():
    global _engine_strength_limited
    fen = request.form.get('fen')
    level = str(request.form.get('level', '2500')).replace('+', '')
    think_time = float(request.form.get('think_time', 0.5))
    user_depth = int(request.form.get('depth', 12))
    req_engine_path = request.form.get('engine_path', '')
    req_engine_preset = request.form.get('engine_preset', '')

    config = ELO_CONFIG.get(level, ELO_CONFIG["2500"])
    raw_hist = request.form.get('history_san', '')
    hist_list = []
    if raw_hist:
        try:
            parsed_h = json.loads(raw_hist)
            if isinstance(parsed_h, list):
                hist_list = [str(x).strip() for x in parsed_h if str(x).strip()]
        except Exception:
            hist_list = [s for s in str(raw_hist).split() if s.strip()]
    op_mode_ai = str(request.form.get('opening_mode', 'variety') or 'variety').strip().lower()

    # Reconstruct full move stack so Stockfish 19 natively tracks threefold repetitions!
    board = None
    if hist_list:
        try:
            _b = chess.Board()
            for _san in hist_list:
                _b.push(_b.parse_san(_san))
            if _b.fen().split(" ")[:2] == str(fen).strip().split(" ")[:2]:
                board = _b
        except Exception:
            board = None
    if board is None:
        board = chess.Board(fen)
    if board.is_game_over():
        return jsonify({'move': None})

    # When Different GM Openings toggle is ON, Stockfish 19 also reads REAL GM .bin Polyglot books (plies 0-5)!
    if op_mode_ai == 'variety' and polyglot_book_manager is not None and len(hist_list) < 6 and int(level) >= 2400:
        _vmv, _vbk, _vmeta = polyglot_book_manager.pick_real_polyglot_move(
            board=board,
            bot_cfg={"elo": 3000, "style": "natural", "full_strength": True},
            history_san=hist_list,
            max_plies=6,
            opening_mode="variety",
        )
        if _vmv is not None and _vmv in board.legal_moves:
            return jsonify({
                'move': _vmv.uci(),
                'best_uci': _vmv.uci(),
                'best_san': board.san(_vmv),
                'opening_name': '',
                'book_file': _vbk or '',
                'engine': engine_state["real_name"],
                'nps': engine_state["last_nps"],
                'depth': 0,
            })

    chosen_move, best_eval_move, prev_cp = None, None, None

    with engine_lock:
        try:
            if req_engine_path or req_engine_preset or engine is None:
                ensure_Engine_Loaded(req_engine_path, req_engine_preset)

            if engine is None:
                return jsonify({'move': None, 'error': 'Engine not loaded. Put 32-bit stockfish.exe in engines/ folder.'})

            is_uci = (engine_state["protocol"] == "uci")
            opts = engine.options if is_uci else {}

            if is_uci:
                cfg = {}
                if "Skill Level" in opts:
                    cfg["Skill Level"] = config["skill"]
                if "UCI_LimitStrength" in opts and "UCI_Elo" in opts:
                    cfg["UCI_LimitStrength"] = (int(level) < 2300)
                    if int(level) < 2300:
                        cfg["UCI_Elo"] = max(1320, min(2850, config["uci_elo"]))
                if cfg:
                    try:
                        engine.configure(cfg)
                        _engine_strength_limited = True
                    except Exception:
                        pass

            # JC_P4_HW_PER_MOVE: honour the user's Threads/Hash/Use NNUE at every level (re-applied only if engine changed)
            if is_uci:
                _jc_reassert_user_hw(opts)
            rem_ai_raw = request.form.get('remaining_ms', '')
            inc_ai_raw = request.form.get('increment_ms', '0')
            is_inf_ai = str(request.form.get('is_infinite', 'true')).lower() not in ('0', 'false', 'off')
            if not is_inf_ai and rem_ai_raw and '_compute_clock_budget_ms' in globals():
                try:
                    _cb_ai = _compute_clock_budget_ms(int(float(rem_ai_raw)), int(float(inc_ai_raw or 0)), False, None)
                    if _cb_ai is not None:
                        think_time = max(0.25, min(2.2, _cb_ai / 1000.0))
                except Exception:
                    pass
            eff_depth = min(config["depth"], user_depth) if int(level) < 2300 else max(user_depth, 24)
            eff_time = min(think_time, 0.25) if int(level) <= 1200 else (max(0.55, think_time) if (is_inf_ai and int(level) >= 2500) else think_time)
            mpv = config["multipv"]

            if not is_uci or int(level) >= 2000:
                if is_uci:
                    info = engine.analyse(board, chess.engine.Limit(time=eff_time, depth=eff_depth))
                    if isinstance(info, list):
                        info = info[0]
                    if "nps" in info:
                        engine_state["last_nps"] = info["nps"]
                    if "depth" in info:
                        engine_state["last_depth"] = info["depth"]
                    if "pv" in info and len(info["pv"]) > 0:
                        chosen_move = info["pv"][0]
                        best_eval_move = chosen_move
                    if "score" in info:
                        prev_cp, _, _ = score_to_cp_and_winpct(info["score"].white())
                if not chosen_move:
                    res = engine.play(board, chess.engine.Limit(time=eff_time, depth=eff_depth))
                    chosen_move = res.move
                    best_eval_move = res.move
            else:
                info = engine.analyse(
                    board,
                    chess.engine.Limit(time=eff_time, depth=eff_depth),
                    multipv=mpv if ("MultiPV" in opts and mpv > 1) else 1
                )
                if isinstance(info, dict):
                    info = [info]
                if info and len(info) > 0:
                    top_info = info[0]
                    if "nps" in top_info:
                        engine_state["last_nps"] = top_info["nps"]
                    if "depth" in top_info:
                        engine_state["last_depth"] = top_info["depth"]
                    if "pv" in top_info and len(top_info["pv"]) > 0:
                        best_eval_move = top_info["pv"][0]
                    if "score" in top_info:
                        prev_cp, _, _ = score_to_cp_and_winpct(top_info["score"].white())

                if config["random_blunder"] > 0 and random.random() < config["random_blunder"]:
                    chosen_move = random.choice(list(board.legal_moves))
                elif info and len(info) > 0:
                    candidates = [item["pv"][0] for item in info if "pv" in item and len(item["pv"]) > 0]
                    if candidates:
                        w_list = config["weights"][:len(candidates)]
                        chosen_move = random.choices(candidates, weights=w_list, k=1)[0]

                if not chosen_move:
                    res = engine.play(board, chess.engine.Limit(time=eff_time, depth=eff_depth))
                    chosen_move = res.move

            if is_uci:
                _reset_analysis_strength(engine)
        except Exception:
            try:
                _cleanup_engine()
                ensure_Engine_Loaded(DEFAULT_ENGINE_PATH, engine_state.get("preset", "sf15"))
                if engine is not None:
                    res = engine.play(board, chess.engine.Limit(time=0.3))
                    chosen_move = res.move
            except Exception:
                _cleanup_engine()
                if list(board.legal_moves):
                    chosen_move = list(board.legal_moves)[0]

    if chosen_move:
        best_uci = best_eval_move.uci() if best_eval_move else chosen_move.uci()
        best_san = board.san(best_eval_move) if best_eval_move else board.san(chosen_move)
        resp = {
            'move': chosen_move.uci(),
            'best_uci': best_uci,
            'best_san': best_san,
            'engine': engine_state["real_name"],
            'nps': engine_state["last_nps"],
            'depth': engine_state["last_depth"]
        }
        if prev_cp is not None:
            resp['prev_cp'] = prev_cp
        return jsonify(resp)
    return jsonify({'move': None})


@app.route('/eval', methods=['POST'])
def evaluate_position():
    fen = request.form.get('fen')
    req_depth = int(request.form.get('depth', 10))
    req_time = float(request.form.get('time', 0.15))
    req_engine_path = request.form.get('engine_path', '')
    req_engine_preset = request.form.get('engine_preset', '')
    try:
        board = chess.Board(fen)
        if board.is_checkmate():
            cp_val = -10000 if board.turn == chess.WHITE else 10000
            return jsonify({
                'score': 0.0 if board.turn == chess.WHITE else 100.0,
                'text': '-M0' if board.turn == chess.WHITE else 'M0',
                'cp': cp_val, 'best_uci': '', 'best_san': '',
                'depth': req_depth, 'nps': engine_state["last_nps"],
                'engine': engine_state["real_name"]
            })
        if board.is_game_over():
            return jsonify({
                'score': 50.0, 'text': '0.0', 'cp': 0,
                'best_uci': '', 'best_san': '',
                'depth': req_depth, 'nps': engine_state["last_nps"],
                'engine': engine_state["real_name"]
            })

        want_mpv2 = str(request.form.get('mpv2', '1')).lower() not in ('0', 'false', 'off')
        raw_info = None
        with engine_lock:
            for _attempt in range(2):
                if req_engine_path or req_engine_preset or engine is None:
                    ensure_Engine_Loaded(req_engine_path, req_engine_preset)
                if engine is None:
                    return jsonify({'score': 50.0, 'text': '0.0', 'cp': 0, 'best_uci': '', 'best_san': '', 'depth': 0, 'nps': 0})
                if engine_state["protocol"] != "uci":
                    ensure_Engine_Loaded(DEFAULT_ENGINE_PATH, "sf15")
                _reset_analysis_strength(engine)
                _jc_reassert_user_hw()
                use_mpv = 2 if (want_mpv2 and "MultiPV" in engine.options) else 1
                try:
                    raw_info = engine.analyse(board, chess.engine.Limit(time=req_time, depth=req_depth), multipv=use_mpv)
                    break
                except Exception:
                    _cleanup_engine()
                    if _attempt == 1:
                        raise

        info_list = raw_info if isinstance(raw_info, list) else [raw_info]
        info = info_list[0]
        if "nps" in info:
            engine_state["last_nps"] = info["nps"]
        if "depth" in info:
            engine_state["last_depth"] = info["depth"]

        best_uci, best_san = "", ""
        if "pv" in info and len(info["pv"]) > 0:
            bm = info["pv"][0]
            best_uci = bm.uci()
            best_san = board.san(bm)

        cp_val, score_pct, text = score_to_cp_and_winpct(info["score"].white())

        second_cp, second_uci = None, ""
        if len(info_list) >= 2 and "score" in info_list[1]:
            second_cp, _, _ = score_to_cp_and_winpct(info_list[1]["score"].white())
            if "pv" in info_list[1] and len(info_list[1]["pv"]) > 0:
                second_uci = info_list[1]["pv"][0].uci()

        in_book = False
        opening_label = ""
        if chess_classifier is not None and OPENING_FEN_INDEX:
            fkey = " ".join(board.fen().split(" ")[:4])
            if fkey in OPENING_FEN_INDEX:
                in_book = True
                eco, op_name = OPENING_FEN_INDEX[fkey]
                opening_label = f"{eco}: {op_name}"

        return jsonify({
            'score': score_pct,
            'text': text,
            'cp': cp_val,
            'best_uci': best_uci,
            'best_san': best_san,
            'second_cp': second_cp,
            'second_uci': second_uci,
            'in_book': in_book,
            'opening': opening_label,
            'nps': engine_state["last_nps"],
            'depth': engine_state["last_depth"],
            'engine': engine_state["real_name"]
        })
    except Exception:
        return jsonify({'score': 50.0, 'text': '0.0', 'cp': 0, 'best_uci': '', 'best_san': '', 'depth': 0, 'nps': 0})


@app.route('/multipv', methods=['POST'])
def multipv():
    fen = request.form.get('fen')
    req_depth = int(request.form.get('depth', 10))
    req_time = float(request.form.get('time', 0.18))
    try:
        board = chess.Board(fen)
        if board.is_game_over():
            return jsonify({"lines": []})
        info = None
        with engine_lock:
            for _attempt in range(2):
                if engine is None:
                    ensure_Engine_Loaded(DEFAULT_ENGINE_PATH, "sf15")
                if engine is None:
                    return jsonify({"lines": []})
                if engine_state["protocol"] != "uci":
                    ensure_Engine_Loaded(DEFAULT_ENGINE_PATH, "sf15")
                _reset_analysis_strength(engine)
                _jc_reassert_user_hw()
                supports_mpv = "MultiPV" in engine.options
                try:
                    info = engine.analyse(
                        board,
                        chess.engine.Limit(time=req_time, depth=req_depth),
                        multipv=3 if supports_mpv else 1
                    )
                    break
                except Exception:
                    _cleanup_engine()
                    if _attempt == 1:
                        raise
        lines = []
        if isinstance(info, dict):
            info = [info]
        for item in info:
            if "nps" in item:
                engine_state["last_nps"] = item["nps"]
            if "depth" in item:
                engine_state["last_depth"] = item["depth"]
            if "pv" in item and len(item["pv"]) > 0:
                move = item["pv"][0]
                cp_val, win_pct, score_txt = score_to_cp_and_winpct(item["score"].white())
                lines.append({"uci": move.uci(), "san": board.san(move), "score": score_txt, "cp": cp_val, "win_pct": win_pct})
        return jsonify({
            "lines": lines,
            "engine": engine_state["real_name"],
            "nps": engine_state["last_nps"],
            "depth": engine_state["last_depth"]
        })
    except Exception:
        return jsonify({"lines": []})



# ============================================================================
# DEEP ANALYSIS ENGINE MANAGER (CLOUD SF18 + LICHESS CLOUD + LOCAL SF18 DEEP)
# Used ONLY during PGN / Deep Game Report Analysis so normal play stays <50MB RAM!
# ============================================================================
deep_engine_lock = threading.Lock()
deep_engine = None
deep_engine_path = ""


def find_deep_stockfish_binary():
    for folder in (ENGINES_DIR, BUNDLED_ENGINES_DIR):
        if not os.path.isdir(folder):
            continue
        for cand_name in ("stockfish_deep.exe", "stockfish_18.exe", "stockfish_17.exe", "stockfish_deep"):
            p = os.path.join(folder, cand_name)
            if os.path.isfile(p):
                return p
    return ""


def _cleanup_deep_engine():
    global deep_engine
    if deep_engine is not None:
        try:
            deep_engine.quit()
        except Exception:
            pass
        deep_engine = None


atexit.register(_cleanup_deep_engine)


def _get_or_start_deep_engine():
    global deep_engine, deep_engine_path
    target = find_deep_stockfish_binary()
    if not target:
        return None
    # Avoid spawning a duplicate heavy Stockfish process when stockfish_deep points to the same binary
    try:
        main_path = engine_state.get("path") or DEFAULT_ENGINE_PATH
        if main_path and os.path.exists(main_path):
            if os.path.realpath(target) == os.path.realpath(main_path):
                _cleanup_deep_engine()
                return None
    except Exception:
        pass
    if deep_engine is not None and deep_engine_path == target:
        return deep_engine
    _cleanup_deep_engine()
    try:
        eng, _p = open_any_chess_engine(target)
        opts = eng.options
        cfg = {}
        if "Threads" in opts:
            cfg["Threads"] = 1
        if "Hash" in opts:
            cfg["Hash"] = 16  # 16MB hash keeps Stockfish 18 NNUE safe inside 1GB RAM!
        if cfg:
            try:
                eng.configure(cfg)
            except Exception:
                pass
        deep_engine = eng
        deep_engine_path = target
        return deep_engine
    except Exception:
        deep_engine = None
        return None


def _query_lichess_cloud_eval(fen, board):
    """Query Lichess Cloud Eval DB (Depth 30-50 cached NNUE evaluations, multiPv=2)."""
    try:
        q = urllib.parse.urlencode({"fen": fen, "multiPv": 2})
        url = f"https://lichess.org/api/cloud-eval?{q}"
        req = urllib.request.Request(url, headers={"User-Agent": "JohnnyChess/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=1.8) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8"))
        pvs = data.get("pvs") or []
        if not pvs:
            return None

        def _pv_to_cp(pv_obj):
            if "mate" in pv_obj and pv_obj["mate"] is not None:
                m = int(pv_obj["mate"])
                cp = (10000 - abs(m) * 100) if m > 0 else (-10000 + abs(m) * 100)
                txt = f"M{m}" if m > 0 else f"-M{abs(m)}"
                pct = 99.5 if m > 0 else 0.5
                return cp, pct, txt
            cp = int(pv_obj.get("cp", 0))
            pct = round(max(1.0, min(99.0, 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * cp)) - 1.0))), 1)
            return cp, pct, f"{cp / 100.0:+.1f}"

        cp1, pct1, txt1 = _pv_to_cp(pvs[0])
        moves1 = str(pvs[0].get("moves", "")).split()
        best_uci = moves1[0] if moves1 else ""
        best_san = ""
        if best_uci:
            try:
                best_san = board.san(chess.Move.from_uci(best_uci))
            except Exception:
                best_san = best_uci

        sec_cp, sec_uci = None, ""
        if len(pvs) >= 2:
            sec_cp, _, _ = _pv_to_cp(pvs[1])
            m2 = str(pvs[1].get("moves", "")).split()
            sec_uci = m2[0] if m2 else ""

        return {
            "score": pct1, "text": txt1, "cp": cp1,
            "best_uci": best_uci, "best_san": best_san,
            "second_cp": sec_cp, "second_uci": sec_uci,
            "depth": int(data.get("depth", 30)),
            "source": "Lichess Cloud (NNUE)",
        }
    except Exception:
        return None


def _query_chess_api_sf18(fen, board, req_depth=16):
    """Query free chess-api.com Stockfish 18 NNUE Cloud API (variants=1 for pure #1 White-POV eval)."""
    try:
        payload = json.dumps({
            "fen": fen,
            "depth": max(14, min(22, int(req_depth))),
            "maxThinkingTime": 100,
            "variants": 1
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://chess-api.com/v1",
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": "JohnnyChess/1.0"}
        )
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8"))
        if not isinstance(data, dict) or data.get("error"):
            return None

        mate_val = data.get("mate")
        if mate_val is not None and str(mate_val).strip() != "":
            m = int(mate_val)
            cp = (10000 - abs(m) * 100) if m > 0 else (-10000 + abs(m) * 100)
            txt = f"M{m}" if m > 0 else f"-M{abs(m)}"
            pct = 99.5 if m > 0 else 0.5
        else:
            # Prefer `eval` (always documented White-POV pawns float); fallback to centipawns
            if data.get("eval") is not None and str(data.get("eval")).strip() != "":
                cp = int(round(float(data.get("eval")) * 100.0))
            elif data.get("centipawns") is not None and str(data.get("centipawns")).strip() != "":
                cp = int(float(data.get("centipawns")))
            else:
                return None
            pct = round(max(1.0, min(99.0, 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * cp)) - 1.0))), 1)
            txt = f"{cp / 100.0:+.1f}"

        best_uci = str(data.get("move") or "")
        best_san = str(data.get("san") or "")
        if best_uci and not best_san:
            try:
                best_san = board.san(chess.Move.from_uci(best_uci))
            except Exception:
                best_san = best_uci

        return {
            "score": pct, "text": txt, "cp": cp,
            "best_uci": best_uci, "best_san": best_san,
            "second_cp": None, "second_uci": "",
            "depth": int(data.get("depth") or req_depth),
            "source": "Cloud Stockfish 18",
        }
    except Exception:
        return None


def _run_single_pass_analysis(eng, board, limit, use_mpv=2, cancel_epoch=None):
    """
    Single-pass Stockfish analysis that captures BOTH:
      - Shallow Horizon snapshot at Depth 5-6 (`shallow_cp`, `shallow_best_uci`)
        for Chessis Horizon Depth-Jump (Genius) detection
      - Final Deep MultiPV-1 & MultiPV-2 scores, best moves, and reached depth
    Supports instant early abort via `cancel_epoch` when user switches depth/settings!
    """
    shallow_cp = None
    shallow_best = ""
    best_by_mpv = {}
    max_depth_seen = 0
    was_aborted = False

    try:
        with eng.analysis(board, limit, multipv=use_mpv) as analysis:
            for info in analysis:
                if cancel_epoch is not None and _get_analysis_epoch() != cancel_epoch:
                    was_aborted = True
                    break
                mpv_idx = int(info.get("multipv", 1) or 1)
                d_val = int(info.get("depth", 0) or 0)
                if "score" in info:
                    best_by_mpv[mpv_idx] = info
                    if mpv_idx == 1 and d_val > max_depth_seen:
                        max_depth_seen = d_val
                    # Capture shallow horizon snapshot around Depth 5-6 (first time PV#1 reaches it)
                    if mpv_idx == 1 and shallow_cp is None and 5 <= d_val <= 7:
                        s_cp, _, _ = score_to_cp_and_winpct(info["score"].white())
                        shallow_cp = s_cp
                        if "pv" in info and info["pv"]:
                            shallow_best = info["pv"][0].uci()
    except Exception:
        if cancel_epoch is not None and _get_analysis_epoch() != cancel_epoch:
            return {"aborted": True}
        # Fallback cleanly to standard analyse() for older/XBoard engines
        raw_info = eng.analyse(board, limit, multipv=use_mpv)
        info_list = raw_info if isinstance(raw_info, list) else [raw_info]
        for idx_i, inf in enumerate(info_list, 1):
            best_by_mpv[idx_i] = inf
            if idx_i == 1:
                max_depth_seen = int(inf.get("depth", 0) or 0)

    if was_aborted:
        return {"aborted": True}

    top = best_by_mpv.get(1)
    if top is None or "score" not in top:
        return None

    cp_val, score_pct, text = score_to_cp_and_winpct(top["score"].white())
    b_uci, b_san = "", ""
    if "pv" in top and top["pv"]:
        b_uci = top["pv"][0].uci()
        try:
            b_san = board.san(top["pv"][0])
        except Exception:
            b_san = b_uci

    sec_cp, sec_uci = None, ""
    second = best_by_mpv.get(2)
    if second is not None and "score" in second:
        sec_cp, _, _ = score_to_cp_and_winpct(second["score"].white())
        if "pv" in second and second["pv"]:
            sec_uci = second["pv"][0].uci()

    return {
        "score": score_pct,
        "text": text,
        "cp": cp_val,
        "best_uci": b_uci,
        "best_san": b_san,
        "second_cp": sec_cp,
        "second_uci": sec_uci,
        "shallow_cp": shallow_cp,
        "shallow_best_uci": shallow_best,
        "depth": max_depth_seen or int(top.get("depth", 0) or 0),
    }


@app.route('/deep_eval', methods=['POST'])
def deep_evaluate_position():
    """
    Smart Adaptive Deep Analysis endpoint for PGN Scanner & Kundli Game Report.
    - When `smart=1` (default), dynamically adjusts depth per position:
        * Book / Forced moves -> fast pass (saves huge time)
        * Quiet / decided positions -> base_depth - 1..-2
        * Sharp / tactical / king-attack / check / swing positions -> base_depth + 2..+3
    - Captures Shallow (D5-D6) + Deep MultiPV-2 in ONE single Stockfish pass for
      accurate Chess.com/Chessis Brilliant, Genius (Horizon Jump), Great & Coach Reasoning.
    """
    fen = request.form.get('fen', '').strip()
    req_depth = int(request.form.get('depth', 14) or 14)
    req_time = float(request.form.get('time', 4.5) or 4.5)
    mode = request.form.get('mode', 'cloud').strip().lower()
    smart_on = str(request.form.get('smart', '1')).strip().lower() not in ('0', 'false', 'off')
    ply_num = int(request.form.get('ply', 0) or 0)
    prev_cp_raw = str(request.form.get('prev_cp', '')).strip()
    prev_cp_val = None
    if prev_cp_raw not in ('', 'null', 'None', 'undefined'):
        try:
            prev_cp_val = float(prev_cp_raw)
        except Exception:
            prev_cp_val = None

    try:
        board = chess.Board(fen)
    except Exception:
        return jsonify({'score': 50.0, 'text': '0.0', 'cp': 0, 'best_uci': '', 'best_san': '', 'source': 'error'}), 400

    in_book = False
    opening_label = ""
    if chess_classifier is not None and OPENING_FEN_INDEX:
        fkey = " ".join(board.fen().split(" ")[:4])
        if fkey in OPENING_FEN_INDEX:
            in_book = True
            eco, op_name = OPENING_FEN_INDEX[fkey]
            opening_label = f"{eco}: {op_name}"

    if board.is_checkmate():
        cp_val = -10000 if board.turn == chess.WHITE else 10000
        return jsonify({
            'score': 0.0 if board.turn == chess.WHITE else 100.0,
            'text': '-M0' if board.turn == chess.WHITE else 'M0',
            'cp': cp_val, 'best_uci': '', 'best_san': '',
            'second_cp': None, 'second_uci': '',
            'shallow_cp': None, 'shallow_best_uci': '',
            'in_book': in_book, 'opening': opening_label,
            'depth': req_depth, 'smart_tier': 'forced', 'smart_reason': 'Checkmate',
            'source': 'Checkmate'
        })
    if board.is_game_over():
        return jsonify({
            'score': 50.0, 'text': '0.0', 'cp': 0,
            'best_uci': '', 'best_san': '',
            'second_cp': None, 'second_uci': '',
            'shallow_cp': None, 'shallow_best_uci': '',
            'in_book': in_book, 'opening': opening_label,
            'depth': req_depth, 'smart_tier': 'forced', 'smart_reason': 'Draw',
            'source': 'Draw'
        })

    cancel_prev = str(request.form.get('cancel_prev', '0')).strip().lower() in ('1', 'true', 'yes')
    my_epoch = _bump_analysis_epoch() if cancel_prev else _get_analysis_epoch()

    # Smart Analysis complexity evaluation (respects low PC depths D6-D12 cleanly!)
    smart_tier = "standard"
    smart_reason = "Fixed depth"
    eff_depth = max(6, min(20, req_depth))
    if smart_on and chess_classifier is not None and hasattr(chess_classifier, 'assess_position_complexity'):
        try:
            comp = chess_classifier.assess_position_complexity(
                board,
                opening_fen_index=OPENING_FEN_INDEX,
                ply_number=ply_num,
                prev_cp_white=prev_cp_val,
            )
            smart_tier = comp.get("tier", "standard")
            smart_reason = comp.get("reason", "Balanced position")
            delta = int(comp.get("depth_delta", 0))
            eff_depth = max(6, min(22, req_depth + delta))
        except Exception:
            eff_depth = max(6, min(20, req_depth))

    # Scale time cap proportionally so Fast PC depths (D6-D12) & local_fast stay genuinely snappy
    if mode == 'local_fast':
        eff_time = min(1.2 if eff_depth <= 10 else 1.8, max(0.5, req_time))
    elif smart_tier in ("forced", "book"):
        eff_time = min(1.0 if eff_depth <= 12 else 1.5, req_time)
    elif eff_depth <= 10:
        eff_time = min(max(0.8, req_time), 1.8)
    elif eff_depth <= 12:
        eff_time = min(max(1.5, req_time), 2.8)
    elif smart_tier == "sharp":
        eff_time = max(4.5, min(6.0, req_time + 1.0))
    else:
        eff_time = max(3.0, min(4.5, req_time))

    cloud_offline = False

    # 1. CLOUD MODE (Fast zero-DNS check -> Lichess Cloud -> Cloud SF18 -> Instant Auto-Offline Local)
    if mode == 'cloud':
        if not _is_internet_reachable():
            cloud_offline = True
        else:
            lic = _query_lichess_cloud_eval(fen, board)
            if lic is not None:
                lic['in_book'] = in_book
                lic['opening'] = opening_label
                lic['smart_tier'] = smart_tier
                lic['smart_reason'] = smart_reason
                lic['shallow_cp'] = None
                lic['shallow_best_uci'] = ''
                return jsonify(lic)

            c_sf18 = _query_chess_api_sf18(fen, board, req_depth=max(14, min(18, eff_depth)))
            if c_sf18 is not None:
                c_sf18['shallow_cp'] = None
                c_sf18['shallow_best_uci'] = ''
                # Anchor MultiPV-2 + capture shallow D5/D6 quickly from local engine
                with engine_lock:
                    if engine is not None and engine_state["protocol"] == "uci" and "MultiPV" in engine.options:
                        try:
                            _reset_analysis_strength(engine)
                            loc_quick = _run_single_pass_analysis(
                                engine, board, _jc_strict_or_smart_limit(10, 0.55, {}),
                                use_mpv=2, cancel_epoch=my_epoch
                            )
                            if loc_quick is not None and not loc_quick.get("aborted"):
                                c_sf18['shallow_cp'] = loc_quick.get('shallow_cp')
                                c_sf18['shallow_best_uci'] = loc_quick.get('shallow_best_uci') or ''
                                if loc_quick.get('best_uci') == c_sf18['best_uci'] and loc_quick.get('second_cp') is not None:
                                    anchored_sec = int(c_sf18['cp'] + (loc_quick['second_cp'] - loc_quick['cp']))
                                    c_sf18['second_cp'] = max(-10000, min(10000, anchored_sec))
                                    c_sf18['second_uci'] = loc_quick.get('second_uci') or ''
                        except Exception:
                            _cleanup_engine()
                c_sf18['in_book'] = in_book
                c_sf18['opening'] = opening_label
                c_sf18['smart_tier'] = smart_tier
                c_sf18['smart_reason'] = smart_reason
                return jsonify(c_sf18)
            _mark_cloud_offline(20.0)
            cloud_offline = True

    # 2. LOCAL DEEP MODE (Only if a distinct dedicated deep binary exists; avoids duplicate Stockfish on Termux!)
    if mode in ('cloud', 'local_deep'):
        with deep_engine_lock:
            d_eng = _get_or_start_deep_engine()
            if d_eng is not None:
                try:
                    use_mpv = 2 if ("MultiPV" in d_eng.options and smart_tier != "forced") else 1
                    res = _run_single_pass_analysis(
                        d_eng, board, _jc_strict_or_smart_limit(eff_depth, eff_time, {}),
                        use_mpv=use_mpv, cancel_epoch=my_epoch
                    )
                    if res is not None:
                        if res.get("aborted"):
                            return jsonify({'aborted': True, 'source': 'Cancelled'})
                        res.update({
                            'in_book': in_book, 'opening': opening_label,
                            'cloud_offline': cloud_offline,
                            'smart_tier': smart_tier, 'smart_reason': smart_reason,
                            'source': d_eng.id.get('name', 'Local Stockfish Deep')
                        })
                        return jsonify(res)
                except Exception:
                    _cleanup_deep_engine()

    # 3. FALLBACK: Standard Local Stockfish with automatic dead-engine respawn & cancellation
    with engine_lock:
        for _attempt in range(2):
            if _get_analysis_epoch() != my_epoch:
                return jsonify({'aborted': True, 'source': 'Cancelled'})
            if engine is None:
                ensure_Engine_Loaded(DEFAULT_ENGINE_PATH, engine_state.get("preset", "sf15"))
            if engine is None:
                return jsonify({
                    'score': 50.0, 'text': '0.0', 'cp': 0, 'best_uci': '', 'best_san': '',
                    'shallow_cp': None, 'shallow_best_uci': '',
                    'in_book': in_book, 'opening': opening_label, 'depth': 0,
                    'cloud_offline': cloud_offline, 'smart_tier': smart_tier, 'smart_reason': smart_reason,
                    'source': 'No Engine'
                })
            try:
                _reset_analysis_strength(engine)
                use_mpv = 2 if ("MultiPV" in engine.options and smart_tier != "forced") else 1
                res = _run_single_pass_analysis(
                    engine, board, _jc_strict_or_smart_limit(eff_depth, eff_time, {}),
                    use_mpv=use_mpv, cancel_epoch=my_epoch
                )
                if res is not None:
                    if res.get("aborted"):
                        return jsonify({'aborted': True, 'source': 'Cancelled'})
                    res.update({
                        'in_book': in_book, 'opening': opening_label,
                        'cloud_offline': cloud_offline,
                        'smart_tier': smart_tier, 'smart_reason': smart_reason,
                        'source': ('Auto-Offline ' if cloud_offline else 'Local ') + engine_state["real_name"]
                    })
                    return jsonify(res)
            except Exception:
                _cleanup_engine()
        return jsonify({
            'score': 50.0, 'text': '0.0', 'cp': 0, 'best_uci': '', 'best_san': '',
            'shallow_cp': None, 'shallow_best_uci': '',
            'in_book': in_book, 'opening': opening_label, 'depth': 0,
            'cloud_offline': cloud_offline, 'smart_tier': smart_tier, 'smart_reason': smart_reason,
            'source': 'Error'
        })


@app.route('/cancel_analysis', methods=['POST'])
def cancel_analysis():
    """Immediately abort any running deep_eval Stockfish pass so buttons/depth changes never freeze."""
    ep = _bump_analysis_epoch()
    return jsonify({'status': 'cancelled', 'epoch': ep})


@app.route('/release_deep_engine', methods=['POST'])
def release_deep_engine():
    """Unload Stockfish 18 NNUE after Deep Analysis finishes to free RAM on 1GB PC."""
    _bump_analysis_epoch()
    with deep_engine_lock:
        _cleanup_deep_engine()
    return jsonify({'status': 'released'})


@app.route('/classify_move', methods=['POST'])
def classify_single_move():
    if chess_classifier is None:
        return jsonify({"status": "error", "message": "chess_classifier.py missing"}), 500
    try:
        fen_before = request.form.get('fen_before', '').strip()
        move_uci = request.form.get('move_uci', '').strip()
        cp_before = float(request.form.get('cp_before', 0))
        cp_after = float(request.form.get('cp_after', cp_before))
        best_uci = request.form.get('best_uci', '').strip()
        sec_raw = request.form.get('second_cp', '').strip()
        second_cp = float(sec_raw) if sec_raw not in ('', 'null', 'None', 'undefined') else None
        prev_mistake = str(request.form.get('prev_was_mistake', 'false')).lower() in ('true', '1', 'yes')
        in_book_so_far = str(request.form.get('in_book_so_far', 'true')).lower() in ('true', '1', 'yes')
        player_elo = int(float(request.form.get('player_elo', 1200) or 1200))
        ply = int(request.form.get('ply', 1) or 1)
        sh_raw = request.form.get('shallow_cp', '').strip()
        shallow_cp = float(sh_raw) if sh_raw not in ('', 'null', 'None', 'undefined') else None
        shallow_best = request.form.get('shallow_best_uci', '').strip() or None

        b = chess.Board(fen_before)
        mv = chess.Move.from_uci(move_uci)
        result = chess_classifier.classify_move_chesscom(
            board_before=b,
            move=mv,
            cp_before_white=cp_before,
            cp_after_white=cp_after,
            best_move_uci=best_uci,
            second_best_cp_white=second_cp,
            prev_move_was_mistake=prev_mistake,
            opening_fen_index=OPENING_FEN_INDEX,
            in_book_so_far=in_book_so_far,
            player_elo=player_elo,
            ply_number=ply,
            shallow_cp_white=shallow_cp,
            shallow_best_uci=shallow_best,
        )
        return jsonify({"status": "ok", "classification": result})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400


# ============================================================================
# SERIOUS-MODE POST-MATCH FEEDBACK -> /api/algo/log_game  (Phase 2)
# After a full-game review, blunders/mistakes made by the HUMAN player are turned into
# `blunder_phase` + `missed_motifs` and posted to the Brain so the next tactics session
# boosts the matching puzzle themes. Zero effect in Guest mode; never breaks the review.
# ============================================================================
_LOGGED_GAME_SIGS = []
import threading as _jc_thr  # JC_P4_PHASE4
_LOGGED_SIGS_LOCK = _jc_thr.Lock()
_MOTIF_KEYWORDS = (
    ("back-rank", "backRankMate"), ("back rank", "backRankMate"), ("smother", "smotheredMate"),
    ("fork", "fork"), ("double attack", "fork"), ("skewer", "skewer"), ("pin", "pin"),
    ("discover", "discoveredAttack"), ("deflect", "deflection"), ("attract", "attraction"),
    ("decoy", "attraction"), ("sacrific", "sacrifice"), ("hanging", "hangingPiece"),
    ("trapped", "trappedPiece"), ("promot", "promotion"), ("zugzwang", "zugzwang"),
    ("x-ray", "xRayAttack"), ("mate in 1", "mateIn1"), ("mate in 2", "mateIn2"),
    ("mate in 3", "mateIn3"), ("checkmate", "mateIn1"),
)


def _first_key(d, keys, default=None):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, ""):
            return d.get(k)
    return default


def _move_label(m):
    v = _first_key(m, ("classification", "class", "key", "label", "category", "quality", "type", "name"), "")
    if isinstance(v, dict):
        v = _first_key(v, ("label", "name", "key", "type", "id", "title"), "")
    return str(v or "").lower()


def _move_is_white(m, idx):
    for k in ("side", "turn", "player", "color"):
        c = m.get(k) if isinstance(m, dict) else None
        if isinstance(c, str):
            cl = c.strip().lower()
            if cl in ("w", "white"):
                return True
            if cl in ("b", "black"):
                return False
    fen = _first_key(m, ("fen_before", "fenBefore", "fen"), "")
    if isinstance(fen, str) and " " in fen:
        parts = fen.split()
        if len(parts) >= 2 and parts[1] in ("w", "b"):
            return parts[1] == "w"
    ply = _first_key(m, ("ply", "ply_number", "plyNumber"), None)
    try:
        return int(ply) % 2 == 1
    except Exception:
        return idx % 2 == 0

def _phase_of(ply, fen):
    try:
        if fen:
            b = chess.Board(fen)
            heavy = 0
            for _sq, pc in b.piece_map().items():
                if pc.piece_type not in (chess.PAWN, chess.KING):
                    heavy += 1
            if heavy <= 6:
                return "endgame"
    except Exception:
        pass
    return "opening" if int(ply) <= 20 else "middlegame"


_CLASSIFIER_TO_LICHESS = {
    "wins_material": "hangingPiece",
    "saves_piece": "defensiveMove",
    "defends_piece": "defensiveMove",
    "stops_mate": "defensiveMove",
    "check_block": "defensiveMove",
    "mate": "mateIn1",
    "mate_threat": "mateIn1",
    "royal_fork": "fork",
    "fork": "fork",
    "pin": "pin",
    "skewer": "skewer",
    "double_check": "doubleCheck",
    "discovered_check": "discoveredAttack",
    "discovered_attack": "discoveredAttack",
    "greek_gift": "sacrifice",
    "sacrifice": "sacrifice",
    "deflection": "deflection",
    "decoy": "attraction",
    "attraction": "attraction",
    "overload": "deflection",
    "trapped_piece": "trappedPiece",
    "back_rank": "backRankMate",
    "passed_pawn": "advancedPawn",
    "promotion": "promotion",
}


def _motifs_for_missed_move(fen, best_uci):
    found = []
    try:
        board = chess.Board(fen)
        mv = chess.Move.from_uci(best_uci)
        if mv not in board.legal_moves:
            return found
        if chess_classifier is not None:
            try:
                for mo in (chess_classifier.detect_tactical_motifs(board, mv) or []):
                    key = _first_key(mo, ("theme", "key", "motif", "id"), None) if isinstance(mo, dict) else None
                    txt = str(_first_key(mo, ("text", "label", "name"), "") if isinstance(mo, dict) else mo).lower()
                    if key:
                        mapped = _CLASSIFIER_TO_LICHESS.get(str(key))
                        if mapped:
                            found.append(mapped)
                    for kw, th in _MOTIF_KEYWORDS:
                        if kw in txt:
                            found.append(th)
                            break
            except Exception:
                pass
        if board.is_capture(mv):
            cap = board.piece_at(mv.to_square)
            if cap is not None and not board.is_attacked_by(cap.color, mv.to_square):
                found.append("hangingPiece")
        nb = board.copy(stack=False)
        nb.push(mv)
        if nb.is_checkmate():
            found.append("mateIn1")
    except Exception:
        pass
    return found


def _collect_serious_game_feedback(in_moves, out_moves, player_color):
    """Returns (blunder_phase, missed_motifs, blunders, weak_events)."""
    user_white = str(player_color or "").strip().lower().startswith("w")
    phase_votes = {}
    motif_votes = {}
    blunders = 0
    weak = 0
    for i, om in enumerate(out_moves or []):
        if not isinstance(om, dict):
            continue
        im = in_moves[i] if (isinstance(in_moves, list) and i < len(in_moves) and isinstance(in_moves[i], dict)) else {}
        m = dict(im)
        m.update(om)
        if _move_is_white(m, i) != user_white:
            continue
        lab = _move_label(m)
        if not any(w in lab for w in ("blunder", "mistake", "miss")):
            continue
        weak += 1
        if "blunder" in lab:
            blunders += 1
        ply = _first_key(m, ("ply", "ply_number", "plyNumber"), i + 1)
        fen = _first_key(m, ("fen_before", "fenBefore", "fen"), "")
        ph = _phase_of(ply, fen)
        phase_votes[ph] = phase_votes.get(ph, 0) + 1
        best = _first_key(m, ("best_uci", "bestUci", "best_move_uci", "best"), "")
        if fen and best:
            for th in _motifs_for_missed_move(fen, str(best)):
                motif_votes[th] = motif_votes.get(th, 0) + 1
    order = {"opening": 0, "middlegame": 1, "endgame": 2}
    phase = ""
    if phase_votes:
        phase = sorted(phase_votes.items(), key=lambda kv: (-kv[1], -order.get(kv[0], 0)))[0][0]
    motifs = [k for k, _v in sorted(motif_votes.items(), key=lambda kv: -kv[1])][:3]
    return phase, motifs, blunders, weak



_CONCEPT_LABELS = {
    "mate": "Missed Checkmate",
    "back_rank": "Back-Rank Mate",
    "royal_fork": "Royal Fork",
    "fork": "Fork / Double Attack",
    "pin": "Pin",
    "skewer": "Skewer",
    "double_check": "Double Check",
    "discovered_check": "Discovered Check",
    "discovered_attack": "Discovered Attack",
    "greek_gift": "Greek Gift Sacrifice",
    "sacrifice": "Tactical Sacrifice",
    "deflection": "Deflection",
    "decoy": "Decoy / Attraction",
    "overload": "Overloaded Defender",
    "trapped_piece": "Trapped Piece",
    "wins_material": "Hanging Piece / Free Material",
    "passed_pawn": "Passed Pawn Push",
    "promotion": "Pawn Promotion",
    "saves_piece": "Missed Piece Rescue",
    "defends_piece": "Missed Defense",
    "stops_mate": "Missed Mate Defense",
    "tempo": "Missed Tempo Attack",
}


def _detect_missed_concept_detail(fen_before, best_uci, played_uci, out_move):
    """Detect the exact chess concept missed (Absolute/Relative Pin, Fork, Skewer, Mate, etc.)."""
    best_san = best_uci
    played_san = played_uci
    concept = "Missed Best Move"
    reason = ""
    if isinstance(out_move, dict):
        reason = str(out_move.get("reason") or "").strip()
        if out_move.get("move_label"):
            played_san = str(out_move.get("move_label"))
    try:
        board = chess.Board(fen_before)
        bmv = chess.Move.from_uci(best_uci)
        if bmv in board.legal_moves:
            best_san = board.san(bmv)
        if played_uci and len(played_uci) >= 4:
            pmv = chess.Move.from_uci(played_uci)
            if pmv in board.legal_moves:
                played_san = board.san(pmv)
        if bmv in board.legal_moves:
            b_after = board.copy(stack=False)
            b_after.push(bmv)
            if b_after.is_checkmate():
                concept = "Missed Mate in 1"
            elif chess_classifier is not None:
                motifs = chess_classifier.detect_tactical_motifs(board, bmv, b_after) or []
                for mo in motifs:
                    mid = str(mo.get("id") or "")
                    mtxt = str(mo.get("text") or "")
                    if mid == "pin":
                        concept = "Absolute Pin" if "pinned to the king" in mtxt.lower() else "Relative Pin"
                    elif mid in _CONCEPT_LABELS:
                        concept = _CONCEPT_LABELS[mid]
                    else:
                        continue
                    if mtxt and (not reason or len(reason) < 20):
                        reason = mtxt
                    break
            if concept == "Missed Best Move" and ("allows checkmate" in reason.lower() or "allows a forced checkmate" in reason.lower()):
                concept = "Allowed Checkmate (Defense)"
            elif concept == "Missed Best Move" and "forced checkmate" in reason.lower():
                concept = "Missed Forced Mate"
            elif concept == "Missed Best Move" and "left hanging" in reason.lower():
                concept = "Hung Piece (Blunder)"
    except Exception:
        pass
    if not reason:
        reason = "Best was %s instead of %s." % (best_san, played_san)
    return played_san, best_san, concept, reason


def _extract_game_blunder_puzzles(in_moves, out_moves, player_color):
    user_white = str(player_color or "").strip().lower().startswith("w")
    items = []
    for i, om in enumerate(out_moves or []):
        if not isinstance(om, dict):
            continue
        im = in_moves[i] if (isinstance(in_moves, list) and i < len(in_moves) and isinstance(in_moves[i], dict)) else {}
        m = dict(im)
        m.update(om)
        if _move_is_white(m, i) != user_white:
            continue
        lab = _move_label(m)
        if "blunder" in lab:
            sev = "blunder"
        elif "miss" in lab:
            sev = "miss"
        elif "mistake" in lab:
            sev = "mistake"
        else:
            continue
        fen_b = str(_first_key(m, ("fen_before", "fenBefore", "fen"), "") or "").strip()
        best_u = str(_first_key(m, ("best_uci", "bestUci", "best_move_uci", "best"), "") or "").strip()
        played_u = str(_first_key(m, ("move_uci", "uci"), "") or "").strip()
        if not fen_b or len(best_u) < 4 or best_u == played_u:
            continue
        ply = int(_first_key(m, ("ply", "ply_number", "plyNumber"), i + 1) or (i + 1))
        played_san, best_san, concept, reason = _detect_missed_concept_detail(fen_b, best_u, played_u, om)
        items.append({
            "move_number": (ply + 1) // 2,
            "ply": ply,
            "fen_before": fen_b,
            "played_uci": played_u,
            "played_san": played_san,
            "best_uci": best_u,
            "best_san": best_san,
            "severity": sev,
            "concept": concept,
            "reason": reason,
        })
    return items


def _game_signature(in_moves, player_color):
    import hashlib
    ids = []
    for m in (in_moves or []):
        ids.append(str(_first_key(m, ("move_uci", "uci", "san", "move", "fen_before"), "")) if isinstance(m, dict) else str(m))
    return hashlib.md5(("|".join(ids) + "#" + str(player_color)).encode("utf-8")).hexdigest()


def _post_game_review_to_algo(in_moves, out_moves, payload, white_elo, black_elo, game_result):
    """Serious Mode only. Calls POST /api/algo/log_game in-process (Flask test client)."""
    try:
        from adaptive_chess_algorithm import get_play_mode
        if get_play_mode() != "serious":
            return {"skipped": "guest_mode"}
    except Exception:
        return {"skipped": "algo_unavailable"}
    if str(payload.get("log_serious", "1")).lower() in ("0", "false", "no", "off"):
        return {"skipped": "disabled_by_client"}
    player_color = _first_key(payload, ("player_color", "user_color", "human_color"), "")
    if not str(player_color).strip():
        player_color = request.form.get("player_color", "") if request.form else ""
    if not str(player_color).strip():
        return {"skipped": "player_color_missing"}
    sig = _game_signature(in_moves, player_color)
    with _LOGGED_SIGS_LOCK:  # JC_P4: reserve atomically BEFORE posting (closes double-log race)
        if sig in _LOGGED_GAME_SIGS:
            return {"skipped": "already_logged"}
        _LOGGED_GAME_SIGS.append(sig)
        del _LOGGED_GAME_SIGS[:-200]
    try:
        phase, motifs, blunders, weak = _collect_serious_game_feedback(in_moves, out_moves, player_color)
    except Exception:
        with _LOGGED_SIGS_LOCK:
            if sig in _LOGGED_GAME_SIGS:
                _LOGGED_GAME_SIGS.remove(sig)
        raise
    user_white = str(player_color).strip().lower().startswith("w")
    opp_elo = black_elo if user_white else white_elo
    body = {
        "result": str(game_result or "played"),
        "opponent_elo": int(opp_elo or payload.get("opponent_elo") or 1200),
        "moves": max(1, len(out_moves or []) // 2),
        "blunders": int(blunders),
        "blunder_phase": phase,
        "missed_motifs": motifs,
    }
    try:
        resp = app.test_client().post('/api/algo/log_game', json=body)
        data = resp.get_json(silent=True) or {}
    except Exception as exc:
        with _LOGGED_SIGS_LOCK:
            if sig in _LOGGED_GAME_SIGS:
                _LOGGED_GAME_SIGS.remove(sig)
        return {"skipped": "post_failed", "error": str(exc)}
    # (sig already reserved under _LOGGED_SIGS_LOCK above)
    try:
        from datetime import datetime as _dt_gb
        from adaptive_chess_algorithm import save_game_blunder_puzzles as _save_gb
        _now_gb = _dt_gb.now()
        _played_str = _now_gb.strftime("%d %b %Y") + " | " + _now_gb.strftime("%I:%M %p")
        gb_items = _extract_game_blunder_puzzles(in_moves, out_moves, player_color)
        gb_meta = {
            "opponent_name": str(payload.get("opponent_name") or ("Bot (%d)" % int(opp_elo or 1200))),
            "opponent_elo": int(opp_elo or payload.get("opponent_elo") or 1200),
            "player_color": "white" if user_white else "black",
            "opening_name": str(payload.get("opening_name") or ""),
            "game_result": str(game_result or "*"),
            "played_at": _played_str,
        }
        gb_res = _save_gb(sig, gb_meta, gb_items)
        data["blunder_puzzles_saved"] = int(gb_res.get("saved", 0)) if isinstance(gb_res, dict) else 0
    except Exception as _gb_exc:
        data["blunder_puzzles_saved"] = 0
        data["blunder_puzzles_error"] = str(_gb_exc)
    data["sent"] = body
    data["weak_moves"] = weak
    return data


@app.route('/classify_game', methods=['POST'])
def classify_whole_game():
    if chess_classifier is None:
        return jsonify({"status": "error", "message": "chess_classifier.py missing"}), 500
    try:
        payload = request.get_json(silent=True) or {}
        moves_list = payload.get('moves')
        if moves_list is None:
            raw_m = request.form.get('moves', '[]')
            moves_list = json.loads(raw_m)
        player_elo = int(float(payload.get('player_elo', request.form.get('player_elo', 1200)) or 1200))
        raw_w_elo = payload.get('white_elo', request.form.get('white_elo'))
        raw_b_elo = payload.get('black_elo', request.form.get('black_elo'))
        white_elo = int(float(raw_w_elo)) if raw_w_elo not in (None, '', 'null') else None
        black_elo = int(float(raw_b_elo)) if raw_b_elo not in (None, '', 'null') else None
        game_result = payload.get('result', request.form.get('result'))
        import inspect as _insp
        _sig_params = _insp.signature(chess_classifier.classify_full_game).parameters
        _clf_kw = {"opening_fen_index": OPENING_FEN_INDEX, "player_elo": player_elo}
        if "white_elo" in _sig_params:
            _clf_kw["white_elo"] = white_elo
        if "black_elo" in _sig_params:
            _clf_kw["black_elo"] = black_elo
        if "result" in _sig_params:
            _clf_kw["result"] = game_result
        out = chess_classifier.classify_full_game(moves_list, **_clf_kw)
        algo_log = None
        try:
            algo_log = _post_game_review_to_algo(moves_list, out.get("moves"), payload, white_elo, black_elo, game_result)
        except Exception as _alg_exc:
            algo_log = {"skipped": "hook_error", "error": str(_alg_exc)}
        return jsonify({"status": "ok", "moves": out["moves"], "summary": out["summary"], "algo_log": algo_log})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400


@app.route('/update_engine', methods=['POST'])
def update_engine():
    _bump_analysis_epoch()
    if 'hash' in request.form:
        engine_state["hash"] = _jc_clamp_hw(engine_state.get("threads", 1), request.form.get('hash', 32))[1]
    if 'threads' in request.form:
        engine_state["threads"] = _jc_clamp_hw(request.form.get('threads', 1), engine_state.get("hash", 32))[0]
    if 'use_nnue' in request.form:
        engine_state["use_nnue"] = (str(request.form.get('use_nnue')).lower() in ['true', 'on', '1'])
    with engine_lock:
        applied = apply_hardware_settings_to_engine()
        return jsonify({
            "status": "success",
            "engine_name": engine_state["real_name"],
            "protocol": engine_state["protocol"].upper(),
            "applied": applied,
            "hash": engine_state["hash"],
            "threads": engine_state["threads"],
            "use_nnue": engine_state["use_nnue"]
        })


@app.route('/list_engines', methods=['GET'])
def list_engines():
    found = [
        {"id": "sf19", "name": "Stockfish 19 (Next-Gen NNUE)", "desc": "Ultra Deep NNUE + Multi-Core Search", "path": DEFAULT_ENGINE_PATH, "proto": "UCI", "preset": "sf19"},
        {"id": "sf18", "name": "Stockfish 18 (Ultra Tactical)", "desc": "Aggressive GM Tactical Engine", "path": DEFAULT_ENGINE_PATH, "proto": "UCI", "preset": "sf18"},
        {"id": "sf17", "name": "Stockfish 17.1 (in-built NNUE)", "desc": "Tournament GM Strength", "path": DEFAULT_ENGINE_PATH, "proto": "UCI", "preset": "sf17"},
        {"id": "sf16", "name": "Stockfish 16 (Pro Universal)", "desc": "Balanced Grandmaster Engine", "path": DEFAULT_ENGINE_PATH, "proto": "UCI", "preset": "sf16"},
        {"id": "sf15", "name": "Stockfish 15 (Classical)", "desc": "Solid Positional Engine", "path": DEFAULT_ENGINE_PATH, "proto": "UCI", "preset": "sf15"},
        {"id": "sf14", "name": ("Stockfish 15.1 (NNUE)" if os.name == "nt" else "Stockfish 19 (Next-Gen NNUE)"), "desc": "Fast Attacking Engine", "path": DEFAULT_ENGINE_PATH, "proto": "UCI", "preset": ("sf15" if os.name == "nt" else "sf19")}
    ]
    scan_paths = [ENGINES_DIR]
    if BUNDLED_ENGINES_DIR != ENGINES_DIR:
        scan_paths.append(BUNDLED_ENGINES_DIR)
    if os.name != 'nt':
        scan_paths.extend(["/usr/games", "/usr/bin", "/usr/local/bin"])

    seen = {DEFAULT_ENGINE_PATH}
    for sdir in scan_paths:
        if os.path.exists(sdir):
            for fname in sorted(os.listdir(sdir)):
                low = fname.lower()
                if low in ["xphalanx", "gamazons"] or low.endswith(IGNORED_ENGINE_EXTS):
                    continue
                if sdir in (ENGINES_DIR, BUNDLED_ENGINES_DIR) or any(k in low for k in ["stockfish", "fairy", "toga", "phalanx", "fruit"]):
                    fpath = os.path.join(sdir, fname)
                    if os.path.isfile(fpath) and fpath not in seen:
                        seen.add(fpath)
                        p_type = "XBoard" if any(x in low for x in ["phalanx", "fairymax"]) else "UCI"
                        found.append({"id": fname, "name": f"{fname.capitalize()}", "desc": f"{fpath} ({p_type})", "path": fpath, "proto": p_type, "preset": fname})
    return jsonify({
        "engines": found,
        "current": engine_state["path"],
        "preset": engine_state["preset"],
        "real_name": engine_state["real_name"],
        "protocol": engine_state["protocol"].upper(),
        "hash": engine_state["hash"],
        "threads": engine_state["threads"],
        "use_nnue": engine_state["use_nnue"]
    })


@app.route('/switch_engine', methods=['POST'])
def switch_engine():
    _bump_analysis_epoch()
    new_path = request.form.get('path', '').strip() or DEFAULT_ENGINE_PATH
    preset = request.form.get('preset', '').strip()
    if new_path and not os.path.exists(new_path):
        resolved = None
        for base in (APP_DIR, BUNDLE_DIR):
            cand = os.path.join(base, new_path)
            if os.path.exists(cand):
                resolved = cand
                break
        if not resolved:
            resolved = shutil.which(new_path)
        if resolved:
            new_path = resolved
        else:
            return jsonify({"status": "error", "message": f"Path not found: {new_path}"})
    with engine_lock:
        try:
            ensure_Engine_Loaded(new_path, preset)
            save_hw_config()
            return jsonify({
                "status": "success",
                "current": engine_state["path"],
                "real_name": engine_state["real_name"],
                "protocol": engine_state["protocol"].upper()
            })
        except Exception as e:
            return jsonify({"status": "error", "message": str(e)})


@app.route('/install_extra_engines', methods=['POST'])
def install_extra_engines():
    if os.name == 'nt':
        return jsonify({
            "status": "error",
            "message": "Windows par extra 32-bit engines download karke engines/ folder mein rakhein."
        })
    try:
        subprocess.run(["apt-get", "update"], timeout=30)
        subprocess.run(["apt-get", "install", "-y", "fairy-stockfish", "toga2", "phalanx", "fruit"], timeout=90)
        return jsonify({"status": "success", "message": "Extra engines installed!"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)})


@app.route('/save_to_device_storage', methods=['POST'])
def save_to_device_storage():
    pgn_content = request.form.get('pgn', '').strip()
    file_name = request.form.get('filename', '').strip()

    if not pgn_content:
        return jsonify({"status": "error", "message": "No PGN data received"}), 400

    if not file_name:
        file_name = f"Match_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pgn"

    target_dir = None
    if os.name != 'nt':
        possible_dirs = [
            "/storage/emulated/0/ChessAIPro",
            "/sdcard/ChessAIPro",
            os.path.expanduser("~/storage/shared/ChessAIPro")
        ]
        for d in possible_dirs:
            try:
                os.makedirs(d, exist_ok=True)
                if os.path.exists(d) and os.access(d, os.W_OK):
                    target_dir = d
                    break
            except Exception:
                continue

    if not target_dir:
        target_dir = os.path.join(APP_DIR, 'saved_pgn_matches')
        os.makedirs(target_dir, exist_ok=True)

    file_path = os.path.join(target_dir, file_name)
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(pgn_content)
        return jsonify({
            "status": "success",
            "folder": target_dir,
            "filename": file_name,
            "path": file_path
        })
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================================================
# DUAL LAUNCHER: TRUE PURE NATIVE APP WINDOW (PyQt5 WebEngine) + FIREFOX WEB
# - Default (`JohnnyChess.exe`): Opens 100% Pure Native Desktop Window (NO browser!)
# - `--firefox` (`JohnnyChess.exe --firefox`): Opens same UI in Firefox browser
# - Termux / Linux headless: Runs Flask/Waitress server cleanly as usual
# ============================================================================
def _log_launch(msg):
    """Write lightweight startup diagnostics to johnny_launcher.log."""
    line = "[%s] %s\n" % (datetime.now().strftime('%H:%M:%S'), msg)
    for base in (APP_DIR, os.path.join(os.environ.get('LOCALAPPDATA') or tempfile.gettempdir(), 'JohnnyChess')):
        try:
            os.makedirs(base, exist_ok=True)
            with open(os.path.join(base, 'johnny_launcher.log'), 'a', encoding='utf-8') as lf:
                lf.write(line)
            return
        except Exception:
            continue


def _reset_launch_log():
    for base in (APP_DIR, os.path.join(os.environ.get('LOCALAPPDATA') or tempfile.gettempdir(), 'JohnnyChess')):
        try:
            p = os.path.join(base, 'johnny_launcher.log')
            if os.path.isfile(p):
                with open(p, 'w', encoding='utf-8') as lf:
                    lf.write("")
                return
        except Exception:
            continue


def _find_running_server_port(start_port=5000, max_tries=6):
    for p in range(start_port, start_port + max_tries):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/ping_johnny" % p, timeout=0.45) as resp:
                if resp.status == 200 and b"johnny_chess" in resp.read():
                    return p
        except Exception:
            pass
    return None


def _pick_free_port(start_port=5000, max_tries=10):
    for p in range(start_port, start_port + max_tries):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(('127.0.0.1', p))
            s.close()
            return p
        except OSError:
            s.close()
    return start_port


def _wait_for_port(port, timeout_sec=10.0):
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            s = socket.create_connection(('127.0.0.1', port), timeout=0.25)
            s.close()
            return True
        except OSError:
            time.sleep(0.15)
    return False


def _find_windows_app_path(exe_name):
    """Locate firefox.exe via Windows Registry App Paths."""
    if os.name != 'nt':
        return ""
    try:
        import winreg
        subkey = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\\" + exe_name
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hive, subkey) as k:
                    val, _ = winreg.QueryValueEx(k, None)
                    if val:
                        val = val.strip().strip('"')
                        if os.path.isfile(val):
                            return val
            except OSError:
                continue
    except Exception:
        pass
    return ""


def _find_firefox_exe():
    reg_path = _find_windows_app_path("firefox.exe")
    if reg_path:
        return reg_path
    candidates = [
        os.path.join(os.environ.get('ProgramFiles', r'C:\Program Files'), r'Mozilla Firefox\firefox.exe'),
        os.path.join(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'), r'Mozilla Firefox\firefox.exe'),
        os.path.join(os.environ.get('LocalAppData', ''), r'Mozilla Firefox\firefox.exe'),
        shutil.which('firefox') or ''
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return ""


def _safe_popen(cmd, maximized=False):
    """Spawn GUI process safely from PyInstaller --windowed on Windows 7 (fixes WinError 6)."""
    kwargs = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == 'nt' and maximized:
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 3  # SW_SHOWMAXIMIZED
        kwargs["startupinfo"] = si
    return subprocess.Popen(cmd, **kwargs)


def _open_url_in_normal_firefox(url):
    ff_exe = _find_firefox_exe()
    if ff_exe:
        try:
            _log_launch("Opening normal Firefox: %s %s" % (ff_exe, url))
            _safe_popen([ff_exe, url], maximized=False)
            return True
        except Exception as e:
            _log_launch("Normal Firefox spawn failed: %s" % e)
    if os.name == 'nt':
        try:
            os.startfile(url)
            return True
        except Exception as e:
            _log_launch("os.startfile failed: %s" % e)
    try:
        webbrowser.open(url)
        return True
    except Exception as e:
        _log_launch("webbrowser.open failed: %s" % e)
    return False


def _run_flask_server(port):
    if not IS_FROZEN:
        try:
            print(
                "Johnny Chess running on http://127.0.0.1:%d | Engine: %s"
                % (port, engine_state.get("real_name", "Unknown")),
                flush=True,
            )
        except Exception:
            pass
    try:
        import logging
        logging.getLogger('waitress.queue').setLevel(logging.ERROR)
        logging.getLogger('waitress').setLevel(logging.ERROR)
        from waitress import serve
        serve(app, host='127.0.0.1', port=port, threads=4, channel_timeout=120)
    except ImportError:
        app.run(host='127.0.0.1', port=port, debug=False, use_reloader=False)


def _launch_pure_native_qt_window(port, is_owner=True):
    """
    Open a 100% Pure Native Windows Desktop Application Window using PyQt5 + QtWebEngine.
    - ZERO external browser (never opens Firefox / Chrome / Edge!)
    - Own Windows 7 taskbar icon (`johnny_chess.ico`) & native titlebar
    - Exact same modern UI, HD badges, Live Graph, Coach Reasoning & PGN Drag-and-Drop
    - Tuned for 1GB RAM / Windows 7 32-bit (software OpenGL, low V8 heap, no sandbox)
    Returns True if native window ran and exited cleanly, False if PyQt5 is unavailable.
    """
    os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
    os.environ.setdefault("QT_OPENGL", "software")
    os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "1")
    os.environ.setdefault(
        "QTWEBENGINE_CHROMIUM_FLAGS",
        "--disable-gpu --disable-gpu-compositing --no-sandbox --disable-dev-shm-usage --js-flags=--max-old-space-size=128"
    )

    try:
        from PyQt5.QtCore import Qt, QUrl
        from PyQt5.QtGui import QIcon
        from PyQt5.QtWidgets import QApplication, QMainWindow, QFileDialog
        from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEngineProfile, QWebEnginePage, QWebEngineSettings
    except Exception as imp_err:
        _log_launch("PyQt5/QtWebEngine unavailable: %s" % imp_err)
        return False

    _wait_for_port(port, timeout_sec=12.0)
    url = "http://127.0.0.1:%d" % port
    _log_launch("Opening Pure Native QtWebEngine Window: %s" % url)

    try:
        QApplication.setAttribute(Qt.AA_UseSoftwareOpenGL, True)
    except Exception:
        pass

    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName("Johnny Chess")

    # Locate native icon
    icon_path = ""
    for cand in (
        os.path.join(APP_DIR, "johnny_chess.ico"),
        os.path.join(BUNDLE_DIR, "johnny_chess.ico"),
    ):
        if os.path.isfile(cand):
            icon_path = cand
            break
    if icon_path:
        qt_app.setWindowIcon(QIcon(icon_path))

    # Persistent profile inside writable folder so player ELO / board themes / settings persist
    prof_dir = os.path.join(APP_DIR, "qt_profile")
    try:
        os.makedirs(prof_dir, exist_ok=True)
    except Exception:
        local_base = os.environ.get('LOCALAPPDATA') or tempfile.gettempdir()
        prof_dir = os.path.join(local_base, "JohnnyChess", "qt_profile")
        os.makedirs(prof_dir, exist_ok=True)

    profile = QWebEngineProfile("JohnnyChessProfile", qt_app)
    profile.setPersistentStoragePath(os.path.join(prof_dir, "storage"))
    profile.setCachePath(os.path.join(prof_dir, "cache"))
    profile.setPersistentCookiesPolicy(QWebEngineProfile.ForcePersistentCookies)

    # Handle file downloads natively: silent Downloads folder for .jcbackup, clean dialog for .pgn
    def _on_download(download_item):
        try:
            suggested = os.path.basename(download_item.path() or "match.pgn")
            low_name = suggested.lower()
            if low_name.endswith(".jcbackup"):
                bdir = _jc_v49_backup_dir() or os.path.join(os.path.expanduser("~"), "Downloads", "JohnnyChess_Backup")
                os.makedirs(bdir, exist_ok=True)
                download_item.setPath(os.path.join(bdir, suggested))
                download_item.accept()
                return
            pgn_dir = _jc_v49_backup_dir() or os.path.join(APP_DIR, "saved_pgn_matches")
            os.makedirs(pgn_dir, exist_ok=True)
            default_path = os.path.join(pgn_dir, suggested)
            flt = "PGN Files (*.pgn);;All Files (*.*)" if low_name.endswith(".pgn") else "All Files (*.*)"
            save_path, _ = QFileDialog.getSaveFileName(win, "Save Chess File", default_path, flt)
            if save_path:
                download_item.setPath(save_path)
                download_item.accept()
            else:
                download_item.cancel()
        except Exception:
            try:
                download_item.accept()
            except Exception:
                pass

    profile.downloadRequested.connect(_on_download)

    class JohnnyMainWindow(QMainWindow):
        def keyPressEvent(self, event):
            try:
                if event.key() == Qt.Key_F11:
                    if self.isFullScreen():
                        self.showNormal()
                        self.showMaximized()
                    else:
                        self.showFullScreen()
                    event.accept()
                    return
                if event.key() == Qt.Key_Escape and self.isFullScreen():
                    self.showNormal()
                    self.showMaximized()
                    event.accept()
                    return
            except Exception:
                pass
            super().keyPressEvent(event)

        def closeEvent(self, event):
            _log_launch("Native window closed; cleaning up engines.")
            event.accept()
            if is_owner:
                _cleanup_engine()
                _cleanup_deep_engine()
                _cleanup_chessis_bot()
                qt_app.quit()
                os._exit(0)

    win = JohnnyMainWindow()
    win.setWindowTitle("Johnny Chess — Offline Desktop Arena")
    if icon_path:
        win.setWindowIcon(QIcon(icon_path))
    win.setMinimumSize(820, 560)

    view = QWebEngineView(win)
    page = QWebEnginePage(profile, view)
    view.setPage(page)

    settings = view.settings()
    settings.setAttribute(QWebEngineSettings.JavascriptEnabled, True)
    settings.setAttribute(QWebEngineSettings.LocalStorageEnabled, True)
    settings.setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, True)
    try:
        settings.setAttribute(QWebEngineSettings.PlaybackRequiresUserGesture, False)
    except Exception:
        pass
    try:
        settings.setAttribute(QWebEngineSettings.FullScreenSupportEnabled, True)
    except Exception:
        pass

    def _on_fullscreen_requested(req):
        try:
            req.accept()
            if req.toggleOn():
                win.showFullScreen()
            else:
                win.showNormal()
                win.showMaximized()
        except Exception:
            pass

    try:
        page.fullScreenRequested.connect(_on_fullscreen_requested)
    except Exception:
        pass

    view.setUrl(QUrl(url))
    win.setCentralWidget(view)
    win.showMaximized()

    qt_app.exec_()
    if is_owner:
        _cleanup_engine()
        _cleanup_deep_engine()
        _cleanup_chessis_bot()
    return True


def run_johnny_chess():
    _reset_launch_log()
    use_normal_firefox = ('--firefox' in sys.argv) or ('--browser' in sys.argv)
    _log_launch("Start JohnnyChess | frozen=%s | firefox_mode=%s | app_dir=%s" % (IS_FROZEN, use_normal_firefox, APP_DIR))

    existing_port = _find_running_server_port(5000, 6)
    if existing_port is not None:
        _log_launch("Reusing existing server on port %d" % existing_port)
        if not IS_FROZEN:
            try:
                print(
                    "Johnny Chess is already running on http://127.0.0.1:%d (stop old process first to reload code)"
                    % existing_port,
                    flush=True,
                )
            except Exception:
                pass
        if use_normal_firefox or os.name != 'nt':
            _open_url_in_normal_firefox("http://127.0.0.1:%d" % existing_port)
        else:
            if not _launch_pure_native_qt_window(existing_port, is_owner=False):
                _open_url_in_normal_firefox("http://127.0.0.1:%d" % existing_port)
        sys.exit(0)

    threading.Thread(target=_boot_initial_engine, daemon=True).start()  # Parallel fast startup
    _log_launch("Engine state: %s | path=%s" % (engine_state['real_name'], engine_state['path']))
    port = _pick_free_port(5000)
    _log_launch("Serving on http://127.0.0.1:%d" % port)

    # 1. Explicit Firefox Web mode OR Linux/Termux server mode
    if use_normal_firefox or os.name != 'nt':
        if use_normal_firefox:
            def _open_later():
                _wait_for_port(port, timeout_sec=10.0)
                _open_url_in_normal_firefox("http://127.0.0.1:%d" % port)
            threading.Thread(target=_open_later, daemon=True).start()
        _run_flask_server(port)
        return

    # 2. Pure Native Windows Desktop Mode (Default when clicking Johnny Chess)
    threading.Thread(target=_run_flask_server, args=(port,), daemon=True).start()
    launched_native = _launch_pure_native_qt_window(port, is_owner=True)
    if not launched_native:
        # Fallback only if PyQt5 wasn't bundled (e.g. running raw python app.py without PyQt5)
        _wait_for_port(port, timeout_sec=8.0)
        _open_url_in_normal_firefox("http://127.0.0.1:%d" % port)
        while True:
            time.sleep(1.0)



try:
    from puzzle_routes import puzzle_bp
    app.register_blueprint(puzzle_bp)
except Exception as _pe:
    print('[WARN] Puzzle module skipped:', _pe)


# --- JOHNNY_ENGINE_REASONING_API ---
try:
    from engine_reasoning_connector import analyze_tactic_reasoning as _sf_tactic_reason, explain_blunder_attempt as _sf_explain_attempt
    @app.route("/api/puzzles/engine_reasoning", methods=["POST"])
    def api_puzzle_engine_reasoning():
        data = request.get_json(silent=True) or {}
        fen = data.get("fen", "")
        played = data.get("move", "")
        if not fen:
            return jsonify({"ok": False, "error": "Missing FEN"}), 400
        return jsonify(_sf_tactic_reason(fen, played, theme_hint=data.get("theme", "")))

    @app.route("/api/algo/explain_move_attempt", methods=["POST"])
    def api_algo_explain_move_attempt():
        data = request.get_json(silent=True) or {}
        fen_b = str(data.get("fen_before") or "").strip()
        if not fen_b:
            return jsonify({"ok": False, "error": "Missing fen_before"}), 400
        return jsonify(_sf_explain_attempt(
            fen_b,
            tried_uci=str(data.get("tried_uci") or ""),
            best_uci=str(data.get("best_uci") or ""),
            lang=str(data.get("lang") or "en"),
        ))

except Exception as _erc_err:
    print("Engine reasoning connector warning:", _erc_err)
# --- END_JOHNNY_ENGINE_REASONING_API ---


# --- JOHNNY_PROGRESS_COUNTER_AND_ELO_HOOK ---
try:
    from puzzle_progress_and_elo import register_progress_and_elo_hooks as _reg_prog_elo
    _reg_prog_elo(app)
except Exception as _ppe_err:
    print("Progress/Elo hook warning:", _ppe_err)
# --- END_JOHNNY_PROGRESS_COUNTER_AND_ELO_HOOK ---


# --- JOHNNY_V6_ADAPTIVE_ALGO_HOOK ---
try:
    from adaptive_chess_algorithm import register_adaptive_algorithm_routes as _reg_algo_routes
    _reg_algo_routes(app)
except Exception as _alg_err:
    print("Adaptive algorithm hook warning:", _alg_err)
# --- END_JOHNNY_V6_ADAPTIVE_ALGO_HOOK ---

# --- JOHNNY_OFFLINE_PIECES_HOOK ---
try:
    from offline_pieces_resolver import register_offline_pieces_resolver as _reg_off_pieces
    _reg_off_pieces(app)
except Exception as _op_err:
    print("Offline pieces hook warning:", _op_err)
# --- END_JOHNNY_OFFLINE_PIECES_HOOK ---


# --- JOHNNY_BOT_REALISM_GUARD_HOOK ---
try:
    from bot_realism_guard import register_bot_realism_guard as _reg_bot_guard
    _reg_bot_guard(app)
except Exception as _bg_err:
    print("Bot realism guard warning:", _bg_err)
# --- END_JOHNNY_BOT_REALISM_GUARD_HOOK ---


# --- JOHNNY_OPENING_ACADEMY_HOOK ---
try:
    from opening_academy import register_opening_academy as _reg_opening_academy
    _reg_opening_academy(app)
except Exception as _oa_err:
    print("Opening Academy hook warning:", _oa_err)
# --- END_JOHNNY_OPENING_ACADEMY_HOOK ---


# === JOHNNY_WIN7_NOCACHE_AND_AUTOFIND ===
@app.after_request
def _johnny_nocache_ui_assets(resp):
    try:
        ct = str(resp.headers.get("Content-Type") or "").lower()
        p = str(getattr(request, "path", "") or "").lower()
        if (
            "text/html" in ct
            or "javascript" in ct
            or "text/css" in ct
            or p == "/"
            or p.endswith(".js")
            or p.endswith(".css")
        ):
            resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            resp.headers["Pragma"] = "no-cache"
            resp.headers["Expires"] = "0"
        elif any(p.endswith(ext) for ext in (".png", ".svg", ".webp", ".jpg", ".mp3", ".ogg", ".webm")) or "/static/pieces/" in p or "/bundle/assets/" in p:
            resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    except Exception:
        pass
    return resp


try:
    import win_tar_autofinder as _win_tar_af
    _win_tar_af.start_background_autofind()

    @app.route("/api/puzzle_bundle_status", methods=["GET"])
    def api_puzzle_bundle_status():
        return jsonify({"ok": True, "status": _win_tar_af.get_autofind_status()})
except Exception:
    pass
# === END_JOHNNY_WIN7_NOCACHE_AND_AUTOFIND ===


# === JOHNNY_MY_GAME_PUZZLES_HOOK ===
try:
    import my_game_puzzles as _jc_mgp
    _jc_mgp.register_my_game_puzzles_routes(app)
except Exception as _mgp_err:
    print("[MyGamePuzzles] Hook warning:", _mgp_err)
# === END_JOHNNY_MY_GAME_PUZZLES_HOOK ===


# === JOHNNY_OFFICIAL_SF_ROUTES ===
try:
    import stockfish_official_manager as _jc_sfm
    _jc_sfm.register_stockfish_official_routes(app)
except Exception as _sfm_err:
    print("[StockfishOfficial] Hook warning:", _sfm_err)
# === END_JOHNNY_OFFICIAL_SF_ROUTES ===


# === JC_P4_APPLIED_HW_ROUTE ===
@app.route("/api/engine/applied_hw", methods=["GET"])
def api_engine_applied_hw():
    mt, mh, tier = _jc_hw_caps()
    return jsonify({
        "ok": True, "tier": tier, "ram_gb": round(_jc_total_ram_gb(), 1),
        "caps": {"threads": mt, "hash_mb": mh},
        "selected": {"threads": engine_state.get("threads"), "hash_mb": engine_state.get("hash"),
                     "use_nnue": bool(engine_state.get("use_nnue"))},
        "applied_hw": engine_state.get("applied_hw") or {},
    })
# === END_JC_P4_APPLIED_HW_ROUTE ===


def _jc_real_startup_engine(fallback=''):
    try:
        import stockfish_official_manager as _sfm
        return _sfm.get_real_engine_info().get('id_name') or fallback
    except Exception:
        return fallback

# === JOHNNY_BOARD_EDITOR_ENGINE_API_V1 ===
import random as _jc_be_rand
import shutil as _jc_be_shutil
import subprocess as _jc_be_sub
import threading as _jc_be_thr
import time as _jc_be_time

_JC_BE_LOCK = _jc_be_thr.Lock()
_JC_BE_PROC = None
_JC_BE_SF_BIN = None
_JC_BE_FAIRY_PROC = None
_JC_BE_FAIRY_BIN = None

def _jc_be_find_stockfish():
    global _JC_BE_SF_BIN
    if _JC_BE_SF_BIN and os.path.isfile(_JC_BE_SF_BIN):
        return _JC_BE_SF_BIN
    base = os.path.dirname(os.path.abspath(__file__))
    cands = [
        globals().get("STOCKFISH_PATH"),
        globals().get("ENGINE_PATH"),
        os.environ.get("STOCKFISH_PATH"),
        os.path.join(base, "engines", "stockfish"),
        os.path.join(base, "engines", "stockfish.exe"),
        os.path.join(base, "stockfish"),
        os.path.join(base, "stockfish.exe"),
        _jc_be_shutil.which("stockfish"),
    ]
    for c in cands:
        if c and isinstance(c, str) and os.path.isfile(c):
            _JC_BE_SF_BIN = c
            return c
    return None

def _jc_be_find_fairy():
    global _JC_BE_FAIRY_BIN
    if _JC_BE_FAIRY_BIN and os.path.isfile(_JC_BE_FAIRY_BIN):
        return _JC_BE_FAIRY_BIN
    base = os.path.dirname(os.path.abspath(__file__))
    sf_bin = _jc_be_find_stockfish()
    sf_dir = os.path.dirname(sf_bin) if sf_bin else ""
    cands = [
        os.environ.get("FAIRY_STOCKFISH_PATH"),
        os.path.join(sf_dir, "libfairystockfish.so") if sf_dir else "",
        os.path.join(sf_dir, "fairy-stockfish.exe") if sf_dir else "",
        os.path.join(sf_dir, "fairy-stockfish") if sf_dir else "",
        os.path.join(base, "engines", "fairy-stockfish"),
        os.path.join(base, "engines", "fairy-stockfish.exe"),
        os.path.join(base, "engines", "fairy-stockfish-largeboard.exe"),
        os.path.join(base, "engines", "fairy-stockfish-largeboard_x86-32.exe"),
        os.path.join(base, "engines", "fairy-stockfish-largeboard_x86-64.exe"),
        os.path.join(base, "fairy-stockfish"),
        os.path.join(base, "fairy-stockfish.exe"),
        _jc_be_shutil.which("fairy-stockfish"),
    ]
    for c in cands:
        if c and isinstance(c, str) and os.path.isfile(c):
            _JC_BE_FAIRY_BIN = c
            return c
    return None

def _jc_be_kill(proc):
    if proc is not None:
        try:
            proc.terminate()
            proc.wait(timeout=0.4)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

def _jc_be_reset_proc():
    global _JC_BE_PROC
    _jc_be_kill(_JC_BE_PROC)
    _JC_BE_PROC = None

def _jc_be_reset_fairy():
    global _JC_BE_FAIRY_PROC
    _jc_be_kill(_JC_BE_FAIRY_PROC)
    _JC_BE_FAIRY_PROC = None

def _jc_be_spawn_uci(bin_path, is_fairy=False):
    kw = {
        "stdin": _jc_be_sub.PIPE,
        "stdout": _jc_be_sub.PIPE,
        "stderr": _jc_be_sub.DEVNULL,
        "universal_newlines": True,
        "bufsize": 1,
    }
    if os.name == "nt" and hasattr(_jc_be_sub, "CREATE_NO_WINDOW"):
        kw["creationflags"] = _jc_be_sub.CREATE_NO_WINDOW
    proc = _jc_be_sub.Popen([bin_path], **kw)
    proc.stdin.write("uci\n")
    proc.stdin.flush()
    while True:
        ln = proc.stdout.readline()
        if not ln:
            break
        if ln.strip() == "uciok":
            break
    opts = "setoption name Threads value 1\nsetoption name Hash value 16\n"
    if is_fairy:
        opts += "setoption name Use NNUE value false\nsetoption name UCI_Variant value chess\n"
    opts += "isready\n"
    proc.stdin.write(opts)
    proc.stdin.flush()
    while True:
        ln = proc.stdout.readline()
        if not ln:
            break
        if ln.strip() == "readyok":
            break
    return proc

def _jc_be_ensure_proc():
    global _JC_BE_PROC
    if _JC_BE_PROC is not None and _JC_BE_PROC.poll() is None:
        return _JC_BE_PROC
    sf = _jc_be_find_stockfish()
    if not sf:
        return None
    _JC_BE_PROC = _jc_be_spawn_uci(sf, is_fairy=False)
    return _JC_BE_PROC

def _jc_be_ensure_fairy():
    global _JC_BE_FAIRY_PROC
    if _JC_BE_FAIRY_PROC is not None and _JC_BE_FAIRY_PROC.poll() is None:
        return _JC_BE_FAIRY_PROC
    fb = _jc_be_find_fairy()
    if not fb:
        return None
    _JC_BE_FAIRY_PROC = _jc_be_spawn_uci(fb, is_fairy=True)
    return _JC_BE_FAIRY_PROC

def _jc_be_run_uci_query(proc, fen, movetime, elo, engine_label):
    if 1320 <= elo <= 2850:
        proc.stdin.write("setoption name UCI_LimitStrength value true\n")
        proc.stdin.write("setoption name UCI_Elo value " + str(elo) + "\n")
        go_cmd = "go movetime " + str(min(movetime, 260)) + "\n"
    elif 0 < elo < 1320:
        sk = max(0, min(8, int((elo - 400) / 115)))
        d_lim = 1 if elo <= 550 else (2 if elo <= 850 else (3 if elo <= 1100 else 5))
        proc.stdin.write("setoption name UCI_LimitStrength value false\n")
        proc.stdin.write("setoption name Skill Level value " + str(sk) + "\n")
        go_cmd = "go depth " + str(d_lim) + "\n"
    else:
        proc.stdin.write("setoption name UCI_LimitStrength value false\n")
        proc.stdin.write("setoption name Skill Level value 20\n")
        go_cmd = "go movetime " + str(movetime) + "\n"

    proc.stdin.write("isready\n")
    proc.stdin.flush()
    while True:
        ln = proc.stdout.readline()
        if not ln:
            return None
        if ln.strip() == "readyok":
            break

    proc.stdin.write("position fen " + fen + "\n")
    proc.stdin.write(go_cmd)
    proc.stdin.flush()

    best_uci = ""
    depth = 0
    cp_val = None
    mate_val = None
    pv_str = ""
    turn_black = (" b " in (" " + fen + " "))

    while True:
        ln = proc.stdout.readline()
        if not ln:
            return None
        s = ln.strip()
        if s.startswith("info ") and " pv " in s:
            parts = s.split()
            if "depth" in parts:
                try:
                    depth = int(parts[parts.index("depth") + 1])
                except Exception:
                    pass
            if "score" in parts:
                si = parts.index("score")
                if si + 2 < len(parts):
                    stype = parts[si + 1]
                    try:
                        sval = int(parts[si + 2])
                        if turn_black:
                            sval = -sval
                        if stype == "cp":
                            cp_val = sval
                            mate_val = None
                        elif stype == "mate":
                            mate_val = sval
                            cp_val = None
                    except Exception:
                        pass
            if "pv" in parts:
                pi = parts.index("pv")
                pv_str = " ".join(parts[pi + 1:pi + 5])
        elif s.startswith("bestmove"):
            parts = s.split()
            if len(parts) >= 2 and parts[1] != "(none)":
                best_uci = parts[1]
            break

    if not best_uci:
        return None

    if mate_val is not None:
        eval_text = ("+" if mate_val > 0 else "-") + "M" + str(abs(mate_val))
    elif cp_val is not None:
        v = cp_val / 100.0
        eval_text = ("+" if v >= 0 else "") + ("%.2f" % v)
    else:
        eval_text = "0.00"

    return {
        "ok": True,
        "uci": best_uci,
        "best_uci": best_uci,
        "cp": cp_val,
        "mate": mate_val,
        "eval_text": eval_text,
        "depth": depth,
        "pv": pv_str,
        "engine": engine_label,
    }

def _jc_be_fallback_python_engine(fen, elo=0, movetime_ms=300):
    """Tier-3 Unlimited-piece safety engine."""
    import chess as _ch
    try:
        board = _ch.Board(fen)
    except Exception as e:
        return {"ok": False, "error": "Invalid FEN: " + str(e)}

    legal = list(board.legal_moves)
    if not legal:
        return {"ok": False, "game_over": True, "error": "Game Over (No legal moves)"}

    PVAL = {
        _ch.PAWN: 100, _ch.KNIGHT: 320, _ch.BISHOP: 330,
        _ch.ROOK: 500, _ch.QUEEN: 900, _ch.KING: 0,
    }
    CENTER = {_ch.D4, _ch.E4, _ch.D5, _ch.E5}

    def eval_white(b):
        if b.is_checkmate():
            return -99999 if b.turn == _ch.WHITE else 99999
        if b.is_stalemate() or b.is_insufficient_material():
            return 0
        sc = 0
        for sq, pc in b.piece_map().items():
            v = PVAL.get(pc.piece_type, 0)
            if sq in CENTER:
                v += 18
            if pc.piece_type == _ch.PAWN:
                rk = _ch.square_rank(sq)
                v += (rk * 6) if pc.color == _ch.WHITE else ((7 - rk) * 6)
            sc += v if pc.color == _ch.WHITE else -v
        return sc

    def move_order_key(b, mv):
        score = 0
        if b.is_capture(mv):
            vic = b.piece_at(mv.to_square)
            att = b.piece_at(mv.from_square)
            score += 1000 + (PVAL.get(vic.piece_type, 100) if vic else 100) - (PVAL.get(att.piece_type, 0) // 10 if att else 0)
        if mv.promotion:
            score += PVAL.get(mv.promotion, 800)
        return score

    deadline = _jc_be_time.time() + max(0.15, min(movetime_ms / 1000.0, 0.85))
    maximizing_root = (board.turn == _ch.WHITE)
    depth = 2 if len(legal) <= 55 else 1

    def alphabeta(b, d, alpha, beta, is_max):
        if d <= 0 or _jc_be_time.time() > deadline:
            return eval_white(b)
        moves = list(b.legal_moves)
        if not moves:
            if b.is_check():
                return (-99000 - d) if is_max else (99000 + d)
            return 0
        moves.sort(key=lambda m: move_order_key(b, m), reverse=True)
        if len(moves) > 36:
            moves = moves[:36]
        if is_max:
            val = -1000000
            for m in moves:
                b.push(m)
                v = alphabeta(b, d - 1, alpha, beta, False)
                b.pop()
                if v > val:
                    val = v
                if val > alpha:
                    alpha = val
                if alpha >= beta:
                    break
            return val
        else:
            val = 1000000
            for m in moves:
                b.push(m)
                v = alphabeta(b, d - 1, alpha, beta, True)
                b.pop()
                if v < val:
                    val = v
                if val < beta:
                    beta = val
                if alpha >= beta:
                    break
            return val

    legal.sort(key=lambda m: move_order_key(board, m), reverse=True)
    scored = []
    for mv in legal[:64]:
        board.push(mv)
        sc = alphabeta(board, depth - 1, -1000000, 1000000, not maximizing_root)
        board.pop()
        scored.append((sc, mv))
        if _jc_be_time.time() > deadline and len(scored) >= 8:
            break

    scored.sort(key=lambda x: x[0], reverse=maximizing_root)
    chosen_sc, chosen_mv = scored[0]
    if 0 < elo <= 1100 and len(scored) > 1:
        pool = min(len(scored), 5 if elo <= 600 else 3)
        chosen_sc, chosen_mv = _jc_be_rand.choice(scored[:pool])

    mate_val = None
    cp_val = int(chosen_sc)
    if abs(chosen_sc) >= 90000:
        mate_val = 1 if chosen_sc > 0 else -1
        eval_text = ("+M1" if mate_val > 0 else "-M1")
        cp_val = None
    else:
        v = cp_val / 100.0
        eval_text = ("+" if v >= 0 else "") + ("%.2f" % v)

    return {
        "ok": True,
        "uci": chosen_mv.uci(),
        "best_uci": chosen_mv.uci(),
        "cp": cp_val,
        "mate": mate_val,
        "eval_text": eval_text,
        "depth": depth,
        "pv": chosen_mv.uci(),
        "engine": "unlimited-fallback",
    }

@app.route("/api/board_editor/engine", methods=["POST"])
def jc_board_editor_engine():
    data = request.get_json(silent=True) or {}
    fen = str(data.get("fen", "")).strip()
    if not fen:
        return jsonify({"ok": False, "error": "Missing FEN"}), 400
    try:
        movetime = int(data.get("movetime", 280))
    except Exception:
        movetime = 280
    movetime = max(80, min(movetime, 1500))
    try:
        elo = int(data.get("elo", 0))
    except Exception:
        elo = 0

    placement = fen.split()[0]
    w_cnt = sum(1 for ch in placement if ch in "KQRBNP")
    b_cnt = sum(1 for ch in placement if ch in "kqrbnp")
    needs_unlimited = ((w_cnt + b_cnt) > 32 or w_cnt > 16 or b_cnt > 16)

    with _JC_BE_LOCK:
        if not needs_unlimited:
            try:
                proc = _jc_be_ensure_proc()
                if proc is not None:
                    res = _jc_be_run_uci_query(proc, fen, movetime, elo, "stockfish")
                    if res is not None:
                        return jsonify(res)
                    _jc_be_reset_proc()
            except Exception:
                _jc_be_reset_proc()

        try:
            fproc = _jc_be_ensure_fairy()
            if fproc is not None:
                fres = _jc_be_run_uci_query(fproc, fen, movetime, elo, "fairy-stockfish")
                if fres is not None:
                    return jsonify(fres)
                _jc_be_reset_fairy()
        except Exception:
            _jc_be_reset_fairy()

    return jsonify(_jc_be_fallback_python_engine(fen, elo=elo, movetime_ms=movetime))
# === END_JOHNNY_BOARD_EDITOR_ENGINE_API_V1 ===

# === JOHNNY_BULLET_PANIC_AND_CUSTOM_FEN_GUARD_V1 ===
@app.before_request
def _jc_bullet_panic_and_unlimited_guard():
    try:
        if request.method != "POST":
            return None
        path = (request.path or "").lower()
        if path == "/api/board_editor/engine" or "puzzle" in path or "opening" in path or "save" in path or "pgn" in path:
            return None
        if not any(k in path for k in ("move", "engine", "bot", "best", "stockfish", "fairy")):
            return None
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return None
        fen = str(data.get("fen") or "").strip()
        if not fen:
            return None

        # 1) If a New Game Setup match is running on a 33-64 piece Custom FEN (e.g. 16v16 Queens),
        #    route straight to our Fairy-Stockfish LB 3-tier engine so Stockfish NNUE never crashes!
        placement = fen.split()[0]
        w_cnt = sum(1 for ch in placement if ch in "KQRBNP")
        b_cnt = sum(1 for ch in placement if ch in "kqrbnp")
        if (w_cnt + b_cnt) > 32 or w_cnt > 16 or b_cnt > 16:
            elo_req = 0
            for ek in ("elo", "bot_elo", "rating", "target_elo"):
                if data.get(ek):
                    try:
                        elo_req = int(data.get(ek))
                        break
                    except Exception:
                        pass
            rem = None
            try:
                if data.get("remaining_sec") is not None:
                    rem = float(data.get("remaining_sec"))
            except Exception:
                rem = None
            mt = 260
            if rem is not None and rem > 0:
                if rem <= 3.0:
                    mt = 45
                elif rem <= 8.0:
                    mt = 90
                elif rem <= 16.0:
                    mt = 150
            with _JC_BE_LOCK:
                fproc = _jc_be_ensure_fairy()
                if fproc is not None:
                    fres = _jc_be_run_uci_query(fproc, fen, mt, elo_req, "fairy-stockfish")
                    if fres is not None:
                        uci = fres["uci"]
                        fres["move"] = uci
                        fres["bestmove"] = uci
                        fres["from"] = uci[:2]
                        fres["to"] = uci[2:4]
                        if len(uci) > 4:
                            fres["promotion"] = uci[4]
                        return jsonify(fres)
            fb = _jc_be_fallback_python_engine(fen, elo=elo_req, movetime_ms=mt)
            if fb.get("ok") and fb.get("uci"):
                uci = fb["uci"]
                fb["move"] = uci
                fb["bestmove"] = uci
                fb["from"] = uci[:2]
                fb["to"] = uci[2:4]
                if len(uci) > 4:
                    fb["promotion"] = uci[4]
            return jsonify(fb)

        # 2) Bullet / Low-Time Panic Mode: if active side has <= 15s left, play fast & sharp
        #    using strict movetime (prevents Depth-12 timeouts & "Engine move error"!)
        rem = None
        try:
            if data.get("remaining_sec") is not None:
                rem = float(data.get("remaining_sec"))
        except Exception:
            rem = None
        if rem is not None and 0 < rem <= 15.0:
            elo_req = 0
            for ek in ("elo", "bot_elo", "rating", "target_elo"):
                if data.get(ek):
                    try:
                        elo_req = int(data.get(ek))
                        break
                    except Exception:
                        pass
            if rem <= 2.5:
                mt = 30
            elif rem <= 6.0:
                mt = 65
            elif rem <= 10.0:
                mt = 110
            else:
                mt = 170
            eng_name = str(data.get("engine") or data.get("engine_id") or data.get("stockfish_version") or "").lower()
            use_fairy = ("fairy" in eng_name)
            with _JC_BE_LOCK:
                proc = _jc_be_ensure_fairy() if use_fairy else _jc_be_ensure_proc()
                lbl = "fairy-stockfish" if use_fairy else "stockfish"
                if proc is not None:
                    res = _jc_be_run_uci_query(proc, fen, mt, elo_req, lbl)
                    if res is not None:
                        uci = res["uci"]
                        res["move"] = uci
                        res["bestmove"] = uci
                        res["from"] = uci[:2]
                        res["to"] = uci[2:4]
                        if len(uci) > 4:
                            res["promotion"] = uci[4]
                        res["time_scramble"] = True
                        return jsonify(res)
    except Exception:
        pass
    return None
# === END_JOHNNY_BULLET_PANIC_AND_CUSTOM_FEN_GUARD_V1 ===


# === JOHNNY_OFFLINE_BACKUP_RESTORE_V1 ===
import sqlite3 as _jc_bk_sql
from flask import send_file as _jc_send_file

_JC_BACKUP_SKIP_DBS = {"starter_pack.db"}
_JC_BACKUP_JSON_FILES = ("saved_matches_local.json", "engine_hw_config.json")


def _jc_list_user_progress_dbs():
    dbs = []
    if not os.path.isdir(APP_DIR):
        return dbs
    for fname in sorted(os.listdir(APP_DIR)):
        low = fname.lower()
        if low.endswith(".db") and low not in _JC_BACKUP_SKIP_DBS:
            fpath = os.path.join(APP_DIR, fname)
            if os.path.isfile(fpath):
                dbs.append((fname, fpath))
    return dbs


@app.route("/api/backup/export", methods=["POST"])
def jc_backup_export():
    payload = request.get_json(silent=True) or {}
    ls_data = payload.get("local_storage")
    if not isinstance(ls_data, dict):
        raw_ls = request.form.get("local_storage", "{}")
        try:
            ls_data = json.loads(raw_ls) if raw_ls else {}
        except Exception:
            ls_data = {}

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname_out = f"JohnnyChess_Backup_{ts}.jcbackup"
    tmp_dir = tempfile.mkdtemp(prefix="jc_bk_")
    zip_path = os.path.join(tmp_dir, fname_out)

    try:
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            manifest = {"version": 1, "created_at": ts, "dbs": [], "jsons": []}

            # 1. WAL-safe SQLite snapshot of every user progress DB
            for db_name, db_path in _jc_list_user_progress_dbs():
                snap_path = os.path.join(tmp_dir, db_name)
                src_conn = None
                dst_conn = None
                try:
                    src_conn = _jc_bk_sql.connect(db_path, timeout=10.0)
                    dst_conn = _jc_bk_sql.connect(snap_path)
                    src_conn.backup(dst_conn)
                    dst_conn.commit()
                finally:
                    if dst_conn:
                        dst_conn.close()
                    if src_conn:
                        src_conn.close()
                zf.write(snap_path, f"dbs/{db_name}")
                manifest["dbs"].append(db_name)

            # 2. Local JSON files (saved matches & engine hw config)
            for jname in _JC_BACKUP_JSON_FILES:
                jpath = os.path.join(APP_DIR, jname)
                if os.path.isfile(jpath):
                    zf.write(jpath, f"json/{jname}")
                    manifest["jsons"].append(jname)

            # 3. Frontend localStorage (ELO, theme, piece style, sound pack, settings)
            zf.writestr("local_storage.json", json.dumps(ls_data))
            zf.writestr("manifest.json", json.dumps(manifest))

        resp = _jc_send_file(
            zip_path,
            mimetype="application/octet-stream",
            as_attachment=True,
            download_name=fname_out,
        )
        resp.headers["X-Backup-Filename"] = fname_out

        @resp.call_on_close
        def _cleanup_tmp():
            try:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            except Exception:
                pass

        return resp
    except Exception as exc:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/backup/import", methods=["POST"])
def jc_backup_import():
    up = request.files.get("file")
    if up is None or not up.filename:
        return jsonify({"ok": False, "error": "No backup file uploaded"}), 400

    tmp_dir = tempfile.mkdtemp(prefix="jc_imp_")
    up_path = os.path.join(tmp_dir, "upload.jcbackup")
    try:
        up.save(up_path)
        if not zipfile.is_zipfile(up_path):
            return jsonify({"ok": False, "error": "Invalid .jcbackup file format"}), 400

        restored_dbs = []
        restored_jsons = []
        local_storage = {}

        with zipfile.ZipFile(up_path, "r") as zf:
            names = zf.namelist()
            if "local_storage.json" in names:
                try:
                    local_storage = json.loads(zf.read("local_storage.json").decode("utf-8"))
                except Exception:
                    local_storage = {}

            for member in names:
                if ".." in member or member.startswith("/"):
                    continue
                if member.startswith("dbs/") and member.lower().endswith(".db"):
                    db_base = os.path.basename(member)
                    if not db_base or db_base.lower() in _JC_BACKUP_SKIP_DBS:
                        continue
                    dst_db = os.path.join(APP_DIR, db_base)
                    tmp_db = dst_db + ".restoring"
                    with zf.open(member) as src, open(tmp_db, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    for suffix in ("-wal", "-shm"):
                        side = dst_db + suffix
                        if os.path.exists(side):
                            try:
                                os.remove(side)
                            except Exception:
                                pass
                    os.replace(tmp_db, dst_db)
                    restored_dbs.append(db_base)
                elif member.startswith("json/") and member.lower().endswith(".json"):
                    jbase = os.path.basename(member)
                    if jbase not in _JC_BACKUP_JSON_FILES:
                        continue
                    dst_j = os.path.join(APP_DIR, jbase)
                    tmp_j = dst_j + ".restoring"
                    with zf.open(member) as src, open(tmp_j, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    os.replace(tmp_j, dst_j)
                    restored_jsons.append(jbase)

        return jsonify({
            "ok": True,
            "restored_dbs": restored_dbs,
            "restored_jsons": restored_jsons,
            "local_storage": local_storage,
        })
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

def _jc_get_auto_backup_dir():
    if os.name == "nt":
        docs = os.path.join(os.path.expanduser("~"), "Documents", "JohnnyChess_Backup")
        try:
            os.makedirs(docs, exist_ok=True)
            return docs
        except Exception:
            pass
    else:
        for cand in (
            "/storage/emulated/0/Documents/JohnnyChess_Backup",
            os.path.expanduser("~/storage/shared/Documents/JohnnyChess_Backup"),
            os.path.join(os.path.expanduser("~"), "Documents", "JohnnyChess_Backup"),
        ):
            try:
                os.makedirs(cand, exist_ok=True)
                if os.access(cand, os.W_OK):
                    return cand
            except Exception:
                continue
    fb = os.path.join(APP_DIR, "JohnnyChess_Backup")
    os.makedirs(fb, exist_ok=True)
    return fb


@app.route("/api/backup/auto_save", methods=["POST"])
def jc_backup_auto_save():
    payload = request.get_json(silent=True) or {}
    ls_data = payload.get("local_storage")
    if not isinstance(ls_data, dict):
        ls_data = {}

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    bk_dir = _jc_get_auto_backup_dir()
    dst_path = os.path.join(bk_dir, "JohnnyChess_AutoBackup.jcbackup")
    tmp_dir = tempfile.mkdtemp(prefix="jc_abk_")
    tmp_zip = os.path.join(tmp_dir, "auto.jcbackup")
    try:
        with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            manifest = {"version": 1, "created_at": ts, "auto": True, "dbs": [], "jsons": []}
            for db_name, db_path in _jc_list_user_progress_dbs():
                snap_path = os.path.join(tmp_dir, db_name)
                src_conn = None
                dst_conn = None
                try:
                    src_conn = _jc_bk_sql.connect(db_path, timeout=10.0)
                    dst_conn = _jc_bk_sql.connect(snap_path)
                    src_conn.backup(dst_conn)
                    dst_conn.commit()
                finally:
                    if dst_conn:
                        dst_conn.close()
                    if src_conn:
                        src_conn.close()
                zf.write(snap_path, f"dbs/{db_name}")
                manifest["dbs"].append(db_name)
            for jname in _JC_BACKUP_JSON_FILES:
                jpath = os.path.join(APP_DIR, jname)
                if os.path.isfile(jpath):
                    zf.write(jpath, f"json/{jname}")
                    manifest["jsons"].append(jname)
            zf.writestr("local_storage.json", json.dumps(ls_data))
            zf.writestr("manifest.json", json.dumps(manifest))

        part_dst = dst_path + ".tmp"
        shutil.copy2(tmp_zip, part_dst)
        os.replace(part_dst, dst_path)
        return jsonify({"ok": True, "path": dst_path, "time": datetime.now().strftime("%H:%M")})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

# === END_JOHNNY_OFFLINE_BACKUP_RESTORE_V1 ===

# === JC_PV_COACH_EXPLAIN_WHY_V1 ===
@app.route("/api/coach/explain_why", methods=["POST"])
def jc_coach_explain_why():
    import chess, chess.engine
    import chess_classifier, chess_coach_nlg
    d = request.get_json(silent=True) or request.form or {}
    fen_in = str(d.get("fen") or d.get("fen_before") or "").strip()
    uci_in = str(d.get("uci") or d.get("played_uci") or "").strip()
    hist_ucis = d.get("history_ucis") or []
    report_class = str(d.get("report_class") or "").strip()
    try:
        board = chess.Board(fen_in)
        move = chess.Move.from_uci(uci_in)
        if move not in board.legal_moves:
            raise ValueError("illegal move")
    except Exception:
        return jsonify({"ok": False, "error": "Position or move is invalid."}), 400

    try:
        with engine_lock:
            if engine is None:
                ensure_Engine_Loaded(d.get("engine_path") or DEFAULT_ENGINE_PATH, d.get("preset") or engine_state.get("preset", "sf19"))
            if engine is None:
                return jsonify({"ok": False, "error": "Stockfish is not loaded."}), 503
            try:
                _reset_analysis_strength(engine)
                _jc_reassert_user_hw()
                has_mpv = hasattr(engine, "options") and ("MultiPV" in engine.options)
                if has_mpv:
                    infos = engine.analyse(board, chess.engine.Limit(time=0.52), multipv=3)
                else:
                    one = engine.analyse(board, chess.engine.Limit(time=0.52))
                    infos = one if isinstance(one, list) else [one]

                top_score = infos[0]["score"].pov(board.turn)
                best_pv = infos[0].get("pv", [])[:6]
                alt_pvs = []
                for inf in infos[:3]:
                    sc_p = inf["score"].pov(board.turn)
                    alt_pvs.append({
                        "pv": [m.uci() for m in inf.get("pv", [])[:5]],
                        "cp": sc_p.score(mate_score=10000),
                        "mate": sc_p.mate(),
                    })
                gap = 0
                if len(infos) > 1:
                    gap = top_score.score(mate_score=10000) - infos[1]["score"].pov(board.turn).score(mate_score=10000)

                mine_score, ref_pv = top_score, []
                after = board.copy(stack=False)
                after.push(move)
                if best_pv and move != best_pv[0]:
                    if after.is_game_over():
                        mine_score = chess.engine.Mate(1) if after.is_checkmate() else chess.engine.Cp(0)
                    else:
                        info_r = engine.analyse(after, chess.engine.Limit(time=0.42))
                        if isinstance(info_r, list):
                            info_r = info_r[0]
                        mine_score = info_r["score"].pov(board.turn)
                        ref_pv = info_r.get("pv", [])[:5]
                white_top_score = infos[0]["score"].white()
            finally:
                _jc_reassert_user_hw()

        key = chess_classifier._board_fen_key(after)
        out = chess_coach_nlg.analyze(
            board.fen(), move.uci(),
            [m.uci() for m in best_pv], [m.uci() for m in ref_pv],
            top_score.score(mate_score=10000), mine_score.score(mate_score=10000),
            top_score.mate(), mine_score.mate(), gap, key in OPENING_FEN_INDEX,
            history_ucis=hist_ucis, alt_pvs=alt_pvs, report_class=report_class
        )
        out["ok"] = True
        try:
            out["eval_best"] = score_to_cp_and_winpct(white_top_score)
        except Exception:
            pass
        return jsonify(out)
    except Exception as e:
        app.logger.exception("coach explain failed")
        return jsonify({"ok": False, "error": "Coach could not analyse: %s" % e}), 500
# === END_JC_PV_COACH_EXPLAIN_WHY_V1 ===





# === JC_V33_DEPTH_TIME_HELPER ===
def _jc_strict_or_smart_limit(depth_val, time_val, req_dict=None):
    import chess.engine
    d = max(6, min(22, int(depth_val or 14)))
    t = float(time_val or 3.5)
    rd = req_dict if isinstance(req_dict, dict) else {}
    is_strict = bool(rd.get('strict_depth')) or (rd.get('smart') is False) or (rd.get('smart_analysis') is False)
    if is_strict:
        return chess.engine.Limit(depth=d, time=max(t, 45.0 if d >= 18 else (25.0 if d >= 16 else 14.0)))
    min_t = 12.0 if d >= 19 else (8.0 if d >= 17 else (4.5 if d >= 15 else 2.5))
    return chess.engine.Limit(depth=d, time=max(t, min_t))
# === END_JC_V33_DEPTH_TIME_HELPER ===


# === JC_V47_WIN7_LOW_RAM_ENGINE_FIX ===
def _jc_v47_is_win32_low_ram():
    try:
        if os.name == "nt" and _jc_total_ram_gb() <= 2.2:
            return True
    except Exception:
        pass
    try:
        import struct as _st
        if os.name == "nt" and _st.calcsize("P") == 4:
            return True
    except Exception:
        pass
    return False

if _jc_v47_is_win32_low_ram():
    PRESET_NAMES["sf15"] = "Stockfish 15.1 (Low-RAM 32-bit)"
    if engine_state.get("preset") in ("sf19", "sf18", "sf17", "sf16", "") or not engine_state.get("user_manual_hw"):
        engine_state["preset"] = "sf15"
        engine_state["real_name"] = PRESET_NAMES["sf15"]
        engine_state["threads"] = 1
        engine_state["hash"] = 16
        engine_state["use_nnue"] = False
    try:
        save_hw_config()
    except Exception:
        pass

_JC_V47_ENGINE_PIDS = set()

def _jc_v47_kill_pid(pid):
    try:
        pid = int(pid or 0)
        if pid <= 0:
            return
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            import signal as _sig
            os.kill(pid, _sig.SIGKILL)
    except Exception:
        pass

def _jc_v47_cleanup_all_engines():
    try:
        _e = globals().get("engine")
        if _e is not None:
            try:
                _t = getattr(_e, "transport", None)
                _p = getattr(_t, "get_pid", lambda: None)() if _t else None
                if _p:
                    _JC_V47_ENGINE_PIDS.add(int(_p))
            except Exception:
                pass
            try:
                _e.quit()
            except Exception:
                pass
    except Exception:
        pass
    for _pid in list(_JC_V47_ENGINE_PIDS):
        _jc_v47_kill_pid(_pid)
    _JC_V47_ENGINE_PIDS.clear()

import atexit as _jc_atexit_v47
_jc_atexit_v47.register(_jc_v47_cleanup_all_engines)

if "_popen_engine_proto" in globals() and not getattr(_popen_engine_proto, "_jc_v47_wrapped", False):
    _orig_popen_v47 = _popen_engine_proto
    def _popen_engine_proto(bin_path, mode):
        _prev_pids = list(_JC_V47_ENGINE_PIDS)
        eng_obj = _orig_popen_v47(bin_path, mode)
        try:
            _t = getattr(eng_obj, "transport", None)
            _new_pid = getattr(_t, "get_pid", lambda: None)() if _t else None
            if _new_pid:
                _new_pid = int(_new_pid)
                for _op in _prev_pids:
                    if _op != _new_pid:
                        _jc_v47_kill_pid(_op)
                        _JC_V47_ENGINE_PIDS.discard(_op)
                _JC_V47_ENGINE_PIDS.add(_new_pid)
        except Exception:
            pass
        return eng_obj
    _popen_engine_proto._jc_v47_wrapped = True

def _jc_v47_register_hw_endpoint():
    _a = globals().get("app")
    if _a is None or getattr(_a, "_jc_v47_hw_route", False):
        return
    _a._jc_v47_hw_route = True
    @_a.route("/api/jc_hw_profile", methods=["GET"])
    def _jc_v47_hw_profile():
        _mt, _mh, _tr = _jc_hw_caps()
        _win32 = _jc_v47_is_win32_low_ram()
        return jsonify({
            "tier": "low" if _win32 else _tr,
            "is_win32_low_ram": _win32,
            "ram_gb": round(float(_jc_total_ram_gb()), 2),
            "recommended_depth": 10 if (_win32 or _tr == "low") else (12 if _tr == "mid" else 14),
            "recommended_engine_mode": "local_fast" if (_win32 or _tr == "low") else "cloud",
            "max_threads": int(_mt),
            "max_hash_mb": int(_mh),
            "preset": engine_state.get("preset", "sf15" if _win32 else "sf19"),
            "real_name": engine_state.get("real_name", "")
        })

try:
    _jc_v47_register_hw_endpoint()
except Exception:
    pass
# === END_JC_V47_WIN7_LOW_RAM_ENGINE_FIX ===



# === JC_V49_DOWNLOADS_AUTOBACKUP ===
_JC_V49_BELOW_NORMAL = 0x00004000
_JC_V49_LAST_SYNC_TS = 0.0
_JC_V49_SYNC_LOCK = threading.Lock() if "threading" in globals() else None

def _jc_v49_mirror_to_downloads(force=False):
    global _JC_V49_LAST_SYNC_TS
    now_t = time.time()
    if not force and (now_t - _JC_V49_LAST_SYNC_TS) < 12.0:
        return False
    _JC_V49_LAST_SYNC_TS = now_t
    bdir = _jc_v49_backup_dir()
    src_dir = globals().get("APP_DIR") or os.getcwd()
    if not bdir or not src_dir or os.path.abspath(bdir) == os.path.abspath(src_dir):
        return False
    def _do_copy():
        import sqlite3 as _sq49, shutil as _sh49
        copied = 0
        for fn in os.listdir(src_dir):
            if fn.startswith(".") or fn.endswith((".tmp", ".bak")):
                continue
            src = os.path.join(src_dir, fn)
            if not os.path.isfile(src) or os.path.getsize(src) <= 0:
                continue
            dst = os.path.join(bdir, fn)
            if fn.endswith(".db"):
                tmp = dst + ".tmp"
                try:
                    c_src = _sq49.connect(src, timeout=3.0)
                    c_dst = _sq49.connect(tmp, timeout=3.0)
                    try:
                        c_src.backup(c_dst)
                    finally:
                        c_dst.close()
                        c_src.close()
                    os.replace(tmp, dst)
                    copied += 1
                except Exception:
                    try:
                        _sh49.copy2(src, dst)
                        copied += 1
                    except Exception:
                        pass
            elif fn in ("hw_config.json", "user_profile.json", "match_vault.json"):
                try:
                    tmp = dst + ".tmp"
                    _sh49.copy2(src, tmp)
                    os.replace(tmp, dst)
                    copied += 1
                except Exception:
                    pass
        try:
            with open(os.path.join(src_dir, ".jc_local_synced_ts"), "w", encoding="utf-8") as _mf:
                _mf.write(str(int(time.time())))
        except Exception:
            pass
        return copied > 0
    try:
        if _JC_V49_SYNC_LOCK:
            with _JC_V49_SYNC_LOCK:
                return _do_copy()
        return _do_copy()
    except Exception:
        return False

if os.name == "nt" and "_popen_engine_proto" in globals() and not getattr(_popen_engine_proto, "_jc_v49_prio", False):
    _orig_popen_v49 = _popen_engine_proto
    def _popen_engine_proto(bin_path, mode):
        eng_obj = _orig_popen_v49(bin_path, mode)
        try:
            import ctypes as _ct49
            _t = getattr(eng_obj, "transport", None)
            _pid = getattr(_t, "get_pid", lambda: None)() if _t else None
            if _pid:
                _h = _ct49.windll.kernel32.OpenProcess(0x0200, False, int(_pid))
                if _h:
                    try:
                        _ct49.windll.kernel32.SetPriorityClass(_h, _JC_V49_BELOW_NORMAL)
                    finally:
                        _ct49.windll.kernel32.CloseHandle(_h)
        except Exception:
            pass
        return eng_obj
    _popen_engine_proto._jc_v49_prio = True

import atexit as _jc_atexit_v49
_jc_atexit_v49.register(lambda: _jc_v49_mirror_to_downloads(True))

def _jc_v49_register_backup_routes():
    _a = globals().get("app")
    if _a is None or getattr(_a, "_jc_v49_backup_routes", False):
        return
    _a._jc_v49_backup_routes = True

    try:
        import threading as _th_init
        _t_init = _th_init.Timer(8.0, _jc_v49_mirror_to_downloads, args=(True,)); _t_init.daemon = True; _t_init.start()
    except Exception:
        pass

    @_a.after_request
    def _jc_v49_auto_mirror_hook(resp):
        try:
            if request is not None and resp.status_code == 200:
                p = str(request.path or "")
                if p in ("/save_match", "/delete_match", "/api/puzzles/validate", "/api/puzzles/config", "/save_settings", "/set_engine_hardware"):
                    import threading as _th49
                    _th49.Thread(target=_jc_v49_mirror_to_downloads, args=(p in ("/save_match", "/delete_match"),), daemon=True).start()
        except Exception:
            pass
        return resp

    @_a.route("/api/jc_auto_state", methods=["GET", "POST"])
    def _jc_v49_auto_state():
        bdir = _jc_v49_backup_dir()
        if not bdir:
            return jsonify({"ok": False, "backup_dir": "", "state": {}, "updated_at": 0})
        fp = os.path.join(bdir, "jc_frontend_state.json")
        if request.method == "GET":
            try:
                if os.path.isfile(fp) and os.path.getsize(fp) > 2:
                    data = json.load(open(fp, "r", encoding="utf-8"))
                    if isinstance(data, dict) and isinstance(data.get("state"), dict):
                        return jsonify({
                            "ok": True,
                            "backup_dir": bdir,
                            "state": data.get("state", {}),
                            "updated_at": int(data.get("updated_at") or 0)
                        })
            except Exception:
                pass
            return jsonify({"ok": True, "backup_dir": bdir, "state": {}, "updated_at": 0})

        try:
            body = request.get_json(silent=True) or {}
            st = body.get("state")
            if not isinstance(st, dict):
                return jsonify({"ok": False, "error": "invalid state"}), 400
            clean = {}
            for k, v in st.items():
                ks = str(k)
                vs = str(v) if v is not None else ""
                if len(ks) <= 120 and len(vs) <= 180000:
                    clean[ks] = vs
            ts_ms = int(body.get("updated_at") or int(time.time() * 1000))
            tmp = fp + ".tmp"
            with open(tmp, "w", encoding="utf-8") as _f:
                json.dump({"updated_at": ts_ms, "state": clean}, _f, ensure_ascii=False)
            os.replace(tmp, fp)
            return jsonify({"ok": True, "backup_dir": bdir, "updated_at": ts_ms, "keys": len(clean)})
        except Exception as _ex:
            return jsonify({"ok": False, "error": str(_ex)}), 500

    @_a.route("/api/backup/save_direct", methods=["POST"])
    def _jc_step4_backup_save_direct():
        try:
            bdir = _jc_v49_backup_dir() or _jc_get_auto_backup_dir()
            os.makedirs(bdir, exist_ok=True)
            body = request.get_json(silent=True) or {}
            ls_data = body.get("local_storage") or {}
            ts_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            fname_out = f"JohnnyChess_Backup_{ts_str}.jcbackup"
            dst_path = os.path.join(bdir, fname_out)
            tmp_dir = tempfile.mkdtemp(prefix="jc_direct_bk_")
            tmp_zip = os.path.join(tmp_dir, fname_out)
            try:
                with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                    for db_path in _jc_list_user_dbs():
                        db_name = os.path.basename(db_path)
                        snap_db = os.path.join(tmp_dir, db_name)
                        try:
                            src_conn = sqlite3.connect(db_path, timeout=5)
                            dst_conn = sqlite3.connect(snap_db)
                            src_conn.backup(dst_conn)
                            dst_conn.close()
                            src_conn.close()
                            zf.write(snap_db, arcname=f"dbs/{db_name}")
                        except Exception:
                            try:
                                zf.write(db_path, arcname=f"dbs/{db_name}")
                            except Exception:
                                pass
                    for jname in _JC_BACKUP_JSON_FILES:
                        jpath = os.path.join(APP_DIR, jname)
                        if os.path.isfile(jpath):
                            try:
                                zf.write(jpath, arcname=f"json/{jname}")
                            except Exception:
                                pass
                    zf.writestr("local_storage.json", json.dumps(ls_data, ensure_ascii=False, indent=2))
                    zf.writestr("manifest.json", json.dumps({"app": "JohnnyChess", "saved_at": ts_str, "dir": bdir}))
                shutil.copy2(tmp_zip, dst_path)
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            return jsonify({"ok": True, "filename": fname_out, "path": dst_path, "dir": bdir})
        except Exception as _ex:
            return jsonify({"ok": False, "error": str(_ex)}), 500

    @_a.route("/api/jc_data_location", methods=["GET"])
    def _jc_v49_data_location():
        return jsonify({
            "app_dir": globals().get("APP_DIR") or os.getcwd(),
            "persistent_backup_dir": _jc_v49_backup_dir()
        })

try:
    _jc_v49_register_backup_routes()
except Exception:
    pass
# === END_JC_V49_DOWNLOADS_AUTOBACKUP ===


if __name__ == '__main__':
    run_johnny_chess()
