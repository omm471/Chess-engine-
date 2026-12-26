# -*- coding: utf-8 -*-
import os
import sys
import datetime
import threading
import time
import collections
import chess
from flask import Blueprint, jsonify, request, redirect
from chunked_puzzle_engine import ChunkedPuzzleEngine, STORE_CATALOG, TRACKS

def _app_base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.abspath(os.path.dirname(__file__))

puzzle_bp = Blueprint("puzzles", __name__)
engine = ChunkedPuzzleEngine(app_root=_app_base_dir())

# ----------------------------------------------------------------------------
# Per-puzzle attempt tracker: real hint level, real solve time, manual/auto flag.
# Small LRU (max 60 puzzles) -> negligible RAM.
# ----------------------------------------------------------------------------
_ATTEMPTS = collections.OrderedDict()
_ATT_LOCK = threading.Lock()
_NO_FORWARD_MODES = ("rush_3m", "rush_5m", "survival")   # speed modes: not rated / not profiled
_MANUAL_MODES = ("manual", "practice", "track", "manual_rated")


def _att_get(pid):
    with _ATT_LOCK:
        return _ATTEMPTS.get(str(pid))


def _att_start(pid, manual, rated_manual, mode):
    pid = str(pid)
    now = time.time()
    with _ATT_LOCK:
        st = _ATTEMPTS.get(pid)
        if st is not None and (st.get("solve_recorded") or (now - st.get("start_ts", now)) > 1800):
            st = None                                  # fresh attempt (e.g. spaced-review replay)
        if st is None:
            st = {"start_ts": now, "hint_level": 0, "fail_recorded": False, "solve_recorded": False,
                  "fail_result": None, "solve_result": None}
        st["manual"] = bool(manual)
        st["rated_manual"] = bool(rated_manual)
        st["mode"] = mode
        _ATTEMPTS[pid] = st
        _ATTEMPTS.move_to_end(pid)
        while len(_ATTEMPTS) > 60:
            _ATTEMPTS.popitem(last=False)
        return st


def _att_note_hint(pid, level):
    with _ATT_LOCK:
        st = _ATTEMPTS.get(str(pid))
        if st is None:
            st = {"start_ts": time.time(), "hint_level": 0, "fail_recorded": False, "solve_recorded": False,
                  "fail_result": None, "solve_result": None, "manual": False, "rated_manual": False,
                  "mode": "rated"}
            _ATTEMPTS[str(pid)] = st
        st["hint_level"] = max(int(st.get("hint_level", 0)), max(0, min(3, int(level or 0))))
        return st["hint_level"]


def _att_drop(pid):
    with _ATT_LOCK:
        _ATTEMPTS.pop(str(pid), None)


def _slim_record(rec):
    if not isinstance(rec, dict):
        return None
    algo = rec.get("algo") or {}
    return {
        "guest_mode": bool(rec.get("guest_mode")),
        "rated": rec.get("rated"),
        "unrated_reason": rec.get("unrated_reason"),
        "delta": rec.get("delta"),
        "old_elo": rec.get("old_elo"),
        "new_elo": rec.get("new_elo"),
        "rating": rec.get("rating"),
        "rd": rec.get("rd"),
        "volatility": rec.get("volatility"),
        "score": rec.get("score"),
        "points_gain": rec.get("points_gain"),
        "hint_count": rec.get("hint_count"),
        "tilt_or_flow_state": algo.get("tilt_or_flow_state"),
        "review_event": algo.get("review_event"),
        "slow_solve": algo.get("slow_solve"),
        "adaptive_offset": algo.get("adaptive_offset"),
    }


