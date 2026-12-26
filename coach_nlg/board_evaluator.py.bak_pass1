# -*- coding: utf-8 -*-
"""Johnny Chess board evaluator (Pass 1): position features and causal line diff.

Python 3.7+ and python-chess; chess_classifier.py is used when present.
evaluate() returns every feature; facts() feeds chess_coach_nlg.py.
"""
import time

import chess

try:
    import chess_classifier as cc
except Exception:
    cc = None

N = chess.square_name
FL = "abcdefgh"
VAL = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}
DIAG = ((1, 1), (1, -1), (-1, 1), (-1, -1))
CORE = (chess.D4, chess.E4, chess.D5, chess.E5)
WIDE = tuple(r * 8 + f for r in range(2, 6) for f in range(2, 6) if r * 8 + f not in CORE)


# ---------------------------------------------------------------- helpers
def rel(s, c):
    """Rank 0..7 counted from color c's own side."""
    return s >> 3 if c else 7 - (s >> 3)


def shade(s):
    return ((s & 7) + (s >> 3)) % 2  # 1 = light square


def ray(s, df, dr):
    f, r = (s & 7) + df, (s >> 3) + dr
    while 0 <= f < 8 and 0 <= r < 8:
        yield r * 8 + f
        f, r = f + df, r + dr


def pcs(b, c, *types):
    return [s for t in types for s in b.pieces(t, c)]


def names(squares):
    return [N(s) for s in sorted(squares)]


def files_around(s):
    return range(max(0, (s & 7) - 1), min(7, (s & 7) + 1) + 1)


def after_move(b, m):
    a = b.copy(stack=False)
    a.push(m)
    return a


def material(b, c):
    return sum(VAL[t] * (len(b.pieces(t, c)) - len(b.pieces(t, not c))) for t in range(1, 6))


def has_pair(b, c):
    return len({shade(s) for s in b.pieces(chess.BISHOP, c)}) == 2


def see(b, s):
    """Material the side to move wins by capturing on s."""
    if cc:
        return cc.static_exchange_eval(b, s)
    caps = [VAL[b.piece_type_at(m.from_square)] for m in b.legal_moves if m.to_square == s]
    if not caps or not b.piece_type_at(s):
        return 0
    v = VAL[b.piece_type_at(s)]
    return v - min(caps) if b.is_attacked_by(not b.turn, s) else v


def motifs(b, m):
    return [x["id"] for x in cc.detect_tactical_motifs(b, m)] if cc else []


def file_state(b, f, c):
    """For color c: 'closed' (own pawn there), 'half_open' or 'open'."""
    if b.pieces_mask(chess.PAWN, c) & chess.BB_FILES[f]:
        return "closed"
    return "half_open" if b.pieces_mask(chess.PAWN, not c) & chess.BB_FILES[f] else "open"


def pawn_can_hit(b, s, c):
    """Can a pawn of color c still ever attack square s?"""
    return any(abs((p & 7) - (s & 7)) == 1 and rel(p, c) < rel(s, c) for p in b.pieces(chess.PAWN, c))


# ------------------------------------------------- 1. king safety, prophylaxis
def king_files(b, c):
    """State of the files on and beside c's king, and enemy rooks/queens on them."""
    k, out = b.king(c), []
    for f in files_around(k):
        heavy = [s for s in pcs(b, not c, 4, 5) if s & 7 == f]
        if file_state(b, f, not c) == "closed":
            heavy = []
        blockers = []
        if heavy:
            near = min(heavy, key=lambda s: abs((s >> 3) - (k >> 3)))
            lo, hi = sorted((near >> 3, k >> 3))
            blockers = [N(r * 8 + f) for r in range(lo + 1, hi) if b.piece_at(r * 8 + f)]
        out.append({"file": FL[f], "on_king": f == (k & 7), "state": file_state(b, f, c),
                    "attackers": names(heavy), "blockers": blockers,
                    "battery": any(y in b.attacks(x) for x in heavy for y in heavy if x != y)})
    return out


