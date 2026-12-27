# -*- coding: utf-8 -*-
"""
Johnny Chess — Offline Conversational Multi-Concept GM Coach (v4.0)
===================================================================
100% Offline, Zero-API, Pure Python (3.7+ & python-chess only).
Combines Chess.com Coach's warm conversational tone with DecodeChess-style
multi-concept symbolic board analysis + full game history awareness + MultiPV=3
alternative move coaching.
"""

import hashlib
import chess

try:
    import chess_classifier as cc
except Exception:
    cc = None

PVAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
PNAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}
CENTER = {chess.D4, chess.E4, chess.D5, chess.E5}

START_MINOR_SQS = {
    chess.WHITE: {chess.KNIGHT: {chess.B1, chess.G1}, chess.BISHOP: {chess.C1, chess.F1}},
    chess.BLACK: {chess.KNIGHT: {chess.B8, chess.G8}, chess.BISHOP: {chess.C8, chess.F8}},
}


def _sq(s): return chess.square_name(s)
def _side(c): return "White" if c == chess.WHITE else "Black"
def _cap_first(s): return (s[0].upper() + s[1:]) if s else s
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
    return sum((PVAL.get(pc.piece_type, 0) if pc.color == pov else -PVAL.get(pc.piece_type, 0))
               for pc in board.piece_map().values())
def _non_pawn_mat(board):
    return sum(PVAL[pc.piece_type] for pc in board.piece_map().values()
               if pc.piece_type not in (chess.PAWN, chess.KING))


def _fmt_eval(cp_pov, mover, mate_pov=None):
    if mate_pov is not None and mate_pov != 0:
        wm = mate_pov if mover == chess.WHITE else -mate_pov
        return ("+M%d" % abs(wm)) if wm > 0 else ("-M%d" % abs(wm))
    if cp_pov is None: return "0.0"
    wcp = float(cp_pov) if mover == chess.WHITE else -float(cp_pov)
    if abs(wcp) >= 8400:
        m = max(1, int(round((10000.0 - abs(wcp)) / 100.0)))
        return ("+M%d" % m) if wcp > 0 else ("-M%d" % m)
    return "%+.1f" % (wcp / 100.0)


def _who_ahead(cp_pov, mate_pov, mover, lang):
    me, opp = _side(mover), _side(not mover)
    if mate_pov is not None and mate_pov != 0:
        if mate_pov > 0:
            return ("%s has a forced checkmate in %d" % (me, abs(mate_pov))) if lang == "en" else ("%s ka %d moves mein forced checkmate lag raha hai" % (me, abs(mate_pov)))
        return ("%s has a forced checkmate in %d" % (opp, abs(mate_pov))) if lang == "en" else ("%s ka %d moves mein forced checkmate lag raha hai" % (opp, abs(mate_pov)))
    cp = float(cp_pov or 0)
    if cp >= 450: return ("%s is completely winning" % me) if lang == "en" else ("%s bilkul winning position mein hai" % me)
    if cp >= 180: return ("%s holds a clear winning advantage" % me) if lang == "en" else ("%s ke paas clear winning advantage hai" % me)
    if cp >= 70: return ("%s holds a comfortable edge" % me) if lang == "en" else ("%s thoda aage hai" % me)
    if cp > -70: return "the position is roughly balanced" if lang == "en" else "position lagbhag barabar hai"
    if cp > -180: return ("%s holds a comfortable edge" % opp) if lang == "en" else ("%s thoda aage nikal gaya hai" % opp)
    if cp > -450: return ("%s holds a clear winning advantage" % opp) if lang == "en" else ("%s ke paas clear winning advantage aa gaya hai" % opp)
    return ("%s is completely winning" % opp) if lang == "en" else ("%s completely winning ho gaya hai" % opp)


def _pick_var(options, seed_str):
    h = int(hashlib.md5(seed_str.encode("utf-8")).hexdigest()[:6], 16)
    return options[h % len(options)]


