# -*- coding: utf-8 -*-
"""Johnny Chess: Played-Game Puzzles (Blunder/Mistake/Miss/Inaccuracy), Coach Explanations & Auto-Resume Marathon Queue (Python 3.7+ safe)."""
import os
import re
import sqlite3
import hashlib
import datetime
from flask import jsonify, request

try:
    import chess
except Exception:
    chess = None

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "my_game_puzzles.db")

_CAT_MAP = {
    "blunder": "Blunder",
    "mistake": "Mistake",
    "miss": "Miss",
    "missed_win": "Miss",
    "missed win": "Miss",
    "inaccuracy": "Inaccuracy",
}

_PIECE_NAMES = {
    1: "Pawn",
    2: "Knight",
    3: "Bishop",
    4: "Rook",
    5: "Queen",
    6: "King",
}

_PIECE_VAL = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}


def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def _extract_best_from_text(txt):
    if not txt:
        return ""
    m = re.search(
        r"Best\s+(?:was|move(?:\s+was)?)\s+([O0]-[O0](?:-[O0])?|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?[+#]?)",
        str(txt),
    )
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
        c.execute("CREATE INDEX IF NOT EXISTS idx_mgp_solved ON my_game_puzzles(solved, id)")
        c.execute(
            """CREATE TABLE IF NOT EXISTS my_game_marathon_state (
                k TEXT PRIMARY KEY,
                v TEXT DEFAULT ''
            )"""
        )
        rows = c.execute(
            "SELECT id, explanation FROM my_game_puzzles WHERE (best_san IS NULL OR best_san='') AND explanation != ''"
        ).fetchall()
        for r in rows:
            bs = _extract_best_from_text(r["explanation"])
            if bs:
                c.execute("UPDATE my_game_puzzles SET best_san=? WHERE id=?", (bs, r["id"]))
        c.commit()
    finally:
        c.close()


def _get_state(c, key, default=""):
    row = c.execute("SELECT v FROM my_game_marathon_state WHERE k=?", (key,)).fetchone()
    return row["v"] if row else default


def _set_state(c, key, val):
    c.execute(
        "INSERT OR REPLACE INTO my_game_marathon_state (k, v) VALUES (?, ?)",
        (key, str(val)),
    )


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

    opp_elo = int(
        req_data.get("opponent_elo")
        or (req_data.get("black_elo") if p_color == "white" else req_data.get("white_elo"))
        or 0
    )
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

            prev_fen = ""
            if i > 0 and (i - 1) < len(req_moves) and isinstance(req_moves[i - 1], dict):
                prev_fen = str(req_moves[i - 1].get("fen") or req_moves[i - 1].get("fen_after") or "")
            cand_fens = [
                mv.get("fen_before"), rmv.get("fen_before"),
                mv.get("before_fen"), rmv.get("before_fen"),
                prev_fen,
                mv.get("fen"), rmv.get("fen"),
            ]
            want_turn = "w" if p_color == "white" else "b"
            fen = ""
            for cf in cand_fens:
                s = str(cf or "").strip()
                parts = s.split()
                if len(parts) >= 2 and parts[1] == want_turn:
                    fen = s
                    break
            if not fen:
                for cf in cand_fens:
                    s = str(cf or "").strip()
                    if s:
                        fen = s
                        break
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


def _row_to_item(r):
    bs = r["best_san"] or _extract_best_from_text(r["explanation"])
    return {
        "id": r["id"],
        "game_sig": r["game_sig"],
        "opponent": r["opponent"],
        "played_at": r["played_at"],
        "result": r["result"],
        "player_color": r["player_color"],
        "move_number": r["move_number"],
        "category": r["category"] or "Blunder",
        "fen": r["fen"],
        "played_san": r["played_san"],
        "played_uci": r["played_uci"],
        "best_san": bs,
        "best_uci": r["best_uci"],
        "motif": r["motif"],
        "explanation": r["explanation"],
        "solved": bool(r["solved"]),
    }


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
        f["items"].append(_row_to_item(r))
    return [by_sig[s] for s in order]


