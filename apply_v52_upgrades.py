import os
import py_compile
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def backup_file(rel_path: str) -> str:
    full = os.path.join(ROOT, rel_path)
    if os.path.isfile(full):
        bak = full + ".v51.bak"
        if not os.path.exists(bak):
            shutil.copy2(full, bak)
    return full


def replace_between(text: str, start_marker: str, end_marker: str, replacement: str, label: str) -> str:
    s_idx = text.find(start_marker)
    if s_idx == -1:
        raise RuntimeError(f"[{label}] Start marker not found: {start_marker[:60]}")
    e_idx = text.find(end_marker, s_idx + len(start_marker))
    if e_idx == -1:
        raise RuntimeError(f"[{label}] End marker not found: {end_marker[:60]}")
    return text[:s_idx] + replacement + text[e_idx:]


def replace_exact(text: str, old: str, new: str, label: str) -> str:
    if old not in text:
        raise RuntimeError(f"[{label}] Exact target snippet not found.")
    return text.replace(old, new, 1)


# =============================================================================
# 1. FULL PRODUCTION custom_personality_engine.py (ALL 4 PILLARS + RAM GUARD)
# =============================================================================
CUSTOM_PERSONALITY_CODE = r'''"""
custom_personality_engine.py — Complete 4-Pillar Bot Engine & Termux RAM Guard
- Pillar 1: Negamax + Alpha-Beta + MVV-LVA + Quiescence Search (<= 180ms) for <= 1300 ELO
- Pillar 2: Authentic ELO Scaling (Multi-PV + Gaussian Noise + Softmax across 400..3300)
- Pillar 3: Distinct Bot Personalities (Weighted Eval, Contempt, Trappy, Endgame Grinder)
- Pillar 4: Complexity-based Dynamic Think Delay & Chess.com-style Bot Chat Reactions
- Termux Memory Safety: Safe RAM detection & 2C/64MB dual-engine ceiling
"""

from __future__ import annotations

import ctypes
import math
import os
import random
import time
from typing import Any, Dict, List, Optional, Tuple

import chess


# =============================================================================
# ANDROID / TERMUX MEMORY SAFETY GUARD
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


def clamp_safe_engine_resources(
    threads: Optional[int],
    hash_mb: Optional[int],
    dual_engine: bool = False,
) -> Tuple[int, int, Dict[str, Any]]:
    """
    Enforces Android/Termux safe ceiling:
    - Dual engines or constrained RAM on Android/Termux -> cap Threads <= 2, Hash <= 64MB
    - Very low available RAM (< 1000 MB) -> cap Threads <= 1..2, Hash <= 32MB
    """
    avail_mb = get_available_ram_mb()
    on_termux = is_android_termux()
    cores = os.cpu_count() or 2

    req_t = max(1, int(threads)) if threads not in (None, "", 0) else 2
    req_h = max(8, int(hash_mb)) if hash_mb not in (None, "", 0) else 32

    max_t = min(4, cores)
    max_h = 256

    if on_termux:
        if dual_engine or avail_mb < 2200:
            max_t = 2 if avail_mb >= 900 else 1
            max_h = 64 if avail_mb >= 1300 else 32
        else:
            max_t = min(2, cores)
            max_h = 64
    else:
        if avail_mb < 1200:
            max_t = 1
            max_h = 16
        elif dual_engine and avail_mb < 2600:
            max_t = min(2, cores)
            max_h = 64

    safe_t = max(1, min(req_t, max_t))
    safe_h = max(8, min(req_h, max_h))
    return safe_t, safe_h, {
        "on_termux": on_termux,
        "avail_ram_mb": avail_mb,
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


def _king_ring(sq: int) -> List[int]:
    kf, kr = chess.square_file(sq), chess.square_rank(sq)
    out = []
    for df in (-1, 0, 1):
        for dr in (-1, 0, 1):
            if df == 0 and dr == 0:
                continue
            nf, nr = kf + df, kr + dr
            if 0 <= nf <= 7 and 0 <= nr <= 7:
                out.append(chess.square(nf, nr))
    return out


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
        for rsq in _king_ring(wk):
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
        for rsq in _king_ring(bk):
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
    """Rewards candidate moves where opponent has only 1 safe defensive reply and other replies lose material."""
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
    sample = sorted(replies, key=lambda r: (b.is_capture(r), b.gives_check(r)), reverse=True)[:12]
    for rep in sample:
        b.push(rep)
        rev = evaluate_board_personality(b, "natural", perspective_color=mover)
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
        if (self._nodes & 127) == 0 and time.perf_counter() >= self._deadline:
            raise _SearchTimeout()
        stand_pat = evaluate_board_personality(board, personality, board.turn)
        if qdepth >= 4:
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
            val = -self._quiesce(board, -beta, -alpha, personality, qdepth + 1)
            board.pop()
            if val >= beta:
                return beta
            if val > alpha:
                alpha = val
        return alpha

    def _negamax(self, board: chess.Board, depth: int, alpha: float, beta: float, personality: str) -> float:
        self._nodes += 1
        if (self._nodes & 127) == 0 and time.perf_counter() >= self._deadline:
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
            val = -self._negamax(board, depth - 1, -beta, -alpha, personality)
            board.pop()
            if val > best:
                best = val
            if val > alpha:
                alpha = val
            if alpha >= beta:
                break
        return best

    def search_candidates(self, board: chess.Board, max_depth: int, personality: str, top_k: int) -> List[Tuple[chess.Move, float]]:
        moves = list(board.legal_moves)
        if not moves:
            return []
        if len(moves) == 1:
            return [(moves[0], 0.0)]
        self._nodes = 0
        self._deadline = time.perf_counter() + (self.time_budget_ms / 1000.0)
        moves.sort(key=lambda m: self._mvv_lva(board, m), reverse=True)

        best_scored: List[Tuple[chess.Move, float]] = []
        for d in range(1, max(1, max_depth) + 1):
            cur: List[Tuple[chess.Move, float]] = []
            try:
                for mv in moves:
                    board.push(mv)
                    if d == 1:
                        sc = -self._quiesce(board, -1e9, 1e9, personality, 0)
                    else:
                        sc = -self._negamax(board, d - 1, -1e9, 1e9, personality)
                    board.pop()
                    cur.append((mv, sc))
                cur.sort(key=lambda x: x[1], reverse=True)
                best_scored = cur
                moves = [m for m, _ in best_scored]
            except _SearchTimeout:
                if cur and len(cur) >= max(3, len(moves) // 2):
                    cur.sort(key=lambda x: x[1], reverse=True)
                    best_scored = cur
                break
        return (best_scored or [(m, 0.0) for m in moves])[:top_k]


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
    """Pillar 1 + 2 + 3 entry point for <= 1300 ELO bots."""
    personality = resolve_personality(bot_cfg, style=style, elo=elo)
    w = PERSONALITY_WEIGHTS[personality]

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
    cands = eng.search_candidates(board, max_depth=depth, personality=personality, top_k=top_k)
    if not cands:
        return None, 0, {"personality": personality}

    adjusted: List[Tuple[chess.Move, float]] = []
    for mv, sc in cands:
        bonus = 0.0
        b2 = board.copy(stack=True)
        b2.push(mv)
        if (b2.can_claim_threefold_repetition() or b2.is_repetition(2)) and sc >= -20.0:
            bonus -= w["contempt"] * 2.0
        if w["trade_ahead_bonus"] > 0 and sc >= 150.0 and board.is_capture(mv):
            bonus += w["trade_ahead_bonus"]
        adjusted.append((mv, sc + bonus))

    mv, est = _gaussian_softmax_pick(adjusted, sigma_cp=sigma, temp=temp)
    return mv, int(round(est)), {
        "personality": personality,
        "depth": depth,
        "sigma_cp": round(sigma, 1),
        "candidates": len(adjusted),
    }


def select_multipv_personality_move(
    board: chess.Board,
    sf_candidates: List[Tuple[str, int]],
    bot_cfg: Dict[str, Any],
) -> Tuple[Optional[chess.Move], int, str]:
    """
    Pillar 2 + 3 for 1400–2200 ELO (Club/Expert):
    Re-ranks Stockfish Multi-PV (3–5) candidates by custom personality weights,
    contempt, trappy-reply bonus, endgame trade-ahead bonus, + mild Gaussian noise (±30–70cp) + Softmax.
    """
    elo = int(bot_cfg.get("elo", 1600) or 1600)
    personality = resolve_personality(bot_cfg)
    w = PERSONALITY_WEIGHTS[personality]
    if not sf_candidates:
        return None, 0, personality

    t_norm = max(0.0, min(1.0, (elo - 1400) / 800.0))
    sigma = 70.0 - t_norm * 40.0  # 70cp @ 1400 -> 30cp @ 2200
    max_loss = int(round(135 - t_norm * 75))
    best_cp = sf_candidates[0][1]
    base_pers = evaluate_board_personality(board, personality, board.turn)

    reranked: List[Tuple[chess.Move, float]] = []
    for uci, cp in sf_candidates:
        try:
            mv = chess.Move.from_uci(uci)
            if mv not in board.legal_moves:
                continue
        except Exception:
            continue
        if (best_cp - cp) > max_loss and reranked:
            continue

        b2 = board.copy(stack=True)
        b2.push(mv)
        pers_delta = evaluate_board_personality(b2, personality, board.turn) - base_pers
        bonus = max(-45.0, min(45.0, pers_delta * 0.25))

        if (b2.can_claim_threefold_repetition() or b2.is_repetition(2)) and cp >= -20:
            bonus -= w["contempt"] * 2.5
        if w["trap_bonus"] > 0 and personality in ("trappy", "aggressive"):
            bonus += compute_trappy_bonus(board, mv) * (w["trap_bonus"] / 45.0)
        if w["trade_ahead_bonus"] > 0 and best_cp >= 150 and board.is_capture(mv):
            bonus += w["trade_ahead_bonus"]

        reranked.append((mv, float(cp) + bonus))

    if not reranked:
        try:
            return chess.Move.from_uci(sf_candidates[0][0]), sf_candidates[0][1], personality
        except Exception:
            return None, 0, personality

    chosen, est = _gaussian_softmax_pick(reranked, sigma_cp=sigma, temp=max(20.0, sigma * 0.7))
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
'''