def diagonals(b, c):
    """Enemy bishop/queen diagonals reaching the king or its shield through <= 1 piece."""
    k, step = b.king(c), 8 if c else -8
    targets = {k} | {t for t in (k + step - 1, k + step, k + step + 1)
                     if 0 <= t < 64 and abs((t & 7) - (k & 7)) <= 1}
    out = []
    for s in pcs(b, not c, 3, 5):
        for df, dr in DIAG:
            blockers = []
            for t in ray(s, df, dr):
                if t in targets:
                    ends = sorted(((list(ray(s, -df, -dr)) or [s])[-1], (list(ray(s, df, dr)) or [s])[-1]),
                                  key=lambda x: x & 7)
                    out.append({"from": N(s), "hits": N(t), "on_king": t == k,
                                "diagonal": "%s-%s" % (N(ends[0]), N(ends[1])), "blockers": names(blockers)})
                if b.piece_at(t):
                    blockers.append(t)
                    if len(blockers) > 1:
                        break
    return out


def shield(b, c):
    k = b.king(c)
    out = {"intact": [], "pushed": [], "missing_files": []}
    for f in files_around(k):
        ahead = [p for p in b.pieces(chess.PAWN, c) if p & 7 == f and rel(p, c) > rel(k, c)]
        if not ahead:
            out["missing_files"].append(FL[f])
            continue
        p = min(ahead, key=lambda s: rel(s, c))
        out["intact" if rel(p, c) - rel(k, c) == 1 else "pushed"].append(N(p))
    return out


def king_safety(b, c):
    k = b.king(c)
    ring = [s for s in range(64) if chess.square_distance(s, k) == 1]
    front = [s for s in ring if rel(s, c) == rel(k, c) + 1]
    attackers = set()
    for s in ring:
        attackers.update(b.attackers(not c, s))
    r = {"king": N(k), "files": king_files(b, c), "diagonals": diagonals(b, c), "shield": shield(b, c),
         "holes": names(s for s in front if b.piece_type_at(s) != chess.PAWN and not pawn_can_hit(b, s, c)),
         "luft": rel(k, c) > 0 or any(b.color_at(s) != c and not b.is_attacked_by(not c, s) for s in front),
         "ring_attackers": names(attackers)}
    r["danger"] = (sum(2 * len(x["attackers"]) + (x["state"] != "closed") for x in r["files"])
                   + 2 * sum(x["on_king"] for x in r["diagonals"]) + len(r["shield"]["missing_files"])
                   + len(attackers) + (not r["luft"]))
    return r


def prophylaxis(b, best):
    """What the best move takes away from the opponent."""
    c, a = b.turn, after_move(b, best)
    s0, s1 = king_safety(b, c), king_safety(a, c)

    def on_files(r):
        return {(x["file"], s) for x in r["files"] if x["on_king"] for s in x["attackers"]}

    def on_diags(r):
        return {(x["from"], x["diagonal"]) for x in r["diagonals"] if x["on_king"]}

    denied, breaks = [], []
    if b.piece_type_at(best.from_square) == chess.PAWN:
        for t in a.attacks(best.to_square):
            if b.color_at(t) is None and not any(b.piece_type_at(x) == 1 for x in b.attackers(c, t)):
                denied += [chess.piece_symbol(b.piece_type_at(e)).upper() + N(t)
                           for e in b.attackers(not c, t) if b.piece_type_at(e) in (2, 3, 5)]
    for p in b.pieces(chess.PAWN, not c):
        t = p + (-8 if c else 8)
        if (0 <= t < 64 and not b.piece_at(t) and len(a.attackers(c, t)) > len(b.attackers(c, t))
                and len(a.attackers(c, t)) >= len(a.attackers(not c, t))):
            breaks.append(N(t))
    defended = [N(p) for p in a.pieces(chess.PAWN, c)
                if p != best.to_square and len(a.attackers(c, p)) > len(b.attackers(c, p))
                and ((p & 7) in (0, 7) or b.is_attacked_by(not c, p))]
    return {"left_files": sorted(on_files(s0) - on_files(s1)),
            "left_diagonals": sorted(on_diags(s0) - on_diags(s1)),
            "new_defenders": defended, "denied_squares": denied, "guarded_breaks": breaks,
            "danger_change": s1["danger"] - s0["danger"]}


