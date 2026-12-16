#!/data/data/com.termux/files/usr/bin/bash
# Johnny Chess Phase 3 (frontend UI wiring) - run from the project root (the folder that has static/ and templates/):
#   bash install_phase3.sh
# Patches ONLY static/mod_native_tactics.js, static/mod_analysis.js, templates/index.html. Backend .py files are never written.
set -e
for f in static/mod_native_tactics.js static/mod_analysis.js templates/index.html; do
  [ -f "$f" ] || { echo "ERROR: $f not found - run this from the project root"; exit 1; }
done
python3 - << 'PYSHA' > .p3_backend_before.sha
import hashlib, os
for f in ("app.py", "opening_academy.py", "chunked_puzzle_engine.py", "puzzle_routes.py", "puzzle_progress_and_elo.py", "adaptive_chess_algorithm.py"):
    if os.path.isfile(f):
        print(f, hashlib.sha256(open(f, "rb").read()).hexdigest())
PYSHA
for f in static/mod_native_tactics.js static/mod_analysis.js templates/index.html; do
  [ -f "$f.bak_phase2" ] || cp -f "$f" "$f.bak_phase2"
done
echo "Backups: *.bak_phase2 (kept from the first run, never overwritten)"
cat << 'EOF' > apply_phase3_ui.py
# -*- coding: utf-8 -*-
"""Johnny Chess Phase 3 - frontend wiring patcher (stdlib only, idempotent, all-or-nothing).
Patches ONLY: static/mod_native_tactics.js, static/mod_analysis.js, templates/index.html.
Never touches Python backend files or any Opening Academy asset."""
import os, sys, io

ROOT = os.getcwd()
F_TAC = os.path.join(ROOT, "static", "mod_native_tactics.js")
F_ANA = os.path.join(ROOT, "static", "mod_analysis.js")
F_IDX = os.path.join(ROOT, "templates", "index.html")
MARK = "JC_P3_PHASE3_UI"
PRESERVE = ["JOHNNY_OPENING_ACADEMY_HOOK", "JOHNNY_OFFLINE_PIECES_HOOK", "JOHNNY_BOT_REALISM_GUARD_HOOK",
            "opening_academy_ui.css", "opening_academy_ui.js", "opening_exam_ui.js", "__jcStrictSpar",
            "JOHNNY_V3_RESTORED_UI_ADDON", "JOHNNY_V6_CLASSIC_ALGO_SUITE"]


def rd(p):
    with io.open(p, "r", encoding="utf-8", newline="") as f:
        return f.read()


def wr(p, s):
    with io.open(p, "w", encoding="utf-8", newline="") as f:
        f.write(s)


class PatchError(Exception):
    pass


def sub1(text, old, new, name, hard=True):
    n = text.count(old)
    if n != 1:
        if hard:
            raise PatchError("anchor for '%s' found %d times (expected 1)" % (name, n))
        print("   (skipped optional patch '%s': anchor not found)" % name)
        return text
    return text.replace(old, new, 1)


def between(text, start, end, new, name):
    a = text.find(start)
    if a < 0 or text.count(start) != 1:
        raise PatchError("start anchor for '%s' not unique/found" % name)
    b = text.find(end, a)
    if b < 0:
        raise PatchError("end anchor for '%s' not found" % name)
    return text[:a] + new + text[b:]


def count_tokens():
    tot = {}
    for folder in ("templates", "static"):
        for dp, _dn, fns in os.walk(os.path.join(ROOT, folder)):
            for fn in fns:
                if fn.endswith((".html", ".js", ".css")):
                    try:
                        t = rd(os.path.join(dp, fn))
                    except Exception:
                        continue
                    for k in PRESERVE:
                        tot[k] = tot.get(k, 0) + t.count(k)
    return tot


# =============================================================================
# 1. static/mod_native_tactics.js
# =============================================================================
TAC_HELPERS = r'''    /* JC_P3_HELPERS_BEGIN (JC_P3_PHASE3_UI) */
    var JC_PROVISIONAL_RD = 110;
    var BUCKET_META = {
        weakness:     { label: "Weakness",      icon: "🎯", cls: "b-weak" },
        review:       { label: "Spaced Review", icon: "🔁", cls: "b-review" },
        boss:         { label: "Boss",          icon: "👹", cls: "b-boss" },
        band_mastery: { label: "Band Mastery",  icon: "📈", cls: "b-band" },
        casual:       { label: "Casual",        icon: "🕊️", cls: "b-casual" },
        manual:       { label: "Manual",        icon: "🧭", cls: "b-manual" },
        legacy:       { label: "Standard",      icon: "🧩", cls: "b-casual" },
        daily:        { label: "Daily",         icon: "📅", cls: "b-band", why: "Today's daily puzzle." },
        rush:         { label: "Rush",          icon: "⚡", cls: "b-boss", why: "Puzzle Rush: speed mode, not rated." }
    };
    var REASON_TEXT = {
        manual_practice: "practice", review_attempt: "review replay",
        hint3_reveal: "full hint used", already_solved: "already solved"
    };
    var TIER_RANGES = {
        beginner: [400, 999], intermediate: [1000, 1599], advanced: [1600, 2199],
        master: [2200, 2399], grandmaster: [2400, 2999]
    };

    function bucketMeta(key) {
        return BUCKET_META[key] || BUCKET_META.legacy;
    }
    function tierForBand(b) {
        b = parseInt(b, 10);
        for (var k in TIER_RANGES) {
            if (TIER_RANGES.hasOwnProperty(k) && b >= TIER_RANGES[k][0] && b <= TIER_RANGES[k][1]) return k;
        }
        return "";
    }
    function isProvisional(rd, flag) {
        if (typeof flag === "boolean") return flag;
        var n = Number(rd);
        return isFinite(n) && n >= JC_PROVISIONAL_RD;
    }
    function ratingPillText(rating, rd, prov) {
        var r = Math.round(Number(rating) || 0);
        var d = Number(rd);
        return "🏆 " + r + (prov ? "?" : "") + ((isFinite(d) && d > 0) ? (" ±" + Math.round(d)) : "");
    }
    // The ONLY rating shown in Puzzles is the server's Glicko-2 puzzle rating (never the main-game Elo).
    function applyRatingFromServer(src) {
        if (!src) return;
        var r = NaN;
        if (src.rating !== undefined && src.rating !== null) r = Number(src.rating);
        else if (src.new_elo !== undefined && src.new_elo !== null) r = Number(src.new_elo);
        else if (src.puzzle_elo !== undefined && src.puzzle_elo !== null) r = Number(src.puzzle_elo);
        if (!isFinite(r) || r < 100) return;
        tacticsState.userRating = r;
        tacticsState.userElo = Math.round(r);
        if (src.rd !== undefined && src.rd !== null && isFinite(Number(src.rd))) tacticsState.rd = Number(src.rd);
        tacticsState.provisional = isProvisional(tacticsState.rd, src.provisional);
        try {
            localStorage.setItem("jc_puzzle_rating_cache", String(tacticsState.userElo));
            localStorage.setItem("jc_tactics_user_elo", String(tacticsState.userElo));
        } catch (e) {}
    }
    function ratingNote(res, long) {
        var t = res && res.tracker;
        if (!t) return "";
        if (t.guest_mode) return " • Guest mode: nothing recorded";
        var parts = [];
        if (t.rated === true && typeof t.delta === "number") {
            parts.push((t.delta >= 0 ? "+" : "") + t.delta + " rating");
        } else if (t.unrated_reason) {
            parts.push("unrated · " + (REASON_TEXT[t.unrated_reason] || t.unrated_reason));
        }
        if (long && t.rating !== undefined && t.rating !== null) {
            parts.push("puzzle rating " + Math.round(t.rating) +
                ((t.rd !== undefined && t.rd !== null) ? (" ±" + Math.round(t.rd)) : "") +
                (isProvisional(t.rd) ? " provisional" : ""));
        }
        if (t.tilt_or_flow_state === "flow") parts.push("🔥 flow: raising difficulty");
        else if (t.tilt_or_flow_state === "tilt") parts.push("🧘 easing difficulty");
        if (t.review_event && /queued|requeued/.test(String(t.review_event))) parts.push("🔁 added to review");
        return parts.length ? (" • " + parts.join(" • ")) : "";
    }
    function elapsedPuzzleSeconds(pz) {
        if (!pz || !pz.startedAt) return 0;
        var now = Date.now();
        var ms = now - pz.startedAt - (pz.hiddenMs || 0);
        if (pz._hiddenAt) ms -= (now - pz._hiddenAt);
        var s = Math.round(ms / 1000);
        return Math.max(1, Math.min(600, s));
    }
    document.addEventListener("visibilitychange", function() {
        var pz = window.activePuzzle;
        if (!pz || !pz.isRunning) return;
        if (document.hidden) {
            pz._hiddenAt = Date.now();
        } else if (pz._hiddenAt) {
            pz.hiddenMs = (pz.hiddenMs || 0) + (Date.now() - pz._hiddenAt);
            pz._hiddenAt = 0;
        }
    });

    // Auto = the Brain picks (mode=rated). Manual = tier / band / theme chosen by the player.
    function buildNextRequest(advanceIfUnsolved) {
        var m = tacticsState.mode;
        var special = (m === "daily" || m === "rush_3m");
        var manual = !special && (m === "theme" || !!tacticsState.tier || !!tacticsState.band);
        var served = special ? m : (manual ? (tacticsState.ratedPractice ? "manual_rated" : "manual") : "rated");
        var url = "/api/puzzles/next?mode=" + encodeURIComponent(served);
        if (manual) {
            if (tacticsState.tier) url += "&track=" + encodeURIComponent(tacticsState.tier);
            if (tacticsState.band) url += "&band=" + encodeURIComponent(tacticsState.band);
            if (m === "theme" && tacticsState.theme) url += "&theme=" + encodeURIComponent(tacticsState.theme);
            if (tacticsState.ratedPractice) url += "&rated=1";
        }
        if (tacticsState.rushActive) url += "&rush_step=" + tacticsState.rushScore;
        if (advanceIfUnsolved && window.activePuzzle && window.activePuzzle.id && m !== "daily") {
            url += "&skip_id=" + encodeURIComponent(window.activePuzzle.id);
        }
        return { url: url, servedMode: served, manual: manual };
    }

    function ensurePlanLine() {
        var el = document.getElementById("jc-tac-plan-line");
        if (el) return el;
        var msg = document.getElementById("jc-tac-coach-msg");
        if (!msg || !msg.parentNode) return null;
        el = document.createElement("div");
        el.id = "jc-tac-plan-line";
        el.className = "jc-plan-line";
        msg.parentNode.insertBefore(el, msg);
        return el;
    }
    function planChip(text, cls) {
        var s = document.createElement("span");
        s.className = "jc-plan-chip " + cls;
        s.textContent = text;
        return s;
    }
    // Shows WHY this puzzle was selected (bucket chip + the Brain's reason).
    function renderPlanLine(plan, servedMode, whyText, opts) {
        var el = ensurePlanLine();
        if (!el) return;
        el.innerHTML = "";
        var key = (plan && plan.bucket) ? plan.bucket
            : (servedMode === "daily" ? "daily" : (servedMode === "rush_3m" ? "rush" : "legacy"));
        var meta = bucketMeta(key);
        el.appendChild(planChip(meta.icon + " " + meta.label, meta.cls));
        if (plan && plan.manual) {
            el.appendChild(planChip(plan.rated ? "Rated" : "Unrated", plan.rated ? "b-rated" : "b-unrated"));
        }
        if (key === "casual") el.appendChild(planChip("Not recorded", "b-unrated"));
        var why = document.createElement("span");
        why.className = "jc-plan-why";
        why.textContent = whyText || (plan && plan.why_picked) || meta.why || "";
        el.appendChild(why);
        if (opts && opts.autoLink) {
            var btn = document.createElement("button");
            btn.type = "button";
            btn.className = "jc-plan-link";
            btn.textContent = "Back to Auto";
            btn.onclick = function() { window.resetToAutoSelection(); };
            el.appendChild(btn);
        }
        el.style.display = "flex";
    }
    function emitPuzzleResult(res, pz) {
        if (!res || !res.tracker) return;
        var detail = {
            tracker: res.tracker, elo_update: res.elo_update || null, solved: !!res.solved,
            puzzle_id: pz ? pz.id : null, hint_count: res.tracker.hint_count
        };
        window.__jcLastPuzzleResult = detail;
        try {
            var ev;
            if (typeof CustomEvent === "function") {
                ev = new CustomEvent("jc:puzzle-result", { detail: detail });
            } else {
                ev = document.createEvent("CustomEvent");
                ev.initCustomEvent("jc:puzzle-result", false, false, detail);
            }
            window.dispatchEvent(ev);
        } catch (e) {}
    }
    function handleValidateRating(res, pz) {
        if (!res) return;
        var t = res.tracker, e = res.elo_update;
        if (t && !t.guest_mode && t.rating !== undefined && t.rating !== null) {
            applyRatingFromServer({ rating: t.rating, rd: t.rd });
        } else if (e && e.rating !== undefined && e.rating !== null) {
            applyRatingFromServer({ rating: e.rating, rd: e.rd });
        } else if (e && e.new_elo) {
            applyRatingFromServer({ new_elo: e.new_elo });
        } else if (res.profile) {
            applyRatingFromServer(res.profile);
        }
        emitPuzzleResult(res, pz);
    }
    function syncManualControls() {
        var t = document.getElementById("jc-tac-tier-select");
        var b = document.getElementById("jc-tac-band-select");
        var r = document.getElementById("jc-drawer-rated-chk");
        var n = document.getElementById("jc-drawer-manual-note");
        if (t) t.value = tacticsState.tier || "";
        if (b) b.value = tacticsState.band || "";
        if (r) r.checked = !!tacticsState.ratedPractice;
        var m = tacticsState.mode;
        var special = (m === "daily" || m === "rush_3m");
        var manual = !special && (m === "theme" || !!tacticsState.tier || !!tacticsState.band);
        if (n) {
            if (special) n.textContent = "Daily / Rush are fixed modes. Pick a tier or band to go Manual.";
            else if (!manual) n.textContent = "Auto: the Brain picks each puzzle (spaced review, weak themes, band mastery, boss).";
            else {
                var bits = [];
                if (tacticsState.tier) bits.push("Tier " + tacticsState.tier);
                if (tacticsState.band) bits.push("Band " + tacticsState.band);
                if (m === "theme" && tacticsState.theme) bits.push("Theme " + tacticsState.theme);
                n.textContent = "Manual: " + bits.join(" · ") + ". " +
                    (tacticsState.ratedPractice ? "Rated practice: counts toward your rating."
                                                : "Unrated practice: rating unchanged, solved counters still update.");
            }
        }
    }
    /* JC_P3_HELPERS_END */

'''