def _forward_result(puzzle_id, raw, solved, req_mode, client_time=0, used_hint=False):
    """Forward a real outcome into puzzle_progress_and_elo.record_puzzle_event (once per outcome)."""
    if not raw:
        return None
    pid = str(puzzle_id)
    st = _att_get(pid)
    if st is None:
        st = _att_start(pid, req_mode in _MANUAL_MODES, req_mode == "manual_rated", req_mode)
    req_mode = st.get("mode") or req_mode          # the mode the puzzle was SERVED in wins
    if req_mode in _NO_FORWARD_MODES:
        return None
    key_flag = "solve_recorded" if solved else "fail_recorded"
    key_res = "solve_result" if solved else "fail_result"
    if st.get(key_flag):
        return st.get(key_res)
    hint_count = max(int(st.get("hint_level", 0)), 1 if used_hint else 0)
    try:
        tsec = int(client_time or 0)
    except Exception:
        tsec = 0
    if tsec <= 0:
        tsec = int(time.time() - st.get("start_ts", time.time()))
    tsec = tsec if 0 < tsec <= 600 else (600 if tsec > 600 else 0)
    is_manual = bool(st.get("manual")) or req_mode in _MANUAL_MODES or req_mode in ("daily", "mistakes")
    try:
        from puzzle_progress_and_elo import record_puzzle_event
        rec = record_puzzle_event(pid, int(raw.get("rating", 1200)), bool(solved), hint_count, is_manual,
                                  themes=str(raw.get("themes", "")), time_sec=tsec,
                                  rated_manual=bool(st.get("rated_manual")))
    except Exception as exc:
        return {"ok": False, "error": "record failed: %s" % exc}
    with _ATT_LOCK:
        st[key_flag] = True
        st[key_res] = rec
    return rec


def _is_guest_mode():
    try:
        return bool(engine._is_guest())
    except AttributeError:
        return False
    except Exception:
        return True  # JC_P4_PHASE4: fail CLOSED - never record when mode is unknowable


@puzzle_bp.before_app_request
def _dedupe_record_result():
    """/validate already forwarded this outcome -> answer /record_result from cache (no double count)."""
    if request.path != "/api/puzzles/record_result" or request.method != "POST":
        return None
    d = request.get_json(silent=True) or {}
    st = _att_get(d.get("puzzle_id") or "")
    if not st:
        return None
    cached = st.get("solve_result" if bool(d.get("solved", False)) else "fail_result")
    if cached is not None:
        return jsonify(cached)
    return None

PIECE_NAMES = {
    chess.PAWN: "Pawn",
    chess.KNIGHT: "Knight",
    chess.BISHOP: "Bishop",
    chess.ROOK: "Rook",
    chess.QUEEN: "Queen",
    chess.KING: "King",
}

PIECE_NAMES_HI = {
    chess.PAWN: "प्यादा (Pawn)",
    chess.KNIGHT: "घोड़ा (Knight)",
    chess.BISHOP: "ऊँट (Bishop)",
    chess.ROOK: "हाथी (Rook)",
    chess.QUEEN: "वज़ीर (Queen)",
    chess.KING: "राजा (King)",
}

def _level_from_rating(r):
    r = int(r or 1200)
    if r < 1000:
        return "Beginner"
    if r < 1400:
        return "Intermediate"
    if r < 1800:
        return "Club / Advanced"
    if r < 2200:
        return "Expert / Master"
    return "Grandmaster"

