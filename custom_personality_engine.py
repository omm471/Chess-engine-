"""
custom_personality_engine.py (v5.3) — Complete 4-Pillar Bot Engine & Cross-Platform RAM Guard
- Pillar 1: Negamax + Alpha-Beta + MVV-LVA + Quiescence Search (<= 180ms) for <= 1300 ELO
            (Strict try/finally pop safety & isolated board copy -> zero stack corruption!)
- Pillar 2: Authentic ELO Scaling (Multi-PV + Gaussian Noise + Softmax across 400..3300)
- Pillar 3: Distinct Bot Personalities (Weighted Eval, Contempt, Trappy, Endgame Grinder)
- Pillar 4: Complexity-based Dynamic Think Delay & Chess.com-style Bot Chat Reactions
- Cross-Platform Memory Guard: Android/Termux 2C/64MB dual-engine ceiling + Win7 32-bit 1GB RAM auto-safe mode
"""

from __future__ import annotations

import ctypes
import math
import os
import random
import struct
import time
from typing import Any, Dict, List, Optional, Tuple

import chess


# =============================================================================
# CROSS-PLATFORM HARDWARE & MEMORY SAFETY GUARD (TERMUX + WIN7 32-BIT 1GB RAM)
# =============================================================================
def is_android_termux() -> bool:
    return (
        "ANDROID_ROOT" in os.environ
        or "TERMUX_VERSION" in os.environ
        or os.path.isdir("/data/data/com.termux")
    )


def get_available_ram_mb() -> int:
    try:
        meminfo: Dict[str, int] = {}
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    meminfo[parts[0].rstrip(":")] = int(parts[1])
        if "MemAvailable" in meminfo:
            return meminfo["MemAvailable"] // 1024
        free_kb = (
            meminfo.get("MemFree", 0)
            + meminfo.get("Buffers", 0)
            + meminfo.get("Cached", 0)
        )
        if free_kb > 0:
            return free_kb // 1024
        if "MemTotal" in meminfo:
            return meminfo["MemTotal"] // 2048
    except Exception:
        pass
    try:
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        st = MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return int(st.ullAvailPhys // (1024 * 1024))
    except Exception:
        pass
    return 1536


def get_total_ram_mb() -> int:
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) // 1024
    except Exception:
        pass
    try:
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        st = MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return int(st.ullTotalPhys // (1024 * 1024))
    except Exception:
        pass
    return 2048


def clamp_safe_engine_resources(
    threads: Optional[int],
    hash_mb: Optional[int],
    dual_engine: bool = False,
) -> Tuple[int, int, Dict[str, Any]]:
    """
    Cross-platform hardware-safe ceiling:
    - 32-bit OS or <= 1.5GB total RAM (e.g. Windows 7 32-bit 1GB RAM): Threads=1, Hash<=16MB
    - Android/Termux dual-engine or constrained RAM: Threads<=2, Hash<=64MB (or 32MB if low)
    - Modern 64-bit desktop: up to 4C / 256MB
    """
    bits = struct.calcsize("P") * 8
    total_mb = get_total_ram_mb()
    avail_mb = get_available_ram_mb()
    on_termux = is_android_termux()
    cores = os.cpu_count() or 1
    is_low_spec_pc = (not on_termux) and (bits == 32 or total_mb <= 1600 or avail_mb < 900 or cores <= 1)

    req_t = max(1, int(threads)) if threads not in (None, "", 0) else 2
    req_h = max(8, int(hash_mb)) if hash_mb not in (None, "", 0) else 32

    max_t = min(4, cores)
    max_h = 256

    if is_low_spec_pc:
        max_t = 1
        max_h = 16 if total_mb <= 1400 else 32
    elif on_termux:
        if dual_engine or avail_mb < 2200:
            max_t = 2 if avail_mb >= 900 else 1
            max_h = 64 if avail_mb >= 1300 else 32
        else:
            max_t = min(2, cores)
            max_h = 64
    else:
        if avail_mb < 1400:
            max_t = 1
            max_h = 32
        elif dual_engine and avail_mb < 2600:
            max_t = min(2, cores)
            max_h = 64

    safe_t = max(1, min(req_t, max_t))
    safe_h = max(8, min(req_h, max_h))
    return safe_t, safe_h, {
        "on_termux": on_termux,
        "bits": bits,
        "total_ram_mb": total_mb,
        "avail_ram_mb": avail_mb,
        "low_spec_pc": is_low_spec_pc,
        "dual_engine": dual_engine,
        "capped": (safe_t != req_t) or (safe_h != req_h),
        "safe_threads": safe_t,
        "safe_hash_mb": safe_h,
    }


# =============================================================================
# PILLAR 3 — PERSONALITY EVALUATION WEIGHTS
# Total = W1*Material + W2*PST + W3*KingSafety + W4*KingAttack
#         + W5*PawnStructure + W6*Mobility
# =============================================================================
PERSONALITY_WEIGHTS: Dict[str, Dict[str, float]] = {
    "aggressive": {
        "w_material": 0.90,
        "w_pst": 1.10,
        "w_king_safety": 0.75,
        "w_king_attack": 2.00,
        "w_pawn_structure": 0.80,
        "w_mobility": 1.25,
        "contempt": 38.0,
        "trap_bonus": 18.0,
        "trade_ahead_bonus": 0.0,
    },
    "defensive": {
        "w_material": 1.05,
        "w_pst": 0.95,
        "w_king_safety": 2.00,
        "w_king_attack": 0.70,
        "w_pawn_structure": 1.80,
        "w_mobility": 0.90,
        "contempt": -15.0,
        "trap_bonus": 0.0,
        "trade_ahead_bonus": 22.0,
    },
    "trappy": {
        "w_material": 0.92,
        "w_pst": 1.15,
        "w_king_safety": 0.85,
        "w_king_attack": 1.65,
        "w_pawn_structure": 0.85,
        "w_mobility": 1.20,
        "contempt": 28.0,
        "trap_bonus": 48.0,
        "trade_ahead_bonus": 0.0,
    },
    "positional": {
        "w_material": 1.00,
        "w_pst": 1.25,
        "w_king_safety": 1.15,
        "w_king_attack": 1.00,
        "w_pawn_structure": 1.35,
        "w_mobility": 1.40,
        "contempt": 10.0,
        "trap_bonus": 5.0,
        "trade_ahead_bonus": 34.0,
    },
    "natural": {
        "w_material": 1.00,
        "w_pst": 1.05,
        "w_king_safety": 1.05,
        "w_king_attack": 1.05,
        "w_pawn_structure": 1.05,
        "w_mobility": 1.10,
        "contempt": 8.0,
        "trap_bonus": 10.0,
        "trade_ahead_bonus": 18.0,
    },
}

PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 20000,
}