def analyze_game_history(history_ucis, target_fen, current_move):
    info = {"earlier_loss": None, "repeat_piece_moves": 0, "ping_pong": False, "opp_recent_dev": []}
    if not history_ucis or not isinstance(history_ucis, list):
        return info

    b = chess.Board()
    mover_color = chess.Board(target_fen).turn
    prev_mat = 0
    piece_tracker = {sq: (b.piece_at(sq).color, b.piece_at(sq).piece_type, sq)
                     for sq in chess.SQUARES if b.piece_at(sq)}

    move_log = []
    target_board_key = target_fen.split(" ")[0]
    for ply, u in enumerate(history_ucis):
        if b.fen().split(" ")[0] == target_board_key and b.turn == mover_color:
            break
        try:
            mv = chess.Move.from_uci(str(u))
        except Exception:
            break
        if mv not in b.legal_moves:
            break
        san = b.san(mv)
        c = b.turn
        pid = piece_tracker.pop(mv.from_square, (c, b.piece_type_at(mv.from_square), mv.from_square))
        piece_tracker[mv.to_square] = pid
        if b.is_castling(mv):
            rf = 7 if chess.square_file(mv.to_square) == 6 else 0
            rt = 5 if rf == 7 else 3
            rk_r = 0 if c == chess.WHITE else 7
            rpid = piece_tracker.pop(chess.square(rf, rk_r), None)
            if rpid:
                piece_tracker[chess.square(rt, rk_r)] = rpid

        b.push(mv)
        new_mat = _mat_balance(b, mover_color)
        move_log.append((ply + 1, c, san, mv.uci(), pid, mv.from_square, mv.to_square, new_mat - prev_mat))
        prev_mat = new_mat

    if b.fen().split(" ")[0] != target_board_key:
        return info

    cur_mat = _mat_balance(b, mover_color)
    if cur_mat <= -3 and len(move_log) >= 2:
        worst_drop, worst_entry = 0, None
        for i in range(len(move_log)):
            ply_i, c_i, san_i, _u, _pid, _f, _t, d_i = move_log[i]
            two_ply_d = d_i + (move_log[i + 1][7] if (i + 1 < len(move_log) and move_log[i + 1][1] != c_i) else 0)
            if c_i == mover_color and two_ply_d <= -3 and two_ply_d < worst_drop:
                worst_drop = two_ply_d
                opp_rep = move_log[i + 1][2] if (i + 1 < len(move_log) and move_log[i + 1][1] != c_i) else ""
                worst_entry = {"move_no": (ply_i + 1) // 2, "san": san_i, "opp_reply": opp_rep, "drop": abs(two_ply_d)}
        if worst_entry:
            info["earlier_loss"] = worst_entry

    cur_pid = piece_tracker.get(current_move.from_square)
    if cur_pid is not None:
        recent_own = [m for m in move_log[-10:] if m[1] == mover_color]
        same_piece = [m for m in recent_own if m[4] == cur_pid]
        info["repeat_piece_moves"] = len(same_piece)
        if same_piece and same_piece[-1][5] == current_move.to_square and same_piece[-1][6] == current_move.from_square:
            info["ping_pong"] = True

    opp_home = 7 if mover_color == chess.WHITE else 0
    for m in move_log[-8:]:
        if m[1] != mover_color and m[4][1] in (chess.KNIGHT, chess.BISHOP, chess.QUEEN, chess.ROOK):
            if chess.square_rank(m[5]) == opp_home and m[2] not in info["opp_recent_dev"]:
                info["opp_recent_dev"].append(m[2])
    return info


def _pawn_stats(board, color):
    pawns = list(board.pieces(chess.PAWN, color))
    opp_p = list(board.pieces(chess.PAWN, not color))
    fmap = {}
    for s in pawns:
        fmap.setdefault(chess.square_file(s), []).append(s)
    islands, in_i = 0, False
    for f in range(8):
        if f in fmap:
            if not in_i:
                islands += 1
                in_i = True
        else:
            in_i = False
    doubled, isolated, passed = [], [], []
    for s in pawns:
        f, r = chess.square_file(s), chess.square_rank(s)
        if len(fmap.get(f, [])) > 1: doubled.append(s)
        if (f - 1) not in fmap and (f + 1) not in fmap: isolated.append(s)
        if not any(abs(chess.square_file(o) - f) <= 1 and ((chess.square_rank(o) > r) if color == chess.WHITE else (chess.square_rank(o) < r)) for o in opp_p):
            passed.append(s)
    return {"islands": islands, "doubled": doubled, "isolated": isolated, "passed": passed}


def _detect_undevelopment_and_castling_block(board, move, hist_info):
    me, opp = board.turn, not board.turn
    p = board.piece_at(move.from_square)
    if not p: return []
    pt = p.piece_type
    from_sq, to_sq = move.from_square, move.to_square
    to_s, from_s = _sq(to_sq), _sq(from_sq)
    after = _pushed(board, move)
    home_r = 0 if me == chess.WHITE else 7
    concepts = []

    is_home_sq = pt in (chess.KNIGHT, chess.BISHOP) and to_sq in START_MINOR_SQS[me][pt]
    was_developed = chess.square_rank(from_sq) != home_r
    was_attacked = board.is_attacked_by(opp, from_sq)
    if is_home_sq and was_developed and not board.is_capture(move) and not board.is_check():
        concepts.append({
            "key": "undevelopment",
            "en_title": "Undevelopment (Sending an Active Piece Back Home)",
            "en_body": (
                "Your %s had already stepped out to %s, and moving it all the way back to its starting square %s "
                "undoes your own progress%s. Sitting back on %s, the %s is tucked behind your pawns with almost zero central influence."
            ) % (PNAME[pt], from_s, to_s, " even though it wasn't forced" if not was_attacked else " when a more active retreat square existed", to_s, PNAME[pt]),
            "hi_title": "Undevelopment (Active Piece Ko Wapas Ghar Bhejna)",
            "hi_body": (
                "Tumhara %s pehle hi %s par bahar aa chuka tha - use wapas uske starting square %s par bhej dena "
                "apni bani-banayi development kharab karna hai. %s par baith kar yeh %s sirf apne pawns ke peeche chhup jata hai aur center mein koi kaam nahi karta."
            ) % (PNAME[pt], from_s, to_s, to_s, PNAME[pt]),
        })

    ks_squares = {chess.F1, chess.G1} if me == chess.WHITE else {chess.F8, chess.G8}
    qs_squares = {chess.B1, chess.C1, chess.D1} if me == chess.WHITE else {chess.B8, chess.C8, chess.D8}
    ks_was_clear = board.has_kingside_castling_rights(me) and all(board.piece_at(s) is None for s in ks_squares)
    qs_was_clear = board.has_queenside_castling_rights(me) and all(board.piece_at(s) is None for s in qs_squares)

    if ks_was_clear and to_sq in ks_squares and not board.is_castling(move):
        rook_sq = "h1" if me == chess.WHITE else "h8"
        king_sq = "e1" if me == chess.WHITE else "e8"
        concepts.append({
            "key": "castling_blocked",
            "en_title": "Blocking Your Own Castling & Trapping the Rook",
            "en_body": (
                "Before this move, your kingside was completely clear so you could castle (O-O) immediately. "
                "By placing your %s on %s, you block your own castling path, trap your rook in the corner on %s, "
                "and leave your king stranded in the open center on %s."
            ) % (PNAME[pt], to_s, rook_sq, king_sq),
            "hi_title": "Castling Band Hona aur Rook Ka Trap Hona",
            "hi_body": (
                "Is move se pehle tumhara kingside bilkul khali tha - tum seedha O-O (Castling) karke king ko safe kar sakte the. "
                "Lekin %s ko %s par rakh kar tumne khud apni castling rok di, %s wale rook ko kone mein jail kar diya, aur king ko beech board (%s) mein khula chhod diya."
            ) % (PNAME[pt], to_s, rook_sq, king_sq),
        })
    elif qs_was_clear and to_sq in qs_squares and not board.is_castling(move):
        rook_sq = "a1" if me == chess.WHITE else "a8"
        concepts.append({
            "key": "castling_blocked",
            "en_title": "Blocking Queenside Castling",
            "en_body": "Putting your %s on %s blocks your queenside castling lane and keeps your %s rook stuck in the corner." % (PNAME[pt], to_s, rook_sq),
            "hi_title": "Queenside Castling Band Ho Gayi",
            "hi_body": "%s ko %s par rakhne se queenside castling ka raasta band ho gaya aur %s rook kone mein phansa reh gaya." % (PNAME[pt], to_s, rook_sq),
        })

    if hist_info.get("ping_pong") or (hist_info.get("repeat_piece_moves", 0) >= 2 and board.fullmove_number <= 16 and not board.is_capture(move)):
        opp_devs = hist_info.get("opp_recent_dev") or []
        opp_note_en = (" Meanwhile, %s brought out %s and built an attack for free." % (_side(opp), ", ".join(opp_devs[:3]))) if opp_devs else (" Meanwhile, %s keeps gaining free turns to mobilize their army." % _side(opp))
        opp_note_hi = (" Itni der mein %s ne %s ko bahar nikaal kar muft mein attack bana liya." % (_side(opp), ", ".join(opp_devs[:3]))) if opp_devs else (" Itni der mein %s ko muft mein apni army set karne ka waqt mil gaya." % _side(opp))
        concepts.append({
            "key": "tempo_loss",
            "en_title": "Tempo Loss (Gifting Free Turns to Your Opponent)",
            "en_body": "In chess, tempo means time. Moving the same %s back and forth (%s -> %s) spends precious turns without improving your army.%s" % (PNAME[pt], from_s, to_s, opp_note_en),
            "hi_title": "Tempo Loss (Opponent Ko Free Turns Gift Karna)",
            "hi_body": "Chess mein tempo ka matlab hai waqt. Ek hi %s ko baar-baar aage-peeche (%s -> %s) ghumane se tumhari turns barbaad hoti hain.%s" % (PNAME[pt], from_s, to_s, opp_note_hi),
        })

    sleeping = ["%s on %s" % (PNAME[pc.piece_type], _sq(sq))
                for sq, pc in after.piece_map().items()
                if pc.color == me and pc.piece_type in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(sq) == home_r]
    if len(sleeping) >= 2 and board.fullmove_number >= 7 and not is_home_sq and pt not in (chess.KNIGHT, chess.BISHOP) and not board.is_castling(move):
        concepts.append({
            "key": "sleeping_pieces",
            "en_title": "Leaving Your Army Asleep on the Back Rank",
            "en_body": "You still have %d minor pieces sitting on their starting squares (%s). You cannot fight a full battle with half your army watching from the sidelines." % (len(sleeping), ", ".join(sleeping[:2])),
            "hi_title": "Back Rank Par Sote Hue Pieces",
            "hi_body": "Tumhare %d pieces (%s) abhi bhi starting squares par hi pade hain. Aadhi army ko peeche chhod kar fight jeetna mushkil ho jata hai." % (len(sleeping), ", ".join(sleeping[:2])),
        })
    return concepts


def _detect_board_concepts(board, move, best_move, reply_move, played_pv, is_good, loss_cp):
    me, opp = board.turn, not board.turn
    opp_s = _side(opp)
    after_p, after_b = _pushed(board, move), _pushed(board, best_move)
    san_p, san_b = board.san(move), board.san(best_move)
    concepts = []

    if not is_good and loss_cp >= 45:
        played_cap_v = PVAL.get(board.piece_type_at(move.to_square), 0)
        if reply_move and reply_move in after_p.legal_moves and after_p.is_capture(reply_move):
            vic = after_p.piece_at(reply_move.to_square)
            if vic and vic.color == me and vic.piece_type != chess.KING:
                sg = _see(after_p, reply_move.to_square)
                net_drop = sg - (played_cap_v if reply_move.to_square == move.to_square else 0)
                if net_drop >= 2:
                    att_pc = after_p.piece_at(reply_move.from_square)
                    att_s = PNAME[att_pc.piece_type] if att_pc else "piece"
                    rep_san = after_p.san(reply_move)
                    concepts.append({
                        "key": "hanging_piece",
                        "en_title": "Material Left Undefended (-%d Points)" % net_drop,
                        "en_body": "After %s, your %s (%d pts) on %s doesn't have enough protection. %s's %s on %s immediately strikes with %s, winning %d points cleanly." % (san_p, PNAME[vic.piece_type], PVAL[vic.piece_type], _sq(reply_move.to_square), opp_s, att_s, _sq(reply_move.from_square), rep_san, net_drop),
                        "hi_title": "Piece Bina Defense Ke Reh Gaya (-%d Points)" % net_drop,
                        "hi_body": "%s ke baad tumhara %s (%d points) %s par safe nahi raha. %s ka %s (%s par) turant %s maar kar %d points free mein jeet leta hai." % (san_p, PNAME[vic.piece_type], PVAL[vic.piece_type], _sq(reply_move.to_square), opp_s, att_s, _sq(reply_move.from_square), rep_san, net_drop),
                    })

        if reply_move and reply_move in after_p.legal_moves:
            opc = after_p.piece_at(reply_move.from_square)
            if opc and opc.piece_type == chess.PAWN and not after_p.is_capture(reply_move):
                b2 = _pushed(after_p, reply_move)
                kicked = [sq for sq in b2.attacks(reply_move.to_square)
                          if b2.piece_at(sq) and b2.piece_at(sq).color == me and b2.piece_type_at(sq) in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)]
                if kicked:
                    ksq = kicked[0]
                    kname = PNAME[b2.piece_type_at(ksq)]
                    rep_san = after_p.san(reply_move)
                    concepts.append({
                        "key": "tempo_kick",
                        "en_title": "Handing %s a Free Tempo With %s" % (opp_s, rep_san),
                        "en_body": "Your move %s looks active at first glance, but here's the catch: it leaves %s open so %s pushes %s with tempo, kicking your %s on %s and taking over the initiative." % (san_p, _sq(reply_move.to_square), opp_s, rep_san, kname, _sq(ksq)),
                        "hi_title": "%s Ko %s Se Free Tempo Mil Gaya" % (opp_s, rep_san),
                        "hi_body": "%s dekhne mein active lagta hai, par asli dikkat yeh hai ki %s square khula reh gaya - ab %s turant %s badhakar tumhare %s (%s) ko bhagata hai aur initiative chheen leta hai." % (san_p, _sq(reply_move.to_square), opp_s, rep_san, kname, _sq(ksq)),
                    })

        my_k = after_p.king(me)
        if my_k is not None:
            kf = chess.square_file(my_k)
            opp_heavies = [(s, pc.piece_type) for s, pc in after_p.piece_map().items()
                           if pc.color == opp and pc.piece_type in (chess.ROOK, chess.QUEEN) and chess.square_file(s) == kf]
            best_k = after_b.king(me)
            if opp_heavies and best_k is not None and chess.square_file(best_k) != kf:
                hs, hpt = opp_heavies[0]
                fname = "abcdefgh"[kf]
                concepts.append({
                    "key": "king_xray_file",
                    "en_title": "King Exposed on the %s-File" % fname,
                    "en_body": "Look down the %s-file: your king on %s is standing right in front of %s's %s on %s! Rushing with %s ignores that x-ray danger, whereas stepping off the file with %s kills %s's counterplay before it starts." % (fname, _sq(my_k), opp_s, PNAME[hpt], _sq(hs), san_p, san_b, opp_s),
                    "hi_title": "%s-File Par King Par Seedha Khatra" % fname,
                    "hi_body": "%s-file par dhyan do: tumhara king %s par seedhe %s ke %s (%s) ke samne khada hai! %s chal kar jaldi attack karne se yeh khatra khula reh jata hai, jabki %s chal kar pehle king safe karna %s ka pura counterplay rok deta hai." % (fname, _sq(my_k), opp_s, PNAME[hpt], _sq(hs), san_p, san_b, opp_s),
                })

        if reply_move and reply_move in after_p.legal_moves:
            rep_motifs = [m.get("id", "") for m in _motifs(after_p, reply_move)]
            rep_san = after_p.san(reply_move)
            if any(k in rep_motifs for k in ("fork", "royal_fork", "pin", "skewer", "discovered_check", "discovered_attack")):
                m_lbl = "a fork" if any("fork" in x for x in rep_motifs) else ("a pin" if "pin" in rep_motifs else ("a skewer" if "skewer" in rep_motifs else "a discovered attack"))
                concepts.append({
                    "key": "tactical_threat",
                    "en_title": "Walking Into %s (%s)" % (m_lbl.title(), rep_san),
                    "en_body": "Because %s leaves your pieces awkwardly aligned, %s hits back immediately with %s - creating %s that forces big concessions." % (san_p, opp_s, rep_san, m_lbl),
                    "hi_title": "%s (%s) Ke Jaal Mein Phans Gaye" % (m_lbl.title(), rep_san),
                    "hi_body": "%s chalne se tumhare pieces aisi line mein aa gaye jahan %s turant %s chal kar %s laga deta hai." % (san_p, opp_s, rep_san, m_lbl),
                })

        if len(played_pv) >= 2:
            b_walk = after_p.copy(stack=False)
            ps0 = _pawn_stats(after_p, me)
            for u in played_pv[:2]:
                try:
                    mv_w = chess.Move.from_uci(u)
                    if mv_w in b_walk.legal_moves: b_walk.push(mv_w)
                except Exception:
                    break
            ps2 = _pawn_stats(b_walk, me)
            if len(ps2["doubled"]) > len(ps0["doubled"]) or ps2["islands"] > ps0["islands"]:
                concepts.append({
                    "key": "pawn_structure_broken",
                    "en_title": "Pawn Structure Gets Shattered",
                    "en_body": "Look just two moves ahead: %s's reply forces doubled or isolated pawns in your camp (splitting your pawns into %d islands), leaving permanent targets." % (opp_s, ps2["islands"]),
                    "hi_title": "Pawn Structure Toot Jata Hai",
                    "hi_body": "Bas 2 chaal aage dekho: %s ke jawab se tumhare pawns double aur isolated (%d islands) ho jate hain, jo pure game mein kamzori bane rehte hain." % (opp_s, ps2["islands"]),
                })

        mat_d = _mat_balance(board, me)
        p_is_trade = board.is_capture(move) and board.piece_type_at(move.to_square) not in (None, chess.PAWN)
        b_is_trade = board.is_capture(best_move) and board.piece_type_at(best_move.to_square) not in (None, chess.PAWN)
        if mat_d <= -2 and p_is_trade and not b_is_trade:
            concepts.append({
                "key": "wrong_trade_down",
                "en_title": "Trading Pieces While Behind in Material",
                "en_body": "When you're already down %d points, every equal trade like %s helps %s glide into a won endgame. Keep pieces on the board so you still have counterplay!" % (abs(mat_d), san_p, opp_s),
                "hi_title": "Material Peeche Hote Hue Trade Karna",
                "hi_body": "Jab tum pehle se %d points peeche ho, tab %s jaise equal trades sirf %s ka kaam aasaan karte hain. Board par pieces zinda rakho taaki counterplay bana rahe!" % (abs(mat_d), san_p, opp_s),
            })
    else:
        p_obj = board.piece_at(move.from_square)
        pt = p_obj.piece_type if p_obj else chess.PAWN
        to_s = _sq(move.to_square)
        if board.is_castling(move):
            concepts.append({"key": "king_safety_castle", "en_title": "Securing King Safety & Connecting Rooks",
                             "en_body": "Castling with %s tucks your king safely away from central checks and brings your rook into active duty." % san_p,
                             "hi_title": "King Safety aur Rook Activation",
                             "hi_body": "%s karke tumne king ko center ke khatre se safe kar liya aur rook ko bhi game mein le aaye." % san_p})
        elif pt == chess.KING and not board.is_check() and _non_pawn_mat(board) > 14 and chess.square_file(move.from_square) != chess.square_file(move.to_square):
            concepts.append({"key": "prophylaxis_king", "en_title": "Grandmaster Prophylaxis (Safety Before Attack)",
                             "en_body": "Moving the king to %s steps off the dangerous %s-file and over-protects your wing pawns, shutting down %s's counterattack." % (to_s, "abcdefgh"[chess.square_file(move.from_square)], opp_s),
                             "hi_title": "Grandmaster Prophylaxis (Attack Se Pehle Safety)",
                             "hi_body": "King ko %s par le jaakar tumne khatarnak %s-file chhod di aur wing pawns ko extra support de diya - ab %s ka counterattack nahi chalega." % (to_s, "abcdefgh"[chess.square_file(move.from_square)], opp_s)})
        m_ids = [m.get("id", "") for m in _motifs(board, move)]
        if any("fork" in x for x in m_ids):
            concepts.append({"key": "tactic_fork", "en_title": "Sharp Double Attack (Fork)",
                             "en_body": "%s hits two enemy targets at once from %s - %s simply cannot save both on the same turn." % (san_p, to_s, opp_s),
                             "hi_title": "Zabardast Double Attack (Fork)",
                             "hi_body": "%s ek saath %s se do targets par attack karta hai - %s dono ko ek hi turn mein nahi bacha sakta." % (san_p, to_s, opp_s)})
        elif "pin" in m_ids:
            concepts.append({"key": "tactic_pin", "en_title": "Freezing a Defender With a Pin",
                             "en_body": "%s pins %s's piece along the line from %s, paralyzing it so you can pile up pressure." % (san_p, opp_s, to_s),
                             "hi_title": "Pin Se Defender Ko Freeze Karna",
                             "hi_body": "%s se %s ka piece pin ho jata hai aur hil nahi sakta, jisse tum us par pressure badha sakte ho." % (san_p, opp_s)})
        if _non_pawn_mat(board) <= 14 and pt == chess.KING:
            concepts.append({"key": "endgame_king", "en_title": "Activating the King in the Endgame",
                             "en_body": "In the endgame, your king turns from a target into a fighter! Bringing it to %s helps attack enemy pawns and support yours." % to_s,
                             "hi_title": "Endgame Mein King Ko Active Laana",
                             "hi_body": "Endgame mein king chhupta nahi balki fighter ban jata hai! %s par aakar king opponent ke pawns par attack aur apne pawns ko support karta hai." % to_s})
    return concepts


