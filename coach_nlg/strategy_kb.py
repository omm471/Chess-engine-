# -*- coding: utf-8 -*-
"""Johnny Chess coach, Pass 5: two-branch tactics, piece routes and strategic plans.

Nothing here is guessed: a branch is "verified" only when a mate search or a capture
search (or an engine line you pass in) shows it.
"""
import time

import chess

from coach_nlg import archetypes as ar
from coach_nlg import board_evaluator as be

N, VAL, side = be.N, be.VAL, ar.side


def _uci(x):
    return chess.Move.from_uci(x) if isinstance(x, str) else x


def _legal_line(board, moves, limit=8):
    b, out = board.copy(stack=False), []
    for m in [_uci(x) for x in moves][:limit]:
        if m not in b.legal_moves:
            break
        out.append(m)
        b.push(m)
    return out, b


def _piece(board, square, lang):
    name = chess.piece_name(board.piece_type_at(square))
    if lang == "en":
        return "the %s on %s" % (name, N(square))
    return "%s %s %s" % (N(square), "wali" if name == "queen" else "wala", name)


# ------------------------------------------------------------- tiny searches
def _quiesce(b, alpha=-999, beta=999, depth=6):
    """Material for the side to move once the captures play out."""
    score = be.material(b, b.turn)
    if score >= beta or depth == 0:
        return score
    alpha = max(alpha, score)
    caps = [m for m in b.legal_moves if b.is_capture(m)]
    caps.sort(key=lambda m: VAL[b.piece_type_at(m.from_square)] - 10 * VAL.get(b.piece_type_at(m.to_square), 1))
    for m in caps:
        b.push(m)
        value = -_quiesce(b, -beta, -alpha, depth - 1)
        b.pop()
        if value >= beta:
            return value
        alpha = max(alpha, value)
    return alpha


def _mate_by_checks(b, moves):
    """Line in which the side to move mates within `moves` using checks only, else None."""
    for m in list(b.legal_moves):
        if not b.gives_check(m):
            continue
        b.push(m)
        line = None
        if b.is_checkmate():
            line = [m]
        elif moves > 1:
            longest = None
            for r in list(b.legal_moves):
                b.push(r)
                rest = _mate_by_checks(b, moves - 1)
                b.pop()
                if rest is None:
                    longest = None
                    break
                if longest is None or len(rest) > len(longest) - 1:
                    longest = [r] + rest
            line = [m] + longest if longest else None
        b.pop()
        if line:
            return line
    return None


def find_mate(board, depth=3):
    b = board.copy(stack=False)
    for moves in range(1, depth + 1):
        line = _mate_by_checks(b, moves)
        if line:
            return line
    return None


def _punish(pos):
    """(material for us, line): our best capture or check against every reply."""
    b = pos.copy(stack=False)
    best, best_line = be.material(b, b.turn), []
    for m in [x for x in b.legal_moves if b.is_capture(x) or b.gives_check(x)]:
        b.push(m)
        worst, answer = 999, []
        for r in list(b.legal_moves):
            b.push(r)
            value = _quiesce(b)
            b.pop()
            if value < worst:
                worst, answer = value, [r]
            if worst <= best:
                break
        b.pop()
        if answer and worst > best:
            best, best_line = worst, [m] + answer
    return best, best_line


# ------------------------------------------------- 1. two-branch refutations
def _offer(board, move, after):
    """The most valuable unit this move invites the opponent to take: (square, capture)."""
    c, found = board.turn, []
    for square, piece in after.piece_map().items():
        if piece.color != c or piece.piece_type == chess.KING:
            continue
        if piece.piece_type == chess.PAWN and square != move.to_square:
            continue
        takes = [m for m in after.legal_moves if m.to_square == square]
        if not takes:
            continue
        take = min(takes, key=lambda m: VAL[after.piece_type_at(m.from_square)] or 10)
        fresh = square == move.to_square or take.from_square not in board.attackers(not c, square)
        tempting = be.see(after, square) > 0 or VAL[piece.piece_type] > VAL[after.piece_type_at(take.from_square)]
        if fresh and tempting:
            found.append((VAL[piece.piece_type], square == move.to_square, square, take))
    if not found:
        return None
    best = max(found, key=lambda x: (x[0], x[1], x[2]))
    return best[2], best[3]


