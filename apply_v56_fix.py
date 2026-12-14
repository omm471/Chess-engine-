import os, py_compile

ROOT = os.path.dirname(os.path.abspath(__file__))

# =========================================================================
# 1. PATCH app.py: Maia ONLY for 1050-1550 ELO; 1600-2200 -> Calibrated SF Multi-PV
# =========================================================================
app_path = os.path.join(ROOT, "app.py")
ap = open(app_path, "r", encoding="utf-8").read()

ap = ap.replace("and 1050 <= bot_elo_num <= 1950", "and 1050 <= bot_elo_num <= 1550", 1)

old_2b = """                mpv_n = 5 if bot_elo_num <= 1650 else (4 if bot_elo_num <= 1950 else 3)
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
                )"""

new_2b = """                if bot_elo_num <= 1650:
                    mpv_n, eff_d, sk_lvl = 5, min(12, max(9, req_depth or 11)), 15
                elif bot_elo_num <= 1800:
                    mpv_n, eff_d, sk_lvl = 4, min(13, max(11, req_depth or 12)), 18
                elif bot_elo_num <= 1950:
                    mpv_n, eff_d, sk_lvl = 3, min(15, max(13, req_depth or 14)), 20
                else:
                    mpv_n, eff_d, sk_lvl = 2, min(16, max(14, req_depth or 15)), 20
                eff_t = max(350, min(2000, slider_ms or 800))
                sf_cands = _query_chessis_sf_multipv(
                    eng,
                    fen=fen,
                    multipv=mpv_n,
                    depth=eff_d,
                    movetime_ms=eff_t,
                    full_strength=(bot_elo_num >= 1850),
                    skill_level=sk_lvl,
                    limit_strength=False,
                )"""

if old_2b in ap:
    ap = ap.replace(old_2b, new_2b, 1)

open(app_path, "w", encoding="utf-8").write(ap)
py_compile.compile(app_path, doraise=True)
print("[OK] 1/3 Patched app.py (Maia 1050-1550; 1600-2200 calibrated Stockfish Multi-PV)")

# =========================================================================
# 2. PATCH custom_personality_engine.py: True 1750 vs 1900 Separation & Anti-Blunder Cap
# =========================================================================
cpe_path = os.path.join(ROOT, "custom_personality_engine.py")
cpe = open(cpe_path, "r", encoding="utf-8").read()

old_curve = """    t_norm = max(0.0, min(1.0, (elo - 1400) / 800.0))
    sigma = 70.0 - t_norm * 40.0
    max_loss = int(round(135 - t_norm * 75))"""

old_curve_alt = """    t_norm = max(0.0, min(1.0, (elo - 1400) / 800.0))
    sigma = 70.0 - t_norm * 40.0  # 70cp @ 1400 -> 30cp @ 2200
    max_loss = int(round(135 - t_norm * 75))"""

new_curve = """    # Calibrated Chess.com / Chessis strength bands (stops 1900 from hanging pieces)
    if elo <= 1550:
        sigma, max_loss = 58.0, 110
    elif elo <= 1700:
        sigma, max_loss = 40.0, 75
    elif elo <= 1800:
        sigma, max_loss = 30.0, 58
    elif elo <= 1950:
        sigma, max_loss = 15.0, 30
    elif elo <= 2100:
        sigma, max_loss = 10.0, 22
    else:
        sigma, max_loss = 6.0, 15"""

if old_curve in cpe:
    cpe = cpe.replace(old_curve, new_curve, 1)
elif old_curve_alt in cpe:
    cpe = cpe.replace(old_curve_alt, new_curve, 1)

old_bonus = "        bonus = max(-45.0, min(45.0, pers_delta * 0.25))"
new_bonus = "        max_b = 18.0 if elo >= 1850 else (30.0 if elo >= 1650 else 45.0)\n        bonus = max(-max_b, min(max_b, pers_delta * (0.14 if elo >= 1850 else 0.25)))"
if old_bonus in cpe:
    cpe = cpe.replace(old_bonus, new_bonus, 1)

open(cpe_path, "w", encoding="utf-8").write(cpe)
py_compile.compile(cpe_path, doraise=True)
print("[OK] 2/3 Patched custom_personality_engine.py (True 1750 vs 1900 strength gap)")