with open(backup_file("custom_personality_engine.py"), "w", encoding="utf-8") as fh:
    fh.write(CUSTOM_PERSONALITY_CODE.lstrip())
print("[OK] Wrote full 4-Pillar custom_personality_engine.py")


# =============================================================================
# 2. PATCH app.py (OOM/BrokenPipe Safe Guard, Kasimir 3300 Book Guard, 4-Pillar Routing)
# =============================================================================
app_path = backup_file("app.py")
app_code = open(app_path, "r", encoding="utf-8").read()

# 2A. Clamp analysis engine hardware safely on Android/Termux too
old_hw_fn = r'''def apply_hardware_settings_to_engine():
    applied = {}
    if engine is None:
        save_hw_config()
        return applied'''

new_hw_fn = r'''def apply_hardware_settings_to_engine():
    applied = {}
    if custom_personality_engine is not None and hasattr(custom_personality_engine, "clamp_safe_engine_resources"):
        safe_t, safe_h, _ = custom_personality_engine.clamp_safe_engine_resources(
            engine_state.get("threads", 1),
            engine_state.get("hash", 32),
            dual_engine=(_chessis_bot_engine is not None),
        )
        engine_state["threads"] = safe_t
        engine_state["hash"] = safe_h
    if engine is None:
        save_hw_config()
        return applied'''

app_code = replace_exact(app_code, old_hw_fn, new_hw_fn, "app.py/apply_hardware_settings_to_engine")

