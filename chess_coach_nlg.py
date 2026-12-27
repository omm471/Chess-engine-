# -*- coding: utf-8 -*-
"""
Johnny Chess — Human Strategy & Chess-Book Coach Engine (v3.0)
==============================================================
Combines Stockfish PV + chess_classifier.py + coach_nlg/strategy_lens.py
to produce human GM-style coaching explanations (English + Hinglish) with
strategic principles, visual threat_arrows, exact eval/material math & macro plans.
"""

import chess

try:
    import chess_classifier as cc
except Exception:
    cc = None

try:
    from coach_nlg import strategy_lens as sl
except Exception:
    sl = None

PIECE_VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
PIECE_NAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}
CENTER_SQS = {chess.D4, chess.E4, chess.D5, chess.E5}


def _sq(s): return chess.square_name(s)
def _side(c): return "White" if c == chess.WHITE else "Black"
def _pushed(board, move):
    b = board.copy(stack=False)
    b.push(move)
    return b
def _see(board_after, square):
    try: return cc.static_exchange_eval(board_after, square) if cc else 0
    except Exception: return 0
def _motifs(board, move):
    try: return cc.detect_tactical_motifs(board, move) if cc else []
    except Exception: return []
def _mat_balance(board, pov):
    return sum((PIECE_VAL.get(pc.piece_type, 0) if pc.color == pov else -PIECE_VAL.get(pc.piece_type, 0)) for pc in board.piece_map().values())


def _fmt_eval(cp_pov, mover_color, mate_pov=None):
    if mate_pov is not None and mate_pov != 0:
        wm = mate_pov if mover_color == chess.WHITE else -mate_pov
        return ("+M%d" % abs(wm)) if wm > 0 else ("-M%d" % abs(wm))
    if cp_pov is None: return "0.0"
    wcp = float(cp_pov) if mover_color == chess.WHITE else -float(cp_pov)
    if abs(wcp) >= 8400:
        m = max(1, int(round((10000.0 - abs(wcp)) / 100.0)))
        return ("+M%d" % m) if wcp > 0 else ("-M%d" % m)
    return "%+.1f" % (wcp / 100.0)


def _who_is_ahead(cp_pov, mate_pov, mover_color, lang):
    me, opp = _side(mover_color), _side(not mover_color)
    if mate_pov is not None and mate_pov != 0:
        if mate_pov > 0: return ("%s has checkmate in %d" % (me, abs(mate_pov))) if lang == "en" else ("%s ka %d moves mein checkmate lag raha hai" % (me, abs(mate_pov)))
        return ("%s has checkmate in %d" % (opp, abs(mate_pov))) if lang == "en" else ("%s ka %d moves mein checkmate lag raha hai" % (opp, abs(mate_pov)))
    cp = float(cp_pov or 0)
    if cp >= 450: return ("%s is completely winning" % me) if lang == "en" else ("%s bilkul jeetne ki halat mein hai" % me)
    if cp >= 180: return ("%s has a clear winning advantage" % me) if lang == "en" else ("%s ke paas bada advantage hai" % me)
    if cp >= 70: return ("%s is slightly better" % me) if lang == "en" else ("%s thoda aage hai" % me)
    if cp > -70: return "both sides are equal" if lang == "en" else "dono barabar hain"
    if cp > -180: return ("%s is slightly better" % opp) if lang == "en" else ("%s thoda aage hai" % opp)
    if cp > -450: return ("%s has a clear winning advantage" % opp) if lang == "en" else ("%s ke paas bada advantage aa gaya hai" % opp)
    return ("%s is completely winning" % opp) if lang == "en" else ("%s bilkul jeetne ki halat mein hai" % opp)


def _direct_attacks(board_after, move, opp):
    moved = board_after.piece_at(move.to_square)
    if not moved or moved.piece_type == chess.KING: return []
    my_val = PIECE_VAL[moved.piece_type]
    out = []
    for s in board_after.attacks(move.to_square):
        pc = board_after.piece_at(s)
        if not pc or pc.color != opp or pc.piece_type == chess.KING: continue
        t_val = PIECE_VAL[pc.piece_type]
        undef = not board_after.is_attacked_by(opp, s)
        if t_val > my_val or (t_val >= 3 and undef) or t_val >= 5:
            out.append((t_val * 10 + (15 if undef else 0), pc.piece_type, s, undef))
    out.sort(key=lambda x: -x[0])
    return out


