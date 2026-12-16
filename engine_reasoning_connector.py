# -*- coding: utf-8 -*-
import os, threading, subprocess
import chess
import chess.engine

try:
    import chess_classifier
except Exception:
    chess_classifier = None

_LOCK = threading.Lock()
_CACHE = {}

PIECE_VAL = {
    chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3,
    chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0,
}

THEME_DESC = {
    "backRankMate": "Back-Rank Mate: enemy King is trapped behind its own pawns on the back rank.",
    "smotheredMate": "Smothered Mate: enemy King is boxed in by its own pieces while the Knight mates.",
    "mateIn1": "Forced Mate in 1: every escape square around the enemy King is covered.",
    "mateIn2": "Forced Mate in 2: a forcing sequence leaving zero defensive resources.",
    "mateIn3": "Forced Mate in 3: accurate forcing checks seal the mating net.",
    "fork": "Double Attack (Fork): hitting two valuable targets at once wins material.",
    "pin": "Tactical Pin: freezing a key defender collapses the opponent's setup.",
    "skewer": "Skewer: attacking a high-value piece to win the target behind it.",
    "discoveredAttack": "Discovered Attack: moving one piece unleashes a hidden line behind it.",
    "sacrifice": "Tactical Sacrifice: giving up material to rip open the King or win more back.",
    "deflection": "Deflection: pulling a key defender away from its critical duty.",
    "attraction": "Decoy / Attraction: luring the King or piece onto a vulnerable square.",
    "trappedPiece": "Trapped Piece: cutting off all safe retreat squares wins the piece.",
    "hangingPiece": "Hanging Piece: punishing an undefended piece cleanly.",
    "advancedPawn": "Passed Pawn Power: pushing the advanced pawn ties down the defense and threatens promotion.",
    "promotion": "Promotion Threat: queening the passed pawn decides the game.",
    "quietMove": "Quiet Killer Move: a calm move creating an unstoppable threat without giving a free check.",
    "intermezzo": "In-Between Move (Zwischenzug): inserting a forcing threat before recapturing.",
    "endgame": "Endgame Technique: active King, passed pawns, and opposition convert cleanly.",
    "kingsideAttack": "Kingside Attack: coordinating pieces directly against the castled King.",
    "queensideAttack": "Queenside Pressure: dominating open lines and targets on the queenside.",
}


def _find_sf_binary():
    base = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(base, "engines", "stockfish.exe"),
        os.path.join(base, "engines", "stockfish"),
        "/data/data/com.termux/files/usr/bin/stockfish",
        "/usr/games/stockfish",
        "/usr/bin/stockfish",
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


def _score_to_cp(score_obj, color):
    pov = score_obj.pov(color)
    if pov.is_mate():
        m = pov.mate()
        return (10000 - abs(m) * 10) if m > 0 else (-10000 + abs(m) * 10)
    return int(pov.score(mate_score=10000) or 0)


def _format_white_score(score_obj):
    pov = score_obj.white()
    if pov.is_mate():
        m = pov.mate()
        return ("+M" + str(abs(m))) if m > 0 else ("-M" + str(abs(m)))
    cp = (pov.score() or 0) / 100.0
    return ("%+.2f" % cp)


def _material_diff(board, color):
    my_m, op_m = 0, 0
    for sq, p in board.piece_map().items():
        v = PIECE_VAL.get(p.piece_type, 0)
        if p.color == color:
            my_m += v
        else:
            op_m += v
    return my_m - op_m


def _has_advanced_passed_pawn(board, color):
    opp = not color
    for sq in board.pieces(chess.PAWN, color):
        f = chess.square_file(sq)
        r = chess.square_rank(sq)
        if (color == chess.WHITE and r < 4) or (color == chess.BLACK and r > 3):
            continue
        blocked = False
        for osq in board.pieces(chess.PAWN, opp):
            of = chess.square_file(osq)
            orank = chess.square_rank(osq)
            if abs(of - f) <= 1:
                if (color == chess.WHITE and orank > r) or (color == chess.BLACK and orank < r):
                    blocked = True
                    break
        if not blocked:
            return chess.square_name(sq)
    return None


