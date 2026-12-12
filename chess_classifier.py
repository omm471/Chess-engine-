"""
Johnny Chess — Full Multi-Algorithm Move Classifier & Coach Reasoning Engine (v4)
Combines:
  1. Chess.com + Dash1971 open-brilly-finder : Pin/X-Ray-Aware SEE, Active Sacrifices,
     Counter-Attack Ignored-Threat Sacrifices (18... Rf8!!), Tactical Fork/Mate Refutation
     Sacrifices (22... Bg3!!, 32... Qf3+!!), Check-Block Guard (27... Rf6), Pawn-Promo Guard
  2. Full Tactical Motif & Coach Reasoning   : Forks, Royal Forks, Absolute & Relative Pins,
     Skewers, Discovered Attacks/Checks, Double Checks, Tempo Gains, Free Piece/Pawn Captures,
     Castling/King Safety, Avoids Checkmate, Sacrifice Refutation Simulator ("If White takes
     with fxg3, Qxg3+ forks the king and rook" / "If White takes with gxf3, Rxh2# is checkmate")
  3. Chessis ("chess.ez") + WintrCat         : Horizon Depth-Jump (Genius), Sharp/Great (!),
     Miss (x), Forced (->), Full 11-Class Review
  4. Lichess (lila)                          : Expected Points (Win%) + Volatility-Weighted Accuracy

Python 3.7+ compatible | 1GB RAM / 32-bit PC safe (<2ms per move)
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

PIECE_NAMES = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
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
        "key": "excellent", "label": "Excellent", "symbol": "👍", "color": "#81b64c", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="#fff"><path d="M2 20h4V10H2v10zm20-9c0-1.1-.9-2-2-2h-6.3l.95-4.57.03-.32c0-.41-.17-.79-.44-1.06L13.17 2 7.59 7.59C7.22 7.95 7 8.45 7 9v9c0 1.1.9 2 2 2h9c.83 0 1.54-.5 1.84-1.22l2.02-4.72c.09-.23.14-.47.14-.73v-2.33z"/></svg>'
    },
    "good": {
        "key": "good", "label": "Good", "symbol": "✓", "color": "#96af8b", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 13 9.5 18.5 20 6.5"/></svg>'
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
    ["B23", "Sicilian: Closed", "e4 c5 Nc3 Nc6"],
    ["B30", "Sicilian: Old Sicilian", "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4"],
    ["B33", "Sicilian Defense: Lasker-Pelikan Variation", "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 e5 Ndb5 d6 Bg5 a6 Na3"],
    ["B50", "Sicilian: Bowdler Attack", "e4 c5 Bc4 e6 Nc3 Nc6"],
    ["C00", "French Defense", "e4 e6 d4 d5"],
    ["C02", "French Defense: Advance Variation", "e4 e6 d4 d5 e5 c5 c3 Nc6 Nf3"],
    ["C20", "King's Pawn: Open Game", "e4 e5"],
    ["C21", "Center Game", "e4 e5 d4 exd4"],
    ["C41", "Philidor Defense", "e4 e5 Nf3 d6 d4"],
    ["C42", "Petrov's Defense", "e4 e5 Nf3 Nf6 Nxe5 d6 Nf3 Nxe4"],
    ["C44", "Scotch Game", "e4 e5 Nf3 Nc6 d4 exd4 Nxd4"],
    ["C50", "Italian Game", "e4 e5 Nf3 Nc6 Bc4 Bc5"],
    ["C55", "Two Knights Defense", "e4 e5 Nf3 Nc6 Bc4 Nf6"],
    ["C60", "Ruy Lopez", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1"],
    ["D00", "Queen's Pawn: Mason Variation", "d4 d5 Bf4"],
    ["D02", "London System", "d4 d5 Bf4 Nf6 e3 c5 c3"],
    ["D06", "Queen's Gambit", "d4 d5 c4 e6 Nc3 Nf6"],
    ["D20", "Queen's Gambit Accepted", "d4 d5 c4 dxc4"],
    ["D30", "Queen's Gambit Declined", "d4 d5 c4 e6"],
    ["E60", "King's Indian Defense", "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6"],
]


# ============================================================================
# EXPECTED POINTS (WIN%) & LICHESS VOLATILITY-WEIGHTED ACCURACY
# ============================================================================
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
# PIN & X-RAY AWARE STATIC EXCHANGE EVALUATION (SEE)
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
    """
    Full legal-move SEE (naturally respects absolute pins AND reveals x-ray battery
    attackers/defenders as each capturing piece is pushed on `sim`).
    Returns net material gain in pawn points for `board_after_move.turn`.
    """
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


# ============================================================================
# TACTICAL MOTIF & CONCEPT DETECTOR (FORK, PIN, SKEWER, DISCOVERY, TEMPO, REFUTATION)
# ============================================================================
_ROOK_DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1)]
_BISHOP_DIRS = [(1, 1), (1, -1), (-1, 1), (-1, -1)]


def _ray_scan_from(board, sq, dr, df):
    """Yield (square, piece) along a ray starting from `sq` in direction (dr, df)."""
    r = chess.square_rank(sq) + dr
    f = chess.square_file(sq) + df
    while 0 <= r < 8 and 0 <= f < 8:
        s = chess.square(f, r)
        p = board.piece_at(s)
        if p is not None:
            yield s, p
        r += dr
        f += df


def _detect_fork_at_square(board_after, attacker_sq, mover_color):
    """
    Detect if the piece at `attacker_sq` (belonging to `mover_color`) forks 2+ valuable
    enemy pieces (King, Queen, Rook, or undefended/higher-value minor pieces).
    Returns dict or None: {"type": "royal_fork"|"fork", "targets": [("king","g1"), ("rook","f4")]}
    """
    piece = board_after.piece_at(attacker_sq)
    if piece is None or piece.color != mover_color:
        return None
    opp = not mover_color
    my_val = PIECE_VALUES.get(piece.piece_type, 1)

    targets = []
    for sq in board_after.attacks(attacker_sq):
        tp = board_after.piece_at(sq)
        if tp is None or tp.color != opp:
            continue
        t_val = PIECE_VALUES.get(tp.piece_type, 0)
        if tp.piece_type == chess.PAWN:
            continue
        # Valuable fork target if: King, higher value than attacker, or undefended N/B/R/Q
        is_defended = board_after.is_attacked_by(opp, sq)
        if tp.piece_type == chess.KING or t_val > my_val or (not is_defended and t_val >= 3):
            targets.append((t_val, PIECE_NAMES[tp.piece_type], chess.square_name(sq)))

    if len(targets) >= 2:
        targets.sort(key=lambda x: x[0], reverse=True)
        top2 = [(t[1], t[2]) for t in targets[:2]]
        has_k = any(t[0] == 100 for t in targets)
        has_q = any(t[0] == 9 for t in targets)
        ftype = "royal_fork" if (has_k and has_q) else "fork"
        return {"type": ftype, "targets": top2}
    return None


def _detect_pins_and_skewers(board_after, slider_sq, mover_color):
    """Detect Absolute Pin (to King), Relative Pin (to Q/R), and Skewer created by slider at `slider_sq`."""
    piece = board_after.piece_at(slider_sq)
    if piece is None or piece.color != mover_color:
        return []
    if piece.piece_type == chess.ROOK:
        dirs = _ROOK_DIRS
    elif piece.piece_type == chess.BISHOP:
        dirs = _BISHOP_DIRS
    elif piece.piece_type == chess.QUEEN:
        dirs = _ROOK_DIRS + _BISHOP_DIRS
    else:
        return []

    opp = not mover_color
    found = []
    for dr, df in dirs:
        hit = []
        for s, p in _ray_scan_from(board_after, slider_sq, dr, df):
            hit.append((s, p))
            if len(hit) == 2:
                break
        if len(hit) < 2:
            continue
        (s1, p1), (s2, p2) = hit[0], hit[1]
        if p1.color != opp or p2.color != opp:
            continue
        v1 = PIECE_VALUES.get(p1.piece_type, 0)
        v2 = PIECE_VALUES.get(p2.piece_type, 0)
        if p2.piece_type == chess.KING and p1.piece_type != chess.PAWN:
            found.append({
                "type": "absolute_pin",
                "text": "Pins the %s on %s to the king" % (PIECE_NAMES[p1.piece_type], chess.square_name(s1))
            })
        elif v2 >= 5 and v2 > v1 and p1.piece_type != chess.PAWN:
            found.append({
                "type": "relative_pin",
                "text": "Pins the %s on %s to the %s on %s" % (
                    PIECE_NAMES[p1.piece_type], chess.square_name(s1),
                    PIECE_NAMES[p2.piece_type], chess.square_name(s2)
                )
            })
        elif v1 >= 5 and v2 >= 3 and v1 > v2:
            found.append({
                "type": "skewer",
                "text": "Skewers the %s on %s and %s on %s" % (
                    PIECE_NAMES[p1.piece_type], chess.square_name(s1),
                    PIECE_NAMES[p2.piece_type], chess.square_name(s2)
                )
            })
    return found


def _detect_discovered_attack(board_before, board_after, move, mover_color):
    """Detect if vacating `move.from_square` uncovered a friendly slider attack on enemy King/Queen/Rook."""
    opp = not mover_color
    opp_king_sq = board_after.king(opp)
    if board_after.is_check():
        checkers = board_after.checkers()
        if len(checkers) >= 2:
            return {"type": "double_check", "text": "Delivers a devastating double check"}
        if checkers and (move.to_square not in checkers):
            return {"type": "discovered_check", "text": "Unleashes a discovered check"}

    # Check non-check discovered attacks on enemy Queen or Rook
    for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP):
        for s_sq in board_after.pieces(pt, mover_color):
            if s_sq == move.to_square:
                continue
            new_atks = board_after.attacks(s_sq) - board_before.attacks(s_sq)
            for t_sq in new_atks:
                tp = board_after.piece_at(t_sq)
                if tp and tp.color == opp and tp.piece_type in (chess.QUEEN, chess.ROOK):
                    if t_sq != opp_king_sq:
                        return {
                            "type": "discovered_attack",
                            "text": "Discovered attack on the %s on %s" % (PIECE_NAMES[tp.piece_type], chess.square_name(t_sq))
                        }
    return None


def _detect_tempo_attack(board_after, move, mover_color):
    """Detect if `move` directly attacks an enemy Queen or Rook (or higher-value piece) for tempo."""
    opp = not mover_color
    moved = board_after.piece_at(move.to_square)
    if moved is None:
        return None
    my_val = PIECE_VALUES.get(moved.piece_type, 1)
    best_t = None
    for t_sq in board_after.attacks(move.to_square):
        tp = board_after.piece_at(t_sq)
        if tp is None or tp.color != opp:
            continue
        t_val = PIECE_VALUES.get(tp.piece_type, 0)
        if tp.piece_type in (chess.QUEEN, chess.ROOK) and (t_val > my_val or not board_after.is_attacked_by(opp, t_sq)):
            if best_t is None or t_val > best_t[0]:
                best_t = (t_val, PIECE_NAMES[tp.piece_type], chess.square_name(t_sq))
    if best_t:
        return {
            "type": "tempo",
            "target_val": best_t[0],
            "target_name": best_t[1],
            "target_sq": best_t[2],
            "text": "Attacks the %s on %s, gaining a tempo" % (best_t[1], best_t[2])
        }
    return None


def simulate_sacrifice_refutation(board_after, sac_square, mover_color):
    """
    Simulate the opponent accepting our sacrifice on `sac_square` (e.g., 23. fxg3 after 22... Bg3!!,
    or 33. gxf3 after 32... Qf3+!!, or 19. cxd4 after 18... Rf8!!).
    Check our strongest immediate tactical refutation:
      1. Checkmate in 1 (`If White takes with gxf3, Rxh2# is checkmate`)
      2. Fork of King + Rook/Queen (`If White takes with fxg3, Qxg3+ forks the king and rook`)
      3. Winning Enemy Queen or Rook cleanly (`If White takes with cxd4, Rxf7 wins the queen`)
    Returns dict or None: {"kind": "mate"|"fork"|"win_queen"|"win_rook", "text": "..."}
    """
    opp = not mover_color
    opp_name = "White" if opp == chess.WHITE else "Black"

    # Find cheapest legal capture by opponent on `sac_square`
    cap_mv = None
    best_v = 999
    for mv in board_after.legal_moves:
        if mv.to_square != sac_square:
            continue
        p = board_after.piece_at(mv.from_square)
        if p and p.color == opp:
            v = PIECE_VALUES.get(p.piece_type, 99)
            if v < best_v:
                best_v = v
                cap_mv = mv

    if cap_mv is None:
        return None

    cap_san = board_after.san(cap_mv)
    b_taken = board_after.copy(stack=False)
    b_taken.push(cap_mv)

    # Scan our immediate tactical replies
    best_ref = None
    for reply in b_taken.legal_moves:
        reply_san = b_taken.san(reply)
        cap_target = b_taken.piece_at(reply.to_square)
        cap_val = PIECE_VALUES.get(cap_target.piece_type, 0) if cap_target else 0

        b_rep = b_taken.copy(stack=False)
        b_rep.push(reply)

        # 1. Immediate Checkmate! (e.g. gxf3 Rxh2#)
        if b_rep.is_checkmate():
            return {
                "kind": "mate",
                "text": "If %s takes with %s, %s is checkmate" % (opp_name, cap_san, reply_san)
            }

        # 2. Winning Check + Fork of King & Queen/Rook! (e.g. fxg3 Qxg3+ forks king and rook!)
        if b_rep.is_check():
            fk = _detect_fork_at_square(b_rep, reply.to_square, mover_color)
            if fk is not None:
                t1, t2 = fk["targets"][0], fk["targets"][1]
                # Ensure our forking piece isn't simply lost for free on the fork square!
                see_reply = static_exchange_eval(b_rep, reply.to_square)
                moved_p = b_rep.piece_at(reply.to_square)
                moved_v = PIECE_VALUES.get(moved_p.piece_type, 0) if moved_p else 0
                if see_reply < moved_v:
                    cand = {
                        "kind": "fork",
                        "priority": 90,
                        "text": "If %s takes with %s, %s forks the %s and %s" % (
                            opp_name, cap_san, reply_san, t1[0], t2[0]
                        )
                    }
                    if best_ref is None or cand["priority"] > best_ref["priority"]:
                        best_ref = cand

        # 3. Wins Enemy Queen cleanly (e.g. 19. cxd4 Rxf7!)
        if cap_val >= 9:
            see_reply = static_exchange_eval(b_rep, reply.to_square)
            if cap_val - see_reply >= 4:
                cand = {
                    "kind": "win_queen",
                    "priority": 95,
                    "text": "If %s takes with %s, %s wins the queen" % (opp_name, cap_san, reply_san)
                }
                if best_ref is None or cand["priority"] > best_ref["priority"]:
                    best_ref = cand

        # 4. Wins Enemy Rook cleanly
        if cap_val >= 5:
            see_reply = static_exchange_eval(b_rep, reply.to_square)
            if cap_val - see_reply >= 3:
                cand = {
                    "kind": "win_rook",
                    "priority": 70,
                    "text": "If %s takes with %s, %s wins the rook" % (opp_name, cap_san, reply_san)
                }
                if best_ref is None or cand["priority"] > best_ref["priority"]:
                    best_ref = cand

    return best_ref


def detect_piece_sacrifice(board_before, move):
    """
    Full Mute Exchange + Counter-Attack Sacrifice + Refutation detector (v4).
    """
    mover_color = board_before.turn
    orig_piece = board_before.piece_at(move.from_square)
    if orig_piece is None:
        return {
            "is_sacrifice": False, "sac_type": "none", "is_active": False,
            "net_offer": 0, "sac_piece": "", "sac_square": None,
            "creates_threat": False, "was_in_check": False, "gives_check": False,
            "refutation": None,
        }

    captured_piece = board_before.piece_at(move.to_square)
    captured_val = PIECE_VALUES.get(captured_piece.piece_type, 0) if captured_piece else 0
    if board_before.is_en_passant(move):
        captured_val = 1

    was_in_check = board_before.is_check()
    board_after = board_before.copy(stack=False)
    board_after.push(move)
    gives_check = board_after.is_check()
    tempo = _detect_tempo_attack(board_after, move, mover_color)
    creates_threat = gives_check or (tempo is not None)

    # 1. ACTIVE SACRIFICE (Moved N/B/R/Q itself offered into danger)
    if orig_piece.piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        see_on_dest = static_exchange_eval(board_after, move.to_square)
        net_sac = see_on_dest - captured_val
        if net_sac >= 2:
            ref = simulate_sacrifice_refutation(board_after, move.to_square, mover_color)
            return {
                "is_sacrifice": True,
                "sac_type": "active",
                "is_active": True,
                "net_offer": net_sac,
                "sac_piece": orig_piece.symbol().upper(),
                "sac_square": move.to_square,
                "creates_threat": creates_threat,
                "was_in_check": was_in_check,
                "gives_check": gives_check,
                "refutation": ref,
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

            sac_type = "newly_exposed" if see_before < 2 else "counter_attack"
            ref = simulate_sacrifice_refutation(board_after, sq, mover_color)
            cand = {
                "is_sacrifice": True,
                "sac_type": sac_type,
                "is_active": False,
                "net_offer": net_offer,
                "sac_piece": chess.piece_symbol(pt).upper(),
                "sac_square": sq,
                "creates_threat": creates_threat,
                "was_in_check": was_in_check,
                "gives_check": gives_check,
                "refutation": ref,
            }
            if best_leave is None or cand["net_offer"] > best_leave["net_offer"]:
                best_leave = cand

    if best_leave is not None:
        return best_leave

    return {
        "is_sacrifice": False, "sac_type": "none", "is_active": False,
        "net_offer": 0, "sac_piece": "", "sac_square": None,
        "creates_threat": creates_threat, "was_in_check": was_in_check,
        "gives_check": gives_check, "refutation": None,
    }


def build_coach_reasoning(board_before, board_after, move, sac, key, best_san, wp_before, wp_after, wp_second, cp_after_pov, second_cp_pov):
    """
    Build rich, Chessis/Chess.com-style Coach explanation sentences using real chess concepts:
      - Castles for king safety
      - Wins a free pawn/piece on <sq>
      - Blocks the check with the <piece>
      - Avoids checkmate
      - Attacks the <queen/rook> on <sq>, gaining a tempo
      - Forks / Pins / Skewers / Discovered check / Double check
      - Sacrifice refutation ("If White takes with fxg3, Qxg3+ forks the king and rook")
      - Forced mate in N
      - Better was <best_san> (on inaccuracies/mistakes/blunders)
    """
    mover_color = board_before.turn
    orig_piece = board_before.piece_at(move.from_square)
    cap_piece = board_before.piece_at(move.to_square)
    dest_name = chess.square_name(move.to_square)

    motifs = []
    parts = []

    # Forced mate count
    if board_after.is_checkmate():
        motifs.append("checkmate")
        parts.append("Checkmate!")
    elif cp_after_pov >= 8400.0:
        mate_in = max(1, int(round((10000.0 - cp_after_pov) / 100.0)))
        motifs.append("forced_mate")
        parts.append("Forced mate in %d" % mate_in)

    # Bad moves: explain what was better
    if key in ("inaccuracy", "mistake", "miss", "blunder"):
        if key == "miss":
            parts.append("Missed a winning tactical punishment")
        elif key == "blunder":
            parts.append("Major blunder losing critical advantage")
        elif key == "mistake":
            parts.append("Mistake costing clear advantage")
        else:
            parts.append("Small inaccuracy")
        if best_san:
            parts.append("Better was %s" % best_san)
        return ". ".join(parts), motifs

    # Only-good-move / Avoids checkmate prefix
    if second_cp_pov is not None and second_cp_pov <= -8000.0 and cp_after_pov > -500.0:
        motifs.append("avoids_checkmate")
        parts.append("Avoids checkmate")
    elif wp_second is not None and (wp_before - wp_second) >= 12.0 and key in ("brilliant", "great", "best"):
        motifs.append("only_good_move")
        parts.append("Only good move")

    # Castling
    if board_before.is_castling(move):
        motifs.append("king_safety")
        parts.append("Castles for king safety")

    # Blocking a check
    if board_before.is_check() and orig_piece and orig_piece.piece_type != chess.KING and not cap_piece:
        motifs.append("check_block")
        parts.append("Blocks the check with the %s" % PIECE_NAMES[orig_piece.piece_type])

    # Winning a free piece / pawn
    if cap_piece is not None or board_before.is_en_passant(move):
        cap_name = "pawn" if board_before.is_en_passant(move) else PIECE_NAMES[cap_piece.piece_type]
        cap_val = 1 if board_before.is_en_passant(move) else PIECE_VALUES.get(cap_piece.piece_type, 1)
        see_loss = static_exchange_eval(board_after, move.to_square)
        if see_loss == 0:
            motifs.append("free_capture")
            parts.append("Wins a free %s on %s" % (cap_name, dest_name))
        elif cap_val - see_loss >= 2:
            motifs.append("material_gain")
            parts.append("Wins material on %s" % dest_name)

    # Discovered check / Double check / Discovered attack
    disc = _detect_discovered_attack(board_before, board_after, move, mover_color)
    if disc:
        motifs.append(disc["type"])
        parts.append(disc["text"])

    # Direct Fork
    fk = _detect_fork_at_square(board_after, move.to_square, mover_color)
    if fk:
        motifs.append(fk["type"])
        t1, t2 = fk["targets"][0], fk["targets"][1]
        parts.append("Forks the %s on %s and %s on %s" % (t1[0], t1[1], t2[0], t2[1]))

    # Pins & Skewers
    pins = _detect_pins_and_skewers(board_after, move.to_square, mover_color)
    if pins:
        motifs.append(pins[0]["type"])
        parts.append(pins[0]["text"])

    # Tempo Attack on Queen / Rook
    tempo = _detect_tempo_attack(board_after, move, mover_color)
    if tempo and not fk:
        motifs.append("tempo")
        parts.append(tempo["text"])

    # Sacrifice Refutation Explanation (e.g., "If White takes with fxg3, Qxg3+ forks the king and rook")
    if sac and sac.get("is_sacrifice") and sac.get("refutation"):
        motifs.append("sacrifice_refutation")
        parts.append(sac["refutation"]["text"])

    if not parts:
        if key == "brilliant":
            parts.append("Brilliant %s sacrifice keeping a winning attack" % (sac.get("sac_piece") or "piece"))
        elif key == "great":
            parts.append("Critical sharp move holding the advantage")
        elif key == "best":
            parts.append("Best engine move")
        elif key == "excellent":
            parts.append("Strong accurate move")
        else:
            parts.append("Solid developing move")

    # Join cleanly without repetitive punctuation
    cleaned = []
    for p in parts:
        p_s = p.strip().rstrip(".")
        if p_s and p_s not in cleaned:
            cleaned.append(p_s)
    return ". ".join(cleaned), motifs


# ============================================================================
# MASTER MULTI-ALGORITHM CLASSIFIER (v4)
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
    second_cp_pov = pov_cp(second_best_cp_white, mover_is_white) if second_best_cp_white is not None else None
    win_drop = max(0.0, wp_before - wp_after)
    cpl_loss = max(0.0, cp_before_pov - cp_after_pov)
    move_acc = lichess_move_accuracy(wp_before, wp_after)

    best_san = ""
    if best_move_uci:
        try:
            best_san = board_before.san(chess.Move.from_uci(best_move_uci))
        except Exception:
            best_san = ""

    def _pack(key, sac_obj=None, custom_reason=None, extra=None):
        res = dict(BADGE_META[key])
        res["win_drop"] = round(win_drop, 1)
        res["move_acc"] = move_acc
        if custom_reason is not None:
            res["reason"] = custom_reason
            res["motifs"] = []
        else:
            r_txt, r_motifs = build_coach_reasoning(
                board_before, board_after, move, sac_obj, key, best_san,
                wp_before, wp_after, wp_second, cp_after_pov, second_cp_pov
            )
            res["reason"] = r_txt
            res["motifs"] = r_motifs
        if extra:
            res.update(extra)
        return res

    # 1. BOOK CHECK FIRST (Transposition-safe FEN lookup — never overwritten!)
    wp_second = pov_win_prob(second_best_cp_white, mover_is_white) if second_best_cp_white is not None else None
    if (in_book_so_far or ply_number <= 12) and ply_number <= 24 and opening_fen_index:
        after_key = _board_fen_key(board_after)
        if after_key in opening_fen_index:
            eco, op_name = opening_fen_index[after_key]
            return _pack("book", custom_reason="Opening theory: %s" % op_name, extra={
                "opening": "%s: %s" % (eco, op_name),
                "in_book": True,
                "move_acc": 100.0,
                "win_drop": 0.0,
            })

    # 2. FORCED MOVE CHECK (Only 1 legal move)
    if board_before.legal_moves.count() == 1:
        return _pack("forced", custom_reason="Only legal move in the position", extra={"in_book": False, "move_acc": 100.0})

    is_exact_best = bool(best_move_uci and move.uci() == best_move_uci)
    mpv_gap = (wp_before - wp_second) if wp_second is not None else 0.0

    elo_clamped = max(400, min(2200, int(player_elo or 1200)))
    generosity = (2200.0 - elo_clamped) / 1800.0

    my_mat = _count_material(board_before, board_before.turn)
    opp_mat = _count_material(board_before, not board_before.turn)
    mat_ahead = my_mat - opp_mat

    is_forced_mate_after = (cp_after_pov >= 8400.0) and (not board_after.is_checkmate())
    sac = detect_piece_sacrifice(board_before, move)
    has_concrete_refutation = bool(sac.get("refutation") and sac["refutation"].get("kind") in ("mate", "fork", "win_queen"))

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

        # Strict guard against passive check-blocks like 27... Rf6 (blocking check with R against N/B)
        is_passive_check_block = (
            sac["was_in_check"]
            and sac["net_offer"] <= 2
            and not sac["gives_check"]
            and not has_concrete_refutation
        )

        # CASE 3A: Forced-Mate Active Sacrifice (e.g. 32... Qf3+!! -> gxf3 Rxh2#, or Qg8+!!)
        if sac["is_active"] and is_forced_mate_after and (is_exact_best or win_drop <= 0.5) and not is_passive_check_block:
            if (sac["gives_check"] or sac["net_offer"] >= 3 or has_concrete_refutation) and not sac["was_in_check"]:
                return _pack("brilliant", sac_obj=sac, extra={"in_book": False, "is_genius": True, "sac_piece": sac["sac_piece"]})

        # CASE 3B: Concrete Tactical Refutation Sacrifice (e.g. 22... Bg3!! -> fxg3 Qxg3+ forks K+R!)
        # Awarded even when already ahead (-9.64) because sacrificing a piece into a Fork/Mate/Queen-Win
        # is a textbook tactical brilliance!
        if sac["is_active"] and has_concrete_refutation and is_top_quality and not_losing_after and not is_passive_check_block:
            if mat_ahead < 10:
                return _pack("brilliant", sac_obj=sac, extra={"in_book": False, "is_genius": True, "sac_piece": sac["sac_piece"]})

        # CASE 3C: Standard Chess.com / Open-Brilly-Finder Active & Counter-Attack Sacrifices
        if is_top_quality and not_losing_after and sac["is_sacrifice"] and not is_passive_check_block:
            trivial_mopup = (mat_ahead >= 8 and (wp_second is None or wp_second >= 80.0))
            if not trivial_mopup:
                if sac["sac_type"] == "active" and not_already_crushing:
                    return _pack("brilliant", sac_obj=sac, extra={"in_book": False, "is_genius": depth_jump_genius, "sac_piece": sac["sac_piece"]})
                elif sac["sac_type"] == "newly_exposed" and not_already_crushing:
                    if mpv_gap >= 10.0 or has_concrete_refutation or (generosity >= 0.6 and sac["net_offer"] >= 3):
                        return _pack("brilliant", sac_obj=sac, extra={"in_book": False, "is_genius": depth_jump_genius, "sac_piece": sac["sac_piece"]})
                elif sac["sac_type"] == "counter_attack":
                    # Counter-attack ignoring a threat (e.g. 18... Rf8!! ignoring cxd4 to attack Qf7!)
                    # Works BOTH when MultiPV-2 gap is clear AND when concrete refutation proves cxd4 loses the Queen!
                    if (is_exact_best or win_drop <= 1.2) and sac["creates_threat"]:
                        if (mpv_gap >= 8.5 and not_already_crushing) or has_concrete_refutation or depth_jump_genius:
                            return _pack("brilliant", sac_obj=sac, extra={"in_book": False, "is_genius": True, "sac_piece": sac["sac_piece"]})

        # CASE 3D: Pure Chessis Horizon Depth-Jump
        if is_top_quality and not_losing_after and not_already_crushing and depth_jump_genius and mpv_gap >= 14.0:
            return _pack("brilliant", sac_obj=sac, extra={"in_book": False, "is_genius": True})

    # 4. GREAT / SHARP MOVE (!) — Critical only-good-move in position
    if is_exact_best or win_drop <= 1.0:
        great_gap_req = 15.0 - (4.0 * generosity)
        avoids_mate = (second_cp_pov is not None and second_cp_pov <= -8000.0 and cp_after_pov > -500.0)
        if avoids_mate or (wp_second is not None and mpv_gap >= great_gap_req and wp_after >= 35.0 and wp_second < 86.0):
            return _pack("great", sac_obj=sac, extra={"in_book": False})

    # 5. BEST / EXCELLENT / GOOD
    # Secondary CPL guard: even when already down -4 to -6, throwing away >= 130cp vs best move is an Inaccuracy, not Best!
    lost_meaningful_cp = (not is_exact_best) and (cpl_loss >= 120.0) and (abs(cp_before_pov) < 1200.0)
    if (is_exact_best or win_drop <= 1.0) and not lost_meaningful_cp:
        return _pack("best", sac_obj=sac, extra={"in_book": False})
    if win_drop <= 3.0 and not lost_meaningful_cp:
        return _pack("excellent", sac_obj=sac, extra={"in_book": False})
    if win_drop <= 6.5 and not lost_meaningful_cp:
        return _pack("good", sac_obj=sac, extra={"in_book": False})

    # 6. MISS (✕)
    if (prev_move_was_mistake and wp_before >= 72.0 and wp_after <= 60.0 and win_drop >= 14.0) or (
        cp_before_pov >= 8400.0 and cp_after_pov < 500.0 and win_drop >= 12.0
    ):
        return _pack("miss", sac_obj=sac, extra={"in_book": False})

    # 7. INACCURACY (?!) / MISTAKE (?) / BLUNDER (??)
    if win_drop <= 11.5:
        return _pack("inaccuracy", sac_obj=sac, extra={"in_book": False})
    if win_drop <= 20.0:
        return _pack("mistake", sac_obj=sac, extra={"in_book": False})
    return _pack("blunder", sac_obj=sac, extra={"in_book": False})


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
