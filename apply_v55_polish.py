import os, py_compile

ROOT = os.path.dirname(os.path.abspath(__file__))

# =========================================================================
# 1. UPGRADE maia_engine.py (v5.5 — +150 ELO Calibration + MCTS Nodes + Mate-in-1 Guard)
# =========================================================================
MAIA_ENGINE_V55 = """# maia_engine.py (v5.5) — Calibrated Offline Maia-1 Human-Like Engine (via Lc0 UCI)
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
"""

maia_path = os.path.join(ROOT, "maia_engine.py")
open(maia_path, "w", encoding="utf-8").write(MAIA_ENGINE_V55.lstrip())
py_compile.compile(maia_path, doraise=True)
print("[OK] 1/3 Upgraded maia_engine.py (v5.5: +150 ELO calibration + MCTS nodes + Mate-in-1 guard)")

# =========================================================================
# 2. CLEAN app.py (Restore clean 34-bot roster — no duplicate 43 bots)
# =========================================================================
app_path = os.path.join(ROOT, "app.py")
ap = open(app_path, "r", encoding="utf-8").read()

old_manifest_fn = """@app.route('/api/manifest', methods=['GET'])
def api_chessis_manifest():
    data = dict(_load_chessis_manifest())
    bots = list(data.get("bots", []))
    maia_bots = _build_maia_roster()
    if maia_bots:
        existing = {b.get("id") for b in bots}
        for mb in maia_bots:
            if mb["id"] not in existing:
                bots.append(mb)
    data["bots"] = bots
    data["maia_available"] = bool(maia_bots)
    data["maia_status"] = maia_engine.maia_status() if maia_engine is not None else {"available": False}
    return jsonify(data)"""

new_manifest_fn = """@app.route('/api/manifest', methods=['GET'])
def api_chessis_manifest():
    data = dict(_load_chessis_manifest())
    st = maia_engine.maia_status() if maia_engine is not None else {"available": False}
    data["maia_available"] = bool(st.get("available"))
    data["maia_status"] = st
    return jsonify(data)"""

if old_manifest_fn in ap:
    ap = ap.replace(old_manifest_fn, new_manifest_fn, 1)

open(app_path, "w", encoding="utf-8").write(ap)
py_compile.compile(app_path, doraise=True)
print("[OK] 2/3 Cleaned app.py (clean 34 bots restored; Maia runs silently in background)")

# =========================================================================
# 3. PATCH static/chessis_bot_ui.js (Restore Chess.com Original Sounds + Clean UI)
# =========================================================================
ui_path = os.path.join(ROOT, "static", "chessis_bot_ui.js")
ui = open(ui_path, "r", encoding="utf-8").read()

ui = ui.replace(
    '        { id: "masters",  label: "Masters"  },\n        { id: "maia",     label: "Maia"     }\n    ];',
    '        { id: "masters",  label: "Masters"  }\n    ];',
    1,
)

old_pill_v54 = (
    '            var maiaInfo = data.maia || (ChessisState.manifest && ChessisState.manifest.maia_status);\n'
    '            var maiaSuffix = (maiaInfo && maiaInfo.available) ? " • 🧠 Maia" : "";\n'
    '            pill.textContent = engLabel + " • " + (ac.threads || 1) + "C/" + (ac.hash_mb || 16) + "MB" + (ac.use_nnue ? " NNUE" : "") + maiaSuffix;\n'
    '            if (badge && maiaInfo && maiaInfo.available) {\n'
    '                badge.textContent = formatHardwareBadge(hw) + " • 🧠 Maia-1 Ready (" + (maiaInfo.weights_elos ? maiaInfo.weights_elos.length : 9) + " nets)";\n'
    '            }'
)
new_pill_clean = '            pill.textContent = engLabel + " • " + (ac.threads || 1) + "C/" + (ac.hash_mb || 16) + "MB" + (ac.use_nnue ? " NNUE" : "");'
if old_pill_v54 in ui:
    ui = ui.replace(old_pill_v54, new_pill_clean, 1)

old_opp_v54 = """                var maiaReady = Boolean(ChessisState.manifest && ChessisState.manifest.maia_available);
                var usesMaia = Boolean(botObj.is_maia) || (maiaReady && Number(botObj.elo) >= 1050 && Number(botObj.elo) <= 1950 && !botObj.full_strength);
                var maiaPill = usesMaia ? '<span class="chessis-style-pill" style="background:#1baca6;color:#fff;font-weight:800;">🧠 MAIA</span>' : '';
                pills.innerHTML =
                    '<span class="chessis-elo-pill">' + escapeHtml(botObj.elo) + '</span>' +
                    maiaPill +
                    '<span class="chessis-style-pill ' + styleClass + '">' + escapeHtml(styleLabel(botObj.style).toUpperCase()) + '</span>';"""
