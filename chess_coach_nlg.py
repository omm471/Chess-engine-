# -*- coding: utf-8 -*-
"""
Johnny Chess — Grandmaster Chess-Book Style Coach NLG Engine (v2.0)
===================================================================
Zero-LLM, pure-Python offline coach that writes structured, multi-section,
book-style explanations in English & Hinglish with exact Eval Shift,
Material Points, Board Reasons, 4-6 Ply Narrated Line & Golden Rule.
"""

import chess

try:
    import chess_classifier as cc
except Exception:
    cc = None

PIECE_VAL = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}

PIECE_NAME = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
}

CENTER_SQS = {chess.D4, chess.E4, chess.D5, chess.E5}
EXT_CENTER_SQS = {
    chess.C3, chess.D3, chess.E3, chess.F3,
    chess.C4, chess.F4, chess.C5, chess.F5,
    chess.C6, chess.D6, chess.E6, chess.F6,
}


def _sq(s):
    return chess.square_name(s)


def _side_en(color):
    return "White" if color == chess.WHITE else "Black"


def _pushed(board, move):
    b = board.copy(stack=False)
    b.push(move)
    return b


def _see(board_after, square):
    try:
        return cc.static_exchange_eval(board_after, square) if cc else 0
    except Exception:
        return 0


def _motifs(board, move):
    try:
        return cc.detect_tactical_motifs(board, move) if cc else []
    except Exception:
        return []


def _mat_balance(board, pov):
    tot = 0
    for pc in board.piece_map().values():
        v = PIECE_VAL.get(pc.piece_type, 0)
        tot += v if pc.color == pov else -v
    return tot


def _fmt_cp_white(cp_pov, mover_color, mate_pov=None):
    if mate_pov is not None and mate_pov != 0:
        wm = mate_pov if mover_color == chess.WHITE else -mate_pov
        return ("+M%d" % abs(wm)) if wm > 0 else ("-M%d" % abs(wm))
    if cp_pov is None:
        return "0.0"
    wcp = float(cp_pov) if mover_color == chess.WHITE else -float(cp_pov)
    if abs(wcp) >= 8400:
        m = max(1, int(round((10000.0 - abs(wcp)) / 100.0)))
        return ("+M%d" % m) if wcp > 0 else ("-M%d" % m)
    return "%+.1f" % (wcp / 100.0)


def _advantage_owner(cp_pov, mate_pov, mover_color, lang):
    me = _side_en(mover_color)
    opp = _side_en(not mover_color)
    if mate_pov is not None and mate_pov != 0:
        if mate_pov > 0:
            return ("%s has a forced checkmate in %d" % (me, abs(mate_pov))) if lang == "en" else ("%s ka %d moves mein forced checkmate hai" % (me, abs(mate_pov)))
        return ("%s has a forced checkmate in %d" % (opp, abs(mate_pov))) if lang == "en" else ("%s ka %d moves mein forced checkmate hai" % (opp, abs(mate_pov)))
    cp = float(cp_pov or 0)
    if cp >= 450:
        return ("%s is completely winning" % me) if lang == "en" else ("%s completely winning position mein hai" % me)
    if cp >= 180:
        return ("%s holds a clear winning advantage" % me) if lang == "en" else ("%s ke paas clear winning advantage hai" % me)
    if cp >= 70:
        return ("%s has a comfortable edge" % me) if lang == "en" else ("%s ke paas achi edge hai" % me)
    if cp > -70:
        return "The position is roughly equal" if lang == "en" else "Position lagbhag barabar (equal) hai"
    if cp > -180:
        return ("%s holds a comfortable edge" % opp) if lang == "en" else ("%s ke paas advantage aa gaya hai" % opp)
    if cp > -450:
        return ("%s holds a clear winning advantage" % opp) if lang == "en" else ("%s clear winning position mein pahunch gaya hai" % opp)
    return ("%s is completely winning" % opp) if lang == "en" else ("%s completely winning ho gaya hai" % opp)


def _find_opponent_threat_if_pass(board):
    if board.is_check():
        return None
    b = board.copy(stack=False)
    b.push(chess.Move.null())
    best, gain = None, 1
    for m in b.legal_moves:
        a = _pushed(b, m)
        if a.is_checkmate():
            return ("mate", m, b.san(m), 100)
        v = b.piece_at(m.to_square)
        if v and v.piece_type != chess.KING:
            g = PIECE_VAL[v.piece_type] - _see(a, m.to_square)
            if g > gain:
                best, gain = ("win", m, b.san(m), g), g
    return best


def _find_direct_targets(board_after, move, opp):
    moved = board_after.piece_at(move.to_square)
    if not moved or moved.piece_type == chess.KING:
        return []
    opp_k = board_after.king(opp)
    out = []
    for s in board_after.attacks(move.to_square):
        pc = board_after.piece_at(s)
        if not pc or pc.color != opp or pc.piece_type == chess.KING:
            continue
        val = PIECE_VAL[pc.piece_type]
        undef = not board_after.is_attacked_by(opp, s)
        near_k = opp_k is not None and chess.square_distance(s, opp_k) <= 1
        if val >= 3 or undef or near_k:
            out.append((val + (5 if undef else 0), pc.piece_type, s, undef, near_k))
    out.sort(key=lambda x: -x[0])
    return out


