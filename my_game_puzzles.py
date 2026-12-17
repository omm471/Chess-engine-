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


_INIT_DONE = {}
_WAL_READY = {}
DEFAULT_FOLDER_GAMES = 80  # JC_P4_PHASE4: bounded payload; older games live in the Marathon queue


def _safe_int(v, default=0):
    try:
        return int(float(v))
    except Exception:
        return default


def _truthy(v):
    return str(v if v is not None else "").strip().lower() not in ("", "0", "false", "no", "off", "none", "null")


def _conn():
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        c.execute("PRAGMA busy_timeout=8000")
        if DB_PATH not in _WAL_READY:
            row = c.execute("PRAGMA journal_mode=WAL").fetchone()
            _WAL_READY[DB_PATH] = bool(row and str(row[0]).lower() == "wal")
        c.execute("PRAGMA synchronous=NORMAL")
        c.execute("PRAGMA cache_size=-1024")
    except Exception:
        pass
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
    if _INIT_DONE.get(DB_PATH) and os.path.isfile(DB_PATH):
        return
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
        # JC_P4: collapse legacy duplicates (keep earliest row, keep solved flag), then enforce uniqueness
        dup = c.execute(
            "SELECT 1 FROM my_game_puzzles GROUP BY game_sig, move_number, fen HAVING COUNT(*) > 1 LIMIT 1"
        ).fetchone()
        if dup:
            c.execute(
                "UPDATE my_game_puzzles SET solved=1 WHERE id IN ("
                "SELECT MIN(id) FROM my_game_puzzles GROUP BY game_sig, move_number, fen HAVING MAX(solved)=1)"
            )
            c.execute(
                "DELETE FROM my_game_puzzles WHERE id NOT IN ("
                "SELECT MIN(id) FROM my_game_puzzles GROUP BY game_sig, move_number, fen)"
            )
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_mgp_uniq ON my_game_puzzles(game_sig, move_number, fen)")
        cols = [r[1] for r in c.execute("PRAGMA table_info(my_game_puzzles)").fetchall()]
        for col_name in ("fen_before_opp", "opp_move_uci", "opp_move_san"):
            if col_name not in cols:
                c.execute("ALTER TABLE my_game_puzzles ADD COLUMN " + col_name + " TEXT DEFAULT ''")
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
        _INIT_DONE[DB_PATH] = True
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



def _extract_move_fields(mv, rmv):
    san = ""
    uci = ""
    for src in (mv, rmv):
        if not isinstance(src, dict):
            continue
        if not san:
            for k in ("san", "move_san", "played_san", "move"):
                v = str(src.get(k) or "").strip()
                if v and not re.match(r"^[a-h][1-8][a-h][1-8][qrbn]?$", v):
                    san = v
                    break
        if not uci:
            for k in ("uci", "move_uci", "played_uci"):
                v = str(src.get(k) or "").strip()
                if re.match(r"^[a-h][1-8][a-h][1-8][qrbn]?$", v):
                    uci = v
                    break
            if not uci and src.get("from") and src.get("to"):
                uci = str(src.get("from")) + str(src.get("to")) + str(src.get("promotion") or "")
            if not uci:
                v = str(src.get("move") or "").strip()
                if re.match(r"^[a-h][1-8][a-h][1-8][qrbn]?$", v):
                    uci = v
    return san, uci