def _ensure_history_table():
    conn = engine._uconn()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS puzzle_history_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                puzzle_id TEXT,
                rating INTEGER,
                level TEXT,
                themes TEXT,
                fen_initial TEXT,
                fen_after_setup TEXT,
                pgn TEXT,
                solved INTEGER DEFAULT 1,
                solved_at TEXT
            )
            """
        )
        conn.commit()
    finally:
        conn.close()

_ensure_history_table()

def _build_puzzle_pgn(fen_initial, moves_list):
    try:
        board = chess.Board(fen_initial)
        san_tokens = []
        for idx, uci in enumerate(moves_list):
            mv = chess.Move.from_uci(uci)
            if mv not in board.legal_moves:
                break
            move_no = board.fullmove_number
            san = board.san(mv)
            if board.turn == chess.WHITE:
                san_tokens.append(f"{move_no}. {san}")
            else:
                if idx == 0:
                    san_tokens.append(f"{move_no}... {san}")
                else:
                    san_tokens.append(san)
            board.push(mv)
        return f'[FEN "{fen_initial}"]\n\n' + " ".join(san_tokens)
    except Exception:
        return f'[FEN "{fen_initial}"]\n\n' + " ".join(moves_list)

def _save_puzzle_history(raw, solved=1):
    try:
        _ensure_history_table()
        moves = raw["moves"].split()
        fen_init = raw["fen"]
        board = chess.Board(fen_init)
        if moves:
            try:
                board.push(chess.Move.from_uci(moves[0]))
            except Exception:
                pass
        fen_after = board.fen()
        pgn_str = _build_puzzle_pgn(fen_init, moves)
        rating = int(raw.get("rating", 1200))
        level = _level_from_rating(rating)
        themes = str(raw.get("themes", ""))
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

        conn = engine._uconn()
        try:
            conn.execute(
                """
                INSERT INTO puzzle_history_log
                    (puzzle_id, rating, level, themes, fen_initial, fen_after_setup, pgn, solved, solved_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (raw["puzzle_id"], rating, level, themes, fen_init, fen_after, pgn_str, int(solved), now_str),
            )
            conn.commit()
        finally:
            conn.close()
        return pgn_str, level
    except Exception:
        return "", _level_from_rating(raw.get("rating", 1200))


try:
    import chess_classifier
except Exception:
    chess_classifier = None

