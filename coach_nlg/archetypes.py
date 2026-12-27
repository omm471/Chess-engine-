# -*- coding: utf-8 -*-
"""Johnny Chess coach, Pass 2: choose the coaching archetype and build the decision plan.

Input scores are from the mover's side (centipawns; mate in N, negative = getting mated).
No prose here: the phrase banks (Pass 3 and 4) turn these facts and keys into text.
"""
import time

import chess

from coach_nlg import board_evaluator as be

N, VAL = be.N, be.VAL
ORTH = ((1, 0), (-1, 0), (0, 1), (0, -1))
SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)
TACTICS = {"fork", "pin", "skewer", "discovered", "back_rank"}
RED, ORANGE, PURPLE = "rgba(220,60,50,0.85)", "rgba(240,150,30,0.85)", "rgba(140,90,200,0.85)"

TONES = {
    "forced_mate_found": "celebrate", "missed_checkmate": "encourage", "allowed_checkmate": "urgent",
    "hanging_piece_blunder": "urgent", "tactical_blunder": "urgent", "missed_tactic": "encourage",
    "brilliant_sacrifice": "celebrate", "prophylaxis_king_safety": "teach",
    "critical_defensive_save": "praise", "opening_mistake": "teach", "opening_book_plan": "calm",
    "positional_upgrade": "praise", "positional_mistake": "correct", "endgame_technique": "teach",
    "endgame_blunder": "urgent", "solid_plan": "calm",
}

LESSONS = {
    "mate_pattern": "finish with the mating net", "checks_first": "look at every check first",
    "back_rank": "watch the back rank and make luft", "king_escape": "keep an escape square",
    "count_defenders": "count attackers and defenders", "loose_piece": "undefended pieces are targets",
    "fork_alert": "watch for double attacks", "pin_alert": "a pinned piece cannot move freely",
    "skewer_alert": "do not line up king or queen with a piece", "discovered_alert": "a move can uncover a line",
    "use_fork": "attack two things at once", "use_pin": "exploit the pin", "use_skewer": "hit the front piece",
    "use_discovery": "uncover an attacker", "win_material": "take material when it is safe",
    "sacrifice_for_attack": "give material for the attack", "only_move": "calculate when one move holds",
    "king_off_open_file": "step the king off the open file", "diagonal_safety": "leave the dangerous diagonal",
    "luft_prophylaxis": "make luft in time", "stop_counterplay": "stop the opponent's idea first",
    "queen_not_early": "an early queen gets chased", "one_piece_once": "do not move one piece twice early",
    "castle_early": "castle before the centre opens", "develop_before_attack": "develop before attacking",
    "control_center": "fight for the centre", "outpost": "use a square pawns cannot attack",
    "rook_seventh": "a rook on the 7th rank", "rook_open_file": "rooks want open files",
    "bishop_pair": "value the bishop pair", "push_passer": "push passed pawns with support",
    "pawn_weakness": "pawn moves cannot be taken back", "king_shelter": "keep the king's shelter",
    "square_rule": "the rule of the square", "rook_behind_passer": "rooks belong behind passers",
    "king_active": "the king is a fighting piece", "opposition": "take the opposition",
}


def side(c):
    return "White" if c else "Black"