def _resolve_opp_setup_move(req_moves, resp_moves, idx, target_fen, opp_turn_char):
    """Find (fen_before_opp, opp_move_uci, opp_move_san) for the opponent's move right before idx."""
    if idx <= 0:
        return "", "", ""
    p_mv = resp_moves[idx - 1] if (idx - 1) < len(resp_moves) and isinstance(resp_moves[idx - 1], dict) else {}
    p_rmv = req_moves[idx - 1] if (idx - 1) < len(req_moves) and isinstance(req_moves[idx - 1], dict) else {}
    opp_san, opp_uci = _extract_move_fields(p_mv, p_rmv)

    prev2_fen = ""
    if idx >= 2 and (idx - 2) < len(req_moves) and isinstance(req_moves[idx - 2], dict):
        prev2_fen = str(req_moves[idx - 2].get("fen") or req_moves[idx - 2].get("fen_after") or "")

    cands = [
        p_mv.get("fen_before"), p_rmv.get("fen_before"),
        p_mv.get("before_fen"), p_rmv.get("before_fen"),
        prev2_fen,
        p_mv.get("fen"), p_rmv.get("fen"),
    ]
    if idx == 1 and chess is not None:
        cands.append(chess.STARTING_FEN)

    fen_before_opp = ""
    for cf in cands:
        s = str(cf or "").strip()
        parts = s.split()
        if len(parts) >= 2 and parts[1] == opp_turn_char:
            fen_before_opp = s
            break

    if chess is not None and fen_before_opp:
        try:
            b = chess.Board(fen_before_opp)
            m = None
            if opp_uci:
                try:
                    cand_m = chess.Move.from_uci(opp_uci)
                    if cand_m in b.legal_moves:
                        m = cand_m
                except Exception:
                    m = None
            if m is None and opp_san:
                try:
                    m = b.parse_san(opp_san)
                except Exception:
                    m = None
            # Fallback: find the single legal move from fen_before_opp whose board matches target_fen!
            if m is None and target_fen:
                t_pos = target_fen.split()[0]
                for lm in b.legal_moves:
                    b.push(lm)
                    if b.board_fen() == t_pos:
                        m = lm
                        b.pop()
                        break
                    b.pop()
            if m is not None:
                opp_san = b.san(m)
                opp_uci = m.uci()
                return fen_before_opp, opp_uci, opp_san
        except Exception:
            pass

    if chess is None and fen_before_opp and (opp_uci or opp_san):
        return fen_before_opp, opp_uci, opp_san
    return "", "", ""