def _analyze_position_clue(board, mv, themes, lang="en"):
    """Position-aware tactical clue without spoiling the exact square."""
    b_after = board.copy(stack=False)
    b_after.push(mv)
    is_mate = b_after.is_checkmate()
    gives_check = board.gives_check(mv)
    is_cap = board.is_capture(mv)
    captured = board.piece_at(mv.to_square)
    cap_en = PIECE_NAMES.get(captured.piece_type, "piece") if captured else ("Pawn" if is_cap else "")
    theme_hint = themes[0] if themes else "tactics"

    # 1. Check real motif via chess_classifier if available
    motif_text = ""
    if chess_classifier is not None:
        try:
            motifs = chess_classifier.detect_tactical_motifs(board, mv)
            if motifs and isinstance(motifs[0], dict) and motifs[0].get("text"):
                motif_text = motifs[0]["text"]
        except Exception:
            pass

    # 2. Check if our move threatens immediate checkmate on next turn
    threatens_mate = False
    if not is_mate:
        try:
            b_null = b_after.copy(stack=False)
            b_null.turn = board.turn
            for nxt in b_null.legal_moves:
                b_null.push(nxt)
                if b_null.is_checkmate():
                    threatens_mate = True
                    b_null.pop()
                    break
                b_null.pop()
        except Exception:
            pass

    # 3. Check how many high-value opponent pieces are attacked after move (fork / double attack)
    attacked_high = []
    try:
        opp = not board.turn
        for sq in b_after.attacks(mv.to_square):
            pc = b_after.piece_at(sq)
            if pc and pc.color == opp and pc.piece_type in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.KING):
                attacked_high.append(PIECE_NAMES.get(pc.piece_type, "Piece"))
    except Exception:
        pass

    if lang == "hi":
        if is_mate:
            return "संकेत 1/3: बोर्ड पर सीधी चेकमेट है! विपक्षी राजा पर निर्णायक हमला खोजें।"
        if threatens_mate:
            return "संकेत 1/3: ऐसी ज़बरदस्त चाल चलें जो अगली ही चाल में सीधी चेकमेट की धमकी दे!"
        if len(attacked_high) >= 2:
            return f"संकेत 1/3: डबल अटैक / फ़ोर्क का मौका है ({', '.join(attacked_high[:2])} पर एक साथ हमला)।"
        if gives_check and is_cap:
            return f"संकेत 1/3: विपक्षी के {cap_en} को मारते हुए ज़बरदस्त चेक (Check) दें।"
        if gives_check:
            return "संकेत 1/3: एक सटीक चेक (Check) से विपक्षी राजा को कोने में फँसाएँ।"
        if is_cap:
            return f"संकेत 1/3: विपक्षी के {cap_en} पर टैक्टिकल कैप्चर देखें ({theme_hint})।"
        return f"संकेत 1/3: मोहरों के तालमेल से निर्णायक हमला बनाएँ ({motif_text or theme_hint})।"

    if lang == "hinglish":
        if is_mate:
            return "Hint 1/3: Board par seedha CHECKMATE hai! King par final strike dhoondhein."
        if threatens_mate:
            return "Hint 1/3: Aisi quiet ya forcing chaal chalen jo agli move mein seedha Checkmate threat kare!"
        if len(attacked_high) >= 2:
            return f"Hint 1/3: Double attack / Fork ban raha hai ({' & '.join(attacked_high[:2])} par ek saath hamla)."
        if gives_check and is_cap:
            return f"Hint 1/3: Opponent ke {cap_en} ko capture karte hue forcing CHECK dekhein."
        if gives_check:
            return "Hint 1/3: Forcing CHECK dekar opponent ke King ko restrict karein."
        if is_cap:
            return f"Hint 1/3: Opponent ke {cap_en} par tactical capture dekhein ({theme_hint})."
        return f"Hint 1/3: {motif_text}" if motif_text else f"Hint 1/3: Quiet tactical move dhoondhein ({theme_hint})."

    # Default: English (clean, specific, ChessBase-style)
    if is_mate:
        return "Hint 1/3: Immediate CHECKMATE is available! Find the finishing blow."
    if threatens_mate:
        return "Hint 1/3: Create an unstoppable checkmate threat on the very next move."
    if len(attacked_high) >= 2:
        return f"Hint 1/3: Look for a double attack / fork targeting the opponent's {' and '.join(attacked_high[:2])}."
    if gives_check and is_cap:
        return f"Hint 1/3: Win material with tempo — look for a forcing CHECK capturing the {cap_en}."
    if gives_check:
        return f"Hint 1/3: Use a forcing CHECK to drive the opponent's King into a mating net ({theme_hint})."
    if mv.promotion:
        return "Hint 1/3: Your passed Pawn decides the game — push for promotion!"
    if is_cap:
        return f"Hint 1/3: Look for a tactical capture winning the opponent's {cap_en} ({theme_hint})."
    if motif_text:
        return f"Hint 1/3: {motif_text}"
    return f"Hint 1/3: Improve your piece activity with a decisive tactical threat ({theme_hint})."

def _build_chessbase_hint(puzzle_id, step_index, level, lang="en"):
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
    p_en = PIECE_NAMES.get(piece.piece_type, "Piece") if piece else "Piece"
    p_hi = PIECE_NAMES_HI.get(piece.piece_type, "मोहरा") if piece else "मोहरा"
    san = board.san(mv)
    is_cap = board.is_capture(mv)
    captured = board.piece_at(mv.to_square)
    cap_en = PIECE_NAMES.get(captured.piece_type, "piece") if captured else ("Pawn" if is_cap else "")
    gives_check = board.gives_check(mv)
    board_after = board.copy(stack=False)
    board_after.push(mv)
    is_mate = board_after.is_checkmate()
    theme_hint = themes[0] if themes else "tactics"

    if level <= 1:
        msg = _analyze_position_clue(board, mv, themes, lang=lang)
        return {"ok": True, "level": 1, "hint": msg}

    if level == 2:
        if lang == "hi":
            msg = f"संकेत 2/3 (मोहरा): {from_sq.upper()} पर रखे अपने {p_hi} को चलें।"
        elif lang == "hinglish":
            msg = f"Hint 2/3 (Piece): {from_sq.upper()} par rakhe apne {p_en} ko move karein."
        else:
            msg = f"Hint 2/3 (Piece): Move your {p_en} on {from_sq.upper()}."
        return {"ok": True, "level": 2, "from_sq": from_sq, "piece": p_en, "hint": msg}

    if lang == "hi":
        msg = f"संकेत 3/3 (ऐरो): सही चाल {san} ({from_sq.upper()} → {to_sq.upper()}) चलें।"
    elif lang == "hinglish":
        msg = f"Hint 3/3 (Arrow): Best move {san} ({from_sq.upper()} → {to_sq.upper()}) khelein."
    else:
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