# 2B. Upgrade _ensure_chessis_engine_alive & _get_or_init_chessis_engine
block_a = r'''def _ensure_chessis_engine_alive(eng, force_fallback=False, safe_threads=2, safe_hash=32):
    """Self-heal dead/BrokenPipeError Stockfish binaries (including Termux 4C/256MB OOM kills)
    by automatically respawning with safe 2C/32MB settings and failing over cleanly.
    """
    if eng is None:
        return False
    if not force_fallback and _is_chessis_sf_alive(eng):
        return True

    saved_bot_id = eng.bot_id
    if custom_personality_engine is not None and hasattr(custom_personality_engine, "clamp_safe_engine_resources"):
        safe_threads, safe_hash, _ = custom_personality_engine.clamp_safe_engine_resources(
            safe_threads, safe_hash, dual_engine=True
        )
    else:
        safe_threads = min(int(safe_threads or 2), 2)
        safe_hash = min(int(safe_hash or 32), 32)

    candidates = [
        ("lib_sf19.so", True),
        ("lib_sf18.so", False),
        ("lib_sf13.so", False),
    ]
    sys_sf = shutil.which("stockfish")
    if sys_sf:
        candidates.append((sys_sf, False))
    local_sf = _scan_dir_for_engine(ENGINES_DIR) or find_default_engine()
    if local_sf:
        candidates.append((local_sf, False))

    for cand_name, cand_nnue in candidates:
        try:
            eng.close()
            eng.configure_engine(
                engine_name=cand_name,
                use_nnue=cand_nnue,
                threads=safe_threads,
                hash_mb=safe_hash,
            )
            if _is_chessis_sf_alive(eng):
                if saved_bot_id and saved_bot_id in CHESSIS_BOTS:
                    eng.switch_bot(saved_bot_id)
                return True
        except Exception:
            continue
    return _is_chessis_sf_alive(eng)


def _get_or_init_chessis_engine(bot_id=None, dual_engine=False):
    """Initialize or reuse the single managed verbatim ChessisBotEngine with Android/Termux RAM guard.
    CRITICAL: When bot_id is None/omitted, preserve the currently active bot_id (never snap back to Mara).
    """
    global _chessis_bot_engine
    if ChessisBotEngine is None:
        raise RuntimeError("Chessis_Master_Bundle/chessis_engine.py could not be imported.")

    requested_id = bot_id if (bot_id and bot_id in CHESSIS_BOTS) else None

    if _chessis_bot_engine is None:
        initial_id = requested_id or (
            "bot_04_natural_mara"
            if "bot_04_natural_mara" in CHESSIS_BOTS
            else (CHESSIS_BOTS_LIST[0]["id"] if CHESSIS_BOTS_LIST else "bot_04_natural_mara")
        )
        try:
            _chessis_bot_engine = ChessisBotEngine(bot_id=initial_id, auto_hardware=True)
        except (OSError, BrokenPipeError, RuntimeError):
            fallback_sf = _scan_dir_for_engine(ENGINES_DIR) or find_default_engine() or ""
            _chessis_bot_engine = ChessisBotEngine(
                stockfish_path=fallback_sf,
                bot_id=initial_id,
                auto_hardware=False,
            )
        # Immediately enforce Android/Termux safe RAM ceiling so 4C/256MB OOM never triggers
        if custom_personality_engine is not None and hasattr(custom_personality_engine, "clamp_safe_engine_resources"):
            safe_t, safe_h, _ = custom_personality_engine.clamp_safe_engine_resources(
                getattr(_chessis_bot_engine, "threads", 2),
                getattr(_chessis_bot_engine, "hash_mb", 64),
                dual_engine=(dual_engine or engine is not None),
            )
            try:
                _chessis_bot_engine.configure_engine(threads=safe_t, hash_mb=safe_h)
            except (BrokenPipeError, OSError, EOFError, RuntimeError):
                _ensure_chessis_engine_alive(_chessis_bot_engine, force_fallback=True, safe_threads=2, safe_hash=32)
        _ensure_chessis_engine_alive(_chessis_bot_engine)
    else:
        if not _is_chessis_sf_alive(_chessis_bot_engine):
            _ensure_chessis_engine_alive(_chessis_bot_engine, force_fallback=True, safe_threads=2, safe_hash=32)
        if requested_id is not None and _chessis_bot_engine.bot_id != requested_id:
            try:
                _chessis_bot_engine.switch_bot(requested_id)
            except (BrokenPipeError, OSError, EOFError):
                _ensure_chessis_engine_alive(_chessis_bot_engine, force_fallback=True, safe_threads=2, safe_hash=32)
                _chessis_bot_engine.switch_bot(requested_id)

    return _chessis_bot_engine


'''

app_code = replace_between(
    app_code,
    "def _ensure_chessis_engine_alive(eng, force_fallback=False):",
    "def _get_manifest_bot(bot_id):",
    block_a,
    "app.py/block_a",
)

# 2C. Upgrade /api/engine-config with Android/Termux RAM cap & BrokenPipe OOM recovery
block_b = r'''@app.route('/api/engine-config', methods=['POST'])
def api_chessis_engine_config():
    payload = request.get_json(silent=True) or request.form.to_dict() or {}
    req_bot_id = payload.get("bot_id") or None
    dual_engine = bool(payload.get("dual_engine", False)) or (engine is not None)
    recovered_from_oom = False
    mem_meta = {}
    try:
        with chessis_bot_lock:
            eng = _get_or_init_chessis_engine(req_bot_id, dual_engine=dual_engine)
            if payload.get("auto_hardware") is True:
                rec = eng.hardware_profile.get("recommended", {})
                req_t = rec.get("threads", 1)
                req_h = rec.get("hash_mb", 16)
                req_nnue = rec.get("use_nnue", False)
                eng_name = rec.get("engine_pref")
                depth_ov = 0
                mt_ov = 0
            else:
                raw_eng = payload.get("engine_name")
                eng_name = CHESSIS_ENGINE_PRESET_FILES.get(str(raw_eng).lower(), raw_eng) if raw_eng else None
                if eng_name == "auto":
                    eng_name = eng.hardware_profile.get("recommended", {}).get("engine_pref")
                req_t = payload.get("threads", getattr(eng, "threads", 2))
                req_h = payload.get("hash_mb", getattr(eng, "hash_mb", 32))
                req_nnue = payload.get("use_nnue")
                depth_ov = payload.get("depth_override")
                mt_ov = payload.get("movetime_override")

            if custom_personality_engine is not None and hasattr(custom_personality_engine, "clamp_safe_engine_resources"):
                safe_t, safe_h, mem_meta = custom_personality_engine.clamp_safe_engine_resources(
                    req_t, req_h, dual_engine=dual_engine
                )
            else:
                safe_t = max(1, min(2, int(req_t or 2)))
                safe_h = max(8, min(64, int(req_h or 32)))

            try:
                eng.configure_engine(
                    engine_name=eng_name,
                    threads=safe_t,
                    hash_mb=safe_h,
                    use_nnue=req_nnue,
                    depth_override=depth_ov,
                    movetime_override=mt_ov,
                )
                if not _is_chessis_sf_alive(eng):
                    raise BrokenPipeError("Engine died after configure_engine (OOM)")
            except (BrokenPipeError, OSError, EOFError, RuntimeError):
                recovered_from_oom = True
                _ensure_chessis_engine_alive(eng, force_fallback=True, safe_threads=2, safe_hash=32)

            resp = _build_hardware_response(eng)
            resp["memory_guard"] = mem_meta
            resp["recovered_from_oom"] = recovered_from_oom
        return jsonify(resp)
    except Exception as exc:
        return jsonify({"status": "error", "error": str(exc)}), 500


'''

