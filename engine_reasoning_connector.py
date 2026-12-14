# -*- coding: utf-8 -*-
import os, sys, threading, subprocess
import chess
import chess.engine

_LOCK = threading.Lock()
_CACHE = {}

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

def _score_to_cp(score_obj, turn):
    pov = score_obj.white()
    if pov.is_mate():
        m = pov.mate()
        return (10000 - abs(m) * 10) if m > 0 else (-10000 + abs(m) * 10)
    return int(pov.score(mate_score=10000) or 0)

def _format_score(score_obj, turn):
    pov = score_obj.white()
    if pov.is_mate():
        m = pov.mate()
        return ("+M" + str(abs(m))) if m > 0 else ("-M" + str(abs(m)))
    cp = (pov.score() or 0) / 100.0
    return ("%+.2f" % cp)

def analyze_tactic_reasoning(fen, played_uci=None, depth=12, time_limit=0.22):
    """
    Real Stockfish MultiPV=2 tactical reasoning connector:
    - Computes why the best move is the ONLY winning move (eval gap vs 2nd best)
    - Returns a 6-ply SAN Principal Variation (continuation line)
    - Detects checkmate threats, captures, checks, and quiet winning moves
    """
    cache_key = (fen, played_uci or "")
    if cache_key in _CACHE:
        return _CACHE[cache_key]

    try:
        board = chess.Board(fen)
    except Exception as e:
        return {"ok": False, "error": "Invalid FEN: " + str(e)}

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
                return {"ok": False, "error": "No PV returned"}

            best_info = infos[0]
            best_pv = best_info["pv"]
            best_move = best_pv[0]
            best_san = board.san(best_move)
            best_eval_str = _format_score(best_info["score"], board.turn)
            best_cp = _score_to_cp(best_info["score"], board.turn)

            # Build 6-ply continuation line in SAN
            tmp = board.copy()
            pv_sans = []
            for mv in best_pv[:8]:
                if mv in tmp.legal_moves:
                    pv_sans.append(tmp.san(mv))
                    tmp.push(mv)
                else:
                    break

            # Compare against 2nd best move to explain WHY it is a GM-level unique move
            alt_text = ""
            gap_cp = 0
            if len(infos) > 1 and infos[1].get("pv"):
                alt_move = infos[1]["pv"][0]
                alt_san = board.san(alt_move)
                alt_eval_str = _format_score(infos[1]["score"], board.turn)
                alt_cp = _score_to_cp(infos[1]["score"], board.turn)
                gap_cp = best_cp - alt_cp
                alt_text = "2nd best %s (%s) loses %.1f pawns of advantage." % (
                    alt_san, alt_eval_str, max(0.0, gap_cp / 100.0)
                )

            # Classify tactical nature of the best move
            is_cap = board.is_capture(best_move)
            board.push(best_move)
            is_chk = board.is_check()
            is_mate = board.is_checkmate()
            board.pop()

            if is_mate:
                motif = "Forced Checkmate"
            elif is_chk and is_cap:
                motif = "Forcing Check-Capture"
            elif is_chk:
                motif = "Forcing Check"
            elif is_cap:
                motif = "Tactical Capture"
            else:
                motif = "Quiet GM Move (Non-obvious)"

            only_move_tag = "Only Winning Move! " if gap_cp >= 180 else ""
            turn_lbl = "White" if board.turn == chess.WHITE else "Black"
            summary = "%s%s to play %s (%s) [%s]. %s" % (only_move_tag, turn_lbl, best_san, best_eval_str, motif, alt_text)
            _unused = ("%s%s (%s) [%s]. %s" % (
                only_move_tag, best_san, best_eval_str, motif, alt_text
            ))

            res = {
                "ok": True,
                "best_move_uci": best_move.uci(),
                "best_move_san": best_san,
                "eval": best_eval_str,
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
