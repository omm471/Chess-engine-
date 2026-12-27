# -*- coding: utf-8 -*-
"""Johnny Chess — Unified Offline Coach Facade (Claude Pass 1-4 primary + v4 fallback)."""
import chess

try:
    from coach_nlg import archetypes as _ar
    from coach_nlg import phrase_bank_en as _pb_en
    from coach_nlg import phrase_bank_hinglish as _pb_hi
    _HAS_PASS4 = True
except Exception:
    _HAS_PASS4 = False

try:
    from coach_nlg import gm_coach_v4 as _v4
except Exception:
    _v4 = None

_BADGE_MAP = {
    "brilliant": ("Brilliant !!", "Brilliant !!"),
    "great": ("Great !", "Great !"),
    "best": ("Best", "Best"),
    "excellent": ("Excellent", "Excellent"),
    "good": ("Good", "Good"),
    "book": ("Book", "Book"),
    "inaccuracy": ("Inaccuracy ?!", "Inaccuracy ?!"),
    "mistake": ("Mistake ?", "Mistake ?"),
    "miss": ("Miss", "Miss"),
    "blunder": ("Blunder ??", "Blunder ??"),
}


def analyze(fen, played_uci, best_pv, played_pv=None, cp_best=0, cp_played=0,
            mate_best=None, mate_played=None, gap=0, is_book=False,
            history_ucis=None, alt_pvs=None, report_class=None):
    if not _HAS_PASS4:
        if _v4 is not None:
            return _v4.analyze(
                fen, played_uci, best_pv, played_pv=played_pv, cp_best=cp_best, cp_played=cp_played,
                mate_best=mate_best, mate_played=mate_played, gap=gap, is_book=is_book,
                history_ucis=history_ucis, alt_pvs=alt_pvs, report_class=report_class
            )
        raise RuntimeError("No coach NLG backend available")

    board = chess.Board(fen)
    move = chess.Move.from_uci(played_uci)
    bpv = list(best_pv or [played_uci])
    ppv = list(played_pv or [])
    best_mv = chess.Move.from_uci(bpv[0]) if bpv else move

    plan = _ar.build_plan(
        fen, played_uci, bpv, played_pv=ppv,
        cp_best=int(cp_best or 0), cp_played=int(cp_played or 0),
        mate_best=mate_best, mate_played=mate_played,
        gap=int(gap or 0), is_book=bool(is_book)
    )

    en_out = _pb_en.compose(plan, fen)
    hi_out = _pb_hi.compose(
        plan, fen,
        alternatives=alt_pvs or None,
        history=history_ucis or None,
        address_mover=True
    )

    def _merge_steps(en_steps, hi_steps):
        merged = []
        for i, st in enumerate(en_steps):
            row = dict(st)
            if i < len(hi_steps) and hi_steps[i].get("hinglish"):
                row["hinglish"] = hi_steps[i]["hinglish"]
            else:
                row["hinglish"] = row.get("en", "")
            merged.append(row)
        return merged

    best_steps = _merge_steps(en_out["best_steps"], hi_out["best_steps"])
    played_steps = _merge_steps(en_out["played_steps"], hi_out["played_steps"])

    es = plan["eval_summary"]
    arch = plan["archetype"]
    rc = str(report_class or "").strip().lower()
    if rc in _BADGE_MAP:
        b_en, b_hi = _BADGE_MAP[rc]
    else:
        b_en = en_out["headline"]
        b_hi = hi_out["headline"]

    is_good = (arch in _pb_en.GOOD) or (rc in ("brilliant", "great", "best", "excellent", "good", "book"))
    loss_pts = round(float(es.get("loss_pawns", 0.0)), 1)

    return {
        "ok": True,
        "archetype": arch,
        "best_san": board.san(best_mv),
        "played_san": board.san(move),
        "is_best": bool(move == best_mv) or is_good,
        "eval_best_str": es.get("before", "0.0"),
        "eval_played_str": es.get("after", "0.0"),
        "points_lost": loss_pts,
        "best_steps": best_steps,
        "played_steps": played_steps,
        "en": {
            "badge_tag": b_en,
            "headline": en_out["headline"],
            "sections": en_out["sections"],
            "coach_summary": " ".join(s["intro"] for s in en_out["sections"] if s.get("intro")),
            "tip_title": en_out.get("tip_title"),
            "key_takeaway": en_out.get("key_takeaway"),
        },
        "hinglish": {
            "badge_tag": b_hi,
            "headline": hi_out["headline"],
            "sections": hi_out["sections"],
            "coach_summary": " ".join(s["intro"] for s in hi_out["sections"] if s.get("intro")),
            "tip_title": hi_out.get("tip_title"),
            "key_takeaway": hi_out.get("key_takeaway"),
        },
    }