def _analyze_prophylaxis_king(board, move):
    p = board.piece_at(move.from_square)
    if not p or p.piece_type != chess.KING or board.is_castling(move) or board.is_check():
        return []
    me = board.turn
    opp = not me
    ff, fr = chess.square_file(move.from_square), chess.square_rank(move.from_square)
    tf, tr = chess.square_file(move.to_square), chess.square_rank(move.to_square)
    after = _pushed(board, move)
    bullets = []

    own_pawns_file = [s for s in board.pieces(chess.PAWN, me) if chess.square_file(s) == ff]
    opp_heavies_file = [
        (s, pc.piece_type) for s, pc in board.piece_map().items()
        if pc.color == opp and pc.piece_type in (chess.ROOK, chess.QUEEN) and chess.square_file(s) == ff
    ]
    if tf != ff and (not own_pawns_file or opp_heavies_file):
        fname = "abcdefgh"[ff]
        if opp_heavies_file:
            hs, hpt = opp_heavies_file[0]
            bullets.append((
                "Sidesteps the dangerous %s-file: Your king on %s stood directly on the same file as %s's %s on %s, inviting exchange sacrifices and x-ray tactics." % (
                    fname, _sq(move.from_square), _side_en(opp), PIECE_NAME[hpt], _sq(hs)
                ),
                "Khatarnak %s-file se king ko side kar liya: Tumhara king %s par seedhe %s ke %s (%s) ki line mein khada tha, jahan se tactics aur exchange sacrifices aa sakte the." % (
                    fname, _sq(move.from_square), _side_en(opp), PIECE_NAME[hpt], _sq(hs)
                ),
            ))
        else:
            bullets.append((
                "Gets off the open %s-file: Moving the king from %s to %s removes it from a half-open file before enemy rooks can line up against it." % (
                    fname, _sq(move.from_square), _sq(move.to_square)
                ),
                "Open %s-file se king safe kiya: %s se %s par aane se king open line se hat jata hai, jisse opponent ke rooks ko direct attack nahi milta." % (
                    fname, _sq(move.from_square), _sq(move.to_square)
                ),
            ))

    for bsq, pc in board.piece_map().items():
        if pc.color != opp or pc.piece_type not in (chess.BISHOP, chess.QUEEN):
            continue
        if abs(chess.square_file(bsq) - ff) == abs(chess.square_rank(bsq) - fr):
            if abs(chess.square_file(bsq) - tf) != abs(chess.square_rank(bsq) - tr):
                bullets.append((
                    "Breaks the dangerous diagonal alignment: On %s, your king sat on the same diagonal as %s's %s on %s, risking surprise checks or pins along that diagonal." % (
                        _sq(move.from_square), _side_en(opp), PIECE_NAME[pc.piece_type], _sq(bsq)
                    ),
                    "Khatarnak diagonal se king hataya: %s par tumhara king %s ke %s (%s) ke same diagonal par tha, jisse achanak check ya pin lag sakta tha." % (
                        _sq(move.from_square), _side_en(opp), PIECE_NAME[pc.piece_type], _sq(bsq)
                    ),
                ))
                break

    for sq_att in after.attacks(move.to_square):
        pc = after.piece_at(sq_att)
        if pc and pc.color == me and pc.piece_type == chess.PAWN and sq_att not in board.attacks(move.from_square):
            bullets.append((
                "Over-protects the %s pawn: Moving to %s adds a solid king defender to %s, freeing your rook and queen to join the attack without babysitting that pawn." % (
                    _sq(sq_att), _sq(move.to_square), _sq(sq_att)
                ),
                "%s pawn ko extra protection mili: %s par aakar king khud %s pawn ko defend karta hai, jisse tumhare baaki pieces free hokar attack kar sakte hain." % (
                    _sq(sq_att), _sq(move.to_square), _sq(sq_att)
                ),
            ))
            break

    return bullets