# ------------------------------------------------------------- board geometry
def geometry(board, move):
    """What a move does on the board: tags, attacked targets and drawable arrows."""
    me = board.turn
    a = be.after_move(board, move)
    to, pt = move.to_square, a.piece_type_at(move.to_square)
    tags, attacks, arrows = set(), [], []

    def arrow(frm, tgt, kind, color=RED):
        if not any(x["from"] == N(frm) and x["to"] == N(tgt) for x in arrows):
            arrows.append({"from": N(frm), "to": N(tgt), "color": color, "kind": kind})

    def hit(frm, tgt, kind, color=RED):
        attacks.append({"piece": chess.piece_name(a.piece_type_at(frm)), "from": N(frm),
                        "target": chess.piece_name(a.piece_type_at(tgt)), "square": N(tgt), "owner": side(not me)})
        arrow(frm, tgt, kind, color)

    def worth(frm, tgt):
        kind = a.piece_type_at(tgt)
        return (kind == chess.KING or VAL[kind] > VAL[a.piece_type_at(frm)]
                or not a.is_attacked_by(not me, tgt))

    targets = [t for t in a.attacks(to) if a.color_at(t) == (not me) and worth(to, t)]
    for t in sorted(targets):
        hit(to, t, "check" if a.piece_type_at(t) == chess.KING else "attack")
    if a.is_check():
        tags.add("check")
        king = a.king(not me)
        for s in a.attackers(me, king):
            arrow(s, king, "check")
        if pt in (chess.ROOK, chess.QUEEN) and be.rel(king, not me) == 0 and (to >> 3) == (king >> 3):
            tags.add("back_rank")
    if len([t for t in targets if a.piece_type_at(t) != chess.PAWN]) >= 2:
        tags.add("fork")
    if pt in SLIDERS:
        dirs = (be.DIAG if pt != chess.ROOK else ()) + (ORTH if pt != chess.BISHOP else ())
        for df, dr in dirs:
            seen = [s for s in be.ray(to, df, dr) if a.piece_at(s)][:2]
            if len(seen) < 2 or any(a.color_at(s) == me for s in seen):
                continue
            front, back = [100 if a.piece_type_at(s) == chess.KING else VAL[a.piece_type_at(s)] for s in seen]
            if 1 in (front, back) or front == back:
                continue
            kind = "pin" if back > front else "skewer"
            tags.add(kind)
            arrow(to, seen[1], kind, PURPLE)
    if not board.is_castling(move):
        for s in be.pcs(a, me, *SLIDERS):
            if s == to:
                continue
            old = board.attacks(s)
            for t in a.attacks(s):
                if (t not in old and a.color_at(t) == (not me) and a.piece_type_at(t) != chess.PAWN
                        and worth(s, t)):
                    tags.add("discovered")
                    hit(s, t, "discovered", ORANGE)
    for color in (me, not me):
        for entry in be.king_files(a, color):
            if entry["on_king"] and len(entry["blockers"]) <= 2:
                for name in entry["attackers"]:
                    arrow(chess.SQUARE_NAMES.index(name), a.king(color), "xray", ORANGE)
    return {"tags": tags, "attacks": attacks, "arrows": arrows[:5]}


def step_visuals(board, moves):
    """Playable steps with the arrows to draw after each one."""
    out, b, me = [], board.copy(stack=False), board.turn
    for m in list(moves)[:6]:
        if m not in b.legal_moves:
            break
        step = {"san": b.san(m), "uci": m.uci(), "from": N(m.from_square), "to": N(m.to_square),
                "is_user": b.turn == me, "threat_arrows": geometry(b, m)["arrows"]}
        b.push(m)
        step["fen_after"] = b.fen()
        out.append(step)
    return out


# ---------------------------------------------------------------- summaries
def win_pct(cp):
    return round(100.0 / (1.0 + 10 ** (-max(-2000, min(2000, cp)) / 400.0)), 1)


def eval_text(cp, mate):
    if mate:
        return ("#%d" if mate > 0 else "-#%d") % abs(mate)
    return "%+.2f" % (cp / 100.0)


def verdict(cp, mate):
    if mate:
        return "white_mates" if mate > 0 else "black_mates"
    if abs(cp) < 50:
        return "equal"
    who = "white" if cp > 0 else "black"
    return who + ("_slightly_better" if abs(cp) < 150 else "_clearly_better" if abs(cp) < 300 else "_winning")