def _cannot_take(board, move, after, lang):
    c, out = board.turn, []
    legal = {m.from_square for m in after.legal_moves if m.to_square == move.to_square}
    for s in after.attackers(not c, move.to_square):
        if s in legal:
            continue
        kind = after.piece_type_at(s)
        if kind == chess.KING:
            reason = ("the square is protected, so the king cannot take" if lang == "en"
                      else "square protected hai, isliye king maar nahi sakta")
        elif after.is_check():
            reason = ("the check has to be answered first" if lang == "en"
                      else "pehle check ka jawab dena padega")
        else:
            reason = ("it is pinned to the king" if lang == "en" else "woh king ke saath pin mein hai")
        text = ("%s cannot take: %s." if lang == "en" else "%s maar nahi sakta: %s.") % (_piece(after, s, lang), reason)
        out.append({"from": N(s), "text": text[:1].upper() + text[1:]})
    return out


def _pin_branches(board, move, after, lang):
    """Pin or skewer with nothing to take: what if it moves, what if it stays."""
    g = ar.geometry(board, move)
    arrow = next((a for a in g["arrows"] if a["kind"] in ("pin", "skewer")), None)
    if not arrow:
        return None
    to, back = move.to_square, chess.SQUARE_NAMES.index(arrow["to"])
    df = ((back & 7) > (to & 7)) - ((back & 7) < (to & 7))
    dr = ((back >> 3) > (to >> 3)) - ((back >> 3) < (to >> 3))
    front = next(s for s in be.ray(to, df, dr) if after.piece_at(s))
    f, b = _piece(after, front, lang), _piece(after, back, lang)
    if arrow["kind"] == "skewer":
        a = ("If %s moves away, %s falls." if lang == "en" else "Agar %s hat jaata hai, toh %s gir jaayega.") % (f, b)
        stay = ("If it stays, it can be taken itself." if lang == "en" else "Agar nahi hatta, toh woh khud maara ja sakta hai.")
    elif after.piece_type_at(back) == chess.KING:
        a = ("%s cannot move off the line: the king stands behind it." if lang == "en"
             else "%s line se hat hi nahi sakta, peeche king hai.") % (f[:1].upper() + f[1:])
        stay = None
    else:
        a = ("If %s moves, %s behind it is exposed." if lang == "en" else "Agar %s hilta hai, toh peeche %s khul jaata hai.") % (f, b)
        stay = None
    if stay is None:
        passed, pushes = be.after_move(after, chess.Move.null()) if not after.is_check() else None, []
        for m in (list(passed.legal_moves) if passed else []):
            if passed.piece_type_at(m.from_square) == chess.PAWN and front in be.after_move(passed, m).attacks(m.to_square):
                pushes.append(passed.san(m))
        stay = ("If it stays, hit it again%s." % (" with " + pushes[0] if pushes else "") if lang == "en"
                else "Agar wahin rehta hai, toh us par aur dabaav daalo%s." % (" " + pushes[0] + " se" if pushes else ""))
    return {"offered": None, "take": None, "decline": None, "cannot_take": [], "bullets": [a, stay]}