app_code = replace_between(
    app_code,
    "@app.route('/api/engine-config', methods=['POST'])",
    "@app.route('/api/piece/<theme>/<piece_code>')",
    block_b,
    "app.py/block_b",
)

# 2D. Upgrade _query_gm_polyglot_move + add Multi-PV & Kasimir 3300 Book Sanity Guard + 4-Pillar /api/bot-move
block_c = r'''def _query_chessis_sf_multipv(
    eng,
    fen,
    multipv=1,
    depth=12,
    movetime_ms=800,
    full_strength=True,
    skill_level=20,
    limit_strength=False,
    uci_elo=2850,
):
    """Query verbatim ChessisBotEngine Stockfish subprocess in Multi-PV mode with automatic
    BrokenPipeError / OOM respawn (2C/32MB) and single clean retry.
    """
    for attempt in range(2):
        if not _is_chessis_sf_alive(eng):
            _ensure_chessis_engine_alive(eng, force_fallback=True, safe_threads=2, safe_hash=32)
        try:
            opts = getattr(eng, "uci_options_supported", set()) or set()
            if "multipv" in opts:
                eng._send(f"setoption name MultiPV value {max(1, int(multipv))}")
            if full_strength:
                if "skill level" in opts:
                    eng._send("setoption name Skill Level value 20")
                if "uci_limitstrength" in opts:
                    eng._send("setoption name UCI_LimitStrength value false")
            else:
                if "skill level" in opts:
                    eng._send(f"setoption name Skill Level value {int(skill_level)}")
                if "uci_limitstrength" in opts:
                    eng._send(f"setoption name UCI_LimitStrength value {'true' if limit_strength else 'false'}")
                if limit_strength and "uci_elo" in opts:
                    eng._send(f"setoption name UCI_Elo value {int(uci_elo)}")

            eng._send("isready")
            eng._wait_for("readyok")
            eng._send(f"position fen {fen}")
            eng._send(f"go depth {int(depth)} movetime {int(movetime_ms)}")

            pv_map = {}
            best_fallback = None
            while True:
                line = eng.sf.stdout.readline()
                if not line:
                    raise BrokenPipeError("Stockfish stdout closed unexpectedly (OOM/BrokenPipe)")
                s = line.strip()
                if s.startswith("info ") and " pv " in s:
                    parts = s.split()
                    pv_idx = int(parts[parts.index("multipv") + 1]) if "multipv" in parts else 1
                    mv_uci = parts[parts.index("pv") + 1]
                    cp = 0
                    if "score" in parts:
                        si = parts.index("score")
                        if si + 2 < len(parts):
                            if parts[si + 1] == "cp":
                                cp = int(parts[si + 2])
                            elif parts[si + 1] == "mate":
                                m = int(parts[si + 2])
                                cp = (100000 - abs(m) * 100) if m > 0 else (-100000 + abs(m) * 100)
                    pv_map[pv_idx] = (mv_uci, cp)
                elif s.startswith("bestmove"):
                    toks = s.split()
                    if len(toks) >= 2 and toks[1] != "(none)":
                        best_fallback = toks[1]
                    break

            ordered = [pv_map[k] for k in sorted(pv_map.keys())]
            if not ordered and best_fallback:
                ordered = [(best_fallback, 0)]
            return ordered
        except (BrokenPipeError, OSError, EOFError, RuntimeError):
            if attempt == 0:
                _ensure_chessis_engine_alive(eng, force_fallback=True, safe_threads=2, safe_hash=32)
            else:
                raise
    return []


def _sanity_check_gm_book_move(eng, board, cand_move):
    """Fast Stockfish depth-12 / <=900ms tactical sanity check for 3000+ / full_strength bots
    (like Kasimir 3300) so they NEVER play a refuted opening blunder (e.g. 10. Ng5??).
    """
    try:
        ref = _query_chessis_sf_multipv(
            eng, board.fen(), multipv=2, depth=12, movetime_ms=700, full_strength=True
        )
        if not ref:
            return True
        best_cp = ref[0][1]
        cand_uci = cand_move.uci()
        for uci, cp in ref:
            if uci == cand_uci:
                return (best_cp - cp) <= 45
        b_next = board.copy(stack=False)
        b_next.push(cand_move)
        after = _query_chessis_sf_multipv(
            eng, b_next.fen(), multipv=1, depth=10, movetime_ms=300, full_strength=True
        )
        if not after:
            return True
        cand_cp = -after[0][1]
        return (best_cp - cand_cp) <= 50
    except Exception:
        return False


def _query_gm_polyglot_move(fen, bot_cfg, max_plies, current_ply, history_san, recent_keys=None, eng=None):
    """High-ELO GM book lookup:
    - 2700+ / full_strength (Kasimir 3300): komodo.bin ONLY, exit early at ply 8,
      and run depth-12 Stockfish sanity check for 3000+ bots.
    - 2200–2699: Elo2400.bin allowed ONLY up to ply 4; after ply 4 strictly komodo.bin.
    """
    elo = int(bot_cfg.get("elo", 2500) or 2500)
    is_super_gm = bool(bot_cfg.get("full_strength")) or elo >= 2700
    eff_max = min(max_plies, 8) if is_super_gm else max_plies
    if current_ply >= eff_max:
        return None
    try:
        from chess import polyglot as _polyglot
        board = chess.Board(fen)
        books_dir = os.path.join(CHESSIS_BUNDLE_DIR, "assets", "books")
        if not os.path.isdir(books_dir):
            return None

        if is_super_gm:
            book_order = ["komodo.bin"]
        elif current_ply <= 4:
            book_order = ["komodo.bin", "Elo2400.bin"]
        else:
            book_order = ["komodo.bin"]

        for bk in book_order:
            bpath = os.path.join(books_dir, bk)
            if not os.path.isfile(bpath):
                continue
            with _polyglot.open_reader(bpath) as reader:
                entries = sorted(list(reader.find_all(board)), key=lambda e: e.weight, reverse=True)
            if not entries:
                continue
            top_w = entries[0].weight
            min_ratio = 0.25 if is_super_gm else 0.15
            min_w = max(1, int(top_w * min_ratio))
            good = [e for e in entries if e.weight >= min_w and e.move in board.legal_moves]
            if is_super_gm:
                good = good[:2]
            if not good:
                good = [e for e in entries if e.move in board.legal_moves][:2]
            if not good:
                continue
            if recent_keys and current_ply <= 2 and len(good) > 1:
                non_rep = [
                    e for e in good
                    if (" ".join(list(history_san) + [board.san(e.move)])) not in recent_keys
                ]
                if non_rep:
                    good = non_rep
            weights = [max(1, int(e.weight)) for e in good]
            chosen = random.choices(good, weights=weights, k=1)[0]

            if (elo >= 3000 or bool(bot_cfg.get("full_strength"))) and eng is not None and current_ply >= 2:
                if not _sanity_check_gm_book_move(eng, board, chosen.move):
                    return None
            return chosen.move.uci()
    except Exception:
        return None
    return None


@app.route('/api/bot-move', methods=['POST'])
def api_chessis_bot_move():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        payload = request.form.to_dict() if request.form else {}

    fen = payload.get("fen")
    history_san = payload.get("history_san") or []
    if isinstance(history_san, str):
        try:
            history_san = json.loads(history_san)
        except Exception:
            history_san = [s for s in history_san.split() if s.strip()]
    bot_id = payload.get("bot_id") or None
    bot_side = payload.get("bot_side", "")
    lang = payload.get("lang", "en")
    opening_mode = str(payload.get("opening_mode") or "variety").strip().lower()
    dual_engine = bool(payload.get("dual_engine", False))
    user_think_ms = payload.get("user_think_ms")
    if user_think_ms is not None:
        try:
            user_think_ms = int(user_think_ms)
        except Exception:
            user_think_ms = None
    req_think_ms = payload.get("think_time_ms")
    try:
        req_think_ms = int(float(req_think_ms)) if req_think_ms is not None else None
    except Exception:
        req_think_ms = None
    req_depth = payload.get("depth")
    try:
        req_depth = int(float(req_depth)) if req_depth is not None else None
    except Exception:
        req_depth = None

    if not fen:
        return jsonify({"error": "Missing FEN"}), 400

    try:
        board = chess.Board(fen)
    except Exception as exc:
        return jsonify({"error": f"Invalid FEN: {exc}"}), 400

    if board.is_game_over():
        return jsonify({"move_uci": None, "move_san": None, "opening_name": None, "source": None, "delay_ms": 0, "game_over": True})

    if not bot_side:
        bot_side = "WHITE" if board.turn == chess.WHITE else "BLACK"
    else:
        bot_side = "WHITE" if str(bot_side).strip().upper() in ("W", "WHITE") else "BLACK"

    slider_ms = req_think_ms or user_think_ms

    try:
        with chessis_bot_lock:
            eng = _get_or_init_chessis_engine(bot_id, dual_engine=dual_engine)
            if bot_id and bot_id in CHESSIS_BOTS and eng.bot_id != bot_id:
                try:
                    eng.switch_bot(bot_id)
                except (BrokenPipeError, OSError, EOFError):
                    _ensure_chessis_engine_alive(eng, force_fallback=True, safe_threads=2, safe_hash=32)
                    eng.switch_bot(bot_id)

            bot_cfg = CHESSIS_BOTS[eng.bot_id]
            bot_meta = _get_manifest_bot(eng.bot_id)
            profile = compute_bot_engine_profile(bot_cfg) if compute_bot_engine_profile else {}
            max_book_plies = int(profile.get("max_book_plies", 12))
            bot_elo_num = int(bot_cfg.get("elo", 1500) or 1500)
            if bot_elo_num <= 500:
                max_book_plies = min(max_book_plies, 1)
            elif bot_elo_num <= 700:
                max_book_plies = min(max_book_plies, 2)
            elif bot_elo_num <= 950:
                max_book_plies = min(max_book_plies, 3)
            elif bool(bot_cfg.get("full_strength")) or bot_elo_num >= 2700:
                max_book_plies = min(max_book_plies, 8)

            current_ply = len(history_san)
            prev_uci = getattr(eng, "prev_bot_uci", None)
            skip_book = (opening_mode == "exact" and bool(bot_cfg.get("full_strength")))
            is_gm_tier = bool(bot_cfg.get("full_strength")) or bot_elo_num >= 2200

            def _make_book_response(book_move, opening_en, book_type):
                canonical_san = board.san(book_move)
                opening_loc, reasoning = _explain_bot_move(
                    eng, fen, book_move.uci(), bot_cfg, prev_uci, opening_en, lang
                )
                chat_rx = (
                    custom_personality_engine.generate_bot_chat_reaction(board, book_move, bot_cfg, source="book")
                    if custom_personality_engine is not None else None
                )
                eng.prev_bot_uci = book_move.uci()
                if custom_personality_engine is not None and hasattr(custom_personality_engine, "compute_dynamic_think_delay_ms"):
                    delay_ms = custom_personality_engine.compute_dynamic_think_delay_ms(
                        board, book_move, "book", user_think_ms=slider_ms
                    )
                else:
                    delay_ms = compute_book_delay_ms(slider_ms) if compute_book_delay_ms else 950
                return jsonify({
                    "move_uci": book_move.uci(),
                    "move_san": canonical_san,
                    "opening_name": opening_en or None,
                    "opening_name_localized": opening_loc or None,
                    "reasoning": reasoning,
                    "chat": chat_rx,
                    "source": "book",
                    "book_type": book_type,
                    "delay_ms": delay_ms,
                    "bot": bot_meta,
                })

            # Stage 1: Opening Book Phase
            if not skip_book and current_ply < max_book_plies:
                if is_gm_tier:
                    gm_uci = _query_gm_polyglot_move(
                        fen, bot_cfg, max_book_plies, current_ply, history_san,
                        recent_keys=getattr(eng, "recent_opening_keys", None),
                        eng=eng,
                    )
                    if gm_uci:
                        try:
                            poly_move = chess.Move.from_uci(gm_uci)
                            if poly_move in board.legal_moves:
                                canonical_san = board.san(poly_move)
                                if current_ply <= 2 and hasattr(eng, "recent_opening_keys"):
                                    eng.recent_opening_keys.append(" ".join(list(history_san) + [canonical_san]))
                                    eng.recent_opening_keys = eng.recent_opening_keys[-6:]
                                opening_en = eng.lookup_opening_name(list(history_san) + [canonical_san]) or ""
                                return _make_book_response(poly_move, opening_en, "gm_polyglot")
                        except Exception:
                            pass

                if bot_elo_num < 2500 and not bot_cfg.get("full_strength"):
                    san, opening_name = eng.get_opening_san(history_san, bot_side)
                    if san:
                        try:
                            book_move = board.parse_san(san)
                            if book_move in board.legal_moves:
                                canonical_san = board.san(book_move)
                                opening_en = opening_name or eng.lookup_opening_name(list(history_san) + [canonical_san]) or ""
                                return _make_book_response(book_move, opening_en, "repertoire")
                        except Exception:
                            pass

                    if select_polyglot_book_for_bot and query_polyglot_book:
                        book_path = select_polyglot_book_for_bot(bot_cfg)
                        # Avoid Elo2400.bin after ply 4
                        if book_path and current_ply > 4 and os.path.basename(book_path).lower() == "elo2400.bin":
                            alt_bk = os.path.join(os.path.dirname(book_path), "KomodoVariety.bin")
                            book_path = alt_bk if os.path.isfile(alt_bk) else None
                        poly_uci = query_polyglot_book(fen, book_path, max_book_plies, current_ply) if book_path else None
                        if poly_uci:
                            try:
                                poly_move = chess.Move.from_uci(poly_uci)
                                if poly_move in board.legal_moves:
                                    canonical_san = board.san(poly_move)
                                    opening_en = eng.lookup_opening_name(list(history_san) + [canonical_san]) or ""
                                    return _make_book_response(poly_move, opening_en, "polyglot")
                            except Exception:
                                pass

            # Stage 2A (Pillar 1 & 2): <= 1300 ELO -> Custom Negamax + Alpha-Beta + Quiescence Engine
            chosen_move = None
            eval_cp = None
            search_engine_used = "stockfish_nnue"
            personality_used = str(bot_cfg.get("style", "natural"))

            if (
                custom_personality_engine is not None
                and bot_elo_num <= 1300
                and not bool(bot_cfg.get("full_strength"))
            ):
                try:
                    ab_move, ab_cp, ab_meta = custom_personality_engine.pick_move_alpha_beta_personality(
                        board,
                        elo=bot_elo_num,
                        style=str(bot_cfg.get("style", "natural")),
                        time_budget_ms=170,
                        bot_cfg=bot_cfg,
                    )
                    if ab_move is not None and ab_move in board.legal_moves:
                        chosen_move = ab_move
                        eval_cp = ab_cp
                        search_engine_used = "alpha_beta_quiescence"
                        personality_used = ab_meta.get("personality", personality_used)
                except Exception:
                    chosen_move = None

            # Stage 2B (Pillar 2 & 3): 1400–2200 ELO -> Stockfish Multi-PV (3–5) + Personality Re-ranking
            if (
                chosen_move is None
                and 1301 <= bot_elo_num <= 2200
                and not bool(bot_cfg.get("full_strength"))
                and custom_personality_engine is not None
                and hasattr(custom_personality_engine, "select_multipv_personality_move")
            ):
                mpv_n = 5 if bot_elo_num <= 1650 else (4 if bot_elo_num <= 1950 else 3)
                eff_d = min(14, max(8, req_depth or 11))
                eff_t = max(250, min(1800, slider_ms or 600))
                sf_cands = _query_chessis_sf_multipv(
                    eng,
                    fen=fen,
                    multipv=mpv_n,
                    depth=eff_d,
                    movetime_ms=eff_t,
                    full_strength=False,
                    skill_level=int(profile.get("skill_level", 14)),
                    limit_strength=False,
                )
                if sf_cands:
                    p_mv, p_cp, p_name = custom_personality_engine.select_multipv_personality_move(
                        board, sf_cands, bot_cfg
                    )
                    if p_mv is not None and p_mv in board.legal_moves:
                        chosen_move = p_mv
                        eval_cp = p_cp
                        search_engine_used = "stockfish_multipv_personality"
                        personality_used = p_name

            # Stage 2C (Pillar 2): 2300–3300 Master/GM -> Pure Full-Strength Stockfish NNUE, Zero Noise
            if chosen_move is None:
                is_full = bool(bot_cfg.get("full_strength")) or bot_elo_num >= 2300
                base_gm_ms = 2000 if bool(bot_cfg.get("full_strength")) else 1200
                target_ms = max(100, min(5000, req_think_ms)) if req_think_ms else base_gm_ms
                if bool(bot_cfg.get("full_strength")):
                    target_d = max(26, min(32, (req_depth or 20) + 10))
                elif bot_elo_num >= 2300:
                    target_d = max(16, min(26, req_depth or 18))
                else:
                    target_d = max(8, min(16, req_depth or 12))

                sf_cands = _query_chessis_sf_multipv(
                    eng,
                    fen=fen,
                    multipv=1,
                    depth=target_d,
                    movetime_ms=target_ms,
                    full_strength=is_full,
                    skill_level=int(profile.get("skill_level", 20)),
                    limit_strength=(not is_full),
                    uci_elo=int(profile.get("uci_elo", 2850)),
                )
                if sf_cands:
                    try:
                        cand = chess.Move.from_uci(sf_cands[0][0])
                        if cand in board.legal_moves:
                            chosen_move = cand
                            eval_cp = sf_cands[0][1]
                    except Exception:
                        chosen_move = None

            if chosen_move is None:
                legal = list(board.legal_moves)
                if not legal:
                    return jsonify({"move_uci": None, "move_san": None, "opening_name": None, "source": "engine", "delay_ms": 0, "bot": bot_meta})
                chosen_move = legal[0]

            eng.prev_bot_uci = chosen_move.uci()
            move_san = board.san(chosen_move)
            post_opening = eng.lookup_opening_name(list(history_san) + [move_san]) or ""
            opening_loc, reasoning = _explain_bot_move(
                eng, fen, chosen_move.uci(), bot_cfg, prev_uci, post_opening, lang
            )
            chat_rx = (
                custom_personality_engine.generate_bot_chat_reaction(
                    board, chosen_move, bot_cfg, source="engine", eval_cp=eval_cp
                )
                if custom_personality_engine is not None else None
            )
            if custom_personality_engine is not None and hasattr(custom_personality_engine, "compute_dynamic_think_delay_ms"):
                delay_ms = custom_personality_engine.compute_dynamic_think_delay_ms(
                    board, chosen_move, "engine", user_think_ms=slider_ms, eval_cp=eval_cp
                )
            else:
                delay_ms = _compute_position_complexity_ms(board, 0)

            return jsonify({
                "move_uci": chosen_move.uci(),
                "move_san": move_san,
                "opening_name": post_opening or None,
                "opening_name_localized": opening_loc or None,
                "reasoning": reasoning,
                "chat": chat_rx,
                "personality": personality_used,
                "eval_cp": eval_cp,
                "source": "engine",
                "search_engine": search_engine_used,
                "delay_ms": delay_ms,
                "bot": bot_meta,
            })
    except Exception as exc:
        return jsonify({"error": str(exc), "move_uci": None}), 500


'''