def eval_summary(me, cp_best, cp_played, mate_best, mate_played, gap):
    sign = 1 if me else -1
    m0, m1 = [None if m is None else sign * m for m in (mate_best, mate_played)]
    after = verdict(sign * cp_played, m1)
    return {"pov": "white", "before": eval_text(sign * cp_best, m0), "after": eval_text(sign * cp_played, m1),
            "verdict_before": verdict(sign * cp_best, m0), "verdict_after": after,
            "better_side": None if after == "equal" else after.split("_")[0].title(),
            "loss_pawns": round(max(0, cp_best - cp_played) / 100.0, 2),
            "win_pct_before": win_pct(cp_best), "win_pct_after": win_pct(cp_played),
            "only_move": gap >= 150,
            "second_best": eval_text(sign * (cp_best - gap), None) if gap else None}


def material_summary(board, ev):
    me = board.turn
    before = be.material(board, me)
    played, best = ev["lines"]["played"], ev["lines"]["best"]
    gainer = side(not me) if played["material"] < 0 else side(me) if best["material"] > 0 else None
    return {"points_before": before,
            "points_after_played_line": before + played["material"],
            "points_after_best_line": before + best["material"],
            "played_line_change": played["material"], "best_line_change": best["material"],
            "lost_in_played_line": [r["captures"] for r in played["moves"] if not r["mine"] and r["captures"]],
            "won_in_best_line": [r["captures"] for r in best["moves"] if r["mine"] and r["captures"]],
            "who_gains_material": gainer}


# ------------------------------------------------------------ classification
def sacrifice_points(board, move):
    """What the opponent wins on the target square minus what the move took."""
    a = be.after_move(board, move)
    if not a.is_attacked_by(a.turn, move.to_square):
        return 0
    taken = 1 if board.is_en_passant(move) else VAL.get(board.piece_type_at(move.to_square), 0)
    return be.see(a, move.to_square) - taken


def is_prophylactic(board, best, ev):
    pt = board.piece_type_at(best.from_square)
    if (board.is_check() or board.is_capture(best) or board.gives_check(best) or board.is_castling(best)
            or be.non_pawn_material(board) <= 13):
        return False
    p, k = ev["prophylaxis"], board.king(board.turn)
    if pt == chess.KING or p["left_files"] or p["left_diagonals"]:
        return True
    near_king = pt == chess.PAWN and (k & 7) not in (3, 4) and abs((best.from_square & 7) - (k & 7)) <= 1
    luft = not ev["before"]["mine"]["king"]["luft"] and ev["best"]["king"]["luft"]
    return bool(near_king and (p["denied_squares"] or luft))


def positional_gains(board, move, ev):
    before, now, d = ev["before"]["mine"]["pieces"], ev["played"]["pieces"], ev["delta"]["played"]
    to, pt = N(move.to_square), board.piece_type_at(move.from_square)
    checks = (("outpost", set(now["outposts"]) - set(before["outposts"])),
              ("open_file", to in now["rook_files"] and N(move.from_square) not in before["rook_files"]),
              ("seventh_rank", to in now["rooks_on_7th"] and N(move.from_square) not in before["rooks_on_7th"]),
              ("mobility", d["freed"] or d["mobility"] >= 4),
              ("passed_pawn", pt == chess.PAWN and d["new_passed"]),
              ("bishop_pair", d["enemy_pair_lost"]),
              ("king_safety", d["king_danger"] <= -3))
    return [name for name, on in checks if on]


def classify(f):
    """Most urgent first. f is the flag dict built by build_plan()."""
    if f["mate_now"]:
        return "forced_mate_found"
    if f["allowed_mate"]:
        return "allowed_checkmate"
    if f["missed_mate"]:
        return "missed_checkmate"
    if f["loss"] >= 150:
        if f["free_capture"]:
            return "hanging_piece_blunder"
        if f["line_loses"] or f["reply_tactic"]:
            return "tactical_blunder"
        if f["best_tactic"]:
            return "missed_tactic"
    if f["loss"] <= 60:
        for flag, name in (("sacrifice", "brilliant_sacrifice"), ("only_move", "critical_defensive_save"),
                           ("prophylactic", "prophylaxis_king_safety")):
            if f[flag]:
                return name
        if f["book"] or (f["opening"] and not f["capture"]):
            return "opening_book_plan"
        if f["endgame"]:
            return "endgame_technique"
        return "positional_upgrade" if f["gains"] else "solid_plan"
    if f["prophylactic"]:
        return "prophylaxis_king_safety"
    if f["endgame"] and f["loss"] >= 100:
        return "endgame_blunder"
    if f["opening"] or f["principle_broken"]:
        return "opening_mistake"
    return "positional_mistake"