def explain_branches(board, move, pv_line=(), lang="en", take_line=None, decline_line=None):
    """Branch A: they take. Branch B: they do not. pv_line may start with `move` or with the reply.

    take_line and decline_line are optional engine lines after `move` (Pass 6 can supply them)."""
    move = _uci(move)
    c, after = board.turn, be.after_move(board, move)
    pv = [_uci(x) for x in pv_line]
    if pv and pv[0] == move:
        pv = pv[1:]
    cannot = _cannot_take(board, move, after, lang)
    offer = _offer(board, move, after)
    if not offer:
        pin = _pin_branches(board, move, after, lang)
        if pin:
            pin["cannot_take"] = cannot
            return pin
        if not cannot:
            return None
        return {"offered": None, "take": None, "decline": None, "cannot_take": cannot,
                "bullets": [x["text"] for x in cannot]}
    square, take = offer
    before = be.material(board, c)
    what = _piece(after, square, lang)
    pos = be.after_move(after, take)
    take_san = after.san(take)

    # Branch A: they take it
    engine = take_line or (pv if pv and pv[0] == take else None)
    mate, value, line = find_mate(pos), None, []
    if mate:
        line = mate
    elif engine:
        line, end = _legal_line(pos, engine[1:])
        value = _quiesce(end.copy(stack=False)) * (1 if end.turn == c else -1)
    else:
        value, line = _punish(pos)
    text_line = after.variation_san([take] + line)
    if mate:
        a_text = ("You can't take %s: after %s it is mate. %s" if lang == "en"
                  else "Aap %s maar nahi sakte: %s ke baad checkmate hai. %s") % (what, take_san, text_line)
    elif value - before >= 1:
        a_text = ("If they take with %s: %s, and you come out %d point(s) ahead." if lang == "en"
                  else "Agar saamne wala %s se maar de: %s, aur aap %d point(s) aage nikalte ho.") % (
                      take_san, text_line, value - before)
    else:
        a_text = ("They can take with %s. No forced win of material shows up, so the point is positional."
                  if lang == "en" else
                  "Saamne wala %s se maar sakta hai. Forced material jeet nahi dikhti, fayda positional hai.") % take_san
    branch_a = {"san": take_san, "text": a_text, "line": text_line,
                "verified": bool(mate) or value - before >= 1, "mate": bool(mate)}

    # Branch B: they do not
    reply = decline_line or (pv if pv and pv[0] != take else None)
    b_san, b_line = None, ""
    if reply:
        line, end = _legal_line(after, reply, 6)
        if line:
            b_san, b_line = after.san(line[0]), after.variation_san(line)
            gain = _quiesce(end.copy(stack=False)) * (1 if end.turn == c else -1) - before
            if lang == "en":
                b_text = "If they decline with %s instead: %s%s." % (
                    b_san, b_line, ", and you are %d point(s) up" % gain if gain >= 1 else "")
            else:
                b_text = "Agar na maare aur %s khele: %s%s." % (
                    b_san, b_line, ", aur aap %d point(s) aage ho" % gain if gain >= 1 else "")
    if not b_san:
        threats = [] if after.is_check() else be.immediate_threats(be.after_move(after, chess.Move.null()))
        if threats:
            b_line = threats[0]
            b_text = ("If they ignore it, you threaten %s." if lang == "en"
                      else "Agar chhod de, toh aapki dhamki %s hai.") % threats[0]
        else:
            b_text = ("They may decline; no immediate threat follows, so %s simply stays active." if lang == "en"
                      else "Woh mana bhi kar sakta hai; turant koi threat nahi, bas %s active rehta hai.") % what
    return {"offered": {"square": N(square), "piece": chess.piece_name(after.piece_type_at(square))},
            "take": branch_a, "decline": {"san": b_san, "text": b_text, "line": b_line},
            "cannot_take": cannot, "bullets": [x["text"] for x in cannot] + [a_text, b_text]}


# ------------------------------------------------------ 2. routes and squares
def route_visuals(board, pv_ucis):
    """Arrows for a piece that travels twice (or lands on an outpost) and the squares to light up."""
    c, b = board.turn, board.copy(stack=False)
    origin, hops = {s: s for s in b.piece_map()}, {}
    for m in [_uci(x) for x in pv_ucis][:10]:
        if m not in b.legal_moves:
            break
        pid = origin.pop(m.from_square, m.from_square)
        kind, mine = b.piece_type_at(m.from_square), b.turn == c
        b.push(m)
        origin[m.to_square] = pid
        if mine and kind not in (chess.PAWN, chess.KING):
            hops.setdefault(pid, []).append((m.from_square, m.to_square, kind, b.copy(stack=False)))
    arrows, squares, routes = [], [], []

    def light(s, kind):
        if not any(x["sq"] == N(s) for x in squares):
            squares.append({"sq": N(s), "kind": kind})

    for path in hops.values():
        frm, to, kind, pos = path[-1]
        outpost = kind in (chess.KNIGHT, chess.BISHOP) and be.is_outpost(pos, to, c)
        if len(path) < 2 and not outpost:
            continue
        lift = (kind == chess.ROOK and len(path) > 1 and be.rel(path[0][1], c) in (2, 3)
                and path[1][0] >> 3 == path[1][1] >> 3)
        routes.append({"piece": chess.piece_name(kind),
                       "type": "rook_lift" if lift else "reroute" if len(path) > 1 else "outpost"})
        for step, hop in enumerate(path[:3], 1):
            arrows.append({"from": N(hop[0]), "to": N(hop[1]), "step": step, "piece": chess.piece_name(kind)})
        if outpost:
            light(to, "outpost")
        elif be.rel(to, c) >= 4 and not be.pawn_can_hit(pos, to, not c):
            light(to, "weak")
        targets = [t for t in sorted(pos.attacks(to)) if pos.color_at(t) == (not c)]
        for t in sorted(targets, key=lambda t: -VAL[pos.piece_type_at(t)])[:2]:
            light(t, "target")
    return {"route_arrows": arrows, "highlight_squares": squares, "routes": routes}