def get_marathon_stats():
    init_db()
    c = _conn()
    try:
        tot = c.execute("SELECT COUNT(*) FROM my_game_puzzles").fetchone()[0]
        fixed = c.execute("SELECT COUNT(*) FROM my_game_puzzles WHERE solved=1").fetchone()[0]
        games = c.execute("SELECT COUNT(DISTINCT game_sig) FROM my_game_puzzles").fetchone()[0]
        last_id = int(_get_state(c, "last_puzzle_id", "0") or 0)
        last_filter = _get_state(c, "last_filter", "unsolved") or "unsolved"
        # Compute resume index for unsolved queue & all queue
        unsolved_ids = [r[0] for r in c.execute("SELECT id FROM my_game_puzzles WHERE solved=0 ORDER BY id ASC").fetchall()]
        all_ids = [r[0] for r in c.execute("SELECT id FROM my_game_puzzles ORDER BY id ASC").fetchall()]
        resume_unsolved_idx = 0
        if last_id in unsolved_ids:
            resume_unsolved_idx = unsolved_ids.index(last_id)
        resume_all_idx = 0
        if last_id in all_ids:
            resume_all_idx = all_ids.index(last_id)
        return {
            "ok": True,
            "total": tot,
            "fixed": fixed,
            "remaining": max(0, tot - fixed),
            "games_count": games,
            "last_puzzle_id": last_id,
            "last_filter": last_filter,
            "resume_unsolved_idx": resume_unsolved_idx,
            "resume_all_idx": resume_all_idx,
        }
    finally:
        c.close()