def _describe_checkmate(board, theme_hint=""):
    winner = "White" if board.turn == chess.BLACK else "Black"
    loser = "Black" if winner == "White" else "White"
    loser_color = board.turn
    king_sq = board.king(loser_color)

    for k, desc in THEME_DESC.items():
        if theme_hint and k.lower() in theme_hint.lower():
            return {
                "ok": True,
                "is_checkmate": True,
                "eval": "+M0" if winner == "White" else "-M0",
                "motif": "Checkmate Delivered",
                "pv_line": "Game Over — %s wins by Checkmate (#)" % winner,
                "summary": "%s wins by Checkmate! %s" % (winner, desc),
            }

    if king_sq is not None:
        rank = chess.square_rank(king_sq)
        back_rank = 7 if loser_color == chess.BLACK else 0
        if rank == back_rank:
            return {
                "ok": True,
                "is_checkmate": True,
                "eval": "+M0" if winner == "White" else "-M0",
                "motif": "Back-Rank Checkmate",
                "pv_line": "Game Over — %s wins by Checkmate (#)" % winner,
                "summary": "%s delivers a clean Back-Rank Checkmate! %s's King is trapped behind its own pawns." % (winner, loser),
            }

    return {
        "ok": True,
        "is_checkmate": True,
        "eval": "+M0" if winner == "White" else "-M0",
        "motif": "Forced Checkmate",
        "pv_line": "Game Over — %s wins by Checkmate (#)" % winner,
        "summary": "%s wins by Forced Checkmate! %s's King has zero legal escape or blocking moves." % (winner, loser),
    }


def _build_coach_explanation(board, best_pv, white_eval_str, side_cp, gap_cp, alt_text, theme_hint):
    turn_color = board.turn
    opp_color = not turn_color
    turn_lbl = "White" if turn_color == chess.WHITE else "Black"
    opp_lbl = "Black" if turn_color == chess.WHITE else "White"
    best_move = best_pv[0]
    best_san = board.san(best_move)

    # Winning side is usually the opponent of side-to-move right after the player solved the puzzle
    winning_color = opp_color if side_cp <= -120 else turn_color
    win_lbl = "White" if winning_color == chess.WHITE else "Black"
    lose_lbl = "Black" if winning_color == chess.WHITE else "White"

    mat_diff = _material_diff(board, winning_color)
    passed_sq = _has_advanced_passed_pawn(board, winning_color)
    non_pawns = sum(1 for p in board.piece_map().values() if p.piece_type not in (chess.PAWN, chess.KING))
    is_endgame = non_pawns <= 6
    th_low = (theme_hint or "").lower()

    # Check if PV contains promotion or mate
    pv_has_promo = any(mv.promotion is not None for mv in best_pv[:6])
    pv_has_mate = ("M" in white_eval_str)

    # Pick concrete Coach Title + tactical reason
    motif = "Coach Breakdown"
    plan_bits = []

    if pv_has_mate:
        motif = "Forced Mating Net"
        plan_bits.append("%s has a forced checkmate sequence (%s)." % (win_lbl, white_eval_str))
    elif pv_has_promo or passed_sq:
        motif = "Passed Pawn Promotion"
        if passed_sq:
            plan_bits.append("%s's passed pawn on %s is unstoppable and forces %s onto defense (%s)." % (win_lbl, passed_sq, lose_lbl, white_eval_str))
        else:
            plan_bits.append("%s promotes a pawn in the main line to seal the win (%s)." % (win_lbl, white_eval_str))
    elif mat_diff >= 5:
        motif = "Winning Material Edge"
        plan_bits.append("%s emerged +%d points ahead in material (%s) — trade pieces cleanly and avoid counterplay." % (win_lbl, mat_diff, white_eval_str))
    elif mat_diff >= 2:
        motif = "Material & Initiative"
        plan_bits.append("%s won a clean material edge (+%d, eval %s); keep pieces active to convert." % (win_lbl, mat_diff, white_eval_str))
    elif is_endgame or "endgame" in th_low:
        motif = "Endgame Conversion"
        plan_bits.append("%s dominates the endgame (%s) with superior King and piece activity." % (win_lbl, white_eval_str))
    elif side_cp <= -150:
        motif = "Tactical Breakthrough"
        plan_bits.append("%s seized a crushing positional & tactical edge (%s) with active piece threats." % (win_lbl, white_eval_str))
    else:
        motif = "Accurate Continuation"
        plan_bits.append("%s should play %s (%s) to keep control." % (turn_lbl, best_san, white_eval_str))

    # Add classifier motif on the next best move if relevant
    if chess_classifier is not None and side_cp > -150:
        try:
            motifs = chess_classifier.detect_tactical_motifs(board, best_move)
            if motifs and motifs[0].get("text"):
                plan_bits.append(motifs[0]["text"])
        except Exception:
            pass

    # Add best defense note for losing side (only when winning side is the opponent of side-to-move)
    if side_cp <= -150:
        plan_bits.append("%s's toughest try is %s." % (turn_lbl, best_san))
    elif alt_text:
        plan_bits.append(alt_text.strip())

    # Add specific theme insight (skip generic 'advantage'/'crushing' noise)
    for k, desc in THEME_DESC.items():
        if k.lower() in th_low:
            plan_bits.append(desc)
            break

    return motif, " ".join(plan_bits).strip()