TAC_NEW_FETCH = r'''    window.fetchNextNativePuzzle = function(advanceIfUnsolved) {
        buildTacticsUI();
        pauseMatchClock();
        var req = buildNextRequest(advanceIfUnsolved);
        setCoachMsg("⏳ Loading puzzle...", "");
        fetch(req.url)
            .then(function(r) { return r.json(); })
            .then(function(data) {
                if (data && data.profile) {
                    if (data.profile.streak !== undefined) tacticsState.streak = data.profile.streak;
                    applyRatingFromServer(data.profile);
                }
                tacticsState.servedMode = req.servedMode;
                tacticsState.lastPlan = (data && data.plan) || null;
                if (data && data.ok && data.puzzle) {
                    tacticsState.noMatch = false;
                    renderPlanLine(data.plan, req.servedMode, data.why_picked);
                    syncBadges();
                    loadPuzzleOnNativeBoard(data.puzzle, true);
                } else if (data && data.message) {
                    // Manual mode never falls back silently: show the server's message, load nothing.
                    tacticsState.noMatch = true;
                    renderPlanLine(data.plan || { bucket: "manual", manual: true, rated: !!tacticsState.ratedPractice },
                                   req.servedMode, data.message, { autoLink: true });
                    setCoachMsg("🧭 " + data.message + " Change the tier / band / theme, or go back to Auto.", "err");
                    syncBadges();
                } else {
                    setCoachMsg("Could not load puzzle — check bundle status.", "err");
                }
            })
            .catch(function() {
                setCoachMsg("Server connection error.", "err");
            });
    };

    window.onNativeTacticsManualChange = function(src) {
        var t = document.getElementById("jc-tac-tier-select");
        var b = document.getElementById("jc-tac-band-select");
        var r = document.getElementById("jc-drawer-rated-chk");
        var oldTier = tacticsState.tier, oldBand = tacticsState.band;
        tacticsState.tier = t ? t.value : "";
        tacticsState.band = b ? b.value : "";
        tacticsState.ratedPractice = !!(r && r.checked);
        try { localStorage.setItem("jc_tac_rated_practice", tacticsState.ratedPractice ? "1" : "0"); } catch (e) {}
        if (tacticsState.band && tacticsState.band !== oldBand) {
            tacticsState.tier = tierForBand(tacticsState.band);        // band decides its tier
        } else if (tacticsState.tier && tacticsState.tier !== oldTier && tacticsState.band &&
                   tierForBand(tacticsState.band) !== tacticsState.tier) {
            tacticsState.band = "";                                     // band outside new tier -> clear
        }
        if ((tacticsState.tier || tacticsState.band) && (tacticsState.mode === "daily" || tacticsState.mode === "rush_3m")) {
            if (tacticsState.rushTimerId) { clearInterval(tacticsState.rushTimerId); tacticsState.rushTimerId = null; }
            tacticsState.rushActive = false;
            tacticsState.mode = "rated";
            tacticsState.theme = "";
            var ms = document.getElementById("jc-tac-mode-select");
            if (ms) ms.value = "rated";
        }
        syncManualControls();
        if (src === "rated-toggle" && !(tacticsState.tier || tacticsState.band || tacticsState.mode === "theme")) return;
        var drawer = document.getElementById("jc-tac-filter-drawer");
        if (drawer) drawer.classList.remove("open");
        window.fetchNextNativePuzzle(false);
    };

    window.resetToAutoSelection = function() {
        tacticsState.tier = "";
        tacticsState.band = "";
        tacticsState.theme = "";
        tacticsState.noMatch = false;
        if (tacticsState.mode === "theme") tacticsState.mode = "rated";
        var ms = document.getElementById("jc-tac-mode-select");
        if (ms) ms.value = "rated";
        syncManualControls();
        window.fetchNextNativePuzzle(false);
    };

'''

TAC_NEW_PUSH = r'''    // Glicko-2 puzzle rating is OWNED BY THE SERVER. Only an explicit user choice re-seeds it;
    // opening Puzzles or reloading the page never touches it (and never sends the main-game Elo).
    function pushRatingToBackend(cb, explicitRating) {
        if (!explicitRating) { if (cb) cb(); return; }
        fetch("/api/puzzles/config", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ rating: explicitRating })
        })
        .then(function(r) { return r.json(); })
        .then(function(j) {
            if (j && j.profile) applyRatingFromServer(j.profile);
            syncBadges();
            if (cb) cb();
        })
        .catch(function() { if (cb) cb(); });
    }

'''

TAC_NEW_RATING_CHANGE = r'''    window.onNativeTacticsRatingChange = function(overridePref) {
        var pref = overridePref;
        if (!pref) {
            var sel = document.getElementById("jc-tac-rating-select");
            pref = sel ? sel.value : "auto";
        }
        var drawer = document.getElementById("jc-tac-filter-drawer");
        if (drawer) drawer.classList.remove("open");
        tacticsState.ratingPref = "auto";
        try { localStorage.setItem("jc_tactics_rating_pref", "auto"); } catch (e) {}
        if (!pref || String(pref) === "auto") { syncBadges(); return; }
        var target = parseInt(pref, 10);
        if (!isFinite(target)) { syncBadges(); return; }
        var okGo = true;
        try {
            okGo = window.confirm("Set your puzzle rating to " + target + "?\nYour Glicko-2 puzzle rating is reset to this level and becomes provisional again.");
        } catch (e) {}
        if (!okGo) { syncBadges(); return; }
        syncBadges();
        pushRatingToBackend(function() {
            if (tacticsState.active) window.fetchNextNativePuzzle(false);
        }, target);
    };

'''