# =========================================================================
# 3. PATCH static/chessis_bot_ui.js: Original game-end.webm + 2.8x Web Audio Boost
# =========================================================================
ui_path = os.path.join(ROOT, "static", "chessis_bot_ui.js")
ui = open(ui_path, "r", encoding="utf-8").read()

ui = ui.replace('        checkmate: "/sound/gameover.mp3",', '        checkmate: "/sound/game-end.webm",', 1)
ui = ui.replace('        gameover: "/sound/gameover.mp3",', '        gameover: "/sound/game-end.webm",', 1)

old_play = """    window.playSnd = function(type) {
        if (typeof soundEnabled !== "undefined" && !soundEnabled) return;
        var url = getSoundUrlForEvent(type || "move");
        if (!url) return;
        try {
            if (!ChessisState.audioCache[url]) {
                var a = new Audio(url);
                a.preload = "auto";
                ChessisState.audioCache[url] = a;
            }
            var snd = ChessisState.audioCache[url];
            snd.currentTime = 0;
            var p = snd.play();
            if (p && typeof p.catch === "function") p.catch(function() {});
        } catch (e) {}
    };"""

new_play = """    var _jcAudioCtx = null;
    var _jcGainNode = null;
    var _jcBufferCache = {};
    var _jcFetching = {};

    function _getBoostAudioGraph() {
        var AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return null;
        if (!_jcAudioCtx) {
            _jcAudioCtx = new AC();
            var gain = _jcAudioCtx.createGain();
            gain.gain.value = 2.8;
            var comp = _jcAudioCtx.createDynamicsCompressor();
            comp.threshold.value = -6;
            comp.knee.value = 12;
            comp.ratio.value = 8;
            comp.attack.value = 0.002;
            comp.release.value = 0.08;
            gain.connect(comp);
            comp.connect(_jcAudioCtx.destination);
            _jcGainNode = gain;
        }
        if (_jcAudioCtx.state === "suspended") {
            _jcAudioCtx.resume().catch(function() {});
        }
        return _jcAudioCtx;
    }

    function _playHtmlFallback(url) {
        try {
            if (!ChessisState.audioCache[url]) {
                var a = new Audio(url);
                a.preload = "auto";
                a.volume = 1.0;
                ChessisState.audioCache[url] = a;
            }
            var snd = ChessisState.audioCache[url];
            snd.volume = 1.0;
            snd.currentTime = 0;
            var p = snd.play();
            if (p && typeof p.catch === "function") p.catch(function() {});
        } catch (e) {}
    }

    window.playSnd = function(type) {
        if (typeof soundEnabled !== "undefined" && !soundEnabled) return;
        var url = getSoundUrlForEvent(type || "move");
        if (!url) return;
        try {
            var ctx = _getBoostAudioGraph();
            if (ctx && _jcGainNode && typeof fetch === "function") {
                if (_jcBufferCache[url]) {
                    var src = ctx.createBufferSource();
                    src.buffer = _jcBufferCache[url];
                    src.connect(_jcGainNode);
                    src.start(0);
                    return;
                }
                if (!_jcFetching[url]) {
                    _jcFetching[url] = true;
                    fetch(url)
                        .then(function(r) { return r.arrayBuffer(); })
                        .then(function(ab) { return ctx.decodeAudioData(ab); })
                        .then(function(buf) {
                            _jcBufferCache[url] = buf;
                            delete _jcFetching[url];
                            var src2 = ctx.createBufferSource();
                            src2.buffer = buf;
                            src2.connect(_jcGainNode);
                            src2.start(0);
                        })
                        .catch(function() {
                            delete _jcFetching[url];
                            _playHtmlFallback(url);
                        });
                    return;
                }
            }
        } catch (e) {}
        _playHtmlFallback(url);
    };"""

if "_getBoostAudioGraph" not in ui:
    assert old_play in ui, "playSnd anchor missing"
    ui = ui.replace(old_play, new_play, 1)

open(ui_path, "w", encoding="utf-8").write(ui)
print("[OK] 3/3 Patched static/chessis_bot_ui.js (2.8x Loud Audio Boost + game-end.webm checkmate)")