new_opp_clean = """                pills.innerHTML =
                    '<span class="chessis-elo-pill">' + escapeHtml(botObj.elo) + '</span>' +
                    '<span class="chessis-style-pill ' + styleClass + '">' + escapeHtml(styleLabel(botObj.style).toUpperCase()) + '</span>';"""
if old_opp_v54 in ui:
    ui = ui.replace(old_opp_v54, new_opp_clean, 1)

old_coach_v54 = """        var engId = String(data.search_engine || "");
        var isMaiaMove = (data.source !== "book") && (engId.indexOf("maia_") === 0);
        var proofBg = isMaiaMove ? "#1baca6" : (data.source === "book" ? "#a88865" : (engId === "alpha_beta_quiescence" ? "#d97706" : "#3b82f6"));
        var proofTxt = isMaiaMove
            ? ("🧠 " + engId.toUpperCase().replace("_", "-") + " Lc0")
            : (data.source === "book" ? "📖 BOOK" : (data.engine_proof || "⚡ SF-NNUE"));
        var proofBadge = '<span style="background:' + proofBg + ';color:#fff;padding:1px 6px;border-radius:3px;font-size:10px;font-weight:800;margin-right:5px;white-space:nowrap;">' + escapeHtml(proofTxt) + '</span>';

        var coachEl = byId("coach-bubble");
        if (coachEl) {
            var chatLine = data.chat ? (escapeHtml(data.chat) + " • ") : "";
            var reasonText = data.reasoning ? escapeHtml(data.reasoning) : "";
            var srcLabel = data.source === "book"
                ? (chatLine + (displayOpening ? escapeHtml(displayOpening) : "Opening Theory") + (reasonText ? " • " + reasonText : ""))
                : (chatLine + (reasonText || (escapeHtml(bot.elo) + " ELO")));
            coachEl.style.display = "flex";
            coachEl.style.borderLeftColor = proofBg;
            coachEl.title = bot.name + " [" + proofTxt + "]: " + (data.chat || data.reasoning || displayOpening || "");
            coachEl.innerHTML = proofBadge + '<div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;"><b>' + escapeHtml(bot.name) + ':</b> ' + srcLabel + '</div>';
        }
        var stLive = byId("status");
        if (stLive && moveObj && moveObj.san) {
            stLive.textContent = bot.name + " played " + moveObj.san + " • " + proofTxt;
        }"""

new_coach_clean = """        var coachEl = byId("coach-bubble");
        if (coachEl) {
            var chatLine = data.chat ? (escapeHtml(data.chat) + " • ") : "";
            var reasonText = data.reasoning ? escapeHtml(data.reasoning) : "";
            var srcLabel = data.source === "book"
                ? (chatLine + "Opening Book" + (displayOpening ? " • " + escapeHtml(displayOpening) : "") + (reasonText ? " • " + reasonText : ""))
                : (chatLine + escapeHtml(bot.elo) + " ELO" + (reasonText ? " • " + reasonText : ""));
            coachEl.title = (bot.name + ": " + (data.chat || data.reasoning || displayOpening || ""));
            coachEl.innerHTML = "<b>" + escapeHtml(bot.name) + ":</b> " + srcLabel;
        }"""
if old_coach_v54 in ui:
    ui = ui.replace(old_coach_v54, new_coach_clean, 1)

old_snd_fn = """    function getSoundUrlForEvent(eventKey) {
        var pack = ChessisState.audioPacks[ChessisState.soundPack] || ChessisState.audioPacks["default"];
        var rel = "";
        if (pack) {
            if (pack[eventKey]) rel = pack[eventKey];
            else if (eventKey === "promote" && pack.promotion) rel = pack.promotion;
            else if (eventKey === "start" && ChessisState.extraAudio.challenge) rel = ChessisState.extraAudio.challenge;
            else if (eventKey === "notify" && ChessisState.extraAudio.genius) rel = ChessisState.extraAudio.genius;
            else if (eventKey === "tenseconds" && ChessisState.extraAudio.low_time_beep) rel = ChessisState.extraAudio.low_time_beep;
            else if (pack.move) rel = pack.move;
        }
        if (!rel) return "";
        return "/bundle/" + rel.replace(/^\\/+/, "");
    }"""

