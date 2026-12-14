# polyglot_book_manager.py (v6.2 — Multi-Book Merger + Gambits & Full Opening Variety)
# 100% REAL Polyglot (.bin) Opening Book Manager — ZERO hardcoded move lines!

from __future__ import annotations

import os
import random
import threading
from collections import deque
from typing import Any, Dict, List, Optional, Tuple

import chess
import chess.polyglot

_ROOT = os.path.dirname(os.path.abspath(__file__))
_BOOKS_DIR = os.path.join(_ROOT, "Chessis_Master_Bundle", "assets", "books")

STYLE_BOOK_POOLS: Dict[str, List[str]] = {
    "aggressive": [
        "komodovariety.bin", "rodent.bin", "daring.bin", "gm2001.bin",
        "gm2600.bin", "titans.bin", "elo2400.bin", "komodo.bin",
    ],
    "defensive": [
        "rodent.bin", "baron30.bin", "gm2600.bin", "komodovariety.bin",
        "gm2001.bin", "performance.bin", "komodo.bin",
    ],
    "natural_gm": [
        "komodovariety.bin", "rodent.bin", "gm2600.bin", "gm2001.bin",
        "baron30.bin", "komodo.bin", "daring.bin", "performance.bin",
    ],
    "club": [
        "komodovariety.bin", "rodent.bin", "elo2400.bin", "human.bin",
        "titans.bin", "gm2001.bin", "baron30.bin", "komodo.bin",
    ],
}

_lock = threading.Lock()
_recent_books: deque = deque(maxlen=6)
_recent_ply_seqs: Dict[int, deque] = {
    0: deque(maxlen=6),
    1: deque(maxlen=16),
    2: deque(maxlen=26),
    3: deque(maxlen=30),
    4: deque(maxlen=30),
    5: deque(maxlen=30),
}
_active_game_book: Optional[str] = None
_last_game_sig: str = ""

import json as _json_mod
_TRACKER_FILE = os.path.join(_ROOT, "recent_openings_tracker.json")


def _load_persisted_openings() -> None:
    try:
        if os.path.isfile(_TRACKER_FILE):
            data = _json_mod.loads(open(_TRACKER_FILE, "r", encoding="utf-8").read())
            for k_str, vals in (data.get("ply_seqs") or {}).items():
                k_int = int(k_str)
                if k_int in _recent_ply_seqs and isinstance(vals, list):
                    for v in vals[-_recent_ply_seqs[k_int].maxlen:]:
                        _recent_ply_seqs[k_int].append(str(v))
            for bk in (data.get("recent_books") or [])[-6:]:
                _recent_books.append(str(bk))
    except Exception:
        pass


def _save_persisted_openings() -> None:
    try:
        payload = {
            "recent_books": list(_recent_books),
            "ply_seqs": {str(k): list(v) for k, v in _recent_ply_seqs.items()},
        }
        open(_TRACKER_FILE, "w", encoding="utf-8").write(_json_mod.dumps(payload))
    except Exception:
        pass


_load_persisted_openings()



def list_real_books(books_dir: Optional[str] = None) -> Dict[str, str]:
    bdir = books_dir or _BOOKS_DIR
    found: Dict[str, str] = {}
    if not os.path.isdir(bdir):
        return found
    for fn in sorted(os.listdir(bdir)):
        if fn.lower().endswith(".bin"):
            fp = os.path.join(bdir, fn)
            try:
                if os.path.getsize(fp) >= 16_384:
                    found[fn.lower()] = fp
            except Exception:
                continue
    return found


def reset_game_book_selection() -> None:
    global _active_game_book, _last_game_sig
    with _lock:
        _active_game_book = None
        _last_game_sig = ""


