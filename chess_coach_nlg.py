# -*- coding: utf-8 -*-
"""Johnny Chess zero-LLM coach (English + Hinglish). Python 3.7+, python-chess only."""
import hashlib
import chess
try:
    import chess_classifier as cc
except Exception:
    cc = None

VAL = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}
EN = {1: "pawn", 2: "knight", 3: "bishop", 4: "rook", 5: "queen", 6: "king"}
HI = {1: "pawn", 2: "ghoda (knight)", 3: "oont (bishop)", 4: "haathi (rook)", 5: "queen", 6: "king"}


def sq(s):
    return chess.square_name(s)


def see(board_after, square):
    try:
        return cc.static_exchange_eval(board_after, square) if cc else 0
    except Exception:
        return 0


def motifs(board, move):
    try:
        return [m["id"] for m in cc.detect_tactical_motifs(board, move)] if cc else []
    except Exception:
        return []


def threats(board):
    """What the OPPONENT would do if the side to move passed: (kind, move) or None."""
    if board.is_check():
        return None
    b = board.copy(stack=False)
    b.push(chess.Move.null())
    best, gain = None, 1
    for m in b.legal_moves:
        a = b.copy(stack=False)
        a.push(m)
        if a.is_checkmate():
            return ("mate", m)
        v = b.piece_at(m.to_square)
        if v:
            g = VAL[v.piece_type] - see(a, m.to_square)
            if g > gain:
                best, gain = ("win", m), g
    return best


def idea(board, m):
    """Verified facts about one move, most important first, as (en, hinglish)."""
    p = board.piece_at(m.from_square)
    pt, me = p.piece_type, board.turn
    a = board.copy(stack=False)
    a.push(m)
    to, out = sq(m.to_square), []
    if a.is_checkmate():
        return [("delivers checkmate", "seedha checkmate deta hai")]
    ids = motifs(board, m)
    for key, en, hi in (("fork", "creates a fork", "fork lagata hai"),
                        ("pin", "uses a pin", "pin ka fayda uthata hai"),
                        ("skewer", "sets up a skewer", "skewer lagata hai"),
                        ("discovered", "opens a discovered attack", "discovered attack kholta hai"),
                        ("deflection", "deflects a defender", "defender ko deflect karta hai"),
                        ("back_rank", "exploits the back rank", "back rank ki kamzori pakadta hai"),
                        ("trapped", "traps a piece", "ek piece ko trap karta hai")):
        if any(key in i for i in ids):
            out.append((en, hi))
    victim = board.piece_type_at(m.to_square)
    if victim:
        out.append(("captures the %s on %s" % (EN[victim], to), "%s par %s uda deta hai" % (to, HI[victim])))
    if board.is_castling(m):
        out.append(("castles the king to safety", "castle karke king ko safe karta hai"))
    elif a.is_check():
        out.append(("gives check from %s" % to, "%s se check deta hai" % to))
    if m.promotion:
        out.append(("promotes on %s" % to, "%s par pawn promote karta hai" % to))
    t = threats(board)
    if t and not a.is_check():
        tm = t[1]
        if t[0] == "mate":
            stopped = tm not in a.legal_moves or not _pushed(a, tm).is_checkmate()
        else:
            v = a.piece_type_at(tm.to_square)
            stopped = tm not in a.legal_moves or not v or VAL[v] - see(_pushed(a, tm), tm.to_square) <= 1
        if stopped:
            what = ("mate threat on %s" if t[0] == "mate" else "threat against %s") % sq(tm.to_square)
            hw = ("%s wala mate threat" if t[0] == "mate" else "%s par jo khatra tha") % sq(tm.to_square)
            out.append(("stops the " + what, hw + " rok deta hai"))
    f = chess.square_file(m.to_square)
    rank = chess.square_rank(m.to_square) if me else 7 - chess.square_rank(m.to_square)
    own = [s for s in a.pieces(chess.PAWN, me) if chess.square_file(s) == f]
    opp = [s for s in a.pieces(chess.PAWN, not me) if chess.square_file(s) == f]
    if pt == chess.ROOK and not own:
        k = "open" if not opp else "half-open"
        out.append(("puts the rook on the %s %s-file" % (k, to[0]), "haathi ko %s %s-file par laata hai" % (k, to[0])))
    if pt == chess.ROOK and rank == 6:
        out.append(("invades the 7th rank", "7th rank par ghus jaata hai"))
    if pt == chess.KNIGHT and rank in (3, 4, 5) and any(
            a.piece_type_at(s) == chess.PAWN for s in a.attackers(me, m.to_square)):
        out.append(("plants a pawn-supported knight on %s" % to, "%s par pawn ke support se ghoda jama deta hai" % to))
    if pt == chess.KING:
        out.append(("moves the king to %s" % to, "king ko %s par le jaata hai" % to))
    if pt == chess.PAWN:
        passed = not any(abs(chess.square_file(s) - f) <= 1 and
                         (chess.square_rank(s) > chess.square_rank(m.to_square)) == me and
                         chess.square_rank(s) != chess.square_rank(m.to_square)
                         for s in a.pieces(chess.PAWN, not me))
        k = a.king(me)
        if passed:
            out.append(("pushes the passed pawn to %s" % to, "passed pawn ko %s tak badhata hai" % to))
        elif k is not None and abs(chess.square_file(k) - f) <= 1 and chess.square_distance(k, m.from_square) <= 1:
            out.append(("gives the king breathing room", "king ko saans lene ki jagah (luft) deta hai"))
    back = 0 if me else 7
    if pt in (2, 3) and chess.square_rank(m.from_square) == back:
        out.append(("develops the %s to %s" % (EN[pt], to), "%s ko %s par develop karta hai" % (HI[pt], to)))
    if not out:
        out.append(("improves the %s on %s" % (EN[pt], to), "%s ko %s par behtar jagah deta hai" % (HI[pt], to)))
    return out