PST_PAWN = [
     0,  0,  0,  0,  0,  0,  0,  0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
     5,  5, 10, 27, 27, 10,  5,  5,
     0,  0,  0, 24, 24,  0,  0,  0,
     5, -5,-10,  0,  0,-10, -5,  5,
     5, 10, 10,-22,-22, 10, 10,  5,
     0,  0,  0,  0,  0,  0,  0,  0,
]

PST_KNIGHT = [
   -50,-40,-30,-30,-30,-30,-40,-50,
   -40,-20,  0,  0,  0,  0,-20,-40,
   -30,  0, 12, 16, 16, 12,  0,-30,
   -30,  5, 16, 22, 22, 16,  5,-30,
   -30,  0, 16, 22, 22, 16,  0,-30,
   -30,  5, 12, 16, 16, 12,  5,-30,
   -40,-20,  0,  5,  5,  0,-20,-40,
   -50,-40,-30,-30,-30,-30,-40,-50,
]

PST_BISHOP = [
   -20,-10,-10,-10,-10,-10,-10,-20,
   -10,  0,  0,  0,  0,  0,  0,-10,
   -10,  0,  8, 12, 12,  8,  0,-10,
   -10,  6,  8, 12, 12,  8,  6,-10,
   -10,  0, 12, 12, 12, 12,  0,-10,
   -10, 10, 10, 12, 12, 10, 10,-10,
   -10,  6,  0,  0,  0,  0,  6,-10,
   -20,-10,-10,-10,-10,-10,-10,-20,
]

PST_ROOK = [
     0,  0,  0,  0,  0,  0,  0,  0,
     6, 12, 12, 12, 12, 12, 12,  6,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
     0,  0,  0,  6,  6,  0,  0,  0,
]

PST_QUEEN = [
   -20,-10,-10, -5, -5,-10,-10,-20,
   -10,  0,  0,  0,  0,  0,  0,-10,
   -10,  0,  6,  6,  6,  6,  0,-10,
    -5,  0,  6,  6,  6,  6,  0, -5,
     0,  0,  6,  6,  6,  6,  0, -5,
   -10,  5,  6,  6,  6,  6,  0,-10,
   -10,  0,  5,  0,  0,  0,  0,-10,
   -20,-10,-10, -5, -5,-10,-10,-20,
]

PST_KING_MG = [
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -20,-30,-30,-40,-40,-30,-30,-20,
   -10,-20,-20,-20,-20,-20,-20,-10,
    20, 20,  0,  0,  0,  0, 20, 20,
    20, 32, 10,  0,  0, 10, 32, 20,
]

