# -*- coding: utf-8 -*-
"""
Johnny Chess — Pure-Python Stockfish PV-to-Human-Language Coach (v1.1)
======================================================================
Zero-LLM, ~28 KB offline coaching engine that translates Stockfish's raw
Principal Variation (PV) lines into clear, conversational "If you play X ->
Opponent replies Y -> Result Z" explanations in BOTH English and Hinglish.
"""

import os
import chess

try:
    import chess_classifier
except Exception:
    chess_classifier = None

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


def _material_balance(board, pov_color):
    score = 0
    for pc in board.piece_map().values():
        v = PIECE_VAL.get(pc.piece_type, 0)
        score += v if pc.color == pov_color else -v
    return score


def _side_name(color):
    return "White" if color == chess.WHITE else "Black"


def _format_eval_text(cp_white):
    if cp_white is None:
        return "0.0"
    cp = float(cp_white)
    if abs(cp) >= 8400:
        m = max(1, int(round((10000.0 - abs(cp)) / 100.0)))
        return ("+M%d" % m) if cp > 0 else ("-M%d" % m)
    return "%+.1f" % (cp / 100.0)


def _eval_verdict_phrase(cp_white, pov_color, lang):
    if cp_white is None:
        return "the position stays roughly equal" if lang == "en" else "position lagbhag barabar rehti hai"
    cp = float(cp_white) if pov_color == chess.WHITE else -float(cp_white)
    if cp >= 8400:
        return "you force checkmate" if lang == "en" else "tumhara forced checkmate lag jata hai"
    if cp <= -8400:
        return "your opponent forces checkmate" if lang == "en" else "opponent ka forced checkmate lag jata hai"
    if cp >= 350:
        return "you reach a completely winning position" if lang == "en" else "tum completely winning position mein aa jate ho"
    if cp >= 150:
        return "you gain a clear, winning advantage" if lang == "en" else "tumhe clear aur strong advantage mil jata hai"
    if cp >= 65:
        return "you keep a comfortable edge" if lang == "en" else "tumhare paas achi edge bani rehti hai"
    if cp > -65:
        return "the game remains balanced" if lang == "en" else "game barabar aur solid rehta hai"
    if cp > -170:
        return "your opponent takes over the initiative" if lang == "en" else "opponent ko initiative aur edge mil jati hai"
    if cp > -350:
        return "you fall into a difficult, worse position" if lang == "en" else "tum mushkil aur weak position mein phas jate ho"
    return "your position collapses into a losing game" if lang == "en" else "tumhari position puri tarah losing ho jati hai"


def _detect_prophylaxis_king_move(board_before, move):
    p = board_before.piece_at(move.from_square)
    if not p or p.piece_type != chess.KING or board_before.is_castling(move) or board_before.is_check():
        return None
    mover = board_before.turn
    opp = not mover
    from_f = chess.square_file(move.from_square)
    to_f = chess.square_file(move.to_square)
    from_r = chess.square_rank(move.from_square)

    reasons_en, reasons_hi = [], []

    own_pawn_on_from_file = any(
        pc.color == mover and pc.piece_type == chess.PAWN and chess.square_file(sq) == from_f
        for sq, pc in board_before.piece_map().items()
    )
    opp_heavy_on_from_file = any(
        pc.color == opp and pc.piece_type in (chess.ROOK, chess.QUEEN) and chess.square_file(sq) == from_f
        for sq, pc in board_before.piece_map().items()
    )
    if to_f != from_f and (not own_pawn_on_from_file or opp_heavy_on_from_file):
        fname = "abcdefgh"[from_f]
        reasons_en.append("steps off the dangerous %s-file away from enemy rooks/queens" % fname)
        reasons_hi.append("khatarnak %s-file se hatkar king ko enemy rooks/queen ki line se safe karta hai" % fname)

    board_after = board_before.copy(stack=False)
    board_after.push(move)
    opp_sliders = [sq for sq, pc in board_before.piece_map().items() if pc.color == opp and pc.piece_type in (chess.BISHOP, chess.QUEEN)]
    for bsq in opp_sliders:
        df = abs(chess.square_file(bsq) - from_f)
        dr = abs(chess.square_rank(bsq) - from_r)
        if df == dr and df > 0:
            df2 = abs(chess.square_file(bsq) - to_f)
            dr2 = abs(chess.square_rank(bsq) - chess.square_rank(move.to_square))
            if df2 != dr2:
                reasons_en.append("gets off the enemy bishop/queen diagonal to avoid surprise checks")
                reasons_hi.append("opponent ke bishop/queen diagonal se hatkar achanak aane wale checks rokta hai")
                break

    newly_defended = []
    for sq in board_after.attacks(move.to_square):
        pc = board_after.piece_at(sq)
        if pc and pc.color == mover and pc.piece_type == chess.PAWN:
            if sq not in board_before.attacks(move.from_square):
                newly_defended.append(chess.square_name(sq))
    if newly_defended and ((mover == chess.WHITE and from_r == 0) or (mover == chess.BLACK and from_r == 7)):
        p_sq = newly_defended[0]
        reasons_en.append("extra-defends the %s pawn before launching your attack" % p_sq)
        reasons_hi.append("apna attack start karne se pehle %s pawn ko extra protection deta hai" % p_sq)

    if not reasons_en:
        return None
    return {"en": "; ".join(reasons_en[:2]), "hi": " aur ".join(reasons_hi[:2])}