def _pushed(board, move):
    b = board.copy(stack=False)
    b.push(move)
    return b


def steps(board, pv):
    out, b, me = [], board.copy(stack=False), board.turn
    for m in pv:
        if m not in b.legal_moves:
            break
        en, hi = idea(b, m)[0]
        d = {"san": b.san(m), "uci": m.uci(), "from": sq(m.from_square), "to": sq(m.to_square),
             "is_user": b.turn == me}
        who = ("You", "Aapka move") if d["is_user"] else ("Opponent", "Opponent")
        d["en"] = "%s: %s %s." % (who[0], d["san"], en)
        d["hinglish"] = "%s: %s %s." % (who[1], d["san"], hi)
        b.push(m)
        d["fen_after"] = b.fen()
        out.append(d)
    return out


# archetype: (badge_en, badge_hi, [3 x (en, hi)], takeaway_en, takeaway_hi)
BANK = {
 "blunder": ("Tactical Danger", "Khatre Ki Ghanti", [
  ("Careful, {p} walks into {r}. {b} was cleaner: it {w}.", "Sambhal ke! {p} ke baad {rh}. {b} saaf raasta tha: woh {wh}."),
  ("This one hurts. After {p} comes {r}. You wanted {b}, which {w}.", "Yeh mehenga pada. {p} chalte hi {rh}. {b} chalna tha, jo {wh}."),
  ("Stop and look at the reply: {p} allows {r}. {b} {w} instead.", "Reply dekho: {p} se {rh}. Uski jagah {b} {wh}.")],
  "Before every move, check the opponent's checks and captures.", "Har move se pehle opponent ke check aur capture dekho."),
 "missed_tactic": ("Missed Chance", "Mauka Chhoot Gaya", [
  ("You had a real shot here! {b} {w}. {p} lets it slip.", "Yahan zabardast mauka tha! {b} {wh}. {p} se woh nikal gaya."),
  ("So close. Look again for {b}: it {w}, which {p} doesn't do.", "Bas thoda sa reh gaya. {b} dekho: woh {wh}, {p} nahi karta."),
  ("There was a stronger punch than {p}. {b} {w}.", "{p} se zyada dumdaar move tha: {b}, jo {wh}.")],
  "Checks, captures, threats: scan them first.", "Pehle checks, captures aur threats scan karo."),
 "sacrifice": ("Sacrifice", "Qurbani", [
  ("What a move! {p} offers material and {w}. The line shows what you get for it.", "Kya move hai! {p} material deta hai aur {wh}. Badle mein kya milta hai, line mein dekho."),
  ("Brave and sound by the engine: {p} {w}.", "Himmat wala aur engine ke hisaab se sahi: {p} {wh}."),
  ("Material isn't everything. {p} {w}, and that is the point.", "Material hi sab kuch nahi. {p} {wh}, asli baat yahi hai.")],
  "Calculate the forcing replies before you sacrifice.", "Sacrifice se pehle saare forcing replies calculate karo."),
 "defensive_save": ("Great Defence !", "Zabardast Bachav !", [
  ("Excellent. {p} {w}; the next-best move was far worse.", "Shandaar. {p} {wh}; doosra best move kaafi kharab tha."),
  ("Cool head! Only {p} really holds: it {w}.", "Thande dimaag se khela! Sirf {p} hi sambhalta hai: yeh {wh}."),
  ("That was the one to find. {p} {w}.", "Yahi dhoondhna tha. {p} {wh}.")],
  "First ask what the opponent wants to do.", "Pehle poochho: opponent kya karna chahta hai?"),
 "prophylaxis": ("King Safety First", "Pehle King Safety", [
  ("Secure your own house first. {b} {w}, before you start anything big.", "Pehle apna ghar mazboot karo. {b} {wh}, bada kaam uske baad."),
  ("A quiet move with a job: {b} {w}. Rushing gives the opponent a turn to hit back.", "Chup-chaap par kaam ka move: {b} {wh}. Jaldbaazi se opponent ko palatwaar ka mauka milta hai."),
  ("Patience wins here. {b} {w}, then your attack has a safer base.", "Yahan sabr jeet-ta hai. {b} {wh}, phir attack safe base se chalega.")],
  "Make your king safe before pushing pawns.", "Pawn storm se pehle king safe karo."),
 "opening": ("Opening Principle", "Opening Ka Usool", [
  ("In the opening, build first. {b} {w}.", "Opening mein pehle army nikalo. {b} {wh}."),
  ("Think development and centre: {b} {w}.", "Development aur centre socho: {b} {wh}."),
  ("No need to hurry the adventure. {b} {w}.", "Abhi adventure ki jaldi nahi. {b} {wh}.")],
  "Develop, fight for the centre, castle early.", "Develop karo, centre pakdo, jaldi castle karo."),
 "endgame": ("Endgame Technique", "Endgame Technique", [
  ("Every tempo counts now. {b} {w}.", "Ab har tempo keemti hai. {b} {wh}."),
  ("Endgame time: {b} {w}.", "Endgame aa gaya: {b} {wh}."),
  ("Keep it precise. {b} {w}.", "Yahan precision chahiye. {b} {wh}.")],
  "Activate the king and push passers with support.", "King ko active karo, passed pawn ko support ke saath badhao."),
 "positional": ("Positional Play", "Positional Samajh", [
  ("No fireworks, just a better setup: {b} {w}.", "Dhamaka nahi, bas behtar setup: {b} {wh}."),
  ("Improve your pieces. {b} {w}.", "Apne pieces sudharo. {b} {wh}."),
  ("This is a long-term gain: {b} {w}.", "Yeh lambi race ka fayda hai: {b} {wh}.")],
  "When there is no tactic, improve your worst piece.", "Tactic na ho toh sabse kharab piece sudharo."),
 "solid": ("Solid Move", "Solid Move", [
  ("Nice and healthy. {p} {pw}.", "Badhiya, saaf move. {p} {pwh}."),
  ("Good choice: {p} {pw}.", "Sahi choice: {p} {pwh}."),
  ("Sensible chess. {p} {pw}.", "Samajhdaari wali chess. {p} {pwh}.")],
  "Keep a simple plan and watch the replies.", "Simple plan rakho, replies par nazar rakho."),
}


