# -*- coding: utf-8 -*-
"""
Johnny Chess — Human GM Strategy Lens Analyzer (coach_nlg/strategy_lens.py)
===========================================================================
Pure-Python, zero-LLM strategic brain grounded strictly in python-chess board
geometry and universal chess principles (Pawn Structure, Piece Craft, Attacking
Geometry, Defending & Converting, Endgame Technique, and Negative Side-Effects).
"""

import chess

PVAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
PNAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}
CENTER = {chess.D4, chess.E4, chess.D5, chess.E5}


def _sq(s): return chess.square_name(s)
def _side(c): return "White" if c == chess.WHITE else "Black"
def _is_light(sq): return ((chess.square_file(sq) + chess.square_rank(sq)) % 2) == 1
def _pushed(board, move):
    b = board.copy(stack=False)
    b.push(move)
    return b


def _non_pawn_material(board, color=None):
    return sum(PVAL[pc.piece_type] for pc in board.piece_map().values()
               if pc.piece_type not in (chess.PAWN, chess.KING) and (color is None or pc.color == color))


def _material_diff(board, color):
    me = sum(PVAL[pc.piece_type] for pc in board.piece_map().values() if pc.color == color)
    opp = sum(PVAL[pc.piece_type] for pc in board.piece_map().values() if pc.color != color)
    return me - opp


def _king_wing(board, color):
    k = board.king(color)
    if k is None: return "unknown"
    f, r = chess.square_file(k), chess.square_rank(k)
    home = 0 if color == chess.WHITE else 7
    if r == home and f >= 5: return "kingside"
    if r == home and f <= 2: return "queenside"
    if r == home and f in (3, 4): return "center"
    return "active"


def _pawn_structure_stats(board, color):
    opp = not color
    pawns = list(board.pieces(chess.PAWN, color))
    opp_pawns = list(board.pieces(chess.PAWN, opp))
    files_map = {}
    for s in pawns:
        files_map.setdefault(chess.square_file(s), []).append(s)

    islands, in_isl = 0, False
    for f in range(8):
        if f in files_map:
            if not in_isl:
                islands += 1
                in_isl = True
        else:
            in_isl = False

    doubled, isolated, passed, backward = [], [], [], []
    light_p, dark_p = 0, 0
    for s in pawns:
        if _is_light(s): light_p += 1
        else: dark_p += 1
        f, r = chess.square_file(s), chess.square_rank(s)
        if len(files_map.get(f, [])) > 1: doubled.append(s)
        has_l, has_r = (f - 1) in files_map, (f + 1) in files_map
        if not has_l and not has_r: isolated.append(s)

        is_pass = True
        for osq in opp_pawns:
            if abs(chess.square_file(osq) - f) <= 1:
                if (color == chess.WHITE and chess.square_rank(osq) > r) or (color == chess.BLACK and chess.square_rank(osq) < r):
                    is_pass = False
                    break
        if is_pass: passed.append(s)

        if has_l or has_r:
            nbrs = files_map.get(f - 1, []) + files_map.get(f + 1, [])
            if all((chess.square_rank(n) > r) if color == chess.WHITE else (chess.square_rank(n) < r) for n in nbrs):
                fr = r + (1 if color == chess.WHITE else -1)
                if 0 <= fr <= 7 and any(board.piece_type_at(a) == chess.PAWN for a in board.attackers(opp, chess.square(f, fr))):
                    backward.append(s)

    return {"islands": islands, "doubled": doubled, "isolated": isolated, "passed": passed,
            "backward": backward, "light_pawns": light_p, "dark_pawns": dark_p, "total": len(pawns)}