app_code = replace_between(
    app_code,
    "def _query_gm_polyglot_move(fen, bot_cfg, max_plies, current_ply, history_san, recent_keys=None):",
    "@app.route('/sound/<path:filename>')",
    block_c,
    "app.py/block_c",
)

open(app_path, "w", encoding="utf-8").write(app_code)
print("[OK] Patched app.py cleanly")


# =============================================================================
# 3. PATCH static/chessis_bot_ui.js (dual_engine flag, chat reactions, opening lock)
# =============================================================================
bot_ui_path = backup_file("static/chessis_bot_ui.js")
bot_ui = open(bot_ui_path, "r", encoding="utf-8").read()

bot_ui = replace_exact(
    bot_ui,
    r'''        var payload = {
            auto_hardware: ChessisState.autoHardware,
            bot_id: ChessisState.activeBotId
        };''',
    r'''        var payload = {
            auto_hardware: ChessisState.autoHardware,
            bot_id: ChessisState.activeBotId,
            dual_engine: (typeof gameMode !== "undefined" && (gameMode === "bve" || gameMode === "bvb"))
        };''',
    "chessis_bot_ui.js/dual_engine_cfg",
)

bot_ui = replace_exact(
    bot_ui,
    r'''    function updateOpeningBanner(openingName, isBook) {
        var bar = byId("opening-bar");
        if (!bar) return;
        if (openingName) {
            ChessisState.lastOpeningName = openingName;
            bar.classList.toggle("chessis-book-active", Boolean(isBook));
            bar.title = openingName;
            bar.innerHTML =
                (isBook ? '<span class="chessis-book-tag">BOOK</span>' : "") +
                '<span class="chessis-opening-text">' + escapeHtml(openingName) + '</span>';
        } else if (typeof gameHistory !== "undefined" && gameHistory.length <= 1) {
            ChessisState.lastOpeningName = "";
            bar.classList.remove("chessis-book-active");
            bar.title = "A00: Starting Position";
            bar.innerHTML = '<span class="chessis-opening-text">A00: Starting Position</span>';
        }
    }''',
    r'''    function updateOpeningBanner(openingName, isBook) {
        var bar = byId("opening-bar");
        if (!bar) return;
        var inReview = (typeof isAnalysisBranchMode !== "undefined" && isAnalysisBranchMode)
            || (typeof historyIndex !== "undefined" && typeof gameHistory !== "undefined" && historyIndex < gameHistory.length - 1);
        if (openingName) {
            if (!inReview) {
                ChessisState.lastOpeningName = openingName;
                window._jcLockedGameOpening = openingName;
            }
            var shown = window._jcLockedGameOpening || openingName;
            bar.classList.toggle("chessis-book-active", Boolean(isBook && !inReview));
            bar.title = shown;
            bar.innerHTML =
                (isBook && !inReview ? '<span class="chessis-book-tag">BOOK</span>' : "") +
                '<span class="chessis-opening-text">' + escapeHtml(shown) + '</span>';
        } else if (typeof gameHistory !== "undefined" && gameHistory.length <= 1) {
            ChessisState.lastOpeningName = "";
            window._jcLockedGameOpening = "";
            bar.classList.remove("chessis-book-active");
            bar.title = "A00: Starting Position";
            bar.innerHTML = '<span class="chessis-opening-text">A00: Starting Position</span>';
        }
    }''',
    "chessis_bot_ui.js/opening_lock",
)