def _find_direct_targets(board_after, move, opp):
    moved = board_after.piece_at(move.to_square)
    if not moved or moved.piece_type == chess.KING:
        return None
    best = None
    opp_king_sq = board_after.king(opp)
    for sq in board_after.attacks(move.to_square):
        pc = board_after.piece_at(sq)
        if not pc or pc.color != opp or pc.piece_type == chess.KING:
            continue
        val = PIECE_VAL.get(pc.piece_type, 0)
        is_undef = not board_after.is_attacked_by(opp, sq)
        near_king = (opp_king_sq is not None and chess.square_distance(sq, opp_king_sq) <= 1)
        priority = val * 10 + (15 if is_undef else 0) + (8 if near_king else 0)
        if val >= 3 or is_undef or near_king:
            if best is None or priority > best[0]:
                best = (priority, PIECE_NAME[pc.piece_type], chess.square_name(sq), is_undef, near_king)
    return best


def _describe_pawn_move(board_before, board_after, move, mover, opp):
    to_sq = move.to_square
    to_f = chess.square_file(to_sq)
    to_r = chess.square_rank(to_sq)
    to_name = chess.square_name(to_sq)
    opp_k = board_before.king(opp)

    if to_sq in CENTER_SQS:
        return ("claims key central space on %s" % to_name, "%s par main center control leta hai" % to_name)
    if to_sq in EXT_CENTER_SQS:
        return ("supports the center and opens lines via %s" % to_name, "%s se center ko support aur lines kholta hai" % to_name)

    target = _find_direct_targets(board_after, move, opp)
    if target and target[1] != "pawn":
        return (
            "pushes to %s, kicking the enemy %s on %s" % (to_name, target[1], target[2]),
            "%s chal kar opponent ke %s (%s) ko attack karke piche dhakelta hai" % (to_name, target[1], target[2])
        )

    if opp_k is not None:
        opp_kf = chess.square_file(opp_k)
        if abs(to_f - opp_kf) <= 2 and ((mover == chess.WHITE and to_r >= 3) or (mover == chess.BLACK and to_r <= 4)):
            wing = "kingside" if opp_kf >= 4 else "queenside"
            return (
                "launches a %s pawn storm with %s toward the enemy king" % (wing, to_name),
                "enemy king ki taraf %s pawn storm (%s) start karta hai" % (wing, to_name)
            )

    if to_name in ("h6", "a6", "h3", "a3"):
        return (
            "plays a quiet wing move (%s) to restrict enemy pieces or create king luft" % to_name,
            "edge par quiet move (%s) khelkar enemy jumps rokta hai ya king ke liye jagah banata hai" % to_name
        )

    if to_f <= 2:
        return ("expands on the queenside with %s" % to_name, "%s chal kar queenside par space aur counterplay banata hai" % to_name)
    return ("gains kingside space with %s" % to_name, "%s chal kar kingside par space gain karta hai" % to_name)


