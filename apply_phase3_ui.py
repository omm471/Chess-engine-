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