def explain_best_move(fen, best_san, best_uci, played_san, category, raw_expl):
    """Build a clear, concrete coaching explanation of WHY best_san is the best move."""
    reasons = []
    threats = []
    if chess is None or not fen:
        return {
            "ok": True,
            "headline": "Why " + (best_san or "this move") + " is best",
            "reasons": [raw_expl or "Improves piece activity and avoids giving your opponent counterplay."],
            "threats": [],
            "played_note": ("In the game you played " + played_san + ".") if played_san else "",
        }

    try:
        board = chess.Board(fen)
        mover_color = board.turn
        opp_color = not mover_color

        move = None
        if best_uci:
            try:
                m = chess.Move.from_uci(best_uci)
                if m in board.legal_moves:
                    move = m
            except Exception:
                move = None
        if move is None and best_san:
            try:
                move = board.parse_san(best_san)
            except Exception:
                move = None
        if move is None:
            return {
                "ok": True,
                "headline": "Why " + (best_san or "this move") + " is best",
                "reasons": [raw_expl or "Maintains a stronger, safer position than the game move."],
                "threats": [],
                "played_note": ("In the game you played " + played_san + ".") if played_san else "",
            }

        san_clean = board.san(move)
        moved_piece = board.piece_at(move.from_square)
        p_name = _PIECE_NAMES.get(moved_piece.piece_type, "Piece") if moved_piece else "Piece"
        to_sq_name = chess.square_name(move.to_square)
        from_sq_name = chess.square_name(move.from_square)

        was_in_check = board.is_check()
        was_attacked = board.is_attacked_by(opp_color, move.from_square)
        was_defended = board.is_attacked_by(mover_color, move.from_square)
        captured_piece = board.piece_at(move.to_square) if board.is_capture(move) else None
        is_castle = board.is_castling(move)

        # Check threats on board BEFORE our move (e.g. opponent bishop/knight invading g4/b4/g5/b5)
        pre_opp_attacks = set()
        board_opp_turn = board.copy()
        board_opp_turn.turn = opp_color
        try:
            for om in board_opp_turn.legal_moves:
                if board_opp_turn.is_capture(om):
                    vp = board_opp_turn.piece_at(om.to_square)
                    if vp and _PIECE_VAL.get(vp.piece_type, 0) >= 3:
                        pre_opp_attacks.add((_PIECE_NAMES.get(vp.piece_type, "piece"), chess.square_name(om.to_square)))
        except Exception:
            pass

        # Apply best move
        after = board.copy()
        after.push(move)

        if after.is_checkmate():
            reasons.append("Delivers immediate Checkmate — ends the game on the spot!")
        elif after.is_check():
            reasons.append("Gives check with the " + p_name + " on " + to_sq_name + ", seizing the initiative and forcing the enemy King to react.")

        if move.promotion:
            prom_name = _PIECE_NAMES.get(move.promotion, "Queen")
            reasons.append("Promotes the pawn into a " + prom_name + ", winning decisive material.")

        if is_castle:
            reasons.append("Tucks your King safely behind pawns and activates your Rook toward the center.")

        if captured_piece:
            cap_name = _PIECE_NAMES.get(captured_piece.piece_type, "piece")
            opp_can_recap = after.is_attacked_by(opp_color, move.to_square)
            if not opp_can_recap:
                reasons.append("Captures opponent's undefended " + cap_name + " on " + to_sq_name + " for free material.")
            else:
                reasons.append("Wins the " + cap_name + " on " + to_sq_name + " in a favorable tactical trade.")

        if was_in_check:
            reasons.append("Gets your King safely out of check while keeping your pieces coordinated.")

        if was_attacked and moved_piece and moved_piece.piece_type != chess.PAWN:
            if not after.is_attacked_by(opp_color, move.to_square) or after.is_attacked_by(mover_color, move.to_square):
                reasons.append(
                    "Rescues your " + ("hanging " if not was_defended else "attacked ") + p_name +
                    " from " + from_sq_name + " to a safe square (" + to_sq_name + ")."
                )

        # Pawn prophylaxis / luft (like h3, a3, h6, a6 stopping Bg4/Ng4 pins & giving King escape)
        if moved_piece and moved_piece.piece_type == chess.PAWN and not captured_piece:
            ctrl = [chess.square_name(sq) for sq in after.attacks(move.to_square)]
            key_inv = [sq for sq in ctrl if sq in ("g4", "b4", "g5", "b5", "d5", "e5", "d4", "e4")]
            if to_sq_name in ("h3", "a3", "h6", "a6") and key_inv:
                reasons.append(
                    "Prophylactic move: takes away " + "/".join(key_inv) +
                    " so opponent's Bishop or Knight cannot jump in to pin or harass your pieces, and creates safe King luft (prevents back-rank mate)."
                )
            elif to_sq_name in ("d4", "e4", "d5", "e5", "c4", "c5"):
                reasons.append("Fights directly for central space on " + to_sq_name + " and opens lines for your pieces.")
            elif key_inv:
                reasons.append("Controls key squares (" + ", ".join(key_inv) + ") and restricts opponent's active piece play.")

        # Attacking enemy pieces after move (Fork / Double attack / Direct threat)
        attacked_targets = []
        for sq in after.attacks(move.to_square):
            tp = after.piece_at(sq)
            if tp and tp.color == opp_color and tp.piece_type != chess.PAWN:
                attacked_targets.append(_PIECE_NAMES.get(tp.piece_type, "Piece") + " on " + chess.square_name(sq))
        if len(attacked_targets) >= 2:
            threats.append("Double attack (Fork): threatens both " + " and ".join(attacked_targets[:2]) + ".")
        elif len(attacked_targets) == 1:
            threats.append("Threatens opponent's " + attacked_targets[0] + ", forcing them on the defensive.")

        # Check if our move defended a previously threatened valuable piece
        for vp_name, vp_sq in list(pre_opp_attacks)[:2]:
            sq_idx = chess.parse_square(vp_sq)
            cur_p = after.piece_at(sq_idx)
            if cur_p and cur_p.color == mover_color and after.is_attacked_by(mover_color, sq_idx):
                if not board.is_attacked_by(mover_color, sq_idx):
                    threats.append("Defends your " + vp_name + " on " + vp_sq + " against capture.")

        # Development / piece activity fallback
        if not reasons:
            from_rank = chess.square_rank(move.from_square)
            if moved_piece and moved_piece.piece_type in (chess.KNIGHT, chess.BISHOP) and from_rank in (0, 7):
                reasons.append("Develops your " + p_name + " to an active square (" + to_sq_name + "), improving piece coordination.")
            elif moved_piece and moved_piece.piece_type == chess.ROOK:
                reasons.append("Activates your Rook onto " + to_sq_name + " to control key files and support your attack.")
            elif moved_piece and moved_piece.piece_type == chess.QUEEN:
                reasons.append("Places your Queen on an active square (" + to_sq_name + ") to coordinate threats and keep control.")
            else:
                reasons.append("Keeps your pieces solid and improves board control compared to the game move.")

        # Clean played move note
        played_note = ""
        if played_san:
            played_note = "In your game you played " + played_san + " (" + (category or "Mistake") + "), which gave away advantage."
            if raw_expl and raw_expl.lower() not in ("best was " + san_clean.lower() + ".",):
                clean_raw = re.sub(r"\s*Best\s+was\s+[^.]+\.?", "", raw_expl, flags=re.I).strip()
                if clean_raw:
                    played_note = clean_raw

        return {
            "ok": True,
            "headline": "Why " + san_clean + " is the Best Move",
            "reasons": reasons[:3],
            "threats": threats[:2],
            "played_note": played_note,
            "after_fen": after.fen(),
        }
    except Exception:
        return {
            "ok": True,
            "headline": "Why " + (best_san or "this move") + " is best",
            "reasons": [raw_expl or "Strongest tactical & positional continuation in this position."],
            "threats": [],
            "played_note": "",
        }