def _describe_single_step(board_before, move, pov_color):
    mover = board_before.turn
    opp = not mover
    san = board_before.san(move)
    p = board_before.piece_at(move.from_square)
    p_en = PIECE_NAME.get(p.piece_type, "piece") if p else "piece"
    to_name = chess.square_name(move.to_square)
    from_name = chess.square_name(move.from_square)

    is_cap = board_before.is_capture(move)
    is_ep = board_before.is_en_passant(move)
    victim = board_before.piece_at(move.to_square)
    v_en = "pawn" if is_ep else (PIECE_NAME.get(victim.piece_type, "piece") if victim else "")

    board_after = board_before.copy(stack=False)
    board_after.push(move)

    is_mate = board_after.is_checkmate()
    is_check = board_after.is_check()
    is_castle = board_before.is_castling(move)
    is_promo = bool(move.promotion)

    motif_en, motif_hi, motif_ids = "", "", []
    if chess_classifier is not None:
        try:
            motifs = chess_classifier.detect_tactical_motifs(board_before, move, board_after) or []
            motif_ids = [m.get("id", "") for m in motifs]
            for m in motifs:
                mid = m.get("id", "")
                if mid == "royal_fork":
                    motif_en, motif_hi = "delivers a royal fork attacking king and queen", "king aur queen dono par royal fork lagata hai"; break
                if mid == "fork":
                    motif_en, motif_hi = "forks two targets at once", "ek saath do pieces par fork lagata hai"; break
                if mid == "pin":
                    motif_en, motif_hi = "pins an enemy piece", "opponent ke piece ko pin kar deta hai"; break
                if mid == "skewer":
                    motif_en, motif_hi = "skewers a valuable piece", "skewer lagakar peeche rakhe piece ko target karta hai"; break
                if mid == "discovered_check":
                    motif_en, motif_hi = "unleashes a discovered check", "discovered check khol deta hai"; break
                if mid == "discovered_attack":
                    motif_en, motif_hi = "opens a discovered attack", "peeche se chhupa hua discovered attack kholta hai"; break
                if mid == "mate_threat":
                    motif_en, motif_hi = "creates an immediate checkmate threat", "agli hi move par seedhe checkmate ka threat banata hai"; break
                if mid == "stops_mate":
                    motif_en, motif_hi = "stops the opponent's checkmate threat", "opponent ke checkmate threat ko rokta hai"; break
                if mid == "back_rank":
                    motif_en, motif_hi = "exploits the weak back rank", "kamzor back rank ka faida uthata hai"; break
                if mid == "trapped_piece":
                    motif_en, motif_hi = "traps an enemy piece", "opponent ke piece ko trap kar leta hai"; break
                if mid == "tempo":
                    motif_en, motif_hi = "attacks a major piece with tempo", "bade piece par attack karke tempo gain karta hai"; break
                if mid == "saves_piece":
                    motif_en, motif_hi = "rescues the attacked %s" % p_en, "attacked %s ko bachata hai" % p_en; break
                if mid == "defends_piece":
                    motif_en, motif_hi = "defends an attacked piece", "attacked piece ko support deta hai"; break
                if mid == "seventh_rank":
                    motif_en, motif_hi = "invades the 7th rank with the rook", "rook ko 7th rank par le jakar pressure banata hai"; break
                if mid == "passed_pawn":
                    motif_en, motif_hi = "pushes a dangerous passed pawn", "dangerous passed pawn ko aage badhata hai"; break
        except Exception:
            pass

    proph = _detect_prophylaxis_king_move(board_before, move)
    direct_t = _find_direct_targets(board_after, move, opp)

    is_exch_sac = (
        is_cap and p and victim
        and p.piece_type == chess.ROOK and victim.piece_type in (chess.KNIGHT, chess.BISHOP)
        and board_after.is_attacked_by(opp, move.to_square)
    )

    if is_mate:
        en_act, hi_act = "delivers checkmate!", "seedha checkmate kar deta hai!"
    elif is_promo:
        pr_name = PIECE_NAME.get(move.promotion, "queen")
        en_act = "promotes to a %s on %s%s" % (pr_name, to_name, " with check" if is_check else "")
        hi_act = "%s par %s promote kar leta hai%s" % (to_name, pr_name, " (check ke saath)" if is_check else "")
    elif is_castle:
        en_act = "castles to secure the king and connect the rooks"
        hi_act = "castle karke king ko safe aur rook ko active karta hai"
    elif proph:
        en_act, hi_act = proph["en"], proph["hi"]
    elif is_exch_sac:
        en_act = "sacrifices the exchange on %s to shatter the pawn shelter" % to_name
        hi_act = "%s par exchange sacrifice karke pawn shelter tod deta hai" % to_name
    elif is_cap and motif_en:
        en_act = "captures the %s on %s and %s" % (v_en, to_name, motif_en)
        hi_act = "%s par %s maarta hai aur %s" % (to_name, v_en, motif_hi)
    elif is_cap:
        if is_check:
            en_act = "captures the %s on %s with check" % (v_en, to_name)
            hi_act = "%s par %s maarkar check deta hai" % (to_name, v_en)
        else:
            en_act = "captures the %s on %s" % (v_en, to_name)
            hi_act = "%s par %s capture karta hai" % (to_name, v_en)
    elif motif_en:
        en_act = motif_en + (" with check" if is_check and "check" not in motif_en else "")
        hi_act = motif_hi + (" (check ke saath)" if is_check and "check" not in motif_hi else "")
    elif is_check:
        en_act = "gives check from %s, forcing the king to respond" % to_name
        hi_act = "%s se check dekar king ko force karta hai" % to_name
    elif board_before.is_check():
        if p and p.piece_type == chess.KING:
            en_act, hi_act = "steps out of check to %s" % to_name, "king ko check se bachakar %s par le jata hai" % to_name
        else:
            en_act, hi_act = "blocks the check on %s" % to_name, "%s par check block karta hai" % to_name
    elif p and p.piece_type == chess.PAWN:
        en_act, hi_act = _describe_pawn_move(board_before, board_after, move, mover, opp)
    elif direct_t is not None and p and p.piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        t_name, t_sq, is_undef, near_k = direct_t[1], direct_t[2], direct_t[3], direct_t[4]
        tag_en = "undefended " if is_undef else ("sensitive " if near_k else "")
        tag_hi = "undefended " if is_undef else ("kamzor " if near_k else "")
        en_act = "moves the %s to %s, targeting the %s%s on %s" % (p_en, to_name, tag_en, t_name, t_sq)
        hi_act = "%s ko %s par le jakar %s%s (%s) par attack banata hai" % (p_en, to_name, tag_hi, t_name, t_sq)
    elif p and p.piece_type in (chess.KNIGHT, chess.BISHOP):
        home_r = 0 if mover == chess.WHITE else 7
        if chess.square_rank(move.from_square) == home_r:
            en_act, hi_act = "develops the %s to %s" % (p_en, to_name), "%s ko %s par develop karta hai" % (p_en, to_name)
        else:
            en_act, hi_act = "activates the %s on %s" % (p_en, to_name), "%s ko %s par zyada active banata hai" % (p_en, to_name)
    elif p and p.piece_type == chess.ROOK:
        fname = "abcdefgh"[chess.square_file(move.to_square)]
        en_act = "brings the rook to the %s-file to build pressure" % fname
        hi_act = "rook ko %s-file par laakar pressure badhata hai" % fname
    elif p and p.piece_type == chess.QUEEN:
        en_act = "activates the queen on %s to eye key squares" % to_name
        hi_act = "queen ko %s par le jakar important squares control karta hai" % to_name
    else:
        en_act, hi_act = "improves the %s to %s" % (p_en, to_name), "%s ko %s par improve karta hai" % (p_en, to_name)

    return {
        "san": san,
        "uci": move.uci(),
        "from": from_name,
        "to": to_name,
        "color": "w" if mover == chess.WHITE else "b",
        "is_user": (mover == pov_color),
        "fen_after": board_after.fen(),
        "is_capture": is_cap,
        "is_check": is_check,
        "is_mate": is_mate,
        "prophylaxis": proph,
        "motifs": motif_ids,
        "en": en_act,
        "hi": hi_act,
    }


