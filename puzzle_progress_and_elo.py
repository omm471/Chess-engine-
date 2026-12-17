# -*- coding: utf-8 -*-
"""
Johnny Chess - Puzzle progress, counters and Glicko-2 puzzle rating (v7 / Phase 1)
Python 3.7+ stdlib + sqlite3 only.

IMPORTANT: this module only ever writes PUZZLE rating (user_puzzle_tracker.db and the
legacy puzzle_elo columns). It never touches the Main Game Elo store.
"""
import os, json, sqlite3, threading, time

_JC_WAL = {}


def _jc_connect():  # JC_P4_PHASE4: busy_timeout + WAL (once) for the tracker DB
    conn = sqlite3.connect(TRACKER_DB, timeout=10.0)
    try:
        conn.execute("PRAGMA busy_timeout=8000")
        if TRACKER_DB not in _JC_WAL:
            _r = conn.execute("PRAGMA journal_mode=WAL").fetchone()
            _JC_WAL[TRACKER_DB] = bool(_r and str(_r[0]).lower() == "wal")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA cache_size=-1024")
    except Exception:
        pass
    return conn
from adaptive_chess_algorithm import (
    get_play_mode, record_adaptive_puzzle, get_adaptive_summary,
    recommend_next_puzzle_plan, rate_puzzle_attempt, is_in_review_queue,
    expand_rd, PROVISIONAL_RD, RD_DEFAULT, RD_MIN, RD_MAX, VOL_DEFAULT, TAU_DEFAULT,
    GLICKO_DEFAULT_RATING,
)

try:
    from flask import request, jsonify
except ImportError:  # allows py_compile / unit tests without Flask installed
    request = None
    jsonify = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BUNDLE_DIR = os.path.join(BASE_DIR, "puzzles_bundle")
TRACKER_DB = os.path.join(BASE_DIR, "user_puzzle_tracker.db")
LEGACY_DB = os.path.join(BASE_DIR, "user_puzzle_progress.db")
TOTALS_CACHE = os.path.join(BUNDLE_DIR, "folder_totals_cache.json")

TRACK_META = [
    ("beginner",     "Beginner",     "400-999",     400,  999),
    ("intermediate", "Intermediate", "1000-1599",  1000, 1599),
    ("advanced",     "Advanced",     "1600-2199",  1600, 2199),
    ("master",       "Master",       "2200-2399",  2200, 2399),
    ("grandmaster",  "Grandmaster",  "2400-3200+", 2400, 4000),
]

_LOCK = threading.RLock()
_READY = {"path": None}
_LAST_PUZZLE = {"id": None, "rating": None, "mode": "rated", "track": None, "band": None,
                "themes": "", "loaded_ts": 0}
_FOLDER_TOTALS = None


def rating_to_track(rating):
    try:
        r = int(rating)
    except Exception:
        r = 1200
    for key, _lbl, _rng, lo, hi in TRACK_META:
        if lo <= r <= hi:
            return key
    return "grandmaster" if r >= 2400 else "beginner"


def rating_to_band(rating):
    try:
        r = int(rating)
    except Exception:
        r = 1200
    b = (r // 100) * 100
    return max(400, min(2900, b))


def _sync_legacy_elo(new_elo, streak):
    if not os.path.isfile(LEGACY_DB):
        return
    conn = None
    try:
        conn = sqlite3.connect(LEGACY_DB)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        for (tbl,) in cur.fetchall():
            cur.execute("PRAGMA table_info([%s])" % tbl)
            cols = [c[1] for c in cur.fetchall()]
            if "puzzle_elo" in cols:
                if "streak" in cols:
                    cur.execute("UPDATE [%s] SET puzzle_elo=?, streak=?" % tbl, (int(new_elo), int(streak)))
                else:
                    cur.execute("UPDATE [%s] SET puzzle_elo=?" % tbl, (int(new_elo),))
        conn.commit()
    except Exception:
        pass
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def _add_col(cur, table, col, decl):
    cur.execute("PRAGMA table_info(%s)" % table)
    if col in [c[1] for c in cur.fetchall()]:
        return False
    cur.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, col, decl))
    return True


