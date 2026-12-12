import io
import os
import sys
import math
import json
import uuid
import random
import shutil
import atexit
import ctypes
import zipfile
import threading
import subprocess
from datetime import datetime

import tkinter as tk
from tkinter import ttk, messagebox

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

import chess
import chess.engine
import chess.pgn

# ============================================================================
# JOHNNY CHESS — FULL-FEATURE PURE NATIVE 32-BIT WINDOWS DESKTOP APP (v3)
# - Zero Browser (No Chrome / No Firefox), Zero CMD Console Window
# - ALL 10 Custom Image Board Themes (a.png-j.png + auto chessthemes.zip extract)
#   + 4 Classic Color Themes (14 Themes Total!)
# - Full Deep Kundli Game Report (Engine Scan, Accuracy, ACPL, Phase Grades,
#   Move Quality Counts, Clickable Blunder List with Red/Green Arrows)
# - Right-Click & Draw-Mode Arrows (Straight + Knight L-Arrows + Square Highlights)
# - Multi-Premove Queue (#1, #2...) + Live Eval Bar + Live Eval Graph + Multi-PV
# - Opening Explorer (3,600+ ECO) with Watch Demo & Interactive AI Coach Practice
# - Endgame Drills + All Game Modes (PvB, PvP, BvB, EvE) + Custom Time Controls
# - 100% Local Folder Storage (Database + saved_pgn_matches/ + Profile + Config)
# ============================================================================

IS_FROZEN = getattr(sys, 'frozen', False)
BUNDLE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(sys.executable)) if IS_FROZEN else os.path.dirname(os.path.abspath(__file__))

STATIC_DIR = os.path.join(BUNDLE_DIR, 'static')
if not os.path.isdir(STATIC_DIR):
    STATIC_DIR = os.path.join(APP_DIR, 'static')

PIECES_DIR = os.path.join(STATIC_DIR, 'img', 'chesspieces', 'wikipedia')
ENGINES_DIR = os.path.join(APP_DIR, 'engines')
BUNDLED_ENGINES_DIR = os.path.join(BUNDLE_DIR, 'engines')
PGN_DIR = os.path.join(APP_DIR, 'saved_pgn_matches')
USER_BOARDS_DIR = os.path.join(APP_DIR, 'boards')
BUNDLED_BOARDS_DIR = os.path.join(STATIC_DIR, 'boards')

LOCAL_MATCHES_FILE = os.path.join(APP_DIR, 'saved_matches_local.json')
HW_CONFIG_FILE = os.path.join(APP_DIR, 'engine_hw_config.json')
USER_PROFILE_FILE = os.path.join(APP_DIR, 'player_profile.json')

OPENINGS_CACHE_FILE = os.path.join(APP_DIR, 'eco_openings_full.json')
if not os.path.exists(OPENINGS_CACHE_FILE):
    OPENINGS_CACHE_FILE = os.path.join(BUNDLE_DIR, 'eco_openings_full.json')

SOUND_DIR = os.path.join(STATIC_DIR, 'sounds')
for _cand_snd in (
    os.path.join(STATIC_DIR, 'sounds'),
    os.path.join(STATIC_DIR, 'sound'),
    os.path.join(APP_DIR, 'sounds'),
    os.path.join(APP_DIR, 'sound'),
    os.path.join(BUNDLE_DIR, 'sounds')
):
    if os.path.isdir(_cand_snd):
        SOUND_DIR = _cand_snd
        break

os.makedirs(PGN_DIR, exist_ok=True)
os.makedirs(ENGINES_DIR, exist_ok=True)


# ============================================================================
# BULLETPROOF CUSTOM BOARD THEMES EXTRACTOR (chessthemes.zip + static/boards)
# ============================================================================
def prepare_custom_board_themes():
    """Extract chessthemes.zip if available and return list of directories to search for a.png..j.png."""
    search_dirs = [USER_BOARDS_DIR, BUNDLED_BOARDS_DIR, os.path.join(APP_DIR, 'static', 'boards')]
    has_any_png = False
    for d in search_dirs:
        if os.path.isfile(os.path.join(d, 'a.png')):
            has_any_png = True
            break

    if not has_any_png:
        zip_cands = [
            os.path.join(APP_DIR, 'chessthemes.zip'),
            os.path.join(APP_DIR, 'static', 'chessthemes.zip'),
            os.path.join(STATIC_DIR, 'chessthemes.zip'),
            os.path.join(BUNDLE_DIR, 'chessthemes.zip'),
        ]
        found_zip = None
        for zp in zip_cands:
            if os.path.isfile(zp):
                found_zip = zp
                break
        if found_zip:
            try:
                os.makedirs(USER_BOARDS_DIR, exist_ok=True)
                with zipfile.ZipFile(found_zip, 'r') as zf:
                    for member in zf.infolist():
                        if member.is_dir():
                            continue
                        fname = os.path.basename(member.filename)
                        if not fname:
                            continue
                        target_f = os.path.join(USER_BOARDS_DIR, fname.lower())
                        with zf.open(member) as src, open(target_f, 'wb') as dst:
                            shutil.copyfileobj(src, dst)
            except Exception:
                pass

    return search_dirs


BOARD_SEARCH_DIRS = prepare_custom_board_themes()


def find_board_theme_image(key_char):
    """Locate a.png..j.png (or jpg/webp) across user & bundled board directories."""
    exts = ('.png', '.jpg', '.jpeg', '.webp', '.PNG', '.JPG', '.JPEG')
    for d in BOARD_SEARCH_DIRS:
        if not os.path.isdir(d):
            continue
        for ext in exts:
            cand = os.path.join(d, key_char + ext)
            if os.path.isfile(cand):
                return cand
        # Also scan subdirectories one level deep
        for root_d, _, files in os.walk(d):
            for fn in files:
                base, ext = os.path.splitext(fn)
                if base.lower() == key_char.lower() and ext.lower() in ('.png', '.jpg', '.jpeg', '.webp'):
                    return os.path.join(root_d, fn)
    return None


# All 14 Board Themes (4 Classic Solid + 10 Custom Image Themes a..j matching index.html)
BOARD_THEMES = {
    "Classic Green":       {"type": "solid", "light": "#eeeed2", "dark": "#769656"},
    "Classic Wood":        {"type": "solid", "light": "#f0d9b5", "dark": "#b58863"},
    "Icy Sea Blue":        {"type": "solid", "light": "#dee3e6", "dark": "#8ca2ad"},
    "Dark Slate":          {"type": "solid", "light": "#a0a0a0", "dark": "#4c4c4c"},
    "Warm Wood (a)":       {"type": "image", "img": "a", "light": "#f0d9b5", "dark": "#b58863"},
    "Green & Buff (b)":    {"type": "image", "img": "b", "light": "#ffffdd", "dark": "#86a666"},
    "Wood Grain (c)":      {"type": "image", "img": "c", "light": "#e3c099", "dark": "#8c5a2b"},
    "Ice Blue (d)":        {"type": "image", "img": "d", "light": "#e0f2fe", "dark": "#38bdf8"},
    "Slate Stone (e)":     {"type": "image", "img": "e", "light": "#cbd5e1", "dark": "#475569"},
    "Sky Blue (f)":        {"type": "image", "img": "f", "light": "#dbeafe", "dark": "#3b82f6"},
    "Ocean Blue (g)":      {"type": "image", "img": "g", "light": "#bae6fd", "dark": "#0284c7"},
    "Deep Green (h)":      {"type": "image", "img": "h", "light": "#e2e8f0", "dark": "#166534"},
    "Silver Sparkle (i)":  {"type": "image", "img": "i", "light": "#f8fafc", "dark": "#94a3b8"},
    "Granite Marble (j)":  {"type": "image", "img": "j", "light": "#e2e8f0", "dark": "#1e293b"},
}

UNICODE_PIECES = {
    'wK': '\u2654', 'wQ': '\u2655', 'wR': '\u2656', 'wB': '\u2657', 'wN': '\u2658', 'wP': '\u2659',
    'bK': '\u265a', 'bQ': '\u265b', 'bR': '\u265c', 'bB': '\u265d', 'bN': '\u265e', 'bP': '\u265f',
}

ELO_CONFIG = {
    "400":  {"name": "Beginner Bot",  "skill": 0,  "uci_elo": 400,  "depth": 1,  "multipv": 5, "weights": [10, 20, 25, 25, 20], "blunder": 0.38},
    "600":  {"name": "Rookie Bot",    "skill": 1,  "uci_elo": 600,  "depth": 2,  "multipv": 5, "weights": [15, 25, 25, 20, 15], "blunder": 0.25},
    "850":  {"name": "Novice Bot",    "skill": 3,  "uci_elo": 850,  "depth": 3,  "multipv": 4, "weights": [25, 30, 25, 20],     "blunder": 0.16},
    "1000": {"name": "Casual Bot",    "skill": 4,  "uci_elo": 1000, "depth": 4,  "multipv": 4, "weights": [35, 30, 20, 15],     "blunder": 0.10},
    "1200": {"name": "Club Player",   "skill": 6,  "uci_elo": 1200, "depth": 5,  "multipv": 3, "weights": [45, 35, 20],         "blunder": 0.05},
    "1500": {"name": "Club Master",   "skill": 9,  "uci_elo": 1500, "depth": 8,  "multipv": 3, "weights": [60, 25, 15],         "blunder": 0.02},
    "1800": {"name": "Candidate IM",  "skill": 12, "uci_elo": 1800, "depth": 10, "multipv": 2, "weights": [75, 25],             "blunder": 0.0},
    "2000": {"name": "Grandmaster",   "skill": 15, "uci_elo": 2000, "depth": 12, "multipv": 1, "weights": [100],                "blunder": 0.0},
    "2500": {"name": "Stockfish GM",  "skill": 20, "uci_elo": 2850, "depth": 14, "multipv": 1, "weights": [100],                "blunder": 0.0},
    "2800": {"name": "Stockfish Max", "skill": 20, "uci_elo": 3100, "depth": 16, "multipv": 1, "weights": [100],                "blunder": 0.0},
}

BOT_PERSONALITIES = {
    "Standard Universal": 0,
    "Aggressive Tactical (Tal)": 60,
    "Solid Positional (Karpov)": -20,
    "Endgame Precision (Carlsen)": 25,
}

ENDGAME_DRILLS = [
    ("King + Queen vs King", "8/8/8/4k3/8/8/4Q3/4K3 w - - 0 1"),
    ("King + Rook vs King", "8/8/8/4k3/8/8/4R3/4K3 w - - 0 1"),
    ("Lucena Rook Endgame", "1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1"),
    ("King & Pawn Opposition", "4k3/8/4K3/4P3/8/8/8/8 w - - 0 1"),
    ("Two Bishops Checkmate", "4k3/8/8/8/8/2B1B3/4K3/8 w - - 0 1"),
    ("Queen vs Rook Breakdown", "6k1/5r2/6K1/8/8/8/8/6Q1 w - - 0 1"),
]

FALLBACK_OPENINGS = [
    ["A00", "Uncommon Opening (Grob)", "g4"],
    ["A04", "Reti Opening", "Nf3"],
    ["A10", "English Opening", "c4"],
    ["A40", "Queen's Pawn Game", "d4"],
    ["A40", "Horwitz Defense", "d4 e6"],
    ["B00", "King's Pawn Game", "e4"],
    ["B01", "Scandinavian Defense", "e4 d5"],
    ["B10", "Caro-Kann Defense", "e4 c6"],
    ["B12", "Caro-Kann: Advance Variation", "e4 c6 d4 d5 e5"],
    ["B20", "Sicilian Defense", "e4 c5"],
    ["B90", "Sicilian Defense: Najdorf", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6"],
    ["C00", "French Defense", "e4 e6"],
    ["C20", "King's Pawn: Open Game", "e4 e5"],
    ["C41", "Philidor Defense", "e4 e5 Nf3 d6"],
    ["C42", "Petrov's Defense", "e4 e5 Nf3 Nf6"],
    ["C50", "Italian Game", "e4 e5 Nf3 Nc6 Bc4"],
    ["C57", "Italian: Fried Liver Attack", "e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5 exd5 Nxd5 Nxf7"],
    ["C60", "Ruy Lopez (Spanish)", "e4 e5 Nf3 Nc6 Bb5"],
    ["C70", "Ruy Lopez: Morphy Defense", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4"],
    ["D00", "Queen's Pawn: Closed", "d4 d5"],
    ["D02", "London System", "d4 d5 Bf4 Nf6 e3"],
    ["D06", "Queen's Gambit", "d4 d5 c4"],
]

DRAW_COLORS = [
    ("Orange", "#ffaa00", (255, 170, 0, 125)),
    ("Red",    "#e63946", (230, 57, 70, 125)),
    ("Green",  "#739552", (115, 149, 82, 130)),
    ("Blue",   "#4a8ff0", (74, 143, 240, 125)),
]


# ============================================================================
# NATIVE WINDOWS MP3 SOUND PLAYER
# ============================================================================
class NativeSoundPlayer:
    def __init__(self, sound_dir):
        self.sound_dir = sound_dir
        self.enabled = True
        self._lock = threading.Lock()
        self._counter = 0
        self._winmm = None
        if os.name == 'nt':
            try:
                self._winmm = ctypes.windll.winmm
            except Exception:
                self._winmm = None

    def _find_sound_file(self, name):
        if not os.path.isdir(self.sound_dir):
            return None
        aliases = {
            "move": ["move-self.mp3", "move.mp3", "move-self.wav"],
            "capture": ["capture.mp3", "capture.wav"],
            "check": ["move-check.mp3", "check.mp3", "move-check.wav"],
            "castle": ["castle.mp3", "castle.wav"],
            "promote": ["promote.mp3", "promote.wav"],
            "gameover": ["game-end.mp3", "gameover.mp3", "game-end.wav"],
            "start": ["game-start.mp3", "start.mp3"],
            "illegal": ["illegal.mp3", "error.mp3"],
            "notify": ["notify.mp3"],
            "tenseconds": ["tenseconds.mp3"],
        }
        for cand in aliases.get(name, [name + ".mp3"]):
            path = os.path.join(self.sound_dir, cand)
            if os.path.isfile(path):
                return path
        return None

    def play(self, name):
        if not self.enabled or not self._winmm:
            return
        fpath = self._find_sound_file(name)
        if not fpath:
            return
        threading.Thread(target=self._play_mci, args=(fpath,), daemon=True).start()

    def _play_mci(self, fpath):
        with self._lock:
            self._counter = (self._counter + 1) % 8
            alias = "jc_snd_{0}".format(self._counter)
        try:
            self._winmm.mciSendStringW("close " + alias, None, 0, None)
            cmd_open = 'open "{0}" type mpegvideo alias {1}'.format(fpath, alias)
            if self._winmm.mciSendStringW(cmd_open, None, 0, None) == 0:
                self._winmm.mciSendStringW("play " + alias, None, 0, None)
        except Exception:
            pass


# ============================================================================
# ENGINE DISCOVERY & SCORING HELPERS
# ============================================================================
IGNORED_EXTS = ('.txt', '.md', '.json', '.zip', '.7z', '.gz', '.tar', '.py', '.sh', '.bat', '.yml', '.yaml')


def _scan_engine_folder(folder):
    if not os.path.isdir(folder):
        return ""
    for exact in ("stockfish.exe", "stockfish"):
        p = os.path.join(folder, exact)
        if os.path.isfile(p):
            return p
    for fn in sorted(os.listdir(folder)):
        low = fn.lower()
        if low.endswith(IGNORED_EXTS):
            continue
        fp = os.path.join(folder, fn)
        if os.path.isfile(fp) and "stockfish" in low:
            return fp
    for fn in sorted(os.listdir(folder)):
        low = fn.lower()
        if low.endswith(IGNORED_EXTS):
            continue
        fp = os.path.join(folder, fn)
        if os.path.isfile(fp):
            return fp
    return ""


def discover_all_engines():
    found = []
    seen = set()
    for folder in (ENGINES_DIR, BUNDLED_ENGINES_DIR):
        if not os.path.isdir(folder):
            continue
        for fn in sorted(os.listdir(folder)):
            low = fn.lower()
            if low.endswith(IGNORED_EXTS):
                continue
            fp = os.path.join(folder, fn)
            if os.path.isfile(fp) and fp not in seen:
                seen.add(fp)
                found.append((fn, fp))
    return found


def find_stockfish_binary():
    for folder in (ENGINES_DIR, BUNDLED_ENGINES_DIR):
        found = _scan_engine_folder(folder)
        if found:
            return found
    for exact in ("stockfish.exe", "stockfish"):
        p = os.path.join(APP_DIR, exact)
        if os.path.isfile(p):
            return p
    return shutil.which("stockfish") or ""


def score_to_cp_winpct_text(sc):
    if sc.is_mate():
        m = sc.mate()
        cp_val = (10000 - abs(m) * 100) if m > 0 else (-10000 + abs(m) * 100)
        win_pct = 99.5 if m > 0 else 0.5
        text = "M{0}".format(m) if m > 0 else "-M{0}".format(abs(m))
    else:
        cp_val = sc.score() or 0
        win_pct = 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * cp_val)) - 1.0)
        win_pct = max(1.0, min(99.0, win_pct))
        text = "{0:+.1f}".format(cp_val / 100.0)
    return cp_val, round(win_pct, 1), text