def analyze(fen, played_uci, best_pv, played_pv=None, cp_best=0, cp_played=0,
            mate_best=None, mate_played=None, gap=0, is_book=False):
    """Scores are mover POV. best_pv starts with best move; played_pv is the reply line after played."""
    board = chess.Board(fen)
    move = chess.Move.from_uci(played_uci)
    if move not in board.legal_moves:
        raise ValueError("illegal played move")
    pv = [chess.Move.from_uci(u) for u in best_pv]
    best = pv[0] if pv and pv[0] in board.legal_moves else move
    after = _pushed(board, move)
    ref = [chess.Move.from_uci(u) for u in (played_pv or [])]
    same = best == move
    if same:
        ref = pv[1:]
    loss = 0 if same else max(0, cp_best - cp_played)
    reply = ref[0] if ref and ref[0] in after.legal_moves else None
    hang = bool(reply and after.is_capture(reply) and see(after, reply.to_square) > 0)
    mated = mate_played is not None and mate_played < 0 and not same and not (mate_best or 0) < 0
    bf = idea(board, best)
    quiet = not board.is_capture(best) and not board.gives_check(best)
    pt = board.piece_type_at(best.from_square)
    npm = sum(VAL[p.piece_type] for p in board.piece_map().values() if p.piece_type != 1)
    sac = False
    try:
        sac = bool(cc and cc.detect_piece_sacrifice(board, move).get("is_sacrifice"))
    except Exception:
        pass
    tactical = (mate_best or 0) > 0 or board.is_capture(best) or board.gives_check(best) or any(
        k in i for i in motifs(board, best) for k in ("fork", "pin", "skewer", "discovered", "deflection"))
    luft = any("breathing" in e for e, _ in bf)
    if mated or (hang and loss >= 150):
        arch = "blunder"
    elif loss >= 120 and tactical:
        arch = "missed_tactic"
    elif loss >= 250:
        arch = "blunder"
    elif same and sac:
        arch = "sacrifice"
    elif same and gap >= 150 and threats(board):
        arch = "defensive_save"
    elif is_book or (board.fullmove_number <= 10 and loss >= 35):
        arch = "opening"
    elif quiet and npm > 13 and (luft or (pt == chess.KING and not board.is_castling(best))) and (same or loss >= 50):
        arch = "prophylaxis"
    elif npm <= 13 and (same or loss >= 50):
        arch = "endgame"
    elif (same or loss >= 50) and board.fullmove_number > 10:
        arch = "positional"
    elif loss >= 50:
        arch = "opening"
    else:
        arch = "solid"

    san_p, san_b = board.san(move), board.san(best)
    pf = idea(board, move)
    if mated:
        r = ("a forced mate", "forced mate lag jaata hai")
    elif reply:
        e, h = idea(after, reply)[0]
        s = after.san(reply)
        r = ("%s, which %s" % (s, e), "%s aata hai, jo %s" % (s, h))
    else:
        r = ("a stronger reply", "opponent ko strong reply milta hai")
    join = lambda f, i, w: w.join(x[i] for x in f[:2])
    ctx = dict(p=san_p, b=san_b, r=r[0], rh=r[1], w=join(bf, 0, " and "), wh=join(bf, 1, " aur "),
               pw=join(pf, 0, " and "), pwh=join(pf, 1, " aur "))
    b_en, b_hi, lines, t_en, t_hi = BANK[arch]
    # ply-based rotation: deterministic, and neighbouring plies never share a pattern
    seed = int(hashlib.md5(arch.encode()).hexdigest()[:4], 16)
    en, hi = lines[(board.ply() + seed) % len(lines)]
    out = {"archetype": arch, "best_san": san_b, "played_san": san_p, "is_best": same,
           "best_steps": steps(board, pv or [move]), "played_steps": steps(board, [move] + ref)}
    for lang, badge, text, take, i in (("en", b_en, en, t_en, 0), ("hinglish", b_hi, hi, t_hi, 1)):
        flaw = "" if same or loss < 50 else (
            "After %s the engine's reply is %s." % (san_p, r[0]) if i == 0 else
            "%s ke baad engine ke hisaab se %s." % (san_p, r[1]))
        head = ("%s was the move" if i == 0 else "Sahi move %s tha") % san_b
        if same or arch == "solid":
            head = ("%s: well played" if i == 0 else "%s: achha khela") % san_p
        out[lang] = {"badge_tag": badge, "headline": head, "coach_summary": text.format(**ctx),
                     "key_takeaway": take, "played_breakdown": flaw,
                     "best_breakdown": "%s %s." % (san_b, ctx["w" if i == 0 else "wh"])}
    return out


