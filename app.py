# --- JOHNNY_WIN7_NO_CMD_AND_LOW_RAM_PATCH ---
import os as _os, subprocess as _sp
if _os.name == "nt" and hasattr(_sp, "CREATE_NO_WINDOW"):
    _orig_popen = _sp.Popen
    class _NoWindowPopen(_orig_popen):
        def __init__(self, *args, **kwargs):
            kwargs["creationflags"] = kwargs.get("creationflags", 0) | _sp.CREATE_NO_WINDOW
            super().__init__(*args, **kwargs)
    _sp.Popen = _NoWindowPopen
# --- END_JOHNNY_WIN7_PATCH ---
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
from flask import Flask, render_template, request, jsonify, send_from_directory

try:
    import chess_classifier
except ImportError:
    chess_classifier = None

IS_FROZEN = getattr(sys, 'frozen', False)
BUNDLE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(sys.executable)) if IS_FROZEN else os.path.dirname(os.path.abspath(__file__))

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

engine_state = {
    "path": DEFAULT_ENGINE_PATH,
    "protocol": "uci",
    "real_name": "Stockfish 15 (Classical)",
    "preset": "sf15",
    "hash": 32,
    "threads": 1,
    "use_nnue": False,
    "last_nps": 0,
    "last_depth": 0,
    "last_seldepth": 0
}

if os.path.exists(HW_CONFIG_FILE):
    try:
        with open(HW_CONFIG_FILE, 'r', encoding='utf-8') as f:
            saved_hw = json.load(f)
            engine_state["hash"] = min(MAX_SAFE_HASH, max(16, int(saved_hw.get("hash", 32))))
            engine_state["threads"] = min(MAX_SAFE_THREADS, max(1, int(saved_hw.get("threads", 1))))
            engine_state["use_nnue"] = bool(saved_hw.get("use_nnue", False))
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
            engine_state["preset"] = saved_hw.get("preset", "sf15")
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
                "use_nnue": engine_state["use_nnue"]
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
    if engine is None:
        save_hw_config()
        return applied
    try:
        opts = engine.options
        for t_key in ["Threads", "Number of Threads", "cores"]:
            if t_key in opts:
                t_opt = opts[t_key]
                max_t = min(MAX_SAFE_THREADS, getattr(t_opt, 'max', MAX_SAFE_THREADS) or MAX_SAFE_THREADS)
                t_val = max(1, min(max_t, int(engine_state["threads"])))
                engine.configure({t_key: t_val})
                applied["Threads"] = t_val
                engine_state["threads"] = t_val
                break
        if "Hash" in opts:
            h_opt = opts["Hash"]
            max_h = min(MAX_SAFE_HASH, getattr(h_opt, 'max', MAX_SAFE_HASH) or MAX_SAFE_HASH)
            h_val = max(16, min(max_h, int(engine_state["hash"])))
            engine.configure({"Hash": min(int(h_val), 16)})
            applied["Hash"] = h_val
            engine_state["hash"] = h_val
        if "Use NNUE" in opts:
            engine.configure({"Use NNUE": bool(engine_state["use_nnue"])})
            applied["Use NNUE"] = bool(engine_state["use_nnue"])
    except Exception:
        pass
    save_hw_config()
    return applied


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
        engine_state["real_name"] = PRESET_NAMES.get(engine_state["preset"], engine.id.get("name", "Stockfish"))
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
            engine_state["real_name"] = PRESET_NAMES.get(
                req_preset, engine.id.get("name", os.path.basename(engine_state["path"]))
            )
        else:
            engine_state["real_name"] = engine.id.get("name", os.path.basename(engine_state["path"]))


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
                params={'device_id': 'eq.' + device_id, 'select': '*', 'order': 'id.desc', 'limit': 50}, timeout=5)
            if res.status_code == 200:
                cloud = owned_archive_rows(res.json(), device_id)
        except Exception:
            pass
    local = owned_archive_rows(get_local_matches(), device_id)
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
        'pgn': request.form.get('pgn', ''), 'fen': request.form.get('fen', '')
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
    board = chess.Board(fen)
    if board.is_game_over():
        return jsonify({'move': None})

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

            eff_depth = min(config["depth"], user_depth) if int(level) < 2300 else max(user_depth, config["depth"])
            eff_time = min(think_time, 0.25) if int(level) <= 1200 else think_time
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
            "depth": max(14, min(18, int(req_depth))),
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
            eff_depth = max(6, min(19, req_depth + delta))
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
                                engine, board, chess.engine.Limit(time=0.55, depth=10),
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
                        d_eng, board, chess.engine.Limit(time=eff_time, depth=eff_depth),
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
                    engine, board, chess.engine.Limit(time=eff_time, depth=eff_depth),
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
        out = chess_classifier.classify_full_game(
            moves_list,
            opening_fen_index=OPENING_FEN_INDEX,
            player_elo=player_elo,
        )
        return jsonify({"status": "ok", "moves": out["moves"], "summary": out["summary"]})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400


@app.route('/update_engine', methods=['POST'])
def update_engine():
    _bump_analysis_epoch()
    if 'hash' in request.form:
        engine_state["hash"] = min(MAX_SAFE_HASH, max(16, int(request.form.get('hash', 32))))
    if 'threads' in request.form:
        engine_state["threads"] = min(MAX_SAFE_THREADS, max(1, int(request.form.get('threads', 1))))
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
        {"id": "sf14", "name": "Stockfish 14 (Sharp)", "desc": "Fast Attacking Engine", "path": DEFAULT_ENGINE_PATH, "proto": "UCI", "preset": "sf14"}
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
        serve(app, host='127.0.0.1', port=port, threads=6, channel_timeout=120)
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

    # Handle PGN file downloads natively right inside Johnny Chess
    def _on_download(download_item):
        try:
            pgn_dir = os.path.join(APP_DIR, "saved_pgn_matches")
            os.makedirs(pgn_dir, exist_ok=True)
            suggested = os.path.basename(download_item.path() or "match.pgn")
            default_path = os.path.join(pgn_dir, suggested)
            save_path, _ = QFileDialog.getSaveFileName(
                win, "Save Chess File", default_path, "PGN Files (*.pgn);;All Files (*.*)"
            )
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
        def closeEvent(self, event):
            _log_launch("Native window closed; cleaning up engines.")
            event.accept()
            if is_owner:
                _cleanup_engine()
                _cleanup_deep_engine()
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

    view.setUrl(QUrl(url))
    win.setCentralWidget(view)
    win.showMaximized()

    qt_app.exec_()
    if is_owner:
        _cleanup_engine()
        _cleanup_deep_engine()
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

    _boot_initial_engine()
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



# --- REGISTER_HIERARCHICAL_PUZZLE_ROUTES ---
try:
    from puzzle_chunk_manager import register_hierarchical_puzzle_routes
    register_hierarchical_puzzle_routes(app)
except Exception as _pe:
    print("Puzzle hierarchy hook warning:", _pe)

if __name__ == '__main__':
    run_johnny_chess()
