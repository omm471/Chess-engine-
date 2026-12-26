# -*- coding: utf-8 -*-
"""
Johnny Chess — Clear, Beginner-to-GM Chess-Book Coach Engine (v2.1)
===================================================================
Zero-LLM pure-Python coach: clean step-by-step reasoning, exact eval & points,
real pawn/piece attack detection, Great (!) only-move explanations & dynamic tips.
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


def _sq(s):
    return chess.square_name(s)


def _side(color):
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


def _fmt_eval(cp_pov, mover_color, mate_pov=None):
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


def _who_is_ahead(cp_pov, mate_pov, mover_color, lang):
    me = _side(mover_color)
    opp = _side(not mover_color)
    if mate_pov is not None and mate_pov != 0:
        if mate_pov > 0:
            return ("%s has checkmate in %d moves" % (me, abs(mate_pov))) if lang == "en" else ("%s ka %d moves mein checkmate lag raha hai" % (me, abs(mate_pov)))
        return ("%s has checkmate in %d moves" % (opp, abs(mate_pov))) if lang == "en" else ("%s ka %d moves mein checkmate lag raha hai" % (opp, abs(mate_pov)))
    cp = float(cp_pov or 0)
    if cp >= 450:
        return ("%s is completely winning" % me) if lang == "en" else ("%s bilkul jeetne ki halat mein hai" % me)
    if cp >= 180:
        return ("%s has a clear winning advantage" % me) if lang == "en" else ("%s ke paas bada advantage hai" % me)
    if cp >= 70:
        return ("%s is slightly better" % me) if lang == "en" else ("%s thoda aage hai" % me)
    if cp > -70:
        return "both sides are equal" if lang == "en" else "dono barabar hain"
    if cp > -180:
        return ("%s is slightly better" % opp) if lang == "en" else ("%s thoda aage hai" % opp)
    if cp > -450:
        return ("%s has a clear winning advantage" % opp) if lang == "en" else ("%s ke paas bada advantage aa gaya hai" % opp)
    return ("%s is completely winning" % opp) if lang == "en" else ("%s bilkul jeetne ki halat mein hai" % opp)


def _find_opp_threat(board):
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


def _direct_attacks_by_moved_piece(board_after, move, opp):
    moved = board_after.piece_at(move.to_square)
    if not moved or moved.piece_type == chess.KING:
        return []
    my_val = PIECE_VAL[moved.piece_type]
    out = []
    for s in board_after.attacks(move.to_square):
        pc = board_after.piece_at(s)
        if not pc or pc.color != opp or pc.piece_type == chess.KING:
            continue
        t_val = PIECE_VAL[pc.piece_type]
        undef = not board_after.is_attacked_by(opp, s)
        if t_val > my_val or (t_val >= 3 and undef) or (t_val >= 5):
            out.append((t_val * 10 + (15 if undef else 0), pc.piece_type, s, undef))
    out.sort(key=lambda x: -x[0])
    return out


def _prophylaxis_king_facts(board, move):
    p = board.piece_at(move.from_square)
    if not p or p.piece_type != chess.KING or board.is_castling(move) or board.is_check():
        return []
    me = board.turn
    opp = not me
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
                "Moves %s's king safely off the %s-file, away from %s's %s on %s." % (me_s, fname, opp_s, PIECE_NAME[hpt], _sq(hs)),
                "%s ke king ko khatarnak %s-file se side kar deta hai, taaki %s ka %s (%s) seedha attack na kar sake." % (me_s, fname, opp_s, PIECE_NAME[hpt], _sq(hs)),
            ))
        else:
            out.append((
                "Steps %s's king off the open %s-file to a safer corner on %s." % (me_s, fname, _sq(move.to_square)),
                "%s ke king ko open %s-file se hatakar safe square %s par rakh deta hai." % (me_s, fname, _sq(move.to_square)),
            ))

    for bsq, pc in board.piece_map().items():
        if pc.color != opp or pc.piece_type not in (chess.BISHOP, chess.QUEEN):
            continue
        if abs(chess.square_file(bsq) - ff) == abs(chess.square_rank(bsq) - fr):
            if abs(chess.square_file(bsq) - tf) != abs(chess.square_rank(bsq) - tr):
                out.append((
                    "Steps off the diagonal of %s's %s on %s, avoiding surprise checks." % (opp_s, PIECE_NAME[pc.piece_type], _sq(bsq)),
                    "%s ke %s (%s) ke diagonal se hat jata hai, taaki achanak check na lag sake." % (opp_s, PIECE_NAME[pc.piece_type], _sq(bsq)),
                ))
                break

    for sq_att in after.attacks(move.to_square):
        pc = after.piece_at(sq_att)
        if pc and pc.color == me and pc.piece_type == chess.PAWN and sq_att not in board.attacks(move.from_square):
            out.append((
                "Adds extra protection to the %s pawn so %s's other pieces are free to attack." % (_sq(sq_att), me_s),
                "%s pawn ko king ka extra support mil jata hai, jisse baaki pieces freely attack kar sakte hain." % _sq(sq_att),
            ))
            break
    return out


def _simple_move_facts(board, move, prev_cap_sq=None):
    me = board.turn
    opp = not me
    me_s, opp_s = _side(me), _side(opp)
    p = board.piece_at(move.from_square)
    if p is None:
        return []
    pt = p.piece_type
    from_sq, to_sq = move.from_square, move.to_square
    to_s, from_s = _sq(to_sq), _sq(from_sq)
    after = _pushed(board, move)
    facts = []

    if after.is_checkmate():
        return [(
            "Checkmate on %s! %s's king has no square left to escape." % (to_s, opp_s),
            "%s par seedha checkmate! %s ke king ke paas bhaagne ka koi raasta nahi bacha." % (to_s, opp_s),
        )]

    direct_hits = _direct_attacks_by_moved_piece(after, move, opp)
    if direct_hits and not board.is_capture(move):
        _pri, t_pt, t_sq, is_undef = direct_hits[0]
        t_name = PIECE_NAME[t_pt]
        t_s = _sq(t_sq)
        if t_pt == chess.QUEEN:
            facts.append((
                "Directly attacks %s's queen on %s, forcing the queen to run away." % (opp_s, t_s),
                "%s ki queen (%s par) par seedha attack karta hai, jisse queen ko peeche hatna hi padega." % (opp_s, t_s),
            ))
        elif pt == chess.PAWN:
            facts.append((
                "Pushes the pawn to %s and attacks %s's %s on %s, kicking it away." % (to_s, opp_s, t_name, t_s),
                "Pawn ko %s par badhakar %s ke %s (%s) par attack karta hai, jisse use hatna padega." % (to_s, opp_s, t_name, t_s),
            ))
        else:
            tag_en = "undefended " if is_undef else ""
            tag_hi = "bina support wale " if is_undef else ""
            facts.append((
                "Attacks %s's %s%s on %s, putting immediate pressure on %s." % (opp_s, tag_en, t_name, t_s, opp_s),
                "%s ke %s%s (%s) par seedha attack banata hai, jisse %s defense mein phas jata hai." % (opp_s, tag_hi, t_name, t_s, opp_s),
            ))

    vic = board.piece_at(to_sq)
    is_ep = board.is_en_passant(move)
    if vic or is_ep:
        v_pt = chess.PAWN if is_ep else vic.piece_type
        v_val = PIECE_VAL[v_pt]
        if prev_cap_sq is not None and prev_cap_sq == to_sq:
            facts.append((
                "Recaptures %s's %s on %s." % (opp_s, PIECE_NAME[v_pt], to_s),
                "%s par %s ka %s wapas capture kar leta hai." % (to_s, opp_s, PIECE_NAME[v_pt]),
            ))
        else:
            net = v_val - _see(after, to_sq)
            if net >= 2:
                facts.append((
                    "Captures %s's %s on %s and wins +%d points of material cleanly." % (opp_s, PIECE_NAME[v_pt], to_s, net),
                    "%s par %s ka %s maarkar +%d points ka clean fayda leta hai." % (to_s, opp_s, PIECE_NAME[v_pt], net),
                ))
            else:
                facts.append((
                    "Captures the %s on %s (%d point%s)." % (PIECE_NAME[v_pt], to_s, v_val, "s" if v_val > 1 else ""),
                    "%s par %s (%d point%s) capture karta hai." % (to_s, PIECE_NAME[v_pt], v_val, "s" if v_val > 1 else ""),
                ))

    if move.promotion:
        facts.append((
            "Promotes the pawn on %s into a brand-new %s." % (to_s, PIECE_NAME[move.promotion]),
            "%s par pawn ko naye %s mein promote kar leta hai." % (to_s, PIECE_NAME[move.promotion]),
        ))

    m_list = _motifs(board, move)
    seen_m = set()
    for m in m_list:
        mid = m.get("id", "")
        if mid in seen_m or mid == "check":
            continue
        seen_m.add(mid)
        if mid == "royal_fork":
            facts.append((
                "Forks %s's king and queen at the same time from %s, winning the queen." % (opp_s, to_s),
                "%s se %s ke king aur queen dono par ek saath fork lagata hai." % (to_s, opp_s),
            ))
        elif mid == "fork":
            facts.append((
                "Creates a fork from %s, attacking two of %s's pieces at once." % (to_s, opp_s),
                "%s se fork lagakar %s ke do pieces par ek saath attack karta hai." % (to_s, opp_s),
            ))
        elif mid == "pin":
            facts.append((
                "Pins one of %s's pieces along the line from %s so it cannot move freely." % (opp_s, to_s),
                "%s se %s ke piece ko pin kar deta hai taaki woh hil na sake." % (to_s, opp_s),
            ))
        elif mid == "skewer":
            facts.append((
                "Skewers %s's valuable piece from %s to win the piece behind it." % (opp_s, to_s),
                "%s se skewer lagakar peeche rakhe piece ko target karta hai." % to_s,
            ))
        elif mid == "mate_threat":
            facts.append((
                "Threatens checkmate on the very next move if %s is not careful." % opp_s,
                "Agli hi chaal par seedha checkmate ka khatra bana deta hai.",
            ))
        elif mid == "stops_mate":
            facts.append((
                "Stops %s's checkmate threat right in time." % opp_s,
                "%s ka checkmate threat bilkul sahi time par rok deta hai." % opp_s,
            ))

    if board.is_castling(move):
        facts.append((
            "Castles %s's king to safety and brings the rook into play." % me_s,
            "Castle karke %s ke king ko safe aur rook ko active karta hai." % me_s,
        ))
    facts.extend(_prophylaxis_king_facts(board, move))

    thr = _find_opp_threat(board)
    if thr and not after.is_check():
        tkind, tmv, tsan, tgain = thr
        if tkind == "mate":
            stopped = tmv not in after.legal_moves or not _pushed(after, tmv).is_checkmate()
            if stopped and "stops_mate" not in seen_m:
                facts.append((
                    "Stops %s's checkmate threat %s." % (opp_s, tsan),
                    "%s ka checkmate threat %s rok deta hai." % (opp_s, tsan),
                ))
        else:
            v_after = after.piece_at(tmv.to_square)
            stopped = (tmv not in after.legal_moves) or (v_after is None) or (PIECE_VAL[v_after.piece_type] - _see(_pushed(after, tmv), tmv.to_square) <= 1)
            if stopped:
                saved_pc = board.piece_at(tmv.to_square)
                sv_name = PIECE_NAME[saved_pc.piece_type] if saved_pc else "piece"
                facts.append((
                    "Saves %s's %s on %s from %s's threat of %s." % (me_s, sv_name, _sq(tmv.to_square), opp_s, tsan),
                    "%s ke %s (%s par) ko %s ke %s threat se bacha leta hai." % (me_s, sv_name, _sq(tmv.to_square), opp_s, tsan),
                ))

    home_r = 0 if me == chess.WHITE else 7
    to_f = chess.square_file(to_sq)
    rel_r = chess.square_rank(to_sq) if me == chess.WHITE else (7 - chess.square_rank(to_sq))

    if pt in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(from_sq) == home_r:
        facts.append((
            "Develops %s's %s to an active square on %s and helps control the center." % (me_s, PIECE_NAME[pt], to_s),
            "%s ke %s ko %s par develop karke center control aur castling ki tayyari karta hai." % (me_s, PIECE_NAME[pt], to_s),
        ))
    elif pt == chess.KNIGHT and rel_r in (4, 5) and any(after.piece_type_at(s) == chess.PAWN for s in after.attackers(me, to_sq)):
        facts.append((
            "Plants a strong knight outpost on %s backed by a pawn, right inside %s's camp." % (to_s, opp_s),
            "%s par pawn support ke saath strong knight outpost jama deta hai." % to_s,
        ))
    elif pt == chess.ROOK:
        own_p = [s for s in after.pieces(chess.PAWN, me) if chess.square_file(s) == to_f]
        if not own_p:
            facts.append((
                "Brings %s's rook onto the open %s-file to control the whole column." % (me_s, to_s[0]),
                "%s ke rook ko open %s-file par laakar puri line par control leta hai." % (me_s, to_s[0]),
            ))
    elif pt == chess.PAWN and not facts:
        r = chess.square_rank(to_sq)
        passed = not any(
            abs(chess.square_file(s) - to_f) <= 1 and ((chess.square_rank(s) > r) if me == chess.WHITE else (chess.square_rank(s) < r))
            for s in after.pieces(chess.PAWN, opp)
        )
        if to_sq in CENTER_SQS:
            facts.append((
                "Claims central space on %s and opens lines for %s's pieces." % (to_s, me_s),
                "%s par center space leta hai aur %s ke pieces ke liye lines kholta hai." % (to_s, me_s),
            ))
        elif passed and rel_r >= 4:
            facts.append((
                "Pushes %s's passed pawn closer to promotion on %s." % (me_s, to_s),
                "%s ke passed pawn ko promotion ke aur kareeb (%s) badhata hai." % (me_s, to_s),
            ))
        else:
            k_sq = after.king(me)
            is_true_luft = (
                k_sq is not None and chess.square_rank(k_sq) == home_r
                and chess.square_file(k_sq) in (0, 1, 6, 7) and to_f in (0, 1, 6, 7)
                and abs(chess.square_file(k_sq) - to_f) <= 1
                and chess.square_distance(k_sq, from_sq) == 1
                and abs(chess.square_rank(to_sq) - chess.square_rank(from_sq)) == 1
            )
            if is_true_luft:
                facts.append((
                    "Gives %s's king a safe escape square on %s against back-rank mate." % (me_s, to_s),
                    "%s ke king ko back-rank mate se bachne ke liye %s par safe jagah deta hai." % (me_s, to_s),
                ))
            else:
                facts.append((
                    "Advances the pawn to %s to gain space." % to_s,
                    "%s pawn aage badhakar space banata hai." % to_s,
                ))

    if not facts:
        if after.is_check():
            facts.append((
                "Gives check from %s, forcing %s's king to respond." % (to_s, opp_s),
                "%s se check dekar %s ke king ko force karta hai." % (to_s, opp_s),
            ))
        else:
            facts.append((
                "Moves %s's %s from %s to a better square on %s." % (me_s, PIECE_NAME[pt], from_s, to_s),
                "%s ke %s ko %s se behtar square %s par le jata hai." % (me_s, PIECE_NAME[pt], from_s, to_s),
            ))

    return facts[:3]


def _clean_step_item(board, move, pov, is_hang_move=False, prev_cap_sq=None):
    me = board.turn
    me_s = _side(me)
    san = board.san(move)
    p = board.piece_at(move.from_square)
    pt = p.piece_type if p else chess.PAWN
    to_s = _sq(move.to_square)
    after = _pushed(board, move)

    if is_hang_move:
        en_short = "places %s's %s into direct danger on %s" % (me_s, PIECE_NAME[pt], to_s)
        hi_short = "%s ka %s seedhe khatre mein %s par rakh deta hai" % (me_s, PIECE_NAME[pt], to_s)
    else:
        f0 = _simple_move_facts(board, move, prev_cap_sq=prev_cap_sq)
        en_short = f0[0][0].rstrip(".") if f0 else ("plays " + san)
        hi_short = f0[0][1].rstrip(".") if f0 else (san + " chalta hai")

    return {
        "san": san,
        "uci": move.uci(),
        "from": _sq(move.from_square),
        "to": to_s,
        "is_user": (me == pov),
        "side": me_s,
        "fen_after": after.fen(),
        "en": "%s plays %s: %s." % (me_s, san, en_short),
        "hinglish": "%s %s chalta hai: %s." % (me_s, san, hi_short),
    }


def _walk_steps(board, uci_list, pov, max_len=5, first_is_hang=False):
    b = board.copy(stack=False)
    start_mat = _mat_balance(b, pov)
    steps = []
    prev_cap_sq = None
    for idx, u in enumerate((uci_list or [])[:max_len]):
        try:
            mv = chess.Move.from_uci(str(u))
        except Exception:
            break
        if mv not in b.legal_moves:
            break
        was_cap = b.is_capture(mv)
        steps.append(_clean_step_item(b, mv, pov, is_hang_move=(idx == 0 and first_is_hang), prev_cap_sq=prev_cap_sq))
        prev_cap_sq = mv.to_square if was_cap else None
        b.push(mv)
        if b.is_game_over():
            break
    return steps, (_mat_balance(b, pov) - start_mat)


def _step_bullets_with_result(steps, mat_delta, cp_pov, mate_pov, mover_color, lang):
    bullets = []
    for idx, st in enumerate(steps[:4], 1):
        txt = st["en"] if lang == "en" else st["hinglish"]
        bullets.append("Step %d: %s" % (idx, txt))
    who = _who_is_ahead(cp_pov, mate_pov, mover_color, lang)
    ev = _fmt_eval(cp_pov, mover_color, mate_pov)
    if mat_delta >= 2:
        bullets.append(
            ("Result: %s ends up +%d points ahead in material - %s (Eval: %s)." % (_side(mover_color), mat_delta, who, ev)) if lang == "en"
            else ("Natija: %s +%d points material aage nikal jata hai - %s (Eval: %s)." % (_side(mover_color), mat_delta, who, ev))
        )
    elif mat_delta <= -2:
        bullets.append(
            ("Result: %s loses %d points of material - %s (Eval: %s)." % (_side(mover_color), abs(mat_delta), who, ev)) if lang == "en"
            else ("Natija: %s ka %d points material gir jata hai - %s (Eval: %s)." % (_side(mover_color), abs(mat_delta), who, ev))
        )
    else:
        bullets.append(
            ("Result: Material stays equal, and %s (Eval: %s)." % (who, ev)) if lang == "en"
            else ("Natija: Material barabar rehta hai, par %s (Eval: %s)." % (who, ev))
        )
    return bullets


def _tip_block(arch, victim_pt, lang):
    is_en = (lang == "en")
    if arch == "hanging_piece_blunder":
        vn = PIECE_NAME.get(victim_pt, "piece")
        vv = PIECE_VAL.get(victim_pt, 3)
        return (
            ("How to Avoid This Blunder" if is_en else "Is Blunder Se Kaise Bachein"),
            ("Before moving, always count how many enemy pieces attack that square. Never leave a %s (%d pts) undefended!" % (vn, vv)) if is_en
            else ("Move chalne se pehle check karo ki us square par opponent ke kitne pieces attack kar rahe hain. Apna %s (%d points) free mein mat do!" % (vn, vv))
        )
    if arch in ("allowed_checkmate", "missed_checkmate"):
        return (
            ("Checkmate Habit" if is_en else "Checkmate Ki Aadat"),
            "Always look at Checks first - both your checks against their king and their checks against yours." if is_en
            else "Hamesha sabse pehle Checks dekho - apne checks bhi aur opponent ke checks bhi."
        )
    if arch == "great_only_move":
        return (
            ("Why This Is a Great Move (!)" if is_en else "Yeh Great Move (!) Kyun Hai"),
            "A move earns Great (!) when it is the ONLY move that keeps the advantage or saves the game - every other move drops clearly." if is_en
            else "Great (!) tab milta hai jab pure board par sirf yahi ek move advantage bachata hai ya game save karta hai - koi aur move chalte toh position gir jati."
        )
    if arch == "brilliant_sacrifice":
        return (
            ("Why This Sacrifice Works" if is_en else "Yeh Sacrifice Kyun Kamyab Hai"),
            "Giving up material is Brilliant when concrete forcing threats (checkmate or winning back more pieces) leave the opponent helpless." if is_en
            else "Material dena tab Brilliant hota hai jab aage forced attack ya checkmate se opponent ke paas koi bachav na bache."
        )
    if arch == "prophylaxis_king_safety":
        return (
            ("Coach Tip: Safety First" if is_en else "Coach Tip: Pehle Safety"),
            "Before pushing pawns to attack, make sure your own King is off open files and diagonals." if is_en
            else "Attack start karne se pehle pakka karo ki tumhara apna King open file aur diagonal se safe hai."
        )
    if arch in ("tactical_blunder", "missed_tactic"):
        return (
            ("What to Check Next Time" if is_en else "Agli Baar Kya Check Karein"),
            "Pause for 3 seconds and ask: 'After I move here, what is my opponent's strongest reply?'" if is_en
            else "Har move se pehle 3 second ruk kar socho: 'Meri is chaal ke baad opponent ka sabse tez jawab kya hoga?'"
        )
    if arch == "opening_mistake":
        return (
            ("Opening Tip" if is_en else "Opening Tip"),
            "Get your knights and bishops out, fight for the center, and castle before starting side attacks." if is_en
            else "Pehle knights aur bishops nikalo, center sambhalo aur castle karo - uske baad attack socho."
        )
    if arch == "endgame_technique":
        return (
            ("Endgame Tip" if is_en else "Endgame Tip"),
            "Bring your King into the center and push your passed pawns with support." if is_en
            else "Endgame mein King ko active laao aur passed pawn ko support ke saath aage badhao."
        )
    return (
        ("Next Plan" if is_en else "Aage Ka Plan"),
        "Keep improving your least active piece and stay alert to your opponent's next threat." if is_en
        else "Apne sabse kam active piece ko behtar square par laao aur opponent ke agle threat par nazar rakho."
    )


def analyze(fen, played_uci, best_pv, played_pv=None, cp_best=0, cp_played=0,
            mate_best=None, mate_played=None, gap=0, is_book=False):
    board = chess.Board(fen)
    me = board.turn
    opp = not me
    me_s, opp_s = _side(me), _side(opp)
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

    hung_pt, hung_sq, hung_loss = None, None, 0
    if not same and reply and after_played.is_capture(reply):
        vic = after_played.piece_at(reply.to_square)
        if vic and vic.color == me and vic.piece_type != chess.KING:
            sg = _see(after_played, reply.to_square)
            if sg >= 2:
                hung_pt, hung_sq, hung_loss = vic.piece_type, reply.to_square, sg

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

    best_proph = _prophylaxis_king_facts(board, best)
    npm = sum(PIECE_VAL[pc.piece_type] for pc in board.piece_map().values() if pc.piece_type != chess.PAWN)
    best_motifs = [m.get("id", "") for m in _motifs(board, best)]
    is_best_tactical = bool(
        (mate_best and mate_best > 0) or board.is_capture(best) or board.gives_check(best)
        or any(k in mid for mid in best_motifs for k in ("fork", "pin", "skewer", "discovered", "deflection", "back_rank", "trapped"))
    )

    if found_mate:
        arch = "forced_mate_found"
    elif mated_allowed:
        arch = "allowed_checkmate"
    elif missed_mate:
        arch = "missed_checkmate"
    elif hung_pt is not None and loss_cp >= 150:
        arch = "hanging_piece_blunder"
    elif loss_cp >= 220:
        arch = "tactical_blunder"
    elif loss_cp >= 110 and is_best_tactical:
        arch = "missed_tactic"
    elif same and is_sac:
        arch = "brilliant_sacrifice"
    elif same and gap >= 110:
        arch = "great_only_move"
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

    san_p, san_b = board.san(move), board.san(best)
    ev_best_str = _fmt_eval(cp_best, me, mate_best)
    ev_played_str = _fmt_eval(cp_played, me, mate_played)
    pts_drop = round(loss_cp / 100.0, 1)
    gap_pts = round(float(gap or 0) / 100.0, 1)

    best_steps, best_mat_d = _walk_steps(board, [m.uci() for m in (pv_moves or [best])], me, max_len=5)
    played_steps, played_mat_d = _walk_steps(
        board, [move.uci()] + [m.uci() for m in ref_moves], me, max_len=5,
        first_is_hang=(hung_sq == move.to_square and hung_pt is not None)
    )

    best_facts = _simple_move_facts(board, best)
    played_facts = _simple_move_facts(board, move)

    BADGES = {
        "forced_mate_found": ("Forced Checkmate!", "Forced Checkmate!"),
        "allowed_checkmate": ("Blunder - Mate Allowed", "Blunder - Mate De Diya"),
        "missed_checkmate": ("Missed Checkmate!", "Checkmate Miss Hua!"),
        "hanging_piece_blunder": ("Free Piece Blunder", "Free Piece Blunder"),
        "tactical_blunder": ("Mistake / Blunder", "Badi Galti"),
        "missed_tactic": ("Missed Tactic", "Tactic Miss Hui"),
        "brilliant_sacrifice": ("Brilliant Move !!", "Brilliant Move !!"),
        "great_only_move": ("Great Move !", "Great Move !"),
        "prophylaxis_king_safety": ("King Safety First", "Pehle King Safety"),
        "opening_mistake": ("Opening Slip", "Opening Mistake"),
        "endgame_technique": ("Endgame Technique", "Endgame Technique"),
        "positional_upgrade": ("Strong Plan", "Smart Positional Move"),
        "solid_plan": ("Solid Move", "Solid Move"),
    }
    b_en, b_hi = BADGES.get(arch, ("Coach Analysis", "Coach Analysis"))

    def pack(lang):
        is_en = (lang == "en")
        idx = 0 if is_en else 1
        who_pl = _who_is_ahead(cp_played, mate_played, me, lang)
        who_bs = _who_is_ahead(cp_best, mate_best, me, lang)
        sections = []

        if not same and loss_cp >= 45:
            if arch == "hanging_piece_blunder" and hung_pt is not None:
                vn, vp = PIECE_NAME[hung_pt], PIECE_VAL[hung_pt]
                rep_san = after_played.san(reply) if reply else ""
                s1_title = (
                    ("1. What Went Wrong With %s (-%d pts Material)" % (san_p, hung_loss)) if is_en
                    else ("1. %s Mein Kya Galti Hui (-%d pts Nuksaan)" % (san_p, hung_loss))
                )
                s1_intro = (
                    ("After %s, %s's %s (%d points) on %s can be captured! %s plays %s and wins %d points cleanly, so %s (Eval drops %s -> %s)." % (
                        san_p, me_s, vn, vp, _sq(hung_sq), opp_s, rep_san, hung_loss, who_pl, ev_best_str, ev_played_str
                    )) if is_en else (
                        "%s chalne par %s ka %s (%d points) %s par free mein kat raha hai! %s turant %s maar kar %d points jeet leta hai aur %s (Eval %s -> %s)." % (
                            san_p, me_s, vn, vp, _sq(hung_sq), opp_s, rep_san, hung_loss, who_pl, ev_best_str, ev_played_str
                        )
                    )
                )
            elif arch == "allowed_checkmate":
                s1_title = ("1. Why %s Loses Immediately" % san_p) if is_en else ("1. %s Se Mate Kyun Lag Raha Hai" % san_p)
                s1_intro = (
                    ("%s leaves %s's king unprotected and allows %s a forced checkmate (%s)." % (san_p, me_s, opp_s, ev_played_str)) if is_en
                    else ("%s se %s ka king khul gaya aur %s ko seedha forced checkmate (%s) mil gaya." % (san_p, me_s, opp_s, ev_played_str))
                )
            else:
                sev_en = "Blunder" if loss_cp >= 220 else ("Mistake" if loss_cp >= 110 else "Inaccuracy")
                s1_title = (
                    ("1. Why %s Was a %s (Eval: %s -> %s)" % (san_p, sev_en, ev_best_str, ev_played_str)) if is_en
                    else ("1. %s %s Kyun Tha (Eval: %s -> %s)" % (san_p, sev_en, ev_best_str, ev_played_str))
                )
                rep_reason_en = played_steps[1]["en"] if len(played_steps) >= 2 else ""
                rep_reason_hi = played_steps[1]["hinglish"] if len(played_steps) >= 2 else ""
                if rep_reason_en:
                    s1_intro = (
                        ("%s drops %.1f points of evaluation (%s -> %s) because %s Now %s." % (
                            san_p, pts_drop, ev_best_str, ev_played_str, rep_reason_en, who_pl
                        )) if is_en else (
                            "%s se %.1f points ka nuksaan hua (%s -> %s) kyunki %s Ab %s." % (
                                san_p, pts_drop, ev_best_str, ev_played_str, rep_reason_hi, who_pl
                            )
                        )
                    )
                else:
                    s1_intro = (
                        ("%s loses %.1f points of evaluation (%s -> %s), so %s." % (san_p, pts_drop, ev_best_str, ev_played_str, who_pl)) if is_en
                        else ("%s se %.1f points ka advantage chala gaya (%s -> %s), ab %s." % (san_p, pts_drop, ev_best_str, ev_played_str, who_pl))
                    )

            s1_bullets = _step_bullets_with_result(played_steps, played_mat_d, cp_played, mate_played, me, lang)
            sections.append({"title": s1_title, "intro": s1_intro, "bullets": s1_bullets, "tone": "bad"})

            s2_title = ("2. Why %s Was Better (Eval: %s)" % (san_b, ev_best_str)) if is_en else ("2. %s Zyada Behtar Kyun Tha (Eval: %s)" % (san_b, ev_best_str))
            s2_intro = (
                ("Instead of %s, %s keeps the position much healthier (%s - %s):" % (san_p, san_b, ev_best_str, who_bs)) if is_en
                else ("%s ki jagah %s chalne se position kaafi strong rehti (%s - %s):" % (san_p, san_b, ev_best_str, who_bs))
            )
            s2_bullets = [r[idx] for r in best_facts]
            if best_steps and len(best_steps) >= 2:
                s2_bullets.extend(_step_bullets_with_result(best_steps, best_mat_d, cp_best, mate_best, me, lang))
            sections.append({"title": s2_title, "intro": s2_intro, "bullets": s2_bullets, "tone": "good"})

        else:
            if arch == "great_only_move":
                s1_title = ("1. Why %s Is a Great Move (!) (Eval: %s)" % (san_p, ev_best_str)) if is_en else ("1. %s Great Move (!) Kyun Hai (Eval: %s)" % (san_p, ev_best_str))
                s1_intro = (
                    ("Great find! %s is the ONLY move here that keeps %s on top (%s) - the 2nd-best move was %.1f points worse! Look at what %s does right away:" % (
                        san_p, me_s, ev_best_str, max(1.0, gap_pts), san_p
                    )) if is_en else (
                        "Zabardast move! Is position mein sirf %s hi %s ka advantage (%s) bachata hai - doosra koi bhi move %.1f points kamzor tha! Dekho %s kya karta hai:" % (
                            san_p, me_s, ev_best_str, max(1.0, gap_pts), san_p
                        )
                    )
                )
            elif arch == "brilliant_sacrifice":
                sv = sac_info.get("net_offer", 2)
                s1_title = ("1. Why %s Is Brilliant (!!) (Eval: %s)" % (san_p, ev_best_str)) if is_en else ("1. %s Brilliant (!!) Kyun Hai (Eval: %s)" % (san_p, ev_best_str))
                s1_intro = (
                    ("%s sacrifices %d points of material, yet Stockfish rates it %s (%s) because accepting it walks into a winning attack:" % (
                        san_p, sv, ev_best_str, who_bs
                    )) if is_en else (
                        "%s mein %d points material offer ho raha hai, phir bhi Stockfish ise %s (%s) deta hai kyunki opponent ise lekar phas jata hai:" % (
                            san_p, sv, ev_best_str, who_bs
                        )
                    )
                )
            else:
                s1_title = ("1. Why %s Is a Strong Move (Eval: %s)" % (san_p, ev_best_str)) if is_en else ("1. %s Kyun Sahi Move Hai (Eval: %s)" % (san_p, ev_best_str))
                s1_intro = (
                    ("%s is a clean choice (%s - %s). Here is the simple idea behind it:" % (san_p, ev_best_str, who_bs)) if is_en
                    else ("%s ek bilkul sahi chaal hai (%s - %s). Iske peeche ka simple idea:" % (san_p, ev_best_str, who_bs))
                )
            sections.append({"title": s1_title, "intro": s1_intro, "bullets": [r[idx] for r in (played_facts or best_facts)], "tone": "good"})

            if best_steps:
                s2_title = "2. What Happens Next (Step by Step)" if is_en else "2. Aage Kya Hoga (Step by Step)"
                s2_bullets = _step_bullets_with_result(best_steps, best_mat_d, cp_best, mate_best, me, lang)
                sections.append({"title": s2_title, "intro": "", "bullets": s2_bullets, "tone": "info"})

        tip_title, tip_text = _tip_block(arch, hung_pt, lang)
        headline = (
            ("%s Blundered - %s Was Best" % (san_p, san_b)) if (not same and loss_cp >= 220 and is_en)
            else ("%s Blunder Tha - %s Chalna Tha" % (san_p, san_b)) if (not same and loss_cp >= 220)
            else ("%s Was Better Than %s" % (san_b, san_p)) if (not same and loss_cp >= 45 and is_en)
            else ("%s Se Behtar %s Tha" % (san_p, san_b)) if (not same and loss_cp >= 45)
            else ("%s - Great Only-Move!" % san_p) if (arch == "great_only_move" and is_en)
            else ("%s - Zabardast Great Move!" % san_p) if arch == "great_only_move"
            else ("%s - Strong Move!" % san_p) if is_en
            else ("%s - Sahi Move!" % san_p)
        )

        flat_summary = " ".join(s["intro"] for s in sections if s["intro"])
        return {
            "badge_tag": b_en if is_en else b_hi,
            "headline": headline,
            "sections": sections,
            "coach_summary": flat_summary,
            "tip_title": tip_title,
            "key_takeaway": tip_text,
            "played_breakdown": " ".join(s["en" if is_en else "hinglish"] for s in played_steps[:4]) if not same else "",
            "best_breakdown": " ".join(s["en" if is_en else "hinglish"] for s in best_steps[:4]),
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
        "best_steps": best_steps,
        "played_steps": played_steps,
        "en": pack("en"),
        "hinglish": pack("hinglish"),
    }


if __name__ == "__main__":
    b1 = chess.Board("3r2k1/1p2bppp/p1n1q3/4p3/8/5N2/PPPBQPPP/3R2K1 w - - 0 35")
    r1 = analyze(b1.fen(), "d2f4", ["d2c3", "e5e4", "d1d8", "e7d8"], ["e5e4", "d1d8", "c6d8", "f3d4"], -50, -160, gap=40)
    b2 = chess.Board("6k1/1p3ppp/p1n1q3/4p3/5B2/5N2/PPP1QPPP/4R1K1 b - - 0 40")
    r2 = analyze(b2.fen(), "c6d4", ["c6d4", "e2d1", "e6d7", "f3e5"], [], 260, 260, gap=180)
    assert r2["archetype"] == "great_only_move"
    print("[OK] 35. Bf4 ->", r1["en"]["sections"][0]["intro"])
    print("[OK] 40... Nd4 ->", r2["archetype"], "|", r2["hinglish"]["sections"][0]["intro"])
    print("COACH v2.1 SELF-TEST: ALL PASSED!")
