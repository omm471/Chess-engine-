# -*- coding: utf-8 -*-
"""
chunked_puzzle_engine.py (Python 3.7+ compatible)
25-Puzzle Sliding-Window RAM Buffer + Auto-Refill + RAM Flush +
ZERO-MANUAL-WORK Auto-Extractor for JohnnyChess_59Lakh_Puzzles_Bundle.tar +
Adaptive Elo + Gamification.
"""

import datetime
import gc
import hashlib
import json
import math
import os
import random
import sqlite3
import tarfile
import threading
import chess

try:
    import chess_classifier
except Exception:
    chess_classifier = None


TRACKS = {
    "beginner": {"label": "Beginner", "min": 400, "max": 999},
    "intermediate": {"label": "Intermediate", "min": 1000, "max": 1599},
    "advanced": {"label": "Advanced", "min": 1600, "max": 2199},
    "master": {"label": "Master", "min": 2200, "max": 2399},
    "grandmaster": {"label": "Grandmaster", "min": 2400, "max": 3200},
}

TRACK_FOR_BAND = {}
for _b in range(400, 1000, 100):
    TRACK_FOR_BAND[_b] = "beginner"
for _b in range(1000, 1600, 100):
    TRACK_FOR_BAND[_b] = "intermediate"
for _b in range(1600, 2200, 100):
    TRACK_FOR_BAND[_b] = "advanced"
for _b in range(2200, 2400, 100):
    TRACK_FOR_BAND[_b] = "master"
for _b in range(2400, 3000, 100):
    TRACK_FOR_BAND[_b] = "grandmaster"

THEME_EXPLANATIONS = {
    "fork": "Fork: Ek hi mohre se ek saath do ya zyada dushman mohron par attack.",
    "pin": "Pin: Dushman ka mohra apne King ya zyada keemti mohre ki line mein phansa hai.",
    "skewer": "Skewer: Aage wale keemti mohre par attack karke peeche wale mohre ko jeetna.",
    "discoveredAttack": "Discovered Attack: Ek mohra hatakar peeche chhipe mohre se seedha hamla kholna.",
    "mateIn1": "Checkmate in 1: Seedhi ek chaal mein vipakshi King ko checkmate karein.",
    "mateIn2": "Checkmate in 2: Pehli forcing chaal se agle move mein checkmate pakka karein.",
    "mateIn3": "Checkmate in 3: Lagataar forcing chaalon se 3 moves mein checkmate karein.",
    "backRankMate": "Back-Rank Mate: Vipakshi King apne hi pawns ke peeche band hai, aakhiri rank par mate karein.",
    "smotheredMate": "Smothered Mate: King apne mohron se ghira hai, Knight se seedhi checkmate.",
    "sacrifice": "Sacrifice: Bada tactical fayda ya checkmate paane ke liye material ki sochi-samjhi kurbani.",
    "deflection": "Deflection: Defender ko uske zaroori square se hatakar doosra mohra ya mate jeetein.",
    "attraction": "Attraction / Decoy: Vipakshi King ya mohre ko kharab square par kheenchkar tactic lagayein.",
    "trappedPiece": "Trapped Piece: Vipakshi mohre ke bhaagne ke saare surakshit raaste band karke pakdein.",
    "endgame": "Endgame Technique: Kam mohron mein sateek King chaal ya pawn promotion se jeet.",
    "hangingPiece": "Hanging Piece: Bina suraksha wale vipakshi mohre ko muft mein capture karein.",
    "promotion": "Promotion: Pawn ko aakhiri rank tak pahunchakar Queen banayein.",
}

STORE_CATALOG = [
    {"id": "classic_green", "category": "board", "name": "Classic Tournament", "price": 0},
    {"id": "midnight_blue", "category": "board", "name": "Midnight Ice", "price": 150},
    {"id": "walnut_wood", "category": "board", "name": "Royal Walnut Wood", "price": 300},
    {"id": "obsidian_gold", "category": "board", "name": "Obsidian Gold", "price": 500},
    {"id": "standard", "category": "pieces", "name": "Classic Neo", "price": 0},
    {"id": "staunton_pro", "category": "pieces", "name": "Grandmaster Staunton", "price": 250},
    {"id": "glass_crystal", "category": "pieces", "name": "Crystal Frost", "price": 450},
    {"id": "rookie", "category": "badge", "name": "Club Starter", "price": 0},
    {"id": "tactician", "category": "badge", "name": "Tactics Hunter", "price": 200},
    {"id": "gm_flame", "category": "badge", "name": "GM Flame", "price": 600},
]