def _format_move_feedback(is_correct, is_solved, lang, themes, move_san=""):
    th = themes[0] if themes else "tactics"
    if not is_correct:
        if lang == "hi":
            return "✘ यह सर्वश्रेष्ठ चाल नहीं है! दोबारा कोशिश करें या Hint लें।"
        if lang == "hinglish":
            return "✘ Galat chaal! Dobara try karein ya Hint lein."
        return "✘ Not the best move! Try again or tap Hint."
    if is_solved:
        is_sac = any(t.lower() == "sacrifice" for t in (themes or []))
        if lang == "hi":
            return f"‼ ब्रिलियंट सैक्रिफाइस! पज़ल हल हो गया ({th})।" if is_sac else f"★ बेहतरीन चाल! पज़ल हल हो गया ({th})।"
        if lang == "hinglish":
            return f"‼ Brilliant Sacrifice! Puzzle solve ho gaya ({th})." if is_sac else f"★ Best Move! Puzzle solve ho gaya ({th})."
        return f"‼ Brilliant Sacrifice! Puzzle solved ({th})." if is_sac else f"★ Best Move! Puzzle solved cleanly ({th})."
    if lang == "hi":
        return f"★ बेहतरीन चाल ({move_san})! विपक्षी जवाब दे रहा है..."
    if lang == "hinglish":
        return f"★ Best move ({move_san})! Opponent reply kar raha hai..."
    return f"★ Best move ({move_san})! Opponent replying..."

@puzzle_bp.route("/puzzles")
def puzzles_page():
    return redirect("/?tactics=1")

@puzzle_bp.route("/api/puzzles/dashboard")
def api_dashboard():
    if "_jc_spawn_prefetch" in globals():
        try:
            _jc_spawn_prefetch(("rated", "", "", 0, False), "rated", None, None, None, False)
        except Exception:
            pass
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
        new_r = max(400, min(3000, int(d["rating"])))
        prof = engine.set_target_rating(new_r)
        try:
            from puzzle_progress_and_elo import set_puzzle_rating_seed
            seeded = set_puzzle_rating_seed(new_r)
            if isinstance(prof, dict):
                prof.update(seeded)
        except Exception:
            pass
        return jsonify({"ok": True, "profile": prof})
    if "bundle_path" in d:
        return jsonify(engine.set_bundle_path(d["bundle_path"]))
    return jsonify({"ok": False, "error": "Invalid config"})


# === JC_FAST_PUZZLE_PREFETCH_V1 ===
_JC_PREFETCH_LOCK = threading.Lock()
_JC_PREFETCH_MAP = {}
_JC_PREFETCH_BUSY = set()

def _jc_prefetch_worker(key, mode, track, theme, band, rated_manual):
    try:
        for _ in range(2):
            with _JC_PREFETCH_LOCK:
                if len(_JC_PREFETCH_MAP.get(key, [])) >= 3:
                    break
            p = engine.get_next_puzzle(mode=mode, track=track, theme=theme, rush_step=0, band=band, manual_rated=rated_manual)
            meta = dict(getattr(engine, "last_plan_meta", None) or {})
            if not p:
                break
            with _JC_PREFETCH_LOCK:
                lst = _JC_PREFETCH_MAP.setdefault(key, [])
                if not any(x[0].get("puzzle_id") == p.get("puzzle_id") for x in lst):
                    lst.append((p, meta))
                if len(_JC_PREFETCH_MAP) > 8:
                    for old_k in list(_JC_PREFETCH_MAP.keys()):
                        if old_k != key:
                            _JC_PREFETCH_MAP.pop(old_k, None)
                            break
    except Exception:
        pass
    finally:
        with _JC_PREFETCH_LOCK:
            _JC_PREFETCH_BUSY.discard(key)