def _prophylaxis_king_facts(board, move):
    p = board.piece_at(move.from_square)
    if not p or p.piece_type != chess.KING or board.is_castling(move) or board.is_check(): return []
    me, opp = board.turn, not board.turn
    me_s, opp_s = _side(me), _side(opp)
    ff, fr = chess.square_file(move.from_square), chess.square_rank(move.from_square)
    tf, tr = chess.square_file(move.to_square), chess.square_rank(move.to_square)
    after = _pushed(board, move)
    out = []

    own_p = [s for s in board.pieces(chess.PAWN, me) if chess.square_file(s) == ff]
    opp_h = [(s, pc.piece_type) for s, pc in board.piece_map().items()
             if pc.color == opp and pc.piece_type in (chess.ROOK, chess.QUEEN) and chess.square_file(s) == ff]
    if tf != ff and (not own_p or opp_h):
        fname = "abcdefgh"[ff]
        if opp_h:
            hs, hpt = opp_h[0]
            out.append((
                "Sidesteps the dangerous %s-file: %s's king leaves the same column as %s's %s on %s, shutting down x-ray tactics." % (fname, me_s, opp_s, PIECE_NAME[hpt], _sq(hs)),
                "Khatarnak %s-file se king side kiya: %s ka king %s ke %s (%s) ki seedhi line se hat jata hai, jisse x-ray tactics band ho jati hain." % (fname, me_s, opp_s, PIECE_NAME[hpt], _sq(hs)),
            ))
        else:
            out.append(("Steps off the open %s-file to a safer corner on %s." % (fname, _sq(move.to_square)),
                        "Open %s-file se hatkar king ko safe corner %s par rakh deta hai." % (fname, _sq(move.to_square))))

    for bsq, pc in board.piece_map().items():
        if pc.color != opp or pc.piece_type not in (chess.BISHOP, chess.QUEEN): continue
        if abs(chess.square_file(bsq) - ff) == abs(chess.square_rank(bsq) - fr) and abs(chess.square_file(bsq) - tf) != abs(chess.square_rank(bsq) - tr):
            out.append(("Breaks the diagonal alignment with %s's %s on %s, preventing surprise checks." % (opp_s, PIECE_NAME[pc.piece_type], _sq(bsq)),
                        "%s ke %s (%s) ke diagonal se hat jata hai, taaki achanak check na lag sake." % (opp_s, PIECE_NAME[pc.piece_type], _sq(bsq))))
            break

    for sq_att in after.attacks(move.to_square):
        pc = after.piece_at(sq_att)
        if pc and pc.color == me and pc.piece_type == chess.PAWN and sq_att not in board.attacks(move.from_square):
            out.append(("Over-protects the %s pawn so %s's other pieces are free to attack." % (_sq(sq_att), me_s),
                        "%s pawn ko king ka extra support mil jata hai, jisse baaki pieces freely attack kar sakte hain." % _sq(sq_att)))
            break
    return out