def _king_ring_balance(board, def_color):
    atk_color = not def_color
    k = board.king(def_color)
    if k is None: return 0, 0
    kf, kr = chess.square_file(k), chess.square_rank(k)
    ring = [chess.square(kf + df, kr + dr) for df in (-1, 0, 1) for dr in (-1, 0, 1)
            if 0 <= kf + df <= 7 and 0 <= kr + dr <= 7]
    atks, defs = set(), set()
    for sq in ring:
        for a in board.attackers(atk_color, sq):
            pc = board.piece_at(a)
            if pc and pc.piece_type not in (chess.PAWN, chess.KING): atks.add(a)
        for d in board.attackers(def_color, sq):
            pc = board.piece_at(d)
            if pc and pc.piece_type not in (chess.PAWN, chess.KING): defs.add(d)
    return len(atks), len(defs)


def _is_true_outpost(board, sq, color):
    opp = not color
    r, f = chess.square_rank(sq), chess.square_file(sq)
    rel_r = r if color == chess.WHITE else (7 - r)
    if rel_r < 4 or rel_r > 6: return False
    if not any(board.piece_type_at(a) == chess.PAWN for a in board.attackers(color, sq)): return False
    for osq in board.pieces(chess.PAWN, opp):
        if abs(chess.square_file(osq) - f) == 1:
            if (color == chess.WHITE and chess.square_rank(osq) > r) or (color == chess.BLACK and chess.square_rank(osq) < r):
                return False
    return True


def _detect_king_hook(board, def_color):
    wing = _king_wing(board, def_color)
    if wing not in ("kingside", "queenside"): return None
    files = (5, 6, 7) if wing == "kingside" else (0, 1, 2)
    hr = 5 if def_color == chess.BLACK else 2
    for s in board.pieces(chess.PAWN, def_color):
        if chess.square_file(s) in files and chess.square_rank(s) == hr:
            return s
    return None


def _detect_pv_tempo_or_target(board_after, played_move, mover, opp_reply_move=None):
    opp = not mover
    if opp_reply_move is not None and opp_reply_move in board_after.legal_moves:
        opc = board_after.piece_at(opp_reply_move.from_square)
        if opc and opc.piece_type == chess.PAWN and not board_after.is_capture(opp_reply_move):
            b2 = _pushed(board_after, opp_reply_move)
            for sq in b2.attacks(opp_reply_move.to_square):
                pc = b2.piece_at(sq)
                if pc and pc.color == mover and pc.piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
                    return (board_after.san(opp_reply_move), _sq(opp_reply_move.to_square), PNAME[pc.piece_type], _sq(sq), sq == played_move.to_square)

    moved = board_after.piece_at(played_move.to_square)
    if not moved or moved.piece_type not in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN): return None
    opp_wing = _king_wing(board_after, opp)
    shield_files = (5, 6, 7) if opp_wing == "kingside" else ((0, 1, 2) if opp_wing == "queenside" else ())
    for omv in board_after.legal_moves:
        opc = board_after.piece_at(omv.from_square)
        if not opc or opc.piece_type != chess.PAWN: continue
        if chess.square_file(omv.from_square) in shield_files and chess.square_file(omv.from_square) in (5, 6): continue
        b2 = _pushed(board_after, omv)
        if played_move.to_square in b2.attacks(omv.to_square):
            if b2.is_attacked_by(opp, omv.to_square) or not b2.is_attacked_by(mover, omv.to_square):
                return (board_after.san(omv), _sq(omv.to_square), PNAME[moved.piece_type], _sq(played_move.to_square), True)
    return None


def _detect_blocked_defender_continuity(board_before, board_after, move, mover):
    opp = not mover
    for sq, pc in board_after.piece_map().items():
        if pc.color != mover or pc.piece_type in (chess.PAWN, chess.KING) or sq == move.to_square: continue
        if board_after.is_attacked_by(opp, sq) and board_before.is_attacked_by(mover, sq) and not board_after.is_attacked_by(mover, sq):
            return (PNAME[pc.piece_type], _sq(sq))
    return None


