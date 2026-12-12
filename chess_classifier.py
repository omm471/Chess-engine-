"""
Johnny Chess — Full Multi-Algorithm Move Classifier (v3)
Combines the real open-source algorithms from:
  1. Chess.com / Dash1971 open-brilly-finder : Mute Exchange (SEE >= 2), Active Piece Offer,
     Counter-Attack Ignored-Threat Sacrifices (e.g. Rf8!! ignoring attacked Knight),
     Forced-Mate Sacrifice Override (e.g. Qf3+!! / Qg8+!!), Check-Block Exchange Guard,
     Pawn-Promotion Guard & Rating Generosity
  2. wdeloo/Brilliant-Chess & WintrCat       : Full 11-class classification + Crisp SVG Icons
  3. Chessis ("chess.ez")                    : Genius move detection (Shallow-vs-Deep horizon swing)
  4. Lichess (lila)                          : Exact Expected Points (Win%) & Volatility-Weighted Accuracy

Python 3.7+ compatible | 1GB RAM / 32-bit PC safe (<1ms per move)
"""

import math
import chess

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}

BADGE_META = {
    "book": {
        "key": "book", "label": "Book", "symbol": "📖", "color": "#a88865", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="#fff" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M2 5.5A2.5 2.5 0 0 1 4.5 3H12v16H4.5A2.5 2.5 0 0 0 2 21V5.5z"/><path d="M22 5.5A2.5 2.5 0 0 0 19.5 3H12v16h7.5A2.5 2.5 0 0 1 22 21V5.5z"/></svg>'
    },
    "brilliant": {
        "key": "brilliant", "label": "Brilliant", "symbol": "!!", "color": "#1baca6", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14"><text x="12" y="17.5" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="16">!!</text></svg>'
    },
    "genius": {
        "key": "genius", "label": "Genius", "symbol": "!!", "color": "#00c2d1", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14"><text x="12" y="17.5" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="15">!!</text></svg>'
    },
    "great": {
        "key": "great", "label": "Great", "symbol": "!", "color": "#5c8bb0", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14"><text x="12" y="18" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="18">!</text></svg>'
    },
    "best": {
        "key": "best", "label": "Best", "symbol": "★", "color": "#96bc4b", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="#fff"><polygon points="12,2.5 14.9,8.7 21.7,9.5 16.6,14.2 18,20.9 12,17.5 6,20.9 7.4,14.2 2.3,9.5 9.1,8.7"/></svg>'
    },
    "excellent": {
        "key": "excellent", "label": "Excellent", "symbol": "✓", "color": "#81b64c", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 13 9.5 18.5 20 6.5"/></svg>'
    },
    "good": {
        "key": "good", "label": "Good", "symbol": "○", "color": "#96af8b", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="#fff" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="5 13 9.5 17.5 19 7.5"/></svg>'
    },
    "forced": {
        "key": "forced", "label": "Forced", "symbol": "➡", "color": "#7b8a74", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><line x1="4" y1="12" x2="19" y2="12"/><polyline points="13 6 19 12 13 18"/></svg>'
    },
    "inaccuracy": {
        "key": "inaccuracy", "label": "Inaccuracy", "symbol": "?!", "color": "#f0c15c", "text": "#161512",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14"><text x="12" y="17.5" text-anchor="middle" fill="#161512" font-family="Arial,sans-serif" font-weight="900" font-size="14">?!</text></svg>'
    },
    "mistake": {
        "key": "mistake", "label": "Mistake", "symbol": "?", "color": "#e6912c", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14"><text x="12" y="18" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="17">?</text></svg>'
    },
    "miss": {
        "key": "miss", "label": "Miss", "symbol": "✕", "color": "#ee6b5b", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"><line x1="6" y1="6" x2="18" y2="18"/><line x1="18" y1="6" x2="6" y2="18"/></svg>'
    },
    "blunder": {
        "key": "blunder", "label": "Blunder", "symbol": "??", "color": "#ca3431", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14"><text x="12" y="17.5" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="15">??</text></svg>'
    },
}