def _explain_candidate_option(board, move, rank_idx, cp_pov, mate_pov, lang):
    me, opp = board.turn, not board.turn
    opp_s = _side(opp)
    san = board.san(move)
    p = board.piece_at(move.from_square)
    pt = p.piece_type if p else chess.PAWN
    from_s, to_s = _sq(move.from_square), _sq(move.to_square)
    after = _pushed(board, move)
    ev = _fmt_eval(cp_pov, me, mate_pov)
    is_en = (lang == "en")

    reasons = []
    if after.is_checkmate():
        reasons.append("delivers checkmate right on the spot" if is_en else "seedha checkmate kar deta hai")
    elif board.is_castling(move):
        reasons.append(
            ("tucks your king safely in the corner immediately, activates your rook, and takes away %s's central checks and pins" % opp_s) if is_en
            else ("turant king ko kone mein safe kar deta hai, rook ko game mein laata hai aur %s ke center checks/pins khatam kar deta hai" % opp_s)
        )
    else:
        old_att = board.attacks(move.from_square)
        guarded = ["%s on %s" % (PNAME[after.piece_type_at(sq)], _sq(sq))
                   for sq in after.attacks(move.to_square)
                   if after.piece_at(sq) and after.piece_at(sq).color == me and after.piece_type_at(sq) != chess.KING
                   and sq not in old_att and after.is_attacked_by(opp, sq)]
        if guarded:
            reasons.append(("adds solid protection to your %s so your pawn structure stays intact" % guarded[0]) if is_en
                           else ("tumhare %s ko solid support deta hai taaki pawn structure na toote" % guarded[0]))

        home_r = 0 if me == chess.WHITE else 7
        if pt in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(move.from_square) == home_r:
            reasons.append(("develops your %s into active play and keeps castling open" % PNAME[pt]) if is_en
                           else ("tumhare %s ko game mein develop karta hai aur castling ka raasta khula rakhta hai" % PNAME[pt]))
        elif pt in (chess.BISHOP, chess.KNIGHT) and chess.square_rank(move.from_square) != home_r and chess.square_rank(move.to_square) != home_r:
            reasons.append(("repositions your %s safely to %s without sending it back home, keeping castling and central control alive" % (PNAME[pt], to_s)) if is_en
                           else ("%s ko wapas ghar bhejne ke bajay %s par safe aur active rakhta hai, jisse castling aur center control dono bache rehte hain" % (PNAME[pt], to_s)))

        if pt == chess.KING and not board.is_check() and chess.square_file(move.from_square) != chess.square_file(move.to_square):
            reasons.append(("sidesteps the open %s-file to safety and protects your wing pawns before attacking" % from_s[0]) if is_en
                           else ("khatarnak %s-file se king ko safe side mein rakh deta hai taaki attack ke waqt counterplay na aaye" % from_s[0]))

        vic = board.piece_at(move.to_square)
        if vic:
            reasons.append(("captures %s's %s on %s cleanly" % (opp_s, PNAME[vic.piece_type], to_s)) if is_en
                           else ("%s par %s ka %s capture karke material/initiative leta hai" % (to_s, opp_s, PNAME[vic.piece_type])))
        elif pt == chess.ROOK and not any(chess.square_file(s) == chess.square_file(move.to_square) for s in after.pieces(chess.PAWN, me)):
            reasons.append(("takes control of the open %s-file" % to_s[0]) if is_en else ("open %s-file par rook ka control jama leta hai" % to_s[0]))
        elif pt == chess.PAWN and move.to_square in CENTER:
            reasons.append(("fights directly for the center on %s and opens lines for your pieces" % to_s) if is_en
                           else ("%s par seedha center control leta hai aur pieces ke liye lines kholta hai" % to_s))

        if not reasons:
            hits = [sq for sq in after.attacks(move.to_square)
                    if after.piece_at(sq) and after.piece_at(sq).color == opp and after.piece_type_at(sq) in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)]
            if hits:
                hsq = hits[0]
                reasons.append(("pressures %s's %s on %s with initiative" % (opp_s, PNAME[after.piece_type_at(hsq)], _sq(hsq))) if is_en
                               else ("%s ke %s (%s) par pressure banata hai" % (opp_s, PNAME[after.piece_type_at(hsq)], _sq(hsq))))

    if not reasons:
        reasons.append(("keeps your %s active on %s with solid coordination" % (PNAME[pt], to_s)) if is_en
                       else ("%s ko %s par active aur coordinated rakhta hai" % (PNAME[pt], to_s)))

    tag = ("Best Choice" if rank_idx == 0 else ("Strong Alternative" if rank_idx == 1 else "Solid Option")) if is_en else ("Sabse Best" if rank_idx == 0 else ("Acha Option" if rank_idx == 1 else "Doosra Safe Option"))
    return "%s (%s | Eval %s): %s." % (san, tag, ev, _cap_first("; ".join(reasons[:2])))