def _human_step_facts(board, move, prev_cap_sq=None):
    me, opp = board.turn, not board.turn
    me_s, opp_s = _side(me), _side(opp)
    p = board.piece_at(move.from_square)
    if p is None: return []
    pt = p.piece_type
    from_sq, to_sq = move.from_square, move.to_square
    to_s, from_s = _sq(to_sq), _sq(from_sq)
    after = _pushed(board, move)
    facts = []

    if after.is_checkmate():
        return [("Checkmate on %s! %s's king has zero escape squares left." % (to_s, opp_s),
                 "%s par seedha checkmate! %s ke king ke paas bhaagne ka koi raasta nahi." % (to_s, opp_s))]

    if board.is_check():
        if pt == chess.KING:
            facts.append(("Forced off %s by the check, stepping to %s and losing shelter." % (from_s, to_s),
                          "Check ki wajah se majbooran %s se hatkar %s par aana padta hai." % (from_s, to_s)))
        elif board.is_capture(move):
            vic = board.piece_at(to_sq)
            vn = PIECE_NAME[vic.piece_type] if vic else "piece"
            facts.append(("Eliminates the checking %s on %s to get out of check." % (vn, to_s),
                          "Check dene wale %s ko %s par maar kar check khatam karta hai." % (vn, to_s)))
        else:
            facts.append(("Interposes the %s on %s to block the check." % (PIECE_NAME[pt], to_s),
                          "Check rokne ke liye %s ko %s par beech mein lagata hai." % (PIECE_NAME[pt], to_s)))
        return facts

    direct_hits = _direct_attacks(after, move, opp)
    if direct_hits and not board.is_capture(move):
        _pri, t_pt, t_sq, is_undef = direct_hits[0]
        t_name, t_s = PIECE_NAME[t_pt], _sq(t_sq)
        if t_pt == chess.QUEEN:
            facts.append(("Attacks %s's queen on %s with tempo, forcing it to retreat." % (opp_s, t_s),
                          "%s ki queen (%s par) par tempo attack karta hai, jisse queen ko hatna padega." % (opp_s, t_s)))
        elif pt == chess.PAWN:
            facts.append(("Pushes to %s and kicks %s's %s on %s with tempo." % (to_s, opp_s, t_name, t_s),
                          "%s par pawn badhakar %s ke %s (%s) ko tempo ke saath bhagata hai." % (to_s, opp_s, t_name, t_s)))
        else:
            facts.append(("Targets %s's %s%s on %s, forcing %s onto the defensive." % (opp_s, "undefended " if is_undef else "", t_name, t_s, opp_s),
                          "%s ke %s%s (%s) par seedha pressure banata hai, jisse %s defense mein aa jata hai." % (opp_s, "bina support wale " if is_undef else "", t_name, t_s, opp_s)))

    vic = board.piece_at(to_sq)
    is_ep = board.is_en_passant(move)
    if vic or is_ep:
        v_pt = chess.PAWN if is_ep else vic.piece_type
        v_val = PIECE_VAL[v_pt]
        if prev_cap_sq is not None and prev_cap_sq == to_sq:
            fn_en = (" and takes control of the open %s-file" % to_s[0]) if pt == chess.ROOK else ""
            fn_hi = (" aur open %s-file par kabza karta hai" % to_s[0]) if pt == chess.ROOK else ""
            facts.append(("Recaptures on %s to keep material level%s." % (to_s, fn_en),
                          "%s par wapas capture karke material barabar rakhta hai%s." % (to_s, fn_hi)))
        else:
            net = v_val - _see(after, to_sq)
            if net >= 2:
                facts.append(("Wins %s's %s on %s cleanly (+%d pts material)." % (opp_s, PIECE_NAME[v_pt], to_s, net),
                              "%s par %s ka %s clean maarkar +%d points material jeet leta hai." % (to_s, opp_s, PIECE_NAME[v_pt], net)))
            else:
                facts.append(("Captures the %s on %s to open lines or trade pieces." % (PIECE_NAME[v_pt], to_s),
                              "%s par %s capture karke lines kholta hai ya pieces trade karta hai." % (to_s, PIECE_NAME[v_pt])))

    if move.promotion:
        facts.append(("Promotes the pawn on %s into a brand-new %s!" % (to_s, PIECE_NAME[move.promotion]),
                      "%s par pawn ko naye %s mein promote kar leta hai!" % (to_s, PIECE_NAME[move.promotion])))

    for m in _motifs(board, move):
        mid = m.get("id", "")
        if mid == "royal_fork": facts.append(("Executes a royal fork on %s, attacking king and queen together." % to_s, "%s par royal fork lagata hai - king aur queen dono attack mein." % to_s))
        elif mid == "fork": facts.append(("Forks two of %s's targets at once from %s." % (opp_s, to_s), "%s se %s ke do pieces par ek saath fork lagata hai." % (to_s, opp_s)))
        elif mid == "pin": facts.append(("Pins %s's piece from %s so it cannot move freely." % (opp_s, to_s), "%s se %s ke piece ko pin kar deta hai." % (to_s, opp_s)))
        elif mid == "skewer": facts.append(("Skewers %s's major piece from %s to win what sits behind it." % (opp_s, to_s), "%s se skewer lagakar peeche rakha piece target karta hai." % to_s))
        elif mid == "mate_threat": facts.append(("Creates an immediate checkmate threat on the next turn.", "Agli hi chaal par seedha checkmate ka khatra bana deta hai."))
        elif mid == "stops_mate": facts.append(("Stops %s's immediate checkmate threat right in time." % opp_s, "%s ka seedha checkmate threat bilkul sahi waqt par rok deta hai." % opp_s))

    if board.is_castling(move):
        facts.append(("Castles %s's king to safety and brings the rook into active play." % me_s, "Castle karke %s ke king ko safe aur rook ko active laata hai." % me_s))
    facts.extend(_prophylaxis_king_facts(board, move))

    home_r = 0 if me == chess.WHITE else 7
    to_f = chess.square_file(to_sq)
    rel_r = chess.square_rank(to_sq) if me == chess.WHITE else (7 - chess.square_rank(to_sq))
    if not facts:
        if pt in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(from_sq) == home_r:
            facts.append(("Develops %s's %s to %s, fighting for the center and clearing the back rank." % (me_s, PIECE_NAME[pt], to_s),
                          "%s ke %s ko %s par develop karke center aur castling ki tayyari karta hai." % (me_s, PIECE_NAME[pt], to_s)))
        elif pt == chess.ROOK and not any(chess.square_file(s) == to_f for s in after.pieces(chess.PAWN, me)):
            facts.append(("Seizes the open %s-file with the rook to prepare a deep infiltration." % to_s[0],
                          "Rook ko open %s-file par laakar puri line par control leta hai." % to_s[0]))
        elif pt == chess.PAWN:
            if to_sq in CENTER_SQS:
                facts.append(("Claims central space on %s and opens diagonals for %s's bishops." % (to_s, me_s),
                              "%s par center space leta hai aur %s ke bishops ke liye diagonals kholta hai." % (to_s, me_s)))
            elif rel_r >= 5:
                facts.append(("Drives the advanced pawn to %s, closing in on promotion." % to_s,
                              "Pawn ko %s par aage badhakar promotion ka pressure banata hai." % to_s))
            else:
                facts.append(("Pushes the wing pawn to %s to launch an advance or claim space." % to_s,
                              "Wing pawn ko %s par aage badhakar attack ya space banata hai." % to_s))
        elif after.is_check():
            facts.append(("Gives check from %s, seizing the initiative and forcing %s's king to respond." % (to_s, opp_s),
                          "%s se check dekar %s ke king ko force karta hai." % (to_s, opp_s)))
        else:
            facts.append(("Repositions %s's %s to %s to coordinate with the rest of the army." % (me_s, PIECE_NAME[pt], to_s),
                          "%s ke %s ko %s par le jakar baaki pieces ke saath coordinate karta hai." % (me_s, PIECE_NAME[pt], to_s)))

    return facts[:3]


