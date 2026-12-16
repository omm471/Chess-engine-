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


def explain_blunder_attempt(fen_before, tried_uci="", best_uci="", depth=10, time_limit=0.20):
    """Real-time Coach: explains WHY the user's tried move fails (opponent's exact refutation)
    and WHY the best move works (tactical/defensive motif + eval). 1GB RAM / Win7 Py3.7 safe."""
    try:
        board = chess.Board(fen_before)
    except Exception as e:
        return {"ok": False, "error": "Invalid FEN: " + str(e)}

    mover = board.turn
    opp = not mover
    mover_lbl = "White" if mover == chess.WHITE else "Black"
    opp_lbl = "Black" if mover == chess.WHITE else "White"
    p_names = {
        chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop",
        chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king",
    }

    tried_mv = None
    tried_san = ""
    if tried_uci and len(str(tried_uci).strip()) >= 4:
        try:
            cand = chess.Move.from_uci(str(tried_uci).strip()[:5])
            if cand in board.legal_moves:
                tried_mv = cand
                tried_san = board.san(cand)
        except Exception:
            tried_mv = None

    best_mv = None
    best_san = ""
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
    ref_uci = ""
    ref_san = ""
    ref_pv = ""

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

            # A. Explain WHY the user's tried move fails
            if tried_mv is not None:
                b_tr = board.copy(stack=False)
                b_tr.push(tried_mv)
                if b_tr.is_checkmate():
                    why_wrong = "%s actually delivers checkmate!" % tried_san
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
                        tmp = b_tr.copy(stack=False)
                        pv_s = []
                        for m in pv[:4]:
                            if m in tmp.legal_moves:
                                pv_s.append(tmp.san(m))
                                tmp.push(m)
                            else:
                                break
                        ref_pv = " ".join(pv_s)

                        b_ref = b_tr.copy(stack=False)
                        b_ref.push(rmv)
                        cap_pc = b_tr.piece_at(rmv.to_square)
                        motif_txt = ""
                        if chess_classifier is not None:
                            try:
                                ms = chess_classifier.detect_tactical_motifs(b_tr, rmv, b_ref) or []
                                if ms and ms[0].get("text"):
                                    motif_txt = ms[0]["text"]
                            except Exception:
                                pass

                        if b_ref.is_checkmate():
                            why_wrong = "After %s, %s plays %s — immediate checkmate!" % (tried_san, opp_lbl, ref_san)
                        elif sc and sc.pov(opp).is_mate() and (sc.pov(opp).mate() or 0) > 0:
                            m_in = abs(sc.pov(opp).mate())
                            why_wrong = "After %s, %s forces checkmate in %d starting with %s (%s)." % (tried_san, opp_lbl, m_in, ref_san, ref_pv)
                        elif cap_pc is not None and cap_pc.piece_type != chess.PAWN:
                            why_wrong = "After %s, %s replies %s (%s), winning your %s (%s)." % (tried_san, opp_lbl, ref_san, ev_str, p_names.get(cap_pc.piece_type, "piece"), ref_pv)
                        elif motif_txt:
                            why_wrong = "After %s, %s punishes with %s (%s) — %s" % (tried_san, opp_lbl, ref_san, ev_str, motif_txt)
                        elif opp_cp >= 150:
                            why_wrong = "After %s, %s replies %s (%s) and takes a winning attack (%s)." % (tried_san, opp_lbl, ref_san, ev_str, ref_pv)
                        else:
                            why_wrong = "After %s, %s answers %s (%s), letting %s equalize or escape (%s)." % (tried_san, opp_lbl, ref_san, ev_str, opp_lbl, ref_pv)
                if not why_wrong:
                    why_wrong = "%s gives %s counterplay or misses the strongest tactical continuation." % (tried_san, opp_lbl)

            # B. Explain WHY the best move works
            if best_mv is not None:
                b_bs = board.copy(stack=False)
                b_bs.push(best_mv)
                best_ev = ""
                if eng is not None and not b_bs.is_game_over():
                    inf_b = eng.analyse(b_bs, chess.engine.Limit(time=0.14, depth=depth))
                    if isinstance(inf_b, list):
                        inf_b = inf_b[0]
                    if inf_b.get("score"):
                        best_ev = _format_white_score(inf_b["score"])

                b_motif = ""
                if chess_classifier is not None:
                    try:
                        bms = chess_classifier.detect_tactical_motifs(board, best_mv, b_bs) or []
                        useful = [m["text"] for m in bms if m.get("id") not in ("check",) and m.get("text")]
                        if useful:
                            b_motif = " ".join(useful[:2])
                    except Exception:
                        pass

                ev_tag = (" (%s)" % best_ev) if best_ev else ""
                if b_bs.is_checkmate():
                    why_best = "%s delivers checkmate immediately!" % best_san
                elif b_motif:
                    why_best = "%s%s works because: %s" % (best_san, ev_tag, b_motif)
                elif board.is_capture(best_mv):
                    cp_p = board.piece_at(best_mv.to_square)
                    vn = p_names.get(cp_p.piece_type, "piece") if cp_p else "pawn"
                    why_best = "%s%s cleanly captures the %s and keeps %s in full control." % (best_san, ev_tag, vn, mover_lbl)
                else:
                    why_best = "%s%s defends key threats and keeps %s's pieces active." % (best_san, ev_tag, mover_lbl)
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
        "best_san": best_san,
        "why_best_right": why_best,
        "refutation_uci": ref_uci,
        "refutation_san": ref_san,
        "refutation_pv": ref_pv,
    }