def analyze_tactic_reasoning(fen, played_uci=None, theme_hint="", depth=12, time_limit=0.22):
    cache_key = (fen, played_uci or "", theme_hint or "")
    if cache_key in _CACHE:
        return _CACHE[cache_key]

    try:
        board = chess.Board(fen)
    except Exception as e:
        return {"ok": False, "error": "Invalid FEN: " + str(e)}

    if board.is_checkmate():
        res = _describe_checkmate(board, theme_hint)
        _CACHE[cache_key] = res
        return res
    if board.is_stalemate() or board.is_game_over():
        res = {
            "ok": True,
            "is_checkmate": True,
            "eval": "0.00",
            "motif": "Drawn / Finished Position",
            "pv_line": "No legal moves remaining.",
            "summary": "Position is complete (draw/stalemate). No further moves exist.",
        }
        _CACHE[cache_key] = res
        return res

    sf_path = _find_sf_binary()
    if not sf_path:
        return {"ok": False, "error": "Stockfish binary not found"}

    with _LOCK:
        if cache_key in _CACHE:
            return _CACHE[cache_key]
        eng = None
        try:
            kw = {}
            if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
                kw["creationflags"] = subprocess.CREATE_NO_WINDOW
            eng = chess.engine.SimpleEngine.popen_uci(sf_path, **kw)
            try:
                eng.configure({"Hash": 16, "Threads": 1})
            except Exception:
                pass

            infos = eng.analyse(
                board,
                chess.engine.Limit(time=time_limit, depth=depth),
                multipv=2
            )
            if not isinstance(infos, list):
                infos = [infos]
            if not infos or not infos[0].get("pv"):
                return {
                    "ok": True,
                    "is_checkmate": False,
                    "eval": "0.00",
                    "motif": "Tactic Complete",
                    "pv_line": "Position decided.",
                    "summary": "Tactical sequence completed cleanly.",
                }

            best_info = infos[0]
            best_pv = best_info["pv"]
            best_move = best_pv[0]
            best_san = board.san(best_move)
            white_eval_str = _format_white_score(best_info["score"])
            side_cp = _score_to_cp(best_info["score"], board.turn)

            tmp = board.copy()
            pv_sans = []
            for mv in best_pv[:8]:
                if mv in tmp.legal_moves:
                    pv_sans.append(tmp.san(mv))
                    tmp.push(mv)
                else:
                    break

            gap_cp = 0
            alt_text = ""
            if len(infos) > 1 and infos[1].get("pv"):
                alt_move = infos[1]["pv"][0]
                alt_san = board.san(alt_move)
                alt_white_str = _format_white_score(infos[1]["score"])
                alt_side_cp = _score_to_cp(infos[1]["score"], board.turn)
                gap_cp = max(0, side_cp - alt_side_cp)
                if gap_cp >= 40:
                    alt_text = "2nd best %s (%s) drops %.1f pawns." % (alt_san, alt_white_str, gap_cp / 100.0)

            motif, summary = _build_coach_explanation(
                board, best_pv, white_eval_str, side_cp, gap_cp, alt_text, theme_hint
            )

            res = {
                "ok": True,
                "is_checkmate": False,
                "best_move_uci": best_move.uci(),
                "best_move_san": best_san,
                "eval": white_eval_str,
                "gap_pawns": round(gap_cp / 100.0, 2),
                "motif": motif,
                "pv_line": " ".join(pv_sans),
                "summary": summary,
            }
            if len(_CACHE) > 200:
                _CACHE.clear()
            _CACHE[cache_key] = res
            return res
        except Exception as e:
            return {"ok": False, "error": str(e)}
        finally:
            if eng:
                try:
                    eng.quit()
                except Exception:
                    pass