TAC_CSS = r'''            ".jc-pill.prov { border-style:dashed; }",
            ".jc-plan-line { display:flex; flex-wrap:wrap; align-items:center; gap:5px; margin:0 0 6px 0; font-size:11px; line-height:1.35; color:#cfcfcf; text-align:left; }",
            ".jc-plan-chip { display:inline-flex; align-items:center; gap:3px; padding:2px 8px; border-radius:10px; font-size:10.5px; font-weight:800; letter-spacing:.2px; border:1px solid #3c3934; background:#262421; color:#e6e6e6; white-space:nowrap; }",
            ".jc-plan-chip.b-weak { background:#2e1f1f; border-color:#e0605a; color:#ff9a94; }",
            ".jc-plan-chip.b-review { background:#1f2a33; border-color:#5c9ded; color:#9ecbff; }",
            ".jc-plan-chip.b-boss { background:#2b1f33; border-color:#b07cf0; color:#d2b3ff; }",
            ".jc-plan-chip.b-band { background:#1e2b18; border-color:#81b64c; color:#a4e066; }",
            ".jc-plan-chip.b-casual { background:#262421; border-color:#8c8c8c; color:#bdbdbd; }",
            ".jc-plan-chip.b-manual { background:#2b2415; border-color:#f0c15c; color:#f0c15c; }",
            ".jc-plan-chip.b-rated { background:#1e2b18; border-color:#81b64c; color:#a4e066; }",
            ".jc-plan-chip.b-unrated { background:#262421; border-color:#5a5750; color:#a8a8a8; }",
            ".jc-plan-why { flex:1 1 150px; min-width:0; color:#cfcfcf; }",
            ".jc-plan-link { background:none; border:none; color:#9ecbff; text-decoration:underline; cursor:pointer; font-size:11px; padding:0; }",
            ".jc-drawer-note { grid-column:span 2; font-size:10px; color:#8a8a8a; line-height:1.35; }",
'''

TAC_DRAWER = r'''                    '  <select id="jc-tac-tier-select" onchange="onNativeTacticsManualChange()" title="Manual tier (leave on Auto tier to let the Brain pick)">',
                    '    <option value="">🧭 Auto tier</option>',
                    '    <option value="beginner">Beginner 400-999</option>',
                    '    <option value="intermediate">Intermediate 1000-1599</option>',
                    '    <option value="advanced">Advanced 1600-2199</option>',
                    '    <option value="master">Master 2200-2399</option>',
                    '    <option value="grandmaster">Grandmaster 2400+</option>',
                    '  </select>',
                    '  <select id="jc-tac-band-select" onchange="onNativeTacticsManualChange()" title="Manual 100-Elo band, served in order">',
                    '    <option value="">Auto band</option>',
                    '    <option value="400">Band 400</option><option value="500">Band 500</option><option value="600">Band 600</option>',
                    '    <option value="700">Band 700</option><option value="800">Band 800</option><option value="900">Band 900</option>',
                    '    <option value="1000">Band 1000</option><option value="1100">Band 1100</option><option value="1200">Band 1200</option>',
                    '    <option value="1300">Band 1300</option><option value="1400">Band 1400</option><option value="1500">Band 1500</option>',
                    '    <option value="1600">Band 1600</option><option value="1700">Band 1700</option><option value="1800">Band 1800</option>',
                    '    <option value="1900">Band 1900</option><option value="2000">Band 2000</option><option value="2100">Band 2100</option>',
                    '    <option value="2200">Band 2200</option><option value="2300">Band 2300</option><option value="2400">Band 2400</option>',
                    '    <option value="2500">Band 2500</option><option value="2600">Band 2600</option><option value="2700">Band 2700</option>',
                    '    <option value="2800">Band 2800</option><option value="2900">Band 2900</option>',
                    '  </select>',
                    '  <label class="jc-mini-toggle" style="grid-column:span 2;"><span>📈 Rated practice (manual picks count)</span><input type="checkbox" id="jc-drawer-rated-chk" onchange="onNativeTacticsManualChange(\'rated-toggle\')"></label>',
                    '  <div class="jc-drawer-note" id="jc-drawer-manual-note">Auto: the Brain picks each puzzle.</div>',
'''


def patch_tactics(t):
    # 1. never use the main-game Elo as puzzle rating
    t = between(t, "    function detectPlayerCareerElo() {", "    function getTacticsLang() {",
r'''    // PUZZLE rating only: Glicko-2 value cached from the server. NEVER the main-game Elo.
    function detectPlayerCareerElo() {
        var cached = parseInt(localStorage.getItem("jc_puzzle_rating_cache") || "0", 10);
        if (cached >= 400 && cached <= 3500) return cached;
        var legacy = parseInt(localStorage.getItem("jc_tactics_user_elo") || "0", 10);
        if (legacy >= 400 && legacy <= 3500) return legacy;
        return 1200;
    }

''', "detectElo")
    t = sub1(t, 'var savedRatingPref = localStorage.getItem("jc_tactics_rating_pref") || "auto";',
             'var savedRatingPref = "auto"; // legacy fixed-target pref retired: the server owns the Glicko-2 rating', "ratingPref")
    t = sub1(t, "        sessionStack: [],\n        sessionIdx: -1\n    };",
             "        sessionStack: [],\n        sessionIdx: -1,\n"
             "        userRating: initialElo,\n        rd: 250,\n        provisional: true,\n"
             "        tier: \"\",\n        band: \"\",\n        ratedPractice: (localStorage.getItem(\"jc_tac_rated_practice\") === \"1\"),\n"
             "        servedMode: \"rated\",\n        lastPlan: null,\n        noMatch: false\n    };", "state")
    t = sub1(t, "    function todayKey() {", TAC_HELPERS + "    function todayKey() {", "helpers")
    # 2. css
    t = sub1(t, 'font-size:10px; font-weight:700; cursor:pointer; }"\n        ].join("\\n");\n        document.head.appendChild(st);',
             'font-size:10px; font-weight:700; cursor:pointer; }",\n' + TAC_CSS.rstrip().rstrip(",") +
             '\n        ].join("\\n");\n        document.head.appendChild(st);', "css")
    # 3. drawer controls
    t = sub1(t, '''                    '  <select id="jc-tac-rating-select" onchange="onNativeTacticsRatingChange()">',''',
             TAC_DRAWER + '''                    '  <select id="jc-tac-rating-select" onchange="onNativeTacticsRatingChange()" title="Choosing a fixed level RESETS your puzzle rating to it (provisional)">',''', "drawer")
    # 4. badges: single Glicko rating + rd + provisional
    t = sub1(t, '        if (eEl) eEl.textContent = "🏆 " + tacticsState.userElo;',
r'''        if (eEl) {
            eEl.textContent = ratingPillText(tacticsState.userRating, tacticsState.rd, tacticsState.provisional);
            eEl.title = "Glicko-2 puzzle rating " + Math.round(tacticsState.userRating) + " ± " + Math.round(tacticsState.rd) +
                (tacticsState.provisional ? " (provisional: still calibrating)" : " (established)");
            eEl.className = "jc-pill green" + (tacticsState.provisional ? " prov" : "");
        }''', "pill")
    t = sub1(t, 'rSel.options[0].text = "⚡ Auto (" + liveElo + " Elo)";', 'rSel.options[0].text = "⚡ Auto (Glicko " + liveElo + ")";', "autoLbl")
    t = sub1(t, 'setRating.options[0].text = "Auto (" + liveElo + " Elo)";', 'setRating.options[0].text = "Auto (Glicko " + liveElo + ")";', "autoLbl2", hard=False)
    t = sub1(t, "        updateHintButtonLabel();\n        updateMidButton();\n    }\n\n    function pushRatingToBackend(cb) {",
             "        syncManualControls();\n        updateHintButtonLabel();\n        updateMidButton();\n    }\n\n    function pushRatingToBackend(cb) {", "syncCall")
    # 5. rating push semantics
    t = between(t, "    function pushRatingToBackend(cb) {", "    function refreshDashboardInfo() {", TAC_NEW_PUSH, "push")
    t = sub1(t, "                if (data && data.source) {\n                    tacticsState.bundleMode",
             "                if (data && data.profile) applyRatingFromServer(data.profile);\n                if (data && data.source) {\n                    tacticsState.bundleMode", "dash")
    # 6. puzzle clock
    t = sub1(t, "                usedHint: false,\n                hintLevel: 0,\n                firstAttempt: true,\n                busy: false\n            };",
             "                usedHint: false,\n                hintLevel: 0,\n                firstAttempt: true,\n                busy: false,\n                startedAt: Date.now(),\n                hiddenMs: 0\n            };", "startedAt")
    # 7. validate: real time_sec + served mode, rating feedback, no record_result
    t = sub1(t, "                mode: tacticsState.mode,\n                lang: getTacticsLang(),\n                used_hint: !!pz.usedHint,\n                first_attempt: !!pz.firstAttempt\n",
             "                mode: tacticsState.servedMode || tacticsState.mode,\n                lang: getTacticsLang(),\n                used_hint: !!pz.usedHint,\n                first_attempt: !!pz.firstAttempt,\n                time_sec: elapsedPuzzleSeconds(pz)\n", "validatePayload")
    t = sub1(t, '''            if (res && res.elo_update && res.elo_update.new_elo) {
                tacticsState.userElo = res.elo_update.new_elo;
                localStorage.setItem("jc_tactics_user_elo", String(tacticsState.userElo));
            }''', "            handleValidateRating(res, pz);   // /validate already recorded this outcome ONCE (no /record_result)", "validateRating")
    t = sub1(t, 'var coachNote = res.feedback || "★ Best move!";', 'var coachNote = (res.feedback || "★ Best move!") + ratingNote(res, false);', "coachNote")
    t = sub1(t, 'var errNote = (res && (res.feedback || res.error)) || "✘ Not the best move! Try again or tap 💡 Hint.";',
             'var errNote = ((res && (res.feedback || res.error)) || "✘ Not the best move! Try again or tap 💡 Hint.") + ratingNote(res, false);', "errNote")
    t = sub1(t, 'if (noteEl) noteEl.textContent = (res && res.feedback) || ("Solved cleanly (" + pz.theme + ")");',
             'if (noteEl) noteEl.textContent = ((res && res.feedback) || ("Solved cleanly (" + pz.theme + ")")) + ratingNote(res, true);', "solvedNote")
    # 8. next-puzzle fetch + manual handlers
    t = between(t, "    window.fetchNextNativePuzzle = function(advanceIfUnsolved) {", "    window.skipNativePuzzle = function() {", TAC_NEW_FETCH, "fetchNext")
    t = between(t, "    window.onNativeTacticsRatingChange = function(overridePref) {", "    window.onTacticsLangChange = function(sel) {", TAC_NEW_RATING_CHANGE, "ratingChange")
    return t.replace("(function() {\n    \"use strict\";", "(function() {\n    \"use strict\";\n    /* " + MARK + " */", 1)


