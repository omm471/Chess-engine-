# -*- coding: utf-8 -*-
"""Johnny Chess coach: one entry point over the coach_nlg package.

analyze() keeps every key the existing route and panel read, and adds rich sections.
All scores are from the mover's side.
"""
import json
import time

import chess

from coach_nlg import archetypes as ar
from coach_nlg import board_evaluator as be
from coach_nlg import phrase_bank_en as en
from coach_nlg import phrase_bank_hinglish as hi
from coach_nlg import rich_formatter as rich
from coach_nlg import strategy_kb as kb


def _ucis(line):
    return [m if isinstance(m, str) else m.uci() for m in (line or [])]


def _alternatives(alt_pvs, cp_best):
    out = []
    for alt in alt_pvs or []:
        if isinstance(alt, dict) and alt.get("pv") and (alt.get("cp") is not None or alt.get("mate") is not None):
            out.append({"pv": _ucis(alt["pv"]), "cp": alt.get("cp") or 0, "mate": alt.get("mate")})
    if out and cp_best and out[0]["mate"] is None and abs(-out[0]["cp"] - cp_best) < abs(out[0]["cp"] - cp_best):
        for a in out:  # scores came from White's side for a Black move
            a["cp"], a["mate"] = -a["cp"], None if a["mate"] is None else -a["mate"]
    return out


def _options_en(board, alternatives, played):
    """Engine choices within 0.60 pawns of the best, with the reason for each."""
    sign, scored = (1 if board.turn else -1), []
    for alt in alternatives[:3]:
        line = [chess.Move.from_uci(u) for u in alt["pv"]]
        if line[0] not in board.legal_moves:
            continue
        mate = alt["mate"]
        value = (20000 - abs(mate)) * (1 if mate > 0 else -1) if mate else alt["cp"]
        scored.append((value, alt["cp"], mate, line))
    if not scored:
        return None
    best, bullets = max(x[0] for x in scored), []
    for value, cp, mate, line in sorted(scored, key=lambda x: -x[0]):
        if best - value > 60:
            continue
        legal, b = [], board.copy(stack=False)
        for m in line[:4]:
            if m not in b.legal_moves:
                break
            legal.append(m)
            b.push(m)
        score = ar.eval_text(sign * cp, sign * mate if mate else None)
        if not mate and best > value:
            score += ", %.2f behind the best" % ((best - value) / 100.0)
        text = "%s%s [%s]: %s" % (board.san(line[0]), " (played)" if line[0] == played else "", score,
                                  " ".join(en.why(board, line[0])[:2]))
        bullets.append(text + (" Line: %s." % board.variation_san(legal) if len(legal) > 1 else ""))
    intro = ("There were %d good ways. Here is why each one works." % len(bullets) if len(bullets) > 1
             else "The other options fall well short; this was the one that works." if len(scored) > 1
             else "This is the engine's top choice.")
    return {"title": "Other options", "intro": intro, "bullets": bullets, "tone": "neutral"}


def _context_en(board, history, win_before, bad):
    """Why the evaluation may already look ugly."""
    c, notes = board.turn, []
    who, game = ar.side(c), hi._replay(board, history, None)
    balance = be.material(board, c)
    if balance <= -3:
        since = ""
        if game:
            sign, trail = 1 if c else -1, game[2]
            before = [0] + [sign * t[2] for t in trail]
            for i in range(len(trail) - 1, -1, -1):
                number, victim, value = trail[i]
                if sign * value <= -3 < before[i]:
                    if victim:
                        since = " The gap opened on move %d, when a %s fell." % (number, chess.piece_name(victim))
                    break
        notes.append("%s was already %d points of material down, so the evaluation was low before this move.%s"
                     % (who, -balance, since))
    if win_before <= 10:
        notes.append("The position was already very difficult before this move, so it is not all this move's fault.")
    if bad:
        if game and board.fullmove_number <= 15:
            for square, pid in sorted(game[0].items()):
                if game[1].get(pid, 0) >= 3 and board.color_at(square) == c and board.piece_type_at(square) in (2, 3, 4, 5):
                    notes.append("%s's %s has now moved %d times while the rest of the army waits."
                                 % (who, chess.piece_name(board.piece_type_at(square)), game[1][pid]))
        home = be.undeveloped(board, c)
        if len(home) >= 2 and board.fullmove_number >= 6:
            notes.append("Still at home: %s." % ", ".join(
                "the %s on %s" % (chess.piece_name(board.piece_type_at(s)), chess.square_name(s)) for s in sorted(home)))
        king = board.king(c)
        if (be.rel(king, c) == 0 and (king & 7) in (3, 4, 5) and not board.has_castling_rights(c)
                and be.pcs(board, not c, chess.ROOK, chess.QUEEN)):
            notes.append("The king can no longer castle and is still near the centre.")
    if notes:
        return {"title": "Game context", "intro": "A quick look at the whole game, so the bar makes sense.",
                "bullets": notes, "tone": "neutral"}
    return None


