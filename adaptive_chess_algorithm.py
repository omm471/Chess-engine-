# -*- coding: utf-8 -*-
import os, sqlite3, threading, time
from flask import request, jsonify

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BRAIN_DB = os.path.join(BASE_DIR, "adaptive_player_brain.db")
_LOCK = threading.Lock()

THEME_LABELS = {
    "mateIn1": "Mate in 1",
    "mateIn2": "Mate in 2",
    "mateIn3": "Mate in 3+",
    "backRankMate": "Back-Rank Mate",
    "smotheredMate": "Smothered Mate",
    "fork": "Fork Tactics",
    "pin": "Pin & Skewer",
    "skewer": "Skewer",
    "sacrifice": "Sacrifice",
    "endgame": "Endgame",
    "rookEndgame": "Rook Endgame",
    "pawnEndgame": "Pawn Endgame",
    "discoveredAttack": "Discovered Attack",
    "deflection": "Deflection",
    "attraction": "Attraction",
    "hangingPiece": "Hanging Piece",
    "crushing": "Crushing Attack",
    "advantage": "Positional Advantage",
    "middlegame": "Middlegame Tactics",
    "opening": "Opening Traps",
    "general": "General Tactics",
}


def _init_brain():
    conn = sqlite3.connect(BRAIN_DB)
    try:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS algo_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                play_mode TEXT NOT NULL DEFAULT 'serious',
                win_streak INTEGER NOT NULL DEFAULT 0,
                loss_streak INTEGER NOT NULL DEFAULT 0,
                adaptive_offset INTEGER NOT NULL DEFAULT 0,
                total_serious_games INTEGER NOT NULL DEFAULT 0,
                updated_at INTEGER NOT NULL DEFAULT 0
            )
        """)
        cur.execute("INSERT OR IGNORE INTO algo_state (id, play_mode) VALUES (1, 'serious')")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS theme_mastery (
                theme TEXT PRIMARY KEY,
                attempts INTEGER NOT NULL DEFAULT 0,
                solved INTEGER NOT NULL DEFAULT 0,
                failed INTEGER NOT NULL DEFAULT 0,
                hints_1 INTEGER NOT NULL DEFAULT 0,
                hints_2 INTEGER NOT NULL DEFAULT 0,
                hints_3 INTEGER NOT NULL DEFAULT 0,
                total_time_sec INTEGER NOT NULL DEFAULT 0,
                mastery_score REAL NOT NULL DEFAULT 50.0,
                last_seen INTEGER NOT NULL DEFAULT 0
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS puzzle_telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                puzzle_id TEXT,
                puzzle_rating INTEGER,
                user_elo_before INTEGER,
                user_elo_after INTEGER,
                themes TEXT,
                solved INTEGER,
                hint_level INTEGER,
                time_sec INTEGER,
                created_at INTEGER
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS serious_games_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                result TEXT,
                opponent_elo INTEGER,
                moves_count INTEGER,
                blunders INTEGER DEFAULT 0,
                created_at INTEGER
            )
        """)
        conn.commit()
    finally:
        conn.close()


def get_play_mode():
    _init_brain()
    conn = sqlite3.connect(BRAIN_DB)
    try:
        cur = conn.cursor()
        cur.execute("SELECT play_mode FROM algo_state WHERE id=1")
        row = cur.fetchone()
        return row[0] if row and row[0] in ("serious", "guest") else "serious"
    finally:
        conn.close()


def set_play_mode(mode):
    _init_brain()
    m = "guest" if str(mode).lower() in ("guest", "casual", "unrated") else "serious"
    with _LOCK:
        conn = sqlite3.connect(BRAIN_DB)
        try:
            conn.execute("UPDATE algo_state SET play_mode=?, updated_at=? WHERE id=1", (m, int(time.time())))
            conn.commit()
        finally:
            conn.close()
    return m