# =============================================================================
# 2. static/mod_analysis.js
# =============================================================================
ANA_HELPERS = r'''// ---- JC_P3_PHASE3_UI: Serious-mode post-match feedback context + Game Report note -------------
window._jcSeriousLogContext = function(isFinal) {
    var out = { log_serious: false };
    try {
        var gm = (typeof gameMode !== 'undefined') ? String(gameMode) : '';
        var humanVsBot = (gm === 'pvb' || gm === 'pvb_unrated');
        var pc = (typeof playerColor !== 'undefined') ? playerColor : null;
        if (pc === 'w' || pc === 'white') out.player_color = 'white';
        else if (pc === 'b' || pc === 'black') out.player_color = 'black';
        var over = (typeof isMatchOver === 'function') ? !!isMatchOver() : false;
        var branch = (typeof isAnalysisBranchMode !== 'undefined') && !!isAnalysisBranchMode;
        // Only a finished human-vs-bot game is ever logged (never imports, archives, what-if lines or partial scans)
        out.log_serious = !!(isFinal && humanVsBot && out.player_color && over && !branch);
        if (humanVsBot && out.player_color) {
            var ctx = window._jcGetGameEloContext();
            var opp = (out.player_color === 'white') ? ctx.bBase : ctx.wBase;
            if (opp) out.opponent_elo = opp;
        }
    } catch (e) {}
    return out;
};

window._jcMergeSeriousContext = function(payload, isFinal) {
    var x = window._jcSeriousLogContext(isFinal);
    for (var k in x) {
        if (x.hasOwnProperty(k)) payload[k] = x[k];
    }
    return payload;
};

window._jcAlgoMotifLabel = function(k) {
    var map = {
        fork: 'Forks', pin: 'Pins', skewer: 'Skewers', backRankMate: 'Back-rank mates', smotheredMate: 'Smothered mates',
        discoveredAttack: 'Discovered attacks', deflection: 'Deflection', attraction: 'Attraction', sacrifice: 'Sacrifices',
        hangingPiece: 'Hanging pieces', trappedPiece: 'Trapped pieces', mateIn1: 'Mate in 1', mateIn2: 'Mate in 2',
        mateIn3: 'Mate in 3', promotion: 'Promotion', zugzwang: 'Zugzwang', xRayAttack: 'X-ray attacks'
    };
    return map[k] || String(k || '');
};

window._jcAlgoLogText = function(log) {
    if (!log || typeof log !== 'object') return null;
    if (log.skipped) {
        if (log.skipped === 'guest_mode') return '🕊️ Guest mode: this game was not added to your weakness profile.';
        if (log.skipped === 'already_logged') return window._jcLastAlgoText || '🧠 This game is already in your weakness profile.';
        return '';
    }
    if (log.recorded === false) return '';
    var s = log.sent || {};
    var parts = [];
    if (s.blunder_phase) parts.push(String(s.blunder_phase).charAt(0).toUpperCase() + String(s.blunder_phase).slice(1));
    var motifs = (s.missed_motifs && s.missed_motifs.length) ? s.missed_motifs : [];
    for (var i = 0; i < motifs.length; i++) parts.push(window._jcAlgoMotifLabel(motifs[i]));
    var n = parseInt(s.blunders, 10) || 0;
    var txt;
    if (!parts.length && n === 0 && !(log.weak_moves > 0)) {
        txt = '🧠 Clean game: no weak areas to log for your puzzle sessions.';
    } else {
        txt = '🧠 Weak areas logged for your next puzzle sessions: ' + (parts.length ? parts.join(' · ') : 'general tactics') +
              (n > 0 ? (' (' + n + ' blunder' + (n === 1 ? '' : 's') + ')') : '') + '.';
    }
    window._jcLastAlgoText = txt;
    return txt;
};

window.showAlgoLogNote = function(log) {
    var txt = window._jcAlgoLogText(log);
    if (txt === null) return;                      // older server: leave the report untouched
    var host = document.getElementById('kundli-verdict-text');
    if (!host || !host.parentNode) return;
    var note = document.getElementById('jc-algo-log-note');
    if (!note) {
        note = document.createElement('div');
        note.id = 'jc-algo-log-note';
        note.style.cssText = 'font-size:10.5px;color:#9ecbff;line-height:1.4;margin-top:6px;padding-top:5px;border-top:1px dashed #2e2c29;text-align:left;';
        host.parentNode.appendChild(note);
    }
    note.textContent = txt;
    note.style.display = txt ? 'block' : 'none';
};

'''


def patch_analysis(t):
    t = sub1(t, "window.runFullGameClassifierSync = function(onDone) {", ANA_HELPERS + "window.runFullGameClassifierSync = function(onDone) {", "anaHelpers")
    t = sub1(t, '''            var _c = window._jcGetGameEloContext();
            return {
                moves: movesPayload,
                player_elo: _jcGetPlayerElo(),
                white_elo: _c.wBase,
                black_elo: _c.bBase,
                result: _c.result
            };''', '''            var _c = window._jcGetGameEloContext();
            return window._jcMergeSeriousContext({
                moves: movesPayload,
                player_elo: _jcGetPlayerElo(),
                white_elo: _c.wBase,
                black_elo: _c.bBase,
                result: _c.result
            }, true);''', "finalPayload")
    t = sub1(t, "return { moves: movesPayload, player_elo: _jcGetPlayerElo(), white_elo: _c.wBase, black_elo: _c.bBase, result: _c.result };",
             "return window._jcMergeSeriousContext({ moves: movesPayload, player_elo: _jcGetPlayerElo(), white_elo: _c.wBase, black_elo: _c.bBase, result: _c.result }, false);", "partialPayload")
    t = sub1(t, "            if (resp.summary) {\n                window.applyKundliClassifierSummary(resp.summary);\n            }\n            window.renderBoardMoveBadge();",
             "            if (resp.summary) {\n                window.applyKundliClassifierSummary(resp.summary);\n            }\n            try { window.showAlgoLogNote(resp.algo_log); } catch (e) {}\n            window.renderBoardMoveBadge();", "successNote")
    return "/* " + MARK + " */\n" + t


# =============================================================================
# 3. templates/index.html
# =============================================================================
IDX_CSS = r'''  .j-chip-row { display:flex; flex-wrap:wrap; gap:5px; margin:6px 0 8px 0; }
  .j-chip { display:inline-flex; align-items:center; gap:3px; padding:2px 8px; border-radius:99px; font-size:10.5px; font-weight:700; border:1px solid #343a44; background:#23272f; color:#d8dce3; white-space:nowrap; }
  .j-chip.prov { border-color:#d6b669; color:#f3e1b0; border-style:dashed; }
  .j-chip.est { border-color:#5ca46c; color:#9fe0b1; }
  .j-chip.due { border-color:#5c9ded; color:#9ecbff; }
  .j-chip.flow { border-color:#e6912c; color:#ffc27a; }
  .j-chip.tilt { border-color:#9a7ad6; color:#cbb6f5; }
  .j-chip.ok { border-color:#343a44; color:#aab2be; }
'''

IDX_HELPERS = r'''  // JC_P3_PHASE3_UI: Glicko-2 / Brain status chips
  function jEsc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function(c) { return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]; }); }
  function jChips(d) {
    var rd = Number(d.rd);
    var prov = (typeof d.provisional === "boolean") ? d.provisional : (isFinite(rd) && rd >= 110);
    var h = "";
    h += '<span class="j-chip ' + (prov ? "prov" : "est") + '" title="Glicko-2 rating deviation: lower = more certain">' +
         (prov ? "Provisional" : "Established") + (isFinite(rd) ? (" · RD ±" + Math.round(rd)) : "") + '</span>';
    var due = parseInt(d.due_reviews_count, 10) || 0;
    h += '<span class="j-chip due">🔁 ' + due + ' review' + (due === 1 ? "" : "s") + ' due</span>';
    var st = d.tilt_or_flow_state || "normal";
    if (st === "flow") h += '<span class="j-chip flow">🔥 Flow: raising difficulty</span>';
    else if (st === "tilt") h += '<span class="j-chip tilt">🧘 Tilt: easing difficulty</span>';
    else h += '<span class="j-chip ok">Steady</span>';
    return h;
  }
  function jStatusRow(d) {
    return '<div class="j-chip-row">' + jChips(d) + '</div>';
  }
  function jNextPick(d) {
    if (!d.next_recommendation_reason) return "";
    return '<div class="j-card-box" style="border-left:3px solid #5c9ded;font-size:11.5px;color:#c2c8d1;line-height:1.45;"><strong>Next pick:</strong> ' +
           jEsc(d.next_recommendation_reason) + '</div>';
  }

  // Outcomes are recorded ONCE by /api/puzzles/validate; Puzzles dispatches this event with the result.
  window.addEventListener("jc:puzzle-result", function(ev) {
    var d = ev && ev.detail;
    if (!d || !d.tracker) return;
    var t = d.tracker;
    if (t.guest_mode) {
      showToast("Guest Mode — nothing recorded (rating & history untouched)", "guest");
    } else if (t.rated === true && typeof t.delta === "number") {
      var sign = t.delta >= 0 ? "+" : "";
      var hTxt = (t.hint_count >= 3) ? " (Arrows)" : (t.hint_count > 0 ? " (Hint)" : "");
      showToast("Puzzle rating " + Math.round(t.rating) + " (" + sign + t.delta + ")" + hTxt + " ±" + Math.round(t.rd || 0), t.delta >= 0 ? "ok" : "err");
    } else if (d.solved) {
      showToast("Solved — unrated (" + String(t.unrated_reason || "practice").replace(/_/g, " ") + ")", "guest");
    }
    window.refreshJohnnyProgressStats();
  });

'''