def _analyze_move_reasons(board, move):
    me = board.turn
    opp = not me
    p = board.piece_at(move.from_square)
    if p is None:
        return []
    pt = p.piece_type
    from_sq = move.from_square
    to_sq = move.to_square
    to_s = _sq(to_sq)
    from_s = _sq(from_sq)
    after = _pushed(board, move)
    reasons = []

    if after.is_checkmate():
        return [(
            "Delivers immediate checkmate on %s - the enemy king has zero escape squares and no way to block or capture." % to_s,
            "%s par seedha checkmate! Opponent ke king ke paas na bhaagne ki jagah hai, na block karne ka raasta." % to_s,
        )]

    m_list = _motifs(board, move)
    seen_m = set()
    for m in m_list:
        mid = m.get("id", "")
        if mid in seen_m or mid in ("check",):
            continue
        seen_m.add(mid)
        if mid == "royal_fork":
            reasons.append((
                "Executes a devastating royal fork on %s, attacking the enemy king and queen at the same time so the queen must fall." % to_s,
                "%s par zabardast royal fork lagata hai - king aur queen dono ek saath attack mein aate hain aur queen girni tay hai." % to_s,
            ))
        elif mid == "fork":
            reasons.append((
                "Creates a double attack (fork) from %s, forcing the opponent to leave one of the two attacked targets behind." % to_s,
                "%s se double attack (fork) lagata hai - opponent dono targets ko ek saath nahi bacha sakta." % to_s,
            ))
        elif mid == "pin":
            reasons.append((
                "Establishes a strong pin along the line from %s, freezing an enemy defender so it cannot move freely." % to_s,
                "%s se tagda pin lagata hai, jisse opponent ka defender freeze ho jata hai aur hil nahi sakta." % to_s,
            ))
        elif mid == "skewer":
            reasons.append((
                "Sets up a skewer from %s, forcing a valuable piece to step aside and exposing the piece behind it." % to_s,
                "%s se skewer lagata hai - aage wala bada piece hatne par peeche rakha piece free mein gir jata hai." % to_s,
            ))
        elif mid in ("discovered_check", "discovered_attack"):
            reasons.append((
                "Unleashes a hidden discovered attack by clearing the line behind %s." % from_s,
                "%s se hatkar peeche chhupa hua discovered attack khol deta hai." % from_s,
            ))
        elif mid == "back_rank":
            reasons.append((
                "Exploits the opponent's trapped king on the back rank, creating unstoppable mating threats.",
                "Opponent ke back rank par phanse hue king ki kamzori pakadta hai aur mate ka khatra banata hai.",
            ))
        elif mid == "trapped_piece":
            reasons.append((
                "Cuts off the escape squares and traps an enemy piece.",
                "Opponent ke piece ke saare escape squares band karke use trap kar leta hai.",
            ))
        elif mid == "stops_mate":
            reasons.append((
                "Neutralizes the opponent's immediate checkmate threat right in time.",
                "Opponent ka seedha checkmate threat bilkul sahi waqt par rok deta hai.",
            ))
        elif mid == "mate_threat":
            reasons.append((
                "Sets up an immediate checkmate threat on the very next turn, seizing total initiative.",
                "Agli hi chaal par seedha checkmate ka threat banakar pura control apne haath mein le leta hai.",
            ))

    victim = board.piece_at(to_sq)
    is_ep = board.is_en_passant(move)
    if victim or is_ep:
        v_pt = chess.PAWN if is_ep else victim.piece_type
        v_val = PIECE_VAL[v_pt]
        see_loss = _see(after, to_sq)
        net = v_val - see_loss
        if net >= 2:
            reasons.append((
                "Wins the enemy %s (%d pts) on %s cleanly (+%d net material gain)." % (PIECE_NAME[v_pt], v_val, to_s, net),
                "%s par opponent ka %s (%d points) clean capture karke +%d points material aage nikal jata hai." % (to_s, PIECE_NAME[v_pt], v_val, net),
            ))
        elif v_val > 0:
            reasons.append((
                "Captures the %s (%d pt%s) on %s to simplify or clear key lines." % (PIECE_NAME[v_pt], v_val, "s" if v_val > 1 else "", to_s),
                "%s par %s (%d point%s) capture karke position aur lines open karta hai." % (to_s, PIECE_NAME[v_pt], v_val, "s" if v_val > 1 else ""),
            ))

    if move.promotion:
        reasons.append((
            "Promotes the pawn on %s into a brand-new %s (+8 material swing!)." % (to_s, PIECE_NAME[move.promotion]),
            "%s par pawn ko naye %s mein promote karke game mein massive material advantage le leta hai." % (to_s, PIECE_NAME[move.promotion]),
        ))

    if board.is_castling(move):
        side_str = "kingside" if chess.square_file(to_sq) > 4 else "queenside"
        reasons.append((
            "Castles %s, tucking the king safely out of the center while bringing the rook into active play." % side_str,
            "%s castle karke king ko center ke khatre se safe karta hai aur rook ko game mein active laata hai." % side_str,
        ))

    reasons.extend(_analyze_prophylaxis_king(board, move))

    thr = _find_opponent_threat_if_pass(board)
    if thr and not after.is_check():
        tkind, tmv, tsan, tgain = thr
        if tkind == "mate":
            stopped = tmv not in after.legal_moves or not _pushed(after, tmv).is_checkmate()
            if stopped and "stops_mate" not in seen_m:
                reasons.append((
                    "Directly stops %s's checkmate threat (%s) on %s." % (_side_en(opp), tsan, _sq(tmv.to_square)),
                    "%s ke seedhe checkmate threat (%s) ko %s par rok deta hai." % (_side_en(opp), tsan, _sq(tmv.to_square)),
                ))
        else:
            v_after = after.piece_at(tmv.to_square)
            stopped = (tmv not in after.legal_moves) or (v_after is None) or (PIECE_VAL[v_after.piece_type] - _see(_pushed(after, tmv), tmv.to_square) <= 1)
            if stopped:
                reasons.append((
                    "Defends against %s's immediate threat of %s (which would have won ~%d points on %s)." % (_side_en(opp), tsan, tgain, _sq(tmv.to_square)),
                    "%s ke %s threat ko rok deta hai (varna %s par lagbhag %d points ka nuksaan hota)." % (_side_en(opp), tsan, _sq(tmv.to_square), tgain),
                ))

    home_r = 0 if me == chess.WHITE else 7
    if pt in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(from_sq) == home_r:
        ctrl_center = [_sq(s) for s in after.attacks(to_sq) if s in CENTER_SQS]
        if ctrl_center:
            c_txt = " and ".join(ctrl_center[:2])
            reasons.append((
                "Develops your %s off the back rank to %s, immediately fighting for central squares (%s) and helping you castle faster." % (PIECE_NAME[pt], to_s, c_txt),
                "Back rank se %s ko %s par develop karta hai, jo center squares (%s) control karta hai aur castling ka raasta kholta hai." % (PIECE_NAME[pt], to_s, c_txt),
            ))
        else:
            reasons.append((
                "Develops your %s to %s, bringing a fresh piece into the battle instead of leaving it idle on the back rank." % (PIECE_NAME[pt], to_s),
                "%s ko %s par develop karke apni army ko game mein active laata hai." % (PIECE_NAME[pt], to_s),
            ))

    if pt == chess.PAWN and not move.promotion:
        f = chess.square_file(to_sq)
        r = chess.square_rank(to_sq)
        passed = not any(
            abs(chess.square_file(s) - f) <= 1 and ((chess.square_rank(s) > r) if me == chess.WHITE else (chess.square_rank(s) < r))
            for s in after.pieces(chess.PAWN, opp)
        )
        if to_sq in CENTER_SQS:
            reasons.append((
                "Stakes a direct claim in the center on %s, grabbing space and opening diagonals for your bishops and queen." % to_s,
                "%s par seedha center control leta hai, space badhata hai aur apne bishops/queen ke liye lines kholta hai." % to_s,
            ))
        elif passed and ((me == chess.WHITE and r >= 4) or (me == chess.BLACK and r <= 3)):
            steps_left = (7 - r) if me == chess.WHITE else r
            reasons.append((
                "Pushes your passed pawn to %s - only %d square%s away from promoting into a new queen, tying down enemy pieces." % (to_s, steps_left, "s" if steps_left > 1 else ""),
                "Passed pawn ko %s par aage badhata hai - promotion se sirf %d kadam door, jisse opponent ke pieces ise rokne mein bandh jate hain." % (to_s, steps_left),
            ))
        elif to_sq in EXT_CENTER_SQS:
            reasons.append((
                "Reinforces your central pawn structure via %s and restricts enemy minor pieces from jumping forward." % to_s,
                "%s chal kar center structure mazboot karta hai aur opponent ke pieces ke jump squares rokta hai." % to_s,
            ))
        else:
            k_sq = after.king(me)
            is_true_luft = (
                k_sq is not None
                and chess.square_rank(k_sq) == home_r
                and chess.square_file(k_sq) in (0, 1, 6, 7)
                and f in (0, 1, 6, 7)
                and abs(chess.square_file(k_sq) - f) <= 1
                and chess.square_distance(k_sq, from_sq) == 1
                and abs(chess.square_rank(to_sq) - chess.square_rank(from_sq)) == 1
            )
            if is_true_luft:
                reasons.append((
                    "Creates breathing room (luft) on %s for your castled king, preventing future back-rank checkmates." % to_s,
                    "Castled king ke liye %s par escape window (luft) banata hai, taaki aage back-rank checkmate na lag sake." % to_s,
                ))
            else:
                reasons.append((
                    "Advances the pawn to %s to gain wing space and challenge enemy control on adjacent squares." % to_s,
                    "%s pawn aage badhakar space gain karta hai aur opponent ke pieces par pressure banata hai." % to_s,
                ))

    to_f = chess.square_file(to_sq)
    rel_r = chess.square_rank(to_sq) if me == chess.WHITE else (7 - chess.square_rank(to_sq))
    if pt == chess.ROOK:
        own_p = [s for s in after.pieces(chess.PAWN, me) if chess.square_file(s) == to_f]
        opp_p = [s for s in after.pieces(chess.PAWN, opp) if chess.square_file(s) == to_f]
        if not own_p:
            ftype = "completely open" if not opp_p else "half-open"
            reasons.append((
                "Places the rook on the %s %s-file, maximizing its long-range power and threatening to infiltrate." % (ftype, to_s[0]),
                "Rook ko %s %s-file par laata hai, jahan se woh puri file par heavy pressure daal sake." % (ftype, to_s[0]),
            ))
        if rel_r == 6:
            reasons.append((
                "Invades the 7th rank on %s, attacking enemy pawns from the side and restricting the enemy king." % to_s,
                "Rook 7th rank (%s) par ghus kar opponent ke pawns aur king dono par dabav banata hai." % to_s,
            ))
    elif pt == chess.KNIGHT and rel_r in (4, 5):
        if any(after.piece_type_at(s) == chess.PAWN for s in after.attackers(me, to_sq)):
            reasons.append((
                "Plants a dominant knight outpost on %s supported by your own pawn, radiating pressure deep into enemy territory." % to_s,
                "%s par pawn support ke saath strong knight outpost banata hai, jahan se enemy camp mein lagatar khatra bana rehta hai." % to_s,
            ))

    targs = _find_direct_targets(after, move, opp)
    if targs and not victim:
        _pri, t_pt, t_sq, is_undef, _nk = targs[0]
        if is_undef or PIECE_VAL[t_pt] > PIECE_VAL[pt]:
            reasons.append((
                "Puts immediate pressure on %s's %s%s on %s, forcing them onto the defensive." % (
                    _side_en(opp), "undefended " if is_undef else "", PIECE_NAME[t_pt], _sq(t_sq)
                ),
                "%s ke %s%s (%s) par seedha attack banata hai, jisse opponent ko defense karna padega." % (
                    _side_en(opp), "undefended " if is_undef else "", PIECE_NAME[t_pt], _sq(t_sq)
                ),
            ))

    if not reasons:
        m_before = sum(1 for lm in board.legal_moves if lm.from_square == from_sq)
        m_after = len(after.attacks(to_sq))
        if pt == chess.KING:
            npm = sum(PIECE_VAL[pc.piece_type] for pc in board.piece_map().values() if pc.piece_type != chess.PAWN)
            if npm <= 14:
                reasons.append((
                    "Activates your king toward %s - in the endgame, an active king is worth a full extra piece." % to_s,
                    "Endgame mein king ko %s ki taraf active laata hai - endgame mein active king ek extra piece jitna powerful hota hai." % to_s,
                ))
            else:
                reasons.append((
                    "Tucks the king to %s to stay away from enemy checks and tactical lines." % to_s,
                    "King ko %s par le jakar tactical lines aur checks se bachata hai." % to_s,
                ))
        elif m_after > m_before + 1:
            reasons.append((
                "Improves your %s from %s to a more active square on %s (increasing its scope from %d to %d squares)." % (PIECE_NAME[pt], from_s, to_s, m_before, m_after),
                "%s ko %s se zyada active square %s par shift karta hai, jisse uski range aur control badhta hai." % (PIECE_NAME[pt], from_s, to_s),
            ))
        else:
            reasons.append((
                "Coordinates your %s on %s to support your pieces and prepare your next plan." % (PIECE_NAME[pt], to_s),
                "%s ko %s par coordinate karke position ko solid rakhta hai aur agle plan ki tayyari karta hai." % (PIECE_NAME[pt], to_s),
            ))

    return reasons[:3]