def _init_db():
    if _READY["path"] == TRACKER_DB and os.path.isfile(TRACKER_DB):
        return
    with _LOCK:
        conn = _jc_connect()
        try:
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS solved_puzzles (
                    puzzle_id TEXT PRIMARY KEY,
                    track TEXT NOT NULL,
                    rating INTEGER NOT NULL,
                    band INTEGER NOT NULL DEFAULT 1200,
                    solved_at INTEGER NOT NULL
                )
            """)
            if _add_col(cur, "solved_puzzles", "band", "INTEGER NOT NULL DEFAULT 1200"):
                cur.execute("UPDATE solved_puzzles SET band = MAX(400, MIN(2900, (rating / 100) * 100))")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_solved_band ON solved_puzzles(band)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_solved_track ON solved_puzzles(track)")

            cur.execute("""
                CREATE TABLE IF NOT EXISTS user_rating_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    elo INTEGER NOT NULL DEFAULT 400,
                    best_elo INTEGER NOT NULL DEFAULT 400,
                    rated_count INTEGER NOT NULL DEFAULT 0,
                    solved_attempts INTEGER NOT NULL DEFAULT 0,
                    failed_attempts INTEGER NOT NULL DEFAULT 0,
                    streak INTEGER NOT NULL DEFAULT 0,
                    last_delta INTEGER NOT NULL DEFAULT 0,
                    points INTEGER NOT NULL DEFAULT 0
                )
            """)
            _add_col(cur, "user_rating_state", "last_delta", "INTEGER NOT NULL DEFAULT 0")
            _add_col(cur, "user_rating_state", "points", "INTEGER NOT NULL DEFAULT 0")

            # ---- Glicko-2 migration (existing Elo history is preserved) ----
            added_rd = _add_col(cur, "user_rating_state", "rd", "REAL NOT NULL DEFAULT 115.0")
            _add_col(cur, "user_rating_state", "volatility", "REAL NOT NULL DEFAULT 0.06")
            _add_col(cur, "user_rating_state", "tau", "REAL NOT NULL DEFAULT 0.5")
            _add_col(cur, "user_rating_state", "last_rated_ts", "INTEGER NOT NULL DEFAULT 0")
            _add_col(cur, "user_rating_state", "rating_f", "REAL NOT NULL DEFAULT 400.0")

            cur.execute("INSERT OR IGNORE INTO user_rating_state (id, elo, best_elo, points) VALUES (1, 400, 400, 0)")
            if added_rd:
                # Experienced users start with a tighter RD than brand-new players
                cur.execute("""UPDATE user_rating_state SET
                               rating_f = elo * 1.0,
                               rd = MAX(60.0, MIN(250.0, 250.0 - 4.0 * rated_count)),
                               last_rated_ts = ?""", (int(time.time()),))
            conn.commit()
        finally:
            conn.close()
        _READY["path"] = TRACKER_DB


def _count_db_rows(db_path):
    conn = None
    try:
        conn = sqlite3.connect("file:%s?mode=ro" % db_path, uri=True)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        tables = [r[0] for r in cur.fetchall()]
        tbl = "puzzles" if "puzzles" in tables else (tables[0] if tables else None)
        if not tbl:
            return 0
        cur.execute("SELECT COUNT(*) FROM [%s]" % tbl)
        row = cur.fetchone()
        return int(row[0]) if row else 0
    except Exception:
        return 0
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def get_folder_totals(force_refresh=False):
    global _FOLDER_TOTALS
    if _FOLDER_TOTALS is not None and not force_refresh:
        return _FOLDER_TOTALS

    with _LOCK:
        if _FOLDER_TOTALS is not None and not force_refresh:
            return _FOLDER_TOTALS

        if not force_refresh and os.path.isfile(TOTALS_CACHE):
            try:
                with open(TOTALS_CACHE, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                if isinstance(cached, dict) and cached.get("v") == 4 and cached.get("total", 0) > 0:
                    _FOLDER_TOTALS = cached
                    return _FOLDER_TOTALS
            except Exception:
                pass

        track_counts = {k: 0 for k, _, _, _, _ in TRACK_META}
        band_counts = {str(b): 0 for b in range(400, 3000, 100)}
        used_manifest = False
        manifest_path = os.path.join(BUNDLE_DIR, "manifest.json")

        if os.path.isfile(manifest_path):
            try:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    mf = json.load(f)
                bands = mf.get("bands")
                if isinstance(bands, dict) and bands:
                    for b_str, info in bands.items():
                        c = int(info.get("count", 0)) if isinstance(info, dict) else 0
                        if c > 0:
                            b_val = rating_to_band(int(b_str))
                            band_counts[str(b_val)] = band_counts.get(str(b_val), 0) + c
                            track_counts[rating_to_track(b_val)] += c
                    if sum(track_counts.values()) > 0:
                        used_manifest = True
            except Exception:
                used_manifest = False

        if not used_manifest and os.path.isdir(BUNDLE_DIR):
            for root, _dirs, files in os.walk(BUNDLE_DIR):
                for fn in files:
                    if fn.startswith("band_") and fn.endswith(".db"):
                        try:
                            b_val = rating_to_band(int(fn.replace("band_", "").replace(".db", "")))
                        except Exception:
                            continue
                        n = _count_db_rows(os.path.join(root, fn))
                        band_counts[str(b_val)] = band_counts.get(str(b_val), 0) + n
                        track_counts[rating_to_track(b_val)] += n

        total_all = sum(track_counts.values())
        if total_all == 0:
            starter = os.path.join(BASE_DIR, "starter_pack.db")
            if os.path.isfile(starter):
                total_all = _count_db_rows(starter)

        result = {"v": 4, "tracks": track_counts, "bands": band_counts, "total": total_all}
        if total_all > 0 and os.path.isdir(BUNDLE_DIR):
            try:
                with open(TOTALS_CACHE, "w", encoding="utf-8") as f:
                    json.dump(result, f, indent=2)
            except Exception:
                pass

        _FOLDER_TOTALS = result
        return _FOLDER_TOTALS


# --------------------------------------------------------------------------
# Rating helpers (kept for backward compatibility with older callers)
# --------------------------------------------------------------------------
def get_k_factor(user_elo, rated_count):
    if rated_count < 30:
        return 40
    if user_elo >= 2200:
        return 20
    return 24


def compute_dynamic_elo(user_elo, puzzle_elo, solved, rated_count=30, hint_count=0):
    """Backward-compatible wrapper, now powered by Glicko-2. Returns (new_elo, delta, k)."""
    rd = max(60.0, min(250.0, 250.0 - 4.0 * int(rated_count or 0)))
    res = rate_puzzle_attempt(user_elo, rd, VOL_DEFAULT, solved, int(hint_count or 0),
                              puzzle_elo, TAU_DEFAULT, 0)
    new_elo = max(400, int(round(res["rating"])))
    return new_elo, res["delta"], get_k_factor(user_elo, rated_count)


def _read_rating_row(cur):
    cur.execute("""SELECT elo, best_elo, rated_count, solved_attempts, failed_attempts, streak,
                          last_delta, points, rating_f, rd, volatility, tau, last_rated_ts
                   FROM user_rating_state WHERE id=1""")
    return cur.fetchone()


def _effective_rd(rd, vol, last_ts, now=None):
    now = int(now if now is not None else time.time())
    idle = max(0.0, (now - int(last_ts)) / 86400.0) if last_ts else 0.0
    return expand_rd(rd, vol, idle)


# --------------------------------------------------------------------------
# Recording
# --------------------------------------------------------------------------
def set_puzzle_rating_seed(new_elo):
    _init_db()
    try:
        r = max(400, min(3000, int(round(float(new_elo)))))
    except Exception:
        r = 400
    now = int(time.time())
    with _LOCK:
        conn = _jc_connect()
        try:
            cur = conn.cursor()
            cur.execute("""
                UPDATE user_rating_state
                SET elo=?, best_elo=?, rating_f=?, rd=?, last_delta=0, last_rated_ts=?
                WHERE id=1
            """, (r, r, float(r), float(RD_DEFAULT), now))
            conn.commit()
        finally:
            conn.close()
    _sync_legacy_elo(r, 0)
    return {"elo": r, "rating": float(r), "rd": float(RD_DEFAULT), "provisional": True}


def record_puzzle_event(puzzle_id, puzzle_rating, solved, hint_count=0, is_manual=False,
                        themes='', time_sec=0, rated_manual=False):
    _init_db()
    if get_play_mode() == "guest":
        # GUEST: absolutely no writes. Everything below is read-only.
        return {
            "ok": True,
            "guest_mode": True,
            "puzzle_id": str(puzzle_id or ""),
            "solved": bool(solved),
            "delta": 0,
            "points_gain": 0,
            "stats": get_progress_stats(active_rating=puzzle_rating)
        }
    try:
        p_rating = int(puzzle_rating)
    except Exception:
        p_rating = int(_LAST_PUZZLE.get("rating") or 1200)
    hc = max(0, min(3, int(hint_count or 0)))
    solved = bool(solved)
    track = rating_to_track(p_rating)
    band = rating_to_band(p_rating)
    pid = str(puzzle_id or ("p_%d_%d" % (p_rating, int(time.time()))))

    _LAST_PUZZLE["id"] = pid
    _LAST_PUZZLE["rating"] = p_rating
    _LAST_PUZZLE["track"] = track
    _LAST_PUZZLE["band"] = band

    was_in_review = is_in_review_queue(pid)
    now = int(time.time())

    with _LOCK:
        conn = _jc_connect()
        try:
            cur = conn.cursor()
            already_solved = False
            if solved:
                cur.execute("SELECT 1 FROM solved_puzzles WHERE puzzle_id=?", (pid,))
                already_solved = cur.fetchone() is not None
                if not already_solved:
                    cur.execute(
                        "INSERT INTO solved_puzzles (puzzle_id, track, rating, band, solved_at) VALUES (?, ?, ?, ?, ?)",
                        (pid, track, p_rating, band, now)
                    )

            (elo, best_elo, rated_cnt, s_att, f_att, streak, _ld, pts,
             rating_f, rd, vol, tau, last_ts) = _read_rating_row(cur)
            old_elo = elo

            # Rated only when: auto mode (or opted-in manual), a first-time attempt,
            # and not a spaced-review replay (prevents Elo farming).
            rated_flag = (not is_manual or bool(rated_manual)) and (not already_solved) and (not was_in_review)
            delta, unrated, score, k_equiv = 0, False, None, get_k_factor(elo, rated_cnt)
            if rated_flag:
                res = rate_puzzle_attempt(rating_f, rd, vol, solved, hc, p_rating, tau, last_ts, now)
                unrated = res["unrated"]
                score = res["score"]
                delta = res["delta"]
                if not unrated:
                    rating_f, rd, vol = res["rating"], res["rd"], res["vol"]
                    last_ts = now
                    rated_cnt += 1
                    elo = int(round(rating_f))
                    best_elo = max(best_elo, elo)
            new_elo = elo

            pts_gain = 0
            if solved and not already_solved:
                s_att += 1
                streak += 1
                base_pts = 15 if hc == 0 else (8 if hc == 1 else 3)
                pts_gain = base_pts + min(25, streak * 2)
                pts += pts_gain
            elif not solved:
                f_att += 1
                streak = 0

            cur.execute("""
                UPDATE user_rating_state
                SET elo=?, best_elo=?, rated_count=?, solved_attempts=?, failed_attempts=?, streak=?,
                    last_delta=?, points=?, rating_f=?, rd=?, volatility=?, last_rated_ts=?
                WHERE id=1
            """, (new_elo, best_elo, rated_cnt, s_att, f_att, streak, delta, pts,
                  rating_f, rd, vol, last_ts))
            conn.commit()
        finally:
            conn.close()

    if rated_flag and not unrated:
        _sync_legacy_elo(new_elo, streak)

    # Brain learns from every serious attempt, except a pure replay of an already-solved puzzle.
    algo_res = {}
    if not (already_solved and solved and not was_in_review):
        try:
            if not themes and _LAST_PUZZLE.get("id") == pid:
                themes = _LAST_PUZZLE.get("themes") or ''
            algo_res = record_adaptive_puzzle(pid, p_rating, old_elo, new_elo, themes, solved, hc,
                                              time_sec, rated=rated_flag, manual=bool(is_manual),
                                              track=track, band=band, score=score)
        except Exception:
            algo_res = {}

    unrated_reason = None
    if not rated_flag:
        unrated_reason = ("manual_practice" if is_manual and not rated_manual else
                          "already_solved" if already_solved else
                          "review_attempt" if was_in_review else None)
    elif unrated:
        unrated_reason = "hint3_reveal"

    return {
        "ok": True,
        "guest_mode": False,
        "puzzle_id": pid,
        "track": track,
        "band": band,
        "puzzle_rating": p_rating,
        "solved": solved,
        "already_solved": already_solved,
        "hint_count": hc,
        "old_elo": old_elo,
        "new_elo": new_elo,
        "rating": round(rating_f, 1),
        "rd": round(_effective_rd(rd, vol, last_ts, now), 1),
        "volatility": round(vol, 5),
        "delta": delta,
        "score": score,
        "rated": bool(rated_flag and not unrated),
        "unrated_reason": unrated_reason,
        "points": pts,
        "points_gain": pts_gain,
        "streak": streak,
        "algo": algo_res,
        "stats": get_progress_stats(active_rating=p_rating)
    }


# --------------------------------------------------------------------------
# Stats (counters + Glicko state + brain summary)
# --------------------------------------------------------------------------
def get_progress_stats(active_track=None, active_band=None, active_rating=None):
    _init_db()
    totals = get_folder_totals()
    t_counts = totals.get("tracks", {})
    b_counts = totals.get("bands", {})
    total_all = int(totals.get("total", 0))

    conn = _jc_connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT track, COUNT(*) FROM solved_puzzles GROUP BY track")
        solved_by_track = {row[0]: int(row[1]) for row in cur.fetchall()}
        cur.execute("SELECT band, COUNT(*) FROM solved_puzzles GROUP BY band")
        solved_by_band = {str(row[0]): int(row[1]) for row in cur.fetchall()}
        cur.execute("SELECT COUNT(*) FROM solved_puzzles")
        total_solved = int(cur.fetchone()[0])
        (elo, best_elo, rated_cnt, s_att, f_att, streak, last_delta, pts,
         rating_f, rd, vol, tau, last_ts) = _read_rating_row(cur)
    finally:
        conn.close()

    now = int(time.time())
    rd_eff = _effective_rd(rd, vol, last_ts, now)   # read-only idle expansion

    tracks_list = []
    flat_bands = []
    for key, label, rng, lo, hi in TRACK_META:
        tot = int(t_counts.get(key, 0))
        sol = int(solved_by_track.get(key, 0))
        pct = round((sol * 100.0 / tot), 4) if tot > 0 else 0.0
        sub_bands = []
        for bv in range(lo, min(hi + 1, 3000), 100):
            bs = str(bv)
            btot = int(b_counts.get(bs, 0))
            bsol = int(solved_by_band.get(bs, 0))
            entry = {
                "band": bv,
                "label": "%d Elo" % bv,
                "solved": bsol,
                "total": btot,
                "pct": round((bsol * 100.0 / btot), 4) if btot > 0 else 0.0
            }
            flat_bands.append(entry)
            if btot > 0 or bsol > 0:
                sub_bands.append(entry)
        tracks_list.append({
            "key": key,
            "label": label,
            "range": rng,
            "solved": sol,
            "total": tot,
            "pct": pct,
            "bands": sub_bands
        })

    cur_p_rating = None
    for cand in (active_rating, active_band, _LAST_PUZZLE.get("rating"), elo):
        if cand is not None:
            try:
                v = int(cand)
                if 400 <= v <= 3500:
                    cur_p_rating = v
                    break
            except Exception:
                pass
    if cur_p_rating is None:
        cur_p_rating = elo

    act_band_val = rating_to_band(active_band if active_band else cur_p_rating)
    act_track_key = active_track if active_track in [x[0] for x in TRACK_META] else rating_to_track(cur_p_rating)
    act_track_obj = next((t for t in tracks_list if t["key"] == act_track_key), tracks_list[0])
    act_band_tot = int(b_counts.get(str(act_band_val), 0))
    act_band_sol = int(solved_by_band.get(str(act_band_val), 0))

    pv_win = rate_puzzle_attempt(rating_f, rd_eff, vol, True, 0, cur_p_rating, tau, 0, now)
    pv_loss = rate_puzzle_attempt(rating_f, rd_eff, vol, False, 0, cur_p_rating, tau, 0, now)
    win_delta, loss_delta = pv_win["delta"], pv_loss["delta"]
    k_now = int(abs(win_delta) + abs(loss_delta))   # win gain + loss cost ~ effective K

    algo = get_adaptive_summary(elo, rd=round(rd_eff, 1))

    return {
        "ok": True,
        "total_solved": total_solved,
        "puzzle_number": total_solved + 1,
        "total_puzzles": total_all,
        "total_pct": round((total_solved * 100.0 / total_all), 5) if total_all > 0 else 0.0,
        "elo": elo,
        "rating": round(rating_f, 1),
        "rd": round(rd_eff, 1),
        "volatility": round(vol, 5),
        "provisional": bool(rd_eff >= PROVISIONAL_RD),
        "best_elo": best_elo,
        "points": pts if pts > 0 else (total_solved * 15),
        "last_delta": last_delta,
        "k_factor": k_now,
        "rated_count": rated_cnt,
        "streak": streak,
        "solved_attempts": s_att,
        "failed_attempts": f_att,
        "current_puzzle_rating": cur_p_rating,
        "preview_win_delta": win_delta,
        "preview_loss_delta": loss_delta,
        "active_track": {
            "key": act_track_obj["key"],
            "label": act_track_obj["label"],
            "range": act_track_obj["range"],
            "solved": act_track_obj["solved"],
            "total": act_track_obj["total"],
            "pct": act_track_obj["pct"]
        },
        "active_band": {
            "band": act_band_val,
            "label": "%d Band" % act_band_val,
            "solved": act_band_sol,
            "total": act_band_tot,
            "pct": round((act_band_sol * 100.0 / act_band_tot), 4) if act_band_tot > 0 else 0.0
        },
        "tracks": tracks_list,
        "bands": flat_bands,
        "play_mode": algo.get("mode", get_play_mode()),
        "tilt_or_flow_state": algo.get("tilt_or_flow_state", "normal"),
        "due_reviews_count": algo.get("due_reviews_count", 0),
        "weak_topics": algo.get("weak_topics", []),
        "strong_topics": algo.get("strong_topics", []),
        "next_recommendation_reason": algo.get("next_recommendation_reason", ""),
        "algo": algo
    }


# --------------------------------------------------------------------------
# Flask hooks
# --------------------------------------------------------------------------
def _to_int(v, default=0):
    try:
        return int(v)
    except Exception:
        return default


def register_progress_and_elo_hooks(app):
    _init_db()

    @app.route("/api/puzzles/progress_stats", methods=["GET"])
    def api_puzzles_progress_stats():
        if request.args.get("refresh") == "1":
            get_folder_totals(force_refresh=True)
        at = request.args.get("active_track")
        ab = request.args.get("active_band")
        ar = request.args.get("active_rating")
        return jsonify(get_progress_stats(active_track=at, active_band=ab, active_rating=ar))

    @app.route("/api/puzzles/record_result", methods=["POST"])
    def api_puzzles_record_result():
        data = request.get_json(silent=True) or {}
        pid = data.get("puzzle_id") or _LAST_PUZZLE.get("id")
        rating = data.get("rating") or data.get("puzzle_rating") or _LAST_PUZZLE.get("rating")
        if not rating:
            return jsonify({"ok": False, "error": "Missing puzzle rating"}), 400
        solved = bool(data.get("solved", False))
        hint_count = _to_int(data.get("hint_count", 1 if data.get("hint_used") else 0))
        mode = str(data.get("mode", "rated")).lower()
        rated_manual = (mode == "manual_rated") or bool(data.get("rated_manual", False))
        is_manual = mode in ("manual", "practice", "track", "manual_rated") or bool(data.get("unrated", False))
        themes = data.get("themes", "")
        time_sec = _to_int(data.get("time_sec", 0))
        if str(pid) == str(_LAST_PUZZLE.get("id")):
            if not themes:
                themes = _LAST_PUZZLE.get("themes", "")
            if time_sec <= 0 and _LAST_PUZZLE.get("loaded_ts"):
                gap = int(time.time()) - int(_LAST_PUZZLE["loaded_ts"])
                if 0 < gap <= 600:
                    time_sec = gap
        return jsonify(record_puzzle_event(pid, rating, solved, hint_count, is_manual,
                                           themes=themes, time_sec=time_sec,
                                           rated_manual=rated_manual))

    @app.route("/api/algo/plan", methods=["GET"])
    def api_algo_plan():
        _init_db()
        conn = _jc_connect()
        try:
            row = _read_rating_row(conn.cursor())
        finally:
            conn.close()
        rating_f, rd, vol, last_ts = row[8], row[9], row[10], row[12]
        manual = None
        m_track = request.args.get("manual_track")
        m_band = request.args.get("manual_band")
        m_theme = request.args.get("manual_theme")
        if m_track or m_band or m_theme:
            manual = {"track": m_track, "band": m_band, "theme": m_theme,
                      "rated": request.args.get("manual_rated") == "1"}
        plan = recommend_next_puzzle_plan(rating_f, rd=round(_effective_rd(rd, vol, last_ts), 1),
                                          manual=manual)
        return jsonify({"ok": True, "plan": plan})

    @app.after_request
    def _capture_loaded_puzzle_meta(response):
        # Only capture real fetched puzzle metadata (never blind-record 1500!)
        try:
            path = request.path or ""
            if not path.startswith("/api/puzzles/") or path in ("/api/puzzles/progress_stats", "/api/puzzles/record_result"):
                return response
            if response.status_code != 200 or not response.is_json:
                return response
            data = response.get_json(silent=True)
            if not isinstance(data, dict):
                return response
            puz = data.get("puzzle") if isinstance(data.get("puzzle"), dict) else data
            if isinstance(puz, dict) and (puz.get("fen") or puz.get("moves")):
                pid = puz.get("id") or puz.get("puzzle_id")
                prat = puz.get("rating") or puz.get("elo")
                if pid:
                    if str(pid) != str(_LAST_PUZZLE.get("id")):
                        _LAST_PUZZLE["loaded_ts"] = int(time.time())
                    _LAST_PUZZLE["id"] = str(pid)
                th = puz.get("themes")
                if th:
                    _LAST_PUZZLE["themes"] = " ".join(th) if isinstance(th, (list, tuple)) else str(th)
                if prat and str(prat).isdigit():
                    _LAST_PUZZLE["rating"] = int(prat)
                    _LAST_PUZZLE["track"] = rating_to_track(int(prat))
                    _LAST_PUZZLE["band"] = rating_to_band(int(prat))
        except Exception:
            pass
        return response

# JOHNNY_V6_ALGO_INTEGRATION
