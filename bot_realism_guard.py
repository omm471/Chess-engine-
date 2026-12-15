# -*- coding: utf-8 -*-
"""
Bot Realism Guard for Johnny Chess (Python 3.7+ stdlib + python-chess).
Prevents >= 1000 ELO bots from ignoring obvious free/winning hanging Queen captures.
"""
import json
import chess
from flask import request

PIECE_VAL = {
    chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3,
    chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100,
}

def _find_free_queen_capture(board):
    opp = not board.turn
    best_cap = None
    best_score = -1
    for m in board.legal_moves:
        captured = board.piece_at(m.to_square)
        if not captured or captured.piece_type != chess.QUEEN:
            continue
        attacker = board.piece_at(m.from_square)
        att_val = PIECE_VAL.get(attacker.piece_type, 9) if attacker else 9
        defended = board.is_attacked_by(opp, m.to_square)
        # Take if Queen is undefended OR we capture with a cheaper piece (P/N/B/R)
        if (not defended) or (att_val <= 5):
            # Quick safety check: don't walk into immediate mate-in-1
            b2 = board.copy(stack=False)
            b2.push(m)
            if b2.is_checkmate():
                return m
            walks_into_mate = False
            for reply in b2.legal_moves:
                b3 = b2.copy(stack=False)
                b3.push(reply)
                if b3.is_checkmate():
                    walks_into_mate = True
                    break
            if walks_into_mate:
                continue
            score = (100 if not defended else 50) + (10 - att_val)
            if score > best_score:
                best_score = score
                best_cap = m
    return best_cap

def register_bot_realism_guard(app):
    @app.after_request
    def _guard_bot_hanging_queen(response):
        try:
            path = (request.path or "").lower()
            if request.method != "POST" or response.status_code != 200 or not response.is_json:
                return response
            if not any(k in path for k in ("move", "bot", "engine", "play")):
                return response
            if "puzzle" in path or "analyze" in path or "report" in path:
                return response

            req_data = request.get_json(silent=True) or {}
            fen = req_data.get("fen")
            if not fen or not isinstance(fen, str):
                return response

            bot_elo = req_data.get("elo") or req_data.get("bot_elo") or req_data.get("rating") or 1500
            try:
                bot_elo = int(float(bot_elo))
            except Exception:
                bot_elo = 1500
            if bot_elo < 1000:
                return response

            res_data = response.get_json(silent=True)
            if not isinstance(res_data, dict):
                return response

            move_key = None
            for k in ("move", "bot_move", "best_move", "uci"):
                if isinstance(res_data.get(k), str) and len(res_data[k]) in (4, 5):
                    move_key = k
                    break
            if not move_key:
                return response

            board = chess.Board(fen)
            chosen = chess.Move.from_uci(res_data[move_key])
            if chosen not in board.legal_moves:
                return response

            # If bot already captures a Queen or delivers checkmate, keep it
            cap_now = board.piece_at(chosen.to_square)
            if cap_now and cap_now.piece_type == chess.QUEEN:
                return response
            b_chosen = board.copy(stack=False)
            b_chosen.push(chosen)
            if b_chosen.is_checkmate():
                return response

            q_cap = _find_free_queen_capture(board)
            if not q_cap:
                return response

            # Override with the obvious hanging Queen capture and keep all response fields synced
            uci_new = q_cap.uci()
            san_new = board.san(q_cap)
            board.push(q_cap)
            res_data[move_key] = uci_new
            if "uci" in res_data:
                res_data["uci"] = uci_new
            if "san" in res_data:
                res_data["san"] = san_new
            if "from" in res_data:
                res_data["from"] = uci_new[:2]
            if "to" in res_data:
                res_data["to"] = uci_new[2:4]
            if "fen" in res_data:
                res_data["fen"] = board.fen()

            response.set_data(json.dumps(res_data))
        except Exception:
            pass
        return response