def _step_desc(board, move, pov, is_hanging_blunder_step=False):
    me = board.turn
    san = board.san(move)
    p = board.piece_at(move.from_square)
    pt = p.piece_type if p else chess.PAWN
    to_s = _sq(move.to_square)
    after = _pushed(board, move)
    vic = board.piece_at(move.to_square)
    is_ep = board.is_en_passant(move)

    if after.is_checkmate():
        en, hi = "delivers checkmate!", "seedha checkmate kar deta hai!"
    elif is_hanging_blunder_step:
        en = "places the %s into direct enemy attack on %s" % (PIECE_NAME[pt], to_s)
        hi = "%s ko seedhe attack ke neeche %s par rakh deta hai" % (PIECE_NAME[pt], to_s)
    elif move.promotion:
        pn = PIECE_NAME[move.promotion]
        en = "promotes to a %s on %s%s" % (pn, to_s, " with check" if after.is_check() else "")
        hi = "%s par naya %s promote kar leta hai%s" % (to_s, pn, " (check ke saath)" if after.is_check() else "")
    elif vic or is_ep:
        v_pt = chess.PAWN if is_ep else vic.piece_type
        v_val = PIECE_VAL[v_pt]
        en = "captures the %s (%d pt%s) on %s%s" % (PIECE_NAME[v_pt], v_val, "s" if v_val > 1 else "", to_s, " with check" if after.is_check() else "")
        hi = "%s par %s (%d point%s) capture karta hai%s" % (to_s, PIECE_NAME[v_pt], v_val, "s" if v_val > 1 else "", " aur check deta hai" if after.is_check() else "")
    elif board.is_castling(move):
        en, hi = "castles to safety", "castle karke king safe karta hai"
    elif after.is_check():
        en = "gives check from %s, forcing the king to react" % to_s
        hi = "%s se check dekar king ko force karta hai" % to_s
    else:
        r0 = _analyze_move_reasons(board, move)
        if r0:
            en = r0[0][0].split(":")[0].rstrip(".")
            en = en[0].lower() + en[1:] if en else ("plays " + san)
            hi = r0[0][1].split(":")[0].rstrip(".")
        else:
            en = "moves the %s to %s" % (PIECE_NAME[pt], to_s)
            hi = "%s ko %s par le jata hai" % (PIECE_NAME[pt], to_s)

    return {
        "san": san,
        "uci": move.uci(),
        "from": _sq(move.from_square),
        "to": to_s,
        "is_user": (me == pov),
        "side": _side_en(me),
        "fen_after": after.fen(),
        "en": "%s: %s - %s." % (_side_en(me), san, en),
        "hinglish": "%s: %s - %s." % (_side_en(me), san, hi),
        "act_en": en,
        "act_hi": hi,
    }


def _walk_line(board, uci_list, pov, max_len=6, first_is_hang=False):
    b = board.copy(stack=False)
    start_mat = _mat_balance(b, pov)
    out = []
    for idx, u in enumerate((uci_list or [])[:max_len]):
        try:
            mv = chess.Move.from_uci(str(u))
        except Exception:
            break
        if mv not in b.legal_moves:
            break
        out.append(_step_desc(b, mv, pov, is_hanging_blunder_step=(idx == 0 and first_is_hang)))
        b.push(mv)
        if b.is_game_over():
            break
    mat_delta = _mat_balance(b, pov) - start_mat
    return out, mat_delta


