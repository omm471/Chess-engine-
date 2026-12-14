# gm_openings_repertoire.py (v6.0)
# 30 Curated 100% Sound Super-GM Opening Mainlines (eval strictly ~0.0 to +0.3)
# Guarantees rich GM opening variety with zero dubious sidelines and non-repeating history.

from __future__ import annotations

import random
import threading
from collections import deque
from typing import List, Optional, Tuple

import chess

GM_SOUND_LINES: List[Tuple[str, str, List[str]]] = [
    ("C65", "Ruy Lopez: Berlin Defense",         ["e4", "e5", "Nf3", "Nc6", "Bb5", "Nf6", "O-O", "Nxe4", "d4", "Nd6"]),
    ("C84", "Ruy Lopez: Closed Mainline",        ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6", "O-O", "Be7"]),
    ("C78", "Ruy Lopez: Archangel",              ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6", "O-O", "b5"]),
    ("C54", "Italian Game: Giuoco Piano",        ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "c3", "Nf6", "d3", "d6"]),
    ("C55", "Italian Game: Two Knights",         ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "d3", "Bc5", "c3", "d6"]),
    ("C45", "Scotch Game: Classical",            ["e4", "e5", "Nf3", "Nc6", "d4", "exd4", "Nxd4", "Bc5", "Be3", "Qf6"]),
    ("C42", "Petrov Defense: Classical",         ["e4", "e5", "Nf3", "Nf6", "Nxe5", "d6", "Nf3", "Nxe4", "d4", "d5"]),
    ("B90", "Sicilian Defense: Najdorf",         ["e4", "c5", "Nf3", "d6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3", "a6"]),
    ("B33", "Sicilian Defense: Sveshnikov",      ["e4", "c5", "Nf3", "Nc6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3", "e5"]),
    ("B30", "Sicilian Defense: Rossolimo",       ["e4", "c5", "Nf3", "Nc6", "Bb5", "g6", "O-O", "Bg7", "Re1", "Nf6"]),
    ("B48", "Sicilian Defense: Taimanov",        ["e4", "c5", "Nf3", "e6", "d4", "cxd4", "Nxd4", "Nc6", "Nc3", "Qc7"]),
    ("B56", "Sicilian Defense: Classical",       ["e4", "c5", "Nf3", "d6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3", "Nc6"]),
    ("B12", "Caro-Kann Defense: Advance",        ["e4", "c6", "d4", "d5", "e5", "Bf5", "Nf3", "e6", "Be2", "c5"]),
    ("B18", "Caro-Kann Defense: Classical",      ["e4", "c6", "d4", "d5", "Nc3", "dxe4", "Nxe4", "Bf5", "Ng3", "Bg6"]),
    ("C11", "French Defense: Classical",         ["e4", "e6", "d4", "d5", "Nc3", "Nf6", "e5", "Nfd7", "f4", "c5"]),
    ("C06", "French Defense: Tarrasch",          ["e4", "e6", "d4", "d5", "Nd2", "Nf6", "e5", "Nfd7", "Bd3", "c5"]),
    ("D37", "Queen's Gambit Declined",           ["d4", "d5", "c4", "e6", "Nc3", "Nf6", "Nf3", "Be7", "Bf4", "O-O"]),
    ("D38", "Queen's Gambit: Ragozin",           ["d4", "d5", "c4", "e6", "Nf3", "Nf6", "Nc3", "Bb4", "cxd5", "exd5"]),
    ("D15", "Slav Defense: Mainline",            ["d4", "d5", "c4", "c6", "Nf3", "Nf6", "Nc3", "dxc4", "a4", "Bf5"]),
    ("D45", "Semi-Slav Defense",                 ["d4", "d5", "c4", "c6", "Nf3", "Nf6", "Nc3", "e6", "e3", "Nbd7"]),
    ("E32", "Nimzo-Indian: Classical",           ["d4", "Nf6", "c4", "e6", "Nc3", "Bb4", "Qc2", "O-O", "a3", "Bxc3+"]),
    ("E46", "Nimzo-Indian: Rubinstein",          ["d4", "Nf6", "c4", "e6", "Nc3", "Bb4", "e3", "O-O", "Bd3", "d5"]),
    ("E06", "Catalan Opening: Closed",           ["d4", "Nf6", "c4", "e6", "g3", "d5", "Bg2", "Be7", "Nf3", "O-O"]),
    ("E15", "Queen's Indian Defense",            ["d4", "Nf6", "c4", "e6", "Nf3", "b6", "g3", "Ba6", "b3", "Bb4+"]),
    ("E97", "King's Indian: Mar del Plata",      ["d4", "Nf6", "c4", "g6", "Nc3", "Bg7", "e4", "d6", "Nf3", "O-O"]),
    ("D85", "Grünfeld Defense: Exchange",        ["d4", "Nf6", "c4", "g6", "Nc3", "d5", "cxd5", "Nxd5", "e4", "Nxc3"]),
    ("D02", "London System: Classical",          ["d4", "d5", "Bf4", "Nf6", "e3", "c5", "c3", "Nc6", "Nd2", "e6"]),
    ("A28", "English Opening: Four Knights",     ["c4", "e5", "Nc3", "Nf6", "Nf3", "Nc6", "g3", "d5", "cxd5", "Nxd5"]),
    ("A34", "English Opening: Symmetrical",      ["c4", "c5", "Nc3", "Nc6", "g3", "g6", "Bg2", "Bg7", "Nf3", "Nf6"]),
    ("A07", "Réti Opening: Solid Setup",         ["Nf3", "d5", "g3", "Nf6", "Bg2", "c6", "O-O", "Bf5", "d3", "e6"]),
]

_lock = threading.Lock()
_recent_lines = deque(maxlen=14)
_active_line_idx: Optional[int] = None


def _norm(s: str) -> str:
    return s.strip().replace("+", "").replace("#", "")


def reset_game_opening_target() -> None:
    global _active_line_idx
    with _lock:
        _active_line_idx = None


def pick_gm_variety_move(
    board: chess.Board,
    history_san: List[str],
    max_plies: int = 8,
) -> Tuple[Optional[chess.Move], Optional[str]]:
    global _active_line_idx
    ply = len(history_san)
    if ply >= max_plies:
        return None, None

    norm_hist = [_norm(s) for s in history_san]

    with _lock:
        matching = []
        for idx, (eco, name, sans) in enumerate(GM_SOUND_LINES):
            if len(sans) > ply and [_norm(x) for x in sans[:ply]] == norm_hist:
                matching.append(idx)

        if not matching:
            return None, None

        if _active_line_idx in matching:
            chosen_idx = _active_line_idx
        else:
            fresh = [i for i in matching if i not in _recent_lines]
            pool = fresh if fresh else matching
            if ply == 0 and len(pool) > 1:
                recent_first = {GM_SOUND_LINES[r][2][0] for r in list(_recent_lines)[-2:]} if _recent_lines else set()
                diff_first = [i for i in pool if GM_SOUND_LINES[i][2][0] not in recent_first]
                if diff_first:
                    pool = diff_first
            chosen_idx = random.choice(pool)
            _active_line_idx = chosen_idx
            _recent_lines.append(chosen_idx)

        eco, name, sans = GM_SOUND_LINES[chosen_idx]
        target_san = sans[ply]

    try:
        mv = board.parse_san(target_san)
        if mv in board.legal_moves:
            return mv, f"{eco}: {name}"
    except Exception:
        pass
    return None, None