bot_ui = replace_exact(
    bot_ui,
    r'''        var coachEl = byId("coach-bubble");
        if (coachEl) {
            var reasonText = data.reasoning ? (" • " + escapeHtml(data.reasoning)) : "";
            var srcLabel = data.source === "book"
                ? ("Opening Book" + (displayOpening ? " • " + escapeHtml(displayOpening) : "") + reasonText)
                : (escapeHtml(bot.elo) + " ELO" + (reasonText || " • Chessis Engine"));
            coachEl.title = (bot.name + ": " + (data.reasoning || displayOpening || "Chessis Engine"));
            coachEl.innerHTML = "<b>" + escapeHtml(bot.name) + ":</b> " + srcLabel;
        }''',
    r'''        var coachEl = byId("coach-bubble");
        if (coachEl) {
            var chatLine = data.chat ? (escapeHtml(data.chat) + " • ") : "";
            var reasonText = data.reasoning ? escapeHtml(data.reasoning) : "";
            var srcLabel = data.source === "book"
                ? (chatLine + "Opening Book" + (displayOpening ? " • " + escapeHtml(displayOpening) : "") + (reasonText ? " • " + reasonText : ""))
                : (chatLine + escapeHtml(bot.elo) + " ELO" + (reasonText ? " • " + reasonText : " • Chessis Engine"));
            coachEl.title = (bot.name + ": " + (data.chat || data.reasoning || displayOpening || "Chessis Engine"));
            coachEl.innerHTML = "<b>" + escapeHtml(bot.name) + ":</b> " + srcLabel;
        }''',
    "chessis_bot_ui.js/coach_chat",
)