def pick_lesson(arch, tags, f, ev, board, move, best):
    """A specific lesson key, or None when the position teaches nothing special."""
    p, d, op = ev["prophylaxis"], ev["delta"]["played"], ev["opening"]["played"]
    moved, wanted = board.piece_type_at(move.from_square), board.piece_type_at(best.from_square)

    def first(pairs, default=None):
        return next((v for k, v in pairs if k in tags), default)

    if arch == "forced_mate_found":
        return first((("back_rank", "back_rank"),), "mate_pattern")
    if arch == "missed_checkmate":
        return "checks_first"
    if arch == "allowed_checkmate":
        return first((("back_rank", "back_rank"),), "king_escape")
    if arch == "hanging_piece_blunder":
        return "count_defenders" if f["reply_hits_moved"] else "loose_piece"
    if arch == "tactical_blunder":
        return first((("back_rank", "back_rank"), ("fork", "fork_alert"), ("pin", "pin_alert"),
                      ("skewer", "skewer_alert"), ("discovered", "discovered_alert")), "count_defenders")
    if arch == "missed_tactic":
        return first((("fork", "use_fork"), ("pin", "use_pin"), ("skewer", "use_skewer"),
                      ("discovered", "use_discovery")), "win_material")
    if arch == "brilliant_sacrifice":
        return "sacrifice_for_attack"
    if arch == "critical_defensive_save":
        return "only_move"
    if arch == "prophylaxis_king_safety":
        if p["left_files"]:
            return "king_off_open_file"
        if p["left_diagonals"]:
            return "diagonal_safety"
        return "luft_prophylaxis" if wanted == chess.PAWN else "stop_counterplay"
    if arch == "opening_mistake":
        if op["early_queen"]:
            return "queen_not_early"
        if op["moved_twice"]:
            return "one_piece_once"
        return "castle_early" if ev["opening"]["mine"]["king_stuck_in_open_center"] else "develop_before_attack"
    if arch == "opening_book_plan":
        if board.is_castling(move):
            return "castle_early"
        return "control_center" if move.to_square in be.CORE else None
    if arch == "positional_upgrade":
        pairs = (("outpost", "outpost"), ("seventh_rank", "rook_seventh"), ("open_file", "rook_open_file"),
                 ("bishop_pair", "bishop_pair"), ("passed_pawn", "push_passer"))
        return next((v for k, v in pairs if k in f["gains"]), None)
    if arch == "positional_mistake":
        if d["bishop_pair"] == "lost":
            return "bishop_pair"
        if d["new_isolated"] or d["new_doubled"]:
            return "pawn_weakness"
        return "king_shelter" if d["king_danger"] >= 3 else None
    if arch == "endgame_technique":
        passers = ev["endgame"]["after_played"]["passers"]
        if any(x["unstoppable"] for x in passers):
            return "square_rule"
        if moved == chess.PAWN and any(x["square"] == N(move.to_square) for x in passers):
            return "push_passer"
        if moved == chess.ROOK and any(("own", N(move.to_square)) in x["rooks_behind"] for x in passers):
            return "rook_behind_passer"
        return "king_active" if moved == chess.KING else None
    if arch == "endgame_blunder":
        if wanted == chess.KING:
            return "king_active"
        return "opposition" if ev["endgame"]["before"]["opposition"] else None
    return None