def classify_cp_loss(loss, played_san="", best_san=""):
    if (best_san and played_san == best_san) or loss <= 15:
        return {"label": "Best", "symbol": "★", "color": "#81b64c"}
    if loss <= 55:
        return {"label": "Good", "symbol": "✓", "color": "#739552"}
    if loss <= 125:
        return {"label": "Inaccuracy", "symbol": "?!", "color": "#d97706"}
    if loss <= 240:
        return {"label": "Mistake", "symbol": "?", "color": "#e67e22"}
    return {"label": "Blunder", "symbol": "??", "color": "#ca3431"}


def phase_grade(acpl):
    if acpl is None:
        return "--"
    if acpl <= 18:
        return "A+"
    if acpl <= 38:
        return "A"
    if acpl <= 68:
        return "B"
    if acpl <= 115:
        return "C"
    return "D"


def _safe_filename_part(text):
    clean = "".join(ch if ch.isalnum() else "_" for ch in str(text or "Player"))
    return clean.strip("_")[:20] or "Player"


def _norm_san(s):
    return str(s or "").replace("+", "").replace("#", "").replace("?", "").replace("!", "").strip()


# ============================================================================
# MAIN FULL-FEATURE NATIVE DESKTOP CHESS APPLICATION
# ============================================================================
class JohnnyChessApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Johnny Chess — Pure Native Desktop App (Offline)")
        self.root.configure(bg="#161512")

        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        usable_h = max(550, sh - 80)
        usable_w = max(830, min(1080, sw - 36))

        self.sq_size = max(46, min(68, (usable_h - 140) // 8))
        self.board_px = self.sq_size * 8

        win_w = min(usable_w, self.board_px + 390)
        win_h = min(usable_h, self.board_px + 132)
        pos_x = max(0, (sw - win_w) // 2)
        pos_y = max(0, (sh - 48 - win_h) // 2)
        self.root.geometry("{0}x{1}+{2}+{3}".format(win_w, win_h, pos_x, pos_y))
        self.root.minsize(self.board_px + 340, self.board_px + 108)

        # Core Game State
        self.board = chess.Board()
        self.game_mode = "pvb"       # pvb | pvp | bvb | eve
        self.player_color = chess.WHITE
        self.orientation = chess.WHITE
        self.white_name = "Player"
        self.black_name = "Stockfish GM (2500)"
        self.white_elo = "1500"
        self.black_elo = "2500"
        self.personality_name = "Standard Universal"
        self.think_time = 0.5
        self.max_depth = 12
        self.auto_flip_pvp = True

        # Clocks
        self.is_infinite_time = False
        self.white_time = 600
        self.black_time = 600
        self.increment = 0
        self.timer_started = False
        self.timer_job = None

        # Match & Interaction State
        self.match_ended = False
        self.game_end_winner = None  # 'w' | 'b' | 'draw' | None
        self.analysis_mode = False
        self.selected_sq = None
        self.legal_targets = []
        self.hint_arrows = []        # list of (from_sq, to_sq, color)
        self.drag_from_sq = None
        self.drag_item_id = None
        self.drag_start_xy = (0, 0)
        self.is_dragging = False
        self.ai_thinking = False
        self.ai_token = 0
        self.demo_job = None
        self.replay_job = None
        self.replay_speed = 1

        # Multi-Premove Queue
        self.premove_enabled = True
        self.premove_queue = []      # list of (from_sq, to_sq)

        # Right-Click & Draw-Mode Annotations
        self.draw_mode = False
        self.draw_color_idx = 0
        self.annotations = []        # list of {"from": sq, "to": sq, "color": hex, "rgba": tuple}
        self.redo_annotations = []
        self.draw_start_sq = None
        self.draw_curr_sq = None

        # Opening Coach Practice State
        self.coach_state = {
            "active": False,
            "eco": "",
            "name": "",
            "moves": [],
            "idx": 0,
            "user_color": chess.WHITE
        }

        # History records
        self.history = []
        self.history_idx = 0

        # Settings & Visual Toggles
        self.theme_name = "Classic Green"
        self.hw_hash = 32
        self.hw_threads = 1
        self.hw_nnue = False
        self.player_rating = 1200
        self.show_live_badges = True
        self.show_multipv = False
        self.show_eval_bar = True
        self.sound = NativeSoundPlayer(SOUND_DIR)

        # Cached PIL Images
        self.piece_images = {}
        self.board_bg_cache = {}
        self.overlay_cache = {}

        # Openings Database
        self.openings_db = list(FALLBACK_OPENINGS)

        # Engine
        self.engine = None
        self.engine_path = ""
        self.engine_name = "Stockfish"
        self.engine_lock = threading.Lock()
        self.scan_token = 0

        self._load_user_profile()
        self._load_hw_config()
        self._load_openings_db()
        self._load_piece_assets()
        self._init_engine()
        self._build_ui()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        atexit.register(self._shutdown_engine)

        self.start_new_game(from_setup=False)

    # ------------------------------------------------------------------------
    # PROFILE, HW CONFIG, OPENINGS & PIL ASSETS
    # ------------------------------------------------------------------------
    def _load_user_profile(self):
        if os.path.isfile(USER_PROFILE_FILE):
            try:
                with open(USER_PROFILE_FILE, 'r', encoding='utf-8') as f:
                    d = json.load(f)
                self.player_rating = int(d.get("elo", 1200))
                self.white_name = d.get("username", "Player") or "Player"
                t = d.get("theme", "Classic Green")
                if t in BOARD_THEMES:
                    self.theme_name = t
                self.sound.enabled = bool(d.get("sound", True))
                self.premove_enabled = bool(d.get("premove", True))
                self.show_live_badges = bool(d.get("live_badges", True))
                self.show_multipv = bool(d.get("multipv", False))
            except Exception:
                pass

    def _save_user_profile(self):
        try:
            with open(USER_PROFILE_FILE, 'w', encoding='utf-8') as f:
                json.dump({
                    "elo": self.player_rating,
                    "username": self.white_name,
                    "theme": self.theme_name,
                    "sound": self.sound.enabled,
                    "premove": self.premove_enabled,
                    "live_badges": self.show_live_badges,
                    "multipv": self.show_multipv
                }, f, indent=2)
        except Exception:
            pass

    def _load_hw_config(self):
        if os.path.isfile(HW_CONFIG_FILE):
            try:
                with open(HW_CONFIG_FILE, 'r', encoding='utf-8') as f:
                    d = json.load(f)
                self.hw_hash = min(256, max(16, int(d.get("hash", 32))))
                self.hw_threads = min(4, max(1, int(d.get("threads", 1))))
                self.hw_nnue = bool(d.get("use_nnue", False))
                saved_p = d.get("path", "")
                if saved_p and os.path.isfile(saved_p):
                    self.engine_path = saved_p
            except Exception:
                pass

    def _save_hw_config(self):
        try:
            with open(HW_CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump({
                    "path": self.engine_path,
                    "preset": "sf11",
                    "hash": self.hw_hash,
                    "threads": self.hw_threads,
                    "use_nnue": self.hw_nnue
                }, f, indent=2)
        except Exception:
            pass

    def _load_openings_db(self):
        if os.path.isfile(OPENINGS_CACHE_FILE):
            try:
                with open(OPENINGS_CACHE_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                if isinstance(data, list) and len(data) > 0:
                    seen = set((x[0], x[1]) for x in self.openings_db)
                    for item in data:
                        if isinstance(item, list) and len(item) >= 3 and item[2]:
                            key = (item[0], item[1])
                            if key not in seen:
                                seen.add(key)
                                self.openings_db.append([item[0], item[1], str(item[2]).strip()])
            except Exception:
                pass

    def _load_piece_assets(self):
        self.piece_images = {}
        if not HAS_PIL or not os.path.isdir(PIECES_DIR):
            return
        resample = getattr(Image, 'Resampling', Image).LANCZOS
        pad_size = max(32, int(self.sq_size * 0.88))
        for color in ('w', 'b'):
            for ptype in ('P', 'N', 'B', 'R', 'Q', 'K'):
                code = color + ptype
                fpath = os.path.join(PIECES_DIR, code + ".png")
                if os.path.isfile(fpath):
                    try:
                        im = Image.open(fpath).convert("RGBA")
                        im = im.resize((pad_size, pad_size), resample)
                        self.piece_images[code] = ImageTk.PhotoImage(im)
                    except Exception:
                        pass

    def _get_board_bg_image(self, img_char):
        if not HAS_PIL:
            return None
        if img_char in self.board_bg_cache:
            return self.board_bg_cache[img_char]
        fpath = find_board_theme_image(img_char)
        if not fpath:
            self.board_bg_cache[img_char] = None
            return None
        try:
            resample = getattr(Image, 'Resampling', Image).LANCZOS
            im = Image.open(fpath).convert("RGBA")
            im = im.resize((self.board_px, self.board_px), resample)
            tk_img = ImageTk.PhotoImage(im)
            self.board_bg_cache[img_char] = tk_img
            return tk_img
        except Exception:
            self.board_bg_cache[img_char] = None
            return None

    def _get_square_overlay(self, rgba_tuple):
        """Return cached semi-transparent square overlay so custom board textures stay visible."""
        if not HAS_PIL:
            return None
        if rgba_tuple in self.overlay_cache:
            return self.overlay_cache[rgba_tuple]
        try:
            im = Image.new("RGBA", (self.sq_size, self.sq_size), rgba_tuple)
            tk_img = ImageTk.PhotoImage(im)
            self.overlay_cache[rgba_tuple] = tk_img
            return tk_img
        except Exception:
            return None

    def _init_engine(self):
        if not self.engine_path or not os.path.isfile(self.engine_path):
            self.engine_path = find_stockfish_binary()
        if not self.engine_path:
            self.engine_name = "No Stockfish Found"
            return
        try:
            kwargs = {"timeout": 8.0}
            if os.name == 'nt' and hasattr(subprocess, 'CREATE_NO_WINDOW'):
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            try:
                self.engine = chess.engine.SimpleEngine.popen_uci(self.engine_path, **kwargs)
            except TypeError:
                self.engine = chess.engine.SimpleEngine.popen_uci(self.engine_path, timeout=8.0)
            self.engine_name = self.engine.id.get("name", "Stockfish")
            self._apply_engine_hw()
        except Exception:
            self.engine = None
            self.engine_name = "Engine Error"

    def _apply_engine_hw(self):
        if self.engine is None:
            return
        with self.engine_lock:
            try:
                opts = self.engine.options
                if "Threads" in opts:
                    self.engine.configure({"Threads": max(1, min(4, self.hw_threads))})
                if "Hash" in opts:
                    self.engine.configure({"Hash": max(16, min(256, self.hw_hash))})
                if "Use NNUE" in opts:
                    self.engine.configure({"Use NNUE": bool(self.hw_nnue)})
            except Exception:
                pass
        self._save_hw_config()

    def _shutdown_engine(self):
        if self.engine is not None:
            try:
                self.engine.quit()
            except Exception:
                pass
            self.engine = None

    def _on_close(self):
        self._stop_timers_and_jobs()
        self._shutdown_engine()
        self.root.destroy()

    def _stop_timers_and_jobs(self):
        for attr in ("timer_job", "demo_job", "replay_job"):
            job = getattr(self, attr, None)
            if job:
                try:
                    self.root.after_cancel(job)
                except Exception:
                    pass
                setattr(self, attr, None)

    # ------------------------------------------------------------------------
    # FULL-FEATURE SIDE-BY-SIDE NATIVE DESKTOP UI
    # ------------------------------------------------------------------------
    def _build_ui(self):
        root_frame = tk.Frame(self.root, bg="#161512")
        root_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        # LEFT COLUMN: Player Bars + Eval Bar + Chessboard
        left_col = tk.Frame(root_frame, bg="#161512")
        left_col.pack(side=tk.LEFT, fill=tk.Y)

        self.top_bar = tk.Frame(left_col, bg="#21201d", bd=1, relief=tk.SOLID)
        self.top_bar.pack(fill=tk.X, pady=(0, 5))
        top_left = tk.Frame(self.top_bar, bg="#21201d")
        top_left.pack(side=tk.LEFT, padx=8, pady=3)
        self.lbl_top_name = tk.Label(top_left, text="Black: Stockfish GM (2500)", fg="#f0f0f0", bg="#21201d", font=("Segoe UI", 10, "bold"), anchor="w")
        self.lbl_top_name.pack(anchor="w")
        self.lbl_top_cap = tk.Label(top_left, text="", fg="#b0b0b0", bg="#21201d", font=("Segoe UI", 9), anchor="w")
        self.lbl_top_cap.pack(anchor="w")
        self.lbl_top_timer = tk.Label(self.top_bar, text="10:00", fg="#ffffff", bg="#141311", font=("Consolas", 12, "bold"), padx=10, pady=4)
        self.lbl_top_timer.pack(side=tk.RIGHT, padx=8, pady=4)

        board_row = tk.Frame(left_col, bg="#161512")
        board_row.pack()

        self.eval_canvas = tk.Canvas(board_row, width=22, height=self.board_px, bg="#262421", highlightthickness=1, highlightbackground="#363431")
        self.eval_canvas.pack(side=tk.LEFT, padx=(0, 6))

        self.board_canvas = tk.Canvas(board_row, width=self.board_px, height=self.board_px, bg="#262421", highlightthickness=2, highlightbackground="#312f2c")
        self.board_canvas.pack(side=tk.LEFT)
        # Left click = move/drag or draw (when Draw mode ON)
        self.board_canvas.bind("<ButtonPress-1>", self._on_board_left_press)
        self.board_canvas.bind("<B1-Motion>", self._on_board_left_drag)
        self.board_canvas.bind("<ButtonRelease-1>", self._on_board_left_release)
        # Right click = always quick arrow/square drawing (Chess.com style!)
        self.board_canvas.bind("<ButtonPress-3>", self._on_board_right_press)
        self.board_canvas.bind("<B3-Motion>", self._on_board_right_drag)
        self.board_canvas.bind("<ButtonRelease-3>", self._on_board_right_release)

        self.bot_bar = tk.Frame(left_col, bg="#21201d", bd=1, relief=tk.SOLID)
        self.bot_bar.pack(fill=tk.X, pady=(5, 0))
        bot_left = tk.Frame(self.bot_bar, bg="#21201d")
        bot_left.pack(side=tk.LEFT, padx=8, pady=3)
        bot_name_row = tk.Frame(bot_left, bg="#21201d")
        bot_name_row.pack(anchor="w")
        self.lbl_bot_name = tk.Label(bot_name_row, text="White: Player", fg="#ffffff", bg="#21201d", font=("Segoe UI", 10, "bold"))
        self.lbl_bot_name.pack(side=tk.LEFT)
        self.lbl_elo_pill = tk.Label(bot_name_row, text="{0} ELO".format(self.player_rating), fg="#f0c15c", bg="#312f2c", font=("Segoe UI", 8, "bold"), padx=5, pady=1)
        self.lbl_elo_pill.pack(side=tk.LEFT, padx=(6, 0))
        self.lbl_bot_cap = tk.Label(bot_left, text="", fg="#b0b0b0", bg="#21201d", font=("Segoe UI", 9), anchor="w")
        self.lbl_bot_cap.pack(anchor="w")
        self.lbl_bot_timer = tk.Label(self.bot_bar, text="10:00", fg="#ffffff", bg="#141311", font=("Consolas", 12, "bold"), padx=10, pady=4)
        self.lbl_bot_timer.pack(side=tk.RIGHT, padx=8, pady=4)

        # RIGHT COLUMN: Header, Opening, Multi-PV, Moves, Eval Graph, Draw Bar, Controls
        right_col = tk.Frame(root_frame, bg="#161512")
        right_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(12, 0))

        hdr = tk.Frame(right_col, bg="#161512")
        hdr.pack(fill=tk.X, pady=(0, 3))
        tk.Label(hdr, text="JOHNNY CHESS", fg="#81b64c", bg="#161512", font=("Segoe UI", 12, "bold")).pack(side=tk.LEFT)
        self.lbl_hw_badge = tk.Label(
            hdr,
            text="{0} • {1}C/{2}MB".format(self.engine_name[:14], self.hw_threads, self.hw_hash),
            fg="#f0c15c", bg="#24221f", font=("Segoe UI", 8, "bold"), padx=6, pady=2, cursor="hand2"
        )
        self.lbl_hw_badge.pack(side=tk.RIGHT)
        self.lbl_hw_badge.bind("<Button-1>", lambda _e: self.open_settings_dialog())

        self.lbl_opening = tk.Label(right_col, text="A00: Starting Position", fg="#81b64c", bg="#21201d", font=("Segoe UI", 9, "bold"), anchor="w", padx=8, pady=4)
        self.lbl_opening.pack(fill=tk.X, pady=(0, 4))

        self.lbl_multipv = tk.Label(right_col, text="Top Lines: Ready...", fg="#a8c4e0", bg="#1c1b18", font=("Consolas", 8), anchor="w", padx=6, pady=3)
        if self.show_multipv:
            self.lbl_multipv.pack(fill=tk.X, pady=(0, 4))

        self.lbl_status = tk.Label(right_col, text="Ready to play — Your turn", fg="#f0f0f0", bg="#1c1b18", font=("Segoe UI", 9, "bold"), anchor="center", padx=6, pady=4)
        self.lbl_status.pack(fill=tk.X, pady=(0, 4))

        # Move History Box
        moves_frame = tk.Frame(right_col, bg="#1c1b18", bd=1, relief=tk.SOLID)
        moves_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 4))
        tk.Label(moves_frame, text="Move History", fg="#888", bg="#1c1b18", font=("Segoe UI", 8, "bold"), anchor="w", padx=6, pady=2).pack(fill=tk.X)
        scroll_y = tk.Scrollbar(moves_frame, orient=tk.VERTICAL)
        self.moves_text = tk.Text(
            moves_frame, height=6, bg="#181715", fg="#e0e0e0", font=("Consolas", 9),
            bd=0, padx=6, pady=3, state=tk.DISABLED, wrap=tk.WORD, yscrollcommand=scroll_y.set
        )
        scroll_y.config(command=self.moves_text.yview)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.moves_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Live Eval Graph with Blunder Dots
        self.graph_canvas = tk.Canvas(right_col, height=52, bg="#181715", highlightthickness=1, highlightbackground="#312f2c", cursor="hand2")
        self.graph_canvas.pack(fill=tk.X, pady=(0, 5))
        self.graph_canvas.bind("<Button-1>", self._on_graph_click)

        # Hidden-by-default Draw Palette Bar (shown when Draw Mode ON)
        self.draw_bar = tk.Frame(right_col, bg="#1c1b18", bd=1, relief=tk.SOLID, padx=4, pady=3)
        for idx, (cname, chex, _rgba) in enumerate(DRAW_COLORS):
            b = tk.Button(
                self.draw_bar, text="●", fg=chex, bg="#1c1b18", activebackground="#2b2a27",
                font=("Segoe UI", 12, "bold"), bd=0, padx=4, cursor="hand2",
                command=lambda i=idx: self._set_draw_color(i)
            )
            b.pack(side=tk.LEFT)
        self._make_btn(self.draw_bar, "Undo", self.undo_annotation, bg="#282623", fg="#ddd", pady=2).pack(side=tk.RIGHT, padx=2)
        self._make_btn(self.draw_bar, "Redo", self.redo_annotation, bg="#282623", fg="#ddd", pady=2).pack(side=tk.RIGHT, padx=2)
        self._make_btn(self.draw_bar, "Clear", self.clear_annotations, bg="#4a2020", fg="#ff9999", pady=2).pack(side=tk.RIGHT, padx=2)

        # Navigation & Replay Row
        nav_row = tk.Frame(right_col, bg="#161512")
        nav_row.pack(fill=tk.X, pady=(0, 4))
        self._make_btn(nav_row, "|<", self.go_start).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        self._make_btn(nav_row, "<", self.go_prev).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        self.btn_replay = self._make_btn(nav_row, "Play", self.toggle_replay)
        self.btn_replay.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        self.btn_speed = self._make_btn(nav_row, "1x", self.cycle_replay_speed)
        self.btn_speed.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        self._make_btn(nav_row, ">", self.go_next).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        self._make_btn(nav_row, ">|", self.go_live).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)

        # Match Controls Row
        ctrl_row = tk.Frame(right_col, bg="#161512")
        ctrl_row.pack(fill=tk.X, pady=(0, 4))
        self._make_btn(ctrl_row, "Hint", self.request_hint, bg="#38311e", fg="#f0c15c").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(ctrl_row, "Flip", self.flip_board).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(ctrl_row, "Undo", self.takeback_move).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(ctrl_row, "Draw", self.offer_draw).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(ctrl_row, "Resign", self.resign_game, bg="#4a2020", fg="#ff9999").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

        # Primary Menu Row 1
        main_row1 = tk.Frame(right_col, bg="#161512")
        main_row1.pack(fill=tk.X, pady=(0, 4))
        self._make_btn(main_row1, "New Game", self.open_setup_dialog, bg="#81b64c", fg="#ffffff").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self.btn_draw_toggle = self._make_btn(main_row1, "Arrows", self.toggle_draw_mode, bg="#282623", fg="#f0c15c")
        self.btn_draw_toggle.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(main_row1, "Kundli Report", self.open_kundli_report_dialog, bg="#2b5278", fg="#ffffff").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

        # Primary Menu Row 2 (Openings, Endgames, Saved Games, Save PGN, Themes/Settings)
        main_row2 = tk.Frame(right_col, bg="#161512")
        main_row2.pack(fill=tk.X)
        self._make_btn(main_row2, "Openings", self.open_openings_dialog, bg="#3a3220", fg="#f0c15c").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        self._make_btn(main_row2, "Endgames", self.open_endgame_dialog, bg="#282623", fg="#ddd").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        self._make_btn(main_row2, "Archive", self.open_vault_dialog, bg="#282623", fg="#ddd").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        self._make_btn(main_row2, "Save PGN", self.save_pgn_to_app_folder, bg="#252c36", fg="#90c2ff").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        self._make_btn(main_row2, "Themes/Set", self.open_settings_dialog, bg="#282623", fg="#81b64c").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)

    def _make_btn(self, parent, text, cmd, bg="#282623", fg="#e4e4e4", pady=6):
        return tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg,
            activebackground="#3b3935", activeforeground="#ffffff",
            font=("Segoe UI", 8, "bold"), bd=0, padx=5, pady=pady, cursor="hand2"
        )

    # ------------------------------------------------------------------------
    # BOARD RENDERING (WITH ALL 10 CUSTOM IMAGE THEMES + ALPHA HIGHLIGHTS)
    # ------------------------------------------------------------------------
    def _sq_to_rc(self, sq):
        f = chess.square_file(sq)
        r = chess.square_rank(sq)
        if self.orientation == chess.WHITE:
            return (7 - r, f)
        return (r, 7 - f)

    def _rc_to_sq(self, row, col):
        if row < 0 or row > 7 or col < 0 or col > 7:
            return None
        if self.orientation == chess.WHITE:
            return chess.square(col, 7 - row)
        return chess.square(7 - col, row)

    def _xy_to_sq(self, x, y):
        return self._rc_to_sq(int(y // self.sq_size), int(x // self.sq_size))

    def _sq_center(self, sq):
        r, c = self._sq_to_rc(sq)
        return (c * self.sq_size + self.sq_size // 2, r * self.sq_size + self.sq_size // 2)

    def _get_virtual_premove_board(self):
        v = chess.Board(self.board.fen())
        for f_sq, t_sq in self.premove_queue:
            p = v.piece_at(f_sq)
            if p and p.color == self.player_color:
                v.remove_piece_at(f_sq)
                to_r = chess.square_rank(t_sq)
                if p.piece_type == chess.PAWN and (to_r == 7 or to_r == 0):
                    p = chess.Piece(chess.QUEEN, self.player_color)
                v.set_piece_at(t_sq, p)
        v.turn = self.player_color
        v.ep_square = None
        return v

    def render_board(self):
        c = self.board_canvas
        c.delete("all")

        theme_cfg = BOARD_THEMES.get(self.theme_name, BOARD_THEMES["Classic Green"])
        light_col = theme_cfg["light"]
        dark_col = theme_cfg["dark"]

        bg_img = None
        if theme_cfg.get("type") == "image" and theme_cfg.get("img"):
            bg_img = self._get_board_bg_image(theme_cfg["img"])

        if bg_img is not None:
            c.create_image(0, 0, anchor="nw", image=bg_img)

        is_live = (self.history_idx == len(self.history) - 1)
        rec = self.history[self.history_idx] if self.history else None
        if is_live and self.premove_queue:
            disp_board = self._get_virtual_premove_board()
        else:
            disp_board = chess.Board(rec["fen"]) if rec else self.board

        last_move = rec["move"] if (rec and rec.get("move")) else None
        last_cls = rec.get("cls") if rec else None
        in_check_sq = disp_board.king(disp_board.turn) if disp_board.is_check() else None

        # Precompute premove squares
        pm_squares = {}
        if is_live and self.premove_queue:
            for idx, (pf, pt) in enumerate(self.premove_queue):
                pm_squares[pf] = pm_squares.get(pf)
                pm_squares[pt] = idx + 1

        # Draw squares & overlays
        for row in range(8):
            for col in range(8):
                sq = self._rc_to_sq(row, col)
                x0 = col * self.sq_size
                y0 = row * self.sq_size
                x1 = x0 + self.sq_size
                y1 = y0 + self.sq_size
                is_light = ((chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1)

                if bg_img is None:
                    c.create_rectangle(x0, y0, x1, y1, fill=(light_col if is_light else dark_col), outline="")

                # Transparent or solid square highlights
                overlay_rgba = None
                solid_hl = None
                if last_move and (sq == last_move.from_square or sq == last_move.to_square):
                    overlay_rgba = (245, 246, 130, 128)
                    solid_hl = "#f6f682" if is_light else "#baca44"
                if sq in pm_squares:
                    overlay_rgba = (235, 64, 52, 135)
                    solid_hl = "#d9534f"
                if self.selected_sq == sq:
                    overlay_rgba = (245, 246, 110, 170)
                    solid_hl = "#f5f660"
                if in_check_sq == sq:
                    overlay_rgba = (235, 40, 40, 175)
                    solid_hl = "#e63946"

                # King game-end highlight
                piece = disp_board.piece_at(sq)
                if is_live and self.match_ended and self.game_end_winner and piece and piece.piece_type == chess.KING:
                    if self.game_end_winner == "draw":
                        overlay_rgba = (56, 189, 248, 195)
                        solid_hl = "#38bdf8"
                    elif (self.game_end_winner == "w" and piece.color == chess.WHITE) or (self.game_end_winner == "b" and piece.color == chess.BLACK):
                        overlay_rgba = (129, 182, 76, 200)
                        solid_hl = "#81b64c"
                    else:
                        overlay_rgba = (202, 52, 49, 205)
                        solid_hl = "#ca3431"

                if overlay_rgba is not None:
                    ov = self._get_square_overlay(overlay_rgba) if bg_img is not None else None
                    if ov is not None:
                        c.create_image(x0, y0, anchor="nw", image=ov)
                    else:
                        c.create_rectangle(x0, y0, x1, y1, fill=solid_hl, outline="")

                # Custom square highlight annotations
                for ann in self.annotations:
                    if ann["from"] == ann["to"] and ann["from"] == sq:
                        ov = self._get_square_overlay(ann["rgba"])
                        if ov is not None:
                            c.create_image(x0, y0, anchor="nw", image=ov)
                        else:
                            c.create_rectangle(x0 + 2, y0 + 2, x1 - 2, y1 - 2, outline=ann["color"], width=3)

                # Coordinates
                coord_col = "#1a1a1a" if is_light else "#f4f4f4"
                if col == 0:
                    c.create_text(x0 + 4, y0 + 2, text=str(chess.square_rank(sq) + 1), anchor="nw", fill=coord_col, font=("Segoe UI", 8, "bold"))
                if row == 7:
                    c.create_text(x1 - 3, y1 - 1, text=chess.FILE_NAMES[chess.square_file(sq)], anchor="se", fill=coord_col, font=("Segoe UI", 8, "bold"))

                # Piece
                if piece and not (self.is_dragging and self.drag_from_sq == sq):
                    pcode = ('w' if piece.color == chess.WHITE else 'b') + piece.symbol().upper()
                    cx = x0 + self.sq_size // 2
                    cy = y0 + self.sq_size // 2
                    if pcode in self.piece_images:
                        c.create_image(cx, cy, image=self.piece_images[pcode])
                    else:
                        txt_col = "#ffffff" if piece.color == chess.WHITE else "#111111"
                        c.create_text(cx, cy, text=UNICODE_PIECES.get(pcode, "?"), fill=txt_col, font=("Segoe UI Symbol", int(self.sq_size * 0.58)))

                # Premove step badge (#1, #2)
                if sq in pm_squares and pm_squares[sq]:
                    c.create_rectangle(x0 + 2, y1 - 15, x0 + 20, y1 - 2, fill="#e63946", outline="")
                    c.create_text(x0 + 11, y1 - 8, text="#{0}".format(pm_squares[sq]), fill="#fff", font=("Segoe UI", 7, "bold"))

                # Move classification badge (★ / ✓ / ?! / ? / ??)
                show_badge = self.show_live_badges or self.match_ended or self.analysis_mode
                if show_badge and last_move and last_move.to_square == sq and last_cls:
                    bx, by = x1 - 9, y0 + 9
                    c.create_oval(bx - 8, by - 8, bx + 8, by + 8, fill=last_cls["color"], outline="#ffffff", width=1)
                    c.create_text(bx, by, text=last_cls["symbol"], fill="#ffffff", font=("Segoe UI", 7, "bold"))

                # Legal move dots / capture rings
                if is_live and sq in self.legal_targets:
                    cx = x0 + self.sq_size // 2
                    cy = y0 + self.sq_size // 2
                    if piece is not None:
                        r_out = int(self.sq_size * 0.44)
                        c.create_oval(cx - r_out, cy - r_out, cx + r_out, cy + r_out, outline="#222222", width=4)
                    else:
                        r_dot = max(6, int(self.sq_size * 0.16))
                        c.create_oval(cx - r_dot, cy - r_dot, cx + r_dot, cy + r_dot, fill="#333333", outline="")

        # Draw user arrow annotations + live preview
        for ann in self.annotations:
            if ann["from"] != ann["to"]:
                self._draw_arrow_on_canvas(ann["from"], ann["to"], ann["color"])
        if self.draw_start_sq is not None and self.draw_curr_sq is not None and self.draw_start_sq != self.draw_curr_sq:
            self._draw_arrow_on_canvas(self.draw_start_sq, self.draw_curr_sq, DRAW_COLORS[self.draw_color_idx][1])

        # Draw Hint / Coach / Blunder Comparison Arrows
        for f_sq, t_sq, a_col in self.hint_arrows:
            self._draw_arrow_on_canvas(f_sq, t_sq, a_col)

        self._render_eval_bar()
        self._render_material(disp_board)
        self._render_eval_graph()

    def _draw_arrow_on_canvas(self, from_sq, to_sq, color):
        c = self.board_canvas
        x1, y1 = self._sq_center(from_sq)
        x2, y2 = self._sq_center(to_sq)

        df = abs(chess.square_file(from_sq) - chess.square_file(to_sq))
        dr = abs(chess.square_rank(from_sq) - chess.square_rank(to_sq))

        # Knight L-shape arrow
        if (df == 1 and dr == 2) or (df == 2 and dr == 1):
            if abs(x2 - x1) > abs(y2 - y1):
                cx, cy = x2, y1
            else:
                cx, cy = x1, y2
            c.create_line(x1, y1, cx, cy, fill=color, width=6, capstyle=tk.ROUND)
            c.create_line(cx, cy, x2, y2, fill=color, width=6, arrow=tk.LAST, arrowshape=(14, 18, 7), capstyle=tk.ROUND)
        else:
            c.create_line(x1, y1, x2, y2, fill=color, width=6, arrow=tk.LAST, arrowshape=(14, 18, 7), capstyle=tk.ROUND)

    def _render_eval_bar(self):
        ec = self.eval_canvas
        ec.delete("all")
        if not self.show_eval_bar:
            return
        w = 22
        h = self.board_px
        rec = self.history[self.history_idx] if self.history else {"eval_pct": 50.0, "eval_text": "0.0"}
        wpct = float(rec.get("eval_pct", 50.0))
        txt = rec.get("eval_text", "0.0")

        white_h = int((wpct / 100.0) * h)
        ec.create_rectangle(0, 0, w, h, fill="#262421", outline="")
        if self.orientation == chess.WHITE:
            ec.create_rectangle(0, h - white_h, w, h, fill="#f0f0f0", outline="")
            if wpct >= 50:
                ec.create_text(w // 2, h - 8, text=txt, fill="#161512", font=("Segoe UI", 7, "bold"))
            else:
                ec.create_text(w // 2, 8, text=txt, fill="#f0f0f0", font=("Segoe UI", 7, "bold"))
        else:
            ec.create_rectangle(0, 0, w, white_h, fill="#f0f0f0", outline="")
            if wpct >= 50:
                ec.create_text(w // 2, 8, text=txt, fill="#161512", font=("Segoe UI", 7, "bold"))
            else:
                ec.create_text(w // 2, h - 8, text=txt, fill="#f0f0f0", font=("Segoe UI", 7, "bold"))

    def _render_material(self, disp_board):
        vals = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
        start = {chess.PAWN: 8, chess.KNIGHT: 2, chess.BISHOP: 2, chess.ROOK: 2, chess.QUEEN: 1}
        icons_w = {chess.PAWN: '♙', chess.KNIGHT: '♘', chess.BISHOP: '♗', chess.ROOK: '♖', chess.QUEEN: '♕'}
        icons_b = {chess.PAWN: '♟', chess.KNIGHT: '♞', chess.BISHOP: '♝', chess.ROOK: '♜', chess.QUEEN: '♛'}

        w_score = b_score = 0
        cap_by_w = []
        cap_by_b = []
        for pt in (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
            wc = len(disp_board.pieces(pt, chess.WHITE))
            bc = len(disp_board.pieces(pt, chess.BLACK))
            w_score += wc * vals[pt]
            b_score += bc * vals[pt]
            cap_by_w.append(icons_b[pt] * max(0, start[pt] - bc))
            cap_by_b.append(icons_w[pt] * max(0, start[pt] - wc))

        diff = w_score - b_score
        w_txt = "".join(cap_by_w) + (" +{0}".format(diff) if diff > 0 else "")
        b_txt = "".join(cap_by_b) + (" +{0}".format(-diff) if diff < 0 else "")

        if self.orientation == chess.WHITE:
            self.lbl_bot_cap.config(text=w_txt)
            self.lbl_top_cap.config(text=b_txt)
        else:
            self.lbl_top_cap.config(text=w_txt)
            self.lbl_bot_cap.config(text=b_txt)

    def _render_eval_graph(self, target_canvas=None):
        gc = target_canvas or self.graph_canvas
        gc.delete("all")
        w = gc.winfo_width()
        h = gc.winfo_height()
        if w < 50:
            w = 340
        if h < 30:
            h = 52
        gc.create_rectangle(0, 0, w, h, fill="#1e1d1a", outline="")
        mid_y = h // 2

        n = len(self.history)
        if n > 1:
            step = float(w) / (n - 1)
            poly = [0, h]
            line_pts = []
            for i, rec in enumerate(self.history):
                pct = max(4.0, min(96.0, float(rec.get("eval_pct", 50.0))))
                x = i * step
                y = h - (pct / 100.0) * h
                poly.extend([x, y])
                line_pts.extend([x, y])
            poly.extend([w, h])
            gc.create_polygon(poly, fill="#d8d8d8", outline="")
            gc.create_line(line_pts, fill="#81b64c", width=2)

            cx = self.history_idx * step
            gc.create_line(cx, 0, cx, h, fill="#f0c15c", width=2)

            # Blunder / Mistake / Inaccuracy markers
            for i in range(1, n):
                cls = self.history[i].get("cls")
                if not cls:
                    continue
                lbl = cls.get("label")
                if lbl in ("Blunder", "Mistake", "Inaccuracy"):
                    pct = max(4.0, min(96.0, float(self.history[i].get("eval_pct", 50.0))))
                    dx = i * step
                    dy = h - (pct / 100.0) * h
                    r = 4 if lbl == "Blunder" else 3
                    gc.create_oval(dx - r, dy - r, dx + r, dy + r, fill=cls["color"], outline="#ffffff", width=1)

        gc.create_line(0, mid_y, w, mid_y, fill="#ff3b30", dash=(4, 3), width=1)
        gc.create_text(12, mid_y - 6, text="0.0", fill="#ff3b30", font=("Consolas", 7, "bold"))

    def _on_graph_click(self, event):
        n = len(self.history)
        if n <= 1:
            return
        w = self.graph_canvas.winfo_width() or 340
        ratio = max(0.0, min(1.0, float(event.x) / w))
        self.history_idx = max(0, min(n - 1, int(round(ratio * (n - 1)))))
        self.selected_sq = None
        self.legal_targets = []
        self.hint_arrows = []
        self.render_board()
        self._update_opening_bar()
        self._update_status_text()

    def _update_moves_text(self):
        self.moves_text.config(state=tk.NORMAL)
        self.moves_text.delete("1.0", tk.END)
        parts = []
        for i in range(1, len(self.history)):
            san = self.history[i].get("san", "")
            cls = self.history[i].get("cls")
            sym = ""
            if cls and cls.get("label") in ("Blunder", "Mistake", "Inaccuracy"):
                sym = cls["symbol"]
            if i % 2 == 1:
                parts.append("{0}. {1}{2}".format((i + 1) // 2, san, sym))
            else:
                parts.append("{0}{1}  ".format(san, sym))
        self.moves_text.insert(tk.END, " ".join(parts))
        self.moves_text.see(tk.END)
        self.moves_text.config(state=tk.DISABLED)

    def _update_player_headers(self):
        if self.orientation == chess.WHITE:
            self.lbl_bot_name.config(text="White: " + self.white_name)
            self.lbl_top_name.config(text="Black: " + self.black_name)
        else:
            self.lbl_top_name.config(text="White: " + self.white_name)
            self.lbl_bot_name.config(text="Black: " + self.black_name)
        self.lbl_elo_pill.config(text="{0} ELO".format(self.player_rating))
        if self.game_mode == "pvb" and self.orientation == self.player_color:
            self.lbl_elo_pill.pack(side=tk.LEFT, padx=(6, 0))
        else:
            self.lbl_elo_pill.pack_forget()
        self._update_timers_ui()

    def _update_opening_bar(self):
        played = [_norm_san(self.history[i].get("san", "")) for i in range(1, self.history_idx + 1) if self.history[i].get("san")]
        if not played:
            self.lbl_opening.config(text="A00: Starting Position")
            return
        best = None
        best_len = 0
        for op in self.openings_db:
            toks = [_norm_san(t) for t in op[2].split() if t]
            if len(toks) <= len(played) and toks == played[:len(toks)]:
                if len(toks) > best_len:
                    best = op
                    best_len = len(toks)
        if best:
            self.lbl_opening.config(text="{0}: {1}".format(best[0], best[1]))

    # ------------------------------------------------------------------------
    # ARROW & SQUARE DRAWING CONTROLS
    # ------------------------------------------------------------------------
    def toggle_draw_mode(self):
        self.draw_mode = not self.draw_mode
        if self.draw_mode:
            self.btn_draw_toggle.config(bg="#e63946", fg="#ffffff", text="Done Draw")
            self.draw_bar.pack(fill=tk.X, pady=(0, 4), before=self.graph_canvas)
            self.lbl_status.config(text="Draw Mode ON: Drag for Arrow / Knight L-Arrow, Click for Square")
        else:
            self.btn_draw_toggle.config(bg="#282623", fg="#f0c15c", text="Arrows")
            self.draw_bar.pack_forget()
            self._update_status_text()

    def _set_draw_color(self, idx):
        self.draw_color_idx = idx
        self.lbl_status.config(text="Draw Color: " + DRAW_COLORS[idx][0])

    def undo_annotation(self):
        if self.annotations:
            self.redo_annotations.append(self.annotations.pop())
            self.render_board()

    def redo_annotation(self):
        if self.redo_annotations:
            self.annotations.append(self.redo_annotations.pop())
            self.render_board()

    def clear_annotations(self):
        self.annotations = []
        self.redo_annotations = []
        self.render_board()

    def _commit_annotation(self, from_sq, to_sq):
        if from_sq is None or to_sq is None:
            return
        for i, a in enumerate(self.annotations):
            if a["from"] == from_sq and a["to"] == to_sq:
                del self.annotations[i]
                self.redo_annotations = []
                self.render_board()
                return
        _, chex, rgba = DRAW_COLORS[self.draw_color_idx]
        self.annotations.append({"from": from_sq, "to": to_sq, "color": chex, "rgba": rgba})
        self.redo_annotations = []
        self.render_board()

    def _on_board_right_press(self, event):
        sq = self._xy_to_sq(event.x, event.y)
        if sq is not None:
            self.draw_start_sq = sq
            self.draw_curr_sq = sq

    def _on_board_right_drag(self, event):
        if self.draw_start_sq is None:
            return
        sq = self._xy_to_sq(event.x, event.y)
        if sq is not None and sq != self.draw_curr_sq:
            self.draw_curr_sq = sq
            self.render_board()

    def _on_board_right_release(self, event):
        if self.draw_start_sq is None:
            return
        end_sq = self._xy_to_sq(event.x, event.y) or self.draw_curr_sq or self.draw_start_sq
        start_sq = self.draw_start_sq
        self.draw_start_sq = None
        self.draw_curr_sq = None
        self._commit_annotation(start_sq, end_sq)

    # ------------------------------------------------------------------------
    # MOUSE CLICK, DRAG-AND-DROP & MULTI-PREMOVE INTERACTION
    # ------------------------------------------------------------------------
    def _is_premove_turn(self):
        return (
            self.premove_enabled
            and not self.match_ended
            and not self.analysis_mode
            and self.game_mode == "pvb"
            and self.board.turn != self.player_color
            and self.history_idx == len(self.history) - 1
        )

    def _on_board_left_press(self, event):
        if self.draw_mode:
            self._on_board_right_press(event)
            return

        if self.annotations:
            self.annotations = []

        sq = self._xy_to_sq(event.x, event.y)
        if sq is None:
            return

        if self.history_idx < len(self.history) - 1:
            if not self.match_ended and not self.analysis_mode:
                self.lbl_status.config(text="Viewing past move — Click '>|' to continue live match")
                return
            # Branch free analysis from past move
            self.history = self.history[:self.history_idx + 1]
            self.board = chess.Board(self.history[-1]["fen"])
            self.analysis_mode = True
            self.match_ended = False
            self.game_end_winner = None

        if self.match_ended and not self.analysis_mode:
            return
        if self.game_mode in ("bvb", "eve") and not self.analysis_mode:
            return

        # Handle Multi-Premove during bot's turn
        if self._is_premove_turn():
            if self.selected_sq is not None and sq in self.legal_targets:
                self.premove_queue.append((self.selected_sq, sq))
                self.selected_sq = None
                self.legal_targets = []
                self.sound.play("move")
                self.lbl_status.config(text="Premove #{0} queued!".format(len(self.premove_queue)))
                self.render_board()
                return
            vboard = self._get_virtual_premove_board()
            vp = vboard.piece_at(sq)
            if vp and vp.color == self.player_color:
                self.selected_sq = sq
                self.legal_targets = [m.to_square for m in vboard.legal_moves if m.from_square == sq]
                self.drag_from_sq = sq
                self.drag_start_xy = (event.x, event.y)
                self.is_dragging = False
                self.render_board()
            else:
                self.selected_sq = None
                self.legal_targets = []
                if self.premove_queue:
                    self.premove_queue = []
                    self.lbl_status.config(text="Premoves cleared.")
                self.render_board()
            return

        # Normal Human Turn
        if self.selected_sq is not None and sq in self.legal_targets:
            self._attempt_human_move(self.selected_sq, sq)
            return

        if self.selected_sq == sq:
            self.selected_sq = None
            self.legal_targets = []
            self.render_board()
            return

        piece = self.board.piece_at(sq)
        if piece and piece.color == self.board.turn:
            self.selected_sq = sq
            self.legal_targets = [m.to_square for m in self.board.legal_moves if m.from_square == sq]
            self.drag_from_sq = sq
            self.drag_start_xy = (event.x, event.y)
            self.is_dragging = False
            self.render_board()
        else:
            self.selected_sq = None
            self.legal_targets = []
            self.render_board()

    def _on_board_left_drag(self, event):
        if self.draw_mode:
            self._on_board_right_drag(event)
            return
        if self.drag_from_sq is None:
            return
        dx = event.x - self.drag_start_xy[0]
        dy = event.y - self.drag_start_xy[1]
        if not self.is_dragging and (dx * dx + dy * dy) > 36:
            self.is_dragging = True
            self.render_board()
            src_board = self._get_virtual_premove_board() if self._is_premove_turn() else self.board
            piece = src_board.piece_at(self.drag_from_sq)
            if piece:
                pcode = ('w' if piece.color == chess.WHITE else 'b') + piece.symbol().upper()
                if pcode in self.piece_images:
                    self.drag_item_id = self.board_canvas.create_image(event.x, event.y, image=self.piece_images[pcode])
                else:
                    self.drag_item_id = self.board_canvas.create_text(event.x, event.y, text=UNICODE_PIECES.get(pcode, "?"), font=("Segoe UI Symbol", int(self.sq_size * 0.6)))
        elif self.is_dragging and self.drag_item_id is not None:
            self.board_canvas.coords(self.drag_item_id, event.x, event.y)

    def _on_board_left_release(self, event):
        if self.draw_mode:
            self._on_board_right_release(event)
            return
        if self.drag_from_sq is None:
            return
        from_sq = self.drag_from_sq
        was_drag = self.is_dragging
        self.drag_from_sq = None
        self.is_dragging = False
        self.drag_item_id = None

        if was_drag:
            to_sq = self._xy_to_sq(event.x, event.y)
            if to_sq is not None and to_sq != from_sq and to_sq in self.legal_targets:
                if self._is_premove_turn():
                    self.premove_queue.append((from_sq, to_sq))
                    self.selected_sq = None
                    self.legal_targets = []
                    self.sound.play("move")
                    self.lbl_status.config(text="Premove #{0} queued!".format(len(self.premove_queue)))
                    self.render_board()
                else:
                    self._attempt_human_move(from_sq, to_sq)
                return
            self.render_board()

    def _ask_promotion_piece(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Promote Pawn")
        dlg.configure(bg="#21201d")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        choice = {"piece": chess.QUEEN}
        tk.Label(dlg, text="Choose Promotion Piece:", fg="#fff", bg="#21201d", font=("Segoe UI", 10, "bold")).pack(padx=14, pady=(10, 8))
        row = tk.Frame(dlg, bg="#21201d")
        row.pack(padx=12, pady=(0, 12))
        for label, ptype in (("Queen", chess.QUEEN), ("Rook", chess.ROOK), ("Bishop", chess.BISHOP), ("Knight", chess.KNIGHT)):
            def _pick(pt=ptype):
                choice["piece"] = pt
                dlg.destroy()
            self._make_btn(row, label, _pick, bg="#81b64c", fg="#fff").pack(side=tk.LEFT, padx=4)
        self.root.wait_window(dlg)
        return choice["piece"]

    def _attempt_human_move(self, from_sq, to_sq, auto_queen=False):
        piece = self.board.piece_at(from_sq)
        promo = None
        if piece and piece.piece_type == chess.PAWN:
            to_rank = chess.square_rank(to_sq)
            if (piece.color == chess.WHITE and to_rank == 7) or (piece.color == chess.BLACK and to_rank == 0):
                promo = chess.QUEEN if auto_queen else self._ask_promotion_piece()

        move = chess.Move(from_sq, to_sq, promotion=promo)
        if move not in self.board.legal_moves:
            self.sound.play("illegal")
            self.selected_sq = None
            self.legal_targets = []
            self.render_board()
            return

        # Interactive Opening Coach Practice validation
        if self.coach_state["active"] and self.coach_state["idx"] < len(self.coach_state["moves"]):
            expected_san = self.coach_state["moves"][self.coach_state["idx"]]
            played_san = self.board.san(move)
            if _norm_san(played_san) != _norm_san(expected_san):
                self.sound.play("illegal")
                self.selected_sq = None
                self.legal_targets = []
                try:
                    exp_mv = self.board.parse_san(expected_san)
                    self.hint_arrows = [(exp_mv.from_square, exp_mv.to_square, "#e63946")]
                except Exception:
                    pass
                self.render_board()
                self.lbl_status.config(text="Book move is {0} — Try again!".format(expected_san))
                return
            self.coach_state["idx"] += 1
            self._commit_move(move)
            self.root.after(260, self._advance_coach_practice)
            return

        self._commit_move(move)

        if self.game_mode == "pvp" and self.auto_flip_pvp and not self.match_ended:
            self.root.after(180, self.flip_board)
        elif not self.match_ended and not self.analysis_mode:
            if self.game_mode in ("bvb", "eve") or (self.game_mode == "pvb" and self.board.turn != self.player_color):
                self.root.after(140, self._trigger_ai_move)

    def _commit_move(self, move, best_uci="", best_san=""):
        san = self.board.san(move)
        is_cap = self.board.is_capture(move)
        is_castle = self.board.is_castling(move)
        mover_color = self.board.turn

        self.board.push(move)
        self.selected_sq = None
        self.legal_targets = []
        self.hint_arrows = []

        if not self.timer_started and not self.analysis_mode and not self.is_infinite_time:
            self.timer_started = True
            self._start_clock_tick()
        elif not self.is_infinite_time and not self.analysis_mode and self.increment > 0:
            if mover_color == chess.WHITE:
                self.white_time += self.increment
            else:
                self.black_time += self.increment
            self._update_timers_ui()

        if self.board.is_checkmate() or self.board.is_game_over():
            self.sound.play("gameover")
        elif self.board.is_check():
            self.sound.play("check")
        elif is_castle:
            self.sound.play("castle")
        elif move.promotion:
            self.sound.play("promote")
        elif is_cap:
            self.sound.play("capture")
        else:
            self.sound.play("move")

        prev_rec = self.history[-1] if self.history else {"eval_pct": 50.0, "eval_text": "0.0", "cp": 0}
        rec = {
            "fen": self.board.fen(),
            "move": move,
            "san": san,
            "color": "w" if mover_color == chess.WHITE else "b",
            "eval_pct": prev_rec.get("eval_pct", 50.0),
            "eval_text": prev_rec.get("eval_text", "0.0"),
            "cp": prev_rec.get("cp", 0),
            "best_uci": best_uci or prev_rec.get("next_best_uci", ""),
            "best_san": best_san or prev_rec.get("next_best_san", ""),
            "cls": None
        }
        self.history.append(rec)
        self.history_idx = len(self.history) - 1

        self.render_board()
        self._update_moves_text()
        self._update_opening_bar()
        self._check_game_end()
        self._update_status_text()

        if self.engine is not None and not self.board.is_game_over():
            self._request_async_eval(self.history_idx, rec["fen"])

    # ------------------------------------------------------------------------
    # STOCKFISH AI, ASYNC EVAL, MULTI-PV & HINT
    # ------------------------------------------------------------------------
    def _trigger_ai_move(self):
        if self.match_ended or self.analysis_mode or self.board.is_game_over():
            return
        if self.engine is None:
            self.lbl_status.config(text="Stockfish missing! Put 32-bit stockfish.exe in engines/")
            return
        if self.game_mode == "pvb" and self.board.turn == self.player_color:
            return

        self.ai_thinking = True
        self.ai_token += 1
        my_token = self.ai_token
        if self.game_mode == "eve":
            turn_elo = "2800"
        else:
            turn_elo = self.white_elo if (self.game_mode == "bvb" and self.board.turn == chess.WHITE) else self.black_elo
        side_name = self.white_name if self.board.turn == chess.WHITE else self.black_name
        self.lbl_status.config(text="{0} thinking...".format(side_name))

        fen_snapshot = self.board.fen()
        threading.Thread(target=self._ai_worker, args=(my_token, fen_snapshot, turn_elo), daemon=True).start()

    def _ai_worker(self, token, fen_str, elo_key):
        cfg = ELO_CONFIG.get(str(elo_key), ELO_CONFIG["2500"])
        tmp_board = chess.Board(fen_str)
        chosen = None
        best_mv = None
        eval_info = None

        with self.engine_lock:
            if self.engine is None or token != self.ai_token:
                return
            try:
                opts = self.engine.options
                uci_cfg = {}
                if "Skill Level" in opts:
                    uci_cfg["Skill Level"] = cfg["skill"]
                if "Contempt" in opts:
                    uci_cfg["Contempt"] = BOT_PERSONALITIES.get(self.personality_name, 0)
                if "UCI_LimitStrength" in opts and "UCI_Elo" in opts:
                    limit_on = int(elo_key) < 2300
                    uci_cfg["UCI_LimitStrength"] = limit_on
                    if limit_on:
                        uci_cfg["UCI_Elo"] = max(1320, min(2850, cfg["uci_elo"]))
                if uci_cfg:
                    try:
                        self.engine.configure(uci_cfg)
                    except Exception:
                        pass

                eff_depth = min(cfg["depth"], self.max_depth) if int(elo_key) < 2300 else max(self.max_depth, cfg["depth"])
                eff_time = min(self.think_time, 0.25) if int(elo_key) <= 1200 else self.think_time
                mpv = cfg["multipv"] if ("MultiPV" in opts and int(elo_key) < 2000) else 1

                info = self.engine.analyse(tmp_board, chess.engine.Limit(time=eff_time, depth=eff_depth), multipv=mpv)
                if isinstance(info, dict):
                    info = [info]
                if info:
                    top = info[0]
                    if "pv" in top and top["pv"]:
                        best_mv = top["pv"][0]
                    if "score" in top:
                        eval_info = score_to_cp_winpct_text(top["score"].white())

                if cfg["blunder"] > 0 and random.random() < cfg["blunder"]:
                    chosen = random.choice(list(tmp_board.legal_moves))
                elif info:
                    cands = [it["pv"][0] for it in info if "pv" in it and it["pv"]]
                    if cands:
                        chosen = random.choices(cands, weights=cfg["weights"][:len(cands)], k=1)[0]

                if chosen is None:
                    chosen = self.engine.play(tmp_board, chess.engine.Limit(time=eff_time, depth=eff_depth)).move

                if "Skill Level" in opts:
                    try:
                        self.engine.configure({"Skill Level": 20})
                    except Exception:
                        pass
                if "UCI_LimitStrength" in opts:
                    try:
                        self.engine.configure({"UCI_LimitStrength": False})
                    except Exception:
                        pass
            except Exception:
                legals = list(tmp_board.legal_moves)
                if legals:
                    chosen = legals[0]

        if chosen is not None:
            b_uci = best_mv.uci() if best_mv else chosen.uci()
            b_san = tmp_board.san(best_mv) if best_mv else tmp_board.san(chosen)
            self.root.after(0, lambda: self._on_ai_done(token, chosen, b_uci, b_san, eval_info))

    def _on_ai_done(self, token, move, best_uci, best_san, eval_info):
        if token != self.ai_token or self.match_ended or self.analysis_mode:
            return
        self.ai_thinking = False
        if eval_info and self.history:
            self.history[-1]["cp"] = eval_info[0]
            self.history[-1]["eval_pct"] = eval_info[1]
            self.history[-1]["eval_text"] = eval_info[2]
        if move in self.board.legal_moves:
            self._commit_move(move, best_uci=best_uci, best_san=best_san)
            if not self.match_ended and self.game_mode in ("bvb", "eve"):
                self.root.after(260, self._trigger_ai_move)
                return
            # Execute queued Multi-Premove if legal
            if not self.match_ended and self.game_mode == "pvb" and self.board.turn == self.player_color and self.premove_queue:
                pf, pt = self.premove_queue.pop(0)
                pm_mv = chess.Move(pf, pt)
                pm_q = chess.Move(pf, pt, promotion=chess.QUEEN)
                if pm_mv in self.board.legal_moves or pm_q in self.board.legal_moves:
                    self.root.after(80, lambda: self._attempt_human_move(pf, pt, auto_queen=True))
                else:
                    self.premove_queue = []
                    self.render_board()

    def _request_async_eval(self, idx, fen_str):
        def _worker():
            with self.engine_lock:
                if self.engine is None:
                    return
                try:
                    tmp = chess.Board(fen_str)
                    mpv = 3 if (self.show_multipv and "MultiPV" in self.engine.options) else 1
                    info = self.engine.analyse(tmp, chess.engine.Limit(time=0.14, depth=9), multipv=mpv)
                    if isinstance(info, dict):
                        info = [info]
                    if not info:
                        return
                    top = info[0]
                    cp, pct, txt = score_to_cp_winpct_text(top["score"].white())
                    b_uci = ""
                    b_san = ""
                    if "pv" in top and top["pv"]:
                        b_uci = top["pv"][0].uci()
                        b_san = tmp.san(top["pv"][0])
                    mpv_parts = []
                    for i_l, item in enumerate(info[:3]):
                        if "pv" in item and item["pv"]:
                            _, _, s_t = score_to_cp_winpct_text(item["score"].white())
                            mpv_parts.append("{0}. {1} ({2})".format(i_l + 1, tmp.san(item["pv"][0]), s_t))
                    mpv_str = " | ".join(mpv_parts)
                    self.root.after(0, lambda: self._apply_eval_result(idx, cp, pct, txt, b_uci, b_san, mpv_str))
                except Exception:
                    pass
        threading.Thread(target=_worker, daemon=True).start()

    def _apply_eval_result(self, idx, cp, pct, txt, b_uci, b_san, mpv_str):
        if 0 <= idx < len(self.history):
            rec = self.history[idx]
            rec["cp"] = cp
            rec["eval_pct"] = pct
            rec["eval_text"] = txt
            if b_uci:
                rec["next_best_uci"] = b_uci
                rec["next_best_san"] = b_san
            if idx > 0:
                prev_cp = int(self.history[idx - 1].get("cp", 0))
                loss = max(0, prev_cp - cp) if rec.get("color") == "w" else max(0, cp - prev_cp)
                rec["cls"] = classify_cp_loss(loss, rec.get("san", ""), rec.get("best_san", ""))
            if self.show_multipv and mpv_str and self.history_idx == idx:
                self.lbl_multipv.config(text="Lines: " + mpv_str)
            if self.history_idx == idx:
                self.render_board()
            else:
                self._render_eval_graph()
            self._update_moves_text()

    def request_hint(self):
        if self.engine is None:
            messagebox.showwarning("Engine Missing", "Stockfish binary not found.")
            return
        rec = self.history[self.history_idx]
        tmp = chess.Board(rec["fen"])
        if tmp.is_game_over():
            self.lbl_status.config(text="Game is already over on this position.")
            return
        self.lbl_status.config(text="Calculating best hint move...")

        def _worker():
            with self.engine_lock:
                if self.engine is None:
                    return
                try:
                    info = self.engine.analyse(tmp, chess.engine.Limit(time=0.25, depth=11))
                    if isinstance(info, list):
                        info = info[0]
                    if "pv" in info and info["pv"]:
                        bm = info["pv"][0]
                        san = tmp.san(bm)
                        _, _, txt = score_to_cp_winpct_text(info["score"].white())
                        self.root.after(0, lambda: self._show_hint(bm, san, txt))
                except Exception:
                    pass
        threading.Thread(target=_worker, daemon=True).start()

    def _show_hint(self, move, san, eval_txt):
        self.hint_arrows = [(move.from_square, move.to_square, "#81b64c")]
        self.render_board()
        self.lbl_status.config(text="Hint: Play {0} ({1}) • Eval {2}".format(san, move.uci(), eval_txt))

    # ------------------------------------------------------------------------
    # CLOCKS, GAME OVER & RATING
    # ------------------------------------------------------------------------
    def _format_clock(self, secs):
        if self.is_infinite_time:
            return "∞"
        s = max(0, int(secs))
        return "{0:02d}:{1:02d}".format(s // 60, s % 60)

    def _update_timers_ui(self):
        wt = self._format_clock(self.white_time)
        bt = self._format_clock(self.black_time)
        if self.orientation == chess.WHITE:
            self.lbl_bot_timer.config(text=wt)
            self.lbl_top_timer.config(text=bt)
        else:
            self.lbl_top_timer.config(text=wt)
            self.lbl_bot_timer.config(text=bt)

    def _start_clock_tick(self):
        if self.timer_job:
            self.root.after_cancel(self.timer_job)
        self.timer_job = self.root.after(1000, self._tick_clock)

    def _tick_clock(self):
        self.timer_job = None
        if self.match_ended or self.analysis_mode or self.is_infinite_time:
            return
        if self.board.turn == chess.WHITE:
            self.white_time -= 1
            if self.white_time == 10:
                self.sound.play("tenseconds")
            if self.white_time <= 0:
                self.white_time = 0
                self._update_timers_ui()
                self._finish_match("b", "Time Out", "{0} won on time.".format(self.black_name))
                return
        else:
            self.black_time -= 1
            if self.black_time == 10:
                self.sound.play("tenseconds")
            if self.black_time <= 0:
                self.black_time = 0
                self._update_timers_ui()
                self._finish_match("w", "Time Out", "{0} won on time.".format(self.white_name))
                return
        self._update_timers_ui()
        self.timer_job = self.root.after(1000, self._tick_clock)

    def _check_game_end(self):
        if self.match_ended:
            return
        if self.board.is_checkmate():
            winner = "b" if self.board.turn == chess.WHITE else "w"
            w_name = self.white_name if winner == "w" else self.black_name
            self._finish_match(winner, "Checkmate!", "{0} won by checkmate.".format(w_name))
        elif self.board.is_stalemate():
            self._finish_match("draw", "Draw", "Stalemate.")
        elif self.board.is_insufficient_material():
            self._finish_match("draw", "Draw", "Insufficient material.")
        elif self.board.can_claim_threefold_repetition():
            self._finish_match("draw", "Draw", "Threefold repetition.")
        elif self.board.can_claim_fifty_moves():
            self._finish_match("draw", "Draw", "Fifty-move rule draw.")

    def _finish_match(self, winner, title, subtitle):
        if self.match_ended:
            return
        self.match_ended = True
        self.game_end_winner = winner
        self.premove_queue = []
        self.ai_token += 1
        if self.timer_job:
            self.root.after_cancel(self.timer_job)
            self.timer_job = None

        elo_msg = ""
        if self.game_mode == "pvb" and not self.analysis_mode:
            bot_elo = int(self.black_elo)
            score = 0.5 if winner == "draw" else (1.0 if ((winner == "w" and self.player_color == chess.WHITE) or (winner == "b" and self.player_color == chess.BLACK)) else 0.0)
            expected = 1.0 / (1.0 + math.pow(10.0, (bot_elo - self.player_rating) / 400.0))
            delta = int(round(32.0 * (score - expected)))
            self.player_rating = max(200, min(3000, self.player_rating + delta))
            self._save_user_profile()
            self._update_player_headers()
            sign = "+" if delta >= 0 else ""
            elo_msg = "\nRating: {0} ELO ({1}{2})".format(self.player_rating, sign, delta)

        self.render_board()
        self._save_match_to_archive(title)
        saved_file = self._write_pgn_file_auto()
        save_note = "\nSaved: saved_pgn_matches\\{0}".format(os.path.basename(saved_file)) if saved_file else ""
        self.lbl_status.config(text="{0} — {1}".format(title, subtitle))
        self.root.after(450, lambda: messagebox.showinfo(title, subtitle + elo_msg + save_note))

    def _update_status_text(self):
        if self.match_ended:
            return
        if self.history_idx < len(self.history) - 1:
            rec = self.history[self.history_idx]
            cls = rec.get("cls")
            c_txt = " ({0})".format(cls["label"]) if cls else ""
            b_txt = " • Best: {0}".format(rec["best_san"]) if rec.get("best_san") else ""
            self.lbl_status.config(text="Move {0}: {1}{2}{3}".format(self.history_idx, rec.get("san", "Start"), c_txt, b_txt))
            return
        chk = " (Check!)" if self.board.is_check() else ""
        if self.analysis_mode:
            turn_txt = "Analysis ({0})".format("White" if self.board.turn == chess.WHITE else "Black")
        elif self.game_mode == "pvb":
            turn_txt = "Your turn" if self.board.turn == self.player_color else "Opponent's turn"
        else:
            turn_txt = "White's turn" if self.board.turn == chess.WHITE else "Black's turn"
        self.lbl_status.config(text=turn_txt + chk)

    # ------------------------------------------------------------------------
    # GAME CONTROLS & MOVIE REPLAY
    # ------------------------------------------------------------------------
    def start_new_game(self, from_setup=False):
        self._stop_timers_and_jobs()
        self.btn_replay.config(text="Play")
        self.coach_state["active"] = False
        self.ai_token += 1
        self.ai_thinking = False

        self.board.reset()
        self.match_ended = False
        self.game_end_winner = None
        self.analysis_mode = False
        self.timer_started = False
        self.selected_sq = None
        self.legal_targets = []
        self.premove_queue = []
        self.hint_arrows = []
        self.annotations = []

        if not from_setup:
            self.game_mode = "pvb"
            self.player_color = chess.WHITE
            self.orientation = chess.WHITE
            self.black_elo = "2500"
            self.black_name = "Stockfish GM (2500)"
            self.white_time = 600
            self.black_time = 600
            self.increment = 0
            self.is_infinite_time = False

        self.history = [{"fen": self.board.fen(), "move": None, "san": "", "eval_pct": 50.0, "eval_text": "0.0", "cp": 0, "cls": None}]
        self.history_idx = 0

        self._update_player_headers()
        self._update_moves_text()
        self._update_opening_bar()
        self.render_board()
        self._update_status_text()
        self.sound.play("start")

        if self.game_mode in ("bvb", "eve") or (self.game_mode == "pvb" and self.board.turn != self.player_color):
            if not self.is_infinite_time:
                self.timer_started = True
                self._start_clock_tick()
            self.root.after(300, self._trigger_ai_move)

    def flip_board(self):
        self.orientation = not self.orientation
        self._update_player_headers()
        self.render_board()

    def takeback_move(self):
        self._stop_timers_and_jobs()
        if len(self.history) <= 1:
            return
        self.ai_token += 1
        self.match_ended = False
        self.game_end_winner = None
        self.premove_queue = []
        steps = 2 if (self.game_mode == "pvb" and self.board.turn == self.player_color and len(self.history) >= 3) else 1
        for _ in range(steps):
            if len(self.history) > 1:
                self.board.pop()
                self.history.pop()
        self.history_idx = len(self.history) - 1
        self.selected_sq = None
        self.legal_targets = []
        self.hint_arrows = []
        self.sound.play("move")
        self.render_board()
        self._update_moves_text()
        self._update_opening_bar()
        self._update_status_text()

    def resign_game(self):
        if self.match_ended:
            return
        if not messagebox.askyesno("Resign", "Are you sure you want to resign this game?"):
            return
        loser_is_white = (self.player_color == chess.WHITE) if self.game_mode == "pvb" else (self.board.turn == chess.WHITE)
        winner = "b" if loser_is_white else "w"
        w_name = self.black_name if loser_is_white else self.white_name
        self.sound.play("gameover")
        self._finish_match(winner, "Resignation", "{0} wins by resignation.".format(w_name))

    def offer_draw(self):
        if self.match_ended:
            return
        if self.game_mode == "pvp":
            self.sound.play("gameover")
            self._finish_match("draw", "Draw Agreed", "Players agreed to a draw.")
            return
        cp = self.history[-1].get("cp", 0) if self.history else 0
        if abs(cp) <= 100 or len(self.history) >= 50:
            self.sound.play("gameover")
            self._finish_match("draw", "Draw Accepted", "Opponent accepted your draw offer.")
        else:
            self.sound.play("notify")
            self.lbl_status.config(text="Opponent declined the draw offer.")

    def go_start(self):
        self.history_idx = 0
        self.selected_sq = None
        self.legal_targets = []
        self.hint_arrows = []
        self.render_board()
        self._update_opening_bar()
        self._update_status_text()

    def go_prev(self):
        if self.history_idx > 0:
            self.history_idx -= 1
            self.selected_sq = None
            self.legal_targets = []
            self.hint_arrows = []
            self.sound.play("move")
            self.render_board()
            self._update_opening_bar()
            self._update_status_text()

    def go_next(self):
        if self.history_idx < len(self.history) - 1:
            self.history_idx += 1
            self.selected_sq = None
            self.legal_targets = []
            self.hint_arrows = []
            self.sound.play("move")
            self.render_board()
            self._update_opening_bar()
            self._update_status_text()

    def go_live(self):
        self.history_idx = len(self.history) - 1
        self.selected_sq = None
        self.legal_targets = []
        self.hint_arrows = []
        self.render_board()
        self._update_opening_bar()
        self._update_status_text()

    def toggle_replay(self):
        if self.replay_job:
            self.root.after_cancel(self.replay_job)
            self.replay_job = None
            self.btn_replay.config(text="Play")
            return
        if len(self.history) <= 1:
            return
        if self.history_idx >= len(self.history) - 1:
            self.history_idx = 0
            self.render_board()
        self.btn_replay.config(text="Stop")
        self._replay_tick()

    def _replay_tick(self):
        self.replay_job = None
        if self.history_idx < len(self.history) - 1:
            self.go_next()
            delay = max(200, int(900 // self.replay_speed))
            self.replay_job = self.root.after(delay, self._replay_tick)
        else:
            self.btn_replay.config(text="Play")

    def cycle_replay_speed(self):
        self.replay_speed = 2 if self.replay_speed == 1 else (4 if self.replay_speed == 2 else 1)
        self.btn_speed.config(text="{0}x".format(self.replay_speed))

    # ------------------------------------------------------------------------
    # FOLDER-LOCAL DATABASE & PGN STORAGE
    # ------------------------------------------------------------------------
    def _build_pgn_string(self):
        game_pgn = chess.pgn.Game()
        game_pgn.headers["Event"] = "Johnny Chess Desktop Match"
        game_pgn.headers["Site"] = "Offline PC"
        game_pgn.headers["Date"] = datetime.now().strftime("%Y.%m.%d")
        game_pgn.headers["White"] = self.white_name
        game_pgn.headers["Black"] = self.black_name
        game_pgn.headers["Opening"] = self.lbl_opening.cget("text")
        game_pgn.headers["Result"] = self.board.result() if self.board.is_game_over() else "*"
        node = game_pgn
        for rec in self.history[1:]:
            if rec.get("move"):
                node = node.add_variation(rec["move"])
        return str(game_pgn)

    def _read_archive_rows(self):
        if os.path.isfile(LOCAL_MATCHES_FILE):
            try:
                with open(LOCAL_MATCHES_FILE, 'r', encoding='utf-8') as f:
                    loaded = json.load(f)
                if isinstance(loaded, list):
                    return loaded
            except Exception:
                pass
        return []

    def _write_archive_rows(self, rows):
        try:
            with open(LOCAL_MATCHES_FILE, 'w', encoding='utf-8') as f:
                json.dump(rows[:100], f, indent=2)
        except Exception:
            pass

    def _save_match_to_archive(self, result_label="Saved Match"):
        if len(self.history) <= 1:
            return
        rows = self._read_archive_rows()
        rows.insert(0, {
            "id": "pc_" + uuid.uuid4().hex[:10],
            "date": datetime.now().strftime("%d %b %Y • %I:%M %p"),
            "white": self.white_name,
            "black": self.black_name,
            "result": result_label,
            "opening": self.lbl_opening.cget("text"),
            "pgn": self._build_pgn_string(),
            "fen": self.board.fen()
        })
        self._write_archive_rows(rows)

    def _write_pgn_file_auto(self):
        if len(self.history) <= 1:
            return None
        os.makedirs(PGN_DIR, exist_ok=True)
        w = _safe_filename_part(self.white_name)
        b = _safe_filename_part(self.black_name)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        fname = "Match_{0}_vs_{1}_{2}.pgn".format(w, b, stamp)
        fpath = os.path.join(PGN_DIR, fname)
        try:
            with open(fpath, 'w', encoding='utf-8') as f:
                f.write(self._build_pgn_string())
            return fpath
        except Exception:
            return None

    def save_pgn_to_app_folder(self):
        if len(self.history) <= 1:
            messagebox.showinfo("Save PGN", "Play at least 1 move before saving PGN.")
            return
        fpath = self._write_pgn_file_auto()
        self._save_match_to_archive("Saved Match")
        if fpath:
            self.sound.play("notify")
            self.lbl_status.config(text="Saved PGN: " + os.path.basename(fpath))
            messagebox.showinfo(
                "Saved Inside Your Folder",
                "Match database aur PGN dono aapke app folder mein save ho gaye!\n\nPGN:\n{0}\n\nDatabase:\n{1}".format(
                    fpath, LOCAL_MATCHES_FILE
                )
            )

    def export_all_matches_pgn(self):
        rows = self._read_archive_rows()
        pgns = [r.get("pgn", "").strip() for r in rows if r.get("pgn", "").strip()]
        if len(self.history) > 1:
            cur = self._build_pgn_string().strip()
            if cur and cur not in pgns:
                pgns.insert(0, cur)
        if not pgns:
            messagebox.showinfo("Export All", "No saved games found yet.")
            return
        os.makedirs(PGN_DIR, exist_ok=True)
        fname = "All_Matches_{0}.pgn".format(datetime.now().strftime("%Y%m%d_%H%M%S"))
        fpath = os.path.join(PGN_DIR, fname)
        try:
            with open(fpath, 'w', encoding='utf-8') as f:
                f.write("\n\n\n".join(pgns))
            messagebox.showinfo("Master PGN Saved", "{0} games saved into:\n{1}".format(len(pgns), fpath))
        except Exception as e:
            messagebox.showerror("Error", str(e))

    # ------------------------------------------------------------------------
    # FULL DEEP KUNDLI REPORT DIALOG (ENGINE SCAN + CLICKABLE BLUNDERS + ARROWS)
    # ------------------------------------------------------------------------
    def open_kundli_report_dialog(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Deep Kundli Game Report & Blunder Scanner")
        dlg.configure(bg="#21201d")
        dlg.geometry("500x540")
        dlg.transient(self.root)

        top_ctrl = tk.Frame(dlg, bg="#181715", padx=8, pady=6)
        top_ctrl.pack(fill=tk.X, padx=10, pady=(10, 4))
        tk.Label(top_ctrl, text="Scan Depth:", fg="#f0c15c", bg="#181715", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)
        depth_var = tk.StringVar(value="10")
        ttk.Combobox(top_ctrl, textvariable=depth_var, values=["8", "10", "12", "14"], state="readonly", width=6).pack(side=tk.LEFT, padx=6)

        prog_lbl = tk.Label(dlg, text="Ready — Click 'Deep Scan' for full Stockfish check", fg="#81b64c", bg="#21201d", font=("Segoe UI", 8, "bold"), anchor="w")
        prog_lbl.pack(fill=tk.X, padx=10)

        rep_graph = tk.Canvas(dlg, height=64, bg="#181715", highlightthickness=1, highlightbackground="#312f2c")
        rep_graph.pack(fill=tk.X, padx=10, pady=4)

        stats_box = tk.Label(dlg, text="", fg="#e0e0e0", bg="#181715", font=("Consolas", 9), justify=tk.LEFT, anchor="w", padx=8, pady=6)
        stats_box.pack(fill=tk.X, padx=10, pady=4)

        tk.Label(dlg, text="Key Mistakes & Blunders (Double-click to view Red/Green Arrows on board):", fg="#f0c15c", bg="#21201d", font=("Segoe UI", 8, "bold"), anchor="w").pack(fill=tk.X, padx=10, pady=(4, 2))
        blunder_lb = tk.Listbox(dlg, bg="#181715", fg="#ffb3b3", font=("Consolas", 9), selectbackground="#2b5278", height=8)
        blunder_lb.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 6))

        mistakes_data = []

        def _refresh_metrics():
            if not dlg.winfo_exists():
                return
            w_cpl = []
            b_cpl = []
            ph = {"wO": [], "bO": [], "wM": [], "bM": [], "wE": [], "bE": []}
            cnts = {
                "w": {"Best": 0, "Good": 0, "Inaccuracy": 0, "Mistake": 0, "Blunder": 0},
                "b": {"Best": 0, "Good": 0, "Inaccuracy": 0, "Mistake": 0, "Blunder": 0}
            }
            del mistakes_data[:]
            blunder_lb.delete(0, tk.END)

            for i in range(1, len(self.history)):
                rec = self.history[i]
                prev_cp = int(self.history[i - 1].get("cp", 0))
                curr_cp = int(rec.get("cp", prev_cp))
                side = rec.get("color", "w" if i % 2 == 1 else "b")
                loss = max(0, prev_cp - curr_cp) if side == "w" else max(0, curr_cp - prev_cp)
                loss = min(800, loss)
                cls = classify_cp_loss(loss, rec.get("san", ""), rec.get("best_san", ""))
                rec["cls"] = cls
                cnts[side][cls["label"]] += 1

                if side == "w":
                    w_cpl.append(loss)
                else:
                    b_cpl.append(loss)

                if i <= 20:
                    ph[side + "O"].append(loss)
                elif i <= 56:
                    ph[side + "M"].append(loss)
                else:
                    ph[side + "E"].append(loss)

                if cls["label"] in ("Blunder", "Mistake", "Inaccuracy"):
                    m_no = "{0}{1}".format((i + 1) // 2, "." if side == "w" else "...")
                    b_san = rec.get("best_san") or "Best Line"
                    mistakes_data.append((i, rec))
                    blunder_lb.insert(tk.END, "{0} {1} ({2}) | Best: {3} | -{4} CPL".format(
                        m_no, rec.get("san", ""), cls["label"], b_san, loss
                    ))

            w_acpl = int(round(sum(w_cpl) / float(len(w_cpl)))) if w_cpl else 0
            b_acpl = int(round(sum(b_cpl) / float(len(b_cpl)))) if b_cpl else 0
            w_acc = round(max(12.0, min(100.0, 103.16 * math.exp(-0.004 * w_acpl))), 1)
            b_acc = round(max(12.0, min(100.0, 103.16 * math.exp(-0.004 * b_acpl))), 1)
            w_est = max(400, min(2950, int(round(2850 - w_acpl * 7.2))))
            b_est = max(400, min(2950, int(round(2850 - b_acpl * 7.2))))

            def _pg(arr):
                return phase_grade(sum(arr) / float(len(arr))) if arr else "--"

            txt = (
                "WHITE: {0}  |  Acc: {1}%  |  ACPL: {2}  |  Est: {3} ELO\n"
                "  Open:{4} Mid:{5} End:{6}  |  ★{7} ✓{8} ?:{9} ?:{10} ??:{11}\n"
                "BLACK: {12}  |  Acc: {13}%  |  ACPL: {14}  |  Est: {15} ELO\n"
                "  Open:{16} Mid:{17} End:{18}  |  ★{19} ✓{20} ?:{21} ?:{22} ??:{23}"
            ).format(
                self.white_name[:16], w_acc, w_acpl, w_est,
                _pg(ph["wO"]), _pg(ph["wM"]), _pg(ph["wE"]),
                cnts["w"]["Best"], cnts["w"]["Good"], cnts["w"]["Inaccuracy"], cnts["w"]["Mistake"], cnts["w"]["Blunder"],
                self.black_name[:16], b_acc, b_acpl, b_est,
                _pg(ph["bO"]), _pg(ph["bM"]), _pg(ph["bE"]),
                cnts["b"]["Best"], cnts["b"]["Good"], cnts["b"]["Inaccuracy"], cnts["b"]["Mistake"], cnts["b"]["Blunder"],
            )
            stats_box.config(text=txt)
            self._render_eval_graph(rep_graph)
            self._render_eval_graph()
            self._update_moves_text()

        def _jump_to_blunder(_ev=None):
            sel = blunder_lb.curselection()
            if not sel:
                return
            ply_idx, rec = mistakes_data[sel[0]]
            self.history_idx = ply_idx
            self.selected_sq = None
            self.legal_targets = []
            self.hint_arrows = []
            mv = rec.get("move")
            if mv:
                self.hint_arrows.append((mv.from_square, mv.to_square, "#ca3431"))
            b_uci = rec.get("best_uci", "")
            if len(b_uci) >= 4:
                try:
                    bmv = chess.Move.from_uci(b_uci[:4])
                    self.hint_arrows.append((bmv.from_square, bmv.to_square, "#81b64c"))
                except Exception:
                    pass
            self.render_board()
            self._update_status_text()
            dlg.destroy()

        blunder_lb.bind("<Double-Button-1>", _jump_to_blunder)

        def _run_deep_scan():
            if self.engine is None or len(self.history) <= 1:
                return
            self.scan_token += 1
            my_scan = self.scan_token
            s_depth = int(depth_var.get())
            total = len(self.history)

            def _worker():
                for idx in range(total):
                    if my_scan != self.scan_token or not dlg.winfo_exists():
                        return
                    rec = self.history[idx]
                    tmp = chess.Board(rec["fen"])
                    if not tmp.is_game_over():
                        with self.engine_lock:
                            if self.engine is None:
                                return
                            try:
                                info = self.engine.analyse(tmp, chess.engine.Limit(time=0.22, depth=s_depth))
                                if isinstance(info, list):
                                    info = info[0]
                                if "score" in info:
                                    cp, pct, txt = score_to_cp_winpct_text(info["score"].white())
                                    rec["cp"] = cp
                                    rec["eval_pct"] = pct
                                    rec["eval_text"] = txt
                                if "pv" in info and info["pv"] and idx + 1 < total:
                                    bm = info["pv"][0]
                                    self.history[idx + 1]["best_uci"] = bm.uci()
                                    self.history[idx + 1]["best_san"] = tmp.san(bm)
                            except Exception:
                                pass
                    self.root.after(0, lambda i=idx: _on_step(i))

            def _on_step(i):
                if not dlg.winfo_exists():
                    return
                if i + 1 >= total:
                    prog_lbl.config(text="Deep Scan Complete (Depth {0})!".format(s_depth))
                else:
                    prog_lbl.config(text="Scanning Move {0}/{1} at Depth {2}...".format(i + 1, total - 1, s_depth))
                _refresh_metrics()

            threading.Thread(target=_worker, daemon=True).start()

        self._make_btn(top_ctrl, "Run Deep Scan", _run_deep_scan, bg="#81b64c", fg="#fff", pady=4).pack(side=tk.RIGHT)

        bot_f = tk.Frame(dlg, bg="#21201d")
        bot_f.pack(fill=tk.X, padx=10, pady=(0, 10))
        self._make_btn(bot_f, "View Selected Mistake on Board", _jump_to_blunder, bg="#2b5278", fg="#fff").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(bot_f, "Save PGN", self.save_pgn_to_app_folder, bg="#282623", fg="#90c2ff").pack(side=tk.LEFT, padx=2)

        self.root.after(60, _refresh_metrics)

    # ------------------------------------------------------------------------
    # NEW GAME SETUP, OPENINGS (+ COACH PRACTICE), ENDGAMES, VAULT & SETTINGS
    # ------------------------------------------------------------------------
    def open_setup_dialog(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("New Game Setup")
        dlg.configure(bg="#21201d")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()

        pad = {"padx": 14, "pady": 4}
        mode_var = tk.StringVar(value=self.game_mode)
        color_var = tk.StringVar(value="w")
        p1_var = tk.StringVar(value=self.white_name if self.game_mode in ("pvb", "pvp") else "Player 1")
        p2_var = tk.StringVar(value="Player 2")
        elo_var = tk.StringVar(value=self.black_elo)
        welo_var = tk.StringVar(value=self.white_elo)
        pers_var = tk.StringVar(value=self.personality_name)
        time_var = tk.StringVar(value="10|0")
        depth_var = tk.IntVar(value=self.max_depth)
        think_var = tk.DoubleVar(value=self.think_time)
        autoflip_var = tk.BooleanVar(value=self.auto_flip_pvp)

        def _row(label_txt, widget):
            f = tk.Frame(dlg, bg="#21201d")
            f.pack(fill=tk.X, **pad)
            tk.Label(f, text=label_txt, fg="#81b64c", bg="#21201d", font=("Segoe UI", 9, "bold"), width=18, anchor="w").pack(side=tk.LEFT)
            widget.pack(in_=f, side=tk.RIGHT, fill=tk.X, expand=True)

        _row("Game Mode:", ttk.Combobox(dlg, textvariable=mode_var, values=["pvb", "pvp", "bvb", "eve"], state="readonly", width=20))
        _row("Player 1 / Your Name:", tk.Entry(dlg, textvariable=p1_var, bg="#161512", fg="#fff", insertbackground="#fff"))
        _row("Player 2 Name (PvP):", tk.Entry(dlg, textvariable=p2_var, bg="#161512", fg="#fff", insertbackground="#fff"))
        _row("Play Side (PvB):", ttk.Combobox(dlg, textvariable=color_var, values=["w", "b", "random"], state="readonly"))
        _row("Opponent Bot ELO:", ttk.Combobox(dlg, textvariable=elo_var, values=list(ELO_CONFIG.keys()), state="readonly"))
        _row("White Bot ELO (BvB):", ttk.Combobox(dlg, textvariable=welo_var, values=list(ELO_CONFIG.keys()), state="readonly"))
        _row("Bot Style:", ttk.Combobox(dlg, textvariable=pers_var, values=list(BOT_PERSONALITIES.keys()), state="readonly"))
        _row("Time Control (m|inc):", ttk.Combobox(dlg, textvariable=time_var, values=["0|0", "1|0", "3|2", "5|3", "10|0", "15|10"], state="readonly"))
        _row("Max Engine Depth:", tk.Scale(dlg, from_=4, to=18, orient=tk.HORIZONTAL, variable=depth_var, bg="#21201d", fg="#fff", highlightthickness=0))
        _row("Think Time (sec):", tk.Scale(dlg, from_=0.1, to=2.5, resolution=0.1, orient=tk.HORIZONTAL, variable=think_var, bg="#21201d", fg="#fff", highlightthickness=0))
        _row("Auto-Flip (PvP):", tk.Checkbutton(dlg, variable=autoflip_var, text="Flip board each turn", bg="#21201d", fg="#fff", selectcolor="#161512"))

        def _start():
            self.game_mode = mode_var.get()
            self.max_depth = int(depth_var.get())
            self.think_time = float(think_var.get())
            self.personality_name = pers_var.get()
            self.auto_flip_pvp = bool(autoflip_var.get())
            p1 = p1_var.get().strip() or "Player 1"
            p2 = p2_var.get().strip() or "Player 2"
            bot_elo = elo_var.get()
            w_elo = welo_var.get()
            bot_name = "{0} ({1})".format(ELO_CONFIG[bot_elo]["name"], bot_elo)

            tval = time_var.get()
            if tval == "0|0":
                self.is_infinite_time = True
                self.white_time = self.black_time = self.increment = 0
            else:
                self.is_infinite_time = False
                m_str, i_str = tval.split("|")
                self.white_time = self.black_time = int(m_str) * 60
                self.increment = int(i_str)

            if self.game_mode == "pvb":
                col = color_var.get()
                if col == "random":
                    col = random.choice(["w", "b"])
                self.player_color = chess.WHITE if col == "w" else chess.BLACK
                self.orientation = self.player_color
                self.black_elo = bot_elo
                if self.player_color == chess.WHITE:
                    self.white_name = p1
                    self.black_name = bot_name
                else:
                    self.white_name = bot_name
                    self.black_name = p1
            elif self.game_mode == "pvp":
                self.player_color = chess.WHITE
                self.orientation = chess.WHITE
                self.white_name = p1
                self.black_name = p2
            elif self.game_mode == "eve":
                self.player_color = chess.WHITE
                self.orientation = chess.WHITE
                self.white_name = "{0} [D{1}]".format(self.engine_name[:12], self.max_depth)
                self.black_name = "{0} [D{1}]".format(self.engine_name[:12], self.max_depth)
            else:
                self.player_color = chess.WHITE
                self.orientation = chess.WHITE
                self.white_elo = w_elo
                self.black_elo = bot_elo
                self.white_name = "{0} ({1})".format(ELO_CONFIG[w_elo]["name"], w_elo)
                self.black_name = bot_name

            self._save_user_profile()
            dlg.destroy()
            self.start_new_game(from_setup=True)

        self._make_btn(dlg, "Start Match", _start, bg="#81b64c", fg="#fff", pady=8).pack(fill=tk.X, padx=14, pady=12)

    def open_openings_dialog(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("World Chess Openings — Demo & AI Coach Practice")
        dlg.configure(bg="#21201d")
        dlg.geometry("500x430")
        dlg.transient(self.root)

        search_var = tk.StringVar()
        side_var = tk.StringVar(value="White")
        top_f = tk.Frame(dlg, bg="#21201d")
        top_f.pack(fill=tk.X, padx=10, pady=(10, 6))
        tk.Label(top_f, text="Search:", fg="#81b64c", bg="#21201d", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=(0, 6))
        tk.Entry(top_f, textvariable=search_var, bg="#161512", fg="#fff", insertbackground="#fff").pack(side=tk.LEFT, fill=tk.X, expand=True)

        lb = tk.Listbox(dlg, bg="#181715", fg="#e0e0e0", font=("Consolas", 9), selectbackground="#81b64c")
        lb.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 8))

        filtered = []

        def _refresh(*_args):
            q = search_var.get().strip().lower()
            lb.delete(0, tk.END)
            del filtered[:]
            for op in self.openings_db:
                label = "[{0}] {1} — {2}".format(op[0], op[1], op[2])
                if not q or q in label.lower():
                    filtered.append(op)
                    lb.insert(tk.END, label)
                    if len(filtered) >= 250:
                        break

        search_var.trace("w", _refresh)
        _refresh()

        side_f = tk.Frame(dlg, bg="#21201d")
        side_f.pack(fill=tk.X, padx=10, pady=(0, 8))
        tk.Label(side_f, text="Coach Practice Side:", fg="#81b64c", bg="#21201d", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)
        ttk.Combobox(side_f, textvariable=side_var, values=["White", "Black"], state="readonly", width=12).pack(side=tk.RIGHT)

        def _watch():
            sel = lb.curselection()
            if not sel:
                return
            op = filtered[sel[0]]
            dlg.destroy()
            self._play_opening_demo(op)

        def _practice():
            sel = lb.curselection()
            if not sel:
                return
            op = filtered[sel[0]]
            uc = chess.WHITE if side_var.get() == "White" else chess.BLACK
            dlg.destroy()
            self._start_coach_practice(op, uc)

        btns = tk.Frame(dlg, bg="#21201d")
        btns.pack(fill=tk.X, padx=10, pady=(0, 10))
        self._make_btn(btns, "▶ Watch Demo", _watch, bg="#4b7399", fg="#fff", pady=8).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=3)
        self._make_btn(btns, "🎯 Coach Practice", _practice, bg="#81b64c", fg="#fff", pady=8).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=3)

    def _play_opening_demo(self, op):
        self._stop_timers_and_jobs()
        self.coach_state["active"] = False
        self.ai_token += 1
        self.match_ended = False
        self.game_end_winner = None
        self.analysis_mode = True
        self.orientation = chess.WHITE
        self.board.reset()
        self.history = [{"fen": self.board.fen(), "move": None, "san": "", "eval_pct": 50.0, "eval_text": "0.0", "cp": 0, "cls": None}]
        self.history_idx = 0
        self.white_name = "Opening Demo"
        self.black_name = op[1][:22]
        self._update_player_headers()
        self.lbl_opening.config(text="{0}: {1}".format(op[0], op[1]))
        self.render_board()
        self.sound.play("start")

        tokens = [t.strip() for t in op[2].split() if t.strip()]

        def _step(idx):
            self.demo_job = None
            if idx >= len(tokens):
                self.lbl_status.config(text="Demo Complete: {0}".format(op[1]))
                return
            try:
                mv = self.board.parse_san(tokens[idx])
                self._commit_move(mv)
                self.hint_arrows = [(mv.from_square, mv.to_square, "#81b64c")]
                self.render_board()
                self.lbl_status.config(text="Demo {0}/{1}: {2}".format(idx + 1, len(tokens), tokens[idx]))
                self.demo_job = self.root.after(750, lambda: _step(idx + 1))
            except Exception:
                self.lbl_status.config(text="Demo stopped.")

        self.demo_job = self.root.after(450, lambda: _step(0))

    def _start_coach_practice(self, op, user_color):
        self._stop_timers_and_jobs()
        self.ai_token += 1
        self.match_ended = False
        self.game_end_winner = None
        self.analysis_mode = True
        self.player_color = user_color
        self.orientation = user_color
        self.board.reset()
        self.history = [{"fen": self.board.fen(), "move": None, "san": "", "eval_pct": 50.0, "eval_text": "0.0", "cp": 0, "cls": None}]
        self.history_idx = 0
        self.coach_state = {
            "active": True,
            "eco": op[0],
            "name": op[1],
            "moves": [t.strip() for t in op[2].split() if t.strip()],
            "idx": 0,
            "user_color": user_color
        }
        if user_color == chess.WHITE:
            self.white_name = "You (Practicing)"
            self.black_name = "AI Opening Coach"
        else:
            self.white_name = "AI Opening Coach"
            self.black_name = "You (Practicing)"
        self._update_player_headers()
        self.lbl_opening.config(text="{0}: {1} (Coach)".format(op[0], op[1]))
        self.render_board()
        self.sound.play("start")
        self._advance_coach_practice()

    def _advance_coach_practice(self):
        if not self.coach_state["active"]:
            return
        idx = self.coach_state["idx"]
        moves = self.coach_state["moves"]
        if idx >= len(moves):
            self.coach_state["active"] = False
            self.lbl_status.config(text="Opening Book Mastered! Free play unlocked.")
            self.request_hint()
            return
        expected_san = moves[idx]
        if self.board.turn != self.coach_state["user_color"]:
            try:
                mv = self.board.parse_san(expected_san)
                self.coach_state["idx"] += 1
                self._commit_move(mv)
                self.root.after(300, self._advance_coach_practice)
            except Exception:
                self.coach_state["active"] = False
        else:
            try:
                mv = self.board.parse_san(expected_san)
                self.hint_arrows = [(mv.from_square, mv.to_square, "#81b64c")]
                self.render_board()
                self.lbl_status.config(text="Coach Hint [{0}/{1}]: Play {2}".format(idx + 1, len(moves), expected_san))
            except Exception:
                self.coach_state["active"] = False

    def open_endgame_dialog(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Endgame Drills")
        dlg.configure(bg="#21201d")
        dlg.geometry("360x260")
        dlg.transient(self.root)

        lb = tk.Listbox(dlg, bg="#181715", fg="#e0e0e0", font=("Segoe UI", 10), selectbackground="#81b64c")
        lb.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        for name, _fen in ENDGAME_DRILLS:
            lb.insert(tk.END, name)
        lb.selection_set(0)

        def _start_drill():
            sel = lb.curselection()
            if not sel:
                return
            name, fen = ENDGAME_DRILLS[sel[0]]
            dlg.destroy()
            self._stop_timers_and_jobs()
            self.coach_state["active"] = False
            self.ai_token += 1
            self.game_mode = "pvb"
            self.player_color = chess.WHITE
            self.orientation = chess.WHITE
            self.black_elo = "2500"
            self.white_name = "You (Endgame Drill)"
            self.black_name = "Endgame GM (2500)"
            self.is_infinite_time = True
            self.match_ended = False
            self.game_end_winner = None
            self.analysis_mode = False
            self.board = chess.Board(fen)
            self.history = [{"fen": self.board.fen(), "move": None, "san": "", "eval_pct": 50.0, "eval_text": "0.0", "cp": 0, "cls": None}]
            self.history_idx = 0
            self._update_player_headers()
            self.lbl_opening.config(text="Endgame Drill: " + name)
            self.render_board()
            self._update_moves_text()
            self.lbl_status.config(text="Endgame Drill Started — Your turn!")
            self.sound.play("start")

        self._make_btn(dlg, "Start Selected Endgame Drill", _start_drill, bg="#81b64c", fg="#fff", pady=8).pack(fill=tk.X, padx=10, pady=(0, 10))

    def open_vault_dialog(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Saved Games Database (Inside App Folder)")
        dlg.configure(bg="#21201d")
        dlg.geometry("500x390")
        dlg.transient(self.root)

        rows = self._read_archive_rows()

        tk.Label(dlg, text="Folder: " + APP_DIR, fg="#888", bg="#21201d", font=("Segoe UI", 8), anchor="w").pack(fill=tk.X, padx=10, pady=(8, 2))
        lb = tk.Listbox(dlg, bg="#181715", fg="#e0e0e0", font=("Segoe UI", 9), selectbackground="#81b64c")
        lb.pack(fill=tk.BOTH, expand=True, padx=10, pady=(4, 8))
        for m in rows:
            lb.insert(tk.END, "{0} vs {1}  [{2}] — {3}".format(
                m.get("white", "White"), m.get("black", "Black"), m.get("result", ""), m.get("date", "")
            ))

        btn_row1 = tk.Frame(dlg, bg="#21201d")
        btn_row1.pack(fill=tk.X, padx=10, pady=(0, 6))
        btn_row2 = tk.Frame(dlg, bg="#21201d")
        btn_row2.pack(fill=tk.X, padx=10, pady=(0, 10))

        def _save_now():
            self._save_match_to_archive("Saved Match")
            self._write_pgn_file_auto()
            dlg.destroy()
            self.open_vault_dialog()

        def _load_sel():
            sel = lb.curselection()
            if not sel:
                return
            m = rows[sel[0]]
            pgn_str = m.get("pgn", "")
            self._stop_timers_and_jobs()
            self.coach_state["active"] = False
            self.ai_token += 1
            self.match_ended = True
            self.game_end_winner = None
            self.analysis_mode = True
            self.board.reset()
            self.history = [{"fen": self.board.fen(), "move": None, "san": "", "eval_pct": 50.0, "eval_text": "0.0", "cp": 0, "cls": None}]
            if pgn_str:
                g = chess.pgn.read_game(io.StringIO(pgn_str))
                if g:
                    for mv in g.mainline_moves():
                        col = "w" if self.board.turn == chess.WHITE else "b"
                        san = self.board.san(mv)
                        self.board.push(mv)
                        self.history.append({"fen": self.board.fen(), "move": mv, "san": san, "color": col, "eval_pct": 50.0, "eval_text": "0.0", "cp": 0, "cls": None})
            self.white_name = m.get("white", "White")
            self.black_name = m.get("black", "Black")
            self.history_idx = 0
            self._update_player_headers()
            self._update_moves_text()
            self._update_opening_bar()
            self.render_board()
            self.lbl_status.config(text="Replay Loaded — Click 'Play' or '>' to step through moves")
            dlg.destroy()

        def _delete_sel():
            sel = lb.curselection()
            if not sel:
                return
            if not messagebox.askyesno("Delete", "Delete selected saved match?"):
                return
            del rows[sel[0]]
            self._write_archive_rows(rows)
            dlg.destroy()
            self.open_vault_dialog()

        def _open_pgn_folder():
            os.makedirs(PGN_DIR, exist_ok=True)
            if os.name == 'nt':
                try:
                    os.startfile(PGN_DIR)
                except Exception:
                    pass

        self._make_btn(btn_row1, "Save Current Game", _save_now, bg="#4b7399", fg="#fff").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(btn_row1, "Load / Replay", _load_sel, bg="#81b64c", fg="#fff").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(btn_row1, "Delete", _delete_sel, bg="#4a2020", fg="#ff9999").pack(side=tk.LEFT, padx=2)
        self._make_btn(btn_row2, "Export All to 1 PGN", self.export_all_matches_pgn, bg="#3a3220", fg="#f0c15c").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(btn_row2, "Open PGN Folder", _open_pgn_folder, bg="#282623", fg="#90c2ff").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

    def open_settings_dialog(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Custom Themes, Engine & App Settings")
        dlg.configure(bg="#21201d")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()

        theme_var = tk.StringVar(value=self.theme_name)
        sound_var = tk.BooleanVar(value=self.sound.enabled)
        premove_var = tk.BooleanVar(value=self.premove_enabled)
        badges_var = tk.BooleanVar(value=self.show_live_badges)
        mpv_var = tk.BooleanVar(value=self.show_multipv)
        hash_var = tk.StringVar(value=str(self.hw_hash))
        threads_var = tk.StringVar(value=str(self.hw_threads))
        nnue_var = tk.BooleanVar(value=self.hw_nnue)
        elo_var = tk.StringVar(value=str(self.player_rating))

        def _row(txt, widget):
            f = tk.Frame(dlg, bg="#21201d")
            f.pack(fill=tk.X, padx=14, pady=4)
            tk.Label(f, text=txt, fg="#81b64c", bg="#21201d", font=("Segoe UI", 9, "bold"), width=20, anchor="w").pack(side=tk.LEFT)
            widget.pack(in_=f, side=tk.RIGHT, fill=tk.X, expand=True)

        theme_cb = ttk.Combobox(dlg, textvariable=theme_var, values=list(BOARD_THEMES.keys()), state="readonly", width=20)
        _row("Board Theme (All 14):", theme_cb)

        # Live preview when user switches custom theme!
        def _preview_theme(_ev=None):
            self.theme_name = theme_var.get()
            self.render_board()
        theme_cb.bind("<<ComboboxSelected>>", _preview_theme)

        _row("Hash RAM (1GB Safe):", ttk.Combobox(dlg, textvariable=hash_var, values=["16", "32", "64", "128", "256"], state="readonly"))
        _row("CPU Threads:", ttk.Combobox(dlg, textvariable=threads_var, values=["1", "2", "4"], state="readonly"))
        _row("Use NNUE (OFF on P4):", tk.Checkbutton(dlg, variable=nnue_var, text="Enabled", bg="#21201d", fg="#fff", selectcolor="#161512"))
        _row("Your Rating (ELO):", tk.Entry(dlg, textvariable=elo_var, bg="#161512", fg="#fff", insertbackground="#fff"))
        _row("Game Sounds:", tk.Checkbutton(dlg, variable=sound_var, text="Enabled", bg="#21201d", fg="#fff", selectcolor="#161512"))
        _row("Multi-Premove:", tk.Checkbutton(dlg, variable=premove_var, text="Enabled", bg="#21201d", fg="#fff", selectcolor="#161512"))
        _row("Live Move Badges (★/??):", tk.Checkbutton(dlg, variable=badges_var, text="Enabled", bg="#21201d", fg="#fff", selectcolor="#161512"))
        _row("Top-3 Engine Lines:", tk.Checkbutton(dlg, variable=mpv_var, text="Show Multi-PV", bg="#21201d", fg="#fff", selectcolor="#161512"))

        def _save():
            self.theme_name = theme_var.get()
            self.sound.enabled = bool(sound_var.get())
            self.premove_enabled = bool(premove_var.get())
            self.show_live_badges = bool(badges_var.get())
            new_mpv = bool(mpv_var.get())
            if new_mpv != self.show_multipv:
                self.show_multipv = new_mpv
                if self.show_multipv:
                    self.lbl_multipv.pack(fill=tk.X, pady=(0, 4), before=self.lbl_status)
                else:
                    self.lbl_multipv.pack_forget()
            self.hw_hash = int(hash_var.get())
            self.hw_threads = int(threads_var.get())
            self.hw_nnue = bool(nnue_var.get())
            try:
                self.player_rating = max(200, min(3000, int(elo_var.get())))
            except Exception:
                pass
            self._apply_engine_hw()
            self._save_user_profile()
            self.lbl_hw_badge.config(text="{0} • {1}C/{2}MB".format(self.engine_name[:14], self.hw_threads, self.hw_hash))
            self._update_player_headers()
            self.render_board()
            dlg.destroy()

        self._make_btn(dlg, "Save & Apply", _save, bg="#81b64c", fg="#fff", pady=8).pack(fill=tk.X, padx=14, pady=12)


if __name__ == '__main__':
    root = tk.Tk()
    app = JohnnyChessApp(root)
    root.mainloop()