def _get_pool_books(style: str, elo: int, books_dir: Optional[str] = None) -> List[Tuple[str, str]]:
    available = list_real_books(books_dir)
    if not available:
        return []

    st = str(style or "natural").lower()
    if elo < 1600:
        pool_key = "club"
    elif st in ("aggressive", "trappy"):
        pool_key = "aggressive"
    elif st == "defensive":
        pool_key = "defensive"
    else:
        pool_key = "natural_gm"

    ordered: List[str] = []
    for k in STYLE_BOOK_POOLS[pool_key]:
        if k in available and k not in ordered:
            if elo >= 2500 and k == "elo2400.bin":
                continue
            ordered.append(k)
    for k in sorted(available.keys()):
        if k not in ordered:
            if elo >= 2500 and k == "elo2400.bin":
                continue
            ordered.append(k)

    if not ordered:
        ordered = sorted(available.keys())

    return [(os.path.basename(available[k]), available[k]) for k in ordered]


def _pick_featured_book_for_new_game(books: List[Tuple[str, str]]) -> str:
    global _active_game_book
    names = [bn for bn, _ in books]
    with _lock:
        fresh = [n for n in names if n not in _recent_books]
        pool = fresh if fresh else names
        chosen = random.choice(pool)
        _active_game_book = chosen
        _recent_books.append(chosen)
        return chosen