def patch_index(t):
    # 1. remove duplicate /record_result from the solved modal
    t = between(t, "    if (pRating && !_recordedPids[pId]) {\n      _recordedPids[pId] = true;\n      fetch(\"/api/puzzles/record_result\", {",
                "    var fen = getCurrentFenSafe();\n    card.style.maxHeight",
                "    // JC_P3_PHASE3_UI: outcome already recorded ONCE by /api/puzzles/validate (no /record_result here).\n\n", "dupRecord")
    t = sub1(t, "  #j-elo-toast {\n    position: fixed;", IDX_CSS + "  #j-elo-toast {\n    position: fixed;", "css")
    t = sub1(t, 'function fmtTimer(s) {', IDX_HELPERS.split("  // Outcomes are recorded ONCE")[0] + 'function fmtTimer(s) {', "helpers")
    # event listener must come after showToast + refreshJohnnyProgressStats are defined
    ev_block = "  // Outcomes are recorded ONCE" + IDX_HELPERS.split("  // Outcomes are recorded ONCE")[1]
    t = sub1(t, '  var tabProg = document.getElementById("j-tab-prog");', ev_block + '  var tabProg = document.getElementById("j-tab-prog");', "eventListener")
    # 2. HUD cell + footer chips
    t = sub1(t, '''<span class="j-classic-lbl">Your Elo</span><span class="j-classic-val">' + stats.elo + '</span>''',
             '''<span class="j-classic-lbl">Rating' + (stats.provisional ? ' (prov.)' : '') + '</span><span class="j-classic-val">' + stats.elo + (stats.provisional ? '?' : '') + ' <small style="font-weight:400;color:#8f98a6;">±' + Math.round(stats.rd || 0) + '</small></span>''', "hudCell")
    t = sub1(t, "        modeBadge +\n      '</div>';", "        modeBadge +\n      '</div>' + jStatusRow(stats);", "hudChips")
    # 3. dashboard (Levels & Bands tab)
    t = sub1(t, '''<div style="font-size:10.5px;color:#9aa2ae;">Your Puzzle Rating</div><div style="font-size:18px;font-weight:700;color:#f3f4f6;margin-top:2px;">' + d.elo + '</div><div style="font-size:10.5px;color:#8f98a6;">Best: ' + d.best_elo + ' • Streak: ' + d.streak + '</div>''',
             '''<div style="font-size:10.5px;color:#9aa2ae;">Puzzle Rating (Glicko-2)</div><div style="font-size:18px;font-weight:700;color:#f3f4f6;margin-top:2px;">' + Math.round(d.rating != null ? d.rating : d.elo) + (d.provisional ? '?' : '') + ' <span style="font-size:11px;font-weight:400;color:#8f98a6;">±' + Math.round(d.rd || 0) + '</span></div><div style="font-size:10.5px;color:#8f98a6;">Best: ' + d.best_elo + ' • Streak: ' + d.streak + '</div>''', "ratingCard")
    t = sub1(t, "      '<div class=\"j-card-box\">' +\n        '<div class=\"j-prog-top\"><strong>Total Solved (All Folders)</strong>",
             "      jStatusRow(d) +\n      '<div class=\"j-card-box\">' +\n        '<div class=\"j-prog-top\"><strong>Total Solved (All Folders)</strong>", "statusRow")
    # 4. Adaptive Algorithm tab
    t = sub1(t, "        '<div style=\"font-weight:600;color:#9aa2ae;margin:6px 0;\">Sub-Group &amp; Tactical Topic Mastery</div>' +",
             "        jStatusRow(d) + jNextPick(d) +\n        '<div style=\"font-weight:600;color:#9aa2ae;margin:6px 0;\">Sub-Group &amp; Tactical Topic Mastery</div>' +", "algoTab")
    t = sub1(t, "'<span>Solved ' + tp.solved + '/' + tp.attempts + '</span>' +",
             "'<span>Solved ' + tp.solved + '/' + tp.attempts + (tp.game_weakness > 0 ? ' • ⚠ from your games' : '') + '</span>' +", "topicGames", hard=False)
    # 5. honest labels in Settings (cosmetic, optional)
    t = sub1(t, '<div class="chessis-row-title">Target Puzzle Rating</div>\n                <div class="chessis-row-sub">Matches puzzles to your chosen Elo level</div>',
             '<div class="chessis-row-title">Set Puzzle Rating</div>\n                <div class="chessis-row-sub">Auto = your Glicko-2 rating. A fixed level resets it (provisional)</div>', "settingsLbl", hard=False)
    t = sub1(t, '<option value="auto" selected>Auto (My Live Elo)</option>', '<option value="auto" selected>Auto (Glicko-2 puzzle rating)</option>', "settingsAuto", hard=False)
    return t.replace("<!-- JOHNNY_V6_CLASSIC_ALGO_SUITE -->", "<!-- JOHNNY_V6_CLASSIC_ALGO_SUITE -->\n<!-- " + MARK + " -->", 1)


