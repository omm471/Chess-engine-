# -*- coding: utf-8 -*-
import os
import sys
import chess
from flask import Blueprint, jsonify, request, redirect
from chunked_puzzle_engine import ChunkedPuzzleEngine, STORE_CATALOG, TRACKS

def _app_base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.abspath(os.path.dirname(__file__))

puzzle_bp = Blueprint("puzzles", __name__)
engine = ChunkedPuzzleEngine(app_root=_app_base_dir())

PIECE_NAMES = {
    chess.PAWN: "Pawn",
    chess.KNIGHT: "Knight",
    chess.BISHOP: "Bishop",
    chess.ROOK: "Rook",
    chess.QUEEN: "Queen",
    chess.KING: "King",
}

def _build_chessbase_hint(puzzle_id, step_index, level):
    raw = engine._fetch_by_id(puzzle_id)
    if not raw:
        return {"ok": False, "error": "Puzzle not found"}
    moves = raw["moves"].split()
    themes = raw["themes"].split()
    if step_index < 1 or step_index >= len(moves):
        return {"ok": False, "error": "Invalid step"}

    board = chess.Board(raw["fen"])
    for i in range(step_index):
        board.push(chess.Move.from_uci(moves[i]))

    uci = moves[step_index]
    mv = chess.Move.from_uci(uci)
    from_sq = uci[:2]
    to_sq = uci[2:4]
    piece = board.piece_at(mv.from_square)
    piece_name = PIECE_NAMES.get(piece.piece_type, "Piece") if piece else "Piece"
    san = board.san(mv)
    is_cap = board.is_capture(mv)
    captured = board.piece_at(mv.to_square)
    cap_name = PIECE_NAMES.get(captured.piece_type, "piece") if captured else ("Pawn" if is_cap else "")
    gives_check = board.gives_check(mv)
    board_after = board.copy(stack=False)
    board_after.push(mv)
    is_mate = board_after.is_checkmate()
    theme_hint = themes[0] if themes else "tactics"

    # Level 1: Position-aware strategic/tactical clue (no square spoiled)
    if level <= 1:
        if is_mate:
            msg = f"Hint 1/3 (Clue): There is an immediate CHECKMATE on the board! Look for a decisive strike against the King ({theme_hint})."
        elif gives_check and is_cap:
            msg = f"Hint 1/3 (Clue): Look for a forcing CHECK that also captures opponent material ({theme_hint})."
        elif gives_check:
            msg = f"Hint 1/3 (Clue): Look for a forcing CHECK to restrict the opponent's King ({theme_hint})."
        elif mv.promotion:
            msg = f"Hint 1/3 (Clue): Focus on your passed Pawn — promotion decides this position ({theme_hint})."
        elif is_cap:
            msg = f"Hint 1/3 (Clue): Look for a tactical capture targeting the opponent's {cap_name} ({theme_hint})."
        else:
            msg = f"Hint 1/3 (Clue): Look for a quiet winning move that creates an unstoppable threat ({theme_hint})."
        return {"ok": True, "level": 1, "hint": msg}

    # Level 2: Exact piece & origin square to highlight
    if level == 2:
        msg = f"Hint 2/3 (Piece): Move your {piece_name} on {from_sq.upper()}."
        return {"ok": True, "level": 2, "from_sq": from_sq, "piece": piece_name, "hint": msg}

    # Level 3: Full arrow + SAN
    msg = f"Hint 3/3 (Arrow): Play {san} ({from_sq.upper()} → {to_sq.upper()})."
    return {
        "ok": True,
        "level": 3,
        "uci": uci,
        "san": san,
        "from_sq": from_sq,
        "to_sq": to_sq,
        "hint": msg,
    }

@puzzle_bp.route("/puzzles")
def puzzles_page():
    return redirect("/?tactics=1")

@puzzle_bp.route("/api/puzzles/dashboard")
def api_dashboard():
    return jsonify({
        "profile": engine.get_profile(),
        "source": engine.resolve_puzzle_source(),
        "tracks": TRACKS,
        "store": STORE_CATALOG,
        "leaderboard": engine.get_leaderboard("global", "puzzle_elo"),
    })

@puzzle_bp.route("/api/puzzles/config", methods=["POST"])
def api_config():
    d = request.get_json(force=True)
    if "rating" in d:
        prof = engine.set_target_rating(int(d["rating"]))
        return jsonify({"ok": True, "profile": prof})
    if "bundle_path" in d:
        return jsonify(engine.set_bundle_path(d["bundle_path"]))
    return jsonify({"ok": False, "error": "Invalid config"})

@puzzle_bp.route("/api/puzzles/next")
def api_next():
    mode = request.args.get("mode", "rated")
    track = request.args.get("track") or None
    theme = request.args.get("theme") or None
    rush_step = int(request.args.get("rush_step", 0))
    skip_id = (request.args.get("skip_id") or "").strip()
    if skip_id:
        engine._consume_from_ram(skip_id)
    p = engine.get_next_puzzle(mode=mode, track=track, theme=theme, rush_step=rush_step)
    return jsonify({"ok": bool(p), "puzzle": p, "profile": engine.get_profile()})

@puzzle_bp.route("/api/puzzles/validate", methods=["POST"])
def api_validate():
    d = request.get_json(force=True)
    res = engine.validate_move(
        puzzle_id=d["puzzle_id"],
        step_index=int(d["step_index"]),
        move_uci=d["move_uci"],
        mode=d.get("mode", "rated"),
        used_hint=bool(d.get("used_hint", False)),
        first_attempt=bool(d.get("first_attempt", True)),
    )
    if isinstance(res, dict):
        res["profile"] = engine.get_profile()
    return jsonify(res)

@puzzle_bp.route("/api/puzzles/hint", methods=["POST"])
def api_hint():
    d = request.get_json(force=True)
    return jsonify(_build_chessbase_hint(d["puzzle_id"], int(d["step_index"]), int(d.get("level", 1))))

@puzzle_bp.route("/api/puzzles/skip", methods=["POST"])
def api_skip():
    d = request.get_json(force=True)
    return jsonify(engine.skip_puzzle(d["puzzle_id"]))

@puzzle_bp.route("/api/puzzles/rush/finish", methods=["POST"])
def api_rush_finish():
    d = request.get_json(force=True)
    prof = engine.record_rush_score(d.get("mode", "rush_3m"), int(d.get("score", 0)))
    return jsonify({"ok": True, "profile": prof})

@puzzle_bp.route("/api/puzzles/store/buy", methods=["POST"])
def api_store_buy():
    d = request.get_json(force=True)
    return jsonify(engine.buy_or_equip_item(d["item_id"]))

@puzzle_bp.route("/api/puzzles/leaderboard")
def api_leaderboard():
    scope = request.args.get("scope", "global")
    sort_by = request.args.get("sort_by", "puzzle_elo")
    return jsonify({"entries": engine.get_leaderboard(scope, sort_by)})