def pick_real_polyglot_move(
    board: chess.Board,
    bot_cfg: Dict[str, Any],
    history_san: List[str],
    max_plies: int = 10,
    opening_mode: str = "variety",
    sanity_check_fn=None,
    books_dir: Optional[str] = None,
) -> Tuple[Optional[chess.Move], Optional[str], Dict[str, Any]]:
    global _active_game_book, _last_game_sig

    ply = len(history_san)
    elo = int((bot_cfg or {}).get("elo", 2200) or 2200)
    style = str((bot_cfg or {}).get("style", "natural") or "natural").lower()
    is_super_gm = bool((bot_cfg or {}).get("full_strength")) or elo >= 2700

    eff_max = min(max_plies, 10) if is_super_gm else max(max_plies, 10)
    if ply >= eff_max:
        return None, None, {}

    books = _get_pool_books(style, elo, books_dir=books_dir)
    if not books:
        return None, None, {}

    # Auto-rotate featured .bin book on EVERY new game (ply 0 or ply 1)
    cur_sig = " ".join(history_san[:2])
    if ply == 0 or (ply == 1 and cur_sig != _last_game_sig):
        featured = _pick_featured_book_for_new_game(books)
        _last_game_sig = cur_sig
    else:
        with _lock:
            featured = _active_game_book or books[0][0]

    books_ordered = sorted(books, key=lambda pair: (0 if pair[0] == featured else 1))

    if opening_mode == "exact":
        for bk_name, bk_path in books_ordered:
            try:
                with chess.polyglot.open_reader(bk_path) as reader:
                    entries = [e for e in reader.find_all(board) if e.move in board.legal_moves]
            except Exception:
                continue
            if entries:
                entries.sort(key=lambda e: e.weight, reverse=True)
                best = entries[0]
                tot = sum(max(1, int(e.weight)) for e in entries)
                return best.move, bk_name, {
                    "book_file": bk_name,
                    "weight": int(best.weight),
                    "freq_pct": max(1, min(100, int(round((best.weight / float(tot)) * 100)))),
                    "candidates": len(entries),
                    "books_merged": 1,
                }
        return None, None, {}

    # VARIETY MODE: Merge ALL real .bin books -> Normalize weights -> Unlock Gambits & Full Diversity
    merged: Dict[str, Dict[str, Any]] = {}
    books_hit = 0

    for bk_name, bk_path in books_ordered:
        try:
            with chess.polyglot.open_reader(bk_path) as reader:
                entries = [e for e in reader.find_all(board) if e.move in board.legal_moves]
        except Exception:
            continue
        if not entries:
            continue

        books_hit += 1
        entries.sort(key=lambda e: e.weight, reverse=True)
        top_w = max(1.0, float(entries[0].weight))
        tot_w = sum(max(1.0, float(e.weight)) for e in entries)

        # Keep real gambits & fighting sidelines (down to 2% of top weight in early opening)
        min_rel = 0.02 if ply <= 4 else (0.05 if ply <= 7 else 0.10)
        featured_boost = 1.75 if bk_name == featured else 1.0

        for e in entries[:16]:
            rel = float(e.weight) / top_w
            if rel < min_rel:
                continue
            uci = e.move.uci()
            norm_score = (rel * 1000.0) * featured_boost
            freq_pct = max(1, min(100, int(round((max(1.0, float(e.weight)) / tot_w) * 100.0))))
            if uci not in merged:
                merged[uci] = {
                    "move": e.move,
                    "score": norm_score,
                    "best_book": bk_name,
                    "best_book_rel": rel * featured_boost,
                    "freq_pct": freq_pct,
                    "raw_weight": int(e.weight),
                    "book_count": 1,
                }
            else:
                merged[uci]["score"] += norm_score * 0.45
                merged[uci]["book_count"] += 1
                if (rel * featured_boost) > merged[uci]["best_book_rel"]:
                    merged[uci]["best_book"] = bk_name
                    merged[uci]["best_book_rel"] = rel * featured_boost
                    merged[uci]["freq_pct"] = freq_pct

    if not merged:
        return None, None, {}

    cand_list = sorted(merged.values(), key=lambda d: d["score"], reverse=True)
    pool = cand_list[:14] if ply <= 4 else cand_list[:6]

    if ply in _recent_ply_seqs and len(pool) > 1:
        with _lock:
            recent_set = set(_recent_ply_seqs[ply])
        fresh = []
        for item in pool:
            try:
                seq = " ".join(list(history_san) + [board.san(item["move"])])
                if seq not in recent_set:
                    fresh.append(item)
            except Exception:
                fresh.append(item)
        if fresh:
            pool = fresh

    if ply <= 3:
        exp = 0.22 if style != "defensive" else 0.35
    elif ply <= 6:
        exp = 0.40
    else:
        exp = 0.68

    weights = []
    for item in pool:
        w = max(1.0, float(item["score"]) ** exp)
        if style in ("aggressive", "trappy") and ply <= 5:
            mv = item["move"]
            piece = board.piece_at(mv.from_square)
            if board.is_capture(mv) or (piece and piece.piece_type == chess.PAWN and chess.square_file(mv.to_square) in (1, 2, 3, 5)):
                w *= 1.35
        weights.append(w)

    chosen = None
    remaining_pool = list(pool)
    remaining_w = list(weights)

    for _ in range(min(3, len(remaining_pool))):
        pick_idx = random.choices(range(len(remaining_pool)), weights=remaining_w, k=1)[0]
        cand = remaining_pool.pop(pick_idx)
        remaining_w.pop(pick_idx)

        if sanity_check_fn is not None and (is_super_gm or elo >= 2500) and ply >= 2:
            if not sanity_check_fn(board, cand["move"]):
                continue
        chosen = cand
        break

    if chosen is None:
        top_cand = cand_list[0]
        if sanity_check_fn is None or not (is_super_gm or elo >= 2500) or ply < 2 or sanity_check_fn(board, top_cand["move"]):
            chosen = top_cand
        else:
            return None, None, {}

    try:
        san_mv = board.san(chosen["move"])
        if ply in _recent_ply_seqs:
            with _lock:
                _recent_ply_seqs[ply].append(" ".join(list(history_san) + [san_mv]))
                if ply in (1, 3):
                    _save_persisted_openings()
    except Exception:
        pass

    return chosen["move"], chosen["best_book"], {
        "book_file": chosen["best_book"],
        "weight": chosen["raw_weight"],
        "freq_pct": chosen["freq_pct"],
        "candidates": len(cand_list),
        "books_merged": books_hit,
        "featured_book": featured,
        "style_pool": style,
    }


def book_inventory_summary(books_dir: Optional[str] = None) -> Dict[str, Any]:
    avail = list_real_books(books_dir)
    return {
        "count": len(avail),
        "books": sorted(os.path.basename(p) for p in avail.values()),
    }
