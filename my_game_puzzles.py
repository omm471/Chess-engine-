# -*- coding: utf-8 -*-
"""Johnny Chess: Save & practice Blunder, Mistake, Miss & Inaccuracy puzzles from user's own played games (Python 3.7+ safe)."""
import os
import re
import sqlite3
import hashlib
import datetime
from flask import jsonify, request

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "my_game_puzzles.db")

_CAT_MAP = {
    "blunder": "Blunder",
    "mistake": "Mistake",
    "miss": "Miss",
    "missed_win": "Miss",
    "missed win": "Miss",
    "inaccuracy": "Inaccuracy",
}


def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def _extract_best_from_text(txt):
    if not txt:
        return ""
    m = re.search(r"Best\s+(?:was|move(?:\s+was)?)\s+([O0]-[O0](?:-[O0])?|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?[+#]?)", str(txt))
    if m:
        return m.group(1).strip().rstrip(".,;:")
    return ""


def init_db():
    c = _conn()
    try:
        c.execute(
            """CREATE TABLE IF NOT EXISTS my_game_puzzles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_sig TEXT NOT NULL,
                opponent TEXT NOT NULL,
                opponent_elo INTEGER DEFAULT 0,
                player_color TEXT DEFAULT 'white',
                result TEXT DEFAULT '',
                played_at TEXT DEFAULT '',
                move_number INTEGER DEFAULT 1,
                category TEXT NOT NULL,
                fen TEXT NOT NULL,
                played_san TEXT DEFAULT '',
                played_uci TEXT DEFAULT '',
                best_san TEXT DEFAULT '',
                best_uci TEXT DEFAULT '',
                motif TEXT DEFAULT '',
                explanation TEXT DEFAULT '',
                solved INTEGER DEFAULT 0,
                created_ts INTEGER DEFAULT 0
            )"""
        )
        c.execute("CREATE INDEX IF NOT EXISTS idx_mgp_sig ON my_game_puzzles(game_sig)")
        # Backfill missing best_san from explanation for existing rows
        rows = c.execute("SELECT id, explanation FROM my_game_puzzles WHERE (best_san IS NULL OR best_san='') AND explanation != ''").fetchall()
        for r in rows:
            bs = _extract_best_from_text(r["explanation"])
            if bs:
                c.execute("UPDATE my_game_puzzles SET best_san=? WHERE id=?", (bs, r["id"]))
        c.commit()
    finally:
        c.close()


def _norm_cat(mv):
    for k in ("class", "label", "classification", "key", "tag", "category", "type"):
        v = mv.get(k)
        if v:
            low = str(v).strip().lower()
            if low in _CAT_MAP:
                return _CAT_MAP[low]
            for ck, label in _CAT_MAP.items():
                if ck in low:
                    return label
    return ""


def _move_color(mv, req_mv, idx):
    for src in (mv, req_mv):
        if not isinstance(src, dict):
            continue
        col = src.get("color") or src.get("side") or src.get("turn")
        if col:
            s = str(col).strip().lower()
            if s.startswith("w"):
                return "white"
            if s.startswith("b"):
                return "black"
    return "white" if (idx % 2 == 0) else "black"