def _walk_steps(board, uci_list, pov, max_len=5, first_is_hang=False):
    b = board.copy(stack=False)
    start_mat = _mat_balance(b, pov)
    steps, prev_cap_sq = [], None
    for idx, u in enumerate((uci_list or [])[:max_len]):
        try: mv = chess.Move.from_uci(str(u))
        except Exception: break
        if mv not in b.legal_moves: break
        was_cap = b.is_capture(mv)
        me_s, san = _side(b.turn), b.san(mv)
        p = b.piece_at(mv.from_square)
        pt = p.piece_type if p else chess.PAWN
        to_s, after = _sq(mv.to_square), _pushed(b, mv)
        if idx == 0 and first_is_hang:
            en_s = "places %s's %s directly into enemy fire on %s" % (me_s, PIECE_NAME[pt], to_s)
            hi_s = "%s ka %s seedhe khatre mein %s par rakh deta hai" % (me_s, PIECE_NAME[pt], to_s)
        else:
            f0 = _human_step_facts(b, mv, prev_cap_sq=prev_cap_sq)
            en_s = f0[0][0].rstrip(".") if f0 else ("plays " + san)
            hi_s = f0[0][1].rstrip(".") if f0 else (san + " chalta hai")

        steps.append({
            "san": san, "uci": mv.uci(), "from": _sq(mv.from_square), "to": to_s,
            "is_user": (b.turn == pov), "side": me_s, "fen_after": after.fen(),
            "threat_arrows": sl.compute_step_threat_arrows(after, mv) if sl else [],
            "en": "%s plays %s: %s." % (me_s, san, en_s),
            "hinglish": "%s %s chalta hai: %s." % (me_s, san, hi_s),
        })
        prev_cap_sq = mv.to_square if was_cap else None
        b.push(mv)
        if b.is_game_over(): break
    return steps, (_mat_balance(b, pov) - start_mat)


def _step_bullets(steps, mat_delta, cp_pov, mate_pov, mover_color, lang):
    out = ["Step %d: %s" % (i, st["en" if lang == "en" else "hinglish"]) for i, st in enumerate(steps[:4], 1)]
    who = _who_is_ahead(cp_pov, mate_pov, mover_color, lang)
    ev = _fmt_eval(cp_pov, mover_color, mate_pov)
    if mat_delta >= 2:
        out.append(("Result: %s wins +%d points of material - %s (Eval: %s)." % (_side(mover_color), mat_delta, who, ev)) if lang == "en"
                   else ("Natija: %s +%d points material jeet leta hai - %s (Eval: %s)." % (_side(mover_color), mat_delta, who, ev)))
    elif mat_delta <= -2:
        out.append(("Result: %s drops %d points of material - %s (Eval: %s)." % (_side(mover_color), abs(mat_delta), who, ev)) if lang == "en"
                   else ("Natija: %s ka %d points material chala jata hai - %s (Eval: %s)." % (_side(mover_color), abs(mat_delta), who, ev)))
    else:
        out.append(("Result: Material stays equal, and %s (Eval: %s)." % (who, ev)) if lang == "en"
                   else ("Natija: Material barabar rehta hai, aur %s (Eval: %s)." % (who, ev)))
    return out