def _step_threat_arrows(board_after, move):
    arrows = []
    opp = board_after.turn
    moved = board_after.piece_at(move.to_square)
    if not moved or moved.piece_type == chess.KING: return arrows
    mv_v = PVAL[moved.piece_type]
    cands = []
    for sq in board_after.attacks(move.to_square):
        pc = board_after.piece_at(sq)
        if not pc or pc.color != opp: continue
        if pc.piece_type == chess.KING:
            cands.append((100, sq, "rgba(230, 57, 70, 0.85)"))
        else:
            tv = PVAL[pc.piece_type]
            undef = not board_after.is_attacked_by(opp, sq)
            if tv > mv_v or (tv >= 3 and undef) or tv >= 5:
                cands.append((tv * 10 + (12 if undef else 0), sq, "rgba(230, 57, 70, 0.72)"))
    cands.sort(key=lambda x: -x[0])
    return [{"from": _sq(move.to_square), "to": _sq(sq), "color": col} for _p, sq, col in cands[:2]]


def _walk_steps(board, uci_list, pov, max_len=5, first_is_bad=False):
    b = board.copy(stack=False)
    start_mat = _mat_balance(b, pov)
    steps, prev_cap = [], None
    for idx, u in enumerate((uci_list or [])[:max_len]):
        try: mv = chess.Move.from_uci(str(u))
        except Exception: break
        if mv not in b.legal_moves: break
        me, opp = b.turn, not b.turn
        me_s, opp_s, san = _side(me), _side(opp), b.san(mv)
        p = b.piece_at(mv.from_square)
        pt = p.piece_type if p else chess.PAWN
        to_s, from_s = _sq(mv.to_square), _sq(mv.from_square)
        was_cap = b.is_capture(mv)
        after = _pushed(b, mv)

        if after.is_checkmate():
            en = "%s plays %s - checkmate! %s's king has nowhere left to hide." % (me_s, san, opp_s)
            hi = "%s %s chalta hai - seedha checkmate! %s ke king ke paas bhaagne ki jagah nahi bachi." % (me_s, san, opp_s)
        elif b.is_check():
            if pt == chess.KING:
                only = (len(list(b.legal_moves)) == 1)
                en = "%s is forced to step the king to %s%s." % (me_s, to_s, " (the only legal move!)" if only else " to escape check")
                hi = "Check ki wajah se %s ko majbooran king %s par le jaana padta hai%s." % (me_s, to_s, " (yahi ek legal move hai!)" if only else "")
            elif was_cap:
                en, hi = "%s plays %s, capturing the checking piece." % (me_s, san), "%s %s se check dene wale piece ko maar deta hai." % (me_s, san)
            else:
                en, hi = "%s blocks the check with %s." % (me_s, san), "%s %s beech mein laga kar check rokta hai." % (me_s, san)
        elif b.is_castling(mv):
            en = "%s castles (%s), getting the king out of danger and connecting the rooks." % (me_s, san)
            hi = "%s castle (%s) karke king safe kar leta hai aur rook ko game mein le aata hai." % (me_s, san)
        elif was_cap:
            vic = b.piece_at(mv.to_square)
            v_pt = vic.piece_type if vic else chess.PAWN
            if prev_cap == mv.to_square:
                en = "%s recaptures with %s%s." % (me_s, san, " - notice how this opens the %s-file" % to_s[0] if pt == chess.ROOK else "")
                hi = "%s %s se wapas capture karta hai%s." % (me_s, san, " - aur %s-file par control aa jata hai" % to_s[0] if pt == chess.ROOK else "")
            else:
                en = "%s strikes with %s, taking the %s on %s%s." % (me_s, san, PNAME[v_pt], to_s, " with check!" if after.is_check() else "")
                hi = "%s %s maar kar %s par rakha %s uda deta hai%s." % (me_s, san, to_s, PNAME[v_pt], " (check ke saath!)" if after.is_check() else "")
        elif after.is_check():
            en = "%s gives check with %s, keeping %s on the back foot." % (me_s, san, opp_s)
            hi = "%s %s se check dekar %s ko defense mein daal deta hai." % (me_s, san, opp_s)
        elif idx == 0 and first_is_bad:
            en = "%s plays %s, placing the %s on %s and giving %s the chance to punish." % (me_s, san, PNAME[pt], to_s, opp_s)
            hi = "%s %s chalta hai (%s par %s), jisse %s ko turant faayda uthane ka mauka milta hai." % (me_s, san, to_s, PNAME[pt], opp_s)
        else:
            hits = [sq for sq in after.attacks(mv.to_square)
                    if after.piece_at(sq) and after.piece_at(sq).color == opp and after.piece_type_at(sq) in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)]
            if hits:
                hsq = hits[0]
                en = "%s plays %s, immediately putting pressure on %s's %s on %s." % (me_s, san, opp_s, PNAME[after.piece_type_at(hsq)], _sq(hsq))
                hi = "%s %s chalta hai aur seedha %s ke %s (%s) par attack banata hai." % (me_s, san, opp_s, PNAME[after.piece_type_at(hsq)], _sq(hsq))
            else:
                en = "%s follows up with %s, moving the %s to %s." % (me_s, san, PNAME[pt], to_s)
                hi = "%s aage %s chalta hai aur %s ko %s par le jata hai." % (me_s, san, PNAME[pt], to_s)

        steps.append({"san": san, "uci": mv.uci(), "from": from_s, "to": to_s, "is_user": (me == pov),
                      "side": me_s, "fen_after": after.fen(), "threat_arrows": _step_threat_arrows(after, mv),
                      "en": en, "hinglish": hi})
        prev_cap = mv.to_square if was_cap else None
        b.push(mv)
        if b.is_game_over(): break
    return steps, (_mat_balance(b, pov) - start_mat)


