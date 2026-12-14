import os, py_compile

ROOT = os.path.dirname(os.path.abspath(__file__))

# =========================================================================
# 1. PATCH app.py: Cap Kasimir display ELO at 3000 (full_strength preserved)
# =========================================================================
app_path = os.path.join(ROOT, "app.py")
ap = open(app_path, "r", encoding="utf-8").read()

old_load = """    if os.path.isfile(CHESSIS_MANIFEST_PATH):
        with open(CHESSIS_MANIFEST_PATH, "r", encoding="utf-8") as mf:
            _chessis_manifest_cache = json.load(mf)
            return _chessis_manifest_cache"""

new_load = """    if os.path.isfile(CHESSIS_MANIFEST_PATH):
        with open(CHESSIS_MANIFEST_PATH, "r", encoding="utf-8") as mf:
            data = json.load(mf)
        for _b in data.get("bots", []):
            try:
                if int(_b.get("elo", 0) or 0) > 3000:
                    _b["elo"] = 3000
            except Exception:
                pass
        _chessis_manifest_cache = data
        return _chessis_manifest_cache"""

if 'if int(_b.get("elo", 0) or 0) > 3000:' not in ap:
    assert old_load in ap, "_load_chessis_manifest anchor missing in app.py"
    ap = ap.replace(old_load, new_load, 1)

open(app_path, "w", encoding="utf-8").write(ap)
py_compile.compile(app_path, doraise=True)
print("[OK] 1/4 Patched app.py (Kasimir ELO set to 3000; full_strength Stockfish NNUE kept)")

# =========================================================================
# 2. TUNE custom_personality_engine.py: Natural 2800 vs 3000 separation
# =========================================================================
cpe_path = os.path.join(ROOT, "custom_personality_engine.py")
cpe = open(cpe_path, "r", encoding="utf-8").read()

s_tbl = cpe.find("    table = [")
e_tbl = cpe.find("    ]", s_tbl)
assert s_tbl != -1 and e_tbl != -1, "table anchor missing in custom_personality_engine.py"

NEW_TABLE = """    table = [
        (1600,  7, 6, 36, 0.34, 38, 110, 0.13, 105, 200, 20.0),
        (1750,  8, 6, 30, 0.30, 34,  96, 0.10,  90, 175, 17.0),
        (1900,  9, 6, 25, 0.27, 30,  86, 0.08,  80, 150, 14.0),
        (2000,  9, 6, 22, 0.25, 28,  80, 0.07,  75, 140, 12.5),
        (2150, 10, 6, 18, 0.22, 24,  68, 0.05,  62, 118, 10.5),
        (2200, 11, 6, 16, 0.20, 22,  62, 0.04,  58, 110,  9.5),
        (2400, 12, 5, 13, 0.16, 20,  56, 0.028, 52,  92,  7.0),
        (2600, 13, 4, 10, 0.12, 18,  48, 0.018, 46,  80,  5.0),
        (2800, 14, 4,  7, 0.085, 16, 42, 0.010, 40,  68,  3.5),
    ]"""

cpe = cpe[:s_tbl] + NEW_TABLE + cpe[e_tbl + len("    ]"):]
open(cpe_path, "w", encoding="utf-8").write(cpe)
py_compile.compile(cpe_path, doraise=True)
print("[OK] 2/4 Tuned custom_personality_engine.py (Irina 2800 stays strong yet slightly below Kasimir 3000)")

# =========================================================================
# 3. PATCH static/chessis_bot_ui.js: 3000 display + fix fake Time Out abort error
# =========================================================================
ui_path = os.path.join(ROOT, "static", "chessis_bot_ui.js")
ui = open(ui_path, "r", encoding="utf-8").read()

ui = ui.replace('? String(bb.elo) : "3300";', '? String(bb.elo) : "3000";')
ui = ui.replace('? String(bveBot.elo) : "3300";', '? String(bveBot.elo) : "3000";')

old_err = """            error: function(xhr) {
                activeAiXhr = null;
                setBotThinkingUI(false);
                var msg = (xhr && xhr.responseJSON && xhr.responseJSON.error) ? xhr.responseJSON.error : "Could not reach Chessis bot engine.";
                if (statusEl) statusEl.textContent = msg;
            }"""

new_err = """            error: function(xhr, textStatus) {
                activeAiXhr = null;
                setBotThinkingUI(false);
                if (textStatus === "abort" || (xhr && xhr.statusText === "abort") || (typeof isMatchOver === "function" && isMatchOver()) || isAnalysisBranchMode) {
                    return;
                }
                var msg = (xhr && xhr.responseJSON && xhr.responseJSON.error) ? xhr.responseJSON.error : "Could not reach Chessis bot engine.";
                if (statusEl) statusEl.textContent = msg;
            }"""

if 'textStatus === "abort"' not in ui:
    assert old_err in ui, "error callback anchor missing in chessis_bot_ui.js"
    ui = ui.replace(old_err, new_err, 1)

open(ui_path, "w", encoding="utf-8").write(ui)
print("[OK] 3/4 Patched static/chessis_bot_ui.js (Kasimir 3000 + clean Time Out status)")

# =========================================================================
# 4. PATCH static/mod_analysis.js: Align max fallback engine ELO to 3000
# =========================================================================
ma_path = os.path.join(ROOT, "static", "mod_analysis.js")
ma = open(ma_path, "r", encoding="utf-8").read()
ma = ma.replace("wBase = 3300; bBase = 3300;", "wBase = 3000; bBase = 3000;")
open(ma_path, "w", encoding="utf-8").write(ma)
print("[OK] 4/4 Patched static/mod_analysis.js (aligned max base ELO to 3000)")
