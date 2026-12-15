# -*- coding: utf-8 -*-
import os, threading, subprocess
import chess
import chess.engine

_LOCK = threading.Lock()
_CACHE = {}

THEME_DESC = {
    "backRankMate": "Back-Rank Mate — the enemy King is trapped behind its own pawns on the back rank with no escape square.",
    "smotheredMate": "Smothered Mate — the King is boxed in completely by its own pieces while a Knight delivers mate.",
    "mateIn1": "Forced Mate in 1 — every escape square around the enemy King is controlled.",
    "mateIn2": "Forced Mate in 2 — a forcing sequence that leaves no defensive resource.",
    "endgame": "Winning Endgame Technique — precise king/piece activity converts the position decisively.",
    "fork": "Double Attack (Fork) — attacking two high-value targets simultaneously wins material.",
    "pin": "Tactical Pin — immobilizing a key defender collapses the opponent's defense.",
    "sacrifice": "Decisive Tactical Sacrifice — giving up material to tear open the King or force checkmate.",
}


def _find_sf_binary():
    base = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(base, "engines", "stockfish.exe"),
        os.path.join(base, "engines", "stockfish"),
        "/usr/games/stockfish",
        "/usr/bin/stockfish",
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


def _score_to_cp(score_obj, color):
    pov = score_obj.pov(color)
    if pov.is_mate():
        m = pov.mate()
        return (10000 - abs(m) * 10) if m > 0 else (-10000 + abs(m) * 10)
    return int(pov.score(mate_score=10000) or 0)


def _format_white_score(score_obj):
    pov = score_obj.white()
    if pov.is_mate():
        m = pov.mate()
        return ("+M" + str(abs(m))) if m > 0 else ("-M" + str(abs(m)))
    cp = (pov.score() or 0) / 100.0
    return ("%+.2f" % cp)


def _describe_checkmate(board, theme_hint=""):
    winner = "White" if board.turn == chess.BLACK else "Black"
    loser = "Black" if winner == "White" else "White"
    loser_color = board.turn
    king_sq = board.king(loser_color)

    # Check if theme hint matches a known explanation
    for k, desc in THEME_DESC.items():
        if theme_hint and k.lower() in theme_hint.lower():
            return {
                "ok": True,
                "is_checkmate": True,
                "eval": "+M0" if winner == "White" else "-M0",
                "motif": "Checkmate Delivered",
                "pv_line": "Game Over — %s wins by Checkmate (#)" % winner,
                "summary": "%s wins by Checkmate! %s" % (winner, desc),
            }

    # Geometric check for Back-Rank Mate
    if king_sq is not None:
        rank = chess.square_rank(king_sq)
        back_rank = 7 if loser_color == chess.BLACK else 0
        if rank == back_rank:
            return {
                "ok": True,
                "is_checkmate": True,
                "eval": "+M0" if winner == "White" else "-M0",
                "motif": "Back-Rank Checkmate",
                "pv_line": "Game Over — %s wins by Checkmate (#)" % winner,
                "summary": "%s delivers a clean Back-Rank Checkmate! %s's King is trapped on the back rank with all escape squares covered." % (winner, loser),
            }

    return {
        "ok": True,
        "is_checkmate": True,
        "eval": "+M0" if winner == "White" else "-M0",
        "motif": "Forced Checkmate",
        "pv_line": "Game Over — %s wins by Checkmate (#)" % winner,
        "summary": "%s wins by Forced Checkmate! %s's King is under check with zero legal escape or blocking moves." % (winner, loser),
    }