# ---------------------------------------------------------- 2. pawn structure
def passed_squares(b, c):
    ps, es = list(b.pieces(chess.PAWN, c)), list(b.pieces(chess.PAWN, not c))
    return [p for p in ps
            if not any(abs((q & 7) - (p & 7)) <= 1 and rel(q, c) > rel(p, c) for q in es)
            and not any(q & 7 == p & 7 and rel(q, c) > rel(p, c) for q in ps)]


def central_breaks(b, c):
    """Pawn pushes to c4-f5 that make contact with an enemy pawn."""
    step, out, es = 8 if c else -8, [], list(b.pieces(chess.PAWN, not c))
    for p in b.pieces(chess.PAWN, c):
        z = p + step
        for _ in range(2 if rel(p, c) == 1 else 1):
            if not 0 <= z < 64 or b.piece_at(z):
                break
            if 2 <= (z & 7) <= 5 and 3 <= (z >> 3) <= 4 and any(
                    abs((q & 7) - (z & 7)) == 1 and rel(q, c) == rel(z, c) + 1 for q in es):
                out.append(N(z))
            z += step
    return out


def pawn_structure(b, c):
    ps, es = list(b.pieces(chess.PAWN, c)), list(b.pieces(chess.PAWN, not c))
    files = [p & 7 for p in ps]
    near = {p: [q for q in ps if abs((q & 7) - (p & 7)) == 1] for p in ps}
    support = {p: [q for q in near[p] if rel(q, c) == rel(p, c) - 1] for p in ps}
    passed = passed_squares(b, c)
    chains = []
    for base in ps:
        if support[base] or not any(base in v for v in support.values()):
            continue
        chain = [base]
        for x in chain:  # the list grows while we walk up the chain
            chain += [p for p, v in support.items() if x in v and p not in chain]
        chains.append({"base": N(base), "pawns": names(chain)})
    used, ek, others = sorted(set(files)), b.king(not c), ps + es
    return {
        "isolated": names(p for p in ps if not near[p]),
        "doubled": names(p for p in ps if files.count(p & 7) > 1),
        "backward": names(p for p in ps if near[p] and all(rel(q, c) > rel(p, c) for q in near[p])
                          and any(b.piece_type_at(x) == 1 for x in b.attackers(not c, p + (8 if c else -8)))),
        "hanging": ["%s-%s" % (N(p), N(q)) for p in ps for q in ps
                    if (q & 7) - (p & 7) == 1 and p >> 3 == q >> 3 and rel(p, c) >= 3
                    and not any((x & 7) in ((p & 7) - 1, (q & 7) + 1) for x in ps)
                    and not any((x & 7) in (p & 7, q & 7) for x in es)],
        "islands": sum(1 for i, f in enumerate(used) if i == 0 or f - used[i - 1] > 1),
        "chains": chains,
        "passed": names(passed),
        "protected_passed": names(p for p in passed if support[p]),
        "connected_passed": names(p for p in passed if any(abs((q & 7) - (p & 7)) == 1 for q in passed)),
        "outside_passed": names(p for p in passed if len(others) > 1
                                and min(abs((q & 7) - (p & 7)) for q in others if q != p) >= 3),
        "storm": names(p for p in ps if (ek & 7) not in (3, 4) and abs((p & 7) - (ek & 7)) <= 1
                       and rel(p, c) >= 3),
        "central_breaks": central_breaks(b, c),
    }


# ----------------------------------------------------------- 3. piece quality
def mobility(b, s):
    """Safe destinations of the piece on s."""
    p, n = b.piece_at(s), 0
    for t in b.attacks(s):
        if b.color_at(t) == p.color:
            continue
        foes = b.attackers(not p.color, t)
        if foes and (len(b.attackers(p.color, t)) < 2
                     or any(0 < VAL[b.piece_type_at(x)] < VAL[p.piece_type] for x in foes)):
            continue
        n += 1
    return n


def is_outpost(b, s, c):
    return (rel(s, c) >= 4 and any(b.piece_type_at(x) == 1 for x in b.attackers(c, s))
            and not pawn_can_hit(b, s, not c))