# ----------------------------------------------------------- 3. strategic plans
def get_strategic_plan(board, move, lang="en"):
    """Up to three short plan notes for the side that played `move`: [{"tag", "text"}]."""
    move = _uci(move)
    c, after, plans = board.turn, be.after_move(board, move), []
    piece, to, san = board.piece_type_at(move.from_square), move.to_square, board.san(move)

    def add(tag, en, hi):
        plans.append({"tag": tag, "text": en if lang == "en" else hi})

    balance, endgame = be.material(after, c), be.non_pawn_material(after) <= 13
    mine_king, their_king = after.king(c), after.king(not c)
    if balance >= 3:
        add("convert", "You are ahead: trade pieces, not pawns, and keep it simple.",
            "Aap material mein aage ho: pieces trade karo, pawns nahi, game simple rakho.")
    elif balance <= -3:
        add("counterplay", "You are behind: keep pieces on and hunt for active counterplay.",
            "Material peeche hai: pieces board par rakho aur active counterplay dhoondho.")
    wings = sorted((mine_king & 7, their_king & 7))
    if (not endgame and be.rel(mine_king, c) == 0 and be.rel(their_king, not c) == 0
            and wings[0] <= 2 and wings[1] >= 6):
        add("opposite_castling", "Opposite-side castling is a race: push pawns at their king, keep yours at home.",
            "Opposite side castling race hai: unke king par pawns badhao, apne king ke pawns mat hilao.")
    breaks = be.central_breaks(after, c)
    if (not endgame and breaks and be.rel(their_king, not c) == 0 and (their_king & 7) in (3, 4, 5)
            and (not after.has_castling_rights(not c) or after.fullmove_number >= 10)):
        add("open_center", "Their king is still central: open the middle with %s." % breaks[0],
            "Unka king abhi center mein hai: %s break se center kholo." % breaks[0])
    for color in (c, not c):
        files = [p & 7 for p in after.pieces(chess.PAWN, color)]
        if files.count(3) == 1 and 2 not in files and 4 not in files and not endgame:
            if color == c:
                add("iqp_attack", "Your isolated d-pawn gives space: keep pieces on and attack.",
                    "Aapka isolated d-pawn space deta hai: pieces rakho aur attack karo.")
            else:
                add("iqp_blockade", "Their d-pawn is isolated: blockade the square in front and trade pieces.",
                    "Unka d-pawn isolated hai: uske aage wala square block karo aur pieces trade karo.")
    if piece == chess.KNIGHT and be.is_outpost(after, to, c):
        add("outpost", "The knight on %s cannot be chased by pawns: build around it." % N(to),
            "%s wale knight ko pawn bhaga nahi sakta: plan uske aas paas banao." % N(to))
    else:
        spots = sorted(t for s in after.pieces(chess.KNIGHT, c) for t in after.attacks(s)
                       if after.color_at(t) is None and be.is_outpost(after, t, c))
        if spots:
            add("outpost_ready", "%s is an outpost waiting for your knight." % N(spots[0]),
                "%s ek outpost hai, knight wahan le jao." % N(spots[0]))
    if piece == chess.PAWN and (to & 7) in (0, 1, 6, 7) and be.rel(to, c) >= 3:
        if abs((their_king & 7) - (to & 7)) <= 2 and be.rel(their_king, not c) == 0:
            add("soften", "%s leans on their king's wing: the next push can loosen the shelter." % san,
                "%s unke king wale wing par dabaav hai: agla push shelter dheela kar sakta hai." % san)
        else:
            add("wing_space", "%s gains space on the flank and fixes targets there." % san,
                "%s wing par space leta hai aur wahan targets fix karta hai." % san)
    if not endgame:
        pawns = list(after.pieces(chess.PAWN, c))
        for s in after.pieces(chess.BISHOP, c):
            same = sum(be.shade(p) == be.shade(s) for p in pawns)
            if same >= 5 and 2 * same > len(pawns):
                add("bad_bishop", "Your bishop on %s shares its colour with most pawns: trade it or break free." % N(s),
                    "%s wale bishop ke rang par zyaadatar pawns hain: use trade karo ya pawn break se kholo." % N(s))
    if endgame:
        rooks = after.pieces(chess.ROOK, c)
        for p in be.passed_squares(after, c)[:1]:
            if be.unstoppable(after, p, c):
                add("square_rule", "The %s passer is outside their king's square: run it." % N(p),
                    "%s wala passer unke king ke square se bahar hai: bhagao use." % N(p))
            if rooks:
                add("rook_behind", "Put your rook behind the passed pawn on %s." % N(p),
                    "Rook ko %s wale passed pawn ke peeche lagao." % N(p))
        if be.non_pawn_material(after) == 0 and be.opposition(after):
            if be.opposition(after) == side(c).lower():
                add("opposition", "You hold the opposition: keep it.", "Opposition aapke paas hai: use pakde rakho.")
            else:
                add("opposition", "Fight for the opposition before pushing pawns.",
                    "Pawn badhane se pehle opposition ke liye lado.")
        if be.center_distance(mine_king) >= 2:
            add("king_activity", "Bring your king to the centre: in the endgame it is a fighting piece.",
                "King ko center mein lao: endgame mein woh ladne wala piece hai.")
    elif after.fullmove_number <= 12 and len(be.undeveloped(after, c)) >= 2:
        add("develop", "Finish development first: %d minor pieces are still at home." % len(be.undeveloped(after, c)),
            "Pehle development poori karo: %d minor pieces abhi ghar par hain." % len(be.undeveloped(after, c)))
    return plans[:3]