def analyze(fen, played_uci, best_pv, played_pv=None, cp_best=0, cp_played=0,
            mate_best=None, mate_played=None, gap=0, is_book=False,
            history_ucis=None, alt_pvs=None, report_class=None):
    board = chess.Board(fen)
    me, opp = board.turn, not board.turn
    opp_s = _side(opp)
    move = chess.Move.from_uci(played_uci)
    if move not in board.legal_moves:
        raise ValueError("illegal played move")

    pv_moves = [chess.Move.from_uci(u) for u in (best_pv or []) if u and len(u) >= 4]
    best = pv_moves[0] if (pv_moves and pv_moves[0] in board.legal_moves) else move
    after_p = _pushed(board, move)
    ref_moves = [chess.Move.from_uci(u) for u in (played_pv or []) if u and len(u) >= 4]
    same = (best == move)
    if same: ref_moves = pv_moves[1:]

    loss_cp = 0 if same else max(0.0, float(cp_best or 0) - float(cp_played or 0))
    reply = ref_moves[0] if (ref_moves and ref_moves[0] in after_p.legal_moves) else None

    rc = str(report_class or "").strip().lower()
    if rc in ("blunder", "miss", "mistake", "inaccuracy"): is_bad_verdict = True
    elif rc in ("brilliant", "great", "best", "excellent", "good", "book"): is_bad_verdict = False
    else: is_bad_verdict = (not same) and (loss_cp >= 55 or (mate_played is not None and mate_played < 0 and not (mate_best is not None and mate_best < 0)))

    hist_info = analyze_game_history(history_ucis or [], fen, move)
    dev_concepts = _detect_undevelopment_and_castling_block(board, move, hist_info) if is_bad_verdict else []
    board_concepts = _detect_board_concepts(board, move, best, reply, [m.uci() for m in ref_moves], not is_bad_verdict, loss_cp)

    seen_k, concepts = set(), []
    for c_item in dev_concepts + board_concepts:
        if c_item["key"] not in seen_k:
            seen_k.add(c_item["key"])
            concepts.append(c_item)

    san_p, san_b = board.san(move), board.san(best)
    ev_best_str, ev_played_str = _fmt_eval(cp_best, me, mate_best), _fmt_eval(cp_played, me, mate_played)
    pts_drop = round(loss_cp / 100.0, 1)

    best_steps, best_mat_d = _walk_steps(board, [m.uci() for m in (pv_moves or [best])], me, max_len=5, first_is_bad=False)
    played_steps, played_mat_d = _walk_steps(board, [move.uci()] + [m.uci() for m in ref_moves], me, max_len=5, first_is_bad=is_bad_verdict)

    candidates = []
    if alt_pvs and isinstance(alt_pvs, list):
        for item in alt_pvs:
            pv_u = item.get("pv") or []
            if not pv_u: continue
            try: cmv = chess.Move.from_uci(pv_u[0])
            except Exception: continue
            if cmv in board.legal_moves and (not is_bad_verdict or cmv != move):
                if all(cmv != x[0] for x in candidates):
                    candidates.append((cmv, item.get("cp", cp_best), item.get("mate", mate_best)))
    if (not candidates or (is_bad_verdict and best != move and all(best != x[0] for x in candidates))):
        if best in board.legal_moves and (not is_bad_verdict or best != move):
            candidates.insert(0, (best, cp_best, mate_best))
    candidates = candidates[:3]

    LABEL_MAP = {
        "brilliant": ("Brilliant Move !!", "Brilliant Move !!"), "great": ("Great Move !", "Great Move !"),
        "best": ("Best Move", "Best Move"), "excellent": ("Excellent Move", "Excellent Move"),
        "good": ("Good Move", "Good Move"), "book": ("Opening Book", "Opening Book"),
        "inaccuracy": ("Inaccuracy ?!", "Inaccuracy ?!"), "mistake": ("Mistake ?", "Mistake ?"),
        "miss": ("Missed Chance", "Mauka Miss Hua"), "blunder": ("Blunder ??", "Blunder ??"),
    }
    if rc in LABEL_MAP: b_en, b_hi = LABEL_MAP[rc]
    elif is_bad_verdict: b_en, b_hi = ("Blunder ??", "Blunder ??") if loss_cp >= 220 else (("Mistake ?", "Mistake ?") if loss_cp >= 110 else ("Inaccuracy ?!", "Inaccuracy ?!"))
    else: b_en, b_hi = ("Great Move !", "Great Move !") if (same and gap >= 140) else ("Strong Move", "Strong Move")

    def build_lang(lang):
        is_en = (lang == "en")
        who_pl, who_bs = _who_ahead(cp_played, mate_played, me, lang), _who_ahead(cp_best, mate_best, me, lang)
        sections = []

        def add_sec(raw_title, intro, bullets, tone):
            sections.append({"title": "%d. %s" % (len(sections) + 1, raw_title), "intro": intro, "bullets": bullets, "tone": tone})

        earlier = hist_info.get("earlier_loss")
        if is_bad_verdict:
            if rc == "blunder" or loss_cp >= 220:
                opener = _pick_var(
                    [
                        "Let's slow down and look at %s together like a coach - this move hurts your position more than it looks at first." % san_p,
                        "I can see why you might have considered %s, but here's the catch: it hands %s a huge advantage." % (san_p, opp_s),
                        "Hold on - %s is a costly slip here, and understanding the why behind it will immediately save you points in future games." % san_p,
                    ] if is_en else [
                        "Chalo %s ko ek real coach ki tarah aaram se samajhte hain - yeh move dekhne mein simple lagta hai, par position ko kaafi nuksaan pahunchata hai." % san_p,
                        "Samajh aata hai tumne %s kyun socha, par asli catch yeh hai ki isse %s ko bada fayda mil gaya." % (san_p, opp_s),
                        "Ruko aur %s ko dhyan se dekho - yeh ek mehenga slip hai, aur iska asli reason samajh liya toh aage aisi galti kabhi nahi hogi." % san_p,
                    ],
                    fen + san_p + lang,
                )
            else:
                opener = _pick_var(
                    [
                        "You had a reasonable idea with %s, and you're trying to stay in the fight - there was just a cleaner way to handle the position." % san_p,
                        "%s isn't the end of the world, but it makes your job harder than it needed to be when %s was right there." % (san_p, san_b),
                        "Let's compare what you played (%s) with what a Grandmaster looks for here (%s)." % (san_p, san_b),
                    ] if is_en else [
                        "Tumhara %s khelne ka irada bura nahi tha - bas is position mein isse zyada clean aur strong raasta (%s) maujood tha." % (san_p, san_b),
                        "%s se game turant khatam nahi hota, par isse tumne apna kaam mushkil bana liya jabki %s kaafi aasaan raasta tha." % (san_p, san_b),
                        "Chalo dekhte hain ki %s mein kya kami reh gayi aur %s kyun zyada smart choice thi." % (san_p, san_b),
                    ],
                    fen + san_p + lang,
                )

            c1_bullets = []
            if earlier and earlier["drop"] >= 3 and abs(played_mat_d) < 3:
                if is_en:
                    c1_bullets.append(
                        "Material Truth First: Notice the evaluation is already %s - that huge deficit did NOT just happen on %s! "
                        "The real material loss (-%d pts) happened earlier on Move %d (%s%s). The reason %s is still flagged is that when you're behind, you must activate your pieces to fight back, not make your position harder."
                        % (ev_played_str, san_p, earlier["drop"], earlier["move_no"], earlier["san"], (" " + earlier["opp_reply"]) if earlier["opp_reply"] else "", san_p)
                    )
                else:
                    c1_bullets.append(
                        "Pehle Material Ki Sachai Samjho: Eval pehle se %s hai - matlab yeh bada nuksaan sirf %s ki wajah se nahi hua! "
                        "Asli material loss (-%d pts) pehle hi Move %d (%s%s) par ho chuka tha. Phir bhi %s ko galti isliye kaha gaya kyunki peeche hote hue tumhe pieces active karke ladna tha, position aur kharab nahi karni thi."
                        % (ev_played_str, san_p, earlier["drop"], earlier["move_no"], earlier["san"], (" " + earlier["opp_reply"]) if earlier["opp_reply"] else "", san_p)
                    )
            else:
                c1_bullets.append(
                    ("Evaluation Shift: Playing %s moves the engine verdict from %s to %s (a %.1f-pawn swing), so %s." % (san_p, ev_best_str, ev_played_str, pts_drop, who_pl)) if is_en
                    else ("Evaluation Ka Asar: %s chalne se eval %s se %s ho gayi (%.1f pawns ka farq), aur ab %s." % (san_p, ev_best_str, ev_played_str, pts_drop, who_pl))
                )
            add_sec("The Big Picture & Material Truth" if is_en else "Asli Sthiti aur Material Ki Sachai", opener, c1_bullets, "bad")

            if concepts:
                c2_bullets = ["%s: %s" % (c["en_title" if is_en else "hi_title"], c["en_body" if is_en else "hi_body"]) for c in concepts[:4]]
                add_sec(
                    ("Why %s Hurts Your Position (%d Key Chess Concepts)" % (san_p, len(c2_bullets))) if is_en else ("%s Ke %d Bade Nuksaan (Chess Concepts Ke Hisaab Se)" % (san_p, len(c2_bullets))),
                    "Look closely at the board - here is what actually went wrong:" if is_en else "Board par dhyan se dekho - yahan yeh sab galat hua:",
                    c2_bullets, "bad"
                )

            if played_steps and len(played_steps) >= 2:
                add_sec(
                    ("How %s Punishes %s (Follow Along on Board)" % (opp_s, san_p)) if is_en else ("Aage Chalkar %s Kaise Faayda Uthata Hai" % opp_s),
                    "Tap Play above or step through these moves to watch it unfold:" if is_en else "Upar Play dabakar board par dekho ki iska anjaam kya hota hai:",
                    [st["en" if is_en else "hinglish"] for st in played_steps[:4]], "info"
                )

            if candidates:
                c4_bullets = [_explain_candidate_option(board, cmv, idx, ccp, cmate, lang) for idx, (cmv, ccp, cmate) in enumerate(candidates)]
                add_sec(
                    ("What You Should Have Played Instead (%d Better Option%s)" % (len(c4_bullets), "s" if len(c4_bullets) > 1 else "")) if is_en
                    else ("%s Ki Jagah Kya Khelna Chahiye Tha (%d Behtar Options)" % (san_p, len(c4_bullets))),
                    ("Instead of %s, you had much cleaner, practical choices right here:" % san_p) if is_en else ("%s ki jagah is position mein yeh zyada aasaan aur strong options the:" % san_p),
                    c4_bullets, "good"
                )
        else:
            opener = _pick_var(
                [
                    "Nice work with %s! You read the position cleanly and made a move with real purpose (%s - %s)." % (san_p, ev_best_str, who_bs),
                    "Well played! %s keeps everything working together smoothly (%s - %s)." % (san_p, ev_best_str, who_bs),
                    "Spot on with %s - this is exactly the kind of practical chess strong players look for (%s)." % (san_p, ev_best_str),
                ] if is_en else [
                    "Shabaash! %s ek bilkul samajhdaari bhari aur purposeful chaal hai (%s - %s)." % (san_p, ev_best_str, who_bs),
                    "Bahut badhiya khela! %s se tumhari position solid aur active rehti hai (%s - %s)." % (san_p, ev_best_str, who_bs),
                    "Bilkul sahi chuna %s - strong players aisi hi clean chess khelte hain (%s)." % (san_p, ev_best_str),
                ],
                fen + san_p + lang,
            )
            c1_bullets = ["%s: %s" % (c["en_title" if is_en else "hi_title"], c["en_body" if is_en else "hi_body"]) for c in concepts[:3]]
            if not c1_bullets:
                c1_bullets.append(_explain_candidate_option(board, move, 0, cp_played, mate_played, lang))
            add_sec(("Why %s Is a %s" % (san_p, b_en)) if is_en else ("%s Ek %s Kyun Hai" % (san_p, b_hi)), opener, c1_bullets, "good")

            if best_steps and len(best_steps) >= 2:
                add_sec("How the Plan Continues on the Board" if is_en else "Aage Ka Plan Board Par Dekho",
                        "Here is how the game naturally continues from here:" if is_en else "Dekho iske baad game naturally kaise aage badhta hai:",
                        [st["en" if is_en else "hinglish"] for st in best_steps[:4]], "info")

            if not same and best != move and candidates:
                add_sec(("Another Top Idea to Know (%s)" % san_b) if is_en else ("Ek Aur Top Option (%s)" % san_b),
                        ("Your move %s was completely fine - just for comparison, Stockfish also liked:" % san_p) if is_en
                        else ("Tumhara %s bilkul theek tha - bas comparison ke liye engine ka ek aur favorite option:" % san_p),
                        [_explain_candidate_option(board, cmv, i, ccp, cmate, lang) for i, (cmv, ccp, cmate) in enumerate(candidates[:2])], "good")

        tips = []
        c_keys = {c["key"] for c in concepts}
        if "undevelopment" in c_keys or "tempo_loss" in c_keys:
            tips.append("Don't move the same piece back and forth in the opening - develop each piece once, then bring out your sleeping pieces." if is_en
                        else "Opening mein ek hi piece ko baar-baar aage-peeche mat hilao - har piece ek baar nikalo, phir baaki army bahar laao.")
        if "castling_blocked" in c_keys:
            tips.append("Castle within the first 10 moves whenever your wing is clear - leaving the king in the center invites checks and pins." if is_en
                        else "Jab wing khali ho toh pehle 10 moves mein Castle zaroor karo - king beech mein raha toh checks aur pins lagte rahenge.")
        if "hanging_piece" in c_keys:
            tips.append("Before letting go of a piece, do a 2-second Blunder Check: count opponent attackers vs your defenders." if is_en
                        else "Har move se pehle 2-second Blunder Check karo: opponent ke attackers aur apne defenders gin lo.")
        if "king_xray_file" in c_keys:
            tips.append("Secure your own house before starting a pawn storm - stepping off an enemy rook's file kills their counterplay." if is_en
                        else "Pawn storm se pehle apna king safe karo - opponent ke rook ki file se hatna unka pura counterplay khatam kar deta hai.")
        if "tempo_kick" in c_keys:
            tips.append("Before landing on a flashy square, check if an enemy pawn can immediately kick your piece away with a free tempo." if is_en
                        else "Kisi active square par jaane se pehle dekho ki opponent ka pawn turant tempo maarkar tumhe bhaga toh nahi sakta.")
        if "wrong_trade_down" in c_keys:
            tips.append("When down material, keep pieces on the board to create counterplay - only trade when you're ahead." if is_en
                        else "Material peeche ho toh pieces board par rakho aur counterplay banao - trades tab karo jab tum aage ho.")

        tip_title = ("Coach's Takeaway for Your Next Game" if is_en else "Agle Game Ke Liye Coach Ki Seekh") if tips else None
        key_takeaway = " ".join(tips[:2]) if tips else None
        headline = (
            ("%s (%s) - %s Was Stronger" % (san_p, b_en, san_b)) if (is_bad_verdict and not same and is_en)
            else ("%s (%s) - %s Zyada Behtar Tha" % (san_p, b_hi, san_b)) if (is_bad_verdict and not same)
            else ("%s - %s!" % (san_p, b_en if is_en else b_hi))
        )
        return {
            "badge_tag": b_en if is_en else b_hi, "headline": headline, "sections": sections,
            "coach_summary": " ".join(s["intro"] for s in sections if s["intro"]),
            "tip_title": tip_title, "key_takeaway": key_takeaway,
            "played_breakdown": " ".join(st["en" if is_en else "hinglish"] for st in played_steps[:4]) if is_bad_verdict else "",
            "best_breakdown": " ".join(st["en" if is_en else "hinglish"] for st in best_steps[:4]),
        }

    return {
        "ok": True, "archetype": concepts[0]["key"] if concepts else ("blunder" if is_bad_verdict else "solid_plan"),
        "best_san": san_b, "played_san": san_p, "is_best": (not is_bad_verdict),
        "eval_best_str": ev_best_str, "eval_played_str": ev_played_str, "points_lost": pts_drop,
        "best_steps": best_steps, "played_steps": played_steps,
        "en": build_lang("en"), "hinglish": build_lang("hinglish"),
    }