def _detect_impulse_pawn_hole(board_before, board_after, move, mover):
    p = board_before.piece_at(move.from_square)
    if not p or p.piece_type != chess.PAWN: return None
    opp = not mover
    for sq in (set(board_before.attacks(move.from_square)) - set(board_after.attacks(move.to_square))):
        if any(board_after.piece_type_at(a) == chess.PAWN for a in board_after.attackers(mover, sq)): continue
        for omv in board_after.legal_moves:
            if omv.to_square == sq and board_after.piece_type_at(omv.from_square) == chess.KNIGHT:
                rel_opp = chess.square_rank(sq) if opp == chess.WHITE else (7 - chess.square_rank(sq))
                if rel_opp >= 4:
                    return (_sq(sq), board_after.san(omv))
    return None


def _rule_of_square_unstoppable(board, pawn_sq, mover):
    if _non_pawn_material(board) > 0: return False
    opp_k = board.king(not mover)
    if opp_k is None: return False
    r, f = chess.square_rank(pawn_sq), chess.square_file(pawn_sq)
    promo_sq = chess.square(f, 7 if mover == chess.WHITE else 0)
    steps = (7 - r) if mover == chess.WHITE else r
    if (mover == chess.WHITE and r == 1) or (mover == chess.BLACK and r == 6): steps -= 1
    return chess.square_distance(opp_k, promo_sq) > steps


def _rook_behind_passed_pawn(board_after, move, mover):
    p = board_after.piece_at(move.to_square)
    if not p or p.piece_type != chess.ROOK: return None
    f, r = chess.square_file(move.to_square), chess.square_rank(move.to_square)
    for sq in _pawn_structure_stats(board_after, mover)["passed"]:
        if chess.square_file(sq) == f:
            pr = chess.square_rank(sq)
            if (mover == chess.WHITE and r < pr) or (mover == chess.BLACK and r > pr):
                return _sq(sq)
    return None


def _rook_cuts_off_king(board_after, move, mover):
    p = board_after.piece_at(move.to_square)
    if not p or p.piece_type != chess.ROOK or _non_pawn_material(board_after) > 12: return None
    ok = board_after.king(not mover)
    if ok is None: return None
    rf, rr = chess.square_file(move.to_square), chess.square_rank(move.to_square)
    kf, kr = chess.square_file(ok), chess.square_rank(ok)
    if abs(rf - kf) == 1: return ("file", "abcdefgh"[rf])
    if abs(rr - kr) == 1: return ("rank", str(rr + 1))
    return None


def _battery_created(board_before, board_after, move, mover):
    p = board_after.piece_at(move.to_square)
    if not p or p.piece_type not in (chess.QUEEN, chess.ROOK, chess.BISHOP): return None
    to_f, to_r = chess.square_file(move.to_square), chess.square_rank(move.to_square)
    if p.piece_type == chess.ROOK:
        for osq in board_after.pieces(chess.ROOK, mover):
            if osq != move.to_square and chess.square_file(osq) == to_f and chess.square_file(move.from_square) != to_f:
                return ("doubled_rooks", "abcdefgh"[to_f])
    if p.piece_type in (chess.QUEEN, chess.BISHOP):
        pt2 = chess.BISHOP if p.piece_type == chess.QUEEN else chess.QUEEN
        for psq in board_after.pieces(pt2, mover):
            if abs(chess.square_file(psq) - to_f) == abs(chess.square_rank(psq) - to_r):
                if abs(chess.square_file(psq) - chess.square_file(move.from_square)) != abs(chess.square_rank(psq) - chess.square_rank(move.from_square)):
                    return ("qb_battery", _sq(psq))
    return None


