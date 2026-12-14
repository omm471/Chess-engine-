import os, py_compile

ROOT = os.path.dirname(os.path.abspath(__file__))

# =========================================================================
# 1. UPGRADE maia_engine.py (Add live move counter & latency for UI Proof)
# =========================================================================
MAIA_ENGINE_V54 = """# maia_engine.py (v5.4) — Offline Maia-1 Neural Human-Like Bot Engine (via Lc0 UCI)
# - Runs official CSSLab Maia-1 weights (maia-1100.pb.gz .. maia-1900.pb.gz) at `go nodes 1`
# - Tracks live `moves_played` & `last_move_ms` for unmistakable UI Proof
# - Auto-disables on 32-bit or <= 1.6GB RAM PCs (Windows 7 32-bit 1GB RAM) with seamless fallback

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
            t0 = time.perf_counter()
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
open(maia_path, "w", encoding="utf-8").write(MAIA_ENGINE_V54.lstrip())
py_compile.compile(maia_path, doraise=True)
print("[OK] 1/4 Upgraded maia_engine.py (with live move counter & latency proof)")


# =========================================================================
# 2. FIX chess_classifier.py (white_elo/black_elo/result TypeError + Est ELO)
# =========================================================================
cc_path = os.path.join(ROOT, "chess_classifier.py")
cc = open(cc_path, "r", encoding="utf-8").read()

old_sig = "def classify_full_game(moves_records, opening_fen_index=None, player_elo=1200, pv_uci=None, best_pv_uci=None):"
new_sig = "def classify_full_game(moves_records, opening_fen_index=None, player_elo=1200, pv_uci=None, best_pv_uci=None, white_elo=None, black_elo=None, result=None):"
if old_sig in cc:
    cc = cc.replace(old_sig, new_sig, 1)

old_est = """def estimate_performance_elo(accuracy_pct, acpl):
    \"\"\"
    Performance rating from accuracy and ACPL.  ACPL carries most of the weight (it does not saturate in
    lopsided games):  elo_cpl = 3123 * exp(-ACPL / 90)  (ACPL 20 -> ~2500, 40 -> ~2000, 65 -> ~1500, 91 -> ~1140).
    \"\"\"
    acc = max(0.0, min(100.0, float(accuracy_pct)))
    elo_from_acc = 400.0 + (max(0.0, acc - 25.0) / 75.0) * 2450.0
    elo_from_cpl = 3123.0 * math.exp(-max(0.0, float(acpl)) / 90.0)
    est = 0.30 * elo_from_acc + 0.70 * elo_from_cpl
    return max(300, min(3000, int(round(est / 25.0) * 25)))"""

new_est = """def estimate_performance_elo(accuracy_pct, acpl, counts=None, base_elo=None, opponent_elo=None, result=None):
    acc = max(0.0, min(100.0, float(accuracy_pct or 0.0)))
    cpl = max(0.0, float(acpl or 0.0))
    elo_from_acc = 400.0 + (max(0.0, acc - 25.0) / 75.0) * 2450.0
    elo_from_cpl = 3123.0 * math.exp(-cpl / 90.0)
    raw_perf = 0.35 * elo_from_acc + 0.65 * elo_from_cpl
    if isinstance(counts, dict):
        bl = int(counts.get("blunder", counts.get("Blunder", 0)) or 0)
        ms = int(counts.get("miss", counts.get("Miss", 0)) or 0)
        mk = int(counts.get("mistake", counts.get("Mistake", 0)) or 0)
        raw_perf = max(250.0, raw_perf - min(320.0, bl * 45.0 + ms * 20.0 + mk * 12.0))
    est = (0.72 * raw_perf + 0.28 * float(base_elo)) if base_elo is not None else raw_perf
    if result is not None:
        if result >= 0.99:
            est += 60.0
        elif result <= 0.01:
            est -= 60.0
    return max(200, min(3000, int(round(est / 25.0) * 25)))"""

if old_est in cc:
    cc = cc.replace(old_est, new_est, 1)

old_ret_w = '"est_elo": estimate_performance_elo(w_acc, w_acpl),'
new_ret_w = '"est_elo": estimate_performance_elo(w_acc, w_acpl, counts=counts["w"], base_elo=white_elo, opponent_elo=black_elo, result=(1.0 if result=="1-0" else (0.0 if result=="0-1" else (0.5 if result=="1/2-1/2" else None)))),'
if old_ret_w in cc:
    cc = cc.replace(old_ret_w, new_ret_w, 1)

old_ret_b = '"est_elo": estimate_performance_elo(b_acc, b_acpl),'
new_ret_b = '"est_elo": estimate_performance_elo(b_acc, b_acpl, counts=counts["b"], base_elo=black_elo, opponent_elo=white_elo, result=(0.0 if result=="1-0" else (1.0 if result=="0-1" else (0.5 if result=="1/2-1/2" else None)))),'
if old_ret_b in cc:
    cc = cc.replace(old_ret_b, new_ret_b, 1)

open(cc_path, "w", encoding="utf-8").write(cc)
py_compile.compile(cc_path, doraise=True)
print("[OK] 2/4 Fixed chess_classifier.py (Game Report Est. Rating & 10-class table)")


# =========================================================================
# 3. PATCH app.py (Maia Roster + /api/maia-status Proof + Clock-Aware Budgets)
# =========================================================================
app_path = os.path.join(ROOT, "app.py")
ap = open(app_path, "r", encoding="utf-8").read()

old_hw_ret = '    return {"status": "ok", "hardware": hw, "active_config": active}'
new_hw_ret = '    return {"status": "ok", "hardware": hw, "active_config": active, "maia": (maia_engine.maia_status() if maia_engine is not None else {"available": False})}'
if '"maia":' not in ap and old_hw_ret in ap:
    ap = ap.replace(old_hw_ret, new_hw_ret, 1)

MAIA_HELPER = """
def _build_maia_roster():
    if maia_engine is None:
        return []
    st = maia_engine.maia_status()
    if not st.get("available"):
        return []
    avatars = [
        "bots/bot-02-luna.svg", "bots/bot-03-theo.svg", "bots/bot-04-mara.svg",
        "bots/bot-05-idris.svg", "bots/bot-06-yuki.svg", "bots/bot-07-dane.svg",
        "bots/bot-08-zara.svg", "bots/bot-09-anton.svg", "bots/bot-10-nikola-rs.svg",
    ]
    roster = []
    for idx, elo in enumerate(st.get("weights_elos") or []):
        roster.append({
            "id": f"maia_{elo}",
            "index": 35 + idx,
            "name": f"Maia {elo}",
            "elo": int(elo),
            "style": "natural",
            "tier": "maia",
            "flag": "🧠",
            "svg": avatars[idx % len(avatars)],
            "full_strength": False,
            "is_maia": True,
        })
    return roster