def build_plan(fen, played_uci, best_pv, played_pv=(), cp_best=0, cp_played=0,
               mate_best=None, mate_played=None, gap=0, is_book=False):
    """The Coaching Decision Plan. best_pv starts with the engine move; played_pv follows the played move."""
    board = chess.Board(fen)
    move = chess.Move.from_uci(played_uci)
    if move not in board.legal_moves:
        raise ValueError("illegal played move")
    pv = [chess.Move.from_uci(u) for u in best_pv]
    if not pv or pv[0] not in board.legal_moves:
        pv = [move]
    best, me = pv[0], board.turn
    same = best == move
    ref = [chess.Move.from_uci(u) for u in played_pv] or (pv[1:] if same else [])
    if same:
        cp_played, mate_played = cp_best, mate_best

    ev = be.evaluate(board, move, best, pv, ref)
    after = be.after_move(board, move)
    reply = ref[0] if ref and ref[0] in after.legal_moves else None
    loss = 0 if same else max(0, cp_best - cp_played)
    pg, bg = geometry(board, move), geometry(board, best)
    rg = geometry(after, reply) if reply else {"tags": set(), "attacks": [], "arrows": []}
    taken = 1 if board.is_en_passant(move) else VAL.get(board.piece_type_at(move.to_square), 0)
    victim = after.piece_type_at(reply.to_square) if reply else None
    mate_now = after.is_checkmate() or bool(mate_played and mate_played > 0)
    sacrificed = sacrifice_points(board, move)
    routine = board.is_capture(move) and taken >= VAL[board.piece_type_at(move.from_square)]
    op = ev["opening"]["played"]
    f = {
        "loss": loss,
        "mate_now": mate_now,
        "allowed_mate": not same and (bool(mate_played and mate_played < 0 and not (mate_best or 0) < 0)
                                      or any("#" in x for x in ev["lines"]["threats_allowed"])),
        "missed_mate": bool(mate_best and mate_best > 0 and not mate_now),
        "free_capture": bool(victim not in (None, chess.PAWN) and be.see(after, reply.to_square) - taken >= 2),
        "reply_hits_moved": bool(reply and reply.to_square == move.to_square),
        "line_loses": ev["lines"]["played"]["material"] <= -2,
        "reply_tactic": bool(rg["tags"] & TACTICS),
        "best_tactic": bool(bg["tags"] & TACTICS) or ev["lines"]["best"]["material"] >= 2,
        "sacrifice": sacrificed >= 2 and cp_played >= -100,
        "only_move": gap >= 150 and not routine,
        "prophylactic": is_prophylactic(board, best, ev),
        "book": is_book,
        "capture": board.is_capture(move),
        "opening": board.fullmove_number <= 10,
        "principle_broken": board.fullmove_number <= 14 and (op["moved_twice"] or op["early_queen"]),
        "endgame": be.non_pawn_material(board) <= 13,
        "gains": positional_gains(board, move, ev),
    }
    arch = classify(f)
    good = loss <= 60
    main = {"tactical_blunder": rg, "allowed_checkmate": rg, "missed_tactic": bg,
            "missed_checkmate": bg}.get(arch, pg)["tags"]

    d = ev["delta"]["played"]
    flags = (("only_move", f["only_move"] and good), ("sacrifice", f["sacrifice"] and good),
             ("counterplay", bool(ev["lines"]["counterplay"]) and not good),
             ("early_queen", op["early_queen"]), ("moved_twice", op["moved_twice"]),
             ("bishop_pair_lost", d["bishop_pair"] == "lost"),
             ("new_pawn_weakness", bool(d["new_isolated"] or d["new_doubled"])),
             ("king_exposed", ev["lines"]["king_safety_swing"] <= -3))
    themes = set(pg["tags"] if good else rg["tags"] | bg["tags"])
    themes |= {k for k, on in flags if on} | set(f["gains"] if good else ())

    es = eval_summary(me, cp_best, cp_played, mate_best, mate_played, gap)
    ms = material_summary(board, ev)
    pro, lines = ev["prophylaxis"], ev["lines"]
    mate = mate_played if mate_now or f["allowed_mate"] else mate_best if f["missed_mate"] else None
    slots = {
        "mover": side(me), "opponent": side(not me), "move_number": board.fullmove_number,
        "played_san": board.san(move), "best_san": board.san(best),
        "reply_san": after.san(reply) if reply else None,
        "played_piece": chess.piece_name(board.piece_type_at(move.from_square)), "played_to": N(move.to_square),
        "best_piece": chess.piece_name(board.piece_type_at(best.from_square)), "best_to": N(best.to_square),
        "played_attacks": pg["attacks"], "best_attacks": bg["attacks"], "reply_attacks": rg["attacks"],
        "hung": [{"square": s, "piece": chess.piece_name(after.piece_type_at(chess.SQUARE_NAMES.index(s)))}
                 for s in lines["hung"]],
        "threats_now": lines["threats_now"], "threats_allowed": lines["threats_allowed"],
        "threats_stopped": lines["threats_stopped"], "counterplay": lines["counterplay"],
        "left_files": pro["left_files"], "left_diagonals": pro["left_diagonals"],
        "new_defenders": pro["new_defenders"], "denied_squares": pro["denied_squares"],
        "mate_in": abs(mate) if mate else None, "tempo_on_queen": op["tempo_on_queen"],
        "sacrificed_points": sacrificed if f["sacrifice"] else 0, "gains": f["gains"],
        "passers": ev["endgame"]["after_played"]["passers"],
    }

    chain = [{"kind": "your_move", "san": slots["played_san"], "attacks": pg["attacks"]}]
    if not good:
        if reply:
            chain.append({"kind": "reply", "san": slots["reply_san"], "attacks": rg["attacks"]})
        chain.append({"kind": "better_move", "san": slots["best_san"], "attacks": bg["attacks"]})
    elif f["only_move"]:
        chain.append({"kind": "only_move", "second_best": es["second_best"]})
    if ms["who_gains_material"]:
        points = abs(ms["played_line_change"] if ms["played_line_change"] < 0 else ms["best_line_change"])
        chain.append({"kind": "material", "who": ms["who_gains_material"], "points": points})
    chain.append({"kind": "eval", "before": es["before"], "after": es["after"], "better_side": es["better_side"]})

    main_tactic = sorted(main & TACTICS)
    return {
        "archetype": arch,
        "tone": "praise" if arch == "prophylaxis_king_safety" and good else TONES[arch],
        "tip_title_key": arch + ("." + main_tactic[0] if main_tactic else ""),
        "lesson_key": pick_lesson(arch, main, f, ev, board, move, best),
        "secondary_themes": sorted(themes),
        "eval_summary": es, "material_summary": ms, "primary_fact_slots": slots, "reason_chain": chain,
        "step_visuals": {"best_steps": step_visuals(board, pv), "played_steps": step_visuals(board, [move] + ref)},
    }