def _tactics_and_plan(board, target, line, lang):
    """Two-branch 'what if' section and the strategic plan section."""
    out, san = [], board.san(target)
    branches = kb.explain_branches(board, target, line, lang)
    if branches and branches.get("bullets"):
        out.append({"title": "What if...?" if lang == "en" else "Agar aisa ho toh?",
                    "intro": ("After %s, look at both answers." if lang == "en" else "%s ke baad dono jawab dekho.") % san,
                    "bullets": branches["bullets"], "tone": "neutral"})
    plan = [x["text"] for x in kb.get_strategic_plan(board, target, lang)]
    if plan:
        out.append({"title": "The plan" if lang == "en" else "Aage ka plan",
                    "intro": ("The ideas behind %s:" if lang == "en" else "%s ke peeche ka idea:") % san,
                    "bullets": plan, "tone": "good"})
    return out, plan


def analyze(fen, played_uci, best_pv, played_pv=None, cp_best=0, cp_played=0, mate_best=None, mate_played=None,
            gap=0, is_book=False, history_ucis=None, alt_pvs=None, report_class=None, **_unused):
    board, move = chess.Board(fen), chess.Move.from_uci(played_uci)
    best_pv, played_pv = _ucis(best_pv), _ucis(played_pv)
    book = bool(is_book) or str(report_class or "").lower() == "book"
    plan = ar.build_plan(fen, played_uci, best_pv, played_pv, cp_best or 0, cp_played or 0,
                         mate_best, mate_played, gap or 0, book)
    best = chess.Move.from_uci(plan["step_visuals"]["best_steps"][0]["uci"])
    history = _ucis(history_ucis)
    if history and history[-1] == played_uci and hi._replay(board, history, None) is None:
        history = history[:-1]  # the list already included the move being explained
    alternatives = _alternatives(alt_pvs, cp_best or 0)
    essays = {"en": en.compose(plan, fen),
              "hinglish": hi.compose(plan, fen, alternatives=alternatives, history=history or None)}
    good = essays["en"]["sections"][0]["tone"] == "good"
    target, line = (move, played_pv or best_pv) if good else (best, best_pv)
    slots = plan["primary_fact_slots"]
    p, b = slots["played_san"], slots["best_san"]

    steps = {branch: [dict(x, hinglish=y["hinglish"]) for x, y in
                      zip(essays["en"][branch], essays["hinglish"][branch])]
             for branch in ("played_steps", "best_steps")}
    out = {"archetype": plan["archetype"], "played_san": p, "best_san": b, "is_best": p == b,
           "report_class": report_class, "eval_summary": plan["eval_summary"],
           "material_summary": plan["material_summary"], "played_steps": steps["played_steps"],
           "best_steps": steps["best_steps"], "route_visuals": kb.route_visuals(board, best_pv or [played_uci])}
    for lang, essay in essays.items():
        extras, plan_notes = _tactics_and_plan(board, target, line, lang)
        if lang == "en":
            extras += [s for s in (_options_en(board, alternatives, move),
                                   _context_en(board, history or None, plan["eval_summary"]["win_pct_before"], not good))
                       if s]
        essay["sections"][-1:-1] = extras  # before the bottom line
        essay["key_takeaway"] = essay["key_takeaway"] or (plan_notes[0] if plan_notes else "")
        full = rich.format_essay_rich(essay)
        first = full["sections"][0]
        out[lang] = {
            # keys the existing panel already reads
            "badge_tag": full["headline"], "headline": "%s: %s" % (p, full["headline"]),
            "coach_summary": " ".join([first["intro"]] + first["bullets"][:2]),
            "key_takeaway": full["key_takeaway"],
            "played_breakdown": "" if good else " ".join(x[lang] for x in steps["played_steps"][1:3]),
            "best_breakdown": "" if p == b else " ".join(x[lang] for x in steps["best_steps"][:2]),
            # new rich keys
            "tip_title": full["tip_title"], "key_takeaway_html": full["key_takeaway_html"],
            "sections": full["sections"],
        }
    return out