def _jc_spawn_prefetch(key, mode, track, theme, band, rated_manual):
    if mode in ("daily", "mistakes", "rush_3m", "rush_5m", "survival"):
        return
    with _JC_PREFETCH_LOCK:
        if key in _JC_PREFETCH_BUSY or len(_JC_PREFETCH_MAP.get(key, [])) >= 3:
            return
        _JC_PREFETCH_BUSY.add(key)
    threading.Thread(
        target=_jc_prefetch_worker,
        args=(key, mode, track, theme, band, rated_manual),
        daemon=True
    ).start()
# === END_JC_FAST_PUZZLE_PREFETCH_V1 ===

@puzzle_bp.route("/api/puzzles/next")
def api_next():
    mode = request.args.get("mode", "rated")
    track = request.args.get("track") or None
    theme = request.args.get("theme") or None
    band = request.args.get("band") or None
    try:
        band = int(band) if band else None
    except Exception:
        band = None
    rated_manual = request.args.get("rated") == "1" or mode == "manual_rated"
    try:
        rush_step = int(request.args.get("rush_step", 0))
    except Exception:
        rush_step = 0
    skip_id = (request.args.get("skip_id") or "").strip()
    if skip_id:
        engine._consume_from_ram(skip_id)
        _att_drop(skip_id)
    _pf_key = (mode, track or "", theme or "", band or 0, bool(rated_manual))
    p, meta = None, None
    if mode not in ("daily", "mistakes", "rush_3m", "rush_5m", "survival"):
        with _JC_PREFETCH_LOCK:
            _q = _JC_PREFETCH_MAP.get(_pf_key)
            while _q:
                _cand_p, _cand_m = _q.pop(0)
                if not skip_id or str(_cand_p.get("puzzle_id")) != skip_id:
                    p, meta = _cand_p, _cand_m
                    break
    if p is None:
        p = engine.get_next_puzzle(mode=mode, track=track, theme=theme, rush_step=rush_step,
                                   band=band, manual_rated=rated_manual)
        meta = getattr(engine, "last_plan_meta", None)
    _jc_spawn_prefetch(_pf_key, mode, track, theme, band, rated_manual)
    resp = {"ok": bool(p), "puzzle": p, "profile": engine.get_profile(),
            "why_picked": (meta or {}).get("why_picked", ""), "plan": meta}
    if p:
        is_manual = bool(meta and meta.get("manual")) or mode in _MANUAL_MODES
        _att_start(p["puzzle_id"], is_manual, bool(meta and meta.get("manual") and meta.get("rated")) or rated_manual, mode)
    elif meta and meta.get("no_match"):
        resp["message"] = meta["no_match"]
    return jsonify(resp)