def compute_step_threat_arrows(board_after, move):
    arrows = []
    opp = board_after.turn
    moved = board_after.piece_at(move.to_square)
    if not moved or moved.piece_type == chess.KING: return arrows
    my_v = PVAL[moved.piece_type]
    cands = []
    for sq in board_after.attacks(move.to_square):
        pc = board_after.piece_at(sq)
        if not pc or pc.color != opp: continue
        if pc.piece_type == chess.KING:
            cands.append((100, sq, "rgba(230, 57, 70, 0.85)"))
        else:
            tv = PVAL[pc.piece_type]
            undef = not board_after.is_attacked_by(opp, sq)
            if tv > my_v or (tv >= 3 and undef) or tv >= 5:
                cands.append((tv * 10 + (12 if undef else 0), sq, "rgba(230, 57, 70, 0.72)"))
    cands.sort(key=lambda x: -x[0])
    for _p, sq, col in cands[:2]:
        arrows.append({"from": _sq(move.to_square), "to": _sq(sq), "color": col})
    return arrows


def evaluate_human_strategy(board_before, played_move, best_move, cp_best_pov=0, cp_played_pov=0, opp_reply_move=None):
    me, opp = board_before.turn, not board_before.turn
    opp_s = _side(opp)
    npm_total = _non_pawn_material(board_before)
    mat_diff = _material_diff(board_before, me)
    same = (played_move == best_move)

    phase = "endgame" if npm_total <= 14 else ("opening" if board_before.fullmove_number <= 10 else "middlegame")
    my_wing, opp_wing = _king_wing(board_before, me), _king_wing(board_before, opp)
    if phase == "endgame": castle_sit = "endgame"
    elif my_wing in ("kingside", "queenside") and opp_wing in ("kingside", "queenside"): castle_sit = "opposite" if my_wing != opp_wing else "same"
    elif my_wing in ("kingside", "queenside") and opp_wing == "center": castle_sit = "opp_uncastled"
    elif my_wing == "center" and opp_wing in ("kingside", "queenside"): castle_sit = "me_uncastled"
    else: castle_sit = "none"

    after_best, after_played = _pushed(board_before, best_move), _pushed(board_before, played_move)
    san_p, san_b = board_before.san(played_move), board_before.san(best_move)

    ps_me_b, ps_opp_b = _pawn_structure_stats(board_before, me), _pawn_structure_stats(board_before, opp)
    ps_me_ap, ps_me_ab = _pawn_structure_stats(after_played, me), _pawn_structure_stats(after_best, me)
    ps_opp_ab = _pawn_structure_stats(after_best, opp)

    played_flaws, best_plans, principle = [], [], "piece_craft"

    if not same:
        blocked = _detect_blocked_defender_continuity(board_before, after_played, played_move, me)
        if blocked:
            principle = "continuity_blunder"
            played_flaws.append((
                "Blocks your own defender: Playing %s cuts off your own piece's defense, leaving your %s on %s undefended." % (san_p, blocked[0], blocked[1]),
                "Apne hi defender ka raasta band kar diya: %s chalne se tumhare piece ka support kat gaya aur %s par rakha %s bina defense ke reh gaya." % (san_p, blocked[1], blocked[0]),
            ))

        tempo_hit = _detect_pv_tempo_or_target(after_played, played_move, me, opp_reply_move=opp_reply_move)
        if tempo_hit:
            t_san, t_sq, hit_name, hit_sq, hit_is_moved = tempo_hit
            principle = "piece_safety_tempo"
            if hit_is_moved:
                played_flaws.append((
                    "Walks into a free tempo: Placing your %s on %s looks active, but it lets %s play %s with tempo, kicking your %s and seizing the initiative." % (hit_name, hit_sq, opp_s, t_san, hit_name),
                    "Free tempo de diya: %s par %s active lagta hai, par isse %s ko %s chal kar tempo marne aur initiative lene ka mauka mil jata hai." % (hit_sq, hit_name, opp_s, t_san),
                ))
            else:
                played_flaws.append((
                    "Allows %s to gain a crucial tempo with %s: Because %s leaves %s uncontested, %s immediately pushes %s to kick your %s on %s and seize the initiative." % (opp_s, t_san, san_p, t_sq, opp_s, t_san, hit_name, hit_sq),
                    "%s ko %s se free tempo mil gaya: %s chalne se %s square control nahi hua, isliye %s turant %s badhakar tumhare %s (%s) ko bhagata hai." % (opp_s, t_san, san_p, t_sq, opp_s, t_san, hit_name, hit_sq),
                ))

        hole = _detect_impulse_pawn_hole(board_before, after_played, played_move, me)
        if hole:
            principle = "pawn_hole"
            played_flaws.append((
                "Pawns cannot move backward: Pushing %s gives up control of %s, handing %s an ideal knight outpost with %s." % (san_p, hole[0], opp_s, hole[1]),
                "Pawn peeche nahi aa sakta: %s badhane se %s square weak ho gaya aur %s ko %s ke zariye zabardast outpost mil gaya." % (san_p, hole[0], opp_s, hole[1]),
            ))

        p_is_trade = board_before.is_capture(played_move) and (board_before.piece_type_at(played_move.to_square) not in (None, chess.PAWN))
        b_is_trade = board_before.is_capture(best_move) and (board_before.piece_type_at(best_move.to_square) not in (None, chess.PAWN))
        if mat_diff <= -2 and p_is_trade and not b_is_trade:
            principle = "defending_down_material"
            played_flaws.append((
                "Avoid equal trades when down material: You are behind by %d points - trading pieces with %s only makes %s's extra material easier to convert." % (abs(mat_diff), san_p, opp_s),
                "Material peeche hote hue trades mat karo: Tum pehle se %d points peeche ho - %s se pieces trade karne par %s ke liye jeetna aur aasaan ho jayega." % (abs(mat_diff), san_p, opp_s),
            ))
        elif mat_diff >= 3 and b_is_trade and not p_is_trade:
            principle = "converting_simplification"
            best_plans.append((
                "Convert by simplifying: You are ahead by +%d points! %s trades off %s's active pieces, killing counterplay and steering into a clean winning endgame." % (mat_diff, san_b, opp_s),
                "Simplify karke game lock karo: Tum +%d points aage ho! %s se pieces trade kar lo taaki %s ka counterplay khatam ho aur aasaan jeet mile." % (mat_diff, san_b, opp_s),
            ))

        if ps_me_ap["islands"] > ps_me_b["islands"] and ps_me_ab["islands"] <= ps_me_b["islands"]:
            played_flaws.append((
                "Fractures your pawn structure: %s splits your pawns into %d islands, creating long-term targets your pieces must babysit." % (san_p, ps_me_ap["islands"]),
                "Pawn structure toot gaya: %s chalne se tumhare pawns %d alag islands mein bikhar gaye, jo aage easy target banenge." % (san_p, ps_me_ap["islands"]),
            ))

        if len(board_before.pieces(chess.BISHOP, me)) == 2 and len(after_played.pieces(chess.BISHOP, me)) == 1 and board_before.piece_type_at(played_move.to_square) == chess.KNIGHT and not b_is_trade:
            played_flaws.append((
                "Gives up the Bishop Pair too lightly: Two bishops control both color complexes together - trading one off with %s surrenders long-term scope." % san_p,
                "Bishop Pair bina wajah de diya: Dono bishops milkar pure board par control rakhte hain - %s se bishop dena long-term nuksaan hai." % san_p,
            ))

    bm_pc = board_before.piece_at(best_move.from_square)
    bm_pt = bm_pc.piece_type if bm_pc else chess.PAWN
    to_s = _sq(best_move.to_square)
    atk_n, def_n = _king_ring_balance(after_best, opp)
    hook_sq = _detect_king_hook(board_before, opp)

    if bm_pt == chess.BISHOP and not board_before.is_capture(best_move):
        b_scope = len(after_best.attacks(best_move.to_square))
        ctrl_ctr = [_sq(s) for s in after_best.attacks(best_move.to_square) if s in CENTER]
        if (not after_best.is_attacked_by(opp, best_move.to_square)) and b_scope >= 6 and ctrl_ctr:
            best_plans.append((
                "Safe long-diagonal sniper (%s): On %s your bishop stays safe from pawn kicks while slicing through the center (%s) and monitoring %s's key squares." % (san_b, to_s, ", ".join(ctrl_ctr[:2]), opp_s),
                "Safe aur lambi diagonal par bishop (%s): %s par bishop bina khatre ke khada hokar center (%s) aur %s ke important squares par control rakhta hai." % (san_b, to_s, ", ".join(ctrl_ctr[:2]), opp_s),
            ))

    if castle_sit == "opposite":
        if bm_pt == chess.PAWN and ((opp_wing == "kingside" and chess.square_file(best_move.to_square) >= 5) or (opp_wing == "queenside" and chess.square_file(best_move.to_square) <= 2)):
            principle = "opposite_castling_storm"
            best_plans.append((
                "Opposite-side castling race: Since kings sit on opposite wings, %s launches a direct pawn storm at %s's king without exposing your own." % (san_b, opp_s),
                "Opposite-side castling race: Dono kings alag side par hain, isliye %s seedha %s ke king par pawn storm shuru karta hai bina apne king ko khatre mein daale." % (san_b, opp_s),
            ))
        elif bm_pt == chess.KING and not board_before.is_castling(best_move):
            principle = "prophylaxis_king_safety"
            best_plans.append((
                "Opposite-side safety first: Before racing your pawns forward, %s tucks your king into a safer corner so %s's counterattack hits nothing." % (san_b, opp_s),
                "Race se pehle King Safety: Pawn storm start karne se pehle %s king ko safe corner mein rakhta hai taaki %s ka counterattack bekaar jaye." % (san_b, opp_s),
            ))
    elif castle_sit == "opp_uncastled" and bm_pt == chess.PAWN and best_move.to_square in CENTER:
        principle = "punish_uncastled_king"
        best_plans.append((
            "Punish the uncastled king: %s's king is stuck in the center! %s rips open central files so your rooks and queen can attack before it castles." % (opp_s, san_b),
            "Center mein phanse king ko saza do: %s ka king abhi castle nahi hua hai! %s chal kar center kholo taaki rooks aur queen seedha attack karein." % (opp_s, san_b),
        ))
    elif castle_sit == "same" and hook_sq is not None and bm_pt == chess.PAWN and abs(chess.square_file(best_move.to_square) - chess.square_file(hook_sq)) == 1:
        principle = "hook_attack"
        best_plans.append((
            "Targets the king-side hook on %s: %s uses %s's pushed %s pawn as a hook to pry open lines right toward the enemy king." % (_sq(hook_sq), san_b, opp_s, _sq(hook_sq)),
            "%s hook par attack: %s ne king ke aage %s pawn badhaya tha - %s usi hook ko tod kar open file khol raha hai." % (_sq(hook_sq), opp_s, _sq(hook_sq), san_b),
        ))

    if atk_n >= def_n + 2 and atk_n >= 3 and phase != "endgame":
        best_plans.append((
            "Attacking firepower advantage (%d attackers vs %d defenders): With two more pieces aimed at %s's king zone, pressing the attack is decisive." % (atk_n, def_n, opp_s),
            "Attack mein bhari badhat (%d attackers vs %d defenders): %s ke king ke aas-paas tumhare pieces zyada hain, isliye attack continue rakhna winning hai." % (atk_n, def_n, opp_s),
        ))

    if bm_pt == chess.KNIGHT and _is_true_outpost(after_best, best_move.to_square, me):
        principle = "knight_outpost"
        best_plans.append((
            "Dominant Knight Outpost on %s: Supported by your pawn and impossible for %s's pawns to kick away, this knight dominates the board." % (to_s, opp_s),
            "%s par Pakka Knight Outpost: Apne pawn ke support se jama hua yeh knight opponent ke pawns se nahi hataya ja sakta - pure game mein dabav banayega." % to_s,
        ))

    batt = _battery_created(board_before, after_best, best_move, me)
    if batt:
        if batt[0] == "doubled_rooks":
            best_plans.append(("Doubles rooks on the %s-file: Stacking both rooks into a battery gives total control over the file and prepares an invasion." % batt[1],
                               "%s-file par Rooks double kiye: Dono rooks ki battery banane se puri file par tumhara kabza ho jata hai." % batt[1]))
        elif batt[0] == "qb_battery":
            best_plans.append(("Forms a Queen + Bishop battery: Lining both pieces on the same diagonal doubles your firepower against %s's weak squares." % opp_s,
                               "Queen + Bishop battery banayi: Ek hi diagonal par dono pieces jud kar %s ke kamzor squares par double threat banate hain." % opp_s))

    if bm_pt == chess.PAWN and not board_before.is_capture(best_move):
        if any(after_best.piece_type_at(s) == chess.PAWN and after_best.color_at(s) == opp for s in after_best.attacks(best_move.to_square)):
            best_plans.append(("Strategic Pawn Break (%s): Directly challenges %s's pawn chain to open files and diagonals for your pieces." % (san_b, opp_s),
                               "Strategic Pawn Break (%s): %s ki pawn chain tod kar apne pieces ke liye open lines kholta hai." % (san_b, opp_s)))

    if ps_opp_ab["islands"] > ps_opp_b["islands"] or len(ps_opp_ab["doubled"]) > len(ps_opp_b["doubled"]):
        best_plans.append(("Shatters %s's pawn structure: %s leaves %s with weakened, fractured pawns that become easy long-term targets." % (opp_s, san_b, opp_s),
                           "%s ka pawn structure kharab kiya: %s ke baad opponent ke pawns bikhre aur kamzor ho jate hain." % (opp_s, san_b)))

    if phase == "endgame":
        if bm_pt == chess.PAWN and best_move.to_square in ps_me_ab["passed"] and _rule_of_square_unstoppable(after_best, best_move.to_square, me):
            principle = "endgame_square_rule"
            best_plans.append(("Unstoppable Passed Pawn (Rule of the Square): %s's king is outside the promotion square - this pawn promotes into a Queen!" % opp_s,
                               "Unstoppable Passed Pawn (Rule of the Square): %s ka king promotion box ke bahar hai - yeh pawn seedha Queen banega!" % opp_s))
        rb = _rook_behind_passed_pawn(after_best, best_move, me)
        if rb:
            principle = "rook_behind_passer"
            best_plans.append(("Rook behind the passed pawn (%s): Supporting the passer from behind keeps your rook maximally active as the pawn advances." % rb,
                               "Passed pawn (%s) ke peeche Rook: Peeche se support dene par pawn aage badhta rehta hai aur rook bhi active rehta hai." % rb))
        cut = _rook_cuts_off_king(after_best, best_move, me)
        if cut:
            principle = "rook_cutoff"
            best_plans.append(("Cuts off %s's king along the %s %s: Trapping the enemy king away from the action is classic winning endgame technique." % (opp_s, cut[1], cut[0]),
                               "%s ke king ko %s %s par cut-off kar diya: Opponent ke king ko main fight se door rakhna endgame jeetne ka sabse pakka tareeka hai." % (opp_s, cut[1], cut[0])))
        if bm_pt == chess.KING and min(chess.square_distance(best_move.to_square, c) for c in CENTER) < min(chess.square_distance(best_move.from_square, c) for c in CENTER):
            principle = "endgame_king_journey"
            best_plans.append(("Endgame King Journey: In the endgame your King becomes a fighting piece - marching to %s attacks enemy pawns and escorts yours." % to_s,
                               "Endgame King Journey: Endgame mein King chhupta nahi, fighter ban jata hai - %s par aakar king pawns par attack aur apne pawns ko support karta hai." % to_s))

    if phase == "endgame":
        if mat_diff >= 2:
            macro = ("Big-Picture Plan: You are ahead in the endgame - activate your King, trade the remaining pieces safely, and escort your passed pawn.",
                     "Overall Plan: Tum endgame mein aage ho - apna King active laao, bache pieces safely trade karo aur passed pawn aage badhao.")
        elif mat_diff <= -2:
            macro = ("Big-Picture Plan: Down material in the endgame - keep your Rook/pieces active, attack pawns from the side, and create counterplay.",
                     "Overall Plan: Endgame mein peeche ho - apne pieces active rakho, opponent ke pawns par side se attack karo aur passive mat bano.")
        else:
            macro = ("Big-Picture Plan: Balanced endgame - centralize your King, keep rooks active on open files, and race to create a passed pawn.",
                     "Overall Plan: Barabar endgame hai - King ko center mein laao, rook active rakho aur passed pawn banane ki koshish karo.")
    elif mat_diff >= 3:
        macro = ("Big-Picture Plan: Ahead by +%d pts - simplify by trading queens/rooks into an easy endgame, or attack only when you outnumber defenders." % mat_diff,
                 "Overall Plan: Tum +%d points aage ho - queens/rooks trade karke simple jeeta hua endgame banao, ya tabhi attack karo jab defenders kam hon." % mat_diff)
    elif mat_diff <= -3:
        macro = ("Big-Picture Plan: Down -%d pts - avoid equal trades, keep pieces on the board, and build counterplay against %s's king or weak pawns." % (abs(mat_diff), opp_s),
                 "Overall Plan: Tum -%d points peeche ho - trades se bacho, pieces board par rakho aur %s ke king ya weak pawns par counterplay banao." % (abs(mat_diff), opp_s))
    elif castle_sit == "opposite":
        macro = ("Big-Picture Plan: Opposite-side castling is a race - secure your own King first, then storm pawns toward %s's castled wing." % opp_s,
                 "Overall Plan: Opposite-side castling attack ki race hai - pehle apna King safe karo, phir %s ke king ki taraf pawn storm chalao." % opp_s)
    elif castle_sit == "opp_uncastled":
        macro = ("Big-Picture Plan: %s's King is stuck in the center - pry open central files with pawn breaks and stop them from castling!" % opp_s,
                 "Overall Plan: %s ka King center mein phansa hai - center pawns tod kar files kholo aur unhe castle mat karne do!" % opp_s)
    elif ps_me_b["isolated"]:
        macro = ("Big-Picture Plan: With an isolated pawn on %s, keep pieces on the board for active play - trading into an endgame makes it a target." % _sq(ps_me_b["isolated"][0]),
                 "Overall Plan: %s par isolated pawn hai - pieces board par rakh kar active khelo, zyada trades hone par yeh pawn kamzor pad jayega." % _sq(ps_me_b["isolated"][0]))
    elif ps_opp_b["isolated"]:
        macro = ("Big-Picture Plan: %s has an isolated pawn on %s - blockade the square in front of it, trade pieces, and pile pressure onto that pawn." % (opp_s, _sq(ps_opp_b["isolated"][0])),
                 "Overall Plan: %s ka %s par isolated pawn hai - uske aage blockade lagao, pieces trade karo aur us akela pawn par dabav banao." % (opp_s, _sq(ps_opp_b["isolated"][0])))
    else:
        macro = ("Big-Picture Plan: Balanced middlegame - ask 'Which of my pieces is doing the least?' and upgrade it while watching %s's threats." % opp_s,
                 "Overall Plan: Balanced middlegame hai - dekho tumhara sabse kam active piece kaun-sa hai, use behtar square par laao aur %s ke threats par nazar rakho." % opp_s)

    return {
        "game_phase": phase, "castling_situation": castle_sit, "strategic_principle": principle,
        "material_diff": mat_diff, "played_flaw_insights": played_flaws[:2],
        "best_plan_insights": best_plans[:2], "macro_plan": macro,
    }
