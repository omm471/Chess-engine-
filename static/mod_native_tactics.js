(function() {
    "use strict";
    /* JC_P3_PHASE3_UI */

    // Protect real match auto-save (chess_active_match) while Tactics Mode is active
    var _origSetItem = Storage.prototype.setItem;
    Storage.prototype.setItem = function(key, val) {
        if (this === window.localStorage && key === "chess_active_match" && document.body && document.body.classList.contains("jc-tactics-active")) {
            return; // Never overwrite real match with a puzzle position!
        }
        var out = _origSetItem.apply(this, arguments);
        if (this === window.localStorage && key === "chess_player_elo" && !window.matchEnded) {
            var picked = parseInt(val, 10);
            if (isFinite(picked) && picked >= 400 && picked <= 3000) {
                try {
                    _origSetItem.call(window.localStorage, "jc_puzzle_rating_cache", String(picked));
                    _origSetItem.call(window.localStorage, "jc_tactics_user_elo", String(picked));
                } catch (e) {}
                if (typeof tacticsState !== "undefined") {
                    tacticsState.userRating = picked;
                    tacticsState.userElo = picked;
                    tacticsState.targetRating = picked;
                    tacticsState.rd = 250;
                    tacticsState.provisional = true;
                }
                try {
                    fetch("/api/puzzles/config", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ rating: picked })
                    }).then(function() { if (typeof syncBadges === "function") syncBadges(); }).catch(function() {});
                } catch (e) {}
            }
        }
        return out;
    };

    // PUZZLE rating only: Glicko-2 value cached from the server. NEVER the main-game Elo.
    function detectPlayerCareerElo() {
        var cached = parseInt(localStorage.getItem("jc_puzzle_rating_cache") || "0", 10);
        if (cached >= 400 && cached <= 3500) return cached;
        var legacy = parseInt(localStorage.getItem("jc_tactics_user_elo") || "0", 10);
        if (legacy >= 400 && legacy <= 3500) return legacy;
        var mainElo = parseInt(localStorage.getItem("chess_player_elo") || "0", 10);
        if (mainElo >= 400 && mainElo <= 3500) return mainElo;
        return 400;
    }

    function getTacticsLang() {
        return localStorage.getItem("jc_tactics_lang") || "en";
    }

    var _tacticsEvalSessionOn = false;
    try { localStorage.setItem("jc_tactics_eval_bar", "off"); } catch (e) {}
    function isTacticsEvalEnabled() {
        return _tacticsEvalSessionOn === true;
    }

    var savedRatingPref = "auto"; // legacy fixed-target pref retired: the server owns the Glicko-2 rating
    var initialElo = detectPlayerCareerElo();

    var tacticsState = {
        active: false,
        freeAnalysis: false,
        mode: "rated",
        theme: "",
        ratingPref: savedRatingPref,
        targetRating: (savedRatingPref === "auto") ? initialElo : parseInt(savedRatingPref, 10),
        userElo: initialElo,
        streak: parseInt(localStorage.getItem("jc_tactics_streak") || "0", 10),
        bundleTotal: 0,
        bundleMode: "starter_pack",
        rushActive: false,
        rushScore: 0,
        rushSecondsLeft: 180,
        rushTimerId: null,
        setupTimerId: null,
        savedMatch: null,
        currentPuzzle: null,
        sessionStack: [],
        sessionIdx: -1,
        userRating: initialElo,
        rd: 250,
        provisional: true,
        tier: "",
        band: "",
        ratedPractice: (localStorage.getItem("jc_tac_rated_practice") === "1"),
        servedMode: "rated",
        lastPlan: null,
        noMatch: false
    };

    /* JC_P3_HELPERS_BEGIN (JC_P3_PHASE3_UI) */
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
        if (t.stays_in_review) parts.push("🔁 stays in review (solve cleanly next time)"); else if (t.review_event === "queued") parts.push("🔁 added to review (+1)"); else if (t.review_event === "requeued") parts.push("🔁 stays in review");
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
        if (window.activePuzzle && window.activePuzzle.id && m !== "daily") {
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
        if (document.body) document.body.classList.toggle("jc-daily-mode", tacticsState.mode === "daily");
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

    function todayKey() {
        var d = new Date();
        return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
    }

    function apiStepIndex(userStep) {
        return userStep * 2 + 1;
    }

    function pauseMatchClock() {
        try {
            if (typeof timerInterval !== "undefined" && timerInterval) {
                clearInterval(timerInterval);
                window.timerInterval = null;
            }
            if (typeof window.stopTimer === "function") window.stopTimer();
            window.timerStarted = true;
        } catch (e) {}
    }

    function playNativeMoveSnd(moveObj) {
        try {
            if (typeof playSoundForMove === "function") {
                playSoundForMove(moveObj);
                return;
            }
            if (typeof playSnd === "function") {
                var st = (typeof detectMoveSoundType === "function" && typeof game !== "undefined")
                    ? detectMoveSoundType(game, moveObj)
                    : (moveObj && moveObj.captured ? "capture" : "move");
                playSnd(st);
            }
        } catch (e) {}
    }

    function playNativeEffect(kind) {
        try {
            if (typeof playSnd === "function") playSnd(kind);
            else if (typeof playSound === "function") playSound(kind);
        } catch (e) {}
    }

    function playPuzzleSolvedRewardChime() {
        try {
            var AudioCtx = window.AudioContext || window.webkitAudioContext;
            if (!AudioCtx) return;
            var ctx = new AudioCtx();
            var notes = [523.25, 659.25, 783.99]; // Soft C5 -> E5 -> G5 major triad reward chime
            notes.forEach(function(freq, idx) {
                var osc = ctx.createOscillator();
                var gain = ctx.createGain();
                osc.type = "triangle";
                var t0 = ctx.currentTime + idx * 0.08;
                osc.frequency.setValueAtTime(freq, t0);
                gain.gain.setValueAtTime(0.001, t0);
                gain.gain.linearRampToValueAtTime(0.08, t0 + 0.02);
                gain.gain.exponentialRampToValueAtTime(0.001, t0 + 0.24);
                osc.connect(gain);
                gain.connect(ctx.destination);
                osc.start(t0);
                osc.stop(t0 + 0.25);
            });
        } catch (e) {}
    }

    function clearAllPremovesSafe() {
        try {
            if (Array.isArray(window.premoveQueue)) window.premoveQueue.length = 0;
            if (typeof premoveQueue !== "undefined" && Array.isArray(premoveQueue)) premoveQueue.length = 0;
            if (typeof window.clearPremoves === "function") window.clearPremoves();
            if (typeof window.cancelPremoves === "function") window.cancelPremoves();
            window.premoveSource = null;
        } catch (e) {}
        var sqs = document.querySelectorAll(".premove-sq");
        for (var i = 0; i < sqs.length; i++) sqs[i].classList.remove("premove-sq");
        var badges = document.querySelectorAll(".premove-step-badge");
        for (var j = 0; j < badges.length; j++) badges[j].remove();
    }

    function clearTacticsVisuals() {
        clearAllPremovesSafe();
        var svg = document.getElementById("arrow-overlay");
        if (svg) svg.innerHTML = "";
    }

    function sqToCenter320(sq) {
        var isFlipped = (typeof window.currentBoardOrientation !== "undefined" && window.currentBoardOrientation === "b");
        var file = sq.toLowerCase().charCodeAt(0) - 97;
        var rank = parseInt(sq[1], 10) - 1;
        var col = isFlipped ? (7 - file) : file;
        var row = isFlipped ? rank : (7 - rank);
        return { x: col * 40 + 20, y: row * 40 + 20, col: col, row: row };
    }

    // Chess.com-style clean green circular ★ badge on destination square (no harsh square box)
    function flashBestMoveBadge(toSq) {
        if (!toSq || toSq.length < 2) return;
        var svg = document.getElementById("arrow-overlay");
        if (!svg) return;
        var p = sqToCenter320(toSq);
        var bx = p.col * 40 + 31;
        var by = p.row * 40 + 9;
        svg.setAttribute("viewBox", "0 0 320 320");
        svg.innerHTML =
            '<circle cx="' + bx + '" cy="' + by + '" r="8.5" fill="#81b64c" />' +
            '<text x="' + bx + '" y="' + (by + 3.5) + '" text-anchor="middle" fill="#fff" font-size="10.5" font-weight="900">★</text>';
        setTimeout(function() {
            if (window.activePuzzle && window.activePuzzle.isRunning) {
                var s = document.getElementById("arrow-overlay");
                if (s && s.innerHTML.indexOf("★") !== -1) s.innerHTML = "";
            }
        }, 950);
    }

    function highlightOriginSquare(sq) {
        if (!sq || sq.length < 2) return;
        var svg = document.getElementById("arrow-overlay");
        if (!svg) return;
        var p = sqToCenter320(sq);
        svg.setAttribute("viewBox", "0 0 320 320");
        svg.innerHTML =
            '<rect x="' + (p.col * 40 + 2) + '" y="' + (p.row * 40 + 2) + '" width="36" height="36" rx="5" ' +
            'fill="rgba(240, 193, 92, 0.28)" stroke="#f0c15c" stroke-width="3.5" />';
    }

    function drawTacticsArrow(fromSq, toSq) { if (typeof window.jcDrawSleekThinArrow === 'function') { window.jcDrawSleekThinArrow(fromSq, toSq, 'rgba(255, 170, 0, 0.90)'); return; }
        if (!fromSq || !toSq || fromSq.length < 2 || toSq.length < 2) return;
        var svg = document.getElementById("arrow-overlay");
        if (!svg) return;
        var p1 = sqToCenter320(fromSq);
        var p2 = sqToCenter320(toSq);
        var dx = p2.x - p1.x;
        var dy = p2.y - p1.y;
        var angle = Math.atan2(dy, dx);
        var len = Math.hypot(dx, dy);
        var endX = p1.x + Math.max(8, len - 10) * Math.cos(angle);
        var endY = p1.y + Math.max(8, len - 10) * Math.sin(angle);

        svg.setAttribute("viewBox", "0 0 320 320");
        svg.innerHTML =
            '<defs>' +
            '  <marker id="jc-tac-arrowhead" markerWidth="5" markerHeight="5" refX="3.2" refY="2.5" orient="auto">' +
            '    <polygon points="0 0, 5 2.5, 0 5" fill="#81b64c" />' +
            '  </marker>' +
            '</defs>' +
            '<circle cx="' + p1.x + '" cy="' + p1.y + '" r="6" fill="rgba(129, 182, 76, 0.85)" />' +
            '<line x1="' + p1.x + '" y1="' + p1.y + '" x2="' + endX + '" y2="' + endY + '" ' +
            '  stroke="rgba(129, 182, 76, 0.94)" stroke-width="5.2" stroke-linecap="round" ' +
            '  marker-end="url(#jc-tac-arrowhead)" />';
    }

    var _evalReqSeq = 0;
    function applyEvalToBar(sc, txt) {
        if (typeof window.jcSmoothSetEvalBar === 'function') { window.jcSmoothSetEvalBar(sc, txt, false); return; }
        var fill = document.getElementById("eval-fill");
        var wrap = document.getElementById("eval-wrapper");
        var botTxt = document.getElementById("eval-text-bottom");
        var topTxt = document.getElementById("eval-text-top");
        var pct = Math.max(3, Math.min(97, Number(sc)));
        var _rawT = String(txt || "0.0").trim().replace(/^[+-]/, "");
        if (_rawT === "0.0" || _rawT === "0.00") { txt = "0.0"; }
        else if (pct > 50.5) { txt = "+" + _rawT; }
        else if (pct < 49.5) { txt = "-" + _rawT; }
        if (fill) {
            var isHoriz = wrap && (wrap.clientWidth > wrap.clientHeight * 2);
            if (isHoriz) {
                fill.style.width = pct + "%";
                fill.style.height = "100%";
            } else {
                fill.style.height = pct + "%";
            }
        }
        if (botTxt) botTxt.textContent = (sc >= 50) ? (txt || "0.0") : "";
        if (topTxt) topTxt.textContent = (sc < 50) ? (txt || "0.0") : "";
        var hFill = document.getElementById("jc-h-eval-fill");
        var hLeft = document.getElementById("jc-h-eval-left");
        var hRight = document.getElementById("jc-h-eval-right");
        if (hFill) {
            hFill.style.width = pct + "%";
            if (hLeft && hRight) {
                hLeft.textContent = (sc >= 50) ? (txt || "0.0") : "";
                hRight.textContent = (sc < 50) ? (txt || "0.0") : "";
            }
        }
    }

    function updateOptionalEvalBar(forceEvenIfHidden, onDone) {
        if (!tacticsState.active || typeof game === "undefined") return;
        if (!forceEvenIfHidden && !isTacticsEvalEnabled()) return;
        var fenNow = game.fen();
        var mySeq = ++_evalReqSeq;
        var bodyStr = "fen=" + encodeURIComponent(fenNow) + "&depth=12&time=0.30&mpv2=0";
        fetch("/eval", {
            method: "POST",
            headers: { "Content-Type": "application/x-www-form-urlencoded" },
            body: bodyStr
        })
        .then(function(r) { return r.json(); })
        .then(function(data) {
            if (mySeq !== _evalReqSeq || !tacticsState.active || !data) return;
            var sc = (data.score !== undefined) ? Number(data.score) : 50;
            var txt = data.text || "0.0";
            if (isTacticsEvalEnabled()) applyEvalToBar(sc, txt);
            if (typeof onDone === "function") onDone(data);
        })
        .catch(function() {});
    }

    function tagClutterElements() {
        var bars = document.querySelectorAll(".timer-bar");
        for (var i = 0; i < bars.length; i++) {
            if (!bars[i].classList.contains("bottom-player-bar")) {
                bars[i].classList.add("jc-tac-hide");
            }
        }
        var allEls = document.querySelectorAll("div, button");
        for (var j = 0; j < allEls.length; j++) {
            var el = allEls[j];
            if (el.closest && (el.closest("#jc-tac-top-header") || el.closest("#jc-native-tactics-bar") || el.closest("#sidebar-drawer") || el.closest(".modal-overlay"))) continue;
            var idCls = ((el.id || "") + " " + (el.className || "")).toLowerCase();
            var oc = el.getAttribute("onclick") || "";
            if (
                oc.indexOf("openOpening") !== -1 ||
                oc.indexOf("OpeningPreview") !== -1 ||
                /opening|coach-reason|coach-banner|jc-coach|move-coach|classification-banner|acc-banner/.test(idCls)
            ) {
                if (!el.classList.contains("sidebar-nav-item")) {
                    el.classList.add("jc-tac-hide");
                }
            }
            var txtClean = (el.textContent || "").replace(/\s+/g, " ").trim();
            if (txtClean.length > 0 && txtClean.length < 110) {
                if (/^[A-E][0-9]{2}:\s/.test(txtClean) || /White Acc:/i.test(txtClean)) {
                    var node = el;
                    while (node && node.parentElement && node.parentElement !== document.body && node.parentElement.offsetHeight > 0 && node.parentElement.offsetHeight <= 58) {
                        node = node.parentElement;
                    }
                    if (node && !node.closest("#jc-tac-top-header")) {
                        node.classList.add("jc-tac-hide");
                    }
                }
            }
        }
        var oldBadges = document.querySelectorAll(".jc-move-badge, .move-class-badge, .chessis-move-badge");
        for (var k = 0; k < oldBadges.length; k++) {
            oldBadges[k].style.display = "none";
        }
    }

    function applyEvalBarVisibility() {
        var wrap = document.getElementById("eval-wrapper");
        if (isTacticsEvalEnabled()) {
            document.body.classList.add("jc-tactics-show-eval");
            if (wrap) {
                wrap.classList.remove("jc-mg-hide");
                wrap.style.removeProperty("display");
                var p = wrap.parentElement;
                if (p && p.classList) p.classList.remove("jc-mg-hide");
            }
            var fl = document.getElementById("eval-fill");
            if (fl) fl.classList.remove("jc-mg-hide");
            updateOptionalEvalBar(true);
        } else {
            document.body.classList.remove("jc-tactics-show-eval");
            if (wrap && document.body.classList.contains("jc-tactics-active")) {
                wrap.style.setProperty("display", "none", "important");
            }
        }
    }

    function injectStyles() {
        if (document.getElementById("jc-native-tactics-css")) return;
        var st = document.createElement("style");
        st.id = "jc-native-tactics-css";
        st.textContent = [
            /* Hide match clutter in Tactics Mode */
            "body.jc-tactics-active #front-match-bar { display:none !important; }",
            "body.jc-tactics-active #status { display:none !important; }",
            "body.jc-tactics-active .timer-box { display:none !important; }",
            "body.jc-tactics-active #multipv-bar { display:none !important; }",
            "body.jc-tactics-active #chessis-branch-bar { display:none !important; }",
            "body.jc-tactics-active .jc-tac-hide { display:none !important; }",
            "body.jc-tactics-active #chessis-op-title, body.jc-tactics-active #opening-bar, body.jc-tactics-active #opening-preview-modal, body.jc-tactics-active #setting-opening-mode, body.jc-tactics-active #trainer-opening-preview, body.jc-tactics-active #trainer-opening-select { display:none !important; }",
            "body.jc-tactics-active:not(.jc-tactics-show-eval) #eval-wrapper { display:none !important; }",
            "body.jc-tactics-active .bottom-player-bar { display:none !important; }",

            /* TOP HEADER BAR (Chess.com / Lichess clean top strip right above the board) */
            "#jc-tac-top-header { display:none; width:100%; max-width:520px; margin:0 auto 6px auto; background:#1c1b18; border:1px solid #32302b; border-radius:8px; padding:7px 10px; box-sizing:border-box; }",
            "body.jc-tactics-active #jc-tac-top-header { display:block !important; }",
            ".jc-top-row { display:flex; justify-content:space-between; align-items:center; gap:6px; }",
            ".jc-top-left { display:flex; align-items:center; gap:6px; flex-wrap:wrap; }",
            ".jc-top-title { color:#fff; font-size:12.5px; font-weight:800; letter-spacing:0.2px; }",
            ".jc-pill { background:#262421; border:1px solid #3c3934; color:#e6e6e6; padding:2px 7px; border-radius:10px; font-size:10.5px; font-weight:700; }",
            ".jc-pill.gold { background:#2b2415; border-color:#f0c15c; color:#f0c15c; }",
            ".jc-pill.green { background:#1e2b18; border-color:#81b64c; color:#a4e066; }",
            ".jc-top-actions { display:flex; align-items:center; gap:5px; }",
            ".jc-icon-btn { background:#282622; border:1px solid #403d38; color:#e0e0e0; height:28px; padding:0 8px; border-radius:6px; font-size:12px; font-weight:700; cursor:pointer; display:inline-flex; align-items:center; justify-content:center; }",
            ".jc-icon-btn.exit { background:#361e1e; border-color:#ca3431; color:#ff9494; }",
            "#jc-tac-filter-drawer { display:none; grid-template-columns:1fr 1fr; gap:6px; margin-top:7px; padding-top:7px; border-top:1px solid #2d2b27; }",
            "#jc-tac-filter-drawer.open { display:grid; }",
            "#jc-tac-filter-drawer select { width:100%; background:#141311; border:1px solid #3c3934; color:#fff; padding:6px 7px; border-radius:5px; font-size:11px; }",
            ".jc-drawer-toggles { grid-column:span 2; display:grid; grid-template-columns:1fr 1fr; gap:6px; margin-top:2px; }",
            ".jc-mini-toggle { display:flex; align-items:center; justify-content:space-between; background:#141311; border:1px solid #3c3934; border-radius:5px; padding:6px 8px; font-size:11px; font-weight:700; color:#e6e6e6; cursor:pointer; }",
            ".jc-mini-toggle input { width:15px; height:15px; accent-color:#81b64c; cursor:pointer; margin:0; }",

            /* COMPACT BOTTOM BAR (Only 1 status line + 1 clean 4-button action row) */
            "#jc-native-tactics-bar { display:none; background:#1c1b18; border:1px solid #32302b; border-radius:8px; padding:8px 9px; margin-top:5px; width:100%; box-sizing:border-box; }",
            "body.jc-tactics-active #jc-native-tactics-bar { display:block !important; }",
            ".jc-tac-msg { background:#141311; border-left:3px solid #81b64c; color:#f0f0f0; padding:7px 9px; border-radius:5px; font-size:12px; font-weight:600; line-height:1.35; margin-bottom:7px; text-align:left; }",
            ".jc-tac-msg.err { border-left-color:#e63946; color:#ffb3b8; }",
            ".jc-tac-msg.win { border-left-color:#f0c15c; background:#232016; color:#ffe69c; }",
            ".jc-tac-msg.ana { border-left-color:#5c9ded; background:#17202b; color:#cfe5ff; }",
            ".jc-tac-controls { display:grid; grid-template-columns:0.65fr 0.65fr 1.15fr 0.85fr 0.85fr 1.15fr; gap:5px; }",
            ".jc-tac-btn { background:#2b2926; border:1px solid #45423d; color:#fff; padding:9px 4px; border-radius:6px; font-size:11.5px; font-weight:700; cursor:pointer; text-align:center; }",
            ".jc-tac-btn:active { transform:scale(0.97); }",
            ".jc-tac-btn.primary { background:#81b64c; border-color:#81b64c; color:#111; }",
            ".jc-tac-btn.hint { background:#253342; border-color:#5c9ded; color:#9ecbff; }",

            /* MODALS (Solved Popup, Daily Popup, Compact History) */
            "#jc-daily-puzzle-popup, #jc-solved-popup, #jc-history-modal { position:fixed; top:0; right:0; bottom:0; left:0; background:rgba(0,0,0,0.75); z-index:99999; display:none; align-items:center; justify-content:center; padding:14px; }",
            ".jc-modal-card { background:#1e1d1a; border:1px solid #81b64c; border-radius:12px; max-width:390px; width:100%; padding:15px; box-shadow:0 12px 32px rgba(0,0,0,0.75); text-align:left; color:#fff; max-height:84vh; overflow-y:auto; }",
            ".jc-modal-head { display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; }",
            ".jc-modal-close { background:#2c2a26; border:1px solid #444; color:#ccc; width:30px; height:30px; border-radius:50%; font-size:15px; line-height:1; padding:0; display:inline-flex; align-items:center; justify-content:center; cursor:pointer; flex-shrink:0; }",
            "body.jc-tactics-active .jc-move-badge, body.jc-tactics-active .move-class-badge, body.jc-tactics-active #coach-reasoning-banner, body.jc-tactics-active .coach-reasoning-banner, body.jc-tactics-active #live-opening-bar, body.jc-tactics-active #opening-pill-bar { display:none !important; }",

            /* ULTRA-COMPACT HISTORY LIST ROWS */
            ".jc-hist-row { display:flex; align-items:center; justify-content:space-between; gap:8px; background:#161512; border:1px solid #2d2b28; border-radius:6px; padding:7px 9px; margin-bottom:5px; cursor:pointer; }",
            ".jc-hist-row:hover { border-color:#81b64c; background:#1d2119; }",
            ".jc-hist-info { flex:1; min-width:0; }",
            ".jc-hist-l1 { font-size:11.5px; font-weight:700; color:#f0c15c; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }",
            ".jc-hist-l2 { font-size:10px; color:#9a9a9a; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; margin-top:1px; }",
            ".jc-hist-btns { display:flex; gap:4px; flex-shrink:0; }",
            ".jc-mini-btn { background:#282622; border:1px solid #403d38; color:#ddd; padding:4px 6px; border-radius:4px; font-size:10px; font-weight:700; cursor:pointer; }",
            ".jc-pill.prov { border-style:dashed; }",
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
            ".jc-drawer-note { grid-column:span 2; font-size:10px; color:#8a8a8a; line-height:1.35; }"
        ].join("\n");
        document.head.appendChild(st);
    }

    function buildTacticsUI() {
        injectStyles();
        tagClutterElements();

        // 1. TOP TACTICS HEADER right above the board container
        if (!document.getElementById("jc-tac-top-header")) {
            var boardWrap = document.querySelector(".board-wrapper");
            var targetParent = boardWrap && boardWrap.parentNode ? boardWrap.parentNode : null;
            if (targetParent && targetParent.parentNode) {
                var topBar = document.createElement("div");
                topBar.id = "jc-tac-top-header";
                topBar.innerHTML = [
                    '<div class="jc-top-row">',
                    '  <div class="jc-top-left">',
                    '    <span class="jc-top-title">🧩 Puzzles</span>',
                    '    <span class="jc-pill gold" id="jc-tac-rating-pill">★ --</span>',
                    '    <span class="jc-pill green" id="jc-tac-elo-pill">🏆 ' + tacticsState.userElo + '</span>',
                    '    <span class="jc-pill" id="jc-tac-streak-pill">🔥 0</span>',
                    '  </div>',
                    '  <div class="jc-top-actions">',
                    '    <button type="button" class="jc-icon-btn" onclick="openPuzzleHistoryModal()" title="Solved History">📜</button>',
                    '    <button type="button" class="jc-icon-btn" onclick="toggleTacticsFilterDrawer()" title="Mode & Rating">⚙</button>',
                    '    <button type="button" class="jc-icon-btn exit" onclick="exitNativeTacticsMode()" title="Exit Tactics">✕</button>',
                    '  </div>',
                    '</div>',
                    '<div id="jc-tac-filter-drawer">',
                    '  <select id="jc-tac-mode-select" onchange="onNativeTacticsFilterChange()">',
                    '    <option value="rated">🎯 Rated Tactics</option>',
                    '    <option value="daily">📅 Daily Puzzle</option>',
                    '    <option value="rush_3m">⚡ Puzzle Rush (3m)</option>',
                    '    <option value="theme:mateIn1">👑 Mate in 1</option>',
                    '    <option value="theme:mateIn2">⚔️ Mate in 2</option>',
                    '    <option value="theme:fork">🍴 Fork Tactics</option>',
                    '    <option value="theme:pin">📌 Pin &amp; Skewer</option>',
                    '    <option value="theme:sacrifice">🔥 Sacrifice</option>',
                    '    <option value="theme:endgame">🏁 Endgame</option>',
                    '  </select>',
                    '  <select id="jc-tac-tier-select" onchange="onNativeTacticsManualChange()" title="Manual tier (leave on Auto tier to let the Brain pick)">',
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
                    '  <select id="jc-tac-rating-select" onchange="onNativeTacticsRatingChange()" title="Choosing a fixed level RESETS your puzzle rating to it (provisional)">',
                    '    <option value="auto">⚡ Auto (' + tacticsState.userElo + ' Elo)</option>',
                    '    <option value="400">400 Elo (Beginner)</option>',
                    '    <option value="800">800 Elo (Casual)</option>',
                    '    <option value="1200">1200 Elo (Club)</option>',
                    '    <option value="1600">1600 Elo (Tournament)</option>',
                    '    <option value="2000">2000 Elo (Expert)</option>',
                    '    <option value="2400">2400+ Elo (Master/GM)</option>',
                    '  </select>',
                    '  <div class="jc-drawer-toggles">',
                    '    <label class="jc-mini-toggle"><span>📊 Eval Bar</span><input type="checkbox" id="jc-drawer-eval-chk" onchange="onTacticsEvalBarToggle(this)"></label>',
                    '    <label class="jc-mini-toggle"><span>🔍 Coach Analysis</span><input type="checkbox" id="jc-drawer-analysis-chk" onchange="onTacticsDrawerAnalysisToggle(this)"></label>',
                    '  </div>',
                    '</div>'
                ].join("");
                targetParent.parentNode.insertBefore(topBar, targetParent);
            }
        }

        // 2. COMPACT BOTTOM ACTION BAR (only 1 status strip + 4 clean buttons)
        var anchor = document.getElementById("front-match-bar");
        if (anchor && !document.getElementById("jc-native-tactics-bar")) {
            var bar = document.createElement("div");
            bar.id = "jc-native-tactics-bar";
            bar.innerHTML = [
                '<div class="jc-tac-msg" id="jc-tac-coach-msg">Loading puzzle...</div>',
                '<div class="jc-tac-controls">',
                '  <button type="button" class="jc-tac-btn" id="jc-tac-back-btn" onclick="if(typeof goBackward===\'function\')goBackward();" title="Previous Move">◀</button>',
                '  <button type="button" class="jc-tac-btn" id="jc-tac-fwd-btn" onclick="if(typeof goForward===\'function\')goForward();" title="Next Move">▶</button>',
                '  <button type="button" class="jc-tac-btn hint" id="jc-tac-hint-btn" onclick="requestHint()">💡 Hint 1/3</button>',
                '  <button type="button" class="jc-tac-btn" onclick="retryCurrentPuzzle()">↺ Retry</button>',
                '  <button type="button" class="jc-tac-btn" id="jc-tac-mid-btn" onclick="skipNativePuzzle()">⏭ Skip</button>',
                '  <button type="button" class="jc-tac-btn primary" id="jc-tac-next-btn" onclick="fetchNextNativePuzzle(true)">Next →</button>',
                '</div>'
            ].join("");
            anchor.parentNode.insertBefore(bar, anchor.nextSibling);
        }

        // 3. CLEAN SOLVED POPUP (Closing with X unlocks Free Analysis!)
        if (!document.getElementById("jc-solved-popup")) {
            var sp = document.createElement("div");
            sp.id = "jc-solved-popup";
            sp.innerHTML = [
                '<div class="jc-modal-card">',
                '  <div class="jc-modal-head">',
                '    <div>',
                '      <div style="color:#f0c15c;font-size:10.5px;font-weight:800;text-transform:uppercase;">★ Tactics Solved</div>',
                '      <div style="font-size:17px;font-weight:800;margin-top:2px;" id="jc-solved-title">Brilliant Solution!</div>',
                '    </div>',
                '    <button type="button" class="jc-modal-close" onclick="closeSolvedPopup(true)" title="Close & Free Explore">✕</button>',
                '  </div>',
                '  <div style="font-size:11.5px;color:#cfcfcf;margin-bottom:8px;" id="jc-solved-meta">Rating: -- • Level: --</div>',
                '  <div style="background:#141311;border-left:3px solid #81b64c;padding:7px 9px;border-radius:5px;font-size:12px;color:#eaeaea;margin-bottom:12px;" id="jc-solved-note"></div>',
                '  <div style="display:grid;grid-template-columns:1fr 1fr;gap:7px;">',
                '    <button type="button" class="jc-tac-btn primary" style="grid-column:span 2;padding:10px;" onclick="closeSolvedPopup(false); fetchNextNativePuzzle(false);">Next Puzzle →</button>',
                '    <button type="button" class="jc-tac-btn hint" style="padding:9px;" onclick="closeSolvedPopup(true);">🔍 Analyze Position</button>',
                '    <button type="button" class="jc-tac-btn" style="padding:9px;" onclick="closeSolvedPopup(false); loadPreviousSessionPuzzle();">◀ Previous</button>',
                '    <button type="button" class="jc-tac-btn" style="padding:8px;" onclick="closeSolvedPopup(false); retryCurrentPuzzle();">↺ Retry</button>',
                '    <button type="button" class="jc-tac-btn" style="padding:8px;" onclick="closeSolvedPopup(false); openPuzzleHistoryModal();">📜 History</button>',
                '  </div>',
                '</div>'
            ].join("");
            document.body.appendChild(sp);
        }

        // 4. ULTRA-COMPACT HISTORY MODAL
        if (!document.getElementById("jc-history-modal")) {
            var hm = document.createElement("div");
            hm.id = "jc-history-modal";
            hm.innerHTML = [
                '<div class="jc-modal-card" style="max-width:410px;">',
                '  <div class="jc-modal-head">',
                '    <div>',
                '      <div style="color:#81b64c;font-size:10px;font-weight:800;text-transform:uppercase;">📜 Permanent Tracker</div>',
                '      <div style="font-size:15.5px;font-weight:800;margin-top:1px;" id="jc-history-title">Solved Puzzles</div>',
                '    </div>',
                '    <button type="button" class="jc-modal-close" onclick="closePuzzleHistoryModal()">✕</button>',
                '  </div>',
                '  <div style="font-size:10.5px;color:#888;margin-bottom:8px;">Tap any row to open on board for Free Analysis</div>',
                '  <div id="jc-history-list" style="font-size:12px;color:#ccc;">Loading...</div>',
                '</div>'
            ].join("");
            document.body.appendChild(hm);
        }

        // 5. DAILY PUZZLE POPUP
        if (!document.getElementById("jc-daily-puzzle-popup")) {
            var pop = document.createElement("div");
            pop.id = "jc-daily-puzzle-popup";
            pop.innerHTML = [
                '<div class="jc-modal-card">',
                '  <div class="jc-modal-head">',
                '    <div>',
                '      <div style="color:#81b64c;font-size:10.5px;font-weight:800;text-transform:uppercase;">📅 Daily Tactics Challenge</div>',
                '      <div style="font-size:16px;font-weight:800;margin-top:2px;" id="jc-daily-date-label">Today\'s Puzzle Ready</div>',
                '    </div>',
                '    <button type="button" class="jc-modal-close" onclick="dismissDailyPuzzlePopup()" title="Close">✕</button>',
                '  </div>',
                '  <div style="font-size:12px;color:#cfcfcf;line-height:1.45;margin-bottom:12px;">',
                '    Today\'s Daily Puzzle is ready on your main Johnny Chess board with sound, move trails, and 3-step smart hints.',
                '  </div>',
                '  <div style="display:flex;gap:8px;">',
                '    <button type="button" class="jc-tac-btn primary" style="flex:2;padding:9px;" onclick="acceptDailyPuzzlePopup()">▶ Solve Now</button>',
                '    <button type="button" class="jc-tac-btn" style="flex:1;padding:9px;" onclick="dismissDailyPuzzlePopup()">Close</button>',
                '  </div>',
                '</div>'
            ].join("");
            document.body.appendChild(pop);
        }
    }

    window.toggleTacticsFilterDrawer = function() {
        var d = document.getElementById("jc-tac-filter-drawer");
        if (d) d.classList.toggle("open");
    };

    function setCoachMsg(text, kind) {
        var el = document.getElementById("jc-tac-coach-msg");
        if (el) {
            el.textContent = text;
            el.className = "jc-tac-msg" + (kind ? " " + kind : "");
        }
    }

    function updateHintButtonLabel() {
        var btn = document.getElementById("jc-tac-hint-btn");
        if (!btn) return;
        if (tacticsState.freeAnalysis) {
            btn.textContent = "💡 Engine";
            return;
        }
        var lvl = (window.activePuzzle && window.activePuzzle.hintLevel) ? window.activePuzzle.hintLevel : 0;
        var nextLvl = Math.min(3, lvl + 1);
        btn.textContent = (nextLvl === 1) ? "💡 Hint 1/3" : ((nextLvl === 2) ? "💡 Piece 2/3" : "💡 Arrow 3/3");
    }

    function updateMidButton() {
        var mid = document.getElementById("jc-tac-mid-btn");
        if (!mid) return;
        if (tacticsState.freeAnalysis) {
            mid.textContent = "⇄ Flip";
            mid.onclick = function() { if (typeof flipBoardUI === "function") flipBoardUI(); };
        } else {
            mid.textContent = "⏭ Skip";
            mid.onclick = function() { window.skipNativePuzzle(); };
        }
    }

    function syncBadges() {
        var liveElo = detectPlayerCareerElo();
        if (tacticsState.ratingPref === "auto") {
            tacticsState.userElo = liveElo;
            tacticsState.targetRating = Math.min(2800, Math.max(400, liveElo));
        }
        var rEl = document.getElementById("jc-tac-rating-pill");
        var eEl = document.getElementById("jc-tac-elo-pill");
        var sEl = document.getElementById("jc-tac-streak-pill");
        if (rEl && tacticsState.currentPuzzle) {
            rEl.textContent = "★ " + (tacticsState.currentPuzzle.rating || tacticsState.targetRating);
        }
        if (eEl) {
            eEl.textContent = ratingPillText(tacticsState.userRating, tacticsState.rd, tacticsState.provisional);
            eEl.title = "Glicko-2 puzzle rating " + Math.round(tacticsState.userRating) + " ± " + Math.round(tacticsState.rd) +
                (tacticsState.provisional ? " (provisional: still calibrating)" : " (established)");
            eEl.className = "jc-pill green" + (tacticsState.provisional ? " prov" : "");
        }
        if (sEl) {
            sEl.textContent = tacticsState.rushActive
                ? ("⚡ " + tacticsState.rushScore + " (" + tacticsState.rushSecondsLeft + "s)")
                : ("🔥 " + tacticsState.streak);
        }
        var rSel = document.getElementById("jc-tac-rating-select");
        if (rSel) {
            if (rSel.options[0]) rSel.options[0].text = "⚡ Auto (Glicko " + liveElo + ")";
            rSel.value = tacticsState.ratingPref;
        }
        var setRating = document.getElementById("setting-tactics-rating");
        if (setRating) {
            if (setRating.options[0] && setRating.options[0].value === "auto") {
                setRating.options[0].text = "Auto (Glicko " + liveElo + ")";
            }
            setRating.value = tacticsState.ratingPref;
        }
        var langSel = document.getElementById("setting-tactics-lang");
        if (langSel) langSel.value = getTacticsLang();
        var evalChk = document.getElementById("setting-tactics-eval-bar");
        if (evalChk) evalChk.checked = isTacticsEvalEnabled();
        var dEval = document.getElementById("jc-drawer-eval-chk");
        if (dEval) dEval.checked = isTacticsEvalEnabled();
        var dAna = document.getElementById("jc-drawer-analysis-chk");
        if (dAna) dAna.checked = !!tacticsState.freeAnalysis;

        syncManualControls();
        updateHintButtonLabel();
        updateMidButton();
    }

    // Glicko-2 puzzle rating is OWNED BY THE SERVER. Only an explicit user choice re-seeds it;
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

    function refreshDashboardInfo() {
        fetch("/api/puzzles/dashboard")
            .then(function(r) { return r.json(); })
            .then(function(data) {
                if (data && data.profile && data.profile.streak !== undefined) {
                    tacticsState.streak = data.profile.streak;
                }
                if (data && data.profile) applyRatingFromServer(data.profile);
                if (data && data.source) {
                    tacticsState.bundleMode = data.source.mode || "starter_pack";
                    tacticsState.bundleTotal = data.source.total_puzzles || 0;
                    var badge = document.getElementById("setting-tactics-db-status");
                    if (badge) {
                        badge.textContent = (tacticsState.bundleMode === "full_bundle")
                            ? ("Connected: " + tacticsState.bundleTotal.toLocaleString() + " Puzzles (RAM Buffer Active)")
                            : (data.source.extracting ? "Extracting 59.3L Bundle..." : "Starter Pack (2,000 Puzzles)");
                    }
                }
                syncBadges();
            })
            .catch(function() {});
    }

    function loadPuzzleOnNativeBoard(pzData, pushToStack) {
        if (!pzData || typeof game === "undefined") return;
        if (tacticsState.setupTimerId) {
            clearTimeout(tacticsState.setupTimerId);
            tacticsState.setupTimerId = null;
        }
        tacticsState.freeAnalysis = false;
        _tacticsEvalSessionOn = false;
        try { localStorage.setItem("jc_tactics_eval_bar", "off"); } catch (e) {}
        document.body.classList.remove("jc-tactics-show-eval");
        tacticsState.currentPuzzle = pzData;
        if (pushToStack !== false) {
            tacticsState.sessionStack = tacticsState.sessionStack.slice(0, tacticsState.sessionIdx + 1);
            tacticsState.sessionStack.push(pzData);
            tacticsState.sessionIdx = tacticsState.sessionStack.length - 1;
        }

        pauseMatchClock();
        tagClutterElements();
        clearTacticsVisuals();
        if (typeof clearCustomAnnotations === "function") clearCustomAnnotations();

        var fenInitial = pzData.fen_initial || "";
        var fenAfter = pzData.fen_after_setup || pzData.fen || "";
        var setupUci = pzData.setup_move || "";
        var playerSide = (pzData.player_color === "black") ? "b" : "w";

        window.playerColor = playerSide;
        window.currentBoardOrientation = playerSide;
        window.gameMode = "pvb";
        if (typeof isAnalysisBranchMode !== "undefined") window.isAnalysisBranchMode = false;

        var themeList = Array.isArray(pzData.themes)
            ? pzData.themes
            : String(pzData.themes || pzData.theme || "Tactics").split(/[,\s]+/).filter(Boolean);

        function finalizeReadyState() {
            var sideToMove = game.turn();
            window.playerColor = sideToMove;
            window.currentBoardOrientation = sideToMove;
            window.activePuzzle = {
                id: pzData.puzzle_id || pzData.id || "PZ",
                rating: pzData.rating || tacticsState.targetRating,
                theme: themeList.join(", ") || "Tactics",
                initialFen: game.fen(),
                initialHistory: window.gameHistory.slice(),
                userStep: 0,
                totalUserMoves: parseInt(pzData.total_user_moves || "1", 10),
                isRunning: true,
                usedHint: false,
                hintLevel: 0,
                firstAttempt: true,
                busy: false,
                startedAt: Date.now(),
                hiddenMs: 0
            };
            if (typeof renderBoard === "function") renderBoard();
            syncBadges();
            updateOptionalEvalBar();

            var turnLabel = (sideToMove === "w") ? "White to move" : "Black to move";
            var setupNote = pzData.setup_move_san ? (" • Opp: " + pzData.setup_move_san) : "";
            setCoachMsg("🧩 " + turnLabel + setupNote + " • " + (themeList[0] || "Tactics"), "");
        }

        game.reset();
        if (fenInitial && setupUci && setupUci.length >= 4 && game.load(fenInitial)) {
            window.gameHistory = [{
                fen: game.fen(),
                move: null,
                moveObj: null,
                soundType: "move",
                evalScore: 50.0,
                evalText: "0.0",
                cp: 0
            }];
            window.historyIndex = 0;
            window.activePuzzle = { id: pzData.puzzle_id || "PZ", isRunning: true, busy: true, hintLevel: 0 };
            if (typeof renderBoard === "function") renderBoard();
            syncBadges();
            setCoachMsg("👀 Watch opponent's move...", "");

            tacticsState.setupTimerId = setTimeout(function() {
                tacticsState.setupTimerId = null;
                if (!tacticsState.active) return;
                var sFrom = setupUci.slice(0, 2);
                var sTo = setupUci.slice(2, 4);
                var sPromo = setupUci.length > 4 ? setupUci[4] : undefined;
                var setupMoveObj = game.move({ from: sFrom, to: sTo, promotion: sPromo });
                if (setupMoveObj) {
                    window.gameHistory.push({
                        fen: game.fen(),
                        move: { from: setupMoveObj.from, to: setupMoveObj.to },
                        moveObj: setupMoveObj,
                        soundType: setupMoveObj.captured ? "capture" : "move",
                        evalScore: 50.0,
                        evalText: "0.0",
                        cp: 0
                    });
                    window.historyIndex = 1;
                    playNativeMoveSnd(setupMoveObj);
                } else if (fenAfter) {
                    game.load(fenAfter);
                }
                finalizeReadyState();
            }, 1200);
        } else {
            game.load(fenAfter || fenInitial);
            window.gameHistory = [{
                fen: game.fen(),
                move: null,
                moveObj: null,
                soundType: "move",
                evalScore: 50.0,
                evalText: "0.0",
                cp: 0
            }];
            window.historyIndex = 0;
            finalizeReadyState();
        }
    }

    function openSolvedPopup(pz, res) {
        var pop = document.getElementById("jc-solved-popup");
        if (!pop) return;
        var titleEl = document.getElementById("jc-solved-title");
        var metaEl = document.getElementById("jc-solved-meta");
        var noteEl = document.getElementById("jc-solved-note");
        var lvl = (res && res.level) || (pz.rating >= 2200 ? "Grandmaster" : (pz.rating >= 1800 ? "Expert" : "Club"));
        if (titleEl) titleEl.textContent = (String(pz.theme || "").toLowerCase().indexOf("sacrifice") !== -1) ? "Brilliant Sacrifice! ‼" : "Puzzle Solved! ★";
        if (metaEl) metaEl.textContent = "Rating: " + pz.rating + " Elo • " + lvl + " • #" + pz.id;
        if (noteEl) noteEl.textContent = ((res && res.feedback) || ("Solved cleanly (" + pz.theme + ")")) + ratingNote(res, true);
        pop.style.display = "flex";
    }

    // Closing popup with X (unlockFree=true) immediately gives user full freedom to move White & Black!
    window.closeSolvedPopup = function(unlockFree) {
        var pop = document.getElementById("jc-solved-popup");
        if (pop) pop.style.display = "none";
        if (unlockFree) {
            window.enterTacticsFreeAnalysis();
        }
    };

    window.enterTacticsFreeAnalysis = function() {
        tacticsState.freeAnalysis = true;
        if (window.activePuzzle) window.activePuzzle.isRunning = false;
        window.isAnalysisBranchMode = true;
        window.gameMode = "pvp"; // unlocks BOTH White & Black pieces!
        clearTacticsVisuals();
        syncBadges();
        setCoachMsg("🔍 Free Analysis — move White & Black freely (tap ↺ Retry or Next → anytime).", "ana");
        updateOptionalEvalBar();
    };

    window.loadPreviousSessionPuzzle = function() {
        if (tacticsState.sessionIdx > 0) {
            tacticsState.sessionIdx--;
            loadPuzzleOnNativeBoard(tacticsState.sessionStack[tacticsState.sessionIdx], false);
        } else {
            window.openPuzzleHistoryModal();
        }
    };

    // Native board move intercept
    window.checkPuzzlePlayerMove = function(userMoveUci) {
        if (tacticsState.freeAnalysis) {
            updateOptionalEvalBar();
            return false; // full freedom for both sides!
        }
        if (!window.activePuzzle || !window.activePuzzle.isRunning) return false;
        pauseMatchClock();
        var pz = window.activePuzzle;

        if (pz.busy) {
            game.undo();
            if (window.gameHistory && window.gameHistory.length > 1) {
                window.gameHistory.pop();
                window.historyIndex = window.gameHistory.length - 1;
            }
            if (typeof renderBoard === "function") renderBoard();
            return true;
        }

        // Play single clean move/capture/check sound (avoid double game-end on checkmate)
        if (window.gameHistory && window.gameHistory.length > 0) {
            var lastRec = window.gameHistory[window.gameHistory.length - 1];
            if (lastRec && lastRec.moveObj) {
                if (typeof game !== "undefined" && game.in_checkmate && game.in_checkmate()) {
                    // Checkmate sound will play ONCE on validation below
                } else {
                    playNativeMoveSnd(lastRec.moveObj);
                }
            }
        }
        pz.busy = true;
        clearTacticsVisuals();
        setCoachMsg("Checking move...", "");

        fetch("/api/puzzles/validate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                puzzle_id: pz.id,
                step_index: apiStepIndex(pz.userStep),
                move_uci: userMoveUci,
                mode: tacticsState.servedMode || tacticsState.mode,
                lang: getTacticsLang(),
                used_hint: !!pz.usedHint,
                first_attempt: !!pz.firstAttempt,
                time_sec: elapsedPuzzleSeconds(pz)
            })
        })
        .then(function(r) { return r.json(); })
        .then(function(res) {
            pz.busy = false;
            if (res && res.profile && res.profile.streak !== undefined) {
                tacticsState.streak = res.profile.streak;
                localStorage.setItem("jc_tactics_streak", String(tacticsState.streak));
            }
            handleValidateRating(res, pz);   // /validate already recorded this outcome ONCE (no /record_result)
            syncBadges();
            updateOptionalEvalBar();

            if (res && res.correct === true) {
                pz.userStep++;
                pz.hintLevel = 0;
                updateHintButtonLabel();
                var toSq = userMoveUci.slice(2, 4);
                flashBestMoveBadge(toSq);

                var isSolved = !!(res.solved === true || pz.userStep >= pz.totalUserMoves);
                var coachNote = (res.feedback || "★ Best move!") + ratingNote(res, false);

                if (isSolved) {
                    pz.isRunning = false;
                    if (tacticsState.rushActive) {
                        tacticsState.rushScore++;
                        syncBadges();
                        setCoachMsg("⚡ Rush +1! Loading next...", "win");
                        playPuzzleSolvedRewardChime();
                        setTimeout(function() { window.fetchNextNativePuzzle(false); }, 500);
                    } else {
                        setCoachMsg("🏆 " + coachNote, "win");
                        if (typeof game !== "undefined" && game.in_checkmate && game.in_checkmate()) { playNativeEffect("game-end"); } else { playPuzzleSolvedRewardChime(); }
                        setTimeout(function() { openSolvedPopup(pz, res); }, 420);
                    }
                    return;
                }

                setCoachMsg(coachNote, "");
                var oppUci = res.reply_move || "";
                if (oppUci && oppUci.length >= 4) {
                    pz.busy = true;
                    setTimeout(function() {
                        pz.busy = false;
                        if (!window.activePuzzle || !window.activePuzzle.isRunning) return;
                        var from = oppUci.slice(0, 2);
                        var to = oppUci.slice(2, 4);
                        var promo = oppUci.length > 4 ? oppUci[4] : undefined;
                        var mObj = game.move({ from: from, to: to, promotion: promo });
                        if (mObj) {
                            window.gameHistory.push({
                                fen: game.fen(),
                                move: { from: mObj.from, to: mObj.to },
                                moveObj: mObj,
                                soundType: mObj.captured ? "capture" : "move",
                                evalScore: 50.0,
                                evalText: "0.0",
                                cp: 0
                            });
                            window.historyIndex = window.gameHistory.length - 1;
                            if (typeof renderBoard === "function") renderBoard();
                            playNativeMoveSnd(mObj);
                            updateOptionalEvalBar();
                            setCoachMsg("✓ Opponent played " + mObj.san + " — your turn!", "");
                        }
                    }, 480);
                }
            } else {
                pz.firstAttempt = false;
                var errNote = ((res && (res.feedback || res.error)) || "✘ Not the best move! Try again or tap 💡 Hint.") + ratingNote(res, false);
                setTimeout(function() {
                    game.undo();
                    if (window.gameHistory && window.gameHistory.length > 1) {
                        window.gameHistory.pop();
                        window.historyIndex = window.gameHistory.length - 1;
                    }
                    if (typeof renderBoard === "function") renderBoard();
                    playNativeEffect("illegal");
                    setCoachMsg(errNote, "err");
                }, 220);
            }
        })
        .catch(function() {
            pz.busy = false;
            game.undo();
            if (window.gameHistory && window.gameHistory.length > 1) {
                window.gameHistory.pop();
                window.historyIndex = window.gameHistory.length - 1;
            }
            if (typeof renderBoard === "function") renderBoard();
            setCoachMsg("Server connection error — try again.", "err");
        });

        return true;
    };

    window.retryCurrentPuzzle = function() {
        var pz = window.activePuzzle;
        if (!pz || !pz.initialFen || typeof game === "undefined") return;
        tacticsState.freeAnalysis = false;
        window.isAnalysisBranchMode = false;
        window.gameMode = "pvb";

        clearTacticsVisuals();
        game.reset();
        game.load(pz.initialFen);
        window.gameHistory = (pz.initialHistory && pz.initialHistory.length)
            ? pz.initialHistory.slice()
            : [{ fen: game.fen(), move: null, moveObj: null, soundType: "move", evalScore: 50.0, evalText: "0.0", cp: 0 }];
        window.historyIndex = window.gameHistory.length - 1;
        pz.userStep = 0;
        pz.hintLevel = 0;
        pz.isRunning = true;
        pz.busy = false;
        syncBadges();
        if (typeof renderBoard === "function") renderBoard();
        updateOptionalEvalBar();
        setCoachMsg("↺ Puzzle restarted! Find the best move.", "");
    };

    // 3-Step Progressive Smart Hint (or Stockfish engine hint in Free Analysis)
    var _origHint = window.requestHint;
    window.requestHint = function() {
        if (window.activePuzzle && window.activePuzzle.isRunning && !tacticsState.freeAnalysis) {
            var pz = window.activePuzzle;
            if (pz.busy) return;
            pz.usedHint = true;
            pz.hintLevel = Math.min(3, (pz.hintLevel || 0) + 1);
            updateHintButtonLabel();

            fetch("/api/puzzles/hint", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    puzzle_id: pz.id,
                    step_index: apiStepIndex(pz.userStep),
                    level: pz.hintLevel,
                    lang: getTacticsLang()
                })
            })
            .then(function(r) { return r.json(); })
            .then(function(res) {
                if (!res || !res.ok) {
                    setCoachMsg("Hint unavailable for this step.", "err");
                    return;
                }
                if (res.level === 2 && res.from_sq) {
                    highlightOriginSquare(res.from_sq);
                } else if (res.level >= 3 && res.from_sq && res.to_sq) {
                    drawTacticsArrow(res.from_sq, res.to_sq);
                }
                setCoachMsg("💡 " + (res.hint || "Look for a forcing move."), "");
            })
            .catch(function() {
                setCoachMsg("Could not fetch hint.", "err");
            });
            return;
        }
        // In Tactics Free Analysis, run live Stockfish /deep_eval directly for arrow + eval!
        if (tacticsState.active && tacticsState.freeAnalysis && typeof game !== "undefined") {
            setCoachMsg("⚙️ Stockfish analyzing position...", "ana");
            updateOptionalEvalBar(true, function(data) {
                var uci = (data && data.best_uci) ? String(data.best_uci).trim() : "";
                var san = (data && data.best_san) ? data.best_san : uci;
                var evTxt = (data && data.text) ? data.text : "0.0";
                if (uci.length >= 4) {
                    drawTacticsArrow(uci.slice(0, 2), uci.slice(2, 4));
                    setCoachMsg("💡 Engine Best: " + san + " (" + evTxt + ")", "ana");
                } else {
                    setCoachMsg("💡 Eval: " + evTxt + " (No legal moves)", "ana");
                }
            });
            return;
        }
        if (typeof _origHint === "function") _origHint();
    };

    // Ultra-Compact Permanent Puzzle History Modal (tap row to load on board!)
    window.openPuzzleHistoryModal = function() {
        buildTacticsUI();
        var hm = document.getElementById("jc-history-modal");
        var list = document.getElementById("jc-history-list");
        var title = document.getElementById("jc-history-title");
        if (!hm || !list) return;
        hm.style.display = "flex";
        list.innerHTML = "Loading...";

        fetch("/api/puzzles/history")
            .then(function(r) { return r.json(); })
            .then(function(data) {
                var items = (data && data.history) || [];
                if (title) title.textContent = "Solved Puzzles (" + items.length + ")";
                if (!items.length) {
                    list.innerHTML = '<div style="padding:14px;text-align:center;color:#999;">No solved puzzles yet. Solve one to start tracking!</div>';
                    return;
                }
                window._jcHistCache = items;
                var html = "";
                for (var i = 0; i < items.length; i++) {
                    var it = items[i];
                    var firstTheme = String(it.themes || "tactics").split(/\s+/)[0];
                    html +=
                        '<div class="jc-hist-row" onclick="loadHistoryItemOnBoard(' + i + ')">' +
                        '  <div class="jc-hist-info">' +
                        '    <div class="jc-hist-l1">★ ' + it.rating + ' • ' + it.level + ' <span style="color:#81b64c;font-weight:600;">(' + firstTheme + ')</span></div>' +
                        '    <div class="jc-hist-l2">#' + it.puzzle_id + ' • ' + (it.solved_at || "") + '</div>' +
                        '  </div>' +
                        '  <div class="jc-hist-btns" onclick="event.stopPropagation()">' +
                        '    <button type="button" class="jc-mini-btn" onclick="copyHistoryField(' + i + ', \'pgn\')">PGN</button>' +
                        '    <button type="button" class="jc-mini-btn" onclick="copyHistoryField(' + i + ', \'fen_after_setup\')">FEN</button>' +
                        '  </div>' +
                        '</div>';
                }
                list.innerHTML = html;
            })
            .catch(function() {
                list.innerHTML = "Failed to load history.";
            });
    };

    window.closePuzzleHistoryModal = function() {
        var hm = document.getElementById("jc-history-modal");
        if (hm) hm.style.display = "none";
    };

    window.loadHistoryItemOnBoard = function(idx) {
        var it = window._jcHistCache && window._jcHistCache[idx];
        if (!it || typeof game === "undefined") return;
        window.closePuzzleHistoryModal();
        if (!tacticsState.active) {
            tacticsState.active = true;
            document.body.classList.add("jc-tactics-active");
            applyEvalBarVisibility();
        }
        pauseMatchClock();
        clearTacticsVisuals();
        if (typeof clearCustomAnnotations === "function") clearCustomAnnotations();

        var startFen = it.fen_initial || it.fen_after_setup;
        game.reset();
        game.load(startFen);

        var hist = [{
            fen: game.fen(),
            move: null,
            moveObj: null,
            soundType: "move",
            evalScore: 50.0,
            evalText: "0.0",
            cp: 0
        }];

        // Replay full PGN moves so <, >, Play navigation works!
        var pgnText = String(it.pgn || "").replace(/\[[^\]]*\]/g, " ").replace(/\{[^}]*\}/g, " ");
        var tokens = pgnText.split(/\s+/).filter(function(t) {
            return t && !/^\d+\.+$/.test(t) && !/^(1-0|0-1|1\/2-1\/2|\*)$/.test(t);
        });
        for (var m = 0; m < tokens.length; m++) {
            var mvObj = null;
            try { mvObj = game.move(tokens[m], { sloppy: true }); } catch (e) {}
            if (!mvObj) break;
            hist.push({
                fen: game.fen(),
                move: { from: mvObj.from, to: mvObj.to },
                moveObj: mvObj,
                soundType: mvObj.captured ? "capture" : "move",
                evalScore: 50.0,
                evalText: "0.0",
                cp: 0
            });
        }

        // Jump right after opponent's setup move (index 1) so user can play or step forward/backward
        var startIdx = hist.length > 1 ? 1 : 0;
        game.load(hist[startIdx].fen);
        window.gameHistory = hist;
        window.historyIndex = startIdx;
        window.playerColor = game.turn();
        window.currentBoardOrientation = game.turn();
        window.isBotThinking = false;
        window.selectedSquare = null;
        window.currentLegalMoves = [];

        tacticsState.currentPuzzle = {
            puzzle_id: it.puzzle_id,
            rating: it.rating,
            themes: it.themes,
            fen_initial: it.fen_initial,
            fen_after_setup: it.fen_after_setup
        };
        window.activePuzzle = {
            id: it.puzzle_id,
            rating: it.rating,
            theme: it.themes || "Tactics",
            initialFen: hist[startIdx].fen,
            initialHistory: hist.slice(0, startIdx + 1),
            isRunning: false,
            busy: false,
            hintLevel: 0
        };

        if (typeof renderBoard === "function") renderBoard();
        window.enterTacticsFreeAnalysis();
        setCoachMsg("📜 #" + it.puzzle_id + " (" + it.rating + " Elo • " + it.level + ") — Free Analysis & < > Replay ready!", "ana");
    };

    window.copyHistoryField = function(idx, field) {
        var it = window._jcHistCache && window._jcHistCache[idx];
        if (!it) return;
        var val = it[field] || "";
        function legacyCopy(txt) {
            try {
                var ta = document.createElement("textarea");
                ta.value = txt;
                ta.style.position = "fixed";
                ta.style.opacity = "0";
                document.body.appendChild(ta);
                ta.select();
                var ok = document.execCommand("copy");
                document.body.removeChild(ta);
                if (ok) {
                    setCoachMsg("📋 Copied " + (field === "pgn" ? "PGN" : "FEN") + " for #" + it.puzzle_id, "");
                    return;
                }
            } catch (e) {}
            prompt("Copy " + (field === "pgn" ? "PGN" : "FEN") + ":", txt);
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(val).then(function() {
                setCoachMsg("📋 Copied " + (field === "pgn" ? "PGN" : "FEN") + " for #" + it.puzzle_id, "");
            }).catch(function() { legacyCopy(val); });
        } else {
            legacyCopy(val);
        }
    };

    window.fetchNextNativePuzzle = function(advanceIfUnsolved) {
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

    window.skipNativePuzzle = function() {
        var curId = (window.activePuzzle && window.activePuzzle.id) ? window.activePuzzle.id : "";
        tacticsState.streak = 0;
        syncBadges();
        if (curId) {
            fetch("/api/puzzles/skip", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ puzzle_id: curId })
            })
            .then(function() { window.fetchNextNativePuzzle(false); })
            .catch(function() { window.fetchNextNativePuzzle(true); });
        } else {
            window.fetchNextNativePuzzle(true);
        }
    };

    window.onNativeTacticsFilterChange = function() {
        var sel = document.getElementById("jc-tac-mode-select");
        if (!sel) return;
        var val = sel.value;
        if (tacticsState.rushTimerId) {
            clearInterval(tacticsState.rushTimerId);
            tacticsState.rushTimerId = null;
        }
        tacticsState.rushActive = false;

        if (val.indexOf("theme:") === 0) {
            tacticsState.mode = "theme";
            tacticsState.theme = val.slice(6);
        } else if (val === "rush_3m") {
            tacticsState.mode = "rush_3m";
            tacticsState.theme = "";
            tacticsState.rushActive = true;
            tacticsState.rushScore = 0;
            tacticsState.rushSecondsLeft = 180;
            tacticsState.rushTimerId = setInterval(function() {
                tacticsState.rushSecondsLeft--;
                syncBadges();
                if (tacticsState.rushSecondsLeft <= 0) {
                    clearInterval(tacticsState.rushTimerId);
                    tacticsState.rushTimerId = null;
                    tacticsState.rushActive = false;
                    if (window.activePuzzle) window.activePuzzle.isRunning = false;
                    setCoachMsg("⏱ Time Up! Puzzle Rush Score: " + tacticsState.rushScore, "win");
                }
            }, 1000);
        } else {
            tacticsState.mode = val;
            tacticsState.theme = "";
        }
        var drawer = document.getElementById("jc-tac-filter-drawer");
        if (drawer) drawer.classList.remove("open");
        window.fetchNextNativePuzzle(false);
    };

    window.onNativeTacticsRatingChange = function(overridePref) {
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

    window.onTacticsLangChange = function(sel) {
        localStorage.setItem("jc_tactics_lang", sel.value || "en");
    };

    window.onTacticsEvalBarToggle = function(chk) {
        _tacticsEvalSessionOn = !!(chk && chk.checked);
        try { localStorage.setItem("jc_tactics_eval_bar", _tacticsEvalSessionOn ? "on" : "off"); } catch (e) {}
        applyEvalBarVisibility();
        syncBadges();
    };

    window.onTacticsDrawerAnalysisToggle = function(chk) {
        if (chk.checked) {
            window.enterTacticsFreeAnalysis();
        } else {
            window.retryCurrentPuzzle();
        }
        syncBadges();
    };

    window.enterNativeTacticsMode = function(opts) {
        buildTacticsUI();
        pauseMatchClock();
        if (!tacticsState.active && typeof game !== "undefined") {
            tacticsState.savedMatch = {
                fen: game.fen(),
                history: (window.gameHistory || []).slice(),
                idx: window.historyIndex || 0,
                playerColor: window.playerColor || "w",
                gameMode: window.gameMode || "pvb"
            };
        }
        if (typeof window.cancelProgressiveEval === "function") window.cancelProgressiveEval();
        if (window._activeEvalXhr && window._activeEvalXhr.abort) { try { window._activeEvalXhr.abort(); } catch (e) {} }
        tacticsState.active = true;
        tacticsState.freeAnalysis = false;
        var nextMode = (opts && opts.mode) ? opts.mode : "rated";
        document.body.classList.add("jc-tactics-active");
        if (nextMode === "daily") document.body.classList.add("jc-daily-mode");
        applyEvalToBar(50, "0.0");
        applyEvalBarVisibility();
        tacticsState.mode = nextMode;
        tacticsState.theme = (opts && opts.theme) ? opts.theme : "";
        if (nextMode !== "daily") {
            document.body.classList.remove("jc-daily-mode");
        }
        var sel = document.getElementById("jc-tac-mode-select");
        if (sel) sel.value = nextMode;
        syncBadges();
        refreshDashboardInfo();
        pushRatingToBackend(function() {
            window.fetchNextNativePuzzle(false);
        });
    };

    window.exitNativeTacticsMode = function(skipRestore) {
        tacticsState.active = false;
        tacticsState.freeAnalysis = false;
        tacticsState.mode = "rated";
        tacticsState.theme = "";
        document.body.classList.remove("jc-tactics-active");
        var _ew = document.getElementById("eval-wrapper"); if (_ew) _ew.style.removeProperty("display");
        document.body.classList.remove("jc-daily-mode");
        if (tacticsState.setupTimerId) {
            clearTimeout(tacticsState.setupTimerId);
            tacticsState.setupTimerId = null;
        }
        if (tacticsState.rushTimerId) {
            clearInterval(tacticsState.rushTimerId);
            tacticsState.rushTimerId = null;
        }
        tacticsState.rushActive = false;
        window.activePuzzle = null;
        window.isAnalysisBranchMode = false;
        clearTacticsVisuals();

        if (!skipRestore && tacticsState.savedMatch && typeof game !== "undefined") {
            game.load(tacticsState.savedMatch.fen);
            window.gameHistory = tacticsState.savedMatch.history;
            window.historyIndex = tacticsState.savedMatch.idx;
            window.playerColor = tacticsState.savedMatch.playerColor;
            window.gameMode = tacticsState.savedMatch.gameMode || "pvb";
            window.currentBoardOrientation = window.playerColor;
            if (typeof renderBoard === "function") renderBoard();
        }
    };

    window.showDailyPuzzlePopup = function(forceShow) {
        buildTacticsUI();
        var enabled = localStorage.getItem("jc_auto_daily_popup") !== "off";
        if (!forceShow && !enabled) return;
        var today = todayKey();
        var seen = localStorage.getItem("jc_daily_puzzle_seen_date");
        if (!forceShow && seen === today) return;

        var lbl = document.getElementById("jc-daily-date-label");
        if (lbl) lbl.textContent = "Daily Puzzle • " + today;
        var pop = document.getElementById("jc-daily-puzzle-popup");
        if (pop) pop.style.display = "flex";
    };

    window.dismissDailyPuzzlePopup = function() {
        localStorage.setItem("jc_daily_puzzle_seen_date", todayKey());
        var pop = document.getElementById("jc-daily-puzzle-popup");
        if (pop) pop.style.display = "none";
    };

    window.acceptDailyPuzzlePopup = function() {
        localStorage.setItem("jc_daily_puzzle_seen_date", todayKey());
        var pop = document.getElementById("jc-daily-puzzle-popup");
        if (pop) pop.style.display = "none";
        if (typeof closeModal === "function") closeModal("settings-modal");
        window.enterNativeTacticsMode({ mode: "daily" });
    };

    window.toggleAutoDailyPuzzleSetting = function(chk) {
        localStorage.setItem("jc_auto_daily_popup", chk.checked ? "on" : "off");
    };

    document.addEventListener("DOMContentLoaded", function() {
        buildTacticsUI();
        syncBadges();
        applyEvalBarVisibility();
        pushRatingToBackend(refreshDashboardInfo);

        var autoChk = document.getElementById("setting-auto-daily-puzzle");
        if (autoChk) autoChk.checked = (localStorage.getItem("jc_auto_daily_popup") !== "off");

        if (window.location.search.indexOf("tactics=1") !== -1) {
            setTimeout(function() { window.enterNativeTacticsMode(); }, 450);
        } else {
            setTimeout(function() { window.showDailyPuzzlePopup(false); }, 1400);
        }

        var lastCheckedDay = todayKey();
        setInterval(function() {
            var nowDay = todayKey();
            if (nowDay !== lastCheckedDay) {
                lastCheckedDay = nowDay;
                window.showDailyPuzzlePopup(false);
            }
        }, 60000);
    });

    // Prevent normal-game move badges & coach banner from overlapping Tactics Mode
    window.addEventListener("load", function() {
        if (typeof window.renderBoardMoveBadge === "function") {
            var _origBadge = window.renderBoardMoveBadge;
            window.renderBoardMoveBadge = function() {
                if (document.body.classList.contains("jc-tactics-active")) return;
                return _origBadge.apply(this, arguments);
            };
        }
        if (typeof window.updateCoachReasoningBanner === "function") {
            var _origCoach = window.updateCoachReasoningBanner;
            window.updateCoachReasoningBanner = function() {
                if (document.body.classList.contains("jc-tactics-active")) return;
                return _origCoach.apply(this, arguments);
            };
        }

        // Keep dynamically updated opening bar hidden while Tactics Mode is active
        var _tagT = null;  // JC_P4_PHASE4: debounce - tagClutterElements walks every div/button
        var obs = new MutationObserver(function() {
            if (_tagT) return;
            _tagT = setTimeout(function() {
                _tagT = null;
                if (document.body.classList.contains("jc-tactics-active")) {
                    tagClutterElements();
                }
            }, 220);
        });
        obs.observe(document.body, { childList: true, subtree: true });

        // Handle Android/Browser Back button cleanly for open modals
        window.addEventListener("popstate", function() {
            var opModal = document.getElementById("chessis-op-preview-modal");
            if (opModal && opModal.style.display !== "none" && typeof closeOpeningPreviewModal === "function") {
                closeOpeningPreviewModal();
                return;
            }
            var hist = document.getElementById("jc-history-modal");
            if (hist && hist.style.display === "flex") { window.closePuzzleHistoryModal(); return; }
            var solved = document.getElementById("jc-solved-popup");
            if (solved && solved.style.display === "flex") { window.closeSolvedPopup(true); return; }
            var daily = document.getElementById("jc-daily-puzzle-popup");
            if (daily && daily.style.display === "flex") { window.dismissDailyPuzzlePopup(); return; }
        });
    });

    // Hook startGame, backdrop-click-to-close, and clean Puzzle PGN export
    window.addEventListener("load", function() {
        // A) Starting ANY new match immediately exits Tactics Mode cleanly
        if (typeof window.startGame === "function" && !window.startGame._jcTacWrapped) {
            var _origStartGame = window.startGame;
            window.startGame = function() {
                if (tacticsState.active || document.body.classList.contains("jc-tactics-active") || window.activePuzzle) {
                    window.exitNativeTacticsMode(true);
                }
                return _origStartGame.apply(this, arguments);
            };
            window.startGame._jcTacWrapped = true;
        }

        // B) Clean Puzzle PGN inside Share Modal (replaces "Ana" with actual Puzzle ID & Rating)
        if (typeof window.openShareModal === "function" && !window.openShareModal._jcTacWrapped) {
            var _origShare = window.openShareModal;
            window.openShareModal = function() {
                var out = _origShare.apply(this, arguments);
                if (tacticsState.active && tacticsState.currentPuzzle) {
                    setTimeout(function() {
                        var pz = tacticsState.currentPuzzle;
                        var pid = pz.puzzle_id || pz.id || "Tactics";
                        var rat = pz.rating || tacticsState.targetRating || 1200;
                        var boxes = document.querySelectorAll("#share-pgn-box, #share-pgn-text, #pgn-box, #share-modal textarea");
                        for (var i = 0; i < boxes.length; i++) {
                            var val = boxes[i].value || "";
                            if (val) {
                                val = val.replace(/\[Event "[^"]*"\]/, '[Event "Johnny Chess Puzzle #' + pid + '"]');
                                val = val.replace(/\[Black "[^"]*"\]/, '[Black "Tactics Puzzle (' + rat + ' Elo)"]');
                                val = val.replace(/\[Opening "[^"]*"\]/, '[Opening "Tactics: ' + (Array.isArray(pz.themes) ? pz.themes.join(", ") : (pz.themes || "Puzzle")) + '"]');
                                boxes[i].value = val;
                            }
                        }
                    }, 80);
                }
                return out;
            };
            window.openShareModal._jcTacWrapped = true;
        }
    });

    // C) Tap outside on dark backdrop to close Opening Preview & all modals
    document.addEventListener("click", function(e) {
        var t = e.target;
        if (!t) return;
        if (t.id === "chessis-op-preview-modal" && typeof closeOpeningPreviewModal === "function") {
            closeOpeningPreviewModal();
            return;
        }
        if (t.id === "jc-history-modal") { window.closePuzzleHistoryModal(); return; }
        if (t.id === "jc-solved-popup") { window.closeSolvedPopup(true); return; }
        if (t.id === "jc-daily-puzzle-popup") { window.dismissDailyPuzzlePopup(); return; }
        if (t.classList && t.classList.contains("modal-overlay") && t.id && typeof closeModal === "function") {
            closeModal(t.id);
        }
    });

    // =========================================================================
    // 1. PROMOTION & PIECE OVERLAP GLITCH GUARD (Works in ALL modes & matches!)
    // 2. FREE ANALYSIS / HISTORY LIVE EVAL BAR & MOVE SOUND SYNC
    // =========================================================================
    function sanitizeBoardPiecesDOM() {
        var boardEl = document.getElementById("board");
        if (!boardEl) return;
        // Remove any duplicate piece elements stacked inside the same square
        var squares = boardEl.querySelectorAll("[data-square], .square-55d63, .square");
        for (var i = 0; i < squares.length; i++) {
            var sq = squares[i];
            var pieces = sq.querySelectorAll("img.piece, img[data-piece], .piece-417db, .chess-piece");
            if (pieces.length > 1) {
                for (var j = 0; j < pieces.length - 1; j++) {
                    pieces[j].remove();
                }
            }
        }
        // Clean up any stale flying animation ghosts left behind after promotion/capture
        var ghosts = document.querySelectorAll(".jc-flying-piece, .flying-piece, .piece-ghost, .anim-piece");
        for (var g = 0; g < ghosts.length; g++) {
            if (ghosts[g].dataset && ghosts[g].dataset.jcStamp) {
                if (Date.now() - parseInt(ghosts[g].dataset.jcStamp, 10) > 420) {
                    ghosts[g].remove();
                }
            } else {
                ghosts[g].dataset.jcStamp = String(Date.now());
            }
        }
    }

    var _lastEvalFen = "";
    var _evalDebounceId = null;
    var _lastHistIdx = -1;
    var _promoResyncId = null;

    window.addEventListener("load", function() {
        if (typeof window.renderBoard === "function" && !window.renderBoard._jcPolishWrapped) {
            var _prevRender = window.renderBoard;
            window.renderBoard = function() {
                var out = _prevRender.apply(this, arguments);
                try {
                    sanitizeBoardPiecesDOM();

                    // Force crisp re-sync after any pawn promotion so promoted piece NEVER overlaps!
                    if (window.gameHistory && typeof window.historyIndex === "number") {
                        var rec = window.gameHistory[window.historyIndex];
                        if (rec && rec.moveObj && (rec.moveObj.promotion || (rec.moveObj.flags && rec.moveObj.flags.indexOf("p") !== -1))) {
                            if (_promoResyncId) clearTimeout(_promoResyncId);
                            _promoResyncId = setTimeout(function() {
                                sanitizeBoardPiecesDOM();
                                _prevRender.apply(window, []);
                                sanitizeBoardPiecesDOM();
                            }, 340);
                        }

                        // Let mod_core.js handle normal move sounds cleanly (prevents double-sound echo!)
                        _lastHistIdx = window.historyIndex;
                    }

                    // Keep Live Eval Bar updating smoothly in Free Analysis / History
                    if (tacticsState.active && isTacticsEvalEnabled() && typeof game !== "undefined") {
                        var curFen = game.fen();
                        if (curFen !== _lastEvalFen) {
                            _lastEvalFen = curFen;
                            if (_evalDebounceId) clearTimeout(_evalDebounceId);
                            _evalDebounceId = setTimeout(function() {
                                updateOptionalEvalBar();
                            }, 160);
                        }
                    }
                } catch (e) {}
                return out;
            };
            window.renderBoard._jcPolishWrapped = true;
        }
    });
})();
/* JC_P4_PHASE4 */