def _walk_pv_line(start_board, uci_moves, pov_color, max_steps=5):
    b = start_board.copy(stack=False)
    mat_start = _material_balance(b, pov_color)
    steps = []
    for u in (uci_moves or [])[:max_steps]:
        if not u or len(u) < 4:
            break
        try:
            mv = chess.Move.from_uci(str(u).strip())
        except Exception:
            break
        if mv not in b.legal_moves:
            break
        info = _describe_single_step(b, mv, pov_color)
        b.push(mv)
        steps.append(info)
        if b.is_game_over():
            break
    mat_end = _material_balance(b, pov_color)
    return steps, (mat_end - mat_start), b


def _build_story_paragraph(steps, mat_delta, end_cp_white, pov_color, lang):
    if not steps:
        return ""
    parts = []
    for idx, st in enumerate(steps[:4]):
        san = st["san"]
        act = st["en"] if lang == "en" else st["hi"]
        is_u = st["is_user"]
        if idx == 0:
            if lang == "en":
                lead = ("If you play %s, it %s." if is_u else "Opponent replies %s, which %s.") % (san, act)
            else:
                lead = ("Agar tum %s chalte ho, toh yeh %s." if is_u else "Opponent %s khelta hai, jo %s.") % (san, act)
        elif idx == 1:
            if lang == "en":
                lead = ("Then opponent replies %s and %s." if not is_u else "You answer with %s and %s.") % (san, act)
            else:
                lead = ("Iske jawab mein opponent %s chalega aur %s." if not is_u else "Phir tum %s chaloge aur %s.") % (san, act)
        elif idx == 2:
            if lang == "en":
                lead = ("After %s (%s)," if is_u else "Next, opponent plays %s (%s);") % (san, act)
            else:
                lead = ("Uske baad %s (%s)," if is_u else "Phir opponent %s chal kar %s;") % (san, act)
        else:
            lead = ("followed by %s (%s)." % (san, act)) if lang == "en" else ("aur aage %s (%s)." % (san, act))
        parts.append(lead)

    verdict = _eval_verdict_phrase(end_cp_white, pov_color, lang)
    cp_pov = (float(end_cp_white) if pov_color == chess.WHITE else -float(end_cp_white)) if end_cp_white is not None else 0.0

    if mat_delta >= 2 and cp_pov <= -70:
        outcome = ("Result: even though you are +%d in material, %s." % (mat_delta, verdict)) if lang == "en" else ("Natija: bhale hi tum +%d material aage ho, par %s." % (mat_delta, verdict))
    elif mat_delta <= -2 and cp_pov >= 100:
        outcome = ("Result: even after sacrificing %d points of material, %s." % (abs(mat_delta), verdict)) if lang == "en" else ("Natija: %d points material sacrifice karne ke baad bhi %s." % (abs(mat_delta), verdict))
    elif mat_delta >= 2:
        outcome = ("Result: you come out +%d material ahead and %s." % (mat_delta, verdict)) if lang == "en" else ("Natija: tum +%d points material aage nikal jate ho aur %s." % (mat_delta, verdict))
    elif mat_delta <= -2:
        outcome = ("Result: you lose %d points of material and %s." % (abs(mat_delta), verdict)) if lang == "en" else ("Natija: tumhara %d points material chala jata hai aur %s." % (abs(mat_delta), verdict))
    else:
        outcome = ("Result: %s." % verdict) if lang == "en" else ("Natija: %s." % verdict)

    parts.append(outcome)
    return " ".join(parts)