USER_DB_SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS user_profile (
    user_id TEXT PRIMARY KEY DEFAULT 'local_player',
    username TEXT NOT NULL DEFAULT 'You',
    puzzle_elo INTEGER NOT NULL DEFAULT 800,
    puzzles_solved INTEGER NOT NULL DEFAULT 0,
    puzzles_attempted INTEGER NOT NULL DEFAULT 0,
    xp INTEGER NOT NULL DEFAULT 0,
    level INTEGER NOT NULL DEFAULT 1,
    coins INTEGER NOT NULL DEFAULT 100,
    current_streak INTEGER NOT NULL DEFAULT 0,
    best_streak INTEGER NOT NULL DEFAULT 0,
    daily_streak INTEGER NOT NULL DEFAULT 0,
    last_daily_date TEXT NOT NULL DEFAULT '',
    best_rush_3m INTEGER NOT NULL DEFAULT 0,
    best_rush_5m INTEGER NOT NULL DEFAULT 0,
    best_survival INTEGER NOT NULL DEFAULT 0,
    custom_bundle_path TEXT NOT NULL DEFAULT '',
    active_board_theme TEXT NOT NULL DEFAULT 'classic_green',
    active_piece_set TEXT NOT NULL DEFAULT 'standard',
    active_badge TEXT NOT NULL DEFAULT 'rookie'
);