def _narrate_sequence(steps_list, mat_delta, cp_pov, mate_pov, mover_color, lang):
    if not steps_list:
        return ""
    sents = []
    for idx, st in enumerate(steps_list[:5]):
        san = st["san"]
        who = st["side"]
        act = st["act_en"] if lang == "en" else st["act_hi"]
        if idx == 0:
            sents.append(("First, %s plays %s (%s)." % (who, san, act)) if lang == "en" else ("Sabse pehle %s %s chalta hai (%s)." % (who, san, act)))
        elif idx == 1:
            sents.append(("In response, %s hits back with %s (%s)." % (who, san, act)) if lang == "en" else ("Iske jawab mein %s %s khelta hai (%s)." % (who, san, act)))
        elif idx == 2:
            sents.append(("Then %s continues %s (%s)," % (who, san, act)) if lang == "en" else ("Phir %s %s chalta hai (%s)," % (who, san, act)))
        elif idx == 3:
            sents.append(("and %s answers with %s (%s)." % (who, san, act)) if lang == "en" else ("aur %s %s se jawab deta hai (%s)." % (who, san, act)))
        else:
            sents.append(("Next comes %s (%s)." % (san, act)) if lang == "en" else ("Aage %s aata hai (%s)." % (san, act)))

    adv = _advantage_owner(cp_pov, mate_pov, mover_color, lang)
    ev_txt = _fmt_cp_white(cp_pov, mover_color, mate_pov)
    if mat_delta >= 2:
        mat_s = ("you come out +%d points of material ahead" % mat_delta) if lang == "en" else ("tum +%d points material aage nikal jate ho" % mat_delta)
        sents.append(("Bottom line: %s - %s (Eval: %s)." % (mat_s, adv.lower(), ev_txt)) if lang == "en" else ("Natija: %s - %s (Eval: %s)." % (mat_s, adv, ev_txt)))
    elif mat_delta <= -2:
        mat_s = ("you drop %d points of material" % abs(mat_delta)) if lang == "en" else ("tumhara %d points material chala jata hai" % abs(mat_delta))
        sents.append(("Bottom line: %s - %s (Eval: %s)." % (mat_s, adv.lower(), ev_txt)) if lang == "en" else ("Natija: %s - %s (Eval: %s)." % (mat_s, adv, ev_txt)))
    else:
        sents.append(("Bottom line: material stays balanced, and %s (Eval: %s)." % (adv.lower(), ev_txt)) if lang == "en" else ("Natija: material barabar rehta hai, aur %s (Eval: %s)." % (adv, ev_txt)))
    return " ".join(sents)


def _golden_rule(arch, victim_pt, lang):
    rules = {
        "allowed_checkmate": (
            "Never ignore your own King's safety. Before making any move, scan every check the opponent can give on the very next turn.",
            "Apne King ki safety kabhi ignore mat karo. Har move se pehle dekho ki opponent agli chaal par koi check ya mate toh nahi de raha."
        ),
        "missed_checkmate": (
            "Always calculate Checks first! When the enemy king is exposed or short of escape squares, a forcing check sequence often ends the game on the spot.",
            "Hamesha sabse pehle Checks calculate karo! Jab enemy king khula ho ya uske escape squares kam hon, aksar forced checkmate mil jata hai."
        ),
        "hanging_piece_blunder": (
            "Use the 2-second Blunder Check before letting go of a piece: count enemy attackers vs your defenders on the destination square. Never hand over a %s (%d pts) for free!" % (
                PIECE_NAME.get(victim_pt, "piece"), PIECE_VAL.get(victim_pt, 3)
            ),
            "Move chalne se pehle 2-second Blunder Check karo: jis square par piece rakh rahe ho wahan kitne enemy attackers hain aur kitne defenders. Apna %s (%d points) kabhi free mein mat do!" % (
                PIECE_NAME.get(victim_pt, "piece"), PIECE_VAL.get(victim_pt, 3)
            )
        ),
        "tactical_blunder": (
            "Checks, Captures, and Threats work both ways - always ask 'What is my opponent's nastiest reply after my move?' before committing.",
            "Move chalne se pehle hamesha khud se poochho: 'Meri is chaal ke baad opponent ka sabse khatarnak jawab kya hoga?'"
        ),
        "missed_tactic": (
            "Whenever enemy pieces sit undefended or lined up on the same file/diagonal, pause and look for forcing moves (Checks, Captures, Attacks) - tactics win games instantly.",
            "Jab bhi opponent ke pieces undefended hon ya ek line mein khade hon, ruk kar Checks, Captures aur Attacks scan karo - wahi se winning shot milta hai."
        ),
        "brilliant_sacrifice": (
            "In chess, activity and King attacks often outweigh raw material. A sacrifice is sound when concrete forcing follow-ups either force mate or win back more than you gave.",
            "Chess mein sirf material points hi sab kuch nahi hote - agar sacrifice se King attack ya forced tactic nikalti hai, toh material dena winning hota hai."
        ),
        "prophylaxis_king_safety": (
            "Secure your own house before starting a pawn storm. When castled on opposite wings or facing an open file, one quiet King-safety move (like Kb1/Kh1) kills the opponent's entire counterplay.",
            "Attack start karne se pehle apna ghar safe karo. Open file ya opposite-side castling mein ek quiet King-safety move (jaise Kb1/Kh1) opponent ka pura counterplay khatam kar deta hai."
        ),
        "critical_defensive_save": (
            "Great defenders spot the opponent's threat one move early. When under pressure, look for the exact move that neutralizes the threat without creating new weaknesses.",
            "Ache players opponent ka threat ek move pehle dekh lete hain. Pressure mein woh ek exact move dhoondho jo khatra khatam kare."
        ),
        "opening_mistake": (
            "Follow the 3 Opening Golden Rules: fight for the center, develop knights and bishops before moving the queen or moving the same piece twice, and castle early.",
            "Opening ke 3 Golden Rules yaad rakho: center control karo, queen ya ek hi piece baar-baar chalne se pehle knights/bishops develop karo, aur jaldi castle karo."
        ),
        "endgame_technique": (
            "In the endgame, your King becomes a fighting piece and passed pawns must be pushed! Activate your king and keep rooks behind passed pawns.",
            "Endgame mein King ek fighter ban jata hai aur passed pawns game jeetate hain - king ko center mein laao aur passed pawn ko support ke saath aage badhao."
        ),
        "positional_upgrade": (
            "When there is no direct tactic on the board, ask: 'Which of my pieces is doing the least right now?' Improving your worst-placed piece builds a lasting advantage.",
            "Jab board par koi seedhi tactic na ho, toh apna sabse passive piece dhoondho aur use open file, outpost ya active square par improve karo."
        ),
        "solid_plan": (
            "Good chess is built on clean, blunder-free moves that keep your pieces coordinated while watching for your opponent's next threat.",
            "Achi chess clean, blunder-free moves se banti hai - apne pieces coordinated rakho aur opponent ke agle plan par nazar rakho."
        ),
    }
    pair = rules.get(arch, rules["solid_plan"])
    return pair[0] if lang == "en" else pair[1]