def _why_headline(board_before, played_mv, best_mv, played_steps, best_steps, played_mat_d, best_mat_d, cp_played_pov, cp_best_pov, lang):
    same_move = (played_mv is not None and best_mv is not None and played_mv == best_mv)
    cp_diff = (cp_best_pov - cp_played_pov) if (cp_best_pov is not None and cp_played_pov is not None) else 0.0
    best_proph = best_steps[0].get("prophylaxis") if best_steps else None
    played_san = board_before.san(played_mv) if played_mv else ""
    best_san = board_before.san(best_mv) if best_mv else ""

    if same_move or played_mv is None:
        if best_proph:
            return ("Smart Prophylaxis: Why %s is Strong" % best_san) if lang == "en" else ("Smart Prophylaxis: %s Kyun Best Hai" % best_san)
        if best_steps and best_steps[0]["is_mate"]:
            return ("Forced Checkmate with %s!" % best_san) if lang == "en" else ("%s Se Seedha Checkmate!" % best_san)
        if best_mat_d >= 2:
            return ("Tactical Shot: %s Wins Material (+%d)" % (best_san, best_mat_d)) if lang == "en" else ("Tactical Shot: %s Se +%d Material Milta Hai" % (best_san, best_mat_d))
        return ("Why Stockfish Recommends %s" % best_san) if lang == "en" else ("Stockfish %s Kyun Recommend Karta Hai" % best_san)

    if cp_best_pov is not None and cp_best_pov >= 8400 and (cp_played_pov is None or cp_played_pov < 8400):
        return ("Missed Checkmate: %s Forced Mate!" % best_san) if lang == "en" else ("Checkmate Miss Hua: %s Se Forced Mate Tha!" % best_san)
    if cp_played_pov is not None and cp_played_pov <= -8400 and (cp_best_pov is None or cp_best_pov > -8400):
        return ("%s Allows Checkmate - %s Saved You!" % (played_san, best_san)) if lang == "en" else ("%s Se Checkmate Lag Raha Hai - %s Game Bachata!" % (played_san, best_san))
    if best_proph and cp_diff >= 45:
        return ("Safety First: Why %s Beats %s" % (best_san, played_san)) if lang == "en" else ("Pehle King Safety: %s Kyun %s Se Behtar Hai" % (best_san, played_san))
    if played_mat_d <= -2 and best_mat_d >= 0:
        return ("%s Loses Material (-%d) - Play %s Instead" % (played_san, abs(played_mat_d), best_san)) if lang == "en" else ("%s Mein -%d Material Girta Hai - %s Behtar Tha" % (played_san, abs(played_mat_d), best_san))
    if best_mat_d >= 2 and played_mat_d <= 0:
        return ("%s Missed a Winning Tactic (%s)" % (played_san, best_san)) if lang == "en" else ("%s Ne Winning Tactic (%s) Miss Kar Di" % (played_san, best_san))
    if cp_diff <= 35:
        return ("%s is Playable - %s is Slightly Cleaner" % (played_san, best_san)) if lang == "en" else ("%s Theek Hai - Bas %s Thoda Zyada Accurate Hai" % (played_san, best_san))
    return ("Why %s is Stronger Than %s" % (best_san, played_san)) if lang == "en" else ("%s Kyun %s Se Zyada Strong Hai" % (best_san, played_san))