bot_ui = replace_exact(
    bot_ui,
    r'''                think_time_ms: reqThinkMs,
                depth: reqDepth
            }),''',
    r'''                think_time_ms: reqThinkMs,
                depth: reqDepth,
                dual_engine: (typeof gameMode !== "undefined" && (gameMode === "bve" || gameMode === "bvb"))
            }),''',
    "chessis_bot_ui.js/bot_move_dual_flag",
)

open(bot_ui_path, "w", encoding="utf-8").write(bot_ui)
print("[OK] Patched static/chessis_bot_ui.js cleanly")


# =============================================================================
# 4. PATCH static/mod_analysis.js (Lock #opening-bar + Per-Move Book + ELO Case Fix)
# =============================================================================
mod_an_path = backup_file("static/mod_analysis.js")
mod_an = open(mod_an_path, "r", encoding="utf-8").read()

mod_an = replace_exact(
    mod_an,
    r'''        // Update Opening bar automatically when FEN book detects a transposition/theory move
        if (cls.opening && typeof historyIndex !== 'undefined' && historyIndex === idx) {
            var opBar = document.getElementById('opening-bar');
            if (opBar) opBar.innerText = cls.opening;
        }''',
    r'''        // Keep top #opening-bar locked to the played game's deepest detected opening during navigation/What-If
        if (cls.opening && typeof historyIndex !== 'undefined' && historyIndex === idx) {
            var isLiveEnd = (historyIndex === gameHistory.length - 1) && !(typeof isAnalysisBranchMode !== 'undefined' && isAnalysisBranchMode) && !window._jcMainlineBackup;
            if (isLiveEnd || !window._jcLockedGameOpening) {
                window._jcLockedGameOpening = cls.opening;
                var opBar = document.getElementById('opening-bar');
                if (opBar) opBar.innerText = cls.opening;
            }
        }''',
    "mod_analysis.js/opening_bar_lock",
)