TESTS = [
 ("Kb1 vs g4", "2rq1rk1/pp1bppbp/3p1np1/8/3NP3/2N1BP2/PPPQ2PP/2KR3R w - - 0 12", "g2g4",
  ["c1b1", "a7a6", "g2g4"], ["c8c3", "d2c3", "f6e4"], 130, -10, 0, "prophylaxis"),
 ("Hanging knight", "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3", "f3g5",
  ["f1b5", "a7a6"], ["d8g5"], 30, -320, 0, "blunder"),
 ("Missed fork", "r3k3/8/8/3N4/8/8/5PPP/6K1 w q - 0 30", "h2h3",
  ["d5c7", "e8d7", "c7a8"], ["e8f7"], 600, 0, 0, "missed_tactic"),
 ("Early queen", "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2", "d1h5",
  ["g1f3", "b8c6"], ["b8c6"], 35, -30, 0, "opening"),
 ("Rook open file", "r2q1rk1/pp2bppp/2n2n2/8/8/2N2N2/PP2BPPP/R2Q1RK1 w - - 0 14", "a1c1",
  ["a1c1", "a8c8"], [], 30, 30, 20, "positional"),
 ("Passed pawn", "8/5k2/8/3P4/3K4/8/8/8 w - - 0 50", "d5d6",
  ["d5d6", "f7e8"], [], 500, 500, 100, "endgame"),
 ("Greek gift", "r1bq1rk1/pppn1ppp/4p3/3pP3/3P4/3B1N2/PPP2PPP/R1BQK2R w KQ - 0 9", "d3h7",
  ["d3h7", "g8h7", "f3g5", "h7g8", "d1h5"], [], 300, 300, 200, "sacrifice"),
 ("Back-rank save", "3r2k1/5ppp/8/8/R7/8/5PPP/6K1 w - - 0 30", "h2h3",
  ["h2h3", "d8e8"], [], 0, 0, 800, "defensive_save"),
]

if __name__ == "__main__":
    failed = 0
    for name, fen, mv, bpv, ppv, cb, cp, gap, want in TESTS:
        r = analyze(fen, mv, bpv, ppv, cb, cp, gap=gap)
        ok = r["archetype"] == want
        failed += not ok
        print("\n[%s] %s -> %s (want %s)" % ("OK" if ok else "FAIL", name, r["archetype"], want))
        print("  EN:", r["en"]["coach_summary"])
        print("  HI:", r["hinglish"]["coach_summary"])
    raise SystemExit(1 if failed else 0)