CORE_BOOK_FALLBACK = [
    ["A00", "Uncommon Opening", "g4"],
    ["A04", "Reti Opening", "Nf3"],
    ["A10", "English Opening", "c4 e5 Nc3 Nf6"],
    ["A40", "Queen's Pawn Game", "d4 d5"],
    ["A40", "Horwitz Defense", "d4 e6"],
    ["A40", "Queen's Pawn: Caro-Kann Transposition", "d4 c6 e4 d5"],
    ["A45", "Indian Defense", "d4 Nf6"],
    ["B00", "King's Pawn Game", "e4"],
    ["B01", "Scandinavian Defense", "e4 d5 exd5 Qxd5 Nc3 Qa5"],
    ["B10", "Caro-Kann Defense", "e4 c6 d4 d5 Nc3 dxe4 Nxe4"],
    ["B12", "Caro-Kann: Advance Variation", "e4 c6 d4 d5 e5 Bf5"],
    ["B20", "Sicilian Defense", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3"],
    ["B21", "Sicilian: Smith-Morra Gambit", "e4 c5 d4 cxd4 c3 dxc3 Nxc3"],
    ["B30", "Sicilian: Old Sicilian", "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4"],
    ["B33", "Sicilian Defense: Lasker-Pelikan Variation", "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 e5 Ndb5 d6 Bg5 a6 Na3"],
    ["C00", "French Defense", "e4 e6 d4 d5"],
    ["C02", "French Defense: Advance Variation", "e4 e6 d4 d5 e5 c5 c3 Nc6 Nf3"],
    ["C20", "King's Pawn: Open Game", "e4 e5"],
    ["C41", "Philidor Defense", "e4 e5 Nf3 d6 d4"],
    ["C42", "Petrov's Defense", "e4 e5 Nf3 Nf6 Nxe5 d6 Nf3 Nxe4"],
    ["C50", "Italian Game", "e4 e5 Nf3 Nc6 Bc4 Bc5"],
    ["C55", "Two Knights Defense", "e4 e5 Nf3 Nc6 Bc4 Nf6"],
    ["C60", "Ruy Lopez", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1"],
    ["D02", "London System", "d4 d5 Bf4 Nf6 e3 c5 c3"],
    ["D06", "Queen's Gambit", "d4 d5 c4 e6 Nc3 Nf6"],
    ["D20", "Queen's Gambit Accepted", "d4 d5 c4 dxc4"],
    ["D30", "Queen's Gambit Declined", "d4 d5 c4 e6"],
    ["E60", "King's Indian Defense", "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6"],
]


def cp_to_win_prob(cp_white):
    if cp_white is None:
        return 50.0
    cp_clamped = max(-10000.0, min(10000.0, float(cp_white)))
    return 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * cp_clamped)) - 1.0)


def pov_win_prob(cp_white, mover_is_white):
    w_prob = cp_to_win_prob(cp_white)
    return w_prob if mover_is_white else (100.0 - w_prob)


def pov_cp(cp_white, mover_is_white):
    v = float(cp_white) if cp_white is not None else 0.0
    return v if mover_is_white else -v


def lichess_move_accuracy(win_before, win_after):
    diff = max(0.0, float(win_before) - float(win_after))
    raw = 103.1668 * math.exp(-0.04354 * diff) - 3.1669
    return round(max(0.0, min(100.0, raw)), 1)


