import os, py_compile

ROOT = os.path.dirname(os.path.abspath(__file__))

MAIA_ENGINE_CODE = """# maia_engine.py — Offline Maia-1 Neural Human-Like Bot Engine (via Lc0 UCI)
# - Runs official CSSLab Maia-1 weights (maia-1100.pb.gz .. maia-1900.pb.gz) at `go nodes 1`
# - Low-RAM BLAS settings (Threads=1, NNCacheSize=10000) safe alongside Stockfish on Android/Termux
# - Auto-disables on 32-bit or <= 1.6GB RAM PCs (Windows 7 32-bit 1GB RAM) with seamless fallback

from __future__ import annotations

import os
import shutil
import stat
import struct
import subprocess
import threading
from typing import Dict, Optional, Tuple

import chess

_ROOT = os.path.dirname(os.path.abspath(__file__))
_BUNDLE_ENGINES = os.path.join(_ROOT, "Chessis_Master_Bundle", "engines")
_MAIA_WEIGHTS_DIR = os.path.join(_BUNDLE_ENGINES, "maia")


def _is_low_spec_pc() -> bool:
    on_termux = (
        "ANDROID_ROOT" in os.environ
        or "TERMUX_VERSION" in os.environ
        or os.path.isdir("/data/data/com.termux")
    )
    if on_termux:
        return False
    if struct.calcsize("P") * 8 == 32:
        return True
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    if (int(line.split()[1]) // 1024) <= 1600:
                        return True
                    break
    except Exception:
        pass
    return False


def _stage_lc0_binary(path: str) -> str:
    if path.startswith(("/storage/", "/sdcard/", "/mnt/")):
        cache_dir = os.path.join(os.path.expanduser("~"), ".chessis_engines")
        os.makedirs(cache_dir, exist_ok=True)
        staged = os.path.join(cache_dir, os.path.basename(path))
        if not os.path.exists(staged) or os.path.getsize(staged) != os.path.getsize(path):
            shutil.copy2(path, staged)
        os.chmod(staged, 0o755)
        return staged
    try:
        st = os.stat(path)
        if not (st.st_mode & stat.S_IXUSR):
            os.chmod(path, st.st_mode | 0o755)
    except Exception:
        pass
    return path


def find_lc0_binary() -> Optional[str]:
    if _is_low_spec_pc():
        return None
    candidates = [
        os.path.join(_BUNDLE_ENGINES, "lib_lc0.so"),
        os.path.join(os.path.expanduser("~"), ".chessis_engines", "lib_lc0.so"),
        shutil.which("lc0") or "",
    ]
    for cand in candidates:
        if cand and os.path.isfile(cand):
            return _stage_lc0_binary(cand)
    return None


def list_available_maia_weights() -> Dict[int, str]:
    weights: Dict[int, str] = {}
    if not os.path.isdir(_MAIA_WEIGHTS_DIR):
        return weights
    for fn in os.listdir(_MAIA_WEIGHTS_DIR):
        low = fn.lower()
        if low.startswith("maia-") and low.endswith(".pb.gz"):
            try:
                elo = int(low.replace("maia-", "").replace(".pb.gz", ""))
                fp = os.path.join(_MAIA_WEIGHTS_DIR, fn)
                if os.path.getsize(fp) > 500_000:
                    weights[elo] = fp
            except Exception:
                continue
    return weights


class MaiaEngineManager:
    def __init__(self):
        self._lock = threading.RLock()
        self.proc: Optional[subprocess.Popen] = None
        self.lc0_path: Optional[str] = None
        self.loaded_weight_elo: Optional[int] = None
        self.disabled_reason: Optional[str] = None

    def close(self) -> None:
        with self._lock:
            if self.proc is None:
                return
            proc = self.proc
            self.proc = None
            self.loaded_weight_elo = None
            try:
                if proc.poll() is None and proc.stdin:
                    proc.stdin.write("quit\\n")
                    proc.stdin.flush()
                    proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def _send(self, cmd: str) -> None:
        if self.proc and self.proc.stdin:
            self.proc.stdin.write(cmd + "\\n")
            self.proc.stdin.flush()

    def _wait_for(self, token: str) -> bool:
        if not self.proc or not self.proc.stdout:
            return False
        while True:
            line = self.proc.stdout.readline()
            if not line:
                return False
            if token in line:
                return True

    def _ensure_weight_loaded(self, target_elo: int) -> Optional[int]:
        if self.disabled_reason:
            return None
        weights = list_available_maia_weights()
        if not weights:
            return None
        nearest_elo = min(weights.keys(), key=lambda e: abs(e - target_elo))
        weight_path = weights[nearest_elo]

        if self.proc is not None and self.proc.poll() is None and self.loaded_weight_elo == nearest_elo:
            return nearest_elo

        lc0_bin = self.lc0_path or find_lc0_binary()
        if not lc0_bin:
            return None
        self.lc0_path = lc0_bin

        self.close()
        try:
            self.proc = subprocess.Popen(
                [lc0_bin],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
            self._send("uci")
            if not self._wait_for("uciok"):
                self.close()
                return None
            self._send("setoption name Backend value blas")
            self._send("setoption name Threads value 1")
            self._send("setoption name NNCacheSize value 10000")
            self._send(f"setoption name WeightsFile value {weight_path}")
            self._send("isready")
            if not self._wait_for("readyok"):
                self.close()
                return None
            self.loaded_weight_elo = nearest_elo
            return nearest_elo
        except Exception:
            self.close()
            return None

    def pick_human_move(self, board: chess.Board, bot_elo: int) -> Tuple[Optional[chess.Move], Optional[int]]:
        if board.is_game_over():
            return None, None
        with self._lock:
            loaded_elo = self._ensure_weight_loaded(bot_elo)
            if loaded_elo is None:
                return None, None
            try:
                self._send(f"position fen {board.fen()}")
                self._send("go nodes 1")
                best_uci = None
                while True:
                    line = self.proc.stdout.readline()
                    if not line:
                        break
                    s = line.strip()
                    if s.startswith("bestmove"):
                        parts = s.split()
                        if len(parts) >= 2 and parts[1] != "(none)":
                            best_uci = parts[1]
                        break
                if best_uci:
                    mv = chess.Move.from_uci(best_uci)
                    if mv in board.legal_moves:
                        return mv, loaded_elo
            except Exception:
                self.close()
            return None, None


_MAIA_MANAGER = MaiaEngineManager()


def pick_maia_move(board: chess.Board, bot_elo: int) -> Tuple[Optional[chess.Move], Optional[int]]:
    return _MAIA_MANAGER.pick_human_move(board, bot_elo)


def close_maia_engine() -> None:
    _MAIA_MANAGER.close()


def maia_status() -> Dict[str, object]:
    w = list_available_maia_weights()
    b = find_lc0_binary()
    return {
        "available": bool(b and w and not _MAIA_MANAGER.disabled_reason),
        "lc0_binary": b,
        "weights_elos": sorted(w.keys()),
        "loaded_elo": _MAIA_MANAGER.loaded_weight_elo,
    }
"""