def piece_quality(b, c):
    pawns = list(b.pieces(chess.PAWN, c))
    bishops = []
    for s in b.pieces(chess.BISHOP, c):
        same = sum(shade(p) == shade(s) for p in pawns)
        bishops.append({"square": N(s), "color": "light" if shade(s) else "dark", "own_pawns_on_color": same,
                        "quality": "bad" if same >= 4 and 2 * same > len(pawns) else "good"})
    mob = {s: mobility(b, s) for s in pcs(b, c, 2, 3, 4, 5)}
    rooks = list(b.pieces(chess.ROOK, c))
    linked = [(x, y) for x in rooks for y in rooks if x < y and y in b.attacks(x)]
    weak = [s for r in (2, 3) for f in range(2, 6) for s in [(r if c else 7 - r) * 8 + f]
            if b.piece_type_at(s) != chess.PAWN and not pawn_can_hit(b, s, c)]
    own_shades = {shade(s) for s in b.pieces(chess.BISHOP, c)}
    return {
        "bishops": bishops,
        "bishop_pair": has_pair(b, c),
        "outposts": names(s for s in b.pieces(chess.KNIGHT, c) if is_outpost(b, s, c)),
        "outpost_targets": names({t for s in b.pieces(chess.KNIGHT, c) for t in b.attacks(s)
                                  if b.color_at(t) != c and is_outpost(b, t, c)}),
        "mobility": sum(mob.values()),
        "mobility_by_square": {N(s): v for s, v in mob.items()},
        "passive": names(s for s, v in mob.items() if v <= 1),
        "trapped": names(s for s, v in mob.items() if v == 0 and b.is_attacked_by(not c, s)),
        "rook_files": {N(s): file_state(b, s & 7, c) for s in rooks if file_state(b, s & 7, c) != "closed"},
        "rooks_on_7th": names(s for s in rooks if rel(s, c) == 6),
        "connected_rooks": bool(linked),
        "doubled_rooks": any((x & 7) == (y & 7) for x, y in linked),
        "weak_squares": names(weak),
        "weak_color_complex": ["light" if k else "dark" for k in (0, 1)
                               if sum(shade(s) == k for s in weak) >= 3 and k not in own_shades],
    }


def snapshot(b, c):
    return {"king": king_safety(b, c), "pawns": pawn_structure(b, c), "pieces": piece_quality(b, c)}


def delta(s0, s1, m):
    """Change for the mover between two snapshots."""
    p0, p1 = s0["pieces"], s1["pieces"]
    a, z = p0["mobility_by_square"], p1["mobility_by_square"]
    src, dst = N(m.from_square), N(m.to_square)
    pair = {(True, True): "kept", (True, False): "lost", (False, True): "gained", (False, False): "none"}

    def new(group, key):
        return sorted(set(s1[group][key]) - set(s0[group][key]))

    return {"mobility": p1["mobility"] - p0["mobility"],
            "moved_piece_mobility": (a.get(src), z.get(dst)),
            "freed": [k for k, v in z.items() if v >= 3 and a.get(src if k == dst else k, 9) <= 1],
            "bishop_pair": pair[(p0["bishop_pair"], p1["bishop_pair"])],
            "king_danger": s1["king"]["danger"] - s0["king"]["danger"],
            "new_weak_squares": new("pieces", "weak_squares"),
            "new_isolated": new("pawns", "isolated"), "new_doubled": new("pawns", "doubled"),
            "new_passed": new("pawns", "passed")}


# ----------------------------------------------------------------- 4. opening
def undeveloped(b, c):
    return [s for t, files in ((2, (1, 6)), (3, (2, 5))) for s in b.pieces(t, c)
            if rel(s, c) == 0 and (s & 7) in files]


def center_score(b, c):
    return (sum(2 * len(b.attackers(c, s)) + 3 * (b.color_at(s) == c) for s in CORE)
            + sum(len(b.attackers(c, s)) for s in WIDE))


def opening(b, c):
    k, home = b.king(c), undeveloped(b, c)
    return {"developed": len(b.pieces(2, c)) + len(b.pieces(3, c)) - len(home),
            "undeveloped": names(home),
            "center": center_score(b, c),
            "king_stuck_in_open_center": bool(
                rel(k, c) == 0 and (k & 7) in (3, 4) and pcs(b, not c, 4, 5)
                and any(file_state(b, f, c) != "closed" for f in (3, 4)))}