def save_from_classify_result(req_data, resp_data):
    """Extract Blunder, Mistake, Miss & Inaccuracy moves of the human player and save as playable puzzles."""
    if not isinstance(req_data, dict) or not isinstance(resp_data, dict):
        return 0
    if not req_data.get("log_serious"):
        return 0
    algo_log = resp_data.get("algo_log") or {}
    if isinstance(algo_log, dict) and algo_log.get("skipped") == "guest_mode":
        return 0

    p_color = str(req_data.get("player_color") or "").strip().lower()
    if p_color.startswith("w"):
        p_color = "white"
    elif p_color.startswith("b"):
        p_color = "black"
    else:
        return 0

    req_moves = req_data.get("moves") if isinstance(req_data.get("moves"), list) else []
    resp_moves = None
    for key in ("moves", "classifications", "results", "move_list", "analysis"):
        val = resp_data.get(key)
        if isinstance(val, list) and val:
            resp_moves = val
            break
    if not resp_moves:
        return 0

    opp_elo = int(req_data.get("opponent_elo") or (req_data.get("black_elo") if p_color == "white" else req_data.get("white_elo")) or 0)
    opp_name = str(req_data.get("opponent_name") or "").strip()
    if not opp_name:
        opp_name = "Bot (" + str(opp_elo) + " ELO)" if opp_elo else "Bot"
    elif opp_elo and str(opp_elo) not in opp_name:
        opp_name = opp_name + " (" + str(opp_elo) + " ELO)"

    result = str(req_data.get("result") or "")
    now_dt = datetime.datetime.now()
    played_at = now_dt.strftime("%d %b %Y • %I:%M %p")
    ts_now = int(now_dt.timestamp())

    sig_seed = p_color + "|" + opp_name + "|" + result + "|" + "|".join(
        str((m.get("san") or m.get("move") or m.get("uci") or "") if isinstance(m, dict) else m)
        for m in req_moves[:12]
    )
    game_sig = hashlib.sha1(sig_seed.encode("utf-8", errors="ignore")).hexdigest()[:16]

    init_db()
    c = _conn()
    saved = 0
    try:
        for i, mv in enumerate(resp_moves):
            if not isinstance(mv, dict):
                continue
            rmv = req_moves[i] if i < len(req_moves) and isinstance(req_moves[i], dict) else {}
            if _move_color(mv, rmv, i) != p_color:
                continue
            cat = _norm_cat(mv)
            if not cat:
                continue

            fen = (
                mv.get("fen_before")
                or rmv.get("fen_before")
                or mv.get("before_fen")
                or rmv.get("before_fen")
                or mv.get("fen")
                or rmv.get("fen")
                or ""
            )
            if not fen:
                continue

            played_san = str(
                mv.get("san") or mv.get("move_san") or mv.get("played_san") or mv.get("move")
                or rmv.get("san") or rmv.get("move_san") or rmv.get("move") or ""
            ).strip()
            played_uci = str(mv.get("uci") or rmv.get("uci") or "").strip()
            expl = str(mv.get("reason") or mv.get("explanation") or mv.get("comment") or mv.get("coach_note") or "").strip()
            best_san = str(mv.get("best_san") or mv.get("best_move") or mv.get("best") or "").strip()
            if not best_san:
                best_san = _extract_best_from_text(expl)
            best_uci = str(mv.get("best_uci") or mv.get("best_move_uci") or "").strip()
            motif = str(mv.get("motif") or mv.get("theme") or mv.get("concept") or "").strip()
            move_num = int(mv.get("move_number") or mv.get("move_no") or (i // 2) + 1)

            cur = c.execute(
                "SELECT id FROM my_game_puzzles WHERE game_sig=? AND move_number=? AND fen=?",
                (game_sig, move_num, fen),
            )
            if cur.fetchone():
                continue

            c.execute(
                """INSERT INTO my_game_puzzles
                   (game_sig, opponent, opponent_elo, player_color, result, played_at,
                    move_number, category, fen, played_san, played_uci, best_san, best_uci,
                    motif, explanation, solved, created_ts)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?)""",
                (
                    game_sig, opp_name, opp_elo, p_color, result, played_at,
                    move_num, cat, fen, played_san, played_uci, best_san, best_uci,
                    motif, expl, ts_now,
                ),
            )
            saved += 1
        c.commit()
    finally:
        c.close()
    return saved


def get_folders():
    init_db()
    c = _conn()
    try:
        rows = c.execute(
            "SELECT * FROM my_game_puzzles ORDER BY created_ts DESC, move_number ASC"
        ).fetchall()
    finally:
        c.close()

    by_sig = {}
    order = []
    for r in rows:
        sig = r["game_sig"]
        if sig not in by_sig:
            by_sig[sig] = {
                "game_sig": sig,
                "opponent": r["opponent"],
                "opponent_elo": r["opponent_elo"],
                "player_color": r["player_color"],
                "result": r["result"],
                "played_at": r["played_at"],
                "total": 0,
                "fixed": 0,
                "counts": {"Blunder": 0, "Mistake": 0, "Miss": 0, "Inaccuracy": 0},
                "items": [],
            }
            order.append(sig)
        f = by_sig[sig]
        f["total"] += 1
        if r["solved"]:
            f["fixed"] += 1
        cat = r["category"] or "Blunder"
        if cat in f["counts"]:
            f["counts"][cat] += 1
        bs = r["best_san"] or _extract_best_from_text(r["explanation"])
        f["items"].append({
            "id": r["id"],
            "opponent": r["opponent"],
            "player_color": r["player_color"],
            "move_number": r["move_number"],
            "category": cat,
            "fen": r["fen"],
            "played_san": r["played_san"],
            "played_uci": r["played_uci"],
            "best_san": bs,
            "best_uci": r["best_uci"],
            "motif": r["motif"],
            "explanation": r["explanation"],
            "solved": bool(r["solved"]),
        })
    return [by_sig[s] for s in order]


def register_my_game_puzzles_routes(app):
    init_db()

    @app.route("/api/puzzles/my_game_puzzles", methods=["GET"])
    def api_my_game_puzzles():
        return jsonify({"ok": True, "folders": get_folders()})

    @app.route("/api/puzzles/my_game_puzzles/mark_solved", methods=["POST"])
    def api_my_game_puzzles_mark_solved():
        data = request.get_json(silent=True) or {}
        pid = int(data.get("id") or 0)
        if pid > 0:
            c = _conn()
            try:
                c.execute("UPDATE my_game_puzzles SET solved=1 WHERE id=?", (pid,))
                c.commit()
            finally:
                c.close()
        return jsonify({"ok": True, "id": pid})

    @app.after_request
    def _mgp_after_classify(response):
        try:
            if request.path == "/classify_game" and response.status_code == 200 and response.is_json:
                req_j = request.get_json(silent=True) or {}
                resp_j = response.get_json(silent=True) or {}
                save_from_classify_result(req_j, resp_j)
        except Exception:
            pass
        return response