maia_path = os.path.join(ROOT, "maia_engine.py")
with open(maia_path, "w", encoding="utf-8") as fh:
    fh.write(MAIA_ENGINE_CODE.lstrip())

app_path = os.path.join(ROOT, "app.py")
ap = open(app_path, "r", encoding="utf-8").read()

if "import maia_engine" not in ap:
    old_imp = "try:\n    import custom_personality_engine\nexcept Exception:\n    custom_personality_engine = None"
    new_imp = old_imp + "\n\ntry:\n    import maia_engine\nexcept Exception:\n    maia_engine = None"
    assert old_imp in ap, "custom_personality_engine import anchor missing"
    ap = ap.replace(old_imp, new_imp, 1)

if "maia_engine.close_maia_engine()" not in ap:
    old_clean = "atexit.register(_cleanup_chessis_bot)"
    new_clean = (
        "atexit.register(_cleanup_chessis_bot)\n"
        "if maia_engine is not None:\n"
        "    atexit.register(maia_engine.close_maia_engine)"
    )
    assert old_clean in ap, "atexit anchor missing"
    ap = ap.replace(old_clean, new_clean, 1)

if 'search_engine_used = f"maia_{maia_elo}"' not in ap:
    old_init = (
        "            # Stage 2A (Pillar 1 & 2): <= 1300 ELO -> Custom Negamax + Alpha-Beta + Quiescence Engine\n"
        "            chosen_move = None\n"
        "            eval_cp = None\n"
        "            search_engine_used = \"stockfish_nnue\"\n"
        "            personality_used = str(bot_cfg.get(\"style\", \"natural\"))"
    )
    maia_stage = (
        "            # Stage 2M (Maia-1 Neural Human-Like Bots): 1050-1950 ELO on 64-bit / Termux\n"
        "            chosen_move = None\n"
        "            eval_cp = None\n"
        "            search_engine_used = \"stockfish_nnue\"\n"
        "            personality_used = str(bot_cfg.get(\"style\", \"natural\"))\n"
        "            if (\n"
        "                maia_engine is not None\n"
        "                and 1050 <= bot_elo_num <= 1950\n"
        "                and not bool(bot_cfg.get(\"full_strength\"))\n"
        "            ):\n"
        "                try:\n"
        "                    m_mv, maia_elo = maia_engine.pick_maia_move(board, bot_elo_num)\n"
        "                    if m_mv is not None and m_mv in board.legal_moves:\n"
        "                        chosen_move = m_mv\n"
        "                        search_engine_used = f\"maia_{maia_elo}\"\n"
        "                except Exception:\n"
        "                    chosen_move = None\n\n"
        "            # Stage 2A (Pillar 1 & 2): <= 1300 ELO -> Custom Negamax + Alpha-Beta + Quiescence Engine"
    )
    assert old_init in ap, "Stage 2A anchor missing"
    ap = ap.replace(old_init, maia_stage, 1)
    ap = ap.replace(
        "            if (\n                custom_personality_engine is not None\n                and bot_elo_num <= 1300",
        "            if (\n                chosen_move is None\n                and custom_personality_engine is not None\n                and bot_elo_num <= 1300",
        1,
    )

open(app_path, "w", encoding="utf-8").write(ap)
py_compile.compile(maia_path, doraise=True)
py_compile.compile(app_path, doraise=True)
print("OK: maia_engine.py created & app.py patched cleanly!")