def analyze(fen, played_uci, best_pv, played_pv=None, cp_best=0, cp_played=0,
            mate_best=None, mate_played=None, gap=0, is_book=False):
    board = chess.Board(fen)
    me, opp = board.turn, not board.turn
    me_s, opp_s = _side(me), _side(opp)
    move = chess.Move.from_uci(played_uci)
    if move not in board.legal_moves:
        raise ValueError("illegal played move")

    pv_moves = [chess.Move.from_uci(u) for u in (best_pv or []) if u and len(u) >= 4]
    best = pv_moves[0] if (pv_moves and pv_moves[0] in board.legal_moves) else move
    after_played = _pushed(board, move)
    ref_moves = [chess.Move.from_uci(u) for u in (played_pv or []) if u and len(u) >= 4]
    same = (best == move)
    if same: ref_moves = pv_moves[1:]

    loss_cp = 0 if same else max(0, float(cp_best or 0) - float(cp_played or 0))
    reply = ref_moves[0] if (ref_moves and ref_moves[0] in after_played.legal_moves) else None

    lens = sl.evaluate_human_strategy(board, move, best, cp_best, cp_played, opp_reply_move=reply) if sl else {
        "game_phase": "middlegame", "castling_situation": "none", "strategic_principle": "piece_craft",
        "material_diff": 0, "played_flaw_insights": [], "best_plan_insights": [],
        "macro_plan": ("Improve your least active piece.", "Apne sabse kam active piece ko behtar square par laao."),
    }

    played_cap_val = PIECE_VAL.get(board.piece_type_at(move.to_square), 0)
    hung_pt, hung_sq, hung_loss = None, None, 0
    if not same and reply and after_played.is_capture(reply):
        vic = after_played.piece_at(reply.to_square)
        if vic and vic.color == me and vic.piece_type != chess.KING:
            sg = _see(after_played, reply.to_square)
            net_drop = sg - (played_cap_val if reply.to_square == move.to_square else 0)
            if net_drop >= 2:
                hung_pt, hung_sq, hung_loss = vic.piece_type, reply.to_square, net_drop

    mated_allowed = (mate_played is not None and mate_played < 0 and not same and not (mate_best is not None and mate_best < 0))
    missed_mate = (mate_best is not None and mate_best > 0 and not same and not (mate_played is not None and mate_played > 0))
    found_mate = (mate_played is not None and mate_played > 0 and (same or after_played.is_checkmate()))

    sac_info = {}
    try:
        if cc: sac_info = cc.detect_piece_sacrifice(board, move) or {}
    except Exception:
        sac_info = {}
    is_sac = bool(sac_info.get("is_sacrifice"))

    best_proph = _prophylaxis_king_facts(board, best)
    best_motifs = [m.get("id", "") for m in _motifs(board, best)]
    is_best_tactical = bool(
        (mate_best and mate_best > 0) or board.is_capture(best) or board.gives_check(best)
        or any(k in mid for mid in best_motifs for k in ("fork", "pin", "skewer", "discovered", "deflection", "back_rank", "trapped"))
    )

    if found_mate: arch = "forced_mate_found"
    elif mated_allowed: arch = "allowed_checkmate"
    elif missed_mate: arch = "missed_checkmate"
    elif hung_pt is not None and loss_cp >= 150: arch = "hanging_piece_blunder"
    elif loss_cp >= 220: arch = "tactical_blunder"
    elif loss_cp >= 110 and is_best_tactical: arch = "missed_tactic"
    elif same and is_sac: arch = "brilliant_sacrifice"
    elif same and gap >= 110: arch = "great_only_move"
    elif best_proph and (same or loss_cp >= 45): arch = "prophylaxis_king_safety"
    elif lens["game_phase"] == "endgame" and (same or loss_cp >= 45): arch = "endgame_technique"
    elif lens["game_phase"] == "opening" and loss_cp >= 45 and not is_book: arch = "opening_mistake"
    elif loss_cp >= 45 or lens["best_plan_insights"]: arch = "positional_strategy"
    else: arch = "solid_plan"

    san_p, san_b = board.san(move), board.san(best)
    ev_best_str, ev_played_str = _fmt_eval(cp_best, me, mate_best), _fmt_eval(cp_played, me, mate_played)
    pts_drop, gap_pts = round(loss_cp / 100.0, 1), round(float(gap or 0) / 100.0, 1)

    best_steps, best_mat_d = _walk_steps(board, [m.uci() for m in (pv_moves or [best])], me, max_len=5)
    played_steps, played_mat_d = _walk_steps(
        board, [move.uci()] + [m.uci() for m in ref_moves], me, max_len=5,
        first_is_hang=(hung_sq == move.to_square and hung_pt is not None)
    )
    best_facts, played_facts = _human_step_facts(board, best), _human_step_facts(board, move)

    BADGES = {
        "forced_mate_found": ("Forced Checkmate!", "Forced Checkmate!"),
        "allowed_checkmate": ("Blunder - Mate Allowed", "Blunder - Mate De Diya"),
        "missed_checkmate": ("Missed Checkmate!", "Checkmate Miss Hua!"),
        "hanging_piece_blunder": ("Free Piece Blunder", "Free Piece Blunder"),
        "tactical_blunder": ("Tactical Blunder", "Bada Blunder"),
        "missed_tactic": ("Missed Tactic", "Tactic Miss Hui"),
        "brilliant_sacrifice": ("Brilliant Sacrifice !!", "Brilliant Sacrifice !!"),
        "great_only_move": ("Great Only-Move !", "Great Move !"),
        "prophylaxis_king_safety": ("King Safety First", "Pehle King Safety"),
        "opening_mistake": ("Opening Principle", "Opening Principle"),
        "endgame_technique": ("Endgame Technique", "Endgame Technique"),
        "positional_strategy": ("Human Strategy", "Positional Strategy"),
        "solid_plan": ("Solid Plan", "Solid Plan"),
    }
    b_en, b_hi = BADGES.get(arch, ("Coach Analysis", "Coach Analysis"))

    def pack(lang):
        is_en = (lang == "en")
        idx = 0 if is_en else 1
        who_pl, who_bs = _who_is_ahead(cp_played, mate_played, me, lang), _who_is_ahead(cp_best, mate_best, me, lang)
        sections = []

        if not same and loss_cp >= 45:
            if arch == "hanging_piece_blunder" and hung_pt is not None:
                vn, vp = PIECE_NAME[hung_pt], PIECE_VAL[hung_pt]
                rep_san = after_played.san(reply) if reply else ""
                s1_title = ("1. Why %s Is a Blunder (-%d pts Material)" % (san_p, hung_loss)) if is_en else ("1. %s Blunder Kyun Hai (-%d pts Nuksaan)" % (san_p, hung_loss))
                s1_intro = (
                    ("Always check your opponent's captures before moving: after %s, %s's %s (%d pts) on %s is left hanging! %s immediately plays %s, so %s (Eval %s -> %s)." % (
                        san_p, me_s, vn, vp, _sq(hung_sq), opp_s, rep_san, who_pl, ev_best_str, ev_played_str
                    )) if is_en else (
                        "Move chalne se pehle opponent ke Checks aur Captures check karo: %s ke baad %s ka %s (%d points) %s par free mein reh gaya! %s turant %s maar kar %d points aage nikal jata hai (%s, Eval %s -> %s)." % (
                            san_p, me_s, vn, vp, _sq(hung_sq), opp_s, rep_san, hung_loss, who_pl, ev_best_str, ev_played_str
                        )
                    )
                )
            elif arch == "allowed_checkmate":
                s1_title = ("1. Why %s Loses on the Spot" % san_p) if is_en else ("1. %s Se Seedha Checkmate Kyun Lag Raha Hai" % san_p)
                s1_intro = (("%s drops the guard on %s's king and walks straight into %s's forced checkmate (%s)." % (san_p, me_s, opp_s, ev_played_str)) if is_en
                            else ("%s chalne se %s ke king ka defense toot gaya aur %s ko seedha forced checkmate (%s) mil gaya." % (san_p, me_s, opp_s, ev_played_str)))
            else:
                sev = "Blunder" if loss_cp >= 220 else ("Mistake" if loss_cp >= 110 else "Inaccuracy")
                s1_title = ("1. The Human Flaw Behind %s (%s | %s -> %s)" % (san_p, sev, ev_best_str, ev_played_str)) if is_en else ("1. %s Mein Asli Kami Kya Thi (%s | %s -> %s)" % (san_p, sev, ev_best_str, ev_played_str))
                if lens["played_flaw_insights"]:
                    s1_intro = lens["played_flaw_insights"][0][idx]
                elif len(played_steps) >= 2:
                    rep_line = played_steps[1]["en" if is_en else "hinglish"]
                    s1_intro = (("%s lets %.1f pawns slip away because %s Now %s." % (san_p, pts_drop, rep_line, who_pl)) if is_en
                                else ("%s se %.1f pawns ka advantage chala gaya kyunki %s Ab %s." % (san_p, pts_drop, rep_line, who_pl)))
                else:
                    s1_intro = (("%s gives away %.1f points of evaluation (%s -> %s), so %s." % (san_p, pts_drop, ev_best_str, ev_played_str, who_pl)) if is_en
                                else ("%s se %.1f points ka advantage chala gaya (%s -> %s), ab %s." % (san_p, pts_drop, ev_best_str, ev_played_str, who_pl)))

            s1_bullets = [x[idx] for x in lens["played_flaw_insights"][1:]] + _step_bullets(played_steps, played_mat_d, cp_played, mate_played, me, lang)
            sections.append({"title": s1_title, "intro": s1_intro, "bullets": s1_bullets, "tone": "bad"})

            s2_title = ("2. How a Grandmaster Plays Here: %s (Eval: %s)" % (san_b, ev_best_str)) if is_en else ("2. Grandmaster Soch: %s Kyun Best Hai (Eval: %s)" % (san_b, ev_best_str))
            if lens["best_plan_insights"]:
                s2_intro = lens["best_plan_insights"][0][idx]
                s2_bullets = [x[idx] for x in lens["best_plan_insights"][1:]] + [r[idx] for r in best_facts[:2]]
            else:
                s2_intro = (("Instead of %s, %s follows sound strategy (%s - %s):" % (san_p, san_b, ev_best_str, who_bs)) if is_en
                            else ("%s ki jagah %s bilkul solid chess principle follow karta hai (%s - %s):" % (san_p, san_b, ev_best_str, who_bs)))
                s2_bullets = [r[idx] for r in best_facts[:2]]
            if best_steps and len(best_steps) >= 2:
                s2_bullets.extend(_step_bullets(best_steps, best_mat_d, cp_best, mate_best, me, lang))
            sections.append({"title": s2_title, "intro": s2_intro, "bullets": s2_bullets, "tone": "good"})

        else:
            if arch == "great_only_move":
                s1_title = ("1. Why %s Is a Great Move (!) (Eval: %s)" % (san_p, ev_best_str)) if is_en else ("1. %s Great Move (!) Kyun Hai (Eval: %s)" % (san_p, ev_best_str))
                s1_intro = (("Spot on! %s is the ONLY move that keeps %s on top (%s) - every alternative dropped by %.1f+ points!" % (san_p, me_s, ev_best_str, max(1.0, gap_pts))) if is_en
                            else ("Zabardast! Is position mein sirf %s hi %s ka advantage (%s) bachata hai - koi aur move %.1f+ points kamzor tha!" % (san_p, me_s, ev_best_str, max(1.0, gap_pts))))
            elif arch == "brilliant_sacrifice":
                sv = sac_info.get("net_offer", 2)
                s1_title = ("1. Why %s Is Brilliant (!!) (Eval: %s)" % (san_p, ev_best_str)) if is_en else ("1. %s Brilliant (!!) Kyun Hai (Eval: %s)" % (san_p, ev_best_str))
                s1_intro = (("%s sacrifices %d points of material, yet Stockfish gives %s (%s) because accepting it hands over an unstoppable attack:" % (san_p, sv, ev_best_str, who_bs)) if is_en
                            else ("%s mein %d points material offer ho raha hai, phir bhi Stockfish ise %s (%s) deta hai kyunki opponent ise lekar phas jata hai:" % (san_p, sv, ev_best_str, who_bs)))
            else:
                s1_title = ("1. The Strategic Idea Behind %s (Eval: %s)" % (san_p, ev_best_str)) if is_en else ("1. %s Ke Peeche Ki Strategy (Eval: %s)" % (san_p, ev_best_str))
                s1_intro = lens["best_plan_insights"][0][idx] if lens["best_plan_insights"] else (
                    ("%s is a strong choice (%s - %s). Here is why it fits the position:" % (san_p, ev_best_str, who_bs)) if is_en
                    else ("%s ek bilkul sahi chaal hai (%s - %s). Dekho yeh position mein kaise fit hota hai:" % (san_p, ev_best_str, who_bs))
                )
            s1_bullets = [x[idx] for x in lens["best_plan_insights"][1:]] + [r[idx] for r in (played_facts or best_facts)]
            sections.append({"title": s1_title, "intro": s1_intro, "bullets": s1_bullets[:3], "tone": "good"})

            if best_steps:
                sections.append({"title": ("2. Follow-Up Continuation" if is_en else "2. Aage Kya Hoga (Step by Step)"),
                                 "intro": "", "bullets": _step_bullets(best_steps, best_mat_d, cp_best, mate_best, me, lang), "tone": "info"})

        tip_title = ("How to Think in This Position" if is_en else "Is Position Mein Kaise Sochein")
        if arch == "great_only_move": tip_title = "Why This Earned Great (!)" if is_en else "Yeh Great Move (!) Kyun Hai"
        elif arch == "hanging_piece_blunder": tip_title = "How to Stop Dropping Pieces" if is_en else "Free Pieces Dena Kaise Rokein"
        elif lens["strategic_principle"] == "converting_simplification": tip_title = "Converting When Ahead" if is_en else "Aage Hone Par Kaise Jeetein"
        elif lens["strategic_principle"] == "defending_down_material": tip_title = "Defending When Behind" if is_en else "Peeche Hone Par Defense"
        elif lens["game_phase"] == "endgame": tip_title = "Endgame Strategy"

        headline = (
            ("%s Blundered - %s Was Best" % (san_p, san_b)) if (not same and loss_cp >= 220 and is_en)
            else ("%s Blunder Tha - %s Chalna Tha" % (san_p, san_b)) if (not same and loss_cp >= 220)
            else ("%s Beats %s Strategically" % (san_b, san_p)) if (not same and loss_cp >= 45 and is_en)
            else ("%s Se Behtar %s Tha" % (san_p, san_b)) if (not same and loss_cp >= 45)
            else ("%s - Great Only-Move!" % san_p) if (arch == "great_only_move" and is_en)
            else ("%s - Zabardast Great Move!" % san_p) if arch == "great_only_move"
            else ("%s - Strong Strategic Move!" % san_p) if is_en
            else ("%s - Sahi Strategic Move!" % san_p)
        )

        return {
            "badge_tag": b_en if is_en else b_hi,
            "headline": headline,
            "sections": sections,
            "coach_summary": " ".join(s["intro"] for s in sections if s["intro"]),
            "tip_title": tip_title,
            "key_takeaway": lens["macro_plan"][idx],
            "played_breakdown": " ".join(s["en" if is_en else "hinglish"] for s in played_steps[:4]) if not same else "",
            "best_breakdown": " ".join(s["en" if is_en else "hinglish"] for s in best_steps[:4]),
        }

    return {
        "ok": True, "archetype": arch, "strategic_principle": lens["strategic_principle"],
        "best_san": san_b, "played_san": san_p, "is_best": same,
        "eval_best_str": ev_best_str, "eval_played_str": ev_played_str, "points_lost": pts_drop,
        "best_steps": best_steps, "played_steps": played_steps,
        "en": pack("en"), "hinglish": pack("hinglish"),
    }