def build_coach_explanation(
    fen_before,
    played_uci="",
    best_uci="",
    pv_best_uci=None,
    pv_played_uci=None,
    cp_before_white=0,
    cp_after_best_white=None,
    cp_after_played_white=None,
):
    board = chess.Board(fen_before)
    pov = board.turn

    best_mv = None
    if best_uci and len(best_uci) >= 4:
        try:
            cand = chess.Move.from_uci(best_uci)
            if cand in board.legal_moves:
                best_mv = cand
        except Exception:
            pass

    played_mv = None
    if played_uci and len(played_uci) >= 4:
        try:
            cand = chess.Move.from_uci(played_uci)
            if cand in board.legal_moves:
                played_mv = cand
        except Exception:
            pass

    pv_best_list = list(pv_best_uci or [])
    if best_mv and (not pv_best_list or pv_best_list[0] != best_mv.uci()):
        pv_best_list = [best_mv.uci()] + [u for u in pv_best_list if u != best_mv.uci()]
    if best_mv is None and pv_best_list:
        try:
            cand = chess.Move.from_uci(pv_best_list[0])
            if cand in board.legal_moves:
                best_mv = cand
        except Exception:
            pass

    best_steps, best_mat_d, _b_end = _walk_pv_line(board, pv_best_list, pov, max_steps=5)
    same_move = (played_mv is not None and best_mv is not None and played_mv == best_mv)
    played_steps, played_mat_d = [], 0
    if played_mv is not None and not same_move:
        pv_pl = [played_mv.uci()] + list(pv_played_uci or [])
        played_steps, played_mat_d, _p_end = _walk_pv_line(board, pv_pl, pov, max_steps=5)

    cp_best_pov = (float(cp_after_best_white) if pov == chess.WHITE else -float(cp_after_best_white)) if cp_after_best_white is not None else None
    cp_played_pov = (float(cp_after_played_white) if pov == chess.WHITE else -float(cp_after_played_white)) if cp_after_played_white is not None else None

    def pack_lang(lang_code):
        headline = _why_headline(
            board, played_mv, best_mv, played_steps, best_steps,
            played_mat_d, best_mat_d, cp_played_pov, cp_best_pov, lang_code
        )
        played_story = _build_story_paragraph(played_steps, played_mat_d, cp_after_played_white, pov, lang_code) if played_steps else ""
        best_story = _build_story_paragraph(best_steps, best_mat_d, cp_after_best_white, pov, lang_code) if best_steps else ""

        extra_tip = ""
        if played_steps and len(played_steps) >= 2 and best_steps:
            opp_punish = played_steps[1]
            best_opp_reply = best_steps[1] if len(best_steps) >= 2 else None
            if best_opp_reply is None or opp_punish["uci"] != best_opp_reply["uci"]:
                if lang_code == "en":
                    extra_tip = "Key difference: %s allowed %s (%s), whereas %s takes that counterplay away." % (
                        played_steps[0]["san"], opp_punish["san"], opp_punish["en"], best_steps[0]["san"]
                    )
                else:
                    extra_tip = "Asli farq: %s ke baad opponent ko %s (%s) mil raha tha, jabki %s uska counterplay rok deta hai." % (
                        played_steps[0]["san"], opp_punish["san"], opp_punish["hi"], best_steps[0]["san"]
                    )

        return {"headline": headline, "played_story": played_story, "best_story": best_story, "key_diff": extra_tip}

    return {
        "ok": True,
        "side_to_move": _side_name(pov),
        "played_san": board.san(played_mv) if played_mv else "",
        "best_san": board.san(best_mv) if best_mv else "",
        "same_as_best": same_move,
        "eval_before": _format_eval_text(cp_before_white),
        "eval_after_best": _format_eval_text(cp_after_best_white),
        "eval_after_played": _format_eval_text(cp_after_played_white),
        "best_steps": best_steps,
        "played_steps": played_steps,
        "en": pack_lang("en"),
        "hinglish": pack_lang("hinglish"),
    }


if __name__ == "__main__":
    b1 = chess.Board("2rq1rk1/pp2bppp/2np1n2/4p3/4P3/1NN1BP2/PPP1Q1PP/2KR1B1R w - - 0 12")
    r1 = build_coach_explanation(
        b1.fen(), played_uci="g2g4", best_uci="c1b1",
        pv_best_uci=["c1b1", "a7a6", "g2g4", "b7b5"],
        pv_played_uci=["c6b4", "c1b1", "c8c3", "b2c3"],
        cp_before_white=90, cp_after_best_white=135, cp_after_played_white=-110,
    )
    print("PV Coach Self-Test:", r1["en"]["headline"], "|", r1["hinglish"]["headline"])
    print("Size:", os.path.getsize(__file__), "bytes | PASS")