def opening_move(b, m):
    c, pt = b.turn, b.piece_type_at(m.from_square)
    home = undeveloped(b, c)
    rest = [s for s in home if s != m.from_square]
    early = b.fullmove_number <= 12
    out = {"moved_twice": bool(early and pt in (2, 3) and m.from_square not in home and rest
                               and not b.is_capture(m) and not b.is_attacked_by(not c, m.from_square)),
           "early_queen": bool(early and pt == 5 and len(rest) >= 2),
           "tempo_on_queen": []}
    if early and pt == 5:
        a = after_move(b, m)
        for r in list(a.legal_moves):
            if a.piece_type_at(r.from_square) in (1, 2, 3):
                san = a.san(r)
                a.push(r)
                t = r.to_square
                if m.to_square in a.attacks(t) and (a.is_attacked_by(not c, t) or not a.is_attacked_by(c, t)):
                    out["tempo_on_queen"].append(san)
                a.pop()
    return out


# ----------------------------------------------------------------- 5. endgame
def non_pawn_material(b):
    return sum(VAL[t] * (len(b.pieces(t, True)) + len(b.pieces(t, False))) for t in (2, 3, 4, 5))


def center_distance(s):
    f, r = s & 7, s >> 3
    return max(3 - f, f - 4, 3 - r, r - 4, 0)


def unstoppable(b, p, c):
    """Rule of the square: clear path and no enemy pieces except king and pawns."""
    if pcs(b, not c, 2, 3, 4, 5) or any(b.piece_at(s) for s in ray(p, 0, 1 if c else -1)):
        return False
    queening = (56 if c else 0) + (p & 7)
    steps = min(5, 7 - rel(p, c))
    return chess.square_distance(b.king(not c), queening) - int(b.turn != c) > steps


def passer_report(b, c):
    k, ek = b.king(c), b.king(not c)
    rooks = pcs(b, c, 4) + pcs(b, not c, 4)
    return [{"square": N(p), "own_king_distance": chess.square_distance(k, p),
             "enemy_king_distance": chess.square_distance(ek, p), "unstoppable": unstoppable(b, p, c),
             "rooks_behind": [("own" if b.color_at(r) == c else "enemy", N(r)) for r in rooks
                              if (r & 7) == (p & 7) and rel(r, c) < rel(p, c) and p in b.attacks(r)]}
            for p in passed_squares(b, c)]


def cut_off(b, c):
    """Rooks of c that fence the enemy king away from c's king."""
    k, ek, out = b.king(c), b.king(not c), []
    for r in b.pieces(chess.ROOK, c):
        for line, at, mine, theirs, cross in (
                ("file", r & 7, k & 7, ek & 7, (ek >> 3) * 8 + (r & 7)),
                ("rank", r >> 3, k >> 3, ek >> 3, (r >> 3) * 8 + (ek & 7))):
            if min(mine, theirs) < at < max(mine, theirs) and cross in b.attacks(r):
                out.append({"rook": N(r), "by": line, "line": FL[at] if line == "file" else str(at + 1)})
    return out


def opposition(b):
    w, k = b.king(True), b.king(False)
    if (abs((w & 7) - (k & 7)), abs((w >> 3) - (k >> 3))) in ((0, 2), (2, 0), (2, 2)):
        return "black" if b.turn else "white"
    return None


def endgame(b, c):
    return {"is_endgame": non_pawn_material(b) <= 13,
            "king_to_center": center_distance(b.king(c)),
            "enemy_king_to_center": center_distance(b.king(not c)),
            "passers": passer_report(b, c), "enemy_passers": passer_report(b, not c),
            "cut_off": cut_off(b, c), "opposition": opposition(b), "material_balance": material(b, c)}


def simplification(b, m):
    c = b.turn
    victim = chess.PAWN if b.is_en_passant(m) else b.piece_type_at(m.to_square)
    if not victim:
        return None
    bal, kind = material(b, c), "pawn" if victim == 1 else "piece"
    trade = (VAL[victim] == VAL[b.piece_type_at(m.from_square)]
             and after_move(b, m).is_attacked_by(not c, m.to_square))
    advice = None
    if trade and bal >= 2:
        advice = "trade_pieces_when_ahead" if kind == "piece" else "keep_pawns_when_ahead"
    elif trade and bal <= -2:
        advice = "keep_pieces_when_behind" if kind == "piece" else "trade_pawns_when_behind"
    return {"captures": chess.piece_name(victim), "balance_before": bal, "is_trade": trade, "advice": advice}