PST_KING_EG = [
   -50,-40,-30,-20,-20,-30,-40,-50,
   -30,-20,-10,  0,  0,-10,-20,-30,
   -30,-10, 20, 30, 30, 20,-10,-30,
   -30,-10, 30, 40, 40, 30,-10,-30,
   -30,-10, 30, 40, 40, 30,-10,-30,
   -30,-10, 20, 30, 30, 20,-10,-30,
   -30,-30,  0,  0,  0,  0,-30,-30,
   -50,-30,-30,-30,-30,-30,-30,-50,
]

PST_TABLES = {
    chess.PAWN: PST_PAWN,
    chess.KNIGHT: PST_KNIGHT,
    chess.BISHOP: PST_BISHOP,
    chess.ROOK: PST_ROOK,
    chess.QUEEN: PST_QUEEN,
}

CENTER_SQUARES = (chess.D4, chess.E4, chess.D5, chess.E5)

_KING_RINGS: List[Tuple[int, ...]] = []
for _sq in range(64):
    _kf, _kr = chess.square_file(_sq), chess.square_rank(_sq)
    _ring = []
    for _df in (-1, 0, 1):
        for _dr in (-1, 0, 1):
            if _df == 0 and _dr == 0:
                continue
            _nf, _nr = _kf + _df, _kr + _dr
            if 0 <= _nf <= 7 and 0 <= _nr <= 7:
                _ring.append(chess.square(_nf, _nr))
    _KING_RINGS.append(tuple(_ring))


def resolve_personality(bot_cfg: Optional[Dict[str, Any]] = None, style: str = "natural", elo: int = 1500) -> str:
    st = str((bot_cfg or {}).get("style") or style or "natural").lower()
    if st in ("trappy", "positional"):
        return st
    b_elo = int((bot_cfg or {}).get("elo", elo) or elo)
    b_idx = int((bot_cfg or {}).get("index", 0) or 0)
    if st == "aggressive":
        return "trappy" if (b_elo <= 1700 and b_idx % 2 == 0) else "aggressive"
    if st == "defensive":
        return "defensive"
    if st == "natural" and b_elo >= 1850:
        return "positional"
    return "natural"