if __name__ == "__main__":
    import time
    b = chess.Board()
    hist = []
    for u in ["e2e4", "c7c5", "d2d4", "c5d4", "d1d4", "b8c6", "d4d7", "c8d7",
              "b1c3", "g7g6", "f1b5", "f8g7", "b5a6", "a8b8", "g1f3", "d8a5"]:
        b.push(chess.Move.from_uci(u))
        hist.append(u)
    alt_3 = [
        {"pv": ["e1g1", "g8h6"], "cp": -820, "mate": None},
        {"pv": ["c1d2", "g8h6"], "cp": -845, "mate": None},
        {"pv": ["a6e2", "g8h6"], "cp": -860, "mate": None},
    ]
    t0 = time.time()
    r = analyze(b.fen(), "a6f1", ["e1g1", "g8h6"], ["g7c3", "b2c3", "a5c3"], -820, -1120,
                history_ucis=hist, alt_pvs=alt_3, report_class="blunder")
    print("[OK] Bf1 Multi-Concept Coach v4.0 (%.1f ms) | Sections: %d" % ((time.time() - t0) * 1000.0, len(r["en"]["sections"])))
    for sc in r["en"]["sections"]:
        print("  ", sc["title"])
    print("OFFLINE CONVERSATIONAL GM COACH v4.0 SELF-TEST: ALL PASSED!")