def save_from_classify_result(req_data, resp_data):
    """Extract Blunder, Mistake, Miss & Inaccuracy moves of the human player and save as playable puzzles."""
    if not isinstance(req_data, dict) or not isinstance(resp_data, dict):
        return 0
    if not _truthy(req_data.get("log_serious")):
        return 0
    algo_log = resp_data.get("algo_log")
    # JC_P4 GUEST ISOLATION: only a game the Serious-mode Brain really accepted may create puzzles.
    # (guest_mode, disabled_by_client, already_logged, post_failed, hook_error, missing log... => nothing saved)
    if not isinstance(algo_log, dict) or algo_log.get("skipped") or algo_log.get("ok") is not True:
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

    opp_elo = _safe_int(
        req_data.get("opponent_elo")
        or (req_data.get("black_elo") if p_color == "white" else req_data.get("white_elo"))
        or 0, 0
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
        for m in req_moves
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
            move_num = _safe_int(mv.get("move_number") or mv.get("move_no") or (i // 2) + 1, (i // 2) + 1)

            opp_fen, opp_uci, opp_san = "", "", ""
            try:
                opp_fen, opp_uci, opp_san = _resolve_opp_setup_move(
                    req_moves, resp_moves, i, fen, "b" if p_color == "white" else "w")
            except Exception:
                pass

            _ins = c.execute(
                """INSERT OR IGNORE INTO my_game_puzzles
                   (game_sig, opponent, opponent_elo, player_color, result, played_at,
                    move_number, category, fen, played_san, played_uci, best_san, best_uci,
                    motif, explanation, solved, created_ts, fen_before_opp, opp_move_uci, opp_move_san)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?,?,?,?)""",
                (
                    game_sig, opp_name, opp_elo, p_color, result, played_at,
                    move_num, cat, fen, played_san, played_uci, best_san, best_uci,
                    motif, expl, ts_now, opp_fen, opp_uci, opp_san,
                ),
            )
            if _ins.rowcount and _ins.rowcount > 0:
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
        "fen_before_opp": r["fen_before_opp"] if "fen_before_opp" in r.keys() else "",
        "opp_move_uci": r["opp_move_uci"] if "opp_move_uci" in r.keys() else "",
        "opp_move_san": r["opp_move_san"] if "opp_move_san" in r.keys() else "",
        "played_san": r["played_san"],
        "played_uci": r["played_uci"],
        "best_san": bs,
        "best_uci": r["best_uci"],
        "motif": r["motif"],
        "explanation": r["explanation"],
        "solved": bool(r["solved"]),
    }


def _folders_query(limit_games=None, offset_games=0):
    """Returns (folders, total_games). limit_games=None => all games (legacy behaviour)."""
    init_db()
    c = _conn()
    try:
        total_games = c.execute("SELECT COUNT(DISTINCT game_sig) FROM my_game_puzzles").fetchone()[0]
        if limit_games is None:
            sigs = [r[0] for r in c.execute(
                "SELECT game_sig FROM my_game_puzzles GROUP BY game_sig ORDER BY MAX(created_ts) DESC, MAX(id) DESC"
            ).fetchall()]
        else:
            lim = max(1, min(400, _safe_int(limit_games, DEFAULT_FOLDER_GAMES)))
            off = max(0, _safe_int(offset_games, 0))
            sigs = [r[0] for r in c.execute(
                "SELECT game_sig FROM my_game_puzzles GROUP BY game_sig "
                "ORDER BY MAX(created_ts) DESC, MAX(id) DESC LIMIT ? OFFSET ?", (lim, off)
            ).fetchall()]
        rows = []
        for k in range(0, len(sigs), 400):
            part = sigs[k:k + 400]
            rows.extend(c.execute(
                "SELECT * FROM my_game_puzzles WHERE game_sig IN (%s) ORDER BY created_ts DESC, move_number ASC, id ASC"
                % ",".join("?" * len(part)), part
            ).fetchall())
    finally:
        c.close()

    by_sig = {}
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
        f = by_sig[sig]
        f["total"] += 1
        if r["solved"]:
            f["fixed"] += 1
        cat = r["category"] or "Blunder"
        if cat in f["counts"]:
            f["counts"][cat] += 1
        f["items"].append(_row_to_item(r))
    return [by_sig[s] for s in sigs if s in by_sig], total_games


def get_folders(limit_games=None, offset_games=0):
    return _folders_query(limit_games, offset_games)[0]


def get_marathon_stats():
    init_db()
    c = _conn()
    try:
        tot, fixed, games = c.execute(
            "SELECT COUNT(*), COALESCE(SUM(CASE WHEN solved=1 THEN 1 ELSE 0 END),0), COUNT(DISTINCT game_sig) FROM my_game_puzzles"
        ).fetchone()
        last_id = _safe_int(_get_state(c, "last_puzzle_id", "0") or 0, 0)
        last_filter = _get_state(c, "last_filter", "unsolved") or "unsolved"
        # JC_P4: O(log n) SQL counts instead of loading every id into RAM
        resume_unsolved_idx = 0
        resume_all_idx = 0
        lrow = c.execute("SELECT solved FROM my_game_puzzles WHERE id=?", (last_id,)).fetchone() if last_id > 0 else None
        if lrow is not None:
            resume_all_idx = c.execute("SELECT COUNT(*) FROM my_game_puzzles WHERE id < ?", (last_id,)).fetchone()[0]
            if not lrow["solved"]:
                resume_unsolved_idx = c.execute(
                    "SELECT COUNT(*) FROM my_game_puzzles WHERE solved=0 AND id < ?", (last_id,)).fetchone()[0]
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
    """Build a concrete, position-specific coaching explanation of WHY best_san is best vs played_san."""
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
        p_val = _PIECE_VAL.get(moved_piece.piece_type, 0) if moved_piece else 0
        to_sq = move.to_square
        from_sq = move.from_square
        to_sq_name = chess.square_name(to_sq)
        from_sq_name = chess.square_name(from_sq)

        was_in_check = board.is_check()
        was_attacked = board.is_attacked_by(opp_color, from_sq)
        was_defended = board.is_attacked_by(mover_color, from_sq)
        captured_piece = board.piece_at(to_sq) if board.is_capture(move) else None
        is_castle = board.is_castling(move)

        # Find enemy's immediate threats BEFORE our move (null-move scan)
        opp_threat_targets = []
        opp_has_mate1 = False
        if not was_in_check:
            b_null = board.copy()
            b_null.turn = opp_color
            b_null.ep_square = None
            try:
                for om in b_null.legal_moves:
                    if b_null.gives_check(om):
                        b_tmp = b_null.copy()
                        b_tmp.push(om)
                        if b_tmp.is_checkmate():
                            opp_has_mate1 = True
                            break
                    if b_null.is_capture(om):
                        vp = b_null.piece_at(om.to_square)
                        ap = b_null.piece_at(om.from_square)
                        if vp and ap:
                            v_val = _PIECE_VAL.get(vp.piece_type, 0)
                            a_val = _PIECE_VAL.get(ap.piece_type, 0)
                            v_def = b_null.is_attacked_by(mover_color, om.to_square)
                            if (v_val >= 3 and not v_def) or (v_val > a_val and v_val >= 3):
                                opp_threat_targets.append((om.to_square, _PIECE_NAMES.get(vp.piece_type, "Piece"), chess.square_name(om.to_square), v_val))
            except Exception:
                pass

        # Apply best move
        after = board.copy()
        after.push(move)

        # 1. Checkmate / Check / Promotion / Castling
        if after.is_checkmate():
            reasons.append("Delivers immediate Checkmate — ends the game on the spot!")
        elif after.is_check():
            reasons.append("Gives check with the " + p_name + " on " + to_sq_name + ", seizing the initiative and forcing the enemy King to react.")

        if move.promotion:
            reasons.append("Promotes the pawn into a " + _PIECE_NAMES.get(move.promotion, "Queen") + ", winning decisive material.")

        if is_castle:
            reasons.append("Tucks your King safely behind pawns and activates your Rook toward the center.")

        # 2. Captures
        if captured_piece:
            cap_name = _PIECE_NAMES.get(captured_piece.piece_type, "piece")
            opp_can_recap = after.is_attacked_by(opp_color, to_sq)
            if not opp_can_recap:
                reasons.append("Captures opponent's undefended " + cap_name + " on " + to_sq_name + " for free material.")
            else:
                reasons.append("Wins the " + cap_name + " on " + to_sq_name + " in a favorable tactical exchange.")

        # 3. Escaping check or rescuing an attacked/trapped piece
        if was_in_check:
            reasons.append("Gets your King safely out of check while keeping your pieces coordinated.")

        if was_attacked and moved_piece and moved_piece.piece_type != chess.PAWN:
            safe_now = (not after.is_attacked_by(opp_color, to_sq)) or after.is_attacked_by(mover_color, to_sq)
            if safe_now:
                reasons.append(
                    "Rescues your " + ("hanging " if not was_defended else "attacked ") + p_name +
                    " from " + from_sq_name + " to a safe square (" + to_sq_name + ")."
                )

        # 4. Stops immediate mate or defends a threatened/undefended friendly piece
        if opp_has_mate1:
            still_mate = False
            for om in after.legal_moves:
                if after.gives_check(om):
                    b2 = after.copy()
                    b2.push(om)
                    if b2.is_checkmate():
                        still_mate = True
                        break
            if not still_mate:
                reasons.append("Stops opponent's immediate checkmate threat and secures your King.")

        # Check which friendly pieces are now newly defended by our moved piece
        newly_defended = []
        for sq in after.attacks(to_sq):
            fp = after.piece_at(sq)
            if fp and fp.color == mover_color and fp.piece_type != chess.KING:
                f_val = _PIECE_VAL.get(fp.piece_type, 0)
                if f_val >= 1:
                    was_f_def = board.is_attacked_by(mover_color, sq)
                    is_f_att = after.is_attacked_by(opp_color, sq)
                    if is_f_att or (not was_f_def and f_val >= 3):
                        newly_defended.append((f_val, _PIECE_NAMES.get(fp.piece_type, "Piece") + " on " + chess.square_name(sq)))
        newly_defended.sort(key=lambda x: -x[0])
        if newly_defended:
            names = [x[1] for x in newly_defended[:2]]
            reasons.append("Directly protects your " + " and ".join(names) + ", eliminating tactical weaknesses.")

        # Check if we saved one of opp_threat_targets by blocking or defending
        for t_sq, t_name, t_sq_name, _tv in sorted(opp_threat_targets, key=lambda x: -x[3])[:2]:
            if t_sq == from_sq:
                continue
            cur_p = after.piece_at(t_sq)
            if cur_p and cur_p.color == mover_color:
                if (not after.is_attacked_by(opp_color, t_sq)) or (after.is_attacked_by(mover_color, t_sq) and not board.is_attacked_by(mover_color, t_sq)):
                    msg_def = "Neutralizes opponent's threat against your " + t_name + " on " + t_sq_name + "."
                    if msg_def not in reasons:
                        reasons.append(msg_def)
                    break

        # 5. Pawn prophylaxis / central space
        if moved_piece and moved_piece.piece_type == chess.PAWN and not captured_piece:
            ctrl = [chess.square_name(sq) for sq in after.attacks(to_sq)]
            key_inv = [sq for sq in ctrl if sq in ("g4", "b4", "g5", "b5", "d5", "e5", "d4", "e4")]
            if to_sq_name in ("h3", "a3", "h6", "a6") and key_inv:
                reasons.append(
                    "Prophylactic move: takes away " + "/".join(key_inv) +
                    " so opponent's Bishop/Knight cannot jump in to pin, and gives your King safe luft."
                )
            elif to_sq_name in ("d4", "e4", "d5", "e5", "c4", "c5"):
                reasons.append("Fights for central space on " + to_sq_name + " and opens diagonals for your pieces.")

        # 6. Open/semi-open file, back-rank defense, or repositioning
        if moved_piece and moved_piece.piece_type in (chess.QUEEN, chess.ROOK):
            f_idx = chess.square_file(to_sq)
            friendly_pawns_on_file = any(
                after.piece_at(chess.square(f_idx, rk)) == chess.Piece(chess.PAWN, mover_color)
                for rk in range(8)
            )
            file_letter = chess.FILE_NAMES[f_idx]
            if not friendly_pawns_on_file:
                reasons.append("Takes control of the open " + file_letter + "-file with your " + p_name + " to pressure opponent's camp and guard key entry squares.")

        # 7. Active threats created (Fork / Direct attack / X-ray)
        attacked_targets = []
        for sq in after.attacks(to_sq):
            tp = after.piece_at(sq)
            if tp and tp.color == opp_color and tp.piece_type != chess.PAWN:
                attacked_targets.append((_PIECE_VAL.get(tp.piece_type, 0), _PIECE_NAMES.get(tp.piece_type, "Piece") + " on " + chess.square_name(sq)))
        attacked_targets.sort(key=lambda x: -x[0])
        if len(attacked_targets) >= 2:
            threats.append("Creates a double threat against opponent's " + attacked_targets[0][1] + " and " + attacked_targets[1][1] + ".")
        elif len(attacked_targets) == 1:
            threats.append("Attacks opponent's " + attacked_targets[0][1] + ", forcing them to respond.")

        # 8. Smart Knight / Bishop repositioning note (explains quiet moves like Ne2 / Be2 / Qc1!)
        if not reasons:
            # Check what squares the piece now controls around the center / king
            key_ctrl = []
            for sq in after.attacks(to_sq):
                sn = chess.square_name(sq)
                if sn in ("d4", "e4", "d5", "e5", "f4", "c4", "f5", "c5", "g3", "f3", "c3", "d3"):
                    key_ctrl.append(sn)
            if moved_piece and moved_piece.piece_type == chess.KNIGHT:
                if key_ctrl:
                    reasons.append("Reroutes your Knight to " + to_sq_name + " (eyeing " + ", ".join(key_ctrl[:3]) + ") where it stays safe and ready to jump into active outposts.")
                else:
                    reasons.append("Repositions your Knight cleanly to " + to_sq_name + " to reinforce your structure and keep your pieces connected.")
            elif moved_piece and moved_piece.piece_type == chess.QUEEN:
                reasons.append("Pulls your Queen to a safe, flexible square (" + to_sq_name + ") where it avoids enemy attacks while covering key files and diagonals.")
            elif moved_piece and moved_piece.piece_type == chess.BISHOP:
                reasons.append("Places your Bishop on an active diagonal from " + to_sq_name + ", improving long-range control.")
            else:
                reasons.append("Consolidates your position on " + to_sq_name + " and denies opponent tactical counterplay.")

        # 9. Counterfactual comparison: WHY was the user's played_san worse?
        played_note = ""
        if played_san:
            try:
                pm = board.parse_san(played_san)
                after_p = board.copy()
                after_p.push(pm)
                p_piece = board.piece_at(pm.from_square)
                p_to = pm.to_square
                p_to_name = chess.square_name(p_to)
                p_nm = _PIECE_NAMES.get(p_piece.piece_type, "piece") if p_piece else "piece"

                # Did played move hang the moved piece or allow a big enemy reply?
                best_opp_punish = None
                for om in after_p.legal_moves:
                    if after_p.gives_check(om):
                        bt = after_p.copy()
                        bt.push(om)
                        if bt.is_checkmate():
                            best_opp_punish = "allowed immediate checkmate (" + after_p.san(om) + ")"
                            break
                    if after_p.is_capture(om):
                        vp = after_p.piece_at(om.to_square)
                        ap = after_p.piece_at(om.from_square)
                        if vp and ap:
                            vv = _PIECE_VAL.get(vp.piece_type, 0)
                            av = _PIECE_VAL.get(ap.piece_type, 0)
                            if (vv >= 3 and not after_p.is_attacked_by(mover_color, om.to_square)) or (vv > av and vv >= 3):
                                best_opp_punish = "allowed opponent's " + after_p.san(om) + " winning your " + _PIECE_NAMES.get(vp.piece_type, "piece") + " on " + chess.square_name(om.to_square)
                                break
                if best_opp_punish:
                    played_note = "Your game move " + played_san + " (" + (category or "Mistake") + ") " + best_opp_punish + "."
                elif after_p.is_attacked_by(opp_color, p_to) and not after_p.is_attacked_by(mover_color, p_to) and p_piece and _PIECE_VAL.get(p_piece.piece_type, 0) >= 3:
                    played_note = "Your game move " + played_san + " left your " + p_nm + " undefended on " + p_to_name + "."
                else:
                    played_note = "In your game, " + played_san + " (" + (category or "Mistake") + ") was less accurate and surrendered initiative compared to " + san_clean + "."
            except Exception:
                played_note = "In your game you played " + played_san + " (" + (category or "Mistake") + "), which gave away advantage."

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
        lim = request.args.get("limit_games", DEFAULT_FOLDER_GAMES)
        off = request.args.get("offset_games", 0)
        folders, total_games = _folders_query(lim, off)
        has_more = (max(0, _safe_int(off, 0)) + len(folders)) < total_games
        return jsonify({"ok": True, "folders": folders, "total_games": total_games,
                        "has_more": has_more, "marathon": get_marathon_stats()})

    @app.route("/api/puzzles/my_game_puzzles/mark_solved", methods=["POST"])
    def api_my_game_puzzles_mark_solved():
        data = request.get_json(silent=True) or {}
        pid = _safe_int(data.get("id"), 0)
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
        offset = max(0, _safe_int(request.args.get("offset", 0), 0))
        limit = max(1, min(100, _safe_int(request.args.get("limit", 50), 50)))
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
        pid = _safe_int(data.get("puzzle_id"), 0)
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
        except Exception as _mgp_exc:
            try:
                print("[MyGamePuzzles] save skipped:", _mgp_exc)
            except Exception:
                pass
        return response