def _normalize_themes(raw_themes):
    if not raw_themes:
        return ["general"]
    if isinstance(raw_themes, (list, tuple)):
        parts = [str(x).strip() for x in raw_themes if str(x).strip()]
    else:
        parts = [p.strip() for p in str(raw_themes).replace(",", " ").split() if p.strip()]
    cleaned = []
    for p in parts:
        # Match known keys case-insensitively
        matched = None
        for k in THEME_LABELS:
            if k.lower() == p.lower():
                matched = k
                break
        cleaned.append(matched or p)
    return cleaned[:4] if cleaned else ["general"]


def record_adaptive_puzzle(puzzle_id, puzzle_rating, user_elo_before, user_elo_after, themes_raw, solved, hint_level=0, time_sec=0):
    _init_brain()
    if get_play_mode() == "guest":
        return {"recorded": False, "mode": "guest"}

    themes = _normalize_themes(themes_raw)
    hl = max(0, min(3, int(hint_level or 0)))
    tsec = max(1, min(600, int(time_sec or 1)))
    now = int(time.time())

    with _LOCK:
        conn = sqlite3.connect(BRAIN_DB)
        try:
            cur = conn.cursor()
            cur.execute("SELECT win_streak, loss_streak, adaptive_offset FROM algo_state WHERE id=1")
            w_str, l_str, offset = cur.fetchone()

            if solved and hl <= 1:
                w_str += 1
                l_str = 0
                # Consecutive clean wins step up puzzle difficulty automatically
                step = 35 if w_str < 3 else (55 if w_str < 6 else 75)
                offset = min(220, offset + step)
            elif solved and hl >= 2:
                # Solved with piece/arrow hint -> keep difficulty steady, slight dip on full arrow
                w_str = 0
                offset = max(-180, offset - (20 if hl == 3 else 0))
            else:
                w_str = 0
                l_str += 1
                offset = max(-220, offset - (45 if l_str < 2 else 65))

            cur.execute(
                "UPDATE algo_state SET win_streak=?, loss_streak=?, adaptive_offset=?, updated_at=? WHERE id=1",
                (w_str, l_str, offset, now)
            )

            cur.execute("""
                INSERT INTO puzzle_telemetry
                (puzzle_id, puzzle_rating, user_elo_before, user_elo_after, themes, solved, hint_level, time_sec, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(puzzle_id or ""), int(puzzle_rating or 1200),
                int(user_elo_before or 1200), int(user_elo_after or 1200),
                ",".join(themes), 1 if solved else 0, hl, tsec, now
            ))

            for th in themes:
                cur.execute("SELECT attempts, solved, failed, hints_1, hints_2, hints_3, total_time_sec FROM theme_mastery WHERE theme=?", (th,))
                row = cur.fetchone()
                if row:
                    att, sol, fai, h1, h2, h3, ttot = row
                else:
                    att, sol, fai, h1, h2, h3, ttot = 0, 0, 0, 0, 0, 0, 0
                att += 1
                if solved:
                    sol += 1
                else:
                    fai += 1
                if hl == 1:
                    h1 += 1
                elif hl == 2:
                    h2 += 1
                elif hl >= 3:
                    h3 += 1
                ttot += tsec
                # Mastery formula: win rate minus hint dependency penalty
                win_rate = (sol * 100.0) / max(1, att)
                hint_pen = ((h1 * 6) + (h2 * 15) + (h3 * 28)) / max(1, att)
                mastery = round(max(5.0, min(100.0, win_rate - hint_pen)), 1)
                cur.execute("""
                    INSERT INTO theme_mastery (theme, attempts, solved, failed, hints_1, hints_2, hints_3, total_time_sec, mastery_score, last_seen)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(theme) DO UPDATE SET
                        attempts=excluded.attempts, solved=excluded.solved, failed=excluded.failed,
                        hints_1=excluded.hints_1, hints_2=excluded.hints_2, hints_3=excluded.hints_3,
                        total_time_sec=excluded.total_time_sec, mastery_score=excluded.mastery_score,
                        last_seen=excluded.last_seen
                """, (th, att, sol, fai, h1, h2, h3, ttot, mastery, now))

            conn.commit()
        finally:
            conn.close()

    return {"recorded": True, "mode": "serious", "adaptive_offset": offset, "win_streak": w_str}


def get_adaptive_summary(current_puzzle_elo=1200):
    _init_brain()
    conn = sqlite3.connect(BRAIN_DB)
    try:
        cur = conn.cursor()
        cur.execute("SELECT play_mode, win_streak, loss_streak, adaptive_offset, total_serious_games FROM algo_state WHERE id=1")
        mode, w_str, l_str, offset, sg_cnt = cur.fetchone()

        cur.execute("""
            SELECT theme, attempts, solved, failed, hints_1, hints_2, hints_3, total_time_sec, mastery_score
            FROM theme_mastery
            ORDER BY mastery_score ASC, attempts DESC
        """)
        rows = cur.fetchall()
    finally:
        conn.close()

    topics = []
    for th, att, sol, fai, h1, h2, h3, ttot, mscore in rows:
        topics.append({
            "key": th,
            "label": THEME_LABELS.get(th, th.replace("_", " ").title()),
            "attempts": att,
            "solved": sol,
            "failed": fai,
            "hints_total": h1 + h2 + h3,
            "hint_breakdown": {"text": h1, "piece": h2, "arrow": h3},
            "avg_sec": round(ttot / max(1, att), 1),
            "mastery": mscore,
        })

    weak_topics = [t for t in topics if t["mastery"] < 70.0][:3]
    strong_topics = sorted([t for t in topics if t["mastery"] >= 70.0], key=lambda x: -x["mastery"])[:3]
    target_elo = max(400, min(3000, int(current_puzzle_elo) + int(offset)))

    if mode == "guest":
        advice = "Guest / Casual Mode active — algorithm is paused. Your history, weaknesses, and Elo are completely untouched."
    elif w_str >= 3:
        advice = "Hot streak (%d clean wins)! Stepping difficulty up toward %d Elo." % (w_str, target_elo)
    elif l_str >= 2:
        advice = "Tough run detected. Easing target to %d Elo to rebuild rhythm." % target_elo
    elif weak_topics:
        advice = "Focus area: %s (%d%% mastery). Algorithm will prioritize similar tactics." % (weak_topics[0]["label"], int(weak_topics[0]["mastery"]))
    else:
        advice = "Learning your style — solve a few rated puzzles to calibrate weak topics & target Elo."

    return {
        "mode": mode,
        "win_streak": w_str,
        "loss_streak": l_str,
        "adaptive_offset": offset,
        "target_next_elo": target_elo,
        "serious_games_logged": sg_cnt,
        "advice": advice,
        "weak_topics": weak_topics,
        "strong_topics": strong_topics,
        "all_topics": topics,
    }


def register_adaptive_algorithm_routes(app):
    _init_brain()

    @app.route("/api/algo/mode", methods=["GET", "POST"])
    def api_algo_mode():
        if request.method == "POST":
            data = request.get_json(silent=True) or {}
            new_m = set_play_mode(data.get("mode", "serious"))
            return jsonify({"ok": True, "mode": new_m})
        return jsonify({"ok": True, "mode": get_play_mode()})

    @app.route("/api/algo/log_game", methods=["POST"])
    def api_algo_log_game():
        if get_play_mode() == "guest":
            return jsonify({"ok": True, "recorded": False, "mode": "guest"})
        data = request.get_json(silent=True) or {}
        with _LOCK:
            conn = sqlite3.connect(BRAIN_DB)
            try:
                conn.execute(
                    "INSERT INTO serious_games_log (result, opponent_elo, moves_count, blunders, created_at) VALUES (?, ?, ?, ?, ?)",
                    (str(data.get("result", "played")), int(data.get("opponent_elo", 1200)), int(data.get("moves", 0)), int(data.get("blunders", 0)), int(time.time()))
                )
                conn.execute("UPDATE algo_state SET total_serious_games = total_serious_games + 1, updated_at=? WHERE id=1", (int(time.time()),))
                conn.commit()
            finally:
                conn.close()
        return jsonify({"ok": True, "recorded": True, "mode": "serious"})