def evaluate_board_personality(
    board: chess.Board,
    personality: str = "natural",
    perspective_color: Optional[bool] = None,
) -> float:
    if perspective_color is None:
        perspective_color = board.turn
    w = PERSONALITY_WEIGHTS.get(personality, PERSONALITY_WEIGHTS["natural"])

    if board.is_checkmate():
        return -99999.0 if board.turn == perspective_color else 99999.0
    if board.is_stalemate() or board.is_insufficient_material():
        return -w["contempt"]

    mat_w = mat_b = pst_w = pst_b = 0.0
    non_pawn = 0
    for pt in (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        val = PIECE_VALUES[pt]
        tbl = PST_TABLES[pt]
        for sq in board.pieces(pt, chess.WHITE):
            mat_w += val
            pst_w += tbl[chess.square_mirror(sq)]
            if pt != chess.PAWN:
                non_pawn += val
        for sq in board.pieces(pt, chess.BLACK):
            mat_b += val
            pst_b += tbl[sq]
            if pt != chess.PAWN:
                non_pawn += val

    is_eg = non_pawn <= 2600
    ktbl = PST_KING_EG if is_eg else PST_KING_MG
    wk, bk = board.king(chess.WHITE), board.king(chess.BLACK)
    if wk is not None:
        pst_w += ktbl[chess.square_mirror(wk)]
    if bk is not None:
        pst_b += ktbl[bk]

    if len(board.pieces(chess.BISHOP, chess.WHITE)) >= 2:
        mat_w += 32.0
    if len(board.pieces(chess.BISHOP, chess.BLACK)) >= 2:
        mat_b += 32.0

    ks_w = ks_b = ka_w = ka_b = 0.0
    wpawns = board.pieces(chess.PAWN, chess.WHITE)
    bpawns = board.pieces(chess.PAWN, chess.BLACK)

    if wk is not None:
        wf, wr = chess.square_file(wk), chess.square_rank(wk)
        if not is_eg:
            for df in (-1, 0, 1):
                nf = wf + df
                if 0 <= nf <= 7:
                    if wr + 1 <= 7 and chess.square(nf, wr + 1) in wpawns:
                        ks_w += 14.0
                    elif wr + 2 <= 7 and chess.square(nf, wr + 2) in wpawns:
                        ks_w += 6.0
        for rsq in _KING_RINGS[wk]:
            if board.is_attacked_by(chess.BLACK, rsq):
                ka_b += 16.0

    if bk is not None:
        bf, br = chess.square_file(bk), chess.square_rank(bk)
        if not is_eg:
            for df in (-1, 0, 1):
                nf = bf + df
                if 0 <= nf <= 7:
                    if br - 1 >= 0 and chess.square(nf, br - 1) in bpawns:
                        ks_b += 14.0
                    elif br - 2 >= 0 and chess.square(nf, br - 2) in bpawns:
                        ks_b += 6.0
        for rsq in _KING_RINGS[bk]:
            if board.is_attacked_by(chess.WHITE, rsq):
                ka_w += 16.0

    ps_w = ps_b = 0.0
    w_files = [0] * 8
    b_files = [0] * 8
    for sq in wpawns:
        w_files[chess.square_file(sq)] += 1
    for sq in bpawns:
        b_files[chess.square_file(sq)] += 1
    for fi in range(8):
        if w_files[fi] > 1:
            ps_w -= 16.0 * (w_files[fi] - 1)
        if b_files[fi] > 1:
            ps_b -= 16.0 * (b_files[fi] - 1)
        if w_files[fi] > 0 and not ((fi > 0 and w_files[fi - 1] > 0) or (fi < 7 and w_files[fi + 1] > 0)):
            ps_w -= 14.0
        if b_files[fi] > 0 and not ((fi > 0 and b_files[fi - 1] > 0) or (fi < 7 and b_files[fi + 1] > 0)):
            ps_b -= 14.0

    mob_w = mob_b = 0.0
    for sq in CENTER_SQUARES:
        if board.is_attacked_by(chess.WHITE, sq):
            mob_w += 8.0
        if board.is_attacked_by(chess.BLACK, sq):
            mob_b += 8.0
    for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        for sq in board.pieces(pt, chess.WHITE):
            mob_w += len(board.attacks(sq)) * 1.8
        for sq in board.pieces(pt, chess.BLACK):
            mob_b += len(board.attacks(sq)) * 1.8

    score_w = (
        w["w_material"] * (mat_w - mat_b)
        + w["w_pst"] * (pst_w - pst_b)
        + w["w_king_safety"] * (ks_w - ks_b)
        + w["w_king_attack"] * (ka_w - ka_b)
        + w["w_pawn_structure"] * (ps_w - ps_b)
        + w["w_mobility"] * (mob_w - mob_b)
    )
    return score_w if perspective_color == chess.WHITE else -score_w


def compute_trappy_bonus(board: chess.Board, mv: chess.Move) -> float:
    b = board.copy(stack=False)
    b.push(mv)
    if b.is_checkmate():
        return 200.0
    replies = list(b.legal_moves)
    if len(replies) <= 1 or len(replies) > 36:
        return 0.0

    mover = board.turn
    base_ev = evaluate_board_personality(b, "natural", perspective_color=mover)
    safe_cnt = 0
    bad_cnt = 0
    sample = sorted(replies, key=lambda r: (b.is_capture(r), b.gives_check(r)), reverse=True)[:10]
    for rep in sample:
        b.push(rep)
        try:
            rev = evaluate_board_personality(b, "natural", perspective_color=mover)
        finally:
            b.pop()
        if rev <= base_ev + 60.0:
            safe_cnt += 1
        elif rev >= base_ev + 150.0:
            bad_cnt += 1
        if safe_cnt > 2:
            return 0.0
    if safe_cnt == 1 and bad_cnt >= 2:
        return 45.0
    if safe_cnt == 0 and bad_cnt >= 2:
        return 60.0
    return 0.0


# =============================================================================
# PILLAR 1 — CUSTOM PYTHON SEARCH ENGINE (<= 1300 ELO, <= 180ms BUDGET)
# Negamax + Alpha-Beta + MVV-LVA + Quiescence Search (captures/promotions/checks)
# =============================================================================
class _SearchTimeout(Exception):
    pass


class CustomAlphaBetaEngine:
    def __init__(self, time_budget_ms: int = 165):
        self.time_budget_ms = min(180, max(40, int(time_budget_ms)))
        self._deadline = 0.0
        self._nodes = 0

    def _mvv_lva(self, board: chess.Board, mv: chess.Move) -> int:
        sc = 0
        if board.is_capture(mv):
            v = board.piece_at(mv.to_square)
            a = board.piece_at(mv.from_square)
            sc += 10 * (PIECE_VALUES.get(v.piece_type, 100) if v else 100) - (PIECE_VALUES.get(a.piece_type, 100) if a else 100)
        if mv.promotion:
            sc += PIECE_VALUES.get(mv.promotion, 800) * 5
        if board.gives_check(mv):
            sc += 450
        return sc

    def _quiesce(self, board: chess.Board, alpha: float, beta: float, personality: str, qdepth: int = 0) -> float:
        self._nodes += 1
        if (self._nodes & 63) == 0 and time.perf_counter() >= self._deadline:
            raise _SearchTimeout()
        stand_pat = evaluate_board_personality(board, personality, board.turn)
        if qdepth >= 3:
            return stand_pat
        if stand_pat >= beta:
            return beta
        if stand_pat > alpha:
            alpha = stand_pat

        tacticals = [
            m for m in board.legal_moves
            if board.is_capture(m) or m.promotion is not None or (qdepth == 0 and board.gives_check(m))
        ]
        tacticals.sort(key=lambda m: self._mvv_lva(board, m), reverse=True)
        for mv in tacticals:
            board.push(mv)
            try:
                val = -self._quiesce(board, -beta, -alpha, personality, qdepth + 1)
            finally:
                board.pop()
            if val >= beta:
                return beta
            if val > alpha:
                alpha = val
        return alpha

    def _negamax(self, board: chess.Board, depth: int, alpha: float, beta: float, personality: str) -> float:
        self._nodes += 1
        if (self._nodes & 63) == 0 and time.perf_counter() >= self._deadline:
            raise _SearchTimeout()
        if board.is_game_over():
            return evaluate_board_personality(board, personality, board.turn)
        if depth <= 0:
            return self._quiesce(board, alpha, beta, personality, 0)
        moves = list(board.legal_moves)
        moves.sort(key=lambda m: self._mvv_lva(board, m), reverse=True)
        best = -1e9
        for mv in moves:
            board.push(mv)
            try:
                val = -self._negamax(board, depth - 1, -beta, -alpha, personality)
            finally:
                board.pop()
            if val > best:
                best = val
            if val > alpha:
                alpha = val
            if alpha >= beta:
                break
        return best

    def search_candidates(self, board: chess.Board, max_depth: int, personality: str, top_k: int) -> List[Tuple[chess.Move, float]]:
        work = board.copy(stack=False)
        moves = list(work.legal_moves)
        if not moves:
            return []
        if len(moves) == 1:
            return [(moves[0], 0.0)]

        self._nodes = 0
        self._deadline = time.perf_counter() + (self.time_budget_ms / 1000.0)
        moves.sort(key=lambda m: self._mvv_lva(work, m), reverse=True)

        best_scored: List[Tuple[chess.Move, float]] = []
        for mv in moves:
            work.push(mv)
            try:
                sc = -evaluate_board_personality(work, personality, work.turn)
            finally:
                work.pop()
            best_scored.append((mv, sc))
        best_scored.sort(key=lambda x: x[1], reverse=True)
        moves = [m for m, _ in best_scored]

        for d in range(1, max(1, max_depth) + 1):
            cur: List[Tuple[chess.Move, float]] = []
            try:
                for mv in moves:
                    work.push(mv)
                    try:
                        if d == 1:
                            sc = -self._quiesce(work, -1e9, 1e9, personality, 0)
                        else:
                            sc = -self._negamax(work, d - 1, -1e9, 1e9, personality)
                    finally:
                        work.pop()
                    cur.append((mv, sc))
                cur.sort(key=lambda x: x[1], reverse=True)
                best_scored = cur
                moves = [m for m, _ in best_scored]
            except _SearchTimeout:
                if len(cur) >= max(4, len(moves) // 2):
                    cur.sort(key=lambda x: x[1], reverse=True)
                    best_scored = cur
                break

        return best_scored[:top_k]


def _gaussian_softmax_pick(scored: List[Tuple[chess.Move, float]], sigma_cp: float, temp: float) -> Tuple[chess.Move, float]:
    if len(scored) == 1:
        return scored[0]
    noisy = [(mv, sc + random.gauss(0.0, sigma_cp)) for mv, sc in scored]
    max_s = max(s for _, s in noisy)
    t_val = max(12.0, temp)
    weights = [math.exp(max(-30.0, (s - max_s) / t_val)) for _, s in noisy]
    idx = random.choices(range(len(noisy)), weights=weights, k=1)[0]
    return scored[idx]


def pick_move_alpha_beta_personality(
    board: chess.Board,
    elo: int = 900,
    style: str = "natural",
    time_budget_ms: int = 165,
    bot_cfg: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[chess.Move], int, Dict[str, Any]]:
    personality = resolve_personality(bot_cfg, style=style, elo=elo)
    w = PERSONALITY_WEIGHTS[personality]
    safe_board = board.copy(stack=True)

    if elo <= 700:
        depth = 1 if elo <= 550 else 2
        top_k = 10 if elo <= 550 else 8
        sigma = 245.0 if elo <= 550 else 205.0
        temp = 135.0
    else:
        depth = 2 if elo <= 950 else (3 if elo <= 1150 else 4)
        top_k = 7 if elo <= 1000 else 5
        t_norm = max(0.0, min(1.0, (elo - 800) / 500.0))
        sigma = 150.0 - t_norm * 65.0
        temp = max(35.0, sigma * 0.65)

    eng = CustomAlphaBetaEngine(time_budget_ms=min(180, time_budget_ms))
    cands = eng.search_candidates(safe_board, max_depth=depth, personality=personality, top_k=top_k)
    if not cands:
        return None, 0, {"personality": personality}

    adjusted: List[Tuple[chess.Move, float]] = []
    for mv, sc in cands:
        bonus = 0.0
        b2 = safe_board.copy(stack=True)
        b2.push(mv)
        if (b2.can_claim_threefold_repetition() or b2.is_repetition(2)) and sc >= -20.0:
            bonus -= w["contempt"] * 2.0
        if w["trade_ahead_bonus"] > 0 and sc >= 150.0 and safe_board.is_capture(mv):
            bonus += w["trade_ahead_bonus"]
        adjusted.append((mv, sc + bonus))

    mv, est = _gaussian_softmax_pick(adjusted, sigma_cp=sigma, temp=temp)
    return mv, int(round(est)), {
        "personality": personality,
        "depth": depth,
        "sigma_cp": round(sigma, 1),
        "candidates": len(adjusted),
    }


def get_calibrated_elo_profile(elo: int) -> Tuple[int, int, int, float, int, int, float, int, int, float]:
    # v6.0 True Humanized ELO Ladder (1551..2850 ELO)
    # Strict depth ladder + MultiPV 6-8 + genuine Good / Inaccuracy / Mistake bands
    table = [
        (1600,  6, 8, 36, 0.34, 52, 130, 0.14, 120, 225, 22.0),
        (1750,  7, 8, 32, 0.30, 50, 120, 0.11, 115, 205, 19.0),
        (1900,  8, 8, 28, 0.27, 48, 112, 0.09, 110, 190, 16.0),
        (2000,  8, 8, 25, 0.25, 48, 108, 0.08, 108, 180, 14.0),
        (2150,  9, 8, 22, 0.22, 46, 102, 0.06, 102, 170, 12.0),
        (2200,  9, 8, 20, 0.20, 45,  98, 0.055, 98, 165, 11.0),
        (2400, 10, 8, 16, 0.17, 45,  95, 0.040, 95, 155,  9.0),
        (2600, 11, 7, 14, 0.14, 48,  95, 0.030, 95, 150,  7.5),
        (2700, 11, 7, 12, 0.12, 46,  90, 0.022, 92, 140,  6.5),
        (2800, 12, 6, 10, 0.095, 45, 88, 0.015, 88, 132,  5.5),
    ]
    if elo <= table[0][0]:
        return table[0][1:]
    if elo >= table[-1][0]:
        return table[-1][1:]
    for i in range(len(table) - 1):
        a, b = table[i], table[i + 1]
        if a[0] <= elo <= b[0]:
            t = (elo - a[0]) / float(b[0] - a[0])
            return (
                int(round(a[1] + t * (b[1] - a[1]))),
                int(round(a[2] + t * (b[2] - a[2]))),
                int(round(a[3] + t * (b[3] - a[3]))),
                a[4] + t * (b[4] - a[4]),
                int(round(a[5] + t * (b[5] - a[5]))),
                int(round(a[6] + t * (b[6] - a[6]))),
                a[7] + t * (b[7] - a[7]),
                int(round(a[8] + t * (b[8] - a[8]))),
                int(round(a[9] + t * (b[9] - a[9]))),
                a[10] + t * (b[10] - a[10]),
            )
    return table[-1][1:]


def _assess_human_pressure_multiplier(
    board: chess.Board,
    valid_cands: List[Tuple[chess.Move, int]],
    elo: int,
    ply: int,
) -> float:
    non_pawn = 0
    for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        non_pawn += (len(board.pieces(pt, chess.WHITE)) + len(board.pieces(pt, chess.BLACK))) * PIECE_VALUES[pt]
    is_endgame = non_pawn <= 2600
    is_late_mid = (ply >= 28) and not is_endgame
    is_early = (ply <= 16) and not is_endgame

    caps = 0
    checks = 0
    for mv in board.legal_moves:
        if board.is_capture(mv):
            caps += 1
        if board.gives_check(mv):
            checks += 1
    pv_cliff = (valid_cands[0][1] - valid_cands[1][1]) if len(valid_cands) >= 2 else 0
    is_sharp = (caps >= 4) or (checks >= 2) or (pv_cliff >= 60) or board.is_check()

    if is_early and not is_sharp:
        return 0.50 if elo >= 2200 else 0.70
    if is_sharp:
        return 1.50 if elo <= 2100 else (1.40 if elo <= 2500 else (1.30 if elo <= 2700 else 1.22))
    if is_endgame or is_late_mid:
        return 1.32 if elo <= 2200 else (1.24 if elo <= 2600 else 1.18)
    return 1.00


def select_multipv_personality_move(
    board: chess.Board,
    sf_candidates: List[Tuple[str, int]],
    bot_cfg: Dict[str, Any],
    ply: Optional[int] = None,
) -> Tuple[Optional[chess.Move], int, str]:
    elo = int(bot_cfg.get("elo", 1600) or 1600)
    personality = resolve_personality(bot_cfg)
    w = PERSONALITY_WEIGHTS[personality]
    if not sf_candidates:
        return None, 0, personality

    valid: List[Tuple[chess.Move, int]] = []
    for uci, cp in sf_candidates:
        try:
            mv = chess.Move.from_uci(uci)
            if mv in board.legal_moves:
                valid.append((mv, int(cp)))
        except Exception:
            continue
    if not valid:
        return None, 0, personality
    if len(valid) == 1:
        return valid[0][0], valid[0][1], personality

    best_mv, best_cp = valid[0]

    # Protect forced checkmates for >= 1850 ELO
    if elo >= 1850 and best_cp >= 8000:
        return best_mv, best_cp, personality

    (_, _, tight_cp, inacc_p, inacc_min, inacc_max,
     mist_p, mist_min, mist_max, tight_sigma) = get_calibrated_elo_profile(elo)

    eff_ply = int(ply) if ply is not None else max(0, (board.fullmove_number - 1) * 2 + (0 if board.turn == chess.WHITE else 1))
    pressure = _assess_human_pressure_multiplier(board, valid, elo, eff_ply)
    inacc_p = min(0.55, inacc_p * pressure)
    mist_p = min(0.25, mist_p * pressure)
    good_p = min(0.32, (0.20 if elo <= 2400 else (0.16 if elo <= 2650 else 0.13)) * pressure)

    if elo >= 2500 and best_cp >= 350:
        inacc_p *= 0.55
        mist_p *= 0.25

    base_pers = evaluate_board_personality(board, personality, board.turn)
    max_b = 14.0 if elo >= 2400 else (22.0 if elo >= 2000 else 32.0)
    b_scale = 0.12 if elo >= 2400 else (0.18 if elo >= 2000 else 0.24)

    enriched: List[Tuple[chess.Move, int, int, float]] = []
    for mv, cp in valid:
        if elo >= 1750 and cp <= -8000 and best_cp > -8000:
            continue
        loss = max(0, best_cp - cp)
        b2 = board.copy(stack=True)
        b2.push(mv)
        pers_delta = evaluate_board_personality(b2, personality, board.turn) - base_pers
        bonus = max(-max_b, min(max_b, pers_delta * b_scale))
        if (b2.can_claim_threefold_repetition() or b2.is_repetition(2)) and cp >= -20:
            bonus -= w["contempt"] * 2.5
        if w["trap_bonus"] > 0 and personality in ("trappy", "aggressive") and elo <= 2300:
            bonus += compute_trappy_bonus(board, mv) * (w["trap_bonus"] / 55.0)
        if w["trade_ahead_bonus"] > 0 and best_cp >= 150 and board.is_capture(mv):
            bonus += w["trade_ahead_bonus"] * 0.7
        enriched.append((mv, cp, loss, bonus))

    if not enriched:
        return best_mv, best_cp, personality

    roll = random.random()

    # 1. Real Mistake roll (88-150 cp in tactical/late phase)
    if roll < mist_p:
        band = [x for x in enriched if mist_min <= x[2] <= mist_max]
        if not band:
            band = [x for x in enriched if inacc_min <= x[2] <= mist_max]
        if not band and len(enriched) > 1:
            safe_sub = [x for x in enriched[1:] if x[2] <= mist_max]
            if safe_sub:
                band = [safe_sub[-1]]
        if band:
            scored = [(x[0], float(x[1]) + x[3]) for x in band]
            chosen, est = _gaussian_softmax_pick(scored, sigma_cp=max(12.0, tight_sigma), temp=32.0)
            return chosen, int(round(est)), personality

    # 2. Real Inaccuracy roll (45-95 cp)
    elif roll < (mist_p + inacc_p):
        band = [x for x in enriched if inacc_min <= x[2] <= inacc_max]
        if not band:
            band = [x for x in enriched if (22 <= x[2] <= inacc_max)]
        if not band and len(enriched) > 1:
            safe_sub = [x for x in enriched[1:] if x[2] <= inacc_max]
            if safe_sub:
                band = [safe_sub[-1]]
        if band:
            scored = [(x[0], float(x[1]) + x[3]) for x in band]
            chosen, est = _gaussian_softmax_pick(scored, sigma_cp=max(10.0, tight_sigma), temp=26.0)
            return chosen, int(round(est)), personality

    # 3. Good / Positional Concession roll (20-55 cp)
    elif roll < (mist_p + inacc_p + good_p):
        band = [x for x in enriched if 20 <= x[2] <= 55]
        if not band and len(enriched) >= 2:
            sub = [x for x in enriched[1:] if x[2] <= 60]
            if sub:
                band = [sub[0]]
        if band:
            scored = [(x[0], float(x[1]) + x[3]) for x in band]
            chosen, est = _gaussian_softmax_pick(scored, sigma_cp=max(8.0, tight_sigma), temp=22.0)
            return chosen, int(round(est)), personality

    # 4. Tight / Strong move roll
    tight_band = [x for x in enriched if x[2] <= tight_cp] or [enriched[0]]
    scored_tight = [(x[0], float(x[1]) + x[3]) for x in tight_band]
    chosen, est = _gaussian_softmax_pick(scored_tight, sigma_cp=tight_sigma, temp=max(10.0, tight_sigma * 0.8))
    return chosen, int(round(est)), personality


# =============================================================================
# PILLAR 4 — DYNAMIC COMPLEXITY THINK DELAY & CONTEXTUAL BOT CHAT REACTIONS
# =============================================================================
def compute_dynamic_think_delay_ms(
    board: chess.Board,
    move: chess.Move,
    source: str,
    user_think_ms: Optional[int] = None,
    eval_cp: Optional[int] = None,
) -> int:
    legal_cnt = board.legal_moves.count()
    is_cap = board.is_capture(move)
    gives_chk = board.gives_check(move)
    cap_ms = int(user_think_ms) if (user_think_ms and user_think_ms > 0) else 2000
    cap_ms = max(100, min(5000, cap_ms))

    if legal_cnt <= 1:
        raw = random.randint(250, 480)
    elif source == "book":
        raw = random.randint(800, 1300)
    else:
        if is_cap and legal_cnt <= 6:
            raw = random.randint(320, 620)
        elif gives_chk or (is_cap and legal_cnt >= 16):
            raw = random.randint(1500, 3000)
        elif eval_cp is not None and abs(eval_cp) >= 220:
            raw = random.randint(1200, 2200)
        else:
            raw = random.randint(750, 1650)

    if cap_ms <= 600:
        return min(raw, cap_ms)
    return max(150, min(raw, cap_ms))


def generate_bot_chat_reaction(
    board_before: chess.Board,
    move: chess.Move,
    bot_cfg: Dict[str, Any],
    source: str = "engine",
    eval_cp: Optional[int] = None,
) -> Optional[str]:
    try:
        b_after = board_before.copy(stack=False)
        mover_p = board_before.piece_at(move.from_square)
        cap_p = board_before.piece_at(move.to_square)
        is_cap = board_before.is_capture(move)
        is_castle = board_before.is_castling(move)
        b_after.push(move)

        personality = resolve_personality(bot_cfg)
        if b_after.is_checkmate():
            return "Checkmate! Well played."
        if b_after.is_check():
            if personality in ("aggressive", "trappy"):
                return random.choice([
                    "Check! Nowhere safe for your king.",
                    "Check — turning up the pressure!",
                ])
            return "Check! Keeping the initiative."
        if is_cap and mover_p and cap_p and mover_p.piece_type == chess.QUEEN and cap_p.piece_type == chess.QUEEN:
            if personality in ("defensive", "positional"):
                return "Queens off — let's test the endgame."
            return "Queen trade accepted."
        if (
            is_cap
            and mover_p
            and cap_p
            and PIECE_VALUES.get(mover_p.piece_type, 0) > PIECE_VALUES.get(cap_p.piece_type, 0) + 150
            and b_after.is_attacked_by(not board_before.turn, move.to_square)
        ):
            return "A bold sacrifice — can you find the defense?"
        if personality == "trappy" and source == "engine" and compute_trappy_bonus(board_before, move) >= 45.0:
            return "Careful here — there's a sneaky tactical trap!"
        if is_castle and random.random() < 0.45:
            return "King tucked safely away."
        if eval_cp is not None and eval_cp >= 350 and random.random() < 0.25:
            return "Converting the advantage cleanly."
    except Exception:
        pass
    return None