# ---------------------------------------------------------------- self-test
def _self_test():
    fails, times = [], []

    def check(name, ok):
        print("%s %s" % ("OK  " if ok else "FAIL", name))
        if not ok:
            fails.append(name)

    def run(*args, **kw):
        start = time.time()
        out = analyze(*args, **kw)
        times.append((time.time() - start) * 1000)
        json.dumps(out)  # the route must be able to send it
        return out

    def find(out, lang, title):
        return next((s for s in out[lang]["sections"] if s["title"] == title), None)

    kb1 = "2rq1rk1/pp1bppbp/3p1np1/8/3NP3/2N1BP2/PPPQ2PP/2KR3R w - - 0 12"
    args = (kb1, "g2g4", ["c1b1", "a7a6", "g2g4"], ["c8c3", "d2c3", "f6e4"], 130, -10, None, None, 0, False)
    out = run(*args)
    check("same call as today's route: old keys present",
          all(out[l][k] is not None for l in ("en", "hinglish") for k in
              ("badge_tag", "headline", "coach_summary", "key_takeaway", "played_breakdown", "best_breakdown")))
    check("every step has both languages and arrows",
          all(s["en"] and s["hinglish"] and "threat_arrows" in s for s in out["played_steps"] + out["best_steps"]))
    check("rich fields on every section", all(
        {"intro_html", "bullets_html", "badge_chips"} <= set(s) for l in ("en", "hinglish") for s in out[l]["sections"]))
    check("Kb1 explanation names the c-file", "c-file" in json.dumps(out["en"]))

    alts = [{"pv": ["c1b1", "a7a6"], "cp": 130}, {"pv": ["h2h4"], "cp": 90}]
    out = run(*args, alt_pvs=alts, report_class="Mistake")
    check("MultiPV options in both languages",
          bool(find(out, "en", "Other options")) and bool(find(out, "hinglish", "Aur kya options the?")))

    game = "g1f3 e7e5 f3g5 b8c6 g5f3 g8f6".split()
    b = chess.Board()
    for u in game:
        b.push(chess.Move.from_uci(u))
    out = run(b.fen(), "f3g5", ["e2e4"], ["h7h6"], 40, -40, None, None, 0, False, game + ["f3g5"])
    check("history (even with the played move appended) gives context",
          bool(find(out, "en", "Game context")) and bool(find(out, "hinglish", "Game ka context")))

    legal = "rn1qkbnr/ppp2p1p/3p2p1/4p3/2B1P1b1/2N2N2/PPPP1PPP/R1BQK2R w KQkq - 0 5"
    out = run(legal, "f3e5", ["f3e5", "d6e5", "d1g4"], [], 150, 150, None, None, 200, False)
    what_if = find(out, "en", "What if...?")
    check("two-branch section finds the mate", bool(what_if) and "Nd5#" in " ".join(what_if["bullets"]))

    black = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"
    check("White-side scores for a Black move are flipped",
          _alternatives([{"pv": ["b8c6"], "cp": 20}], -20)[0]["cp"] == -20)
    out = run(black, "d8g5", ["b8c6", "f1b5"], ["f3g5"], -20, -800, None, None, 0, False)
    check("hanging queen is explained", "queen" in out["en"]["coach_summary"] + out["en"]["played_breakdown"])
    print("analyze(): max %.1f ms, average %.1f ms" % (max(times), sum(times) / len(times)))
    print("%d failed" % len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(_self_test())
