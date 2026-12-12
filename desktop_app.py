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
import threading
import subprocess
from datetime import datetime

import tkinter as tk
from tkinter import ttk, messagebox, filedialog

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

import chess
import chess.engine
import chess.pgn

# ============================================================================
# JOHNNY CHESS — PURE NATIVE WINDOWS 32-BIT DESKTOP APPLICATION (v2)
# - Zero Browser (No Chrome / No Firefox)
# - Zero Command Prompt / Black Console Window (--windowed)
# - 100% Self-Contained Data inside App Folder:
#     * saved_matches_local.json  (Local Match Database)
#     * saved_pgn_matches/        (All Saved .pgn Files)
#     * player_profile.json       (Rating, Name, Theme, Sound)
#     * engine_hw_config.json     (1GB RAM Safe Engine Settings)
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
    os.path.join(BUNDLE_DIR, 'sounds')
):
    if os.path.isdir(_cand_snd):
        SOUND_DIR = _cand_snd
        break

os.makedirs(PGN_DIR, exist_ok=True)

BOARD_THEMES = {
    "Classic Green": ("#eeeed2", "#769656"),
    "Classic Wood":  ("#f0d9b5", "#b58863"),
    "Icy Blue":      ("#dee3e6", "#4b7399"),
    "Dark Slate":    ("#a0a0a0", "#4c4c4c"),
    "Royal Purple":  ("#e5d8f0", "#7b52ab"),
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

FALLBACK_OPENINGS = [
    ["A00", "Uncommon Opening", "g4"],
    ["A04", "Reti Opening", "Nf3"],
    ["A10", "English Opening", "c4"],
    ["A40", "Queen's Pawn Game", "d4"],
    ["A40", "Horwitz Defense", "d4 e6"],
    ["B00", "King's Pawn Game", "e4"],
    ["B01", "Scandinavian Defense", "e4 d5"],
    ["B10", "Caro-Kann Defense", "e4 c6"],
    ["B20", "Sicilian Defense", "e4 c5"],
    ["C00", "French Defense", "e4 e6"],
    ["C20", "King's Pawn: Open Game", "e4 e5"],
    ["C40", "King's Knight Opening", "e4 e5 Nf3"],
    ["C41", "Philidor Defense", "e4 e5 Nf3 d6"],
    ["C42", "Petrov's Defense", "e4 e5 Nf3 Nf6"],
    ["C50", "Italian Game", "e4 e5 Nf3 Nc6 Bc4"],
    ["C60", "Ruy Lopez", "e4 e5 Nf3 Nc6 Bb5"],
    ["D00", "Queen's Pawn: Closed", "d4 d5"],
    ["D06", "Queen's Gambit", "d4 d5 c4"],
]


# ============================================================================
# NATIVE WINDOWS MP3 SOUND PLAYER (ZERO EXTERNAL DEPENDENCIES)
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
# ENGINE DISCOVERY & EVAL HELPER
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


def find_stockfish_binary():
    for folder in (ENGINES_DIR, BUNDLED_ENGINES_DIR):
        found = _scan_engine_folder(folder)
        if found:
            return found
    for exact in ("stockfish.exe", "stockfish"):
        p = os.path.join(APP_DIR, exact)
        if os.path.isfile(p):
            return p
    sys_sf = shutil.which("stockfish")
    return sys_sf or ""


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


def _safe_filename_part(text):
    clean = "".join(ch if ch.isalnum() else "_" for ch in str(text or "Player"))
    return clean.strip("_")[:20] or "Player"


# ============================================================================
# MAIN NATIVE DESKTOP CHESS APPLICATION
# ============================================================================
class JohnnyChessApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Johnny Chess — Pure Desktop App (Offline)")
        self.root.configure(bg="#161512")

        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        usable_h = max(540, sh - 85)
        usable_w = max(800, min(1040, sw - 40))

        self.sq_size = max(46, min(68, (usable_h - 135) // 8))
        self.board_px = self.sq_size * 8

        win_w = min(usable_w, self.board_px + 375)
        win_h = min(usable_h, self.board_px + 125)
        pos_x = max(0, (sw - win_w) // 2)
        pos_y = max(0, (sh - 50 - win_h) // 2)
        self.root.geometry("{0}x{1}+{2}+{3}".format(win_w, win_h, pos_x, pos_y))
        self.root.minsize(self.board_px + 325, self.board_px + 100)

        # Core Game State
        self.board = chess.Board()
        self.game_mode = "pvb"       # pvb | pvp | bvb
        self.player_color = chess.WHITE
        self.orientation = chess.WHITE
        self.white_name = "Player"
        self.black_name = "Stockfish GM (2500)"
        self.white_elo = "1500"
        self.black_elo = "2500"
        self.think_time = 0.5
        self.max_depth = 12
        self.auto_flip_pvp = False

        # Clocks
        self.is_infinite_time = False
        self.white_time = 600
        self.black_time = 600
        self.increment = 0
        self.timer_started = False
        self.timer_job = None

        # Match & Interaction State
        self.match_ended = False
        self.analysis_mode = False
        self.selected_sq = None
        self.legal_targets = []
        self.hint_arrow = None
        self.drag_from_sq = None
        self.drag_item_id = None
        self.drag_start_xy = (0, 0)
        self.is_dragging = False
        self.ai_thinking = False
        self.ai_token = 0
        self.demo_job = None

        # History records
        self.history = []
        self.history_idx = 0

        # Settings & Profile
        self.theme_name = "Classic Green"
        self.hw_hash = 32
        self.hw_threads = 1
        self.hw_nnue = False
        self.player_rating = 1200
        self.sound = NativeSoundPlayer(SOUND_DIR)

        self.piece_images = {}
        self.openings_db = list(FALLBACK_OPENINGS)

        self.engine = None
        self.engine_path = ""
        self.engine_name = "Stockfish"
        self.engine_lock = threading.Lock()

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
    # CONFIG, PROFILE, OPENINGS & ASSETS
    # ------------------------------------------------------------------------
    def _load_user_profile(self):
        if os.path.isfile(USER_PROFILE_FILE):
            try:
                with open(USER_PROFILE_FILE, 'r', encoding='utf-8') as f:
                    d = json.load(f)
                self.player_rating = int(d.get("elo", 1200))
                self.white_name = d.get("username", "Player") or "Player"
                self.theme_name = d.get("theme", "Classic Green")
                self.sound.enabled = bool(d.get("sound", True))
            except Exception:
                pass

    def _save_user_profile(self):
        try:
            with open(USER_PROFILE_FILE, 'w', encoding='utf-8') as f:
                json.dump({
                    "elo": self.player_rating,
                    "username": self.white_name,
                    "theme": self.theme_name,
                    "sound": self.sound.enabled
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
        if self.timer_job:
            try:
                self.root.after_cancel(self.timer_job)
            except Exception:
                pass
        if self.demo_job:
            try:
                self.root.after_cancel(self.demo_job)
            except Exception:
                pass
        self._shutdown_engine()
        self.root.destroy()

    # ------------------------------------------------------------------------
    # NATIVE SIDE-BY-SIDE DESKTOP UI (ZERO BROWSER, ZERO CMD, ZERO CUTOFF)
    # ------------------------------------------------------------------------
    def _build_ui(self):
        root_frame = tk.Frame(self.root, bg="#161512")
        root_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        # LEFT COLUMN: Top Player + Eval Bar + Chessboard + Bottom Player
        left_col = tk.Frame(root_frame, bg="#161512")
        left_col.pack(side=tk.LEFT, fill=tk.Y)

        self.top_bar = tk.Frame(left_col, bg="#21201d", bd=1, relief=tk.SOLID)
        self.top_bar.pack(fill=tk.X, pady=(0, 5))
        top_left = tk.Frame(self.top_bar, bg="#21201d")
        top_left.pack(side=tk.LEFT, padx=8, pady=4)
        self.lbl_top_name = tk.Label(top_left, text="Black: Stockfish GM (2500)", fg="#f0f0f0", bg="#21201d", font=("Segoe UI", 10, "bold"), anchor="w")
        self.lbl_top_name.pack(anchor="w")
        self.lbl_top_cap = tk.Label(top_left, text="", fg="#b0b0b0", bg="#21201d", font=("Segoe UI", 9), anchor="w")
        self.lbl_top_cap.pack(anchor="w")
        self.lbl_top_timer = tk.Label(self.top_bar, text="10:00", fg="#ffffff", bg="#141311", font=("Consolas", 12, "bold"), padx=10, pady=4)
        self.lbl_top_timer.pack(side=tk.RIGHT, padx=8, pady=5)

        board_row = tk.Frame(left_col, bg="#161512")
        board_row.pack()

        self.eval_canvas = tk.Canvas(board_row, width=22, height=self.board_px, bg="#262421", highlightthickness=1, highlightbackground="#363431")
        self.eval_canvas.pack(side=tk.LEFT, padx=(0, 6))

        self.board_canvas = tk.Canvas(board_row, width=self.board_px, height=self.board_px, bg="#262421", highlightthickness=2, highlightbackground="#312f2c")
        self.board_canvas.pack(side=tk.LEFT)
        self.board_canvas.bind("<ButtonPress-1>", self._on_board_press)
        self.board_canvas.bind("<B1-Motion>", self._on_board_drag)
        self.board_canvas.bind("<ButtonRelease-1>", self._on_board_release)

        self.bot_bar = tk.Frame(left_col, bg="#21201d", bd=1, relief=tk.SOLID)
        self.bot_bar.pack(fill=tk.X, pady=(5, 0))
        bot_left = tk.Frame(self.bot_bar, bg="#21201d")
        bot_left.pack(side=tk.LEFT, padx=8, pady=4)
        bot_name_row = tk.Frame(bot_left, bg="#21201d")
        bot_name_row.pack(anchor="w")
        self.lbl_bot_name = tk.Label(bot_name_row, text="White: Player", fg="#ffffff", bg="#21201d", font=("Segoe UI", 10, "bold"))
        self.lbl_bot_name.pack(side=tk.LEFT)
        self.lbl_elo_pill = tk.Label(bot_name_row, text="{0} ELO".format(self.player_rating), fg="#f0c15c", bg="#312f2c", font=("Segoe UI", 8, "bold"), padx=5, pady=1)
        self.lbl_elo_pill.pack(side=tk.LEFT, padx=(6, 0))
        self.lbl_bot_cap = tk.Label(bot_left, text="", fg="#b0b0b0", bg="#21201d", font=("Segoe UI", 9), anchor="w")
        self.lbl_bot_cap.pack(anchor="w")
        self.lbl_bot_timer = tk.Label(self.bot_bar, text="10:00", fg="#ffffff", bg="#141311", font=("Consolas", 12, "bold"), padx=10, pady=4)
        self.lbl_bot_timer.pack(side=tk.RIGHT, padx=8, pady=5)

        # RIGHT COLUMN: Header, Opening, Moves, Graph, Status & ALL Controls
        right_col = tk.Frame(root_frame, bg="#161512")
        right_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(12, 0))

        hdr = tk.Frame(right_col, bg="#161512")
        hdr.pack(fill=tk.X, pady=(0, 4))
        tk.Label(hdr, text="JOHNNY CHESS", fg="#81b64c", bg="#161512", font=("Segoe UI", 13, "bold")).pack(side=tk.LEFT)
        self.lbl_hw_badge = tk.Label(
            hdr,
            text="{0} • {1}C/{2}MB".format(self.engine_name[:14], self.hw_threads, self.hw_hash),
            fg="#f0c15c", bg="#24221f", font=("Segoe UI", 8, "bold"), padx=6, pady=2
        )
        self.lbl_hw_badge.pack(side=tk.RIGHT)

        self.lbl_opening = tk.Label(right_col, text="A00: Starting Position", fg="#81b64c", bg="#21201d", font=("Segoe UI", 9, "bold"), anchor="w", padx=8, pady=5)
        self.lbl_opening.pack(fill=tk.X, pady=(0, 5))

        self.lbl_status = tk.Label(right_col, text="Ready to play — Your turn", fg="#f0f0f0", bg="#1c1b18", font=("Segoe UI", 9, "bold"), anchor="center", padx=6, pady=5)
        self.lbl_status.pack(fill=tk.X, pady=(0, 5))

        moves_frame = tk.Frame(right_col, bg="#1c1b18", bd=1, relief=tk.SOLID)
        moves_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 5))
        tk.Label(moves_frame, text="Move History", fg="#888", bg="#1c1b18", font=("Segoe UI", 8, "bold"), anchor="w", padx=6, pady=2).pack(fill=tk.X)
        scroll_y = tk.Scrollbar(moves_frame, orient=tk.VERTICAL)
        self.moves_text = tk.Text(
            moves_frame, height=7, bg="#181715", fg="#e0e0e0", font=("Consolas", 9),
            bd=0, padx=6, pady=4, state=tk.DISABLED, wrap=tk.WORD, yscrollcommand=scroll_y.set
        )
        scroll_y.config(command=self.moves_text.yview)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.moves_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.graph_canvas = tk.Canvas(right_col, height=54, bg="#181715", highlightthickness=1, highlightbackground="#312f2c")
        self.graph_canvas.pack(fill=tk.X, pady=(0, 6))
        self.graph_canvas.bind("<Button-1>", self._on_graph_click)

        # Navigation Row
        nav_row = tk.Frame(right_col, bg="#161512")
        nav_row.pack(fill=tk.X, pady=(0, 5))
        for txt, cmd in (
            ("|<", self.go_start),
            ("<", self.go_prev),
            (">", self.go_next),
            (">|", self.go_live),
            ("Flip", self.flip_board),
        ):
            self._make_btn(nav_row, txt, cmd, bg="#282623", fg="#e4e4e4").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

        # Match Controls Row
        ctrl_row = tk.Frame(right_col, bg="#161512")
        ctrl_row.pack(fill=tk.X, pady=(0, 5))
        self._make_btn(ctrl_row, "Hint", self.request_hint, bg="#38311e", fg="#f0c15c").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(ctrl_row, "Undo", self.takeback_move, bg="#282623", fg="#e4e4e4").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(ctrl_row, "Draw", self.offer_draw, bg="#282623", fg="#e4e4e4").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(ctrl_row, "Resign", self.resign_game, bg="#4a2020", fg="#ff9999").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

        # Main Menu Row 1
        main_row1 = tk.Frame(right_col, bg="#161512")
        main_row1.pack(fill=tk.X, pady=(0, 5))
        self._make_btn(main_row1, "New Game", self.open_setup_dialog, bg="#81b64c", fg="#ffffff").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(main_row1, "Game Report", self.open_report_dialog, bg="#2b5278", fg="#ffffff").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(main_row1, "Openings", self.open_openings_dialog, bg="#3a3220", fg="#f0c15c").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

        # Main Menu Row 2 (All Folder-Based Storage Controls)
        main_row2 = tk.Frame(right_col, bg="#161512")
        main_row2.pack(fill=tk.X)
        self._make_btn(main_row2, "Saved Games", self.open_vault_dialog, bg="#282623", fg="#e4e4e4").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(main_row2, "Save PGN", self.save_pgn_to_app_folder, bg="#252c36", fg="#90c2ff").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        self._make_btn(main_row2, "Settings", self.open_settings_dialog, bg="#282623", fg="#f0c15c").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

    def _make_btn(self, parent, text, cmd, bg="#282623", fg="#ffffff"):
        return tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg,
            activebackground="#3b3935", activeforeground="#ffffff",
            font=("Segoe UI", 9, "bold"), bd=0, padx=6, pady=7, cursor="hand2"
        )

    # ------------------------------------------------------------------------
    # BOARD RENDERING, COORDINATES, EVAL BAR & GRAPH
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
        col = int(x // self.sq_size)
        row = int(y // self.sq_size)
        return self._rc_to_sq(row, col)

    def render_board(self):
        c = self.board_canvas
        c.delete("all")
        light_col, dark_col = BOARD_THEMES.get(self.theme_name, ("#eeeed2", "#769656"))

        rec = self.history[self.history_idx] if self.history else None
        disp_board = chess.Board(rec["fen"]) if rec else self.board
        last_move = rec["move"] if (rec and rec.get("move")) else None

        in_check_sq = disp_board.king(disp_board.turn) if disp_board.is_check() else None

        for row in range(8):
            for col in range(8):
                sq = self._rc_to_sq(row, col)
                x0 = col * self.sq_size
                y0 = row * self.sq_size
                x1 = x0 + self.sq_size
                y1 = y0 + self.sq_size

                is_light = ((chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1)
                fill = light_col if is_light else dark_col

                if last_move and (sq == last_move.from_square or sq == last_move.to_square):
                    fill = "#f6f682" if is_light else "#baca44"
                if self.selected_sq == sq:
                    fill = "#f5f660"
                if in_check_sq == sq:
                    fill = "#e63946"

                c.create_rectangle(x0, y0, x1, y1, fill=fill, outline="")

                coord_col = dark_col if is_light else light_col
                if col == 0:
                    c.create_text(x0 + 4, y0 + 3, text=str(chess.square_rank(sq) + 1), anchor="nw", fill=coord_col, font=("Segoe UI", 8, "bold"))
                if row == 7:
                    c.create_text(x1 - 4, y1 - 2, text=chess.FILE_NAMES[chess.square_file(sq)], anchor="se", fill=coord_col, font=("Segoe UI", 8, "bold"))

                piece = disp_board.piece_at(sq)
                if piece and not (self.is_dragging and self.drag_from_sq == sq):
                    pcode = ('w' if piece.color == chess.WHITE else 'b') + piece.symbol().upper()
                    cx = x0 + self.sq_size // 2
                    cy = y0 + self.sq_size // 2
                    if pcode in self.piece_images:
                        c.create_image(cx, cy, image=self.piece_images[pcode])
                    else:
                        txt_col = "#ffffff" if piece.color == chess.WHITE else "#111111"
                        c.create_text(cx, cy, text=UNICODE_PIECES.get(pcode, "?"), fill=txt_col, font=("Segoe UI Symbol", int(self.sq_size * 0.58)))

                if self.history_idx == len(self.history) - 1 and sq in self.legal_targets:
                    cx = x0 + self.sq_size // 2
                    cy = y0 + self.sq_size // 2
                    if piece is not None:
                        r_out = int(self.sq_size * 0.44)
                        c.create_oval(cx - r_out, cy - r_out, cx + r_out, cy + r_out, outline="#222222", width=4)
                    else:
                        r_dot = max(6, int(self.sq_size * 0.16))
                        c.create_oval(cx - r_dot, cy - r_dot, cx + r_dot, cy + r_dot, fill="#333333", outline="")

        if self.hint_arrow:
            f_sq, t_sq, a_col = self.hint_arrow
            r1, c1 = self._sq_to_rc(f_sq)
            r2, c2 = self._sq_to_rc(t_sq)
            x1 = c1 * self.sq_size + self.sq_size // 2
            y1 = r1 * self.sq_size + self.sq_size // 2
            x2 = c2 * self.sq_size + self.sq_size // 2
            y2 = r2 * self.sq_size + self.sq_size // 2
            c.create_line(x1, y1, x2, y2, fill=a_col, width=6, arrow=tk.LAST, arrowshape=(14, 18, 7), capstyle=tk.ROUND)

        self._render_eval_bar()
        self._render_material(disp_board)
        self._render_eval_graph()

    def _render_eval_bar(self):
        ec = self.eval_canvas
        ec.delete("all")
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

    def _render_eval_graph(self):
        gc = self.graph_canvas
        gc.delete("all")
        w = gc.winfo_width() or 320
        h = gc.winfo_height() or 54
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

        gc.create_line(0, mid_y, w, mid_y, fill="#ff3b30", dash=(4, 3), width=1)
        gc.create_text(12, mid_y - 6, text="0.0", fill="#ff3b30", font=("Consolas", 7, "bold"))

    def _on_graph_click(self, event):
        n = len(self.history)
        if n <= 1:
            return
        w = self.graph_canvas.winfo_width() or 320
        ratio = max(0.0, min(1.0, float(event.x) / w))
        self.history_idx = max(0, min(n - 1, int(round(ratio * (n - 1)))))
        self.selected_sq = None
        self.legal_targets = []
        self.hint_arrow = None
        self.render_board()
        self._update_opening_bar()
        self._update_status_text()

    def _update_moves_text(self):
        self.moves_text.config(state=tk.NORMAL)
        self.moves_text.delete("1.0", tk.END)
        parts = []
        for i in range(1, len(self.history)):
            san = self.history[i].get("san", "")
            if i % 2 == 1:
                parts.append("{0}. {1}".format((i + 1) // 2, san))
            else:
                parts.append(san + "  ")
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
        played = []
        for i in range(1, self.history_idx + 1):
            s = self.history[i].get("san", "")
            if s:
                played.append(s.replace("+", "").replace("#", ""))
        if not played:
            self.lbl_opening.config(text="A00: Starting Position")
            return
        best = None
        best_len = 0
        for op in self.openings_db:
            toks = [t.replace("+", "").replace("#", "") for t in op[2].split() if t]
            if len(toks) <= len(played) and toks == played[:len(toks)]:
                if len(toks) > best_len:
                    best = op
                    best_len = len(toks)
        if best:
            self.lbl_opening.config(text="{0}: {1}".format(best[0], best[1]))

    # ------------------------------------------------------------------------
    # MOUSE CLICK & DRAG-AND-DROP INTERACTION
    # ------------------------------------------------------------------------
    def _can_human_move(self):
        if self.match_ended and not self.analysis_mode:
            return False
        if self.history_idx < len(self.history) - 1:
            self.lbl_status.config(text="Viewing past move — Click '>|' to return to live game")
            return False
        if self.game_mode == "bvb" and not self.analysis_mode:
            return False
        if self.game_mode == "pvb" and not self.analysis_mode and self.board.turn != self.player_color:
            return False
        return True

    def _on_board_press(self, event):
        if not self._can_human_move():
            return
        sq = self._xy_to_sq(event.x, event.y)
        if sq is None:
            return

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

    def _on_board_drag(self, event):
        if self.drag_from_sq is None:
            return
        dx = event.x - self.drag_start_xy[0]
        dy = event.y - self.drag_start_xy[1]
        if not self.is_dragging and (dx * dx + dy * dy) > 36:
            self.is_dragging = True
            self.render_board()
            piece = self.board.piece_at(self.drag_from_sq)
            if piece:
                pcode = ('w' if piece.color == chess.WHITE else 'b') + piece.symbol().upper()
                if pcode in self.piece_images:
                    self.drag_item_id = self.board_canvas.create_image(event.x, event.y, image=self.piece_images[pcode])
                else:
                    self.drag_item_id = self.board_canvas.create_text(event.x, event.y, text=UNICODE_PIECES.get(pcode, "?"), font=("Segoe UI Symbol", int(self.sq_size * 0.6)))
        elif self.is_dragging and self.drag_item_id is not None:
            self.board_canvas.coords(self.drag_item_id, event.x, event.y)

    def _on_board_release(self, event):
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

    def _attempt_human_move(self, from_sq, to_sq):
        piece = self.board.piece_at(from_sq)
        promo = None
        if piece and piece.piece_type == chess.PAWN:
            to_rank = chess.square_rank(to_sq)
            if (piece.color == chess.WHITE and to_rank == 7) or (piece.color == chess.BLACK and to_rank == 0):
                promo = self._ask_promotion_piece()

        move = chess.Move(from_sq, to_sq, promotion=promo)
        if move not in self.board.legal_moves:
            self.sound.play("illegal")
            self.selected_sq = None
            self.legal_targets = []
            self.render_board()
            return

        self._commit_move(move)

        if self.game_mode == "pvp" and self.auto_flip_pvp and not self.match_ended:
            self.root.after(180, self.flip_board)
        elif not self.match_ended and not self.analysis_mode:
            if self.game_mode == "bvb" or (self.game_mode == "pvb" and self.board.turn != self.player_color):
                self.root.after(150, self._trigger_ai_move)

    def _commit_move(self, move, best_uci="", best_san=""):
        san = self.board.san(move)
        is_cap = self.board.is_capture(move)
        is_castle = self.board.is_castling(move)
        mover_color = self.board.turn

        self.board.push(move)
        self.selected_sq = None
        self.legal_targets = []
        self.hint_arrow = None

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
            "eval_pct": prev_rec.get("eval_pct", 50.0),
            "eval_text": prev_rec.get("eval_text", "0.0"),
            "cp": prev_rec.get("cp", 0),
            "best_uci": best_uci,
            "best_san": best_san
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
    # STOCKFISH AI MOVE, ASYNC EVAL & HINT
    # ------------------------------------------------------------------------
    def _trigger_ai_move(self):
        if self.match_ended or self.analysis_mode or self.board.is_game_over():
            return
        if self.engine is None:
            self.lbl_status.config(text="Stockfish engine missing! Check engines/ folder.")
            return
        if self.game_mode == "pvb" and self.board.turn == self.player_color:
            return

        self.ai_thinking = True
        self.ai_token += 1
        my_token = self.ai_token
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
            if not self.match_ended and self.game_mode == "bvb":
                self.root.after(300, self._trigger_ai_move)

    def _request_async_eval(self, idx, fen_str):
        def _worker():
            with self.engine_lock:
                if self.engine is None:
                    return
                try:
                    info = self.engine.analyse(chess.Board(fen_str), chess.engine.Limit(time=0.14, depth=9))
                    if isinstance(info, list):
                        info = info[0]
                    if "score" in info:
                        cp, pct, txt = score_to_cp_winpct_text(info["score"].white())
                        b_uci = info["pv"][0].uci() if ("pv" in info and info["pv"]) else ""
                        self.root.after(0, lambda: self._apply_eval_result(idx, cp, pct, txt, b_uci))
                except Exception:
                    pass
        threading.Thread(target=_worker, daemon=True).start()

    def _apply_eval_result(self, idx, cp, pct, txt, b_uci):
        if 0 <= idx < len(self.history):
            self.history[idx]["cp"] = cp
            self.history[idx]["eval_pct"] = pct
            self.history[idx]["eval_text"] = txt
            if b_uci:
                self.history[idx]["next_best_uci"] = b_uci
            if self.history_idx == idx:
                self._render_eval_bar()
            self._render_eval_graph()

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
        self.hint_arrow = (move.from_square, move.to_square, "#81b64c")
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

        # Auto-save to BOTH local JSON database and saved_pgn_matches/ folder
        self._save_match_to_archive(title)
        saved_file = self._write_pgn_file_auto()
        save_note = "\nSaved in: saved_pgn_matches\\{0}".format(os.path.basename(saved_file)) if saved_file else ""

        self.lbl_status.config(text="{0} — {1}".format(title, subtitle))
        self.root.after(400, lambda: messagebox.showinfo(title, subtitle + elo_msg + save_note))

    def _update_status_text(self):
        if self.match_ended:
            return
        if self.history_idx < len(self.history) - 1:
            rec = self.history[self.history_idx]
            self.lbl_status.config(text="Viewing Move {0}/{1}: {2}".format(self.history_idx, len(self.history) - 1, rec.get("san", "Start")))
            return
        chk = " (Check!)" if self.board.is_check() else ""
        if self.game_mode == "pvb":
            turn_txt = "Your turn" if self.board.turn == self.player_color else "Engine's turn"
        else:
            turn_txt = "White's turn" if self.board.turn == chess.WHITE else "Black's turn"
        self.lbl_status.config(text=turn_txt + chk)

    # ------------------------------------------------------------------------
    # GAME CONTROLS (START, FLIP, UNDO, RESIGN, DRAW, NAV)
    # ------------------------------------------------------------------------
    def _stop_demo(self):
        if self.demo_job:
            try:
                self.root.after_cancel(self.demo_job)
            except Exception:
                pass
            self.demo_job = None

    def start_new_game(self, from_setup=False):
        self._stop_demo()
        self.ai_token += 1
        self.ai_thinking = False
        if self.timer_job:
            self.root.after_cancel(self.timer_job)
            self.timer_job = None

        self.board.reset()
        self.match_ended = False
        self.analysis_mode = False
        self.timer_started = False
        self.selected_sq = None
        self.legal_targets = []
        self.hint_arrow = None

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

        self.history = [{"fen": self.board.fen(), "move": None, "san": "", "eval_pct": 50.0, "eval_text": "0.0", "cp": 0}]
        self.history_idx = 0

        self._update_player_headers()
        self._update_moves_text()
        self._update_opening_bar()
        self.render_board()
        self._update_status_text()
        self.sound.play("start")

        if self.game_mode == "bvb" or (self.game_mode == "pvb" and self.board.turn != self.player_color):
            if not self.is_infinite_time:
                self.timer_started = True
                self._start_clock_tick()
            self.root.after(300, self._trigger_ai_move)

    def flip_board(self):
        self.orientation = not self.orientation
        self._update_player_headers()
        self.render_board()

    def takeback_move(self):
        self._stop_demo()
        if len(self.history) <= 1:
            return
        self.ai_token += 1
        self.match_ended = False
        steps = 2 if (self.game_mode == "pvb" and self.board.turn == self.player_color and len(self.history) >= 3) else 1
        for _ in range(steps):
            if len(self.history) > 1:
                self.board.pop()
                self.history.pop()
        self.history_idx = len(self.history) - 1
        self.selected_sq = None
        self.legal_targets = []
        self.hint_arrow = None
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
        self.hint_arrow = None
        self.render_board()
        self._update_opening_bar()
        self._update_status_text()

    def go_prev(self):
        if self.history_idx > 0:
            self.history_idx -= 1
            self.selected_sq = None
            self.legal_targets = []
            self.hint_arrow = None
            self.sound.play("move")
            self.render_board()
            self._update_opening_bar()
            self._update_status_text()

    def go_next(self):
        if self.history_idx < len(self.history) - 1:
            self.history_idx += 1
            self.selected_sq = None
            self.legal_targets = []
            self.hint_arrow = None
            self.sound.play("move")
            self.render_board()
            self._update_opening_bar()
            self._update_status_text()

    def go_live(self):
        self.history_idx = len(self.history) - 1
        self.selected_sq = None
        self.legal_targets = []
        self.hint_arrow = None
        self.render_board()
        self._update_opening_bar()
        self._update_status_text()

    # ------------------------------------------------------------------------
    # FOLDER-LOCAL DATABASE & PGN STORAGE (EVERYTHING INSIDE APP FOLDER)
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
                "Match database aur PGN dono aapke app folder mein save ho gaye!\n\nPGN File:\n{0}\n\nDatabase:\n{1}".format(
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
    # DIALOGS: NEW GAME SETUP, REPORT, OPENINGS EXPLORER, ARCHIVE, SETTINGS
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
        uname_var = tk.StringVar(value=self.white_name if self.game_mode == "pvb" else "Player")
        elo_var = tk.StringVar(value=self.black_elo)
        time_var = tk.StringVar(value="10|0")
        depth_var = tk.IntVar(value=self.max_depth)
        think_var = tk.DoubleVar(value=self.think_time)

        def _row(label_txt, widget):
            f = tk.Frame(dlg, bg="#21201d")
            f.pack(fill=tk.X, **pad)
            tk.Label(f, text=label_txt, fg="#81b64c", bg="#21201d", font=("Segoe UI", 9, "bold"), width=18, anchor="w").pack(side=tk.LEFT)
            widget.pack(in_=f, side=tk.RIGHT, fill=tk.X, expand=True)

        _row("Game Mode:", ttk.Combobox(dlg, textvariable=mode_var, values=["pvb", "pvp", "bvb"], state="readonly", width=18))
        _row("Your Name:", tk.Entry(dlg, textvariable=uname_var, bg="#161512", fg="#fff", insertbackground="#fff"))
        _row("Play Side (w/b/rand):", ttk.Combobox(dlg, textvariable=color_var, values=["w", "b", "random"], state="readonly"))
        _row("Opponent Bot ELO:", ttk.Combobox(dlg, textvariable=elo_var, values=list(ELO_CONFIG.keys()), state="readonly"))
        _row("Time Control (m|inc):", ttk.Combobox(dlg, textvariable=time_var, values=["0|0", "1|0", "3|2", "5|3", "10|0", "15|10"], state="readonly"))
        _row("Max Engine Depth:", tk.Scale(dlg, from_=4, to=18, orient=tk.HORIZONTAL, variable=depth_var, bg="#21201d", fg="#fff", highlightthickness=0))
        _row("Think Time (sec):", tk.Scale(dlg, from_=0.1, to=2.5, resolution=0.1, orient=tk.HORIZONTAL, variable=think_var, bg="#21201d", fg="#fff", highlightthickness=0))

        def _start():
            self.game_mode = mode_var.get()
            self.max_depth = int(depth_var.get())
            self.think_time = float(think_var.get())
            uname = uname_var.get().strip() or "Player"
            bot_elo = elo_var.get()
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
                    self.white_name = uname
                    self.black_name = bot_name
                else:
                    self.white_name = bot_name
                    self.black_name = uname
            elif self.game_mode == "pvp":
                self.player_color = chess.WHITE
                self.orientation = chess.WHITE
                self.white_name = uname
                self.black_name = "Player 2"
            else:
                self.player_color = chess.WHITE
                self.orientation = chess.WHITE
                self.white_elo = "1500"
                self.black_elo = bot_elo
                self.white_name = "Club Master (1500)"
                self.black_name = bot_name

            self._save_user_profile()
            dlg.destroy()
            self.start_new_game(from_setup=True)

        self._make_btn(dlg, "Start Match", _start, bg="#81b64c", fg="#fff").pack(fill=tk.X, padx=14, pady=12)

    def open_report_dialog(self):
        if len(self.history) <= 1:
            messagebox.showinfo("Game Report", "Play at least 1 move first to see the Game Report.")
            return

        w_loss = []
        b_loss = []
        w_blunders = b_blunders = w_mistakes = b_mistakes = 0
        for i in range(1, len(self.history)):
            prev_cp = int(self.history[i - 1].get("cp", 0))
            curr_cp = int(self.history[i].get("cp", prev_cp))
            is_white = (i % 2 == 1)
            loss = max(0, prev_cp - curr_cp) if is_white else max(0, curr_cp - prev_cp)
            loss = min(600, loss)
            if is_white:
                w_loss.append(loss)
                if loss > 220:
                    w_blunders += 1
                elif loss > 100:
                    w_mistakes += 1
            else:
                b_loss.append(loss)
                if loss > 220:
                    b_blunders += 1
                elif loss > 100:
                    b_mistakes += 1

        w_acpl = int(round(sum(w_loss) / float(len(w_loss)))) if w_loss else 0
        b_acpl = int(round(sum(b_loss) / float(len(b_loss)))) if b_loss else 0
        w_acc = round(max(10.0, min(100.0, 103.16 * math.exp(-0.004 * w_acpl))), 1)
        b_acc = round(max(10.0, min(100.0, 103.16 * math.exp(-0.004 * b_acpl))), 1)

        summary = (
            "Opening: {0}\n"
            "Total Plies: {1}\n\n"
            "WHITE ({2}):\n"
            "  Accuracy: {3}%  |  Avg CPL: {4}\n"
            "  Mistakes: {5}  |  Blunders: {6}\n\n"
            "BLACK ({7}):\n"
            "  Accuracy: {8}%  |  Avg CPL: {9}\n"
            "  Mistakes: {10}  |  Blunders: {11}"
        ).format(
            self.lbl_opening.cget("text"), len(self.history) - 1,
            self.white_name, w_acc, w_acpl, w_mistakes, w_blunders,
            self.black_name, b_acc, b_acpl, b_mistakes, b_blunders
        )
        messagebox.showinfo("Game Report", summary)

    def open_openings_dialog(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("World Chess Openings Explorer")
        dlg.configure(bg="#21201d")
        dlg.geometry("480x400")
        dlg.transient(self.root)

        search_var = tk.StringVar()
        top_f = tk.Frame(dlg, bg="#21201d")
        top_f.pack(fill=tk.X, padx=10, pady=(10, 6))
        tk.Label(top_f, text="Search:", fg="#81b64c", bg="#21201d", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=(0, 6))
        ent = tk.Entry(top_f, textvariable=search_var, bg="#161512", fg="#fff", insertbackground="#fff")
        ent.pack(side=tk.LEFT, fill=tk.X, expand=True)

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

        def _watch_demo():
            sel = lb.curselection()
            if not sel:
                return
            op = filtered[sel[0]]
            dlg.destroy()
            self._play_opening_demo(op)

        self._make_btn(dlg, "Watch Move-by-Move Demo on Board", _watch_demo, bg="#81b64c", fg="#fff").pack(fill=tk.X, padx=10, pady=(0, 10))

    def _play_opening_demo(self, op):
        self._stop_demo()
        self.ai_token += 1
        self.match_ended = False
        self.analysis_mode = True
        self.orientation = chess.WHITE
        self.board.reset()
        self.history = [{"fen": self.board.fen(), "move": None, "san": "", "eval_pct": 50.0, "eval_text": "0.0", "cp": 0}]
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
                self.lbl_status.config(text="Demo Complete: {0} — Continue playing freely!".format(op[1]))
                return
            try:
                mv = self.board.parse_san(tokens[idx])
                self._commit_move(mv)
                self.hint_arrow = (mv.from_square, mv.to_square, "#81b64c")
                self.render_board()
                self.lbl_status.config(text="Demo {0}/{1}: {2}".format(idx + 1, len(tokens), tokens[idx]))
                self.demo_job = self.root.after(750, lambda: _step(idx + 1))
            except Exception:
                self.lbl_status.config(text="Demo stopped.")

        self.demo_job = self.root.after(450, lambda: _step(0))

    def open_vault_dialog(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Saved Games Database (Inside App Folder)")
        dlg.configure(bg="#21201d")
        dlg.geometry("500x390")
        dlg.transient(self.root)

        rows = self._read_archive_rows()

        tk.Label(
            dlg,
            text="Folder: " + APP_DIR,
            fg="#888", bg="#21201d", font=("Segoe UI", 8), anchor="w"
        ).pack(fill=tk.X, padx=10, pady=(8, 2))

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
            self._stop_demo()
            self.ai_token += 1
            self.match_ended = True
            self.analysis_mode = True
            self.board.reset()
            self.history = [{"fen": self.board.fen(), "move": None, "san": "", "eval_pct": 50.0, "eval_text": "0.0", "cp": 0}]
            if pgn_str:
                g = chess.pgn.read_game(io.StringIO(pgn_str))
                if g:
                    for mv in g.mainline_moves():
                        san = self.board.san(mv)
                        self.board.push(mv)
                        self.history.append({"fen": self.board.fen(), "move": mv, "san": san, "eval_pct": 50.0, "eval_text": "0.0", "cp": 0})
            self.white_name = m.get("white", "White")
            self.black_name = m.get("black", "Black")
            self.history_idx = 0
            self._update_player_headers()
            self._update_moves_text()
            self._update_opening_bar()
            self.render_board()
            self.lbl_status.config(text="Replay Loaded — Use '<' and '>' to step through moves")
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
        dlg.title("Settings (1GB RAM Safe)")
        dlg.configure(bg="#21201d")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()

        theme_var = tk.StringVar(value=self.theme_name)
        sound_var = tk.BooleanVar(value=self.sound.enabled)
        hash_var = tk.StringVar(value=str(self.hw_hash))
        threads_var = tk.StringVar(value=str(self.hw_threads))
        elo_var = tk.StringVar(value=str(self.player_rating))

        def _row(txt, widget):
            f = tk.Frame(dlg, bg="#21201d")
            f.pack(fill=tk.X, padx=14, pady=5)
            tk.Label(f, text=txt, fg="#81b64c", bg="#21201d", font=("Segoe UI", 9, "bold"), width=18, anchor="w").pack(side=tk.LEFT)
            widget.pack(in_=f, side=tk.RIGHT, fill=tk.X, expand=True)

        _row("Board Theme:", ttk.Combobox(dlg, textvariable=theme_var, values=list(BOARD_THEMES.keys()), state="readonly"))
        _row("Hash RAM (MB):", ttk.Combobox(dlg, textvariable=hash_var, values=["16", "32", "64", "128", "256"], state="readonly"))
        _row("CPU Threads:", ttk.Combobox(dlg, textvariable=threads_var, values=["1", "2", "4"], state="readonly"))
        _row("Your Rating (ELO):", tk.Entry(dlg, textvariable=elo_var, bg="#161512", fg="#fff", insertbackground="#fff"))
        _row("Game Sounds:", tk.Checkbutton(dlg, variable=sound_var, text="Enabled", bg="#21201d", fg="#fff", selectcolor="#161512"))

        def _save():
            self.theme_name = theme_var.get()
            self.sound.enabled = bool(sound_var.get())
            self.hw_hash = int(hash_var.get())
            self.hw_threads = int(threads_var.get())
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

        self._make_btn(dlg, "Save & Apply", _save, bg="#81b64c", fg="#fff").pack(fill=tk.X, padx=14, pady=12)


if __name__ == '__main__':
    root = tk.Tk()
    app = JohnnyChessApp(root)
    root.mainloop()
