# -*- coding: utf-8 -*-
"""
chunked_puzzle_engine.py (Python 3.7+ compatible)
25-Puzzle Sliding-Window RAM Buffer + Auto-Refill + RAM Flush +
ZERO-MANUAL-WORK Auto-Extractor for JohnnyChess_59Lakh_Puzzles_Bundle.tar +
Adaptive Elo + Gamification.
Phase 2: plan-driven (Brain) puzzle selection, Glicko-2 rating owned by puzzle_progress_and_elo.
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
import collections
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

CREATE TABLE IF NOT EXISTS band_cursor (
    band INTEGER PRIMARY KEY,
    last_rowid INTEGER NOT NULL DEFAULT 0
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
        self._recent = collections.OrderedDict()
        self._mem_cursor = {}
        self.last_plan_meta = None
        self._flushed_since_gc = 0
        self._extracting = False
        self._extract_started = False
        self._maybe_start_auto_extract()

    def _uconn(self):
        conn = sqlite3.connect(self.user_db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:  # JC_P4_PHASE4
            conn.execute("PRAGMA busy_timeout=8000")
            conn.execute("PRAGMA synchronous=NORMAL")
        except Exception:
            pass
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

    def _is_guest(self):
        try:
            from adaptive_chess_algorithm import get_play_mode
        except Exception:
            return False  # Brain module genuinely absent -> legacy behaviour
        for _i in range(3):
            try:
                return get_play_mode() == "guest"
            except Exception:
                import time as _tm
                _tm.sleep(0.05)
        return True  # JC_P4: FAIL CLOSED (cannot prove Serious mode => never write Glicko/progress)

    def _raw_profile(self):
        conn = self._uconn()
        try:
            row = conn.execute("SELECT * FROM user_profile WHERE user_id = 'local_player'").fetchone()
            return dict(row) if row else {}
        finally:
            conn.close()

    def _tracker_rating(self):
        """Read-only snapshot of the Glicko-2 puzzle rating (single source of truth)."""
        try:
            import puzzle_progress_and_elo as prog
            prog._init_db()
            conn = sqlite3.connect(prog.TRACKER_DB, timeout=5.0)
            try:
                row = prog._read_rating_row(conn.cursor())
            finally:
                conn.close()
            rd_eff = prog._effective_rd(row[9], row[10], row[12])
            return {"elo": int(row[0]), "rating": float(row[8]), "rd": float(rd_eff),
                    "provisional": bool(rd_eff >= 110.0)}
        except Exception:
            elo = int(self._raw_profile().get("puzzle_elo", 1200) or 1200)
            return {"elo": elo, "rating": float(elo), "rd": 250.0, "provisional": True}

    def set_target_rating(self, rating):
        r = max(400, min(3000, int(rating)))
        conn = self._uconn()
        try:
            conn.execute("UPDATE user_profile SET puzzle_elo = ? WHERE user_id = 'local_player'", (r,))
            conn.commit()
        finally:
            conn.close()
        if not self._is_guest():
            # Explicit user action: re-seed the Glicko-2 puzzle rating (provisional again).
            try:
                import puzzle_progress_and_elo as prog
                prog._init_db()
                tc = sqlite3.connect(prog.TRACKER_DB, timeout=10.0)
                try:
                    tc.execute(
                        "UPDATE user_rating_state SET elo=?, rating_f=?, rd=250.0, best_elo=MAX(best_elo, ?) WHERE id=1",
                        (r, float(r), r))
                    tc.commit()
                finally:
                    tc.close()
            except Exception:
                pass
        self.flush_ram_buffer()
        return self.get_profile()

    # ------------------------------------------------------------------
    # 2. SLIDING-WINDOW RAM BUFFER (LOAD -> SOLVE -> FLUSH -> REFILL)
    #    Max 25 puzzles total; each item is tagged with the plan signature
    #    (_sig) that loaded it, so Auto-mode buckets can share the window.
    # ------------------------------------------------------------------
    def flush_ram_buffer(self):
        self._ram_buffer.clear()
        self._buffer_key = None
        self._recent.clear()
        gc.collect()

    def _open_ro(self, path):
        """Read-only SQLite handle (falls back to a normal handle if URI mode is unsupported)."""
        try:
            uri = "file:" + path.replace("\\", "/").replace("?", "%3f").replace("#", "%23") + "?mode=ro"
            conn = sqlite3.connect(uri, uri=True, timeout=5.0)
            conn.execute("SELECT 1")
        except Exception:
            conn = sqlite3.connect(path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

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

    def _solved_among(self, ids):
        """Indexed PK lookups (never loads whole tables): which of `ids` are already solved?"""
        ids = [i for i in ids if i]
        found = set()
        if not ids:
            return found
        sources = [self._uconn]
        try:
            import puzzle_progress_and_elo as prog
            tpath = prog.TRACKER_DB
            sources.append(lambda: sqlite3.connect(tpath, timeout=5.0))
        except Exception:
            pass
        for opener in sources:
            try:
                conn = opener()
            except Exception:
                continue
            try:
                for i in range(0, len(ids), 300):
                    chunk = ids[i:i + 300]
                    q = "SELECT puzzle_id FROM solved_puzzles WHERE puzzle_id IN (%s)" % ",".join("?" * len(chunk))
                    try:
                        for r in conn.execute(q, chunk).fetchall():
                            found.add(r[0])
                    except Exception:
                        break
            finally:
                conn.close()
        return found

    def _row_to_item(self, r):
        keys = r.keys()
        return {
            "puzzle_id": r["puzzle_id"],
            "fen": r["fen"],
            "moves": r["moves"],
            "rating": r["rating"],
            "popularity": r["popularity"],
            "themes": r["themes"],
            "_rid": r["_rid"] if "_rid" in keys else None,
        }

    def _query_one_db(self, db_path, rating_lo, rating_hi, theme, limit, solved_set,
                      prefer_themes=None, after_rowid=None):
        """
        Indexed, read-only query of ONE band db.
          theme         -> strict theme filter (puzzle_themes join, LIKE fallback)
          prefer_themes -> soft ordering preference (boss bucket)
          after_rowid   -> sequential mode: ascending rowid scan starting after this id
        `solved_set` = ids to exclude (e.g. already buffered). Solved puzzles are filtered
        with PK lookups on the fetched candidates only.
        """
        if not os.path.isfile(db_path):
            return []
        conn = self._open_ro(db_path)
        out = []
        try:
            cols = "puzzle_id, fen, moves, rating, popularity, themes"
            if after_rowid is not None:
                last = int(after_rowid)
                for _ in range(10):
                    rows = conn.execute(
                        "SELECT rowid AS _rid, %s FROM puzzles WHERE rowid > ? AND rating BETWEEN ? AND ? "
                        "ORDER BY rowid LIMIT 60" % cols, (last, rating_lo, rating_hi)).fetchall()
                    if not rows:
                        break
                    done = self._solved_among([r["puzzle_id"] for r in rows])
                    for r in rows:
                        last = r["_rid"]
                        if r["puzzle_id"] in solved_set or r["puzzle_id"] in done:
                            continue
                        out.append(self._row_to_item(r))
                        if len(out) >= limit:
                            return out
                return out

            fetch_n = limit * 4 + 20
            if prefer_themes:
                pref = " OR ".join(["themes LIKE '%%%s%%'" % t.replace("'", "") for t in prefer_themes])
                order = "ORDER BY (CASE WHEN %s THEN 0 ELSE 1 END), RANDOM()" % pref
            else:
                order = ("ORDER BY (CASE WHEN rating >= 2400 AND (themes LIKE '%veryLong%' OR themes LIKE '%long%') "
                         "THEN 0 ELSE 1 END), RANDOM()")
            if theme and theme != "all":
                try:
                    rows = conn.execute(
                        "SELECT p.puzzle_id, p.fen, p.moves, p.rating, p.popularity, p.themes "
                        "FROM puzzle_themes pt JOIN puzzles p ON p.puzzle_id = pt.puzzle_id "
                        "WHERE pt.theme = ? AND p.rating BETWEEN ? AND ? "
                        + order.replace("themes LIKE", "p.themes LIKE").replace("rating >=", "p.rating >=")
                        + " LIMIT ?", (theme, rating_lo, rating_hi, fetch_n)).fetchall()
                except sqlite3.Error:
                    rows = conn.execute(
                        "SELECT puzzle_id, fen, moves, rating, popularity, themes FROM puzzles "
                        "WHERE rating BETWEEN ? AND ? AND (' ' || themes || ' ') LIKE ? " + order + " LIMIT ?",
                        (rating_lo, rating_hi, "% " + theme + " %", fetch_n)).fetchall()
            else:
                rows = conn.execute(
                    "SELECT puzzle_id, fen, moves, rating, popularity, themes FROM puzzles "
                    "WHERE rating BETWEEN ? AND ? " + order + " LIMIT ?",
                    (rating_lo, rating_hi, fetch_n)).fetchall()
            done = self._solved_among([r["puzzle_id"] for r in rows])
            for r in rows:
                if r["puzzle_id"] in solved_set or r["puzzle_id"] in done:
                    continue
                out.append(self._row_to_item(r))
                if len(out) >= limit:
                    break
        finally:
            conn.close()
        return out

    # ---- band cursor (sequential "Band Mastery") --------------------------
    def _get_band_cursor(self, band):
        conn = self._uconn()
        try:
            r = conn.execute("SELECT last_rowid FROM band_cursor WHERE band=?", (int(band),)).fetchone()
            return max(int(r[0]) if r else 0, int(self._mem_cursor.get(int(band), 0)))
        finally:
            conn.close()

    def _set_band_cursor(self, band, rowid):
        if rowid is None:
            return
        if self._is_guest():
            self._mem_cursor[int(band)] = max(int(rowid), int(self._mem_cursor.get(int(band), 0)))
            return
        conn = self._uconn()
        try:
            conn.execute("INSERT OR IGNORE INTO band_cursor (band, last_rowid) VALUES (?, 0)", (int(band),))
            conn.execute("UPDATE band_cursor SET last_rowid = MAX(last_rowid, ?) WHERE band=?",
                         (int(rowid), int(band)))
            conn.commit()
        finally:
            conn.close()

    # ---- plan-driven loading ------------------------------------------------
    def _bands_in_window(self, lo, hi):
        b_lo = min(2900, max(400, (int(lo) // 100) * 100))
        b_hi = min(2900, max(400, (int(hi) // 100) * 100))
        return list(range(b_lo, b_hi + 1, 100))

    def _band_path(self, src, band):
        if src["mode"] == "full_bundle":
            return os.path.join(src["path"], TRACK_FOR_BAND[int(band)], "band_%d.db" % int(band))
        return src["path"]

    def _count_sig(self, sig):
        return len([p for p in self._ram_buffer if p.get("_sig") == sig])

    def _evict_for(self, sig, want):
        """Keep the whole window <= BUFFER_TARGET: drop oldest items of OTHER signatures first."""
        while len(self._ram_buffer) + want > self.BUFFER_TARGET:
            victim = next((i for i, p in enumerate(self._ram_buffer) if p.get("_sig") != sig), None)
            if victim is None:
                break
            self._ram_buffer.pop(victim)

    def _ensure_buffer(self, sig, src, lo, hi, strict_theme, prefer, sequential, band):
        if self._count_sig(sig) > self.BUFFER_LOW_WATER:
            return
        self._evict_for(sig, 12)
        need = min(12, self.BUFFER_TARGET - len(self._ram_buffer))
        if need <= 0:
            return
        exclude = set(p["puzzle_id"] for p in self._ram_buffer)
        batch = []
        if sequential and band:
            # sequential order must not be broken by items buffered for OTHER selections
            exclude = set(p["puzzle_id"] for p in self._ram_buffer if p.get("_sig") == sig)
            start = self._get_band_cursor(band)
            for p in self._ram_buffer:
                if p.get("_sig") == sig and p.get("_rid"):
                    start = max(start, p["_rid"])
            batch = self._query_one_db(self._band_path(src, band), max(lo, band), min(hi, band + 99),
                                       None, need, exclude, after_rowid=start)
            for p in batch:
                p["_band"] = band
        else:
            bands = self._bands_in_window(lo, hi) if src["mode"] == "full_bundle" else [None]
            random.shuffle(bands)
            per = max(2, -(-need // max(1, len(bands))))
            for b in bands:
                if len(batch) >= need:
                    break
                path = self._band_path(src, b) if b is not None else src["path"]
                blo, bhi = (max(lo, b), min(hi, b + 99)) if b is not None else (lo, hi)
                part = self._query_one_db(path, blo, bhi, strict_theme, min(per, need - len(batch)),
                                          exclude, prefer_themes=prefer)
                for p in part:
                    exclude.add(p["puzzle_id"])
                batch.extend(part)
        for p in batch:
            p["_sig"] = sig
            p["_seq"] = bool(sequential and band)
        self._ram_buffer.extend(batch)

    def _first_for_sig(self, sig):
        for p in self._ram_buffer:
            if p.get("_sig") == sig:
                return p
        return None

    def _try_window(self, tag, src, bucket, lo, hi, strict_theme, prefer, sequential, band, manual):
        sig = (tag, bucket, strict_theme or "", tuple(prefer or ()), int(lo) // 50, int(hi) // 50,
               bool(sequential), int(band or 0), bool(manual))
        self._ensure_buffer(sig, src, int(lo), int(hi), strict_theme, prefer, sequential, band)
        return self._first_for_sig(sig)

    def _fetch_review(self, item):
        pid = item.get("puzzle_id")
        src = self.resolve_puzzle_source()
        if src["mode"] == "missing":
            return None
        try:
            band = int(item.get("band") or 0)
        except Exception:
            band = 0
        paths = []
        if band and src["mode"] == "full_bundle" and band in TRACK_FOR_BAND:
            paths.append(self._band_path(src, band))
        elif src["mode"] == "starter_pack":
            paths.append(src["path"])
        for p in paths:
            if os.path.isfile(p):
                conn = self._open_ro(p)
                try:
                    r = conn.execute("SELECT puzzle_id, fen, moves, rating, popularity, themes FROM puzzles "
                                     "WHERE puzzle_id = ?", (pid,)).fetchone()
                finally:
                    conn.close()
                if r:
                    return dict(r)
        return self._fetch_by_id(pid)

    def _legacy_plan(self, snap, manual):
        base = int(snap["rating"])
        return {"bucket": "legacy", "manual": bool(manual), "rated": not manual,
                "why_picked": "Standard difficulty ladder near your rating.",
                "target_elo": base, "elo_min": base - 75, "elo_max": base + 75,
                "band": min(2900, max(400, (base // 100) * 100)), "themes": [], "review": None,
                "sequential": False, "exclude_solved": True, "state": "normal", "slot": None}

    def _manual_selection(self, mode, track, theme, band, manual_rated):
        is_manual = (mode in ("manual", "practice", "track", "manual_rated")
                     or bool(track) or bool(theme and theme != "all") or bool(band))
        if not is_manual:
            return None
        return {"track": track or None, "band": band or None,
                "theme": theme if (theme and theme != "all") else None,
                "rated": bool(manual_rated) or mode == "manual_rated"}

    def _plan_meta(self, plan, note=""):
        return {
            "bucket": plan.get("bucket"), "why_picked": plan.get("why_picked", "") + (" " + note if note else ""),
            "manual": bool(plan.get("manual")), "rated": bool(plan.get("rated", True)),
            "target_elo": plan.get("target_elo"), "elo_min": plan.get("elo_min"), "elo_max": plan.get("elo_max"),
            "band": plan.get("band"), "track": plan.get("track"), "themes": list(plan.get("themes") or []),
            "sequential": bool(plan.get("sequential")), "exclude_solved": bool(plan.get("exclude_solved", True)),
            "slot": plan.get("slot"), "state": plan.get("state"), "due_reviews": plan.get("due_reviews", 0),
            "fallback_note": note,
        }

    def _serve_plan(self, plan, snap, mode):
        """Honor every plan field. Manual plans are strictly filtered (no fallback)."""
        src = self.resolve_puzzle_source()
        if src["mode"] == "missing":
            return None, self._plan_meta(plan)
        bucket = plan.get("bucket")
        manual = bool(plan.get("manual"))

        if bucket == "review" and plan.get("review"):
            raw = self._fetch_review(plan["review"])
            if raw:
                return raw, self._plan_meta(plan)

        lo, hi = int(plan["elo_min"]), int(plan["elo_max"])
        themes = [t for t in (plan.get("themes") or []) if t]
        sequential = bool(plan.get("sequential"))
        band = plan.get("band")
        strict = themes[0] if (themes and bucket in ("weakness", "manual", "legacy")) else None
        prefer = themes if bucket == "boss" else None
        if bucket == "review":            # review item missing on disk -> behave like band mastery
            sequential, strict, prefer, note0 = True, None, None, "(review item unavailable)"
            lo, hi = int(band or lo), int(band or lo) + 99
        else:
            note0 = ""

        tiers = [("t0", lo, hi, strict, prefer, sequential, band, note0)]
        if not manual:
            tiers += [
                ("t1", lo - 100, hi + 100, strict, prefer, False, None, "(window widened)"),
                ("t2", lo - 100, hi + 100, None, None, False, None, "(theme relaxed)"),
                ("t3", int(snap["rating"]) - 250, int(snap["rating"]) + 250, None, None, False, None,
                 "(fallback near rating)"),
            ]
        for tag, tlo, thi, tstrict, tprefer, tseq, tband, note in tiers:
            tlo, thi = max(400, tlo), min(3200, thi)
            item = self._try_window(tag, src, bucket, tlo, thi, tstrict, tprefer, tseq, tband, manual)
            if item:
                return item, self._plan_meta(plan, note)
        meta = self._plan_meta(plan)
        if manual:
            meta["no_match"] = "No unseen puzzles match your manual selection."
        return None, meta

    # ---- legacy path (rush / survival) --------------------------------------
    def _refill_buffer_if_needed(self, base_rating, theme, track=None):
        key = (int(base_rating) // 100, theme or "all", track or "")
        sig = ("legacy",) + key
        self._buffer_key = key
        if self._count_sig(sig) > self.BUFFER_LOW_WATER:
            return
        self._evict_for(sig, 12)
        need = min(12, self.BUFFER_TARGET - len(self._ram_buffer))
        if need <= 0:
            return
        src = self.resolve_puzzle_source()
        if src["mode"] == "missing":
            return
        if track and track in TRACKS:
            t_lo, t_hi = TRACKS[track]["min"], TRACKS[track]["max"]
            eff_base = base_rating if (t_lo <= base_rating <= t_hi) else t_lo
        else:
            eff_base = base_rating
        exclude = set(p["puzzle_id"] for p in self._ram_buffer)
        newly = []
        for band, quota in self._bands_for_stretch_range(eff_base):
            if len(newly) >= need:
                break
            take = min(quota, need - len(newly))
            path = self._band_path(src, band)
            for p in self._query_one_db(path, band, band + 99, theme, take, exclude):
                exclude.add(p["puzzle_id"])
                p["_sig"] = sig
                newly.append(p)
        self._ram_buffer.extend(newly)

    def _remember(self, raw):
        self._recent[raw["puzzle_id"]] = raw
        while len(self._recent) > 12:
            self._recent.popitem(last=False)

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

    def get_next_puzzle(self, mode="rated", track=None, theme=None, rush_step=0, band=None, manual_rated=False):
        prof = self.get_profile()
        self.last_plan_meta = None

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
                    raw = dict(row)
                    self._remember(raw)
                    return self._format_puzzle_for_ui(raw, mode="daily")

        if mode == "mistakes":
            uconn = self._uconn()
            try:
                m_row = uconn.execute("SELECT puzzle_id FROM missed_puzzles ORDER BY last_failed_at ASC LIMIT 1").fetchone()
            finally:
                uconn.close()
            if m_row:
                raw = self._fetch_by_id(m_row["puzzle_id"])
                if raw:
                    self._remember(raw)
                    return self._format_puzzle_for_ui(raw, mode="mistakes")

        if mode in ("rush_3m", "rush_5m", "survival"):
            target = min(2900, 500 + int(rush_step) * 85)
            self._refill_buffer_if_needed(target, theme or "all", track=None)
            sig = ("legacy", int(target) // 100, theme or "all", "")
            raw = self._first_for_sig(sig)
            if not raw:
                return None
            self._remember(raw)
            return self._format_puzzle_for_ui(raw, mode=mode)

        # ---- Auto / Manual rated-style modes: driven by the Brain's plan ----
        snap = self._tracker_rating()
        manual = self._manual_selection(mode, track, theme, band, manual_rated)
        plan = None
        try:
            from adaptive_chess_algorithm import recommend_next_puzzle_plan
            plan = recommend_next_puzzle_plan(snap["rating"], rd=snap["rd"], manual=manual)
        except Exception:
            plan = None
        if not plan or plan.get("bucket") is None:
            plan = self._legacy_plan(snap, manual)
        raw, meta = self._serve_plan(plan, snap, mode)
        self.last_plan_meta = meta
        if not raw:
            return None
        self._remember(raw)
        out = self._format_puzzle_for_ui(raw, mode=mode)
        out["algo"] = meta
        out["why_picked"] = meta.get("why_picked", "")
        return out

    def _fetch_by_id(self, puzzle_id):
        hit = self._recent.get(puzzle_id)
        if hit is not None:
            return hit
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
        for p in self._ram_buffer:
            if p["puzzle_id"] == puzzle_id and p.get("_seq") and p.get("_rid") and p.get("_band"):
                self._set_band_cursor(p["_band"], p["_rid"])   # sequential progress (no-op in Guest)
                break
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
            if not self._is_guest():          # Guest mode: zero writes
                uconn = self._uconn()
                try:
                    uconn.execute("INSERT OR IGNORE INTO missed_puzzles (puzzle_id, fail_count, last_failed_at) "
                                  "VALUES (?, 0, datetime('now'))", (puzzle_id,))
                    uconn.execute("UPDATE missed_puzzles SET fail_count = fail_count + 1, "
                                  "last_failed_at = datetime('now') WHERE puzzle_id = ?", (puzzle_id,))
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
        """XP / coins / streaks only. The puzzle rating (Glicko-2) is owned by
        puzzle_progress_and_elo.py and is never recomputed here. Guest mode = zero writes."""
        snap = self._tracker_rating()
        if self._is_guest():
            prof = self._raw_profile()
            return {
                "old_elo": snap["elo"], "new_elo": snap["elo"], "elo_delta": 0,
                "xp_gain": 0, "coin_gain": 0, "level": prof.get("level", 1),
                "coins": prof.get("coins", 0), "streak": prof.get("current_streak", 0),
                "daily_streak": prof.get("daily_streak", 0), "guest_mode": True,
            }
        conn = self._uconn()
        try:
            prof = dict(conn.execute("SELECT * FROM user_profile WHERE user_id = 'local_player'").fetchone())
            old_elo = snap["elo"]
            new_elo = snap["elo"]
            delta = 0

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
                "INSERT OR IGNORE INTO leaderboard_entries (user_id, username, puzzle_elo, weekly_xp, best_rush, badge, is_friend) "
                "VALUES ('local_player', ?, ?, 0, ?, ?, 1)",
                (prof["username"], new_elo, prof["best_rush_3m"], prof["active_badge"]),
            )
            conn.execute(
                "UPDATE leaderboard_entries SET puzzle_elo = ?, weekly_xp = weekly_xp + ? WHERE user_id = 'local_player'",
                (new_elo, xp_gain),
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
        finally:
            conn.close()
        snap = self._tracker_rating()           # Glicko-2 puzzle rating is the single source of truth
        prof["puzzle_elo"] = snap["elo"]
        prof["rating"] = round(snap["rating"], 1)
        prof["rd"] = round(snap["rd"], 1)
        prof["provisional"] = snap["provisional"]
        return prof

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