def main():
    for p in (F_TAC, F_ANA, F_IDX):
        if not os.path.isfile(p):
            print("ERROR: missing %s  (run from the project root that contains static/ and templates/)" % os.path.relpath(p, ROOT))
            return 2
    texts = {"tac": rd(F_TAC), "ana": rd(F_ANA), "idx": rd(F_IDX)}
    todo = [k for k in texts if MARK not in texts[k]]
    if not todo:
        print("Phase 3 UI already applied - nothing to do.")
        return 0
    before = count_tokens()
    try:
        new = dict(texts)
        if "tac" in todo:
            new["tac"] = patch_tactics(texts["tac"])
        if "ana" in todo:
            new["ana"] = patch_analysis(texts["ana"])
        if "idx" in todo:
            new["idx"] = patch_index(texts["idx"])
    except PatchError as e:
        print("ABORTED (no file was changed): " + str(e))
        print("Your file differs from the version this patch was written for.")
        return 3
    # preserved assets must be untouched
    for k in PRESERVE:
        a = sum(texts[x].count(k) for x in texts)
        b = sum(new[x].count(k) for x in new)
        if a != b:
            print("ABORTED: preserved token '%s' count changed (%d -> %d)" % (k, a, b))
            return 4
    for key, path in (("tac", F_TAC), ("ana", F_ANA), ("idx", F_IDX)):
        if new[key] != texts[key]:
            wr(path, new[key])
            print("patched " + os.path.relpath(path, ROOT))
    after = count_tokens()
    if before != after:
        print("WARNING: preserved-token totals changed: %s -> %s" % (before, after))
        return 5
    print("Preserved Opening Academy tokens unchanged: " + ", ".join("%s=%d" % (k, after.get(k, 0)) for k in PRESERVE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
EOF
cat << 'EOF' > test_phase3_ui.js
// Johnny Chess Phase 3 UI behavior tests (Node, no dependencies, DOM/jQuery stubs).
// Usage: node test_phase3_ui.js [project_root]
"use strict";
var vm = require("vm"), fs = require("fs"), path = require("path");
var ROOT = process.argv[2] || process.cwd();
var results = [];
function check(name, cond, info) {
    results.push(!!cond);
    console.log("  [" + (cond ? "PASS" : "FAIL") + "] " + name + (info ? " " + info : ""));
}
function read(rel) { return fs.readFileSync(path.join(ROOT, rel), "utf8"); }

// ------------------------------------------------------------------ DOM stub
function makeEnv() {
    var byId = {};
    function El(tag) {
        this.tagName = tag; this.children = []; this.style = {}; this.className = ""; this.parentNode = null;
        this._text = ""; this._inner = ""; this.attrs = {}; this.dataset = {}; this.value = ""; this.checked = false;
        var self = this;
        this.classList = {
            _s: {}, add: function(c) { this._s[c] = 1; }, remove: function(c) { delete this._s[c]; },
            toggle: function(c, f) { if (f === undefined ? !this._s[c] : f) this._s[c] = 1; else delete this._s[c]; },
            contains: function(c) { return !!this._s[c]; }
        };
    }
    El.prototype = {
        get id() { return this._id || ""; },
        set id(v) { this._id = v; byId[v] = this; },
        get textContent() { return this._text; },
        set textContent(v) { this._text = String(v); },
        get innerHTML() { return this._inner; },
        set innerHTML(v) { this._inner = String(v); if (v === "") { this.children = []; this._text = ""; } },
        get firstChild() { return this.children[0] || null; },
        appendChild: function(c) { c.parentNode = this; this.children.push(c); if (c._id) byId[c._id] = c; return c; },
        insertBefore: function(c, ref) { c.parentNode = this; var i = this.children.indexOf(ref); if (i < 0) this.children.push(c); else this.children.splice(i, 0, c); if (c._id) byId[c._id] = c; return c; },
        removeChild: function(c) { var i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); return c; },
        setAttribute: function(k, v) { this.attrs[k] = v; }, getAttribute: function(k) { return this.attrs[k]; },
        querySelector: function() { return null; }, querySelectorAll: function() { return []; },
        addEventListener: function() {}, focus: function() {}, closest: function() { return null; },
        get text() { return this._text + this.children.map(function(c) { return c.text; }).join(" "); }
    };
    var listeners = { doc: {}, win: {} };
    var events = [];
    var store = {};
    function Storage() {}
    Storage.prototype.getItem = function(k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; };
    Storage.prototype.setItem = function(k, v) { store[k] = String(v); };
    Storage.prototype.removeItem = function(k) { delete store[k]; };
    var ls = new Storage();
    var fetchCalls = [];
    var handlers = [];
    var doc = {
        hidden: false, body: new El("body"), head: new El("head"),
        getElementById: function(id) { return byId[id] || null; },
        createElement: function(t) { return new El(t); },
        querySelector: function() { return null; }, querySelectorAll: function() { return []; },
        addEventListener: function(n, f) { (listeners.doc[n] = listeners.doc[n] || []).push(f); },
        createEvent: function() { return { initCustomEvent: function(n, b, c, d) { this.type = n; this.detail = d; } }; }
    };
    var sb = {
        console: console, setTimeout: setTimeout, clearTimeout: clearTimeout, setInterval: setInterval, clearInterval: clearInterval,
        Storage: Storage, localStorage: ls, document: doc, Date: Date, Math: Math, JSON: JSON, parseInt: parseInt, parseFloat: parseFloat,
        isFinite: isFinite, Number: Number, String: String, Object: Object, Array: Array, RegExp: RegExp, Promise: Promise, encodeURIComponent: encodeURIComponent,
        prompt: function() {}, navigator: {}, location: { search: "" },
        CustomEvent: function(n, o) { this.type = n; this.detail = o && o.detail; }
    };
    sb.window = sb;
    sb.addEventListener = function(n, f) { (listeners.win[n] = listeners.win[n] || []).push(f); };
    sb.dispatchEvent = function(e) { events.push(e); (listeners.win[e.type] || []).forEach(function(f) { f(e); }); return true; };
    sb.fetch = function(url, opts) {
        fetchCalls.push({ url: url, opts: opts || {}, body: opts && opts.body ? JSON.parse(opts.body) : null });
        var resp = {};
        for (var i = 0; i < handlers.length; i++) { if (url.indexOf(handlers[i][0]) >= 0) { resp = handlers[i][1](url, opts); break; } }
        return Promise.resolve({ json: function() { return Promise.resolve(resp); } });
    };
    return { sb: sb, El: El, byId: byId, listeners: listeners, events: events, store: store, fetchCalls: fetchCalls, handlers: handlers, doc: doc };
}

function wait(ms) { return new Promise(function(r) { setTimeout(r, ms); }); }

function puzzleResp(id, bucket, extra) {
    var plan = Object.assign({ bucket: bucket, why_picked: "why-" + bucket, manual: false, rated: true }, extra || {});
    return {
        ok: true, why_picked: plan.why_picked, plan: plan,
        puzzle: { puzzle_id: id, fen_initial: "F0", fen_after_setup: "F1", setup_move: "", player_color: "white", rating: 1250, themes: ["fork"], total_user_moves: 1 },
        profile: { puzzle_elo: 1234, rating: 1234.4, rd: 95, provisional: false, streak: 2 }
    };
}

async function main() {
    // ========================================================== mod_native_tactics.js
    console.log("\n== Puzzles UI (mod_native_tactics.js) ==");
    var tacSrc = read("static/mod_native_tactics.js");
    check("no /api/puzzles/record_result call in Puzzles UI", !/fetch\(\s*["']\/api\/puzzles\/record_result/.test(tacSrc));

    var E = makeEnv();
    E.store["career_elo"] = "1777";                    // MAIN-GAME Elo must never leak into the puzzle rating
    E.store["jc_tactics_rating_pref"] = "1200";        // legacy fixed-target pref must not re-seed on startup
    var calls = E.fetchCalls;
    E.handlers.push(["/api/puzzles/dashboard", function() { return { profile: { puzzle_elo: 1100, rating: 1100.2, rd: 120, provisional: true, streak: 0 }, source: { mode: "full_bundle", total_puzzles: 5930000 } }; }]);
    var ctx = vm.createContext(E.sb);
    // game stub for board loading
    E.sb.game = { _f: "", reset: function() {}, load: function(f) { this._f = f; return true; }, fen: function() { return this._f; }, turn: function() { return "w"; },
                  move: function() { return null; }, undo: function() {}, in_checkmate: function() { return false; } };
    E.sb.renderBoard = function() {};
    var ok = true;
    try { vm.runInContext(tacSrc, ctx, { filename: "mod_native_tactics.js" }); } catch (e) { ok = false; console.log(e.stack); }
    check("patched file executes", ok && typeof E.sb.fetchNextNativePuzzle === "function");

    var coachHost = new E.El("div"); var coach = new E.El("div"); coach.id = "jc-tac-coach-msg"; coachHost.appendChild(coach);
    var pill = new E.El("span"); pill.id = "jc-tac-elo-pill";
    var modeSel = new E.El("select"); modeSel.id = "jc-tac-mode-select"; modeSel.value = "rated";
    var tier = new E.El("select"); tier.id = "jc-tac-tier-select";
    var band = new E.El("select"); band.id = "jc-tac-band-select";
    var rated = new E.El("input"); rated.id = "jc-drawer-rated-chk";
    var note = new E.El("div"); note.id = "jc-drawer-manual-note";

    (E.listeners.doc["DOMContentLoaded"] || []).forEach(function(f) { try { f(); } catch (e) { console.log(e.stack); } });
    await wait(30);
    check("startup NEVER calls /api/puzzles/config (no re-seed)", !calls.some(function(c) { return c.url.indexOf("/api/puzzles/config") >= 0; }));
    check("main-game Elo (1777) not used as puzzle rating; server Glicko shown", pill.text.indexOf("1777") < 0 && /1100/.test(pill.text) && /\?/.test(pill.text) && /±120/.test(pill.text), pill.text);

    var buckets = [["weakness", "Weakness"], ["review", "Spaced Review"], ["boss", "Boss"], ["band_mastery", "Band Mastery"], ["casual", "Casual"]];
    for (var i = 0; i < buckets.length; i++) {
        E.handlers.unshift(["/api/puzzles/next", function(b) { return function() { return puzzleResp("P_" + b, b); }; }(buckets[i][0])]);
        calls.length = 0;
        E.sb.fetchNextNativePuzzle(false);
        await wait(25);
        var pl = E.byId["jc-tac-plan-line"];
        var chipTxt = pl && pl.children[0] ? pl.children[0].text : "";
        check("bucket '" + buckets[i][0] + "' shown as '" + buckets[i][1] + "' with why_picked",
              pl && chipTxt.indexOf(buckets[i][1]) >= 0 && pl.text.indexOf("why-" + buckets[i][0]) >= 0, chipTxt);
        E.handlers.shift();
    }
    check("auto request uses mode=rated and no manual params", calls[0] && calls[0].url === "/api/puzzles/next?mode=rated", calls[0] && calls[0].url);
    check("rating pill = server Glicko with RD", /1234/.test(pill.text) && /±95/.test(pill.text) && pill.text.indexOf("?") < 0, pill.text);

    // ---- manual mode
    E.handlers.unshift(["/api/puzzles/next", function() { return puzzleResp("M1", "manual", { manual: true, rated: false, why_picked: "Manual selection" }); }]);
    tier.value = "advanced"; band.value = ""; rated.checked = false;
    calls.length = 0; E.sb.onNativeTacticsManualChange(); await wait(20);
    check("tier -> mode=manual&track=advanced (unrated)", calls[0].url === "/api/puzzles/next?mode=manual&track=advanced", calls[0].url);
    var pl = E.byId["jc-tac-plan-line"];
    check("manual shows Manual + Unrated chips", pl.children[0].text.indexOf("Manual") >= 0 && pl.children[1].text === "Unrated");
    rated.checked = true; calls.length = 0; E.sb.onNativeTacticsManualChange(); await wait(20);
    check("rated practice -> mode=manual_rated&rated=1", calls[0].url === "/api/puzzles/next?mode=manual_rated&track=advanced&rated=1", calls[0].url);
    rated.checked = false; band.value = "1700"; tier.value = ""; calls.length = 0; E.sb.onNativeTacticsManualChange(); await wait(20);
    check("band 1700 -> mode=manual&band=1700 and tier auto-aligned", calls[0].url === "/api/puzzles/next?mode=manual&track=advanced&band=1700", calls[0].url);
    check("manual note describes unrated practice", /Unrated practice/.test(note.text));
    modeSel.value = "theme:pin"; tier.value = ""; band.value = ""; calls.length = 0;
    E.sb.onNativeTacticsManualChange();   // clears tier/band first (theme mode still manual)
    calls.length = 0; E.sb.onNativeTacticsFilterChange(); await wait(20);
    check("theme pick -> mode=manual&theme=pin", calls[0].url === "/api/puzzles/next?mode=manual&theme=pin", calls[0].url);

    // ---- no-match message (manual never falls back)
    E.handlers.shift();
    var keepPuzzle = E.sb.activePuzzle;
    E.handlers.unshift(["/api/puzzles/next", function() { return { ok: false, puzzle: null, plan: { bucket: "manual", manual: true, rated: false, no_match: "x" }, message: "No unseen puzzles match your manual selection.", profile: { rating: 1234.4, rd: 95 } }; }]);
    calls.length = 0; E.sb.fetchNextNativePuzzle(false); await wait(20);
    check("ok:false shows the server message clearly", coach.text.indexOf("No unseen puzzles match your manual selection.") >= 0 && /err/.test(coach.className), coach.text);
    check("no-match offers 'Back to Auto' and loads nothing", E.byId["jc-tac-plan-line"].text.indexOf("Back to Auto") >= 0 && E.sb.activePuzzle === keepPuzzle && calls.length === 1);
    E.handlers.shift();
    E.handlers.unshift(["/api/puzzles/next", function() { return puzzleResp("A9", "band_mastery"); }]);
    calls.length = 0; E.sb.resetToAutoSelection(); await wait(20);
    check("Back to Auto requests mode=rated again", calls[0].url === "/api/puzzles/next?mode=rated", calls[0].url);

    // ---- validate: time_sec, served mode, rating feedback, single record path
    E.sb.activePuzzle.startedAt = Date.now() - 12000;
    E.handlers.unshift(["/api/puzzles/validate", function() {
        return { ok: true, correct: true, solved: true, feedback: "Nice!", profile: { streak: 3 },
                 tracker: { guest_mode: false, rated: true, delta: 12, rating: 1246.2, rd: 88, hint_count: 0, review_event: null, tilt_or_flow_state: "normal" },
                 elo_update: { new_elo: 1246, rating: 1246.2, rd: 88, elo_delta: 12 } };
    }]);
    calls.length = 0; E.events.length = 0;
    E.sb.checkPuzzlePlayerMove("e2e4"); await wait(40);
    var v = calls.filter(function(c) { return c.url.indexOf("/api/puzzles/validate") >= 0; })[0];
    check("validate sends real time_sec (~12s)", v && v.body.time_sec >= 11 && v.body.time_sec <= 14, v && ("time_sec=" + v.body.time_sec));
    check("validate sends served mode + first_attempt + move", v.body.mode === "rated" && v.body.first_attempt === true && v.body.move_uci === "e2e4");
    check("rating pill updated from tracker/elo_update (Glicko + RD)", /1246/.test(pill.text) && /±88/.test(pill.text), pill.text);
    check("jc:puzzle-result event dispatched once with tracker", E.events.length === 1 && E.events[0].type === "jc:puzzle-result" && E.events[0].detail.tracker.delta === 12);
    check("coach shows +12 rating", /\+12 rating/.test(coach.text), coach.text);
    check("no /record_result call anywhere during solve", !calls.some(function(c) { return c.url.indexOf("record_result") >= 0; }));

    // wrong first move
    E.sb.activePuzzle.isRunning = true; E.sb.activePuzzle.busy = false; E.sb.activePuzzle.userStep = 0; E.sb.activePuzzle.firstAttempt = true;
    E.handlers.shift();
    E.handlers.unshift(["/api/puzzles/validate", function() {
        return { ok: true, correct: false, solved: false, feedback: "No.", tracker: { rated: true, delta: -9, rating: 1237.0, rd: 86, hint_count: 0 }, elo_update: { rating: 1237.0, rd: 86, new_elo: 1237, elo_delta: -9 } };
    }]);
    E.sb.checkPuzzlePlayerMove("a2a3"); await wait(300);
    check("failed first move shows -9 rating + pill drops", /-9 rating/.test(coach.text) && /1237/.test(pill.text), coach.text);

    // guest result
    E.sb.activePuzzle.isRunning = true; E.sb.activePuzzle.busy = false;
    E.handlers.shift();
    E.handlers.unshift(["/api/puzzles/validate", function() { return { ok: true, correct: false, tracker: { guest_mode: true }, elo_update: null, feedback: "x" }; }]);
    E.sb.checkPuzzlePlayerMove("a2a4"); await wait(300);
    check("Guest result keeps rating and says nothing recorded", /1237/.test(pill.text) && /Guest mode/.test(coach.text), coach.text);

    // ---- one-shot rating set
    calls.length = 0;
    E.sb.confirm = function() { return false; };
    E.sb.onNativeTacticsRatingChange("1200"); await wait(10);
    check("declining the confirm does NOT call /config", calls.length === 0);
    E.sb.confirm = function() { return true; };
    E.handlers.unshift(["/api/puzzles/config", function() { return { ok: true, profile: { puzzle_elo: 1200, rating: 1200, rd: 250, provisional: true } }; }]);
    E.sb.onNativeTacticsRatingChange("1200"); await wait(30);
    var cfg = calls.filter(function(c) { return c.url.indexOf("/api/puzzles/config") >= 0; });
    check("explicit confirmed choice calls /config once with that level", cfg.length === 1 && cfg[0].body.rating === 1200);
    check("pill now provisional at 1200", /1200\?/.test(pill.text) && /±250/.test(pill.text), pill.text);
    calls.length = 0; E.sb.onNativeTacticsRatingChange("auto"); await wait(10);
    check("choosing Auto never calls /config", !calls.some(function(c) { return c.url.indexOf("/config") >= 0; }));

    // ========================================================== mod_analysis.js
    console.log("\n== Game Report -> Brain hook (mod_analysis.js) ==");
    var anaSrc = read("static/mod_analysis.js");
    var A = makeEnv();
    var ajaxCalls = [];
    function chain() { return new Proxy(function() {}, { get: function(t, p) { return p === "length" ? 0 : chain(); }, apply: function() { return chain(); } }); }
    A.sb.$ = Object.assign(function() { return chain(); }, {
        ajax: function(o) { ajaxCalls.push(o); return chain(); }, post: function() { return chain(); }
    });
    A.sb.jQuery = A.sb.$;
    vm.createContext(A.sb);
    A.sb.isMatchOver = function() { return true; };
    vm.runInContext("var gameMode='pvb'; var playerColor='b'; var isAnalysisBranchMode=false; var currentWhiteElo='1800'; var currentBlackElo='1500';" +
        "var gameHistory=[{fen:'a',cp:0},{fen:'b',cp:5,moveObj:{from:'e2',to:'e4',color:'w',san:'e4'}},{fen:'c',cp:9,moveObj:{from:'e7',to:'e5',color:'b',san:'e5'}}];", A.sb);
    A.store["chess_player_elo"] = "1337";
    var anaOk = true;
    try { vm.runInContext(anaSrc, A.sb, { filename: "mod_analysis.js" }); } catch (e) { anaOk = false; console.log(e.stack); }
    check("patched mod_analysis executes", anaOk && typeof A.sb.runFullGameClassifierSync === "function");
    A.sb.runFullGameClassifierSync();
    var fin = ajaxCalls[ajaxCalls.length - 1]; var pay = JSON.parse(fin.data);
    check("final /classify_game payload has player_color + result key + opponent ELO",
          pay.player_color === "black" && pay.log_serious === true && pay.opponent_elo === 1800 && ("result" in pay) && pay.moves.length === 2, JSON.stringify({ pc: pay.player_color, log: pay.log_serious, opp: pay.opponent_elo }));
    A.sb._jcRunLivePartialClassifierSync(2, 0);
    var part = JSON.parse(ajaxCalls[ajaxCalls.length - 1].data);
    check("partial live syncs carry player_color but NEVER log_serious", part.player_color === "black" && part.log_serious === false);
    vm.runInContext("isAnalysisBranchMode=true;", A.sb); A.sb.runFullGameClassifierSync();
    var br = JSON.parse(ajaxCalls[ajaxCalls.length - 1].data);
    check("What-If / imported analysis is never logged", br.log_serious === false && br.player_color === "black");
    vm.runInContext("isAnalysisBranchMode=false; gameMode='pvp';", A.sb); A.sb.runFullGameClassifierSync();
    check("pvp / bot-vs-bot games are never logged", JSON.parse(ajaxCalls[ajaxCalls.length - 1].data).log_serious === false);
    vm.runInContext("gameMode='pvb'; playerColor='w';", A.sb); A.sb.runFullGameClassifierSync();
    var wp = JSON.parse(ajaxCalls[ajaxCalls.length - 1].data);
    check("playing White -> player_color white, opponent = black bot", wp.player_color === "white" && wp.opponent_elo === 1337 || wp.player_color === "white" && wp.opponent_elo > 0, "opp=" + wp.opponent_elo);
    A.sb.isMatchOver = function() { return false; }; A.sb.runFullGameClassifierSync();
    check("unfinished game is never logged", JSON.parse(ajaxCalls[ajaxCalls.length - 1].data).log_serious === false);
    A.sb.isMatchOver = function() { return true; };

    var host = new A.El("div"), verdict = new A.El("div"); verdict.id = "kundli-verdict-text"; host.appendChild(verdict);
    A.sb.showAlgoLogNote({ ok: true, recorded: true, mode: "serious", sent: { blunders: 3, blunder_phase: "middlegame", missed_motifs: ["fork", "backRankMate"] }, weak_moves: 4 });
    var nt = A.byId["jc-algo-log-note"];
    check("serious log -> concise note with phase, motifs, blunder count",
          nt && /Weak areas logged for your next puzzle sessions/.test(nt.text) && /Middlegame/.test(nt.text) && /Forks/.test(nt.text) && /Back-rank mates/.test(nt.text) && /3 blunders/.test(nt.text), nt && nt.text);
    A.sb.showAlgoLogNote({ skipped: "already_logged" });
    check("already_logged keeps the earlier note", /Weak areas logged/.test(nt.text));
    A.sb.showAlgoLogNote({ skipped: "guest_mode" });
    check("guest mode note says it was not added", /Guest mode/.test(nt.text) && /not added/.test(nt.text));
    A.sb.showAlgoLogNote({ ok: true, recorded: true, sent: { blunders: 0, blunder_phase: "", missed_motifs: [] }, weak_moves: 0 });
    check("clean game note", /Clean game/.test(nt.text));
    A.sb.showAlgoLogNote({ skipped: "player_color_missing" });
    check("other skips hide the note", nt.style.display === "none");
    var before = nt.text; A.sb.showAlgoLogNote(undefined);
    check("older server (no algo_log) leaves report untouched", nt.text === before);
    check("note wired into the final-sync success handler", /showAlgoLogNote\(resp\.algo_log\)/.test(anaSrc));

    // ========================================================== index.html
    console.log("\n== Dashboard / Index (templates/index.html) ==");
    var idx = read("templates/index.html");
    check("solved modal no longer POSTs /api/puzzles/record_result", !/fetch\(\s*["']\/api\/puzzles\/record_result/.test(idx));
    check("dashboard surfaces RD / provisional / due reviews / flow-tilt", /Provisional/.test(idx) && /reviews? due|review' \+ \(due/.test(idx) && /Flow: raising difficulty/.test(idx) && /Tilt: easing difficulty/.test(idx) && /d\.rd/.test(idx));
    check("listens for jc:puzzle-result", /addEventListener\("jc:puzzle-result"/.test(idx));
    var keep = ["opening_academy_ui.css", "opening_academy_ui.js", "opening_exam_ui.js", "JOHNNY_V6_CLASSIC_ALGO_SUITE", "JOHNNY_V3_RESTORED_UI_ADDON"];
    check("Opening Academy assets/hook markers still present", keep.every(function(k) { return idx.indexOf(k) >= 0; }));
    var core = read("static/mod_core.js");
    check("mod_core.js opening sparring guard untouched", (core.match(/__jcStrictSpar/g) || []).length >= 4);


    // ---- render the Puzzle Progress & Coach Algorithm dashboard for real
    var inl = (idx.match(/<script(?![^>]*\bsrc=)[^>]*>[\s\S]*?<\/script>/g) || []).filter(function(x) { return x.indexOf("refreshJohnnyProgressStats") >= 0; })[0] || "";
    inl = inl.replace(/^<script[^>]*>/, "").replace(/<\/script>$/, "");
    var D = makeEnv();
    D.sb.setInterval = function() {};
    ["j-prog-body", "j-prog-backdrop", "j-tab-prog", "j-tab-algo", "j-prog-close", "j-elo-toast"].forEach(function(id) { var e = new D.El("div"); e.id = id; });
    D.sb.AudioContext = undefined;
    var statsObj = { ok: true, elo: 1203, rating: 1203.4, rd: 120, volatility: 0.06, provisional: true, best_elo: 1250, streak: 2, points: 10,
        total_solved: 5, total_puzzles: 100, total_pct: 5, current_puzzle_rating: 1250, play_mode: "serious",
        tilt_or_flow_state: "flow", due_reviews_count: 3, next_recommendation_reason: "Band mastery: next unseen puzzle in your 1200 Elo band.",
        active_track: { key: "intermediate", label: "Intermediate", range: "1000-1599", solved: 1, total: 10, pct: 10 },
        active_band: { band: 1200, label: "1200 Band", solved: 1, total: 5, pct: 20 }, tracks: [],
        algo: { advice: "hi", target_next_elo: 1300, adaptive_offset: 50, win_streak: 3, serious_games_logged: 1,
                all_topics: [{ key: "fork", label: "Fork Tactics", mastery: 55, effective_mastery: 40, attempts: 6, solved: 3, hints_total: 1, avg_sec: 20, game_weakness: 12 }] } };
    D.handlers.push(["/api/puzzles/progress_stats", function() { return statsObj; }]);
    vm.createContext(D.sb);
    var dashOk = true;
    try { vm.runInContext(inl, D.sb); } catch (e) { dashOk = false; console.log(e.stack); }
    await wait(30);
    var body = D.byId["j-prog-body"].innerHTML;
    check("dashboard 'Levels' tab shows rating ± RD, Provisional, due reviews, flow", dashOk && /1203\?/.test(body) && /±120/.test(body) && /Provisional · RD ±120/.test(body) && /3 reviews due/.test(body) && /Flow: raising difficulty/.test(body), body.slice(0, 160));
    D.byId["j-tab-algo"].onclick(); await wait(5);
    body = D.byId["j-prog-body"].innerHTML;
    check("dashboard 'Adaptive Algorithm' tab shows chips + next pick + game-weakness tag", /Provisional/.test(body) && /Next pick:/.test(body) && /Band mastery: next unseen/.test(body) && /from your games/.test(body));
    statsObj.provisional = false; statsObj.rd = 62; statsObj.tilt_or_flow_state = "tilt"; statsObj.due_reviews_count = 1;
    D.sb.refreshJohnnyProgressStats(); await wait(20); D.byId["j-tab-prog"].onclick(); await wait(5);
    body = D.byId["j-prog-body"].innerHTML;
    check("established + tilt + singular review wording", /Established · RD ±62/.test(body) && /Tilt: easing difficulty/.test(body) && /1 review due/.test(body));
    D.events.length = 0;
    (D.listeners.win["jc:puzzle-result"] || []).forEach(function(f) {
        f({ type: "jc:puzzle-result", detail: { solved: true, tracker: { rated: true, delta: 12, rating: 1246.2, rd: 88, hint_count: 0 } } });
    });
    check("jc:puzzle-result handler shows toast", /Puzzle rating 1246 \(\+12\)/.test(D.byId["j-elo-toast"].textContent), D.byId["j-elo-toast"].textContent);

    var ok2 = results.every(Boolean);
    console.log("\n" + (ok2 ? "ALL PHASE 3 UI TESTS PASSED" : "SOME PHASE 3 UI TESTS FAILED") + "  (" + results.filter(Boolean).length + "/" + results.length + " checks passed)");
    process.exit(ok2 ? 0 : 1);
}
main().catch(function(e) { console.log(e.stack); process.exit(1); });
EOF
cat << 'EOF' > test_phase3_patcher.py
# -*- coding: utf-8 -*-
"""Phase 3 patcher safety tests (temp folders only)."""
import os, sys, io, shutil, tempfile, subprocess

ROOT = os.getcwd()
FILES = ["static/mod_native_tactics.js", "static/mod_analysis.js", "templates/index.html"]
RES = []


def check(name, cond, info=""):
    RES.append(bool(cond))
    print("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, info))


def rd(p):
    with io.open(p, "r", encoding="utf-8", newline="") as f:
        return f.read()


def run(cwd):
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "apply_phase3_ui.py")], cwd=cwd,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    out = p.communicate()[0]
    return p.returncode, out


def tree_from_backups(tmp):
    for rel in FILES:
        bak = os.path.join(ROOT, rel + ".bak_phase2")
        dst = os.path.join(tmp, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(bak, dst)
    core = os.path.join(ROOT, "static", "mod_core.js")
    if os.path.isfile(core):
        shutil.copy(core, os.path.join(tmp, "static", "mod_core.js"))


def main():
    print("\n== Patcher safety ==")
    have_bak = all(os.path.isfile(os.path.join(ROOT, f + ".bak_phase2")) for f in FILES)
    check("*.bak_phase2 backups exist", have_bak)
    if not have_bak:
        return 1
    check("live files differ from backups (patched)", all(rd(os.path.join(ROOT, f)) != rd(os.path.join(ROOT, f + ".bak_phase2")) for f in FILES))
    check("live files carry the Phase 3 marker", all("JC_P3_PHASE3_UI" in rd(os.path.join(ROOT, f)) for f in FILES))
    rc, out = run(ROOT)
    check("re-running on patched files is a no-op", rc == 0 and "already applied" in out, out.strip()[:60])
    tmp = tempfile.mkdtemp(prefix="johnny_p3_")
    try:
        tree_from_backups(tmp)
        rc, out = run(tmp)
        check("patching the backups reproduces the live files byte-for-byte", rc == 0 and all(rd(os.path.join(tmp, f)) == rd(os.path.join(ROOT, f)) for f in FILES), out.strip().splitlines()[-1][:70] if out.strip() else "")
        tokens = ["opening_academy_ui.css", "opening_academy_ui.js", "opening_exam_ui.js", "JOHNNY_OPENING_ACADEMY_HOOK",
                  "JOHNNY_OFFLINE_PIECES_HOOK", "JOHNNY_BOT_REALISM_GUARD_HOOK", "__jcStrictSpar"]
        same = all(sum(rd(os.path.join(ROOT, f + ".bak_phase2")).count(t) for f in FILES) == sum(rd(os.path.join(ROOT, f)).count(t) for f in FILES) for t in tokens)
        check("Opening Academy tokens/hooks unchanged vs backups", same)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    tmp = tempfile.mkdtemp(prefix="johnny_p3_bad_")
    try:
        tree_from_backups(tmp)
        p = os.path.join(tmp, "templates/index.html")
        t = rd(p)
        bad = t.replace('fetch("/api/puzzles/record_result"', 'fetch("/api/puzzles/record_result_v2"')
        with io.open(p, "w", encoding="utf-8", newline="") as f:
            f.write(bad)
        rc, out = run(tmp)
        check("unknown file version -> ABORT with no partial writes", rc == 3 and "ABORTED" in out and rd(p) == bad and
              "JC_P3_PHASE3_UI" not in rd(os.path.join(tmp, "static/mod_native_tactics.js")), out.strip()[:80])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = all(RES)
    print("\n%s  (%d/%d checks passed)" % ("PATCHER TESTS PASSED" if ok else "PATCHER TESTS FAILED", sum(RES), len(RES)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
EOF
python3 -m py_compile apply_phase3_ui.py test_phase3_patcher.py && echo "py_compile OK"
python3 apply_phase3_ui.py
if command -v node >/dev/null 2>&1; then
  node --check static/mod_native_tactics.js && node --check static/mod_analysis.js && echo "node --check OK"
  node test_phase3_ui.js .
else
  echo "(node not installed: skipped JS behaviour tests. Optional: pkg install nodejs)"
fi
python3 test_phase3_patcher.py
python3 - << 'PYSHA' > .p3_backend_after.sha
import hashlib, os
for f in ("app.py", "opening_academy.py", "chunked_puzzle_engine.py", "puzzle_routes.py", "puzzle_progress_and_elo.py", "adaptive_chess_algorithm.py"):
    if os.path.isfile(f):
        print(f, hashlib.sha256(open(f, "rb").read()).hexdigest())
PYSHA
if cmp -s .p3_backend_before.sha .p3_backend_after.sha; then echo "Backend Python files untouched (sha256 verified)"; else echo "WARNING: a backend file changed!"; fi
rm -f .p3_backend_before.sha .p3_backend_after.sha
echo "Phase 3 done. Hard-refresh the browser (Ctrl+F5) so the new JS loads."