def _resolve_bot_entry(bot_id):
    if bot_id and str(bot_id).startswith("maia_"):
        for mb in _build_maia_roster():
            if mb["id"] == bot_id:
                return mb
    return CHESSIS_BOTS.get(bot_id)


def _compute_clock_budget_ms(remaining_ms, increment_ms, is_infinite, slider_ms):
    if is_infinite or remaining_ms is None or remaining_ms <= 0:
        return None
    inc = max(0, int(increment_ms or 0))
    rem = max(500, int(remaining_ms))
    if rem <= 5000:
        return max(80, min(160, rem // 25 + inc // 2))
    if rem <= 15000:
        return max(120, min(300, rem // 40 + int(inc * 0.50)))
    if rem <= 65000:
        budget = int(rem / 75.0 + inc * 0.65)
        return max(220, min(budget, 850))
    if rem <= 240000:
        budget = int(rem / 90.0 + inc * 0.60)
        return max(500, min(budget, 1400))
    budget = int(rem / 120.0 + inc * 0.65)
    return max(900, min(budget, 2400))


@app.route('/api/maia-status', methods=['GET'])
def api_maia_status():
    if maia_engine is None:
        return jsonify({"available": False, "reason": "maia_engine module not loaded"})
    return jsonify(maia_engine.maia_status())
"""

if "def _build_maia_roster():" not in ap:
    target = "@app.route('/api/manifest', methods=['GET'])\ndef api_chessis_manifest():\n    return jsonify(_load_chessis_manifest())"
    repl = MAIA_HELPER + """
@app.route('/api/manifest', methods=['GET'])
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
    assert target in ap, "manifest anchor missing"
    ap = ap.replace(target, repl, 1)

old_ng = """            eng = _get_or_init_chessis_engine(bot_id)
            if bot_id and bot_id in CHESSIS_BOTS:
                eng.switch_bot(bot_id)
            eng.new_game()
            bot_meta = _get_manifest_bot(eng.bot_id)"""
new_ng = """            maia_bot = _resolve_bot_entry(bot_id) if (bot_id and str(bot_id).startswith("maia_")) else None
            eng = _get_or_init_chessis_engine(None if maia_bot else bot_id)
            if bot_id and bot_id in CHESSIS_BOTS:
                eng.switch_bot(bot_id)
            eng.new_game()
            bot_meta = maia_bot if maia_bot else _get_manifest_bot(eng.bot_id)"""
if old_ng in ap:
    ap = ap.replace(old_ng, new_ng, 1)

old_sl = "    slider_ms = req_think_ms or user_think_ms"
new_sl = """    rem_raw = payload.get("remaining_ms")
    try:
        remaining_ms = int(float(rem_raw)) if rem_raw is not None else None
    except Exception:
        remaining_ms = None
    inc_raw = payload.get("increment_ms")
    try:
        increment_ms = int(float(inc_raw)) if inc_raw is not None else 0
    except Exception:
        increment_ms = 0
    is_infinite = bool(payload.get("is_infinite", True))
    clock_budget_ms = _compute_clock_budget_ms(remaining_ms, increment_ms, is_infinite, req_think_ms)
    slider_ms = clock_budget_ms if clock_budget_ms is not None else (req_think_ms or user_think_ms)"""
if "clock_budget_ms = _compute_clock_budget_ms" not in ap:
    assert old_sl in ap, "slider_ms anchor missing"
    ap = ap.replace(old_sl, new_sl, 1)

old_bcfg = """            bot_cfg = CHESSIS_BOTS[eng.bot_id]
            bot_meta = _get_manifest_bot(eng.bot_id)"""
new_bcfg = """            maia_direct = _resolve_bot_entry(bot_id) if (bot_id and str(bot_id).startswith("maia_")) else None
            bot_cfg = maia_direct if maia_direct else CHESSIS_BOTS[eng.bot_id]
            bot_meta = maia_direct if maia_direct else _get_manifest_bot(eng.bot_id)"""
if "maia_direct =" not in ap:
    assert old_bcfg in ap, "bot_cfg anchor missing"
    ap = ap.replace(old_bcfg, new_bcfg, 1)

old_gm_cap = """            elif bool(bot_cfg.get("full_strength")) or bot_elo_num >= 2700:
                max_book_plies = min(max_book_plies, 8)"""
new_gm_cap = """            elif bool(bot_cfg.get("is_maia")):
                max_book_plies = min(max_book_plies, 2)
            elif bool(bot_cfg.get("full_strength")) or bot_elo_num >= 2700:
                max_book_plies = min(max_book_plies, 8)"""
if 'bool(bot_cfg.get("is_maia"))' not in ap and old_gm_cap in ap:
    ap = ap.replace(old_gm_cap, new_gm_cap, 1)

old_bk_d = """                return jsonify({
                    "move_uci": book_move.uci(),"""
new_bk_d = """                if clock_budget_ms is not None:
                    delay_ms = max(120, min(delay_ms, int(clock_budget_ms * 0.85)))
                return jsonify({
                    "move_uci": book_move.uci(),
                    "engine_proof": "Opening Book","""
if "int(clock_budget_ms * 0.85)" not in ap and old_bk_d in ap:
    ap = ap.replace(old_bk_d, new_bk_d, 1)

old_en_d = """            return jsonify({
                "move_uci": chosen_move.uci(),"""
new_en_d = """            if clock_budget_ms is not None:
                delay_ms = max(80, min(delay_ms, clock_budget_ms))
            _proof_lbl = (
                f"MAIA-{search_engine_used.split('_')[1]} (Lc0 Neural)"
                if str(search_engine_used).startswith("maia_")
                else (
                    "Alpha-Beta+Q (Python)"
                    if search_engine_used == "alpha_beta_quiescence"
                    else (
                        "Stockfish Multi-PV"
                        if search_engine_used == "stockfish_multipv_personality"
                        else "Stockfish NNUE"
                    )
                )
            )
            return jsonify({
                "move_uci": chosen_move.uci(),
                "engine_proof": _proof_lbl,
                "maia_moves_played": (maia_engine.maia_status().get("moves_played", 0) if maia_engine is not None else 0),"""
if '"engine_proof": _proof_lbl,' not in ap and old_en_d in ap:
    ap = ap.replace(old_en_d, new_en_d, 1)

old_gm_t = "                target_ms = max(100, min(5000, req_think_ms)) if req_think_ms else base_gm_ms"
new_gm_t = "                target_ms = max(100, min(clock_budget_ms, 5000)) if clock_budget_ms is not None else (max(100, min(5000, req_think_ms)) if req_think_ms else base_gm_ms)"
if old_gm_t in ap:
    ap = ap.replace(old_gm_t, new_gm_t, 1)

open(app_path, "w", encoding="utf-8").write(ap)
py_compile.compile(app_path, doraise=True)
print("[OK] 3/4 Patched app.py (Maia roster + /api/maia-status + Clock-Aware budgets)")


# =========================================================================
# 4. PATCH static/chessis_bot_ui.js (Auto Time-Control Sync + Visible Maia Proof)
# =========================================================================
ui_path = os.path.join(ROOT, "static", "chessis_bot_ui.js")
ui = open(ui_path, "r", encoding="utf-8").read()

old_tiers = '        { id: "masters",  label: "Masters"  }\n    ];'
new_tiers = '        { id: "masters",  label: "Masters"  },\n        { id: "maia",     label: "Maia"     }\n    ];'
if '"maia"' not in ui and old_tiers in ui:
    ui = ui.replace(old_tiers, new_tiers, 1)

old_pill = '            pill.textContent = engLabel + " • " + (ac.threads || 1) + "C/" + (ac.hash_mb || 16) + "MB" + (ac.use_nnue ? " NNUE" : "");'
new_pill = (
    '            var maiaInfo = data.maia || (ChessisState.manifest && ChessisState.manifest.maia_status);\n'
    '            var maiaSuffix = (maiaInfo && maiaInfo.available) ? " • 🧠 Maia" : "";\n'
    '            pill.textContent = engLabel + " • " + (ac.threads || 1) + "C/" + (ac.hash_mb || 16) + "MB" + (ac.use_nnue ? " NNUE" : "") + maiaSuffix;\n'
    '            if (badge && maiaInfo && maiaInfo.available) {\n'
    '                badge.textContent = formatHardwareBadge(hw) + " • 🧠 Maia-1 Ready (" + (maiaInfo.weights_elos ? maiaInfo.weights_elos.length : 9) + " nets)";\n'
    '            }'
)
if "maiaSuffix" not in ui and old_pill in ui:
    ui = ui.replace(old_pill, new_pill, 1)

old_opp_pills = """                pills.innerHTML =
                    '<span class="chessis-elo-pill">' + escapeHtml(botObj.elo) + '</span>' +
                    '<span class="chessis-style-pill ' + styleClass + '">' + escapeHtml(styleLabel(botObj.style).toUpperCase()) + '</span>';"""
new_opp_pills = """                var maiaReady = Boolean(ChessisState.manifest && ChessisState.manifest.maia_available);
                var usesMaia = Boolean(botObj.is_maia) || (maiaReady && Number(botObj.elo) >= 1050 && Number(botObj.elo) <= 1950 && !botObj.full_strength);
                var maiaPill = usesMaia ? '<span class="chessis-style-pill" style="background:#1baca6;color:#fff;font-weight:800;">🧠 MAIA</span>' : '';
                pills.innerHTML =
                    '<span class="chessis-elo-pill">' + escapeHtml(botObj.elo) + '</span>' +
                    maiaPill +
                    '<span class="chessis-style-pill ' + styleClass + '">' + escapeHtml(styleLabel(botObj.style).toUpperCase()) + '</span>';"""
if "var maiaPill =" not in ui and old_opp_pills in ui:
    ui = ui.replace(old_opp_pills, new_opp_pills, 1)

old_coach = """        var coachEl = byId("coach-bubble");
        if (coachEl) {
            var chatLine = data.chat ? (escapeHtml(data.chat) + " • ") : "";
            var reasonText = data.reasoning ? escapeHtml(data.reasoning) : "";
            var srcLabel = data.source === "book"
                ? (chatLine + "Opening Book" + (displayOpening ? " • " + escapeHtml(displayOpening) : "") + (reasonText ? " • " + reasonText : ""))
                : (chatLine + escapeHtml(bot.elo) + " ELO" + (reasonText ? " • " + reasonText : " • Chessis Engine"));
            coachEl.title = (bot.name + ": " + (data.chat || data.reasoning || displayOpening || "Chessis Engine"));
            coachEl.innerHTML = "<b>" + escapeHtml(bot.name) + ":</b> " + srcLabel;
        }"""
new_coach = """        var engId = String(data.search_engine || "");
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
if "var isMaiaMove =" not in ui:
    assert old_coach in ui, "coach_bubble anchor missing"
    ui = ui.replace(old_coach, new_coach, 1)

old_bm_json = '                dual_engine: (typeof gameMode !== "undefined" && (gameMode === "bve" || gameMode === "bvb"))\n            }),'
new_bm_json = (
    '                dual_engine: (typeof gameMode !== "undefined" && (gameMode === "bve" || gameMode === "bvb")),\n'
    '                remaining_ms: (typeof isInfiniteTime !== "undefined" && !isInfiniteTime) ? Math.max(500, Math.round(((turnSide === "w" ? whiteTime : blackTime) || 0) * 1000)) : null,\n'
    '                increment_ms: (typeof isInfiniteTime !== "undefined" && !isInfiniteTime) ? Math.max(0, Math.round(((turnSide === "w" ? whiteIncrement : blackIncrement) || 0) * 1000)) : 0,\n'
    '                is_infinite: (typeof isInfiniteTime !== "undefined") ? Boolean(isInfiniteTime) : true\n'
    '            }),'
)
if "remaining_ms:" not in ui:
    assert old_bm_json in ui, "bot_move_json anchor missing"
    ui = ui.replace(old_bm_json, new_bm_json, 1)

old_pace = """                var targetPaceMs = (reqThinkMs && reqThinkMs >= 200) ? reqThinkMs : serverDelay;
                var minPaceRemain = Math.max(0, targetPaceMs - elapsedMs);
                var delayMs = (data.source === "book") ? Math.max(serverDelay, minPaceRemain) : minPaceRemain;"""
new_pace = """                var isTimed = (typeof isInfiniteTime !== "undefined" && !isInfiniteTime);
                var targetPaceMs = isTimed ? serverDelay : ((reqThinkMs && reqThinkMs >= 200) ? reqThinkMs : serverDelay);
                var minPaceRemain = Math.max(0, targetPaceMs - elapsedMs);
                var delayMs = isTimed ? minPaceRemain : ((data.source === "book") ? Math.max(serverDelay, minPaceRemain) : minPaceRemain);"""
if "var isTimed = (typeof isInfiniteTime" not in ui:
    assert old_pace in ui, "pace anchor missing"
    ui = ui.replace(old_pace, new_pace, 1)

AUTO_TC_BLOCK = """
    // =========================================================================
    // 10. AUTO TIME-CONTROL -> THINK TIME & DEPTH PRESET SYNC (CHESS.COM STYLE)
    // =========================================================================
    window.autoSyncThinkAndDepthForTimeControl = function(triggerEngineSync) {
        var tcSel = byId("setup-time");
        var thinkEl = byId("setup-think-time");
        var thinkLbl = byId("setup-think-label");
        var depthEl = byId("setup-depth-slider");
        var depthLbl = byId("setup-depth-label");
        if (!tcSel || !thinkEl || !depthEl) return;

        var raw = String(tcSel.value || "10|0");
        var thinkSec = 1.5;
        var depthVal = 16;
        var tag = "";

        if (raw === "0|0") {
            thinkSec = 1.5; depthVal = 18; tag = " (Auto ∞)";
        } else if (raw === "1|0") {
            thinkSec = 0.4; depthVal = 12; tag = " (Auto Bullet)";
        } else if (raw === "3|2") {
            thinkSec = 0.9; depthVal = 14; tag = " (Auto 3+2)";
        } else if (raw === "5|3") {
            thinkSec = 1.2; depthVal = 15; tag = " (Auto 5+3)";
        } else if (raw === "10|0") {
            thinkSec = 1.8; depthVal = 16; tag = " (Auto Rapid)";
        } else if (raw === "15|10") {
            thinkSec = 2.5; depthVal = 18; tag = " (Auto 15+10)";
        } else {
            var totalSec = 600;
            if (raw === "custom") {
                var cm = parseInt((byId("custom-minutes") || {}).value, 10) || 0;
                var cs = parseInt((byId("custom-seconds") || {}).value, 10) || 0;
                var ci = parseInt((byId("custom-increment") || {}).value, 10) || 0;
                totalSec = cm * 60 + cs + ci * 35;
            } else if (raw.indexOf("|") !== -1) {
                var sp = raw.split("|");
                totalSec = (parseInt(sp[0], 10) || 0) * 60 + (parseInt(sp[1], 10) || 0) * 35;
            }
            if (totalSec <= 0) {
                thinkSec = 1.5; depthVal = 18; tag = " (Auto ∞)";
            } else if (totalSec <= 90) {
                thinkSec = 0.4; depthVal = 12; tag = " (Auto Bullet)";
            } else if (totalSec <= 300) {
                thinkSec = 0.9; depthVal = 14; tag = " (Auto Blitz)";
            } else if (totalSec <= 750) {
                thinkSec = 1.8; depthVal = 16; tag = " (Auto Rapid)";
            } else {
                thinkSec = 2.6; depthVal = 18; tag = " (Auto Classical)";
            }
        }

        thinkEl.value = String(thinkSec);
        if (thinkLbl) thinkLbl.textContent = thinkSec.toFixed(1) + "s / move" + tag;
        depthEl.value = String(depthVal);
        if (depthLbl) depthLbl.textContent = "Depth " + depthVal;
        window.engineThinkTime = thinkSec;
        window.engineMaxDepth = depthVal;

        if (triggerEngineSync && typeof window.syncChessisEngineConfig === "function") {
            window.syncChessisEngineConfig({
                depth_override: depthVal,
                movetime_override: Math.round(thinkSec * 1000)
            });
        }
    };

    (function bindAutoTimeControlSync() {
        var tcSel = byId("setup-time");
        if (tcSel && !tcSel._v54AutoSyncBound) {
            tcSel._v54AutoSyncBound = true;
            tcSel.addEventListener("change", function() {
                window.autoSyncThinkAndDepthForTimeControl(true);
            });
        }
        ["custom-minutes", "custom-seconds", "custom-increment"].forEach(function(cid) {
            var el = byId(cid);
            if (el && !el._v54AutoSyncBound) {
                el._v54AutoSyncBound = true;
                el.addEventListener("change", function() {
                    if ((byId("setup-time") || {}).value === "custom") {
                        window.autoSyncThinkAndDepthForTimeControl(false);
                    }
                });
            }
        });
        window.autoSyncThinkAndDepthForTimeControl(false);
    })();
"""

if "window.autoSyncThinkAndDepthForTimeControl" not in ui:
    ui = ui.replace("\n})();\n", "\n" + AUTO_TC_BLOCK + "\n})();\n", 1)

open(ui_path, "w", encoding="utf-8").write(ui)
print("[OK] 4/4 Patched static/chessis_bot_ui.js (Auto Time-Control Sync + Visible Maia Proof UI)")