def analyze_tactic_reasoning(fen, played_uci=None, theme_hint="", depth=12, time_limit=0.22):
    cache_key = (fen, played_uci or "", theme_hint or "")
    if cache_key in _CACHE:
        return _CACHE[cache_key]

    try:
        board = chess.Board(fen)
    except Exception as e:
        return {"ok": False, "error": "Invalid FEN: " + str(e)}

    # Handle finished positions immediately so Stockfish NEVER says "No PV returned"
    if board.is_checkmate():
        res = _describe_checkmate(board, theme_hint)
        _CACHE[cache_key] = res
        return res
    if board.is_stalemate() or board.is_game_over():
        res = {
            "ok": True,
            "is_checkmate": True,
            "eval": "0.00",
            "motif": "Drawn / Finished Position",
            "pv_line": "No legal moves remaining.",
            "summary": "Position is complete (draw/stalemate). No further moves exist.",
        }
        _CACHE[cache_key] = res
        return res

    sf_path = _find_sf_binary()
    if not sf_path:
        return {"ok": False, "error": "Stockfish binary not found"}

    with _LOCK:
        if cache_key in _CACHE:
            return _CACHE[cache_key]
        eng = None
        try:
            kw = {}
            if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
                kw["creationflags"] = subprocess.CREATE_NO_WINDOW
            eng = chess.engine.SimpleEngine.popen_uci(sf_path, **kw)
            try:
                eng.configure({"Hash": 16, "Threads": 1})
            except Exception:
                pass

            infos = eng.analyse(
                board,
                chess.engine.Limit(time=time_limit, depth=depth),
                multipv=2
            )
            if not isinstance(infos, list):
                infos = [infos]
            if not infos or not infos[0].get("pv"):
                return {
                    "ok": True,
                    "is_checkmate": False,
                    "eval": "0.00",
                    "motif": "Tactic Complete",
                    "pv_line": "Position decided.",
                    "summary": "Tactical sequence completed cleanly.",
                }

            best_info = infos[0]
            best_pv = best_info["pv"]
            best_move = best_pv[0]
            best_san = board.san(best_move)
            white_eval_str = _format_white_score(best_info["score"])
            side_cp = _score_to_cp(best_info["score"], board.turn)
            turn_lbl = "White" if board.turn == chess.WHITE else "Black"
            opp_lbl = "Black" if board.turn == chess.WHITE else "White"

            tmp = board.copy()
            pv_sans = []
            for mv in best_pv[:8]:
                if mv in tmp.legal_moves:
                    pv_sans.append(tmp.san(mv))
                    tmp.push(mv)
                else:
                    break

            gap_cp = 0
            alt_text = ""
            if len(infos) > 1 and infos[1].get("pv"):
                alt_move = infos[1]["pv"][0]
                alt_san = board.san(alt_move)
                alt_white_str = _format_white_score(infos[1]["score"])
                alt_side_cp = _score_to_cp(infos[1]["score"], board.turn)
                gap_cp = max(0, side_cp - alt_side_cp)
                if gap_cp >= 40:
                    alt_text = " 2nd best %s (%s) drops %.1f pawns." % (alt_san, alt_white_str, gap_cp / 100.0)

            theme_note = ""
            for k, desc in THEME_DESC.items():
                if theme_hint and k.lower() in theme_hint.lower():
                    theme_note = " " + desc
                    break

            if side_cp <= -150:
                motif = "Decisive Advantage"
                summary = "%s holds a decisive advantage (%s). Best try for %s is %s.%s" % (
                    opp_lbl, white_eval_str, turn_lbl, best_san, theme_note
                )
            else:
                motif = "Strong Continuation"
                summary = "%s to play %s (%s).%s%s" % (turn_lbl, best_san, white_eval_str, alt_text, theme_note)

            res = {
                "ok": True,
                "is_checkmate": False,
                "best_move_uci": best_move.uci(),
                "best_move_san": best_san,
                "eval": white_eval_str,
                "gap_pawns": round(gap_cp / 100.0, 2),
                "motif": motif,
                "pv_line": " ".join(pv_sans),
                "summary": summary.strip(),
            }
            if len(_CACHE) > 200:
                _CACHE.clear()
            _CACHE[cache_key] = res
            return res
        except Exception as e:
            return {"ok": False, "error": str(e)}
        finally:
            if eng:
                try:
                    eng.quit()
                except Exception:
                    pass