def lichess_game_accuracy(move_accuracies, win_probs_series=None):
    if not move_accuracies:
        return 0.0
    vals = [max(0.1, min(100.0, float(a))) for a in move_accuracies]
    if len(vals) < 4:
        return round(sum(vals) / float(len(vals)), 1)

    weights = []
    if win_probs_series and len(win_probs_series) >= len(vals):
        n = len(vals)
        win_sz = max(2, min(8, n // 4))
        for i in range(n):
            lo = max(0, i - win_sz // 2)
            hi = min(len(win_probs_series), lo + win_sz)
            chunk = win_probs_series[lo:hi]
            mean = sum(chunk) / float(len(chunk))
            var = sum((x - mean) ** 2 for x in chunk) / float(len(chunk))
            sd = math.sqrt(var)
            weights.append(max(0.5, min(12.0, sd)))
    else:
        weights = [1.0] * len(vals)

    w_sum = sum(weights)
    w_mean = sum(v * w for v, w in zip(vals, weights)) / float(w_sum)
    h_mean = float(len(vals)) / sum(1.0 / v for v in vals)
    blended = 0.5 * (w_mean + h_mean)
    return round(max(0.0, min(100.0, blended)), 1)


def estimate_performance_elo(accuracy_pct, acpl):
    elo_from_acc = 400.0 + (max(0.0, accuracy_pct - 25.0) / 75.0) * 2450.0
    elo_from_cpl = 2850.0 - float(acpl) * 7.2
    est = 0.55 * elo_from_acc + 0.45 * elo_from_cpl
    return max(300, min(3000, int(round(est / 25.0) * 25)))


def phase_grade(acpl):
    if acpl is None:
        return "--"
    if acpl <= 18:
        return "A+"
    if acpl <= 38:
        return "A"
    if acpl <= 68:
        return "B"
    if acpl <= 115:
        return "C"
    return "D"


def _board_fen_key(board):
    parts = board.fen().split(" ")
    return " ".join(parts[:4])


def build_opening_fen_index(openings_list):
    fen_map = {}
    combined = list(CORE_BOOK_FALLBACK)
    if openings_list:
        combined.extend(openings_list)

    for item in combined:
        if not isinstance(item, list) or len(item) < 3:
            continue
        eco, name, moves_str = str(item[0]), str(item[1]), str(item[2]).strip()
        if not moves_str:
            continue
        b = chess.Board()
        tokens = [t.strip() for t in moves_str.split() if t.strip() and not t[0].isdigit()]
        for tok in tokens:
            try:
                mv = b.parse_san(tok)
                b.push(mv)
                key = _board_fen_key(b)
                if key not in fen_map or len(name) > len(fen_map[key][1]):
                    fen_map[key] = (eco, name)
            except Exception:
                break
    return fen_map


# ============================================================================
# STATIC EXCHANGE EVALUATION (SEE) + FULL SACRIFICE DETECTOR (v3)
# ============================================================================
def _least_valuable_legal_attacker(board, square, side):
    best_sq = None
    best_pt = None
    best_val = 999
    for mv in board.legal_moves:
        if mv.to_square != square:
            continue
        p = board.piece_at(mv.from_square)
        if p and p.color == side:
            val = PIECE_VALUES.get(p.piece_type, 99)
            if val < best_val:
                best_val = val
                best_sq = mv.from_square
                best_pt = p.piece_type
    return best_sq, best_pt


def static_exchange_eval(board_after_move, target_square):
    target_piece = board_after_move.piece_at(target_square)
    if target_piece is None or target_piece.color == board_after_move.turn:
        return 0

    sim = board_after_move.copy(stack=False)
    gains = []
    side = sim.turn
    current_val = PIECE_VALUES.get(target_piece.piece_type, 0)

    while len(gains) < 12:
        att_sq, att_pt = _least_valuable_legal_attacker(sim, target_square, side)
        if att_sq is None:
            break
        gains.append(current_val)
        promo = chess.QUEEN if (att_pt == chess.PAWN and chess.square_rank(target_square) in (0, 7)) else None
        mv = chess.Move(att_sq, target_square, promotion=promo)
        if mv not in sim.legal_moves:
            break
        sim.push(mv)
        current_val = PIECE_VALUES.get(chess.QUEEN if promo else att_pt, 0)
        side = sim.turn

    if not gains:
        return 0

    score = [0] * len(gains)
    score[-1] = gains[-1]
    for i in range(len(gains) - 2, -1, -1):
        score[i] = max(0, gains[i] - score[i + 1])
    return score[0]


def _count_material(board, color):
    total = 0
    for pt in (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        total += len(board.pieces(pt, color)) * PIECE_VALUES[pt]
    return total


def _move_creates_counter_threat(board_after, move, mover_color):
    """True if `move` gives check or directly attacks an enemy Queen/Rook/high-value piece."""
    if board_after.is_check():
        return True
    opp_color = not mover_color
    atk_squares = board_after.attacks(move.to_square)
    for sq in atk_squares:
        p = board_after.piece_at(sq)
        if p and p.color == opp_color and p.piece_type in (chess.QUEEN, chess.ROOK):
            return True
    return False


def detect_piece_sacrifice(board_before, move):
    """
    Full Mute Exchange + Counter-Attack Sacrifice detector (v3):
      1. ACTIVE SACRIFICE: Moving N/B/R/Q onto a square where opponent wins >= 2 material (SEE - captured >= 2).
         (Note: Pawn promotions into recaptured squares are excluded because orig_piece is PAWN.)
         (Note: Mate-in-1 moves naturally have SEE=0 because opponent has 0 legal moves!)
      2. COUNTER-ATTACK / IGNORED-THREAT SACRIFICE: Leaving another N/B/R/Q en prise (SEE - captured >= 2)
         — INCLUDING when it was JUST attacked on the previous move (e.g. 18. c3 Rf8!! ignoring cxd4
         to counter-attack White's Queen on f7!).
    """
    mover_color = board_before.turn
    orig_piece = board_before.piece_at(move.from_square)
    if orig_piece is None:
        return {
            "is_sacrifice": False, "sac_type": "none", "is_active": False,
            "net_offer": 0, "sac_piece": "", "creates_threat": False,
            "was_in_check": False, "gives_check": False,
        }

    captured_piece = board_before.piece_at(move.to_square)
    captured_val = PIECE_VALUES.get(captured_piece.piece_type, 0) if captured_piece else 0
    if board_before.is_en_passant(move):
        captured_val = 1

    was_in_check = board_before.is_check()
    board_after = board_before.copy(stack=False)
    board_after.push(move)
    gives_check = board_after.is_check()
    creates_threat = _move_creates_counter_threat(board_after, move, mover_color)

    # 1. ACTIVE SACRIFICE (Moved N/B/R/Q itself offered into danger)
    if orig_piece.piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        see_on_dest = static_exchange_eval(board_after, move.to_square)
        net_sac = see_on_dest - captured_val
        if net_sac >= 2:
            return {
                "is_sacrifice": True,
                "sac_type": "active",
                "is_active": True,
                "net_offer": net_sac,
                "sac_piece": orig_piece.symbol().upper(),
                "creates_threat": creates_threat,
                "was_in_check": was_in_check,
                "gives_check": gives_check,
            }

    # 2. PASSIVE / COUNTER-ATTACK SACRIFICE (Leaving another N/B/R/Q en prise)
    board_opp_before = board_before.copy(stack=False)
    board_opp_before.turn = not mover_color
    board_opp_before.ep_square = None

    best_leave = None
    for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
        for sq in board_after.pieces(pt, mover_color):
            if sq == move.to_square:
                continue
            see_after = static_exchange_eval(board_after, sq)
            if see_after < 2:
                continue
            net_offer = see_after - captured_val
            if net_offer < 2:
                continue

            see_before = 0
            if not was_in_check and board_opp_before.piece_at(sq) is not None:
                try:
                    see_before = static_exchange_eval(board_opp_before, sq)
                except Exception:
                    see_before = 0

            # Newly exposed piece (see_before < 2) OR Counter-attack ignoring a threat!
            sac_type = "newly_exposed" if see_before < 2 else "counter_attack"
            cand = {
                "is_sacrifice": True,
                "sac_type": sac_type,
                "is_active": False,
                "net_offer": net_offer,
                "sac_piece": chess.piece_symbol(pt).upper(),
                "creates_threat": creates_threat,
                "was_in_check": was_in_check,
                "gives_check": gives_check,
            }
            if best_leave is None or cand["net_offer"] > best_leave["net_offer"]:
                best_leave = cand

    if best_leave is not None:
        return best_leave

    return {
        "is_sacrifice": False, "sac_type": "none", "is_active": False,
        "net_offer": 0, "sac_piece": "", "creates_threat": creates_threat,
        "was_in_check": was_in_check, "gives_check": gives_check,
    }


# ============================================================================
# MASTER MULTI-ALGORITHM CLASSIFIER (CHESS.COM + CHESSIS + LICHESS v3)
# ============================================================================
def classify_move_chesscom(
    board_before,
    move,
    cp_before_white,
    cp_after_white,
    best_move_uci,
    second_best_cp_white=None,
    prev_move_was_mistake=False,
    opening_fen_index=None,
    in_book_so_far=True,
    player_elo=1200,
    ply_number=1,
    shallow_cp_white=None,
    shallow_best_uci=None,
):
    mover_is_white = (board_before.turn == chess.WHITE)
    board_after = board_before.copy(stack=False)
    board_after.push(move)

    wp_before = pov_win_prob(cp_before_white, mover_is_white)
    wp_after = pov_win_prob(cp_after_white, mover_is_white)
    cp_before_pov = pov_cp(cp_before_white, mover_is_white)
    cp_after_pov = pov_cp(cp_after_white, mover_is_white)
    win_drop = max(0.0, wp_before - wp_after)
    move_acc = lichess_move_accuracy(wp_before, wp_after)

    def _pack(key, reason, extra=None):
        res = dict(BADGE_META[key])
        res["win_drop"] = round(win_drop, 1)
        res["move_acc"] = move_acc
        res["reason"] = reason
        if extra:
            res.update(extra)
        return res

    # 1. BOOK CHECK FIRST (Transposition-safe FEN lookup — never overwritten!)
    if (in_book_so_far or ply_number <= 12) and ply_number <= 24 and opening_fen_index:
        after_key = _board_fen_key(board_after)
        if after_key in opening_fen_index:
            eco, op_name = opening_fen_index[after_key]
            return _pack("book", f"Opening theory: {op_name}", {
                "opening": f"{eco}: {op_name}",
                "in_book": True,
                "move_acc": 100.0,
                "win_drop": 0.0,
            })

    # 2. FORCED MOVE CHECK (Only 1 legal move)
    if board_before.legal_moves.count() == 1:
        return _pack("forced", "Only legal move in the position", {"in_book": False, "move_acc": 100.0})

    is_exact_best = bool(best_move_uci and move.uci() == best_move_uci)
    wp_second = pov_win_prob(second_best_cp_white, mover_is_white) if second_best_cp_white is not None else None
    mpv_gap = (wp_before - wp_second) if wp_second is not None else 0.0

    elo_clamped = max(400, min(2200, int(player_elo or 1200)))
    generosity = (2200.0 - elo_clamped) / 1800.0

    my_mat = _count_material(board_before, board_before.turn)
    opp_mat = _count_material(board_before, not board_before.turn)
    mat_ahead = my_mat - opp_mat

    # Forced checkmate delivered via sacrifice (e.g. 32... Qf3+!! / Qg8+!! mate in <= 15)
    is_forced_mate_after = (cp_after_pov >= 8400.0) and (not board_after.is_checkmate())

    # 3. BRILLIANT / GENIUS MOVE (!!)
    if ply_number >= 4:
        max_bril_drop = 0.8 + (2.0 * generosity)
        is_top_quality = is_exact_best or (win_drop <= max_bril_drop)
        not_losing_after = wp_after >= (45.0 - 5.0 * generosity)
        not_already_crushing = (wp_second < 87.0) if wp_second is not None else (wp_before < 92.0)

        depth_jump_genius = False
        if shallow_cp_white is not None and is_exact_best and wp_after >= 55.0:
            wp_shallow = pov_win_prob(shallow_cp_white, mover_is_white)
            if (wp_after - wp_shallow) >= 14.0 and (not shallow_best_uci or shallow_best_uci != move.uci()):
                depth_jump_genius = True

        sac = detect_piece_sacrifice(board_before, move)

        # CASE 3A: Forced-Mate Active Sacrifice (e.g. 32... Qf3+!! into gxf3 -> Mate in 6, or Smothered Mate Qg8+!!)
        # Always Brilliant even when already winning, as long as it's an active sacrifice (N/B/R/Q) giving check
        # or forcing mate and is the best/fastest mate!
        if sac["is_active"] and is_forced_mate_after and (is_exact_best or win_drop <= 0.5):
            # Reject passive defensive check-blocks; require attacking check or Queen/Rook/Minor sac >= 3 pts
            if (sac["gives_check"] or sac["net_offer"] >= 3) and not sac["was_in_check"]:
                return _pack(
                    "brilliant",
                    f"Forced-mate {sac['sac_piece']} sacrifice (-{sac['net_offer']} SEE)!",
                    {"in_book": False, "is_genius": True, "sac_piece": sac["sac_piece"]}
                )

        # CASE 3B: Standard Chess.com / Open-Brilly-Finder Active Sacrifice
        if is_top_quality and not_losing_after and not_already_crushing and sac["is_sacrifice"]:
            # Guard: Defensive check-block offering only a 2-pt Rook-for-Knight exchange (like 27... Rf6)
            # is NOT Brilliant unless it's the ONLY saving move (mpv_gap >= 18% and 2nd best is not winning)
            is_weak_check_block = (
                sac["was_in_check"]
                and sac["net_offer"] <= 2
                and not sac["gives_check"]
                and (wp_second is None or wp_second >= 72.0 or mpv_gap < 18.0)
            )
            trivial_mopup = (mat_ahead >= 8 and (wp_second is None or wp_second >= 80.0))

            if not is_weak_check_block and not trivial_mopup:
                if sac["sac_type"] == "active":
                    return _pack(
                        "brilliant",
                        f"Brilliant piece sacrifice ({sac['sac_piece']}, -{sac['net_offer']} SEE) keeping strong position!",
                        {"in_book": False, "is_genius": depth_jump_genius, "sac_piece": sac["sac_piece"]}
                    )
                elif sac["sac_type"] == "newly_exposed":
                    if mpv_gap >= 10.0 or (generosity >= 0.6 and sac["net_offer"] >= 3):
                        return _pack(
                            "brilliant",
                            f"Brilliant tactical sacrifice (leaving {sac['sac_piece']} en prise)!",
                            {"in_book": False, "is_genius": depth_jump_genius, "sac_piece": sac["sac_piece"]}
                        )
                elif sac["sac_type"] == "counter_attack":
                    # Counter-attack ignoring a threat on our piece (e.g. 18... Rf8!! ignoring cxd4 to attack Qf7!)
                    # Must be the ONLY good move (clear MultiPV gap) AND actively threaten Queen/Rook/Check!
                    if (is_exact_best or win_drop <= 1.2) and sac["creates_threat"] and (mpv_gap >= 9.0 or depth_jump_genius):
                        return _pack(
                            "brilliant",
                            f"Counter-attack sacrifice (ignoring {sac['sac_piece']} threat to launch winning attack)!",
                            {"in_book": False, "is_genius": True, "sac_piece": sac["sac_piece"]}
                        )

        # CASE 3C: Pure Chessis Horizon Depth-Jump (quiet move missed at shallow depth)
        if is_top_quality and not_losing_after and not_already_crushing and depth_jump_genius and mpv_gap >= 14.0:
            return _pack(
                "brilliant",
                "Deep tactical brilliance missed at shallow depth (Horizon Genius)!",
                {"in_book": False, "is_genius": True}
            )

    # 4. GREAT MOVE (!) — Critical only-good-move in position
    if is_exact_best or win_drop <= 1.0:
        great_gap_req = 16.0 - (5.0 * generosity)
        if wp_second is not None and mpv_gap >= great_gap_req and wp_after >= 35.0 and wp_second < 86.0:
            return _pack(
                "great",
                f"Only good move (+{round(mpv_gap, 1)}% win chance over 2nd best)",
                {"in_book": False}
            )

    # 5. BEST / EXCELLENT / GOOD
    if is_exact_best or win_drop <= 1.0:
        return _pack("best", "Best engine move", {"in_book": False})
    if win_drop <= 3.0:
        return _pack("excellent", "Excellent move", {"in_book": False})
    if win_drop <= 6.5:
        return _pack("good", "Solid move", {"in_book": False})

    # 6. MISS (✕) — Failed to capitalize on opponent's mistake / missed clear win
    if (prev_move_was_mistake and wp_before >= 72.0 and wp_after <= 60.0 and win_drop >= 14.0) or (
        cp_before_pov >= 8400.0 and cp_after_pov < 500.0 and win_drop >= 12.0
    ):
        return _pack("miss", "Missed winning punishment / forced mate", {"in_book": False})

    # 7. INACCURACY (?!) / MISTAKE (?) / BLUNDER (??)
    if win_drop <= 11.5:
        return _pack("inaccuracy", "Small inaccuracy", {"in_book": False})
    if win_drop <= 20.0:
        return _pack("mistake", "Mistake costing clear advantage", {"in_book": False})
    return _pack("blunder", "Blunder losing major advantage", {"in_book": False})


def classify_full_game(moves_records, opening_fen_index=None, player_elo=1200):
    results = []
    in_book = True
    prev_mistake = False

    w_accs, b_accs = [], []
    w_wps, b_wps = [], []
    w_cpls, b_cpls = [], []
    phases = {"wO": [], "bO": [], "wM": [], "bM": [], "wE": [], "bE": []}

    keys_order = ["book", "brilliant", "great", "best", "excellent", "good", "forced", "inaccuracy", "mistake", "miss", "blunder"]
    counts = {"w": {k: 0 for k in keys_order}, "b": {k: 0 for k in keys_order}}

    for idx, rec in enumerate(moves_records):
        ply = idx + 1
        b = chess.Board(rec["fen_before"])
        mv = chess.Move.from_uci(rec["move_uci"])
        is_w = (b.turn == chess.WHITE)
        side = "w" if is_w else "b"

        cp_b = rec.get("cp_before", 0)
        cp_a = rec.get("cp_after", cp_b)
        best_u = rec.get("best_uci", "")
        sec_cp = rec.get("second_cp", None)

        cls = classify_move_chesscom(
            board_before=b,
            move=mv,
            cp_before_white=cp_b,
            cp_after_white=cp_a,
            best_move_uci=best_u,
            second_best_cp_white=sec_cp,
            prev_move_was_mistake=prev_mistake,
            opening_fen_index=opening_fen_index,
            in_book_so_far=in_book,
            player_elo=player_elo,
            ply_number=ply,
            shallow_cp_white=rec.get("shallow_cp"),
            shallow_best_uci=rec.get("shallow_best_uci"),
        )
        results.append(cls)

        in_book = bool(cls.get("in_book", False))
        prev_mistake = cls["key"] in ("mistake", "blunder", "miss")
        if cls["key"] in counts[side]:
            counts[side][cls["key"]] += 1

        cpl = max(0, (cp_b - cp_a) if is_w else (cp_a - cp_b))
        cpl = min(800, cpl)
        wp_now = pov_win_prob(cp_a, is_w)
        if is_w:
            w_accs.append(cls["move_acc"])
            w_wps.append(wp_now)
            w_cpls.append(cpl)
        else:
            b_accs.append(cls["move_acc"])
            b_wps.append(wp_now)
            b_cpls.append(cpl)

        if ply <= 20:
            phases[side + "O"].append(cpl)
        elif ply <= 56:
            phases[side + "M"].append(cpl)
        else:
            phases[side + "E"].append(cpl)

    w_acc = lichess_game_accuracy(w_accs, w_wps)
    b_acc = lichess_game_accuracy(b_accs, b_wps)
    w_acpl = int(round(sum(w_cpls) / float(len(w_cpls)))) if w_cpls else 0
    b_acpl = int(round(sum(b_cpls) / float(len(b_cpls)))) if b_cpls else 0

    def _pg(arr):
        return phase_grade(sum(arr) / float(len(arr))) if arr else "--"

    return {
        "moves": results,
        "summary": {
            "white": {
                "accuracy": w_acc, "acpl": w_acpl,
                "est_elo": estimate_performance_elo(w_acc, w_acpl),
                "opening_grade": _pg(phases["wO"]),
                "middle_grade": _pg(phases["wM"]),
                "endgame_grade": _pg(phases["wE"]),
                "counts": counts["w"],
            },
            "black": {
                "accuracy": b_acc, "acpl": b_acpl,
                "est_elo": estimate_performance_elo(b_acc, b_acpl),
                "opening_grade": _pg(phases["bO"]),
                "middle_grade": _pg(phases["bM"]),
                "endgame_grade": _pg(phases["bE"]),
                "counts": counts["b"],
            },
        },
    }