new_snd_fn = """    var CHESSCOM_SOUND_MAP = {
        move: "/sound/move-self.mp3",
        capture: "/sound/capture.mp3",
        check: "/sound/move-check.mp3",
        castle: "/sound/castle.mp3",
        promotion: "/sound/promote.mp3",
        promote: "/sound/promote.mp3",
        enpassant: "/sound/capture.mp3",
        checkmate: "/sound/gameover.mp3",
        gameover: "/sound/gameover.mp3",
        "game-end": "/sound/game-end.webm",
        start: "/sound/game-start.mp3",
        illegal: "/sound/illegal.mp3",
        notify: "/sound/notify.mp3",
        premove: "/sound/premove.mp3",
        tenseconds: "/sound/tenseconds.mp3"
    };

    function getSoundUrlForEvent(eventKey) {
        if (!ChessisState.soundPack || ChessisState.soundPack === "chesscom") {
            return CHESSCOM_SOUND_MAP[eventKey] || CHESSCOM_SOUND_MAP.move;
        }
        var pack = ChessisState.audioPacks[ChessisState.soundPack] || ChessisState.audioPacks["default"];
        var rel = "";
        if (pack) {
            if (pack[eventKey]) rel = pack[eventKey];
            else if (eventKey === "promote" && pack.promotion) rel = pack.promotion;
            else if (eventKey === "start" && ChessisState.extraAudio.challenge) rel = ChessisState.extraAudio.challenge;
            else if (eventKey === "notify" && ChessisState.extraAudio.genius) rel = ChessisState.extraAudio.genius;
            else if (eventKey === "tenseconds" && ChessisState.extraAudio.low_time_beep) rel = ChessisState.extraAudio.low_time_beep;
            else if (pack.move) rel = pack.move;
        }
        if (!rel) return CHESSCOM_SOUND_MAP[eventKey] || CHESSCOM_SOUND_MAP.move;
        return "/bundle/" + rel.replace(/^\\/+/, "");
    }"""

if "CHESSCOM_SOUND_MAP" not in ui:
    assert old_snd_fn in ui, "getSoundUrlForEvent anchor missing"
    ui = ui.replace(old_snd_fn, new_snd_fn, 1)

ui = ui.replace(
    '        soundPack: localStorage.getItem("chessis_sound_pack") || "default",',
    '        soundPack: localStorage.getItem("chessis_sound_pack") || "chesscom",',
    1,
)

old_snd_sel = """        var sSel = byId("setting-sound-pack");
        if (sSel) {
            sSel.innerHTML = "";
            Object.keys(ChessisState.audioPacks).forEach(function(packId) {
                var opt = document.createElement("option");
                opt.value = packId;
                opt.textContent = packId.charAt(0).toUpperCase() + packId.slice(1);
                sSel.appendChild(opt);
            });
            var savedSound = localStorage.getItem("chessis_sound_pack") || "default";
            if (!ChessisState.audioPacks[savedSound]) savedSound = "default";
            sSel.value = savedSound;
            ChessisState.soundPack = savedSound;
        }"""

new_snd_sel = """        var sSel = byId("setting-sound-pack");
        if (sSel) {
            sSel.innerHTML = "";
            var ccOpt = document.createElement("option");
            ccOpt.value = "chesscom";
            ccOpt.textContent = "Chess.com (Original)";
            sSel.appendChild(ccOpt);
            Object.keys(ChessisState.audioPacks).forEach(function(packId) {
                var opt = document.createElement("option");
                opt.value = packId;
                opt.textContent = "Chessis " + packId.charAt(0).toUpperCase() + packId.slice(1);
                sSel.appendChild(opt);
            });
            if (!localStorage.getItem("chessis_v55_sound_migrated")) {
                localStorage.setItem("chessis_sound_pack", "chesscom");
                localStorage.setItem("chessis_v55_sound_migrated", "1");
            }
            var savedSound = localStorage.getItem("chessis_sound_pack") || "chesscom";
            if (savedSound !== "chesscom" && !ChessisState.audioPacks[savedSound]) savedSound = "chesscom";
            sSel.value = savedSound;
            ChessisState.soundPack = savedSound;
        }"""

if "Chess.com (Original)" not in ui:
    assert old_snd_sel in ui, "setting-sound-pack anchor missing"
    ui = ui.replace(old_snd_sel, new_snd_sel, 1)

open(ui_path, "w", encoding="utf-8").write(ui)
print("[OK] 3/3 Patched static/chessis_bot_ui.js (Chess.com Original Sounds default + Clean UI)")