_P_EN = {
    chess.PAWN: "Pawn", chess.KNIGHT: "Knight", chess.BISHOP: "Bishop",
    chess.ROOK: "Rook", chess.QUEEN: "Queen", chess.KING: "King",
}
_P_HI = {
    chess.PAWN: "प्यादा", chess.KNIGHT: "घोड़ा", chess.BISHOP: "ऊँट",
    chess.ROOK: "हाथी", chess.QUEEN: "वज़ीर", chess.KING: "राजा",
}


def _describe_single_step(board, mv, lang="en"):
    side = "White" if board.turn == chess.WHITE else "Black"
    pc = board.piece_at(mv.from_square)
    pt = pc.piece_type if pc else chess.PAWN
    san = board.san(mv)
    to_sq = chess.square_name(mv.to_square)
    cap = board.piece_at(mv.to_square)
    is_cap = board.is_capture(mv)
    is_castle = board.is_castling(mv)
    b2 = board.copy(stack=False)
    b2.push(mv)
    is_mate = b2.is_checkmate()
    is_chk = b2.is_check()

    # Check if this move attacks a valuable enemy piece
    threat_pt = None
    opp = not board.turn
    for sq in b2.attacks(mv.to_square):
        tpc = b2.piece_at(sq)
        if tpc and tpc.color == opp and tpc.piece_type in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
            if threat_pt is None or PIECE_VAL.get(tpc.piece_type, 0) > PIECE_VAL.get(threat_pt, 0):
                threat_pt = tpc.piece_type

    p_en = _P_EN.get(pt, "Piece")
    p_hi = _P_HI.get(pt, "मोहरा")
    c_en = _P_EN.get(cap.piece_type, "Pawn") if cap else "Pawn"
    c_hi = _P_HI.get(cap.piece_type, "प्यादा") if cap else "प्यादा"
    t_en = _P_EN.get(threat_pt, "") if threat_pt else ""
    t_hi = _P_HI.get(threat_pt, "") if threat_pt else ""

    if lang == "hi":
        if is_mate:
            return "%s %s चलेगा — सीधी चेकमेट!" % (side, san)
        if is_castle:
            return "%s %s से कैसलिंग करके राजा को सुरक्षित करेगा" % (side, san)
        if mv.promotion:
            return "%s %s से प्यादा प्रमोट करके वज़ीर बनाएगा" % (side, san)
        if is_cap and is_chk:
            return "%s %s से %s मारकर चेक देगा" % (side, san, c_hi)
        if is_cap:
            return "%s %s से %s मार लेगा" % (side, san, c_hi)
        if is_chk:
            return "%s %s चलकर राजा को चेक देगा" % (side, san)
        if threat_pt:
            return "%s %s (%s %s पर) चलकर %s पर हमला करेगा" % (side, san, p_hi, to_sq, t_hi)
        return "%s %s (%s %s पर) चलेगा" % (side, san, p_hi, to_sq)

    if lang == "hinglish":
        if is_mate:
            return "%s %s khelega — seedhi Checkmate!" % (side, san)
        if is_castle:
            return "%s %s se castle karke King safe karega" % (side, san)
        if mv.promotion:
            return "%s %s se Pawn ko Queen banayega" % (side, san)
        if is_cap and is_chk:
            return "%s %s se %s maar kar Check dega" % (side, san, c_en)
        if is_cap:
            return "%s %s se %s capture kar lega" % (side, san, c_en)
        if is_chk:
            return "%s %s chal kar King ko Check dega" % (side, san)
        if threat_pt:
            return "%s %s (%s %s par) chal kar %s par attack karega" % (side, san, p_en, to_sq, t_en)
        return "%s %s (%s %s par) khelega" % (side, san, p_en, to_sq)

    # Default simple English
    if is_mate:
        return "%s plays %s — Checkmate!" % (side, san)
    if is_castle:
        return "%s castles (%s) for king safety" % (side, san)
    if mv.promotion:
        return "%s promotes the pawn (%s)" % (side, san)
    if is_cap and is_chk:
        return "%s plays %s, capturing the %s with check" % (side, san, c_en)
    if is_cap:
        return "%s plays %s, capturing the %s" % (side, san, c_en)
    if is_chk:
        return "%s gives check with %s" % (side, san)
    if threat_pt:
        return "%s plays %s (%s to %s), attacking the %s" % (side, san, p_en, to_sq, t_en)
    return "%s plays %s (%s to %s)" % (side, san, p_en, to_sq)


