# maia_engine.py (v5.5) — Calibrated Offline Maia-1 Human-Like Engine (via Lc0 UCI)
# - Lichess->Chess.com ELO calibration (+150 weight shift so 1750 plays like real 1750)
# - Scaled MCTS nodes (1 / 4 / 12 / 24) + Mate-in-1 guard for >= 1400 ELO
# - Low-RAM BLAS settings (Threads=1, NNCacheSize=10000) safe alongside Stockfish on Android/Termux
# - Auto-disables on 32-bit or <= 1.6GB RAM PCs (Windows 7 32-bit 1GB RAM)

from __future__ import annotations

import os
import shutil
import stat
import struct
import subprocess
import threading
import time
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


def _nodes_for_elo(bot_elo: int) -> int:
    if bot_elo <= 1250:
        return 1
    if bot_elo <= 1550:
        return 4
    if bot_elo <= 1750:
        return 12
    return 24


def _find_mate_in_one(board: chess.Board) -> Optional[chess.Move]:
    for mv in board.legal_moves:
        if board.gives_check(mv):
            board.push(mv)
            is_mate = board.is_checkmate()
            board.pop()
            if is_mate:
                return mv
    return None


class MaiaEngineManager:
    def __init__(self):
        self._lock = threading.RLock()
        self.proc: Optional[subprocess.Popen] = None
        self.lc0_path: Optional[str] = None
        self.loaded_weight_elo: Optional[int] = None
        self.disabled_reason: Optional[str] = None
        self.moves_played: int = 0
        self.last_move_ms: int = 0

    def close(self) -> None:
        with self._lock:
            if self.proc is None:
                return
            proc = self.proc
            self.proc = None
            self.loaded_weight_elo = None
            try:
                if proc.poll() is None and proc.stdin:
                    proc.stdin.write("quit\n")
                    proc.stdin.flush()
                    proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def _send(self, cmd: str) -> None:
        if self.proc and self.proc.stdin:
            self.proc.stdin.write(cmd + "\n")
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
        calibrated_elo = target_elo + 150
        nearest_elo = min(weights.keys(), key=lambda e: abs(e - calibrated_elo))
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
            t0 = time.perf_counter()
            loaded_elo = self._ensure_weight_loaded(bot_elo)
            if loaded_elo is None:
                return None, None
            if bot_elo >= 1400:
                mate_mv = _find_mate_in_one(board.copy(stack=False))
                if mate_mv is not None and mate_mv in board.legal_moves:
                    self.moves_played += 1
                    self.last_move_ms = int((time.perf_counter() - t0) * 1000)
                    return mate_mv, loaded_elo
            try:
                nodes = _nodes_for_elo(bot_elo)
                self._send(f"position fen {board.fen()}")
                self._send(f"go nodes {nodes}")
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
                        self.moves_played += 1
                        self.last_move_ms = int((time.perf_counter() - t0) * 1000)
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
        "moves_played": _MAIA_MANAGER.moves_played,
        "last_move_ms": _MAIA_MANAGER.last_move_ms,
    }