mod_an = replace_exact(
    mod_an,
    r'''    var reasonText = cls.reason || cls.label || '';''',
    r'''    var reasonText = cls.reason || cls.label || '';
    var moveBookVar = cls.opening || rec.opening_book || '';
    if (moveBookVar && reasonText.indexOf(moveBookVar) === -1 && cls.key === 'book') {
        reasonText = 'Book: ' + moveBookVar + (reasonText && reasonText !== 'Book' ? (' • ' + reasonText) : '');
    }''',
    "mod_analysis.js/coach_book_variation",
)

mod_an = replace_exact(
    mod_an,
    r'''        if (counts) {
            var pen = Math.min(380,
                (counts.Blunder || 0) * 50 +
                (counts.Miss || 0) * 22 +
                (counts.Mistake || 0) * 14 +
                (counts.Inaccuracy || 0) * 4
            );
            rawPerf = Math.max(250, rawPerf - pen);
            Object.keys(counts).forEach(function(k) {
                if (k !== 'Book' && k !== 'Forced') nonBook += (counts[k] || 0);
            });
        }''',
    r'''        if (counts) {
            var pen = Math.min(380,
                (counts.blunder || counts.Blunder || 0) * 50 +
                (counts.miss || counts.Miss || 0) * 22 +
                (counts.mistake || counts.Mistake || 0) * 14 +
                (counts.inaccuracy || counts.Inaccuracy || 0) * 4
            );
            rawPerf = Math.max(250, rawPerf - pen);
            Object.keys(counts).forEach(function(k) {
                var kl = String(k || '').toLowerCase();
                if (kl !== 'book' && kl !== 'forced') nonBook += (counts[k] || 0);
            });
        }''',
    "mod_analysis.js/elo_case_fix",
)

open(mod_an_path, "w", encoding="utf-8").write(mod_an)
print("[OK] Patched static/mod_analysis.js cleanly")


# =============================================================================
# 5. PATCH static/mod_openings.js (Lock #opening-bar during What-If branches too)
# =============================================================================
mod_op_path = backup_file("static/mod_openings.js")
mod_op = open(mod_op_path, "r", encoding="utf-8").read()

mod_op = replace_exact(
    mod_op,
    r'''    let fullSanSeq = [];
    if (typeof gameHistory !== 'undefined' && Array.isArray(gameHistory) && gameHistory.length > 1) {
        for (let i = 1; i < gameHistory.length; i++) {
            if (gameHistory[i] && gameHistory[i].moveObj && gameHistory[i].moveObj.san) {
                fullSanSeq.push(gameHistory[i].moveObj.san);
            }
        }
    }''',
    r'''    let fullSanSeq = [];
    let sourceHist = (window._jcMainlineBackup && Array.isArray(window._jcMainlineBackup.history) && window._jcMainlineBackup.history.length > 1)
        ? window._jcMainlineBackup.history
        : (typeof gameHistory !== 'undefined' && Array.isArray(gameHistory) ? gameHistory : []);
    if (sourceHist.length > 1) {
        for (let i = 1; i < sourceHist.length; i++) {
            if (sourceHist[i] && sourceHist[i].moveObj && sourceHist[i].moveObj.san) {
                fullSanSeq.push(sourceHist[i].moveObj.san);
            }
        }
    }''',
    "mod_openings.js/whatif_opening_lock",
)

open(mod_op_path, "w", encoding="utf-8").write(mod_op)
print("[OK] Patched static/mod_openings.js cleanly")

# =============================================================================
# 6. SYNTAX VERIFICATION
# =============================================================================
py_compile.compile(os.path.join(ROOT, "custom_personality_engine.py"), doraise=True)
py_compile.compile(os.path.join(ROOT, "app.py"), doraise=True)
print("[PASS] Python syntax check passed for custom_personality_engine.py & app.py!")