# ---------------------------------------------------------------- self-test
def _self_test():
    fails = []
    B, U = chess.Board, chess.Move.from_uci

    def check(name, ok):
        print("%s %s" % ("OK  " if ok else "FAIL", name))
        if not ok:
            fails.append(name)

    def timed(fn, *args, **kw):
        start = time.time()
        out = fn(*args, **kw)
        print("     %s %.1f ms" % (fn.__name__, (time.time() - start) * 1000))
        return out

    legal = B("rn1qkbnr/ppp2p1p/3p2p1/4p3/2B1P1b1/2N2N2/PPPP1PPP/R1BQK2R w KQkq - 0 5")
    r = timed(explain_branches, legal, U("f3e5"), ["f3e5", "d6e5", "d1g4"], "en")
    check("branch A: taking the queen is mate", r["take"]["mate"] and "Nd5#" in r["take"]["line"])
    check("branch B: decline with dxe5 loses to Qxg4", r["decline"]["san"] == "dxe5" and "Qxg4" in r["decline"]["line"])
    for b in r["bullets"]:
        print("       " + b)
    h = explain_branches(legal, U("f3e5"), ["f3e5", "d6e5", "d1g4"], "hinglish")
    check("Hinglish branches", "maar nahi sakte" in h["take"]["text"] and "Agar na maare" in h["decline"]["text"])
    pinned = explain_branches(B("4k3/8/4p3/8/8/2N5/8/4R1K1 w - - 0 1"), U("c3d5"))
    check("pinned pawn cannot take", any(x["from"] == "e6" and "pinned" in x["text"] for x in pinned["cannot_take"]))
    pin = explain_branches(B("4k3/3n4/8/8/8/8/8/4KB2 w - - 0 1"), U("f1b5"), lang="hinglish")
    check("pin branches", len(pin["bullets"]) == 2 and "peeche king" in pin["bullets"][0])
    check("quiet move has no branches", explain_branches(B(), U("g1f3")) is None)

    v = timed(route_visuals, B("r3k2r/pp3ppp/2n5/8/4P3/8/PP3PPP/2R2RK1 b kq - 0 1"), ["c6e5", "c1c2", "e5d3"])
    check("knight route c6-e5-d3", [(a["from"], a["to"], a["step"]) for a in v["route_arrows"]]
          == [("c6", "e5", 1), ("e5", "d3", 2)])
    marked = {(x["sq"], x["kind"]) for x in v["highlight_squares"]}
    check("d3 marked weak, b2 and f2 targets", {("d3", "weak"), ("b2", "target"), ("f2", "target")} <= marked)
    v = route_visuals(B("6k1/5ppp/8/8/8/8/PP3PPP/4R1K1 w - - 0 1"), ["e1e3", "g8f8", "e3h3"])
    check("rook lift e1-e3-h3", v["routes"] == [{"piece": "rook", "type": "rook_lift"}]
          and {"sq": "h7", "kind": "target"} in v["highlight_squares"])

    def tags(fen, move, lang="en"):
        return [x["tag"] for x in get_strategic_plan(B(fen), U(move), lang)]

    check("plan: opposite castling",
          "opposite_castling" in tags("2rq1rk1/pp1bppbp/3p1np1/8/3NP3/2N1BP2/PPPQ2PP/2KR3R w - - 0 12", "g2g4"))
    check("plan: isolated d-pawn",
          "iqp_attack" in tags("r1bq1rk1/pp3ppp/2n2n2/8/3P4/2N2N2/PP3PPP/R1BQ1RK1 w - - 0 10", "c1g5"))
    check("plan: endgame rook and passer",
          {"square_rule", "rook_behind"} <= set(tags("8/5k2/8/P7/4R3/8/8/R3K3 w - - 0 1", "e1d2")))
    plan = timed(get_strategic_plan, B(), U("e2e4"), "hinglish")
    check("plan: opening note, max three", len(plan) <= 3 and plan[-1]["tag"] == "develop")
    print("%d failed" % len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(_self_test())