# ------------------------------------------------------------- 6. causal diff
def immediate_threats(board):
    """Mates in one and winning captures for the side to move."""
    b, out, seen = board.copy(stack=False), [], set()
    for m in sorted(b.legal_moves, key=lambda x: VAL[b.piece_type_at(x.from_square)] or 10):
        if b.gives_check(m):
            b.push(m)
            mate = b.is_checkmate()
            b.pop()
            if mate:
                out.append(b.san(m))
                continue
        t = m.to_square
        if b.piece_type_at(t) and t not in seen:
            seen.add(t)
            if see(b, t) > 0:
                out.append(b.san(m))
    return out


def hung(a, c):
    """Pieces of c that the side to move can win right now."""
    return names(s for s, p in a.piece_map().items()
                 if p.color == c and p.piece_type not in (1, 6) and a.is_attacked_by(not c, s) and see(a, s) > 0)


def walk(b, moves, c):
    """Play up to 6 plies and record what happens, seen by color c."""
    a, recs, used = b.copy(stack=False), [], []
    for i, m in enumerate(list(moves)[:6]):
        if m not in a.legal_moves:
            break
        victim = chess.PAWN if a.is_en_passant(m) else a.piece_type_at(m.to_square)
        rec = {"san": a.san(m), "uci": m.uci(), "mine": a.turn == c, "check": a.gives_check(m),
               "captures": chess.piece_name(victim) if victim else None,
               "motifs": motifs(a, m) if i < 2 else []}
        a.push(m)
        rec["mate"] = a.is_checkmate()
        recs.append(rec)
        used.append(m)
    end = recs[-1] if recs else {"mate": False, "mine": False}
    return {"moves": recs, "text": b.variation_san(used),
            "material": material(a, c) - material(b, c),
            "king_danger": king_safety(a, c)["danger"] - king_safety(b, c)["danger"],
            "enemy_king_danger": king_safety(a, not c)["danger"] - king_safety(b, not c)["danger"],
            "mate_for": end["mate"] and end["mine"], "mate_against": end["mate"] and not end["mine"]}


def line_diff(b, move, best, pv, ref):
    c = b.turn
    plan = list(pv) if pv and pv[0] == best else [best]
    bad, good = walk(b, [move] + list(ref), c), walk(b, plan, c)
    a_bad, a_good = after_move(b, move), after_move(b, best)
    t_bad, t_good = immediate_threats(a_bad), immediate_threats(a_good)
    now = [] if b.is_check() else immediate_threats(after_move(b, chess.Move.null()))
    calm = {x["san"] for x in good["moves"] if not x["mine"]}
    return {"played": bad, "best": good,
            "material_swing": good["material"] - bad["material"],
            "king_safety_swing": bad["king_danger"] - good["king_danger"],
            "threats_now": now,
            "threats_allowed": [x for x in t_bad if x not in t_good],
            "threats_stopped": [x for x in now if x not in t_good],
            "counterplay": [x["san"] for x in bad["moves"]
                            if not x["mine"] and (x["captures"] or x["check"]) and x["san"] not in calm],
            "hung": hung(a_bad, c)}


def evaluate(board, move, best=None, pv=(), ref=()):
    """Every feature at once. pv starts with best; ref holds the replies to move."""
    best, c = best or move, board.turn
    if move == best and not ref:
        ref = list(pv)[1:]
    played, ideal = after_move(board, move), after_move(board, best)
    before = {"mine": snapshot(board, c), "theirs": snapshot(board, not c)}
    s_played, s_best = snapshot(played, c), snapshot(ideal, c)
    d = {"played": delta(before["mine"], s_played, move), "best": delta(before["mine"], s_best, best)}
    for key, pos in (("played", played), ("best", ideal)):
        d[key]["enemy_pair_lost"] = before["theirs"]["pieces"]["bishop_pair"] and not has_pair(pos, not c)
    return {"before": before, "played": s_played, "best": s_best, "delta": d,
            "prophylaxis": prophylaxis(board, best),
            "opening": {"mine": opening(board, c), "theirs": opening(board, not c),
                        "played": opening_move(board, move), "best": opening_move(board, best)},
            "endgame": {"before": endgame(board, c), "after_played": endgame(played, c),
                        "after_best": endgame(ideal, c), "simplify_played": simplification(board, move),
                        "simplify_best": simplification(board, best)},
            "lines": line_diff(board, move, best, pv, ref)}