# ---------------------------------------------------------------- self-test
def _self_test():
    kb1 = "2rq1rk1/pp1bppbp/3p1np1/8/3NP3/2N1BP2/PPPQ2PP/2KR3R w - - 0 12"
    mate = "6k1/5ppp/8/8/8/8/5PPP/4R1K1 w - - 0 30"
    luft = "3r2k1/5ppp/8/8/R7/8/5PPP/6K1 w - - 0 30"
    mid = "r2q1rk1/pp2bppp/2n2n2/8/8/2N2N2/PP2BPPP/R2Q1RK1 w - - 0 14"
    ng5 = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
    gift = "r1bq1rk1/pppn1ppp/4p3/3pP3/3P4/3B1N2/PPP2PPP/R1BQK2R w KQ - 0 9"
    open_ = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
    cases = [
        ("forced_mate_found", mate, "e1e8", "e1e8", "", dict(cp_best=10000, mate_best=1)),
        ("missed_checkmate", mate, "h2h3", "e1e8", "g8f8", dict(cp_best=10000, cp_played=500, mate_best=1)),
        ("allowed_checkmate", luft, "a4a7", "h2h3 d8e8", "d8d1", dict(cp_played=-10000, mate_played=-1)),
        ("hanging_piece_blunder", ng5, "f3g5", "f1b5 a7a6", "d8g5", dict(cp_best=30, cp_played=-320)),
        ("tactical_blunder", "4k3/8/8/8/1n6/8/8/3QK3 w - - 0 30", "d1a1", "d1d2", "b4c2 e1d2 c2a1",
         dict(cp_best=600)),
        ("missed_tactic", "r3k3/8/8/3N4/8/8/5PPP/6K1 w - - 0 30", "h2h3", "d5c7 e8d7 c7a8", "e8f7",
         dict(cp_best=600)),
        ("brilliant_sacrifice", gift, "d3h7", "d3h7 g8h7 f3g5 h7g8 d1h5", "", dict(cp_best=300, gap=200)),
        ("prophylaxis_king_safety", kb1, "g2g4", "c1b1 a7a6 g2g4", "c8c3 d2c3 f6e4",
         dict(cp_best=130, cp_played=-10)),
        ("critical_defensive_save", luft, "h2h3", "h2h3 d8e8", "", dict(gap=800)),
        ("opening_mistake", open_, "d1h5", "g1f3 b8c6", "b8c6", dict(cp_best=35, cp_played=-30)),
        ("opening_book_plan", chess.STARTING_FEN, "e2e4", "e2e4 e7e5", "", dict(cp_best=30, is_book=True)),
        ("positional_upgrade", mid, "a1c1", "a1c1 a8c8", "", dict(cp_best=30, gap=20)),
        ("positional_mistake", mid, "f3e1", "a1c1 a8c8", "a8c8", dict(cp_best=30, cp_played=-50)),
        ("endgame_technique", "8/5k2/8/3P4/3K4/8/8/8 w - - 0 50", "d5d6", "d5d6 f7e8", "",
         dict(cp_best=500, gap=100)),
        ("endgame_blunder", "8/4k3/8/8/8/3K4/4P3/8 w - - 0 50", "e2e4", "d3e4 e7e6", "e7e6",
         dict(cp_best=500)),
        ("solid_plan", mid, "a2a3", "a2a3", "", dict(cp_best=30, gap=10)),
    ]
    plans, times, fails = {}, [], []

    def check(name, ok):
        print("  %s %s" % ("OK  " if ok else "FAIL", name))
        if not ok:
            fails.append(name)

    print("chess_classifier: %s" % ("loaded" if be.cc else "MISSING (fallbacks in use)"))
    for want, fen, played, pv, ref, kw in cases:
        start = time.time()
        plan = build_plan(fen, played, pv.split(), ref.split(), **kw)
        times.append((time.time() - start) * 1000)
        plans[want] = plan
        check("%s (%.1f ms)%s" % (want, times[-1], "" if plan["archetype"] == want else " got " + plan["archetype"]),
              plan["archetype"] == want and plan["lesson_key"] in list(LESSONS) + [None]
              and bool(plan["step_visuals"]["played_steps"]))

    def arrow(arch, line, i, frm, to):
        steps = plans[arch]["step_visuals"][line]
        return len(steps) > i and any(a["from"] == frm and a["to"] == to for a in steps[i]["threat_arrows"])

    check("16 archetypes, 25+ lessons", len(TONES) == 16 and len(plans) == 16 and len(LESSONS) >= 25)
    check("Kb1 lesson is king_off_open_file",
          plans["prophylaxis_king_safety"]["lesson_key"] == "king_off_open_file")
    check("g4 draws the c8 to c1 x-ray", arrow("prophylaxis_king_safety", "played_steps", 0, "c8", "c1"))
    check("Nc2+ draws both fork arrows", arrow("tactical_blunder", "played_steps", 1, "c2", "a1")
          and arrow("tactical_blunder", "played_steps", 1, "c2", "e1"))
    check("Ng5 line loses a knight",
          plans["hanging_piece_blunder"]["material_summary"]["lost_in_played_line"] == ["knight"])
    check("only move reports the second best", any(
        x["kind"] == "only_move" for x in plans["critical_defensive_save"]["reason_chain"]))
    print("build_plan(): max %.1f ms, average %.1f ms" % (max(times), sum(times) / len(times)))
    print("%d failed" % len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(_self_test())