def _narrate_future_pv(board_after_first, pv_moves, lang="en", max_plies=6):
    if not pv_moves:
        return ""
    tmp = board_after_first.copy(stack=False)
    lines = []
    for idx, mv in enumerate(pv_moves[:max_plies]):
        if mv not in tmp.legal_moves:
            break
        desc = _describe_single_step(tmp, mv, lang=lang)
        lines.append("%d) %s" % (idx + 1, desc))
        tmp.push(mv)
    if not lines:
        return ""
    if lang == "hi":
        hdr = "आगे क्या होगा (अगली %d चालें):" % len(lines)
    elif lang == "hinglish":
        hdr = "Aage kya hoga (agli %d chaalein):" % len(lines)
    else:
        hdr = "What happens next (next %d moves):" % len(lines)
    return hdr + "\n" + "\n".join(lines)


def explain_blunder_attempt(fen_before, tried_uci="", best_uci="", lang="en", depth=11, time_limit=0.26):
    """Real-time Coach: explains in simple step-by-step language WHY the tried move fails
    (next 6-8 moves) and WHY the best move works (next 6-8 moves). 1GB RAM / Py3.7 safe."""
    try:
        board = chess.Board(fen_before)
    except Exception as e:
        return {"ok": False, "error": "Invalid FEN: " + str(e)}

    lang = str(lang or "en").strip().lower()
    if lang not in ("en", "hi", "hinglish"):
        lang = "en"

    mover = board.turn
    opp = not mover
    mover_lbl = "White" if mover == chess.WHITE else "Black"
    opp_lbl = "Black" if mover == chess.WHITE else "White"

    tried_mv, tried_san = None, ""
    if tried_uci and len(str(tried_uci).strip()) >= 4:
        try:
            cand = chess.Move.from_uci(str(tried_uci).strip()[:5])
            if cand in board.legal_moves:
                tried_mv = cand
                tried_san = board.san(cand)
        except Exception:
            tried_mv = None

    best_mv, best_san = None, ""
    if best_uci and len(str(best_uci).strip()) >= 4:
        try:
            cand_b = chess.Move.from_uci(str(best_uci).strip()[:5])
            if cand_b in board.legal_moves:
                best_mv = cand_b
                best_san = board.san(cand_b)
        except Exception:
            best_mv = None

    sf_path = _find_sf_binary()
    why_wrong = ""
    why_best = ""
    future_wrong_text = ""
    future_best_text = ""
    ref_uci, ref_san, ref_pv = "", "", ""

    with _LOCK:
        eng = None
        try:
            if sf_path:
                kw = {}
                if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
                    kw["creationflags"] = subprocess.CREATE_NO_WINDOW
                eng = chess.engine.SimpleEngine.popen_uci(sf_path, **kw)
                try:
                    eng.configure({"Hash": 16, "Threads": 1})
                except Exception:
                    pass

            # A. Explain WHY the user's tried move fails + 6-ply future narrative
            if tried_mv is not None:
                b_tr = board.copy(stack=False)
                b_tr.push(tried_mv)
                if b_tr.is_checkmate():
                    why_wrong = "%s delivers checkmate!" % tried_san
                elif eng is not None and not b_tr.is_game_over():
                    inf = eng.analyse(b_tr, chess.engine.Limit(time=time_limit, depth=depth))
                    if isinstance(inf, list):
                        inf = inf[0]
                    pv = inf.get("pv") or []
                    sc = inf.get("score")
                    ev_str = _format_white_score(sc) if sc else ""
                    opp_cp = _score_to_cp(sc, opp) if sc else 0
                    if pv:
                        rmv = pv[0]
                        ref_uci = rmv.uci()
                        ref_san = b_tr.san(rmv)
                        future_wrong_text = _narrate_future_pv(b_tr, pv, lang=lang, max_plies=6)

                        tmp = b_tr.copy(stack=False)
                        pv_s = []
                        for m in pv[:6]:
                            if m in tmp.legal_moves:
                                pv_s.append(tmp.san(m))
                                tmp.push(m)
                            else:
                                break
                        ref_pv = " ".join(pv_s)

                        if lang == "hi":
                            if sc and sc.pov(opp).is_mate() and (sc.pov(opp).mate() or 0) > 0:
                                why_wrong = "अगर आप %s चलते हैं, तो %s %s से सीधी चेकमेट बना लेता है।" % (tried_san, opp_lbl, ref_san)
                            elif opp_cp >= 150:
                                why_wrong = "अगर आप %s चलते हैं, तो %s %s (%s) चलकर बड़ा फ़ायदा उठा लेता है।" % (tried_san, opp_lbl, ref_san, ev_str)
                            else:
                                why_wrong = "अगर आप %s चलते हैं, तो %s %s (%s) से बच निकलता है और बढ़त कम हो जाती है।" % (tried_san, opp_lbl, ref_san, ev_str)
                        elif lang == "hinglish":
                            if sc and sc.pov(opp).is_mate() and (sc.pov(opp).mate() or 0) > 0:
                                why_wrong = "Agar aap %s khelte ho, to %s %s se forced checkmate kar dega." % (tried_san, opp_lbl, ref_san)
                            elif opp_cp >= 150:
                                why_wrong = "Agar aap %s khelte ho, to %s %s (%s) se aapko punish kar dega." % (tried_san, opp_lbl, ref_san, ev_str)
                            else:
                                why_wrong = "Agar aap %s khelte ho, to %s %s (%s) chal kar bach jayega aur aapka advantage kam ho jayega." % (tried_san, opp_lbl, ref_san, ev_str)
                        else:
                            if sc and sc.pov(opp).is_mate() and (sc.pov(opp).mate() or 0) > 0:
                                why_wrong = "If you play %s, %s forces checkmate starting with %s." % (tried_san, opp_lbl, ref_san)
                            elif opp_cp >= 150:
                                why_wrong = "If you play %s, %s punishes it with %s (%s) and takes over." % (tried_san, opp_lbl, ref_san, ev_str)
                            else:
                                why_wrong = "If you play %s, %s escapes with %s (%s) and reduces your advantage." % (tried_san, opp_lbl, ref_san, ev_str)
                if not why_wrong:
                    why_wrong = "%s lets %s off the hook." % (tried_san, opp_lbl)

            # B. Explain WHY the best move works + 6-ply future narrative
            if best_mv is not None:
                b_bs = board.copy(stack=False)
                b_bs.push(best_mv)
                best_ev = ""
                if eng is not None and not b_bs.is_game_over():
                    inf_b = eng.analyse(b_bs, chess.engine.Limit(time=0.22, depth=depth))
                    if isinstance(inf_b, list):
                        inf_b = inf_b[0]
                    if inf_b.get("score"):
                        best_ev = _format_white_score(inf_b["score"])
                    bpv = inf_b.get("pv") or []
                    if bpv:
                        future_best_text = _narrate_future_pv(b_bs, bpv, lang=lang, max_plies=6)

                ev_tag = (" (%s)" % best_ev) if best_ev else ""
                b_step = _describe_single_step(board, best_mv, lang=lang)
                if lang == "hi":
                    why_best = "सही चाल %s%s है — %s।" % (best_san, ev_tag, b_step)
                elif lang == "hinglish":
                    why_best = "Best move %s%s hai — %s." % (best_san, ev_tag, b_step)
                else:
                    why_best = "Best move is %s%s — %s." % (best_san, ev_tag, b_step)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        finally:
            if eng:
                try:
                    eng.quit()
                except Exception:
                    pass

    return {
        "ok": True,
        "tried_san": tried_san,
        "why_tried_wrong": why_wrong,
        "future_wrong_text": future_wrong_text,
        "best_san": best_san,
        "why_best_right": why_best,
        "future_best_text": future_best_text,
        "refutation_uci": ref_uci,
        "refutation_san": ref_san,
        "refutation_pv": ref_pv,
    }
