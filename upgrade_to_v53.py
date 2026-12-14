import os, py_compile

ROOT = os.path.dirname(os.path.abspath(__file__))

# 1. Patch custom_personality_engine.py -> v5.3 (fix board.pop() timeout leak + Win7 32-bit 1GB RAM cap)
cpe_path = os.path.join(ROOT, "custom_personality_engine.py")
cpe = open(cpe_path, "r", encoding="utf-8").read()

if "import struct" not in cpe:
    cpe = cpe.replace("import random\n", "import random\nimport struct\n", 1)

if "def get_total_ram_mb()" not in cpe:
    total_ram_fn = (
        "def get_total_ram_mb() -> int:\n"
        "    try:\n"
        "        with open(\"/proc/meminfo\", \"r\", encoding=\"utf-8\") as fh:\n"
        "            for line in fh:\n"
        "                if line.startswith(\"MemTotal:\"):\n"
        "                    return int(line.split()[1]) // 1024\n"
        "    except Exception:\n"
        "        pass\n"
        "    return 2048\n\n\n"
    )
    cpe = cpe.replace("def clamp_safe_engine_resources(", total_ram_fn + "def clamp_safe_engine_resources(", 1)

if "low_spec_pc" not in cpe:
    old_c = '    avail_mb = get_available_ram_mb()\n    on_termux = is_android_termux()'
    new_c = (
        '    bits = struct.calcsize("P") * 8\n'
        '    total_mb = get_total_ram_mb()\n'
        '    avail_mb = get_available_ram_mb()\n'
        '    on_termux = is_android_termux()\n'
        '    is_low_spec_pc = (not on_termux) and (bits == 32 or total_mb <= 1600 or avail_mb < 900)'
    )
    if old_c in cpe:
        cpe = cpe.replace(old_c, new_c, 1)
    cpe = cpe.replace(
        "    if on_termux:",
        "    if is_low_spec_pc:\n        max_t, max_h = 1, 16\n    elif on_termux:",
        1,
    )
    cpe = cpe.replace(
        '        "on_termux": on_termux,',
        '        "on_termux": on_termux,\n        "low_spec_pc": is_low_spec_pc,',
        1,
    )

NEW_AB_CLASS = """class CustomAlphaBetaEngine:
    # v5.3 zero-mutation Alpha-Beta + MVV-LVA + Quiescence search (<= 180ms)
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

    def search_candidates(self, board: chess.Board, max_depth: int, personality: str, top_k: int):
        work = board.copy(stack=False)
        moves = list(work.legal_moves)
        if not moves:
            return []
        if len(moves) == 1:
            return [(moves[0], 0.0)]
        self._nodes = 0
        self._deadline = time.perf_counter() + (self.time_budget_ms / 1000.0)
        moves.sort(key=lambda m: self._mvv_lva(work, m), reverse=True)
        best_scored = []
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
            cur = []
            try:
                for mv in moves:
                    work.push(mv)
                    try:
                        sc = -self._quiesce(work, -1e9, 1e9, personality, 0) if d == 1 else -self._negamax(work, d - 1, -1e9, 1e9, personality)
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


"""

s_idx = cpe.find("class CustomAlphaBetaEngine:")
e_idx = cpe.find("def _gaussian_softmax_pick(")
if s_idx != -1 and e_idx != -1:
    cpe = cpe[:s_idx] + NEW_AB_CLASS + cpe[e_idx:]

open(cpe_path, "w", encoding="utf-8").write(cpe)

# 2. Patch app.py -> v5.3 (Kasimir 3300 <= 25cp book guard + safe board copy)
app_path = os.path.join(ROOT, "app.py")
ap = open(app_path, "r", encoding="utf-8").read()
ap = ap.replace("return (best_cp - cp) <= 45", "return (best_cp - cp) <= 25")
ap = ap.replace("return (best_cp - cand_cp) <= 50", "return (best_cp - cand_cp) <= 25")
ap = ap.replace("min_ratio = 0.25 if is_super_gm else 0.15", "min_ratio = 0.30 if is_super_gm else 0.15")
ap = ap.replace(
    "pick_move_alpha_beta_personality(\n                        board,",
    "pick_move_alpha_beta_personality(\n                        board.copy(stack=True),",
)
open(app_path, "w", encoding="utf-8").write(ap)

py_compile.compile(cpe_path, doraise=True)
py_compile.compile(app_path, doraise=True)
print("OK: v5.3 direct in-place upgrade complete & syntax-verified!")