def register_my_game_puzzles_routes(app):
    init_db()

    @app.route("/api/puzzles/my_game_puzzles", methods=["GET"])
    def api_my_game_puzzles():
        return jsonify({"ok": True, "folders": get_folders(), "marathon": get_marathon_stats()})

    @app.route("/api/puzzles/my_game_puzzles/mark_solved", methods=["POST"])
    def api_my_game_puzzles_mark_solved():
        data = request.get_json(silent=True) or {}
        pid = int(data.get("id") or 0)
        if pid > 0:
            c = _conn()
            try:
                c.execute("UPDATE my_game_puzzles SET solved=1 WHERE id=?", (pid,))
                _set_state(c, "last_puzzle_id", pid)
                c.commit()
            finally:
                c.close()
        return jsonify({"ok": True, "id": pid, "marathon": get_marathon_stats()})

    @app.route("/api/puzzles/my_game_puzzles/explain", methods=["POST"])
    def api_my_game_puzzles_explain():
        data = request.get_json(silent=True) or {}
        res = explain_best_move(
            data.get("fen", ""),
            data.get("best_san", ""),
            data.get("best_uci", ""),
            data.get("played_san", ""),
            data.get("category", ""),
            data.get("explanation", ""),
        )
        return jsonify(res)

    @app.route("/api/puzzles/my_game_puzzles/marathon/stats", methods=["GET"])
    def api_my_game_marathon_stats():
        return jsonify(get_marathon_stats())

    @app.route("/api/puzzles/my_game_puzzles/marathon/batch", methods=["GET"])
    def api_my_game_marathon_batch():
        init_db()
        filt = str(request.args.get("filter", "unsolved")).strip().lower()
        offset = max(0, int(request.args.get("offset", 0) or 0))
        limit = max(1, min(100, int(request.args.get("limit", 50) or 50)))
        c = _conn()
        try:
            where = "WHERE solved=0" if filt == "unsolved" else ""
            total_in_filter = c.execute("SELECT COUNT(*) FROM my_game_puzzles " + where).fetchone()[0]
            rows = c.execute(
                "SELECT * FROM my_game_puzzles " + where + " ORDER BY id ASC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
            items = [_row_to_item(r) for r in rows]
        finally:
            c.close()
        return jsonify({
            "ok": True,
            "filter": filt,
            "offset": offset,
            "limit": limit,
            "total": total_in_filter,
            "items": items,
            "marathon": get_marathon_stats(),
        })

    @app.route("/api/puzzles/my_game_puzzles/marathon/checkpoint", methods=["POST"])
    def api_my_game_marathon_checkpoint():
        data = request.get_json(silent=True) or {}
        pid = int(data.get("puzzle_id") or 0)
        filt = str(data.get("filter") or "unsolved").strip().lower()
        init_db()
        c = _conn()
        try:
            if pid > 0:
                _set_state(c, "last_puzzle_id", pid)
            _set_state(c, "last_filter", filt)
            c.commit()
        finally:
            c.close()
        return jsonify({"ok": True})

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
