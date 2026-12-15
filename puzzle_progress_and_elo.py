# -*- coding: utf-8 -*-
import os, json, math, sqlite3, threading, time
from flask import request, jsonify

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

_LOCK = threading.Lock()
_LAST_PUZZLE = {"id": None, "rating": 1500, "mode": "rated", "track": "intermediate", "band": 1500}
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
    if b < 400:
        return 400
    if b > 2900:
        return 2900
    return b


def _read_legacy_elo():
    if not os.path.isfile(LEGACY_DB):
        return None
    conn = None
    try:
        conn = sqlite3.connect("file:%s?mode=ro" % LEGACY_DB, uri=True)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        for (tbl,) in cur.fetchall():
            cur.execute("PRAGMA table_info([%s])" % tbl)
            cols = [c[1] for c in cur.fetchall()]
            for cname in ("puzzle_elo", "elo", "rating"):
                if cname in cols:
                    cur.execute("SELECT [%s] FROM [%s] LIMIT 1" % (cname, tbl))
                    row = cur.fetchone()
                    if row and row[0]:
                        return int(row[0])
    except Exception:
        pass
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass
    return None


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


def _init_db():
    conn = sqlite3.connect(TRACKER_DB)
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
        cur.execute("PRAGMA table_info(solved_puzzles)")
        sp_cols = [c[1] for c in cur.fetchall()]
        if "band" not in sp_cols:
            cur.execute("ALTER TABLE solved_puzzles ADD COLUMN band INTEGER NOT NULL DEFAULT 1200")
            cur.execute("UPDATE solved_puzzles SET band = MAX(400, MIN(2900, (rating / 100) * 100))")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_rating_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                elo INTEGER NOT NULL DEFAULT 1200,
                best_elo INTEGER NOT NULL DEFAULT 1200,
                rated_count INTEGER NOT NULL DEFAULT 0,
                solved_attempts INTEGER NOT NULL DEFAULT 0,
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                streak INTEGER NOT NULL DEFAULT 0,
                last_delta INTEGER NOT NULL DEFAULT 0
            )
        """)
        cur.execute("PRAGMA table_info(user_rating_state)")
        rs_cols = [c[1] for c in cur.fetchall()]
        if "last_delta" not in rs_cols:
            cur.execute("ALTER TABLE user_rating_state ADD COLUMN last_delta INTEGER NOT NULL DEFAULT 0")

        cur.execute("SELECT COUNT(*) FROM user_rating_state WHERE id=1")
        if cur.fetchone()[0] == 0:
            start_elo = _read_legacy_elo() or 1200
            cur.execute(
                "INSERT INTO user_rating_state (id, elo, best_elo) VALUES (1, ?, ?)",
                (start_elo, start_elo)
            )
        conn.commit()
    finally:
        conn.close()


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


def get_k_factor(user_elo, rated_count):
    if rated_count < 30:
        return 40
    if user_elo >= 2200:
        return 20
    return 24


def compute_dynamic_elo(user_elo, puzzle_elo, solved, rated_count=30, hint_used=False):
    k = get_k_factor(user_elo, rated_count)
    expected = 1.0 / (1.0 + (10.0 ** ((puzzle_elo - user_elo) / 400.0)))
    score = 1.0 if solved else 0.0
    delta = int(round(k * (score - expected)))
    if solved:
        if hint_used:
            delta = max(2, delta // 3)
        else:
            delta = max(3, delta)
    else:
        delta = min(-3, delta)
    new_elo = max(400, int(user_elo + delta))
    return new_elo, delta, k


def record_puzzle_event(puzzle_id, puzzle_rating, solved, hint_used=False, is_manual=False, client_elo=None):
    _init_db()
    p_rating = int(puzzle_rating or _LAST_PUZZLE.get("rating") or 1200)
    track = rating_to_track(p_rating)
    band = rating_to_band(p_rating)
    pid = str(puzzle_id or ("p_%d_%d" % (p_rating, int(time.time()))))

    with _LOCK:
        conn = sqlite3.connect(TRACKER_DB)
        try:
            cur = conn.cursor()
            if solved:
                cur.execute(
                    "INSERT OR IGNORE INTO solved_puzzles (puzzle_id, track, rating, band, solved_at) VALUES (?, ?, ?, ?, ?)",
                    (pid, track, p_rating, band, int(time.time()))
                )

            cur.execute("SELECT elo, best_elo, rated_count, solved_attempts, failed_attempts, streak FROM user_rating_state WHERE id=1")
            elo, best_elo, rated_cnt, s_att, f_att, streak = cur.fetchone()

            # Align starting Elo with displayed UI Elo on first event so numbers stay consistent
            if rated_cnt == 0 and client_elo and 400 <= int(client_elo) <= 3500:
                elo = int(client_elo)
                best_elo = max(best_elo, elo)

            if is_manual:
                new_elo, delta, k = elo, 0, get_k_factor(elo, rated_cnt)
            else:
                new_elo, delta, k = compute_dynamic_elo(elo, p_rating, solved, rated_cnt, hint_used)
                rated_cnt += 1
                best_elo = max(best_elo, new_elo)

            if solved:
                s_att += 1
                streak += 1
            else:
                f_att += 1
                streak = 0

            cur.execute("""
                UPDATE user_rating_state
                SET elo=?, best_elo=?, rated_count=?, solved_attempts=?, failed_attempts=?, streak=?, last_delta=?
                WHERE id=1
            """, (new_elo, best_elo, rated_cnt, s_att, f_att, streak, delta))
            conn.commit()
        finally:
            conn.close()

    if not is_manual:
        _sync_legacy_elo(new_elo, streak)

    return {
        "ok": True,
        "puzzle_id": pid,
        "track": track,
        "band": band,
        "puzzle_rating": p_rating,
        "solved": bool(solved),
        "rated": not is_manual,
        "old_elo": elo,
        "new_elo": new_elo,
        "delta": delta,
        "k_factor": k,
        "streak": streak,
        "stats": get_progress_stats(active_track=track, active_band=band)
    }


def get_progress_stats(active_track=None, active_band=None):
    _init_db()
    totals = get_folder_totals()
    t_counts = totals.get("tracks", {})
    b_counts = totals.get("bands", {})
    total_all = int(totals.get("total", 0))

    conn = sqlite3.connect(TRACKER_DB)
    try:
        cur = conn.cursor()
        cur.execute("SELECT track, COUNT(*) FROM solved_puzzles GROUP BY track")
        solved_by_track = {row[0]: int(row[1]) for row in cur.fetchall()}
        cur.execute("SELECT band, COUNT(*) FROM solved_puzzles GROUP BY band")
        solved_by_band = {str(row[0]): int(row[1]) for row in cur.fetchall()}
        cur.execute("SELECT COUNT(*) FROM solved_puzzles")
        total_solved = int(cur.fetchone()[0])
        cur.execute("SELECT elo, best_elo, rated_count, solved_attempts, failed_attempts, streak, last_delta FROM user_rating_state WHERE id=1")
        elo, best_elo, rated_cnt, s_att, f_att, streak, last_delta = cur.fetchone()
    finally:
        conn.close()

    tracks_list = []
    for key, label, rng, lo, hi in TRACK_META:
        tot = int(t_counts.get(key, 0))
        sol = int(solved_by_track.get(key, 0))
        pct = round((sol * 100.0 / tot), 4) if tot > 0 else 0.0
        sub_bands = []
        for bv in range(lo, min(hi + 1, 3000), 100):
            bs = str(bv)
            btot = int(b_counts.get(bs, 0))
            bsol = int(solved_by_band.get(bs, 0))
            if btot > 0 or bsol > 0:
                sub_bands.append({
                    "band": bv,
                    "label": "%d Elo" % bv,
                    "solved": bsol,
                    "total": btot,
                    "pct": round((bsol * 100.0 / btot), 4) if btot > 0 else 0.0
                })
        tracks_list.append({
            "key": key,
            "label": label,
            "range": rng,
            "solved": sol,
            "total": tot,
            "pct": pct,
            "bands": sub_bands
        })

    cur_p_rating = int(_LAST_PUZZLE.get("rating") or elo)
    act_band_val = rating_to_band(active_band if active_band else cur_p_rating)
    act_track_key = active_track if active_track in [x[0] for x in TRACK_META] else rating_to_track(act_band_val)

    act_track_obj = next((t for t in tracks_list if t["key"] == act_track_key), tracks_list[0])
    act_band_tot = int(b_counts.get(str(act_band_val), 0))
    act_band_sol = int(solved_by_band.get(str(act_band_val), 0))

    k_now = get_k_factor(elo, rated_cnt)
    _, win_delta, _ = compute_dynamic_elo(elo, cur_p_rating, True, rated_cnt, False)
    _, loss_delta, _ = compute_dynamic_elo(elo, cur_p_rating, False, rated_cnt, False)

    return {
        "ok": True,
        "total_solved": total_solved,
        "total_puzzles": total_all,
        "total_pct": round((total_solved * 100.0 / total_all), 5) if total_all > 0 else 0.0,
        "elo": elo,
        "best_elo": best_elo,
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
        "tracks": tracks_list
    }


def register_progress_and_elo_hooks(app):
    _init_db()

    @app.route("/api/puzzles/progress_stats", methods=["GET"])
    def api_puzzles_progress_stats():
        if request.args.get("refresh") == "1":
            get_folder_totals(force_refresh=True)
        at = request.args.get("active_track")
        ab = request.args.get("active_band")
        return jsonify(get_progress_stats(active_track=at, active_band=ab))

    @app.route("/api/puzzles/record_result", methods=["POST"])
    def api_puzzles_record_result():
        data = request.get_json(silent=True) or {}
        pid = data.get("puzzle_id") or _LAST_PUZZLE.get("id")
        rating = data.get("rating") or data.get("puzzle_rating") or _LAST_PUZZLE.get("rating") or 1200
        solved = bool(data.get("solved", False))
        hint_used = bool(data.get("hint_used", False))
        mode = str(data.get("mode", "rated")).lower()
        is_manual = mode in ("manual", "practice", "track") or bool(data.get("unrated", False))
        client_elo = data.get("client_elo")
        return jsonify(record_puzzle_event(pid, rating, solved, hint_used, is_manual, client_elo=client_elo))

    @app.after_request
    def _track_puzzle_api_results(response):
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
                if pid or prat:
                    _LAST_PUZZLE["id"] = pid or _LAST_PUZZLE.get("id")
                    if prat:
                        _LAST_PUZZLE["rating"] = int(prat)
                        _LAST_PUZZLE["track"] = rating_to_track(int(prat))
                        _LAST_PUZZLE["band"] = rating_to_band(int(prat))
                    _LAST_PUZZLE["mode"] = request.args.get("mode", "rated")

            if request.method == "POST":
                req_d = request.get_json(silent=True) or {}
                st = str(data.get("status", "")).lower()
                rw = data.get("reward") if isinstance(data.get("reward"), dict) else None
                is_solved = bool(data.get("solved") or data.get("completed") or data.get("puzzle_solved") or st in ("solved", "complete", "completed") or (rw and rw.get("solved", True) and data.get("correct", True) and not data.get("next_move")))
                is_failed = bool(data.get("failed") or st in ("failed", "wrong", "incorrect") or (data.get("correct") is False))
                if is_solved or is_failed:
                    pid = req_d.get("puzzle_id") or req_d.get("id") or data.get("puzzle_id") or _LAST_PUZZLE.get("id")
                    prat = req_d.get("rating") or req_d.get("puzzle_rating") or data.get("rating") or _LAST_PUZZLE.get("rating") or 1200
                    hints = bool(req_d.get("hint_used") or req_d.get("hints_used") or data.get("hint_used"))
                    mode = str(req_d.get("mode") or _LAST_PUZZLE.get("mode") or "rated").lower()
                    is_manual = mode in ("manual", "practice", "track") or bool(req_d.get("unrated"))
                    record_puzzle_event(pid, prat, is_solved, hints, is_manual)
        except Exception:
            pass
        return response