CREATE TABLE IF NOT EXISTS solved_puzzles (
    puzzle_id TEXT PRIMARY KEY,
    solved_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS missed_puzzles (
    puzzle_id TEXT PRIMARY KEY,
    fail_count INTEGER NOT NULL DEFAULT 1,
    last_failed_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS user_unlocks (
    item_id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    unlocked_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS leaderboard_entries (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    puzzle_elo INTEGER NOT NULL,
    weekly_xp INTEGER NOT NULL DEFAULT 0,
    best_rush INTEGER NOT NULL DEFAULT 0,
    badge TEXT NOT NULL DEFAULT 'rookie',
    is_friend INTEGER NOT NULL DEFAULT 0
);
"""


def default_user_db_path():
    if os.name == "nt":
        base = os.getenv("LOCALAPPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "JohnnyChess")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "user_puzzle_progress.db")
    return os.path.abspath("user_puzzle_progress.db")


class ChunkedPuzzleEngine(object):
    BUFFER_TARGET = 25
    BUFFER_LOW_WATER = 5
    TAR_NAMES = (
        "JohnnyChess_59Lakh_Puzzles_Bundle.tar",
        "JohnnyChess_62Lakh_Puzzles_Bundle.tar",
        "puzzles_bundle.tar",
    )

    def __init__(self, app_root=".", user_db_path=None):
        self.app_root = os.path.abspath(app_root)
        self.user_db_path = user_db_path or default_user_db_path()
        self._init_user_db()
        self._ram_buffer = []
        self._buffer_key = None
        self._flushed_since_gc = 0
        self._extracting = False
        self._extract_started = False
        self._maybe_start_auto_extract()

    def _uconn(self):
        conn = sqlite3.connect(self.user_db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_user_db(self):
        conn = self._uconn()
        try:
            conn.executescript(USER_DB_SCHEMA)
            conn.execute("INSERT OR IGNORE INTO user_profile (user_id, username) VALUES ('local_player', 'You')")
            for iid, cat in [("classic_green", "board"), ("standard", "pieces"), ("rookie", "badge")]:
                conn.execute("INSERT OR IGNORE INTO user_unlocks (item_id, category) VALUES (?, ?)", (iid, cat))
            cnt = conn.execute("SELECT COUNT(*) FROM leaderboard_entries").fetchone()[0]
            if cnt == 0:
                bots = [
                    ("bot_arjun", "Arjun_IN", 1120, 410, 14, "tactician", 1),
                    ("bot_meera", "Meera_Chess", 1460, 680, 21, "tactician", 1),
                    ("bot_rohan", "Rohan_FM", 1890, 1150, 28, "gm_flame", 0),
                    ("bot_kavya", "Kavya_GM", 2360, 1820, 37, "gm_flame", 0),
                ]
                conn.executemany("INSERT OR IGNORE INTO leaderboard_entries VALUES (?,?,?,?,?,?,?)", bots)
            conn.commit()
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # 1. AUTO-DISCOVER + ZERO-MANUAL-WORK AUTO-EXTRACTOR (.tar)
    # ------------------------------------------------------------------
    def _is_valid_bundle(self, folder):
        if not folder or not os.path.isdir(folder):
            return False
        return (
            os.path.isdir(os.path.join(folder, "beginner"))
            or os.path.isdir(os.path.join(folder, "intermediate"))
        )

    def _find_tar_bundle(self):
        # AUTO_SCAN_DRIVES_V2: Auto-detect .tar bundle on Windows drives, Pendrives & Puppy Linux mounts
        search_dirs = [
            self.app_root,
            os.path.dirname(self.app_root),
            os.path.join(os.path.expanduser("~"), "Downloads"),
            os.path.join(os.path.expanduser("~"), "Desktop"),
            os.path.join(os.path.expanduser("~"), "Documents"),
            "/storage/emulated/0/Download",
            "/mnt/home/JohnnyChess_Puzzles",
            "/mnt/home",
            "/root/Downloads",
            "/root/Desktop",
        ]
        if os.name == "nt":
            local_app = os.getenv("LOCALAPPDATA") or ""
            if local_app:
                search_dirs.append(os.path.join(local_app, "JohnnyChess"))
            for drv in ("C", "D", "E", "F", "G", "H"):
                root_d = drv + ":\\"
                if os.path.isdir(root_d):
                    search_dirs.append(root_d)
                    search_dirs.append(os.path.join(root_d, "JohnnyChess_Puzzles"))
                    search_dirs.append(os.path.join(root_d, "JohnnyChess"))
        else:
            # Scan mounted Puppy Linux USB pendrives & partitions (/mnt/sdb1, /mnt/sda1, etc.)
            if os.path.isdir("/mnt"):
                try:
                    for entry in os.listdir("/mnt"):
                        mp = os.path.join("/mnt", entry)
                        if os.path.isdir(mp) and entry not in ("cdrom", "floppy"):
                            search_dirs.append(mp)
                            search_dirs.append(os.path.join(mp, "JohnnyChess_Puzzles"))
                except Exception:
                    pass

        seen = set()
        for d in search_dirs:
            if not d or d in seen or not os.path.isdir(d):
                continue
            seen.add(d)
            for name in self.TAR_NAMES:
                p = os.path.join(d, name)
                if os.path.isfile(p) and os.path.getsize(p) > 1024 * 1024:
                    return p
        return None

    def _auto_extract_worker(self, tar_path, dest_parent):
        try:
            self._extracting = True
            os.makedirs(dest_parent, exist_ok=True)
            with tarfile.open(tar_path, "r:*") as tf:
                # Safe extraction (blocks path traversal)
                for member in tf.getmembers():
                    mpath = os.path.normpath(member.name)
                    if mpath.startswith("..") or os.path.isabs(mpath):
                        continue
                    tf.extract(member, dest_parent)
            # Detect extracted folder (handles both puzzles_bundle/... and direct beginner/...)
            cand = os.path.join(dest_parent, "puzzles_bundle")
            final_dir = cand if self._is_valid_bundle(cand) else dest_parent
            if self._is_valid_bundle(final_dir):
                conn = self._uconn()
                try:
                    conn.execute(
                        "UPDATE user_profile SET custom_bundle_path = ? WHERE user_id = 'local_player'",
                        (os.path.abspath(final_dir),),
                    )
                    conn.commit()
                finally:
                    conn.close()
                self.flush_ram_buffer()
        except Exception as exc:
            print("[PUZZLES] Auto-extract skipped:", exc)
        finally:
            self._extracting = False

    def _maybe_start_auto_extract(self):
        if self._extract_started:
            return
        # If an extracted bundle already exists, do nothing
        src = self.resolve_puzzle_source(skip_extract=True)
        if src["mode"] == "full_bundle":
            return
        tar_path = self._find_tar_bundle()
        if not tar_path:
            return
        self._extract_started = True
        if os.name == "nt":
            dest_parent = os.path.join(os.getenv("LOCALAPPDATA") or os.path.expanduser("~"), "JohnnyChess")
        elif os.path.isdir("/mnt/home") and os.access("/mnt/home", os.W_OK):
            dest_parent = "/mnt/home/JohnnyChess_Puzzles"
        else:
            dest_parent = self.app_root
        t = threading.Thread(target=self._auto_extract_worker, args=(tar_path, dest_parent), daemon=True)
        t.start()

    def resolve_puzzle_source(self, skip_extract=False):
        if not skip_extract and not self._extract_started:
            self._maybe_start_auto_extract()

        prof = self.get_profile()
        custom = (prof.get("custom_bundle_path") or "").strip()
        env_dir = (os.getenv("JOHNNY_PUZZLES_DIR") or "").strip()
        local_app = os.path.join(os.getenv("LOCALAPPDATA") or "", "JohnnyChess", "puzzles_bundle")

        candidates = [
            custom,
            env_dir,
            os.path.join(self.app_root, "puzzles_bundle"),
            local_app,
            r"D:\JohnnyChess_Puzzles",
            r"D:\JohnnyChess_Puzzles\puzzles_bundle",
            r"D:\puzzles_bundle",
            r"E:\JohnnyChess_Puzzles",
            r"E:\JohnnyChess_Puzzles\puzzles_bundle",
            "/mnt/home/JohnnyChess_Puzzles",
            "/mnt/home/JohnnyChess_Puzzles/puzzles_bundle",
            "/mnt/home/puzzles_bundle",
        ]
        for path in candidates:
            if self._is_valid_bundle(path):
                total = 0
                mf_path = os.path.join(path, "manifest.json")
                if os.path.isfile(mf_path):
                    try:
                        total = int(json.load(open(mf_path, "r", encoding="utf-8")).get("total_puzzles", 0))
                    except Exception:
                        total = 0
                return {"mode": "full_bundle", "path": os.path.abspath(path), "total_puzzles": total, "extracting": False}

        starter = os.path.join(self.app_root, "starter_pack.db")
        if not os.path.isfile(starter):
            starter = os.path.join(self.app_root, "puzzles_bundle", "starter_pack.db")
        return {
            "mode": "starter_pack" if os.path.isfile(starter) else "missing",
            "path": os.path.abspath(starter) if os.path.isfile(starter) else "",
            "total_puzzles": 2000 if os.path.isfile(starter) else 0,
            "extracting": bool(self._extracting),
        }

    def set_bundle_path(self, folder_path):
        folder_path = (folder_path or "").strip()
        # Also allow pasting path directly to .tar file!
        if os.path.isfile(folder_path) and folder_path.lower().endswith(".tar"):
            dest_parent = (
                os.path.join(os.getenv("LOCALAPPDATA") or os.path.expanduser("~"), "JohnnyChess")
                if os.name == "nt"
                else self.app_root
            )
            t = threading.Thread(target=self._auto_extract_worker, args=(folder_path, dest_parent), daemon=True)
            t.start()
            return {"ok": True, "source": self.resolve_puzzle_source(skip_extract=True)}
        if not self._is_valid_bundle(folder_path):
            nested = os.path.join(folder_path, "puzzles_bundle")
            if self._is_valid_bundle(nested):
                folder_path = nested
            else:
                return {"ok": False, "error": "Is folder mein beginner/ ya intermediate/ puzzle chunks nahi mile."}
        conn = self._uconn()
        try:
            conn.execute(
                "UPDATE user_profile SET custom_bundle_path = ? WHERE user_id = 'local_player'",
                (os.path.abspath(folder_path),),
            )
            conn.commit()
        finally:
            conn.close()
        self.flush_ram_buffer()
        return {"ok": True, "source": self.resolve_puzzle_source()}

    def set_target_rating(self, rating):
        r = max(400, min(3000, int(rating)))
        conn = self._uconn()
        try:
            conn.execute("UPDATE user_profile SET puzzle_elo = ? WHERE user_id = 'local_player'", (r,))
            conn.commit()
        finally:
            conn.close()
        self.flush_ram_buffer()
        return self.get_profile()

    # ------------------------------------------------------------------
    # 2. SLIDING-WINDOW RAM BUFFER (LOAD -> SOLVE -> FLUSH -> REFILL)
    # ------------------------------------------------------------------
    def flush_ram_buffer(self):
        self._ram_buffer.clear()
        self._buffer_key = None
        gc.collect()

    def _bands_for_stretch_range(self, base_rating):
        b0 = min(2900, max(400, (int(base_rating) // 100) * 100))
        plan = [
            (b0, 12),
            (min(2900, b0 + 100), 5),
            (min(2900, b0 + 200), 4),
            (min(2900, b0 + 300), 4),
        ]
        merged = {}
        for band, quota in plan:
            merged[band] = merged.get(band, 0) + quota
        return sorted(merged.items())

    def _query_one_db(self, db_path, rating_lo, rating_hi, theme, limit, solved_set):
        if not os.path.isfile(db_path):
            return []
        conn = sqlite3.connect(db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        out = []
        try:
            fetch_n = limit * 4 + 20
            if theme and theme != "all":
                rows = conn.execute(
                    """
                    SELECT p.puzzle_id, p.fen, p.moves, p.rating, p.popularity, p.themes
                    FROM puzzle_themes pt
                    JOIN puzzles p ON p.puzzle_id = pt.puzzle_id
                    WHERE pt.theme = ? AND p.rating BETWEEN ? AND ?
                    ORDER BY (CASE WHEN rating >= 2400 AND (themes LIKE '%veryLong%' OR themes LIKE '%long%') THEN 0 ELSE 1 END), RANDOM() LIMIT ?
                    """,
                    (theme, rating_lo, rating_hi, fetch_n),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT puzzle_id, fen, moves, rating, popularity, themes
                    FROM puzzles
                    WHERE rating BETWEEN ? AND ?
                    ORDER BY (CASE WHEN rating >= 2400 AND (themes LIKE '%veryLong%' OR themes LIKE '%long%') THEN 0 ELSE 1 END), RANDOM() LIMIT ?
                    """,
                    (rating_lo, rating_hi, fetch_n),
                ).fetchall()

            for r in rows:
                if r["puzzle_id"] in solved_set:
                    continue
                out.append({
                    "puzzle_id": r["puzzle_id"],
                    "fen": r["fen"],
                    "moves": r["moves"],
                    "rating": r["rating"],
                    "popularity": r["popularity"],
                    "themes": r["themes"],
                })
                if len(out) >= limit:
                    break
        finally:
            conn.close()
        return out

    def _refill_buffer_if_needed(self, base_rating, theme, track=None):
        key = (int(base_rating) // 100, theme or "all", track or "")
        if self._buffer_key != key:
            self.flush_ram_buffer()
            self._buffer_key = key

        if len(self._ram_buffer) > self.BUFFER_LOW_WATER:
            return

        need = self.BUFFER_TARGET - len(self._ram_buffer)
        if need <= 0:
            return

        uconn = self._uconn()
        try:
            solved_set = set(
                r[0] for r in uconn.execute("SELECT puzzle_id FROM solved_puzzles ORDER BY rowid DESC LIMIT 5000").fetchall()
            )
        finally:
            uconn.close()

        for item in self._ram_buffer:
            solved_set.add(item["puzzle_id"])

        src = self.resolve_puzzle_source()
        if src["mode"] == "missing":
            return

        if track and track in TRACKS:
            t_lo, t_hi = TRACKS[track]["min"], TRACKS[track]["max"]
            eff_base = base_rating if (t_lo <= base_rating <= t_hi) else t_lo
        else:
            eff_base = base_rating

        band_plan = self._bands_for_stretch_range(eff_base)
        newly_loaded = []

        for band, quota in band_plan:
            if len(newly_loaded) >= need:
                break
            take = min(quota, need - len(newly_loaded))
            if src["mode"] == "full_bundle":
                chunk_path = os.path.join(src["path"], TRACK_FOR_BAND[band], "band_%d.db" % band)
                batch = self._query_one_db(chunk_path, band, band + 99, theme, take, solved_set)
            else:
                batch = self._query_one_db(src["path"], band, band + 99, theme, take, solved_set)
            for p in batch:
                solved_set.add(p["puzzle_id"])
                newly_loaded.append(p)

        pass  # Sequential line-by-line order preserved for newly_loaded
        self._ram_buffer.extend(newly_loaded)

    def _format_puzzle_for_ui(self, raw, mode="rated"):
        moves = raw["moves"].split()
        board = chess.Board(raw["fen"])
        setup_uci = moves[0]
        setup_san = board.san(chess.Move.from_uci(setup_uci))
        board.push(chess.Move.from_uci(setup_uci))
        return {
            "puzzle_id": raw["puzzle_id"],
            "fen_initial": raw["fen"],
            "fen_after_setup": board.fen(),
            "setup_move": setup_uci,
            "setup_move_san": setup_san,
            "player_color": "white" if board.turn == chess.WHITE else "black",
            "rating": raw["rating"],
            "popularity": raw["popularity"],
            "themes": raw["themes"].split(),
            "total_user_moves": len(moves) // 2,
            "mode": mode,
            "ram_buffer_count": len(self._ram_buffer),
        }

    def get_next_puzzle(self, mode="rated", track=None, theme=None, rush_step=0):
        prof = self.get_profile()
        user_elo = prof.get("puzzle_elo", 800)

        if mode == "daily":
            today = datetime.date.today().isoformat()
            seed = int(hashlib.sha256(today.encode("utf-8")).hexdigest()[:8], 16)
            src = self.resolve_puzzle_source()
            if src["mode"] == "missing":
                return None
            db_p = src["path"] if src["mode"] == "starter_pack" else os.path.join(src["path"], "intermediate", "band_1200.db")
            if not os.path.isfile(db_p) and src["mode"] == "full_bundle":
                db_p = os.path.join(src["path"], "beginner", "band_800.db")
            if os.path.isfile(db_p):
                conn = sqlite3.connect(db_p)
                conn.row_factory = sqlite3.Row
                cnt = conn.execute("SELECT COUNT(*) FROM puzzles").fetchone()[0]
                row = conn.execute("SELECT * FROM puzzles LIMIT 1 OFFSET ?", (seed % max(1, cnt),)).fetchone()
                conn.close()
                if row:
                    return self._format_puzzle_for_ui(dict(row), mode="daily")

        if mode == "mistakes":
            uconn = self._uconn()
            try:
                m_row = uconn.execute("SELECT puzzle_id FROM missed_puzzles ORDER BY last_failed_at ASC LIMIT 1").fetchone()
            finally:
                uconn.close()
            if m_row:
                raw = self._fetch_by_id(m_row["puzzle_id"])
                if raw:
                    return self._format_puzzle_for_ui(raw, mode="mistakes")

        if mode in ("rush_3m", "rush_5m", "survival"):
            target = min(2900, 500 + int(rush_step) * 85)
            self._refill_buffer_if_needed(target, theme or "all", track=None)
        else:
            self._refill_buffer_if_needed(user_elo, theme or "all", track=track)

        if not self._ram_buffer:
            return None
        return self._format_puzzle_for_ui(self._ram_buffer[0], mode=mode)

    def _fetch_by_id(self, puzzle_id):
        for item in self._ram_buffer:
            if item["puzzle_id"] == puzzle_id:
                return item
        src = self.resolve_puzzle_source()
        if src["mode"] == "starter_pack":
            conn = sqlite3.connect(src["path"])
            conn.row_factory = sqlite3.Row
            r = conn.execute("SELECT * FROM puzzles WHERE puzzle_id = ?", (puzzle_id,)).fetchone()
            conn.close()
            return dict(r) if r else None
        if src["mode"] == "full_bundle":
            for b, tr in TRACK_FOR_BAND.items():
                p = os.path.join(src["path"], tr, "band_%d.db" % b)
                if not os.path.isfile(p):
                    continue
                conn = sqlite3.connect(p)
                conn.row_factory = sqlite3.Row
                r = conn.execute("SELECT * FROM puzzles WHERE puzzle_id = ?", (puzzle_id,)).fetchone()
                conn.close()
                if r:
                    return dict(r)
        return None

    def _consume_from_ram(self, puzzle_id):
        self._ram_buffer = [p for p in self._ram_buffer if p["puzzle_id"] != puzzle_id]
        self._flushed_since_gc += 1
        if self._flushed_since_gc >= 15:
            self._flushed_since_gc = 0
            gc.collect()

    # ------------------------------------------------------------------
    # 3. MOVE VALIDATION + REASONING + ELO & REWARDS
    # ------------------------------------------------------------------
    def _build_reasoning(self, board_before, move, themes):
        lines = []
        if chess_classifier is not None:
            try:
                motifs = chess_classifier.detect_tactical_motifs(board_before, move)
                if motifs:
                    lines.append(motifs[0]["text"])
            except Exception:
                pass
        for th in themes:
            if th in THEME_EXPLANATIONS:
                lines.append(THEME_EXPLANATIONS[th])
                break
        if not lines:
            lines.append("Yeh chaal material ya positional badhat pakki karti hai.")
        return " ".join(lines)

    def validate_move(self, puzzle_id, step_index, move_uci, mode="rated", used_hint=False, first_attempt=True):
        raw = self._fetch_by_id(puzzle_id)
        if not raw:
            return {"ok": False, "error": "Puzzle not found"}

        moves = raw["moves"].split()
        themes = raw["themes"].split()
        if step_index < 1 or step_index >= len(moves) or (step_index % 2 == 0):
            return {"ok": False, "error": "Invalid step"}

        board = chess.Board(raw["fen"])
        for i in range(step_index):
            board.push(chess.Move.from_uci(moves[i]))

        try:
            user_mv = chess.Move.from_uci(move_uci)
        except Exception:
            return {"ok": False, "error": "Invalid UCI move"}
        if user_mv not in board.legal_moves:
            return {"ok": False, "error": "Illegal move"}

        expected_uci = moves[step_index]
        is_correct = (move_uci == expected_uci)
        if not is_correct:
            b_tmp = board.copy(stack=False)
            b_tmp.push(user_mv)
            if b_tmp.is_checkmate():
                is_correct = True

        if not is_correct:
            uconn = self._uconn()
            try:
                uconn.execute(
                    """
                    INSERT INTO missed_puzzles (puzzle_id, fail_count, last_failed_at)
                    VALUES (?, 1, datetime('now'))
                    ON CONFLICT(puzzle_id) DO UPDATE SET
                        fail_count = missed_puzzles.fail_count + 1,
                        last_failed_at = datetime('now')
                    """,
                    (puzzle_id,),
                )
                uconn.commit()
            finally:
                uconn.close()

            elo_res = None
            if mode == "rated" and first_attempt:
                elo_res = self._commit_result(raw, solved=False, used_hint=used_hint, mode=mode)
            return {
                "ok": True,
                "correct": False,
                "solved": False,
                "feedback": "Galat chaal! Dobara try karein ya Hint lein.",
                "elo_update": elo_res,
            }

        reasoning = self._build_reasoning(board, user_mv, themes)
        board.push(user_mv)
        next_idx = step_index + 1

        if next_idx >= len(moves) or board.is_checkmate():
            rewards = self._commit_result(raw, solved=True, used_hint=used_hint, mode=mode, count_elo=first_attempt)
            self._consume_from_ram(puzzle_id)
            return {
                "ok": True,
                "correct": True,
                "solved": True,
                "fen": board.fen(),
                "reasoning": reasoning,
                "themes": themes,
                "rewards": rewards,
            }

        opp_uci = moves[next_idx]
        opp_mv = chess.Move.from_uci(opp_uci)
        opp_san = board.san(opp_mv)
        board.push(opp_mv)
        return {
            "ok": True,
            "correct": True,
            "solved": False,
            "opponent_reply": opp_uci,
            "opponent_reply_san": opp_san,
            "next_step_index": next_idx + 1,
            "fen": board.fen(),
            "reasoning": reasoning,
        }

    def get_hint(self, puzzle_id, step_index, level=1):
        raw = self._fetch_by_id(puzzle_id)
        if not raw:
            return {"ok": False, "error": "Puzzle not found"}
        moves = raw["moves"].split()
        if step_index >= len(moves):
            return {"ok": False, "error": "Already solved"}
        uci = moves[step_index]
        themes = raw["themes"].split()
        clue = next((THEME_EXPLANATIONS[t] for t in themes if t in THEME_EXPLANATIONS), "Best tactical move khojein.")
        return {
            "ok": True,
            "from_square": uci[:2],
            "to_square": uci[2:4] if int(level) >= 2 else None,
            "clue": clue,
        }

    def skip_puzzle(self, puzzle_id):
        self._consume_from_ram(puzzle_id)
        return {"ok": True}

    def record_rush_score(self, mode, score):
        col = {"rush_3m": "best_rush_3m", "rush_5m": "best_rush_5m", "survival": "best_survival"}.get(mode)
        if not col:
            return self.get_profile()
        conn = self._uconn()
        try:
            conn.execute(
                "UPDATE user_profile SET %s = MAX(%s, ?) WHERE user_id = 'local_player'" % (col, col),
                (int(score),),
            )
            conn.execute(
                "UPDATE leaderboard_entries SET best_rush = MAX(best_rush, ?) WHERE user_id = 'local_player'",
                (int(score),),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_profile()

    def _commit_result(self, raw, solved, used_hint, mode, count_elo=True):
        conn = self._uconn()
        try:
            prof = dict(conn.execute("SELECT * FROM user_profile WHERE user_id = 'local_player'").fetchone())
            old_elo = prof["puzzle_elo"]
            new_elo = old_elo
            delta = 0

            if mode == "rated" and count_elo:
                k = 40 if prof["puzzles_attempted"] < 25 else (24 if prof["puzzles_attempted"] < 100 else 16)
                expected = 1.0 / (1.0 + math.pow(10.0, (raw["rating"] - old_elo) / 400.0))
                if solved and not used_hint:
                    delta = max(1, int(round(k * (1.0 - expected))))
                elif not solved:
                    delta = min(-1, int(round(k * (0.0 - expected))))
                new_elo = max(400, min(3200, old_elo + delta))

            streak = (prof["current_streak"] + 1) if (solved and not used_hint) else 0
            best_streak = max(prof["best_streak"], streak)

            xp_gain, coin_gain = (0, 0)
            if solved:
                base_xp = 15 + max(0, (raw["rating"] - 400) // 100) * 3
                base_coins = 5 + max(0, (raw["rating"] - 400) // 250) * 2
                mult = min(2.0, 1.0 + 0.1 * min(streak, 10))
                if used_hint:
                    base_xp = max(5, base_xp // 2)
                    base_coins = max(2, base_coins // 2)
                if mode == "daily":
                    base_xp += 40
                    base_coins += 25
                xp_gain = int(round(base_xp * mult))
                coin_gain = int(round(base_coins * mult))

                conn.execute("INSERT OR IGNORE INTO solved_puzzles (puzzle_id) VALUES (?)", (raw["puzzle_id"],))
                conn.execute("DELETE FROM missed_puzzles WHERE puzzle_id = ?", (raw["puzzle_id"],))

            daily_streak = prof["daily_streak"]
            last_daily = prof["last_daily_date"]
            today = datetime.date.today()
            if solved and mode == "daily" and last_daily != today.isoformat():
                yesterday = (today - datetime.timedelta(days=1)).isoformat()
                daily_streak = (daily_streak + 1) if last_daily == yesterday else 1
                last_daily = today.isoformat()
                coin_gain += min(50, daily_streak * 5)

            new_xp = prof["xp"] + xp_gain
            new_lvl = 1 + int(math.sqrt(new_xp / 100.0))
            new_coins = prof["coins"] + coin_gain

            conn.execute(
                """
                UPDATE user_profile SET
                    puzzle_elo = ?,
                    puzzles_solved = puzzles_solved + ?,
                    puzzles_attempted = puzzles_attempted + 1,
                    xp = ?, level = ?, coins = ?,
                    current_streak = ?, best_streak = ?,
                    daily_streak = ?, last_daily_date = ?
                WHERE user_id = 'local_player'
                """,
                (new_elo, 1 if solved else 0, new_xp, new_lvl, new_coins,
                 streak, best_streak, daily_streak, last_daily),
            )
            conn.execute(
                """
                INSERT INTO leaderboard_entries (user_id, username, puzzle_elo, weekly_xp, best_rush, badge, is_friend)
                VALUES ('local_player', ?, ?, ?, ?, ?, 1)
                ON CONFLICT(user_id) DO UPDATE SET
                    puzzle_elo = excluded.puzzle_elo,
                    weekly_xp = leaderboard_entries.weekly_xp + ?
                """,
                (prof["username"], new_elo, xp_gain, prof["best_rush_3m"], prof["active_badge"], xp_gain),
            )
            conn.commit()
            return {
                "old_elo": old_elo,
                "new_elo": new_elo,
                "elo_delta": delta,
                "xp_gain": xp_gain,
                "coin_gain": coin_gain,
                "level": new_lvl,
                "coins": new_coins,
                "streak": streak,
                "daily_streak": daily_streak,
            }
        finally:
            conn.close()

    def get_profile(self):
        conn = self._uconn()
        try:
            row = conn.execute("SELECT * FROM user_profile WHERE user_id = 'local_player'").fetchone()
            prof = dict(row) if row else {}
            prof["mistakes_due"] = conn.execute("SELECT COUNT(*) FROM missed_puzzles").fetchone()[0]
            prof["owned_items"] = [r[0] for r in conn.execute("SELECT item_id FROM user_unlocks").fetchall()]
            return prof
        finally:
            conn.close()

    def buy_or_equip_item(self, item_id):
        item = next((x for x in STORE_CATALOG if x["id"] == item_id), None)
        if not item:
            return {"ok": False, "error": "Item not found"}
        conn = self._uconn()
        try:
            owned = conn.execute("SELECT 1 FROM user_unlocks WHERE item_id = ?", (item_id,)).fetchone()
            if not owned:
                coins = conn.execute("SELECT coins FROM user_profile WHERE user_id = 'local_player'").fetchone()["coins"]
                if coins < item["price"]:
                    return {"ok": False, "error": "Paryapt coins nahi hain."}
                conn.execute("UPDATE user_profile SET coins = coins - ? WHERE user_id = 'local_player'", (item["price"],))
                conn.execute("INSERT INTO user_unlocks (item_id, category) VALUES (?, ?)", (item["id"], item["category"]))
            col_map = {"board": "active_board_theme", "pieces": "active_piece_set", "badge": "active_badge"}
            conn.execute("UPDATE user_profile SET %s = ? WHERE user_id = 'local_player'" % col_map[item["category"]], (item["id"],))
            conn.commit()
            return {"ok": True, "profile": self.get_profile()}
        finally:
            conn.close()

    def get_leaderboard(self, scope="global", sort_by="puzzle_elo"):
        order_col = "weekly_xp" if sort_by == "weekly_xp" else "puzzle_elo"
        where_clause = "WHERE is_friend = 1" if scope == "friends" else ""
        conn = self._uconn()
        try:
            rows = conn.execute(
                "SELECT user_id, username, puzzle_elo, weekly_xp, best_rush, badge FROM leaderboard_entries %s ORDER BY %s DESC LIMIT 50"
                % (where_clause, order_col)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

# FALLBACK_GM_MASTER_PATCH

# GM_DEEP_LINE_PRIORITY_PATCH