@puzzle_bp.route("/api/puzzles/validate", methods=["POST"])
def api_validate():
    d = request.get_json(force=True)
    puzzle_id = d["puzzle_id"]
    step_index = int(d["step_index"])
    move_uci = d["move_uci"]
    mode = d.get("mode", "rated")
    lang = d.get("lang", "en")

    # Fetch raw puzzle BEFORE validate_move (which may flush it from RAM when solved)
    raw = engine._fetch_by_id(puzzle_id)
    moves = raw["moves"].split() if raw else []
    themes = raw["themes"].split() if raw else []

    res = engine.validate_move(
        puzzle_id=puzzle_id,
        step_index=step_index,
        move_uci=move_uci,
        mode=mode,
        used_hint=bool(d.get("used_hint", False)),
        first_attempt=bool(d.get("first_attempt", True)),
    )

    if isinstance(res, dict):
        is_correct = bool(res.get("correct"))
        is_solved = bool(res.get("solved"))
        move_san = move_uci
        reply_uci = ""
        reply_san = ""

        if raw and is_correct:
            try:
                b = chess.Board(raw["fen"])
                for i in range(step_index):
                    b.push(chess.Move.from_uci(moves[i]))
                umv = chess.Move.from_uci(move_uci)
                if umv in b.legal_moves:
                    move_san = b.san(umv)
                    b.push(umv)
                if not is_solved and (step_index + 1) < len(moves):
                    reply_uci = moves[step_index + 1]
                    rmv = chess.Move.from_uci(reply_uci)
                    if rmv in b.legal_moves:
                        reply_san = b.san(rmv)
            except Exception:
                pass

        # Guarantee reply_move is always returned on multi-move puzzles
        if is_correct and not is_solved and reply_uci:
            res["reply_move"] = reply_uci
            res["reply_san"] = reply_san

        res["move_san"] = move_san
        res["feedback"] = _format_move_feedback(is_correct, is_solved, lang, themes, move_san)

        # ---- forward the REAL outcome (hints, time, themes, solved/failed) to the Brain ----
        if res.get("ok", True) and raw and (is_solved or (not is_correct and bool(d.get("first_attempt", True)))):
            rec = _forward_result(puzzle_id, raw, is_solved, mode,
                                  client_time=d.get("time_sec", 0), used_hint=bool(d.get("used_hint", False)))
            slim = _slim_record(rec)
            if slim:
                res["tracker"] = slim
                res["elo_update"] = {"old_elo": slim.get("old_elo"), "new_elo": slim.get("new_elo"),
                                     "elo_delta": slim.get("delta"), "rating": slim.get("rating"),
                                     "rd": slim.get("rd"), "rated": slim.get("rated")}

        if raw and is_solved and not _is_guest_mode():
            _h_st = _att_get(puzzle_id)
            if _h_st is not None and _h_st.get("history_saved"):
                pgn_str, lvl = _h_st["history_saved"]   # JC_P4: never double-insert history on repeat validate
            else:
                pgn_str, lvl = _save_puzzle_history(raw, solved=1)
                if _h_st is not None:
                    _h_st["history_saved"] = (pgn_str, lvl)
            res["pgn"] = pgn_str
            res["level"] = lvl

        res["profile"] = engine.get_profile()
    return jsonify(res)

@puzzle_bp.route("/api/puzzles/hint", methods=["POST"])
def api_hint():
    d = request.get_json(force=True)
    level = int(d.get("level", 1))
    out = _build_chessbase_hint(d["puzzle_id"], int(d["step_index"]), level, lang=d.get("lang", "en"))
    if isinstance(out, dict) and out.get("ok"):
        out["hint_count_so_far"] = _att_note_hint(d["puzzle_id"], level)   # forwarded on solve/fail
    return jsonify(out)

@puzzle_bp.route("/api/puzzles/history")
def api_history():
    _ensure_history_table()
    conn = engine._uconn()
    try:
        rows = conn.execute(
            """
            SELECT id, puzzle_id, rating, level, themes, fen_initial, fen_after_setup, pgn, solved, solved_at
            FROM puzzle_history_log
            ORDER BY id DESC
            LIMIT 150
            """
        ).fetchall()
        items = [dict(r) for r in rows]
    finally:
        conn.close()
    return jsonify({"ok": True, "count": len(items), "history": items})

@puzzle_bp.route("/api/puzzles/skip", methods=["POST"])
def api_skip():
    d = request.get_json(force=True)
    out = engine.skip_puzzle(d["puzzle_id"])
    _att_drop(d["puzzle_id"])
    return jsonify(out)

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