def analyze(fen, played_uci, best_pv, played_pv=None, cp_best=0, cp_played=0,
            mate_best=None, mate_played=None, gap=0, is_book=False):
    board = chess.Board(fen)
    me = board.turn
    opp = not me
    move = chess.Move.from_uci(played_uci)
    if move not in board.legal_moves:
        raise ValueError("illegal played move")

    pv_moves = [chess.Move.from_uci(u) for u in (best_pv or []) if u and len(u) >= 4]
    best = pv_moves[0] if (pv_moves and pv_moves[0] in board.legal_moves) else move
    after_played = _pushed(board, move)
    ref_moves = [chess.Move.from_uci(u) for u in (played_pv or []) if u and len(u) >= 4]
    same = (best == move)
    if same:
        ref_moves = pv_moves[1:]

    loss_cp = 0 if same else max(0, float(cp_best or 0) - float(cp_played or 0))
    reply = ref_moves[0] if (ref_moves and ref_moves[0] in after_played.legal_moves) else None

    hung_piece_pt, hung_sq, hung_net_loss = None, None, 0
    if not same and reply and after_played.is_capture(reply):
        vic = after_played.piece_at(reply.to_square)
        if vic and vic.color == me and vic.piece_type != chess.KING:
            see_g = _see(after_played, reply.to_square)
            if see_g >= 2:
                hung_piece_pt, hung_sq, hung_net_loss = vic.piece_type, reply.to_square, see_g

    mated_allowed = (mate_played is not None and mate_played < 0 and not same and not (mate_best is not None and mate_best < 0))
    missed_mate = (mate_best is not None and mate_best > 0 and not same and not (mate_played is not None and mate_played > 0))
    found_mate = (mate_played is not None and mate_played > 0 and (same or after_played.is_checkmate()))

    sac_info = {}
    try:
        if cc:
            sac_info = cc.detect_piece_sacrifice(board, move) or {}
    except Exception:
        sac_info = {}
    is_sac = bool(sac_info.get("is_sacrifice"))

    best_proph = _analyze_prophylaxis_king(board, best)
    npm = sum(PIECE_VAL[pc.piece_type] for pc in board.piece_map().values() if pc.piece_type != chess.PAWN)
    best_motifs = [m.get("id", "") for m in _motifs(board, best)]
    is_best_tactical = bool(
        (mate_best and mate_best > 0)
        or board.is_capture(best)
        or board.gives_check(best)
        or any(k in mid for mid in best_motifs for k in ("fork", "pin", "skewer", "discovered", "deflection", "back_rank", "trapped"))
    )

    if found_mate:
        arch = "forced_mate_found"
    elif mated_allowed:
        arch = "allowed_checkmate"
    elif missed_mate:
        arch = "missed_checkmate"
    elif hung_piece_pt is not None and loss_cp >= 150:
        arch = "hanging_piece_blunder"
    elif loss_cp >= 220:
        arch = "tactical_blunder"
    elif loss_cp >= 110 and is_best_tactical:
        arch = "missed_tactic"
    elif same and is_sac:
        arch = "brilliant_sacrifice"
    elif same and gap >= 150 and _find_opponent_threat_if_pass(board):
        arch = "critical_defensive_save"
    elif best_proph and (same or loss_cp >= 45):
        arch = "prophylaxis_king_safety"
    elif is_book or (board.fullmove_number <= 10 and loss_cp >= 45):
        arch = "opening_mistake" if (loss_cp >= 45 and not is_book) else "solid_plan"
    elif npm <= 14 and (same or loss_cp >= 50):
        arch = "endgame_technique"
    elif same or loss_cp >= 50:
        arch = "positional_upgrade" if loss_cp < 110 else "tactical_blunder"
    else:
        arch = "solid_plan"

    san_p = board.san(move)
    san_b = board.san(best)
    ev_best_str = _fmt_cp_white(cp_best, me, mate_best)
    ev_played_str = _fmt_cp_white(cp_played, me, mate_played)
    pts_drop = round(loss_cp / 100.0, 1)

    best_steps, best_mat_d = _walk_line(board, [m.uci() for m in (pv_moves or [best])], me, max_len=6)
    played_steps, played_mat_d = _walk_line(
        board, [move.uci()] + [m.uci() for m in ref_moves], me, max_len=6,
        first_is_hang=(hung_sq == move.to_square and hung_piece_pt is not None)
    )

    best_reasons = _analyze_move_reasons(board, best)
    played_reasons = _analyze_move_reasons(board, move)

    BADGE_LABELS = {
        "forced_mate_found": ("Forced Checkmate!", "Forced Checkmate!"),
        "allowed_checkmate": ("Checkmate Allowed (Blunder)", "Checkmate De Diya (Blunder)"),
        "missed_checkmate": ("Missed Checkmate!", "Checkmate Miss Hua!"),
        "hanging_piece_blunder": ("Hanging Piece Blunder", "Free Piece Blunder"),
        "tactical_blunder": ("Major Blunder", "Bada Blunder"),
        "missed_tactic": ("Missed Winning Tactic", "Winning Tactic Miss Hui"),
        "brilliant_sacrifice": ("Brilliant Sacrifice !!", "Brilliant Sacrifice !!"),
        "prophylaxis_king_safety": ("King Safety & Prophylaxis", "Pehle King Safety (Prophylaxis)"),
        "critical_defensive_save": ("Critical Only-Move Save !", "Zabardast Bachav !"),
        "opening_mistake": ("Opening Principle Slip", "Opening Mistake"),
        "endgame_technique": ("Endgame Technique", "Endgame Technique"),
        "positional_upgrade": ("Positional Strategy", "Positional Strategy"),
        "solid_plan": ("Solid Move & Plan", "Solid Move & Plan"),
    }
    b_en, b_hi = BADGE_LABELS.get(arch, ("Coach Analysis", "Coach Analysis"))

    def build_book_lang(lang):
        is_en = (lang == "en")
        idx = 0 if is_en else 1
        opp_lbl = _side_en(opp)
        adv_played = _advantage_owner(cp_played, mate_played, me, lang)
        adv_best = _advantage_owner(cp_best, mate_best, me, lang)
        sections = []

        if not same and loss_cp >= 45:
            if arch == "hanging_piece_blunder" and hung_piece_pt is not None:
                v_name = PIECE_NAME[hung_piece_pt]
                v_pts = PIECE_VAL[hung_piece_pt]
                rep_san = after_played.san(reply) if reply else ""
                att_pc = after_played.piece_at(reply.from_square) if reply else None
                att_name = PIECE_NAME[att_pc.piece_type] if att_pc else "piece"
                att_sq = _sq(reply.from_square) if reply else ""
                moved_is_hung = (hung_sq == move.to_square)

                if is_en:
                    s1_title = "1. Why %s Is a Blunder (Eval: %s -> %s | -%d pts Material)" % (san_p, ev_best_str, ev_played_str, hung_net_loss)
                    if moved_is_hung:
                        s1_intro = (
                            "Playing %s gives away your %s (%d points) on %s! %s's %s on %s is already eyeing %s, "
                            "and after %s you drop %d points of material (evaluation swings by %.1f pawns, so %s)."
                        ) % (san_p, v_name, v_pts, _sq(hung_sq), opp_lbl, att_name, att_sq, _sq(hung_sq), rep_san, hung_net_loss, pts_drop, adv_played.lower())
                    else:
                        s1_intro = (
                            "Playing %s leaves your %s (%d points) on %s undefended! %s immediately plays %s with the %s from %s, "
                            "winning %d points of material cleanly (evaluation drops from %s to %s - %s)."
                        ) % (san_p, v_name, v_pts, _sq(hung_sq), opp_lbl, rep_san, att_name, att_sq, hung_net_loss, ev_best_str, ev_played_str, adv_played.lower())
                else:
                    s1_title = "1. %s Blunder Kyun Hai (Eval: %s -> %s | -%d pts Nuksaan)" % (san_p, ev_best_str, ev_played_str, hung_net_loss)
                    if moved_is_hung:
                        s1_intro = (
                            "%s chal kar tumne apna %s (%d points) %s par free mein de diya! %s ka %s (%s par) pehle se %s ko attack kar raha hai. "
                            "Jaise hi %s %s maarega, tumhara %d points material chala jayega aur evaluation %s se gir kar %s ho jayegi - %s."
                        ) % (san_p, v_name, v_pts, _sq(hung_sq), opp_lbl, att_name, att_sq, _sq(hung_sq), opp_lbl, rep_san, hung_net_loss, ev_best_str, ev_played_str, adv_played)
                    else:
                        s1_intro = (
                            "%s chalne se tumhara %s (%d points) %s par bina defense ke reh gaya! %s turant %s chal kar tumhara %s uda dega "
                            "(-%d points material loss). Eval %s se %s gir gayi - %s."
                        ) % (san_p, v_name, v_pts, _sq(hung_sq), opp_lbl, rep_san, v_name, hung_net_loss, ev_best_str, ev_played_str, adv_played)
                s1_bullets = [_narrate_sequence(played_steps, played_mat_d, cp_played, mate_played, me, lang)] if played_steps else []
                sections.append({"title": s1_title, "intro": s1_intro, "bullets": s1_bullets, "tone": "bad"})

            elif arch == "allowed_checkmate":
                s1_title = ("1. Why %s Loses Immediately (Allows Forced Mate!)" % san_p) if is_en else ("1. %s Se Seedha Checkmate Kyun Lag Raha Hai" % san_p)
                s1_intro = (
                    ("Playing %s fatally weakens your king's defense and allows %s a forced checkmate (%s). Instead of keeping the game alive (%s), your king gets caught in a mating net." % (
                        san_p, opp_lbl, ev_played_str, ev_best_str
                    )) if is_en else (
                        "%s chalne se tumhare king ka defense khatam ho gaya aur %s ko forced checkmate (%s) mil gaya, jabki %s se game zinda rehta (%s)." % (
                            san_p, opp_lbl, ev_played_str, san_b, ev_best_str
                        )
                    )
                )
                s1_bullets = [_narrate_sequence(played_steps, played_mat_d, cp_played, mate_played, me, lang)] if played_steps else []
                sections.append({"title": s1_title, "intro": s1_intro, "bullets": s1_bullets, "tone": "bad"})

            else:
                sev_en = "a Blunder" if loss_cp >= 220 else ("a Mistake" if loss_cp >= 110 else "an Inaccuracy")
                sev_hi = "Blunder" if loss_cp >= 220 else ("Mistake" if loss_cp >= 110 else "Inaccuracy")
                s1_title = (
                    ("1. Why %s Was %s (Eval: %s -> %s, -%.1f pts)" % (san_p, sev_en, ev_best_str, ev_played_str, pts_drop)) if is_en
                    else ("1. %s %s Kyun Tha (Eval: %s -> %s, -%.1f pts)" % (san_p, sev_hi, ev_best_str, ev_played_str, pts_drop))
                )
                if arch == "missed_checkmate":
                    s1_intro = (
                        ("You had a forced checkmate with %s, but %s lets %s's king off the hook! Evaluation drops from %s to %s." % (san_b, san_p, opp_lbl, ev_best_str, ev_played_str)) if is_en
                        else ("%s se tumhara forced checkmate lag raha tha, par %s chalne se %s ka king bach gaya! Eval %s se %s ho gayi." % (san_b, san_p, opp_lbl, ev_best_str, ev_played_str))
                    )
                elif arch == "prophylaxis_king_safety":
                    s1_intro = (
                        ("Rushing with %s looks active, but it ignores your king's safety and hands %s immediate counterplay (eval drops %.1f pawns, from %s to %s)." % (
                            san_p, opp_lbl, pts_drop, ev_best_str, ev_played_str
                        )) if is_en else (
                            "%s chal kar jaldi attack karne ki koshish ki, par isse %s ko free counterplay mil gaya (eval %.1f pawns gir kar %s se %s ho gayi)." % (
                                san_p, opp_lbl, pts_drop, ev_best_str, ev_played_str
                            )
                        )
                    )
                else:
                    s1_intro = (
                        ("Playing %s gives away %.1f points of evaluation (dropping from %s to %s, where %s)." % (
                            san_p, pts_drop, ev_best_str, ev_played_str, adv_played.lower()
                        )) if is_en else (
                            "%s chalne se tumhara %.1f points ka advantage chala gaya (eval %s se %s ho gayi - %s)." % (
                                san_p, pts_drop, ev_best_str, ev_played_str, adv_played
                            )
                        )
                    )
                s1_bullets = [_narrate_sequence(played_steps, played_mat_d, cp_played, mate_played, me, lang)] if played_steps else []
                sections.append({"title": s1_title, "intro": s1_intro, "bullets": s1_bullets, "tone": "bad"})

            s2_title = ("2. Why %s Is the Best Move (Eval: %s)" % (san_b, ev_best_str)) if is_en else ("2. %s Best Move Kyun Hai (Eval: %s)" % (san_b, ev_best_str))
            if arch == "prophylaxis_king_safety":
                s2_intro = (
                    ("Instead of rushing, %s is a classic Grandmaster quiet move. Here are the concrete problems it solves at once:" % san_b) if is_en
                    else ("Jaldbaazi karne ke bajay %s ek classic Grandmaster quiet move hai - yeh ek saath kai khatre khatam karta hai:" % san_b)
                )
            else:
                s2_intro = (
                    ("Playing %s keeps you on top (%s - %s). Specifically, it accomplishes:" % (san_b, ev_best_str, adv_best.lower())) if is_en
                    else ("%s chalne se position strong rehti (%s - %s). Iske asli fayde:" % (san_b, ev_best_str, adv_best))
                )
            s2_bullets = [r[idx] for r in best_reasons]
            if best_steps and len(best_steps) >= 2:
                s2_bullets.append(("Engine Plan: " if is_en else "Aage ka Plan: ") + _narrate_sequence(best_steps, best_mat_d, cp_best, mate_best, me, lang))
            sections.append({"title": s2_title, "intro": s2_intro, "bullets": s2_bullets, "tone": "good"})

        else:
            if arch == "brilliant_sacrifice":
                sac_v = sac_info.get("net_offer", 2)
                s1_title = ("1. Why %s Is Brilliant!! (Eval: %s)" % (san_p, ev_best_str)) if is_en else ("1. %s Brilliant Move Kyun Hai!! (Eval: %s)" % (san_p, ev_best_str))
                s1_intro = (
                    ("What a shot! Even though %s offers %d points of material, Stockfish evaluates it at %s (%s) because accepting the sacrifice leads to disaster:" % (
                        san_p, sac_v, ev_best_str, adv_best.lower()
                    )) if is_en else (
                        "Kamaal ka move! Bhale hi %s mein %d points material offer ho raha hai, Stockfish ise %s (%s) deta hai kyunki opponent ise lekar phas jata hai:" % (
                            san_p, sac_v, ev_best_str, adv_best
                        )
                    )
                )
            elif arch == "prophylaxis_king_safety":
                s1_title = ("1. Why %s Is a Grandmaster Prophylactic Move (Eval: %s)" % (san_p, ev_best_str)) if is_en else ("1. %s Ek Grandmaster Safety Move Kyun Hai (Eval: %s)" % (san_p, ev_best_str))
                s1_intro = (
                    ("%s is one of the smartest quiet moves on the board (%s - %s). Here is exactly what it achieves:" % (san_p, ev_best_str, adv_best.lower())) if is_en
                    else ("%s board ka sabse smart quiet move hai (%s - %s). Dekho yeh kya-kya solve karta hai:" % (san_p, ev_best_str, adv_best))
                )
            else:
                s1_title = ("1. Why %s Works So Well (Eval: %s)" % (san_p, ev_best_str)) if is_en else ("1. %s Kyun Strong Move Hai (Eval: %s)" % (san_p, ev_best_str))
                s1_intro = (
                    ("Well played! %s keeps the evaluation at %s (%s). Here is the logic behind it:" % (san_p, ev_best_str, adv_best.lower())) if is_en
                    else ("Shabaash! %s chalne se evaluation %s rehti hai (%s). Iske peeche ka asli logic:" % (san_p, ev_best_str, adv_best))
                )
            s1_bullets = [r[idx] for r in (played_reasons or best_reasons)]
            sections.append({"title": s1_title, "intro": s1_intro, "bullets": s1_bullets, "tone": "good"})

            if best_steps:
                s2_title = "2. What Happens Next (Engine Plan & Points)" if is_en else "2. Aage Kya Hoga (Engine Plan & Points)"
                s2_intro = _narrate_sequence(best_steps, best_mat_d, cp_best, mate_best, me, lang)
                sections.append({"title": s2_title, "intro": s2_intro, "bullets": [], "tone": "info"})

        golden = _golden_rule(arch, hung_piece_pt, lang)
        headline = (
            ("%s Blundered - Play %s Instead" % (san_p, san_b)) if (not same and loss_cp >= 220 and is_en)
            else ("%s Blunder Tha - %s Chalna Tha" % (san_p, san_b)) if (not same and loss_cp >= 220)
            else ("%s Was Stronger Than %s" % (san_b, san_p)) if (not same and loss_cp >= 45 and is_en)
            else ("%s Se Behtar %s Tha" % (san_p, san_b)) if (not same and loss_cp >= 45)
            else ("%s - Strong Choice!" % san_p) if is_en
            else ("%s - Sahi Move!" % san_p)
        )

        flat_parts = []
        for sec in sections:
            flat_parts.append(sec["intro"])
            for b_txt in sec["bullets"][:2]:
                flat_parts.append(b_txt)
        flat_summary = " ".join(flat_parts)

        return {
            "badge_tag": b_en if is_en else b_hi,
            "headline": headline,
            "sections": sections,
            "coach_summary": flat_summary,
            "key_takeaway": golden,
            "played_breakdown": _narrate_sequence(played_steps, played_mat_d, cp_played, mate_played, me, lang) if (not same and played_steps) else "",
            "best_breakdown": _narrate_sequence(best_steps, best_mat_d, cp_best, mate_best, me, lang) if best_steps else "",
            "advantage_text": adv_played if not same else adv_best,
        }

    return {
        "ok": True,
        "archetype": arch,
        "best_san": san_b,
        "played_san": san_p,
        "is_best": same,
        "eval_best_str": ev_best_str,
        "eval_played_str": ev_played_str,
        "points_lost": pts_drop,
        "material_delta_played": played_mat_d,
        "material_delta_best": best_mat_d,
        "best_steps": best_steps,
        "played_steps": played_steps,
        "en": build_book_lang("en"),
        "hinglish": build_book_lang("hinglish"),
    }