# ---------------------------------------------- used by chess_coach_nlg.py
def file_pressure(board, color):
    """Enemy rook/queen on our king's file, with no pawn of its own on that file."""
    k = board.king(color)
    if k is None:
        return None
    f = chess.square_file(k)
    if any(chess.square_file(p) == f for p in board.pieces(chess.PAWN, not color)):
        return None
    heavy = list(board.pieces(chess.ROOK, not color)) + list(board.pieces(chess.QUEEN, not color))
    return next((s for s in heavy if chess.square_file(s) == f), None)


def facts(board, move, best, pv, ref, loss):
    me, proof, take = board.turn, [], None
    after = board.copy(stack=False)
    after.push(best)
    san, best_san, n = board.san(move), board.san(best), chess.square_name
    k, s = board.king(me), file_pressure(board, me)
    if s is not None and k == best.from_square and file_pressure(after, me) is None:
        fl, pc = chess.FILE_NAMES[chess.square_file(k)], chess.piece_name(board.piece_type_at(s))
        proof.append((
            "Your king on %s sits on the half-open %s-file, in the line of the %s on %s; %s steps off it." % (n(k), fl, pc, n(s), best_san),
            "Aapka king %s par half-open %s-file pe hai, %s wale %s ki line mein; %s se woh wahan se hat jaata hai." % (n(k), fl, n(s), pc, best_san)))
        take = ("King on a half-open file facing a rook or queen? Step off before you push pawns.",
                "King half-open file par rook ya queen ke saamne ho, toh pawn push se pehle side ho jao.")
    guarded = [n(p) for p in after.pieces(chess.PAWN, me)
               if p != best.to_square and chess.square_file(p) in (0, 7)
               and len(after.attackers(me, p)) > len(board.attackers(me, p))]
    if guarded:
        g = ", ".join(guarded)
        proof.append(("%s also adds a defender to %s." % (best_san, g),
                      "%s se %s ko ek extra defender bhi milta hai." % (best_san, g)))
    if move != best:
        b = board.copy(stack=False)
        for j, m in enumerate(pv):
            if m not in b.legal_moves:
                break
            if j and b.turn == me and b.san(m) == san:
                proof.append(("%s isn't cancelled: the engine's line still plays it, just later." % san,
                              "%s cancel nahi hua: engine ki line mein yeh baad mein aata hai." % san))
                break
            b.push(m)
    if move != best and loss >= 50 and ref:
        b = board.copy(stack=False)
        b.push(move)
        if ref[0] in b.legal_moves and (b.is_capture(ref[0]) or b.gives_check(ref[0])):
            line = [move]
            for m in ref[:3]:
                if m not in b.legal_moves:
                    break
                line.append(m)
                b.push(m)
            text = board.variation_san(line)
            proof.append(("Now see what %s allows: %s." % (san, text),
                          "Ab dekho %s se kya allow hota hai: %s." % (san, text)))
    return {"proof": proof, "take": take}