if __name__ == "__main__":
    import time
    cases = [
        ("1. 35. Bf4 vs Bc3", "3r2k1/1p2bppp/p1n1q3/4p3/8/5N2/PPPBQPPP/3R2K1 w - - 0 35",
         "d2f4", ["d2c3", "e5e4", "d1d8", "e7d8"], ["e5e4", "d1d8", "c6d8", "f3d4"], -50, -160, 40),
        ("2. 12. g4 vs Kb1", "2rq1rk1/pp1bppbp/3p1np1/8/3NP3/2N1BP2/PPPQ2PP/2KR3R w - - 0 12",
         "g2g4", ["c1b1", "a7a6", "g2g4", "b7b5"], ["c8c3", "d2c3", "f6e4", "c3e1"], 130, -10, 0),
        ("3. Down Knight Trade", "4r1k1/ppp2ppp/8/8/8/5N2/PPP2PPP/4R1K1 b - - 0 25",
         "e8e1", ["g8f8", "e1e8", "f8e8"], ["f3e1", "g8f8"], -260, -340, 0),
        ("4. Forced Check Escape Kf1", "4r1k1/6pp/8/8/8/8/5pPP/3R2K1 w - - 0 42",
         "g1f1", ["g1f1", "e8e1"], [], -500, -500, 0),
        ("5. Uncastled King Break", "r1bqk2r/ppp2ppp/2np1n2/4p3/2B1P3/2N2N2/PPPP1PPP/R1BQ1RK1 w kq - 0 6",
         "h2h3", ["d2d4", "e5d4", "f3d4"], ["f8e7", "d2d4"], 90, 20, 0),
        ("6. True Outpost Nd5", "r2r2k1/pp3pbp/3p1qp1/4p3/4P3/P1N2P2/1P1Q2PP/1K1R3R w - - 0 18",
         "c3d5", ["c3d5", "f6e6"], [], 210, 210, 80),
    ]
    t0 = time.time()
    for name, fen, uci, bpv, ppv, cb, cp, gap in cases:
        t1 = time.time()
        r = analyze(fen, uci, bpv, ppv, cb, cp, gap=gap)
        print("[OK] %s | %s | %.1f ms" % (name, r["strategic_principle"], (time.time() - t1) * 1000.0))
    print("ALL 6 HUMAN STRATEGY COACH v3.0 TESTS PASSED! Total: %.1f ms" % ((time.time() - t0) * 1000.0))