if __name__ == "__main__":
    import time
    cases = [
        ("5. Qe4?? Hanging Queen",
         "r1bqkb1r/ppp2ppp/2n2n2/3pp3/3P4/2NQ4/PPP2PPP/R1B1KBNR w KQkq - 0 5",
         "d3e4", ["g1f3", "f8b4", "f1d3"], ["f6e4", "c3e4", "d5e4"], 25, -920, 0),
        ("18. Kb1 vs 18. g4?",
         "2rq1rk1/pp1bppbp/3p1np1/8/3NP3/2N1BP2/PPPQ2PP/2KR3R w - - 0 12",
         "g2g4", ["c1b1", "a7a6", "g2g4", "b7b5"], ["c8c3", "d2c3", "f6e4", "c3e1"], 130, -10, 0),
        ("Central d4 (no fake luft)",
         "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
         "d2d4", ["e4d5", "d8d5", "b1c3"], ["d5e4", "b1c3", "g8f6"], 30, -95, 0),
        ("Greek Gift Bxh7+!!",
         "r1bq1rk1/pppn1ppp/4p3/3pP3/3P4/3B1N2/PPP2PPP/R1BQK2R w KQ - 0 9",
         "d3h7", ["d3h7", "g8h7", "f3g5", "h7g8", "d1h5"], [], 310, 310, 220),
    ]
    for title, fen, uci, bpv, ppv, cb, cp, gap in cases:
        t1 = time.time()
        r = analyze(fen, uci, bpv, ppv, cb, cp, gap=gap)
        print("[OK] %s -> %s (%.1f ms) | %s" % (title, r["archetype"], (time.time() - t1) * 1000.0, r["en"]["sections"][0]["title"]))
    print("BOOK-STYLE COACH v2.0 SELF-TEST: ALL PASSED!")