# ---------------------------------------------------------------- self-test
def _self_test():
    fails, times = [], []
    B, U, W = chess.Board, chess.Move.from_uci, chess.WHITE

    def check(name, ok):
        print("  %s %s" % ("OK  " if ok else "FAIL", name))
        if not ok:
            fails.append(name)

    def run(fen, move, best=None, pv=(), ref=()):
        board = B(fen)
        start = time.time()
        r = evaluate(board, U(move), U(best) if best else None, [U(x) for x in pv], [U(x) for x in ref])
        times.append((time.time() - start) * 1000)
        print("%s  %.1f ms" % (board.san(U(move)), times[-1]))
        return r

    print("chess_classifier: %s" % ("loaded" if cc else "MISSING (fallbacks in use)"))
    r = run("2rq1rk1/pp1bppbp/3p1np1/8/3NP3/2N1BP2/PPPQ2PP/2KR3R w - - 0 12", "g2g4", "c1b1",
            ["c1b1", "a7a6", "g2g4"], ["c8c3", "d2c3", "f6e4"])
    check("king: steps off the c8 rook's file", ("c", "c8") in r["prophylaxis"]["left_files"])
    check("king: a2 gets a defender", "a2" in r["prophylaxis"]["new_defenders"])
    check("diff: Rxc3 is counterplay", "Rxc3" in r["lines"]["counterplay"])
    check("pawns: e5 is a central break", "e5" in r["before"]["mine"]["pawns"]["central_breaks"])

    k = king_safety(B("6k1/8/1b6/8/8/8/5PPP/6K1 w - - 0 1"), W)
    check("king: a7-g1 diagonal and no luft",
          any(x["on_king"] and x["diagonal"] == "a7-g1" for x in k["diagonals"]) and not k["luft"])
    p = prophylaxis(B("2b3k1/8/8/8/8/8/5PPP/6K1 w - - 0 1"), U("h2h3"))
    check("king: h3 denies ...Bg4", "Bg4" in p["denied_squares"])

    s = pawn_structure(B("4k3/pp4pp/8/4P3/3P4/2P5/P1P2PPP/4K3 w - - 0 1"), W)
    check("pawns: isolated, doubled, passed, islands, chain base",
          s["isolated"] == ["a2"] and s["doubled"] == ["c2", "c3"] and s["passed"] == ["d4", "e5"]
          and s["islands"] == 2 and [x["base"] for x in s["chains"]] == ["c3"])

    q = piece_quality(B("rnbqkbnr/ppp2ppp/4p3/3pP3/3P4/8/PPP2PPP/RNBQKBNR b KQkq - 0 3"), chess.BLACK)
    check("pieces: French c8 bishop is bad",
          any(x["square"] == "c8" and x["quality"] == "bad" for x in q["bishops"]))
    q = piece_quality(B("r1b2rk1/pp2qppp/3p4/3Np3/4P3/8/PPP2PPP/R2Q1RK1 w - - 0 15"), W)
    check("pieces: d5 knight outpost", q["outposts"] == ["d5"])
    q = piece_quality(B("6k1/1R3ppp/8/8/8/8/5PPP/6K1 w - - 0 30"), W)
    check("pieces: rook on 7th, open file", q["rooks_on_7th"] == ["b7"] and q["rook_files"].get("b7") == "open")
    r = run(chess.STARTING_FEN, "e2e4")
    check("pieces: e4 gains mobility", r["delta"]["played"]["mobility"] > 0)

    r = run("rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2", "d1h5", "g1f3",
            ["g1f3", "b8c6"], ["b8c6"])
    check("opening: early queen, Nf6 gains time",
          r["opening"]["played"]["early_queen"] and "Nf6" in r["opening"]["played"]["tempo_on_queen"])
    r = run("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3", "f3g5", "f1b5",
            ["f1b5", "a7a6"], ["d8g5"])
    check("opening: knight moved twice", r["opening"]["played"]["moved_twice"])
    check("diff: Ng5 hangs, Qxg5 allowed",
          r["lines"]["hung"] == ["g5"] and "Qxg5" in r["lines"]["threats_allowed"])

    e = endgame(B("8/5k2/8/P7/4R3/8/8/R3K3 w - - 0 1"), W)
    check("endgame: square rule, rook behind passer, cut-off",
          e["passers"][0]["unstoppable"] and ("own", "a1") in e["passers"][0]["rooks_behind"]
          and any(x["by"] == "rank" for x in e["cut_off"]))
    check("endgame: opposition", opposition(B("8/8/4k3/8/4K3/8/8/8 w - - 0 1")) == "black")

    r = run("3r2k1/5ppp/8/8/R7/8/5PPP/6K1 w - - 0 30", "h2h3")
    check("diff: h3 stops Rd1#", "Rd1#" in r["lines"]["threats_stopped"])

    print("evaluate(): max %.1f ms, average %.1f ms (target 15)" % (max(times), sum(times) / len(times)))
    print("%d failed" % len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(_self_test())
