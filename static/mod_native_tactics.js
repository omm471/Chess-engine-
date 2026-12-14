(function() {
    "use strict";

    function detectPlayerCareerElo() {
        var stored = parseInt(localStorage.getItem("career_elo") || "0", 10);
        if (stored >= 400 && stored <= 3500) return stored;
        var pill = document.getElementById("live-player-elo-pill");
        if (pill) {
            var m = (pill.textContent || "").match(/(\d{3,4})/);
            if (m) return parseInt(m[1], 10);
        }
        return 1200;
    }

    function getTacticsLang() {
        return localStorage.getItem("jc_tactics_lang") || "en";
    }

    function isTacticsEvalEnabled() {
        return localStorage.getItem("jc_tactics_eval_bar") === "on";
    }

    var savedRatingPref = localStorage.getItem("jc_tactics_rating_pref") || "auto";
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
        sessionIdx: -1
    };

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

    // Subtle classic chime for correct tactical move (Web Audio fallback)
    function playClassicBestMoveChime() {
        try {
            var AudioCtx = window.AudioContext || window.webkitAudioContext;
            if (!AudioCtx) return;
            var ctx = new AudioCtx();
            var osc = ctx.createOscillator();
            var gain = ctx.createGain();
            osc.type = "triangle";
            osc.frequency.setValueAtTime(660, ctx.currentTime);
            osc.frequency.exponentialRampToValueAtTime(990, ctx.currentTime + 0.11);
            gain.gain.setValueAtTime(0.11, ctx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.18);
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            osc.stop(ctx.currentTime + 0.19);
        } catch (e) {}
    }

    function clearTacticsVisuals() {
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

    // Subtle classic ★ Best Move badge on destination square (no clutter)
    function flashBestMoveBadge(toSq) {
        if (!toSq || toSq.length < 2) return;
        var svg = document.getElementById("arrow-overlay");
        if (!svg) return;
        var p = sqToCenter320(toSq);
        var bx = p.col * 40 + 32;
        var by = p.row * 40 + 8;
        svg.setAttribute("viewBox", "0 0 320 320");
        svg.innerHTML =
            '<rect x="' + (p.col * 40 + 1) + '" y="' + (p.row * 40 + 1) + '" width="38" height="38" rx="3" ' +
            'fill="rgba(129, 182, 76, 0.22)" stroke="#81b64c" stroke-width="2.5" />' +
            '<circle cx="' + bx + '" cy="' + by + '" r="8" fill="#81b64c" stroke="#161512" stroke-width="1.5" />' +
            '<text x="' + bx + '" y="' + (by + 3.5) + '" text-anchor="middle" fill="#fff" font-size="10" font-weight="900">★</text>';
        setTimeout(function() {
            if (window.activePuzzle && window.activePuzzle.isRunning) {
                var s = document.getElementById("arrow-overlay");
                if (s && s.innerHTML.indexOf("★") !== -1) s.innerHTML = "";
            }
        }, 1050);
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

    function drawTacticsArrow(fromSq, toSq) {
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
            '  stroke="rgba(129, 182, 76, 0.94)" stroke-width="7" stroke-linecap="round" ' +
            '  marker-end="url(#jc-tac-arrowhead)" />';
    }

    function updateOptionalEvalBar() {
        if (!tacticsState.active || !isTacticsEvalEnabled() || typeof game === "undefined") return;
        try {
            var ev = (typeof window.computeInstantEvalFromFen === "function")
                ? window.computeInstantEvalFromFen(game.fen())
                : null;
            if (ev) {
                var fill = document.getElementById("eval-fill");
                var botTxt = document.getElementById("eval-text-bottom");
                var topTxt = document.getElementById("eval-text-top");
                var pct = Math.max(3, Math.min(97, Number(ev.score || 50)));
                if (fill) fill.style.height = pct + "%";
                if (botTxt) botTxt.textContent = (ev.score >= 50) ? (ev.text || "0.0") : "";
                if (topTxt) topTxt.textContent = (ev.score < 50) ? (ev.text || "0.0") : "";
            }
        } catch (e) {}
    }

    function tagTopBotBar() {
        var bars = document.querySelectorAll(".timer-bar");
        for (var i = 0; i < bars.length; i++) {
            if (!bars[i].classList.contains("bottom-player-bar")) {
                bars[i].classList.add("jc-tactics-hide-bot");
            }
        }
        var opBars = document.querySelectorAll("#opening-banner, .opening-bar, .opening-banner");
        for (var j = 0; j < opBars.length; j++) {
            opBars[j].classList.add("jc-tactics-hide-bot");
        }
    }

    function applyEvalBarVisibility() {
        if (isTacticsEvalEnabled()) {
            document.body.classList.add("jc-tactics-show-eval");
            updateOptionalEvalBar();
        } else {
            document.body.classList.remove("jc-tactics-show-eval");
        }
    }

    function injectStyles() {
        if (document.getElementById("jc-native-tactics-css")) return;
        var st = document.createElement("style");
        st.id = "jc-native-tactics-css";
        st.textContent = [
            "body.jc-tactics-active #front-match-bar { display:none !important; }",
            "body.jc-tactics-active #status { display:none !important; }",
            "body.jc-tactics-active .timer-box { display:none !important; }",
            "body.jc-tactics-active #multipv-bar { display:none !important; }",
            "body.jc-tactics-active .jc-tactics-hide-bot { display:none !important; }",
            "body.jc-tactics-active:not(.jc-tactics-show-eval) #eval-wrapper { display:none !important; }",
            "#jc-native-tactics-bar { display:none; background:#1c1b18; border:1px solid #383530; border-radius:8px; padding:9px 10px; margin-top:4px; width:100%; box-sizing:border-box; }",
            "body.jc-tactics-active #jc-native-tactics-bar { display:block !important; }",
            ".jc-tac-top { display:flex; justify-content:space-between; align-items:center; gap:6px; margin-bottom:7px; }",
            ".jc-tac-badges { display:flex; flex-wrap:wrap; gap:5px; align-items:center; }",
            ".jc-tac-pill { background:#262421; border:1px solid #3c3934; color:#e6e6e6; padding:3px 7px; border-radius:10px; font-size:10.5px; font-weight:700; }",
            ".jc-tac-pill.green { background:#1e2b18; border-color:#81b64c; color:#a4e066; }",
            ".jc-tac-pill.gold { background:#2b2415; border-color:#f0c15c; color:#f0c15c; }",
            ".jc-tac-msg { background:#161512; border-left:3px solid #81b64c; color:#f0f0f0; padding:7px 9px; border-radius:5px; font-size:12px; font-weight:600; line-height:1.38; margin-bottom:7px; text-align:left; }",
            ".jc-tac-msg.err { border-left-color:#e63946; color:#ffb3b8; }",
            ".jc-tac-msg.win { border-left-color:#f0c15c; background:#232016; color:#ffe69c; }",
            ".jc-tac-controls { display:grid; grid-template-columns:repeat(4, 1fr); gap:5px; }",
            ".jc-tac-btn { background:#2b2926; border:1px solid #45423d; color:#fff; padding:8px 4px; border-radius:6px; font-size:11.5px; font-weight:700; cursor:pointer; text-align:center; }",
            ".jc-tac-btn:active { transform:scale(0.98); }",
            ".jc-tac-btn.primary { background:#81b64c; border-color:#81b64c; color:#111; padding:9px; font-size:12px; }",
            ".jc-tac-btn.hint { background:#253342; border-color:#5c9ded; color:#9ecbff; }",
            ".jc-tac-btn.exit { background:#361e1e; border-color:#ca3431; color:#ff9494; padding:3px 8px; font-size:10.5px; }",
            ".jc-tac-row2 { display:grid; grid-template-columns:1fr 1fr 1.6fr; gap:5px; margin-top:5px; }",
            ".jc-tac-filters { display:grid; grid-template-columns:1fr 1fr; gap:6px; margin-top:7px; }",
            ".jc-tac-filters select { width:100%; background:#161512; border:1px solid #3c3934; color:#fff; padding:6px 7px; border-radius:5px; font-size:11px; }",
            "#jc-tactics-analysis-banner { display:none; background:#1c2530; border:1px solid #5c9ded; border-radius:6px; padding:7px 9px; margin-bottom:7px; justify-content:space-between; align-items:center; gap:8px; font-size:11.5px; color:#cfe5ff; }",
            "#jc-daily-puzzle-popup, #jc-solved-popup, #jc-history-modal { position:fixed; inset:0; background:rgba(0,0,0,0.75); z-index:99999; display:none; align-items:center; justify-content:center; padding:14px; }",
            ".jc-modal-card { background:#1e1d1a; border:1px solid #81b64c; border-radius:12px; max-width:380px; width:100%; padding:16px; box-shadow:0 12px 32px rgba(0,0,0,0.75); text-align:left; color:#fff; max-height:85vh; overflow-y:auto; }",
            ".jc-modal-head { display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; }",
            ".jc-modal-close { background:#2c2a26; border:1px solid #444; color:#ccc; width:28px; height:28px; border-radius:50%; font-size:14px; cursor:pointer; }",
            ".jc-hist-item { background:#161512; border:1px solid #312f2c; border-radius:7px; padding:9px 10px; margin-bottom:8px; }",
            ".jc-hist-meta { display:flex; justify-content:space-between; align-items:center; font-size:11px; margin-bottom:4px; }",
            ".jc-hist-actions { display:flex; gap:5px; margin-top:6px; }"
        ].join("\n");
        document.head.appendChild(st);
    }

    function buildTacticsUI() {
        injectStyles();
        tagTopBotBar();

        var anchor = document.getElementById("front-match-bar");
        if (anchor && !document.getElementById("jc-native-tactics-bar")) {
            var bar = document.createElement("div");
            bar.id = "jc-native-tactics-bar";
            bar.innerHTML = [
                '<div class="jc-tac-top">',
                '  <div class="jc-tac-badges">',
                '    <span class="jc-tac-pill gold" id="jc-tac-rating-pill">★ Puzzle: --</span>',
                '    <span class="jc-tac-pill green" id="jc-tac-elo-pill">🏆 Elo: ' + tacticsState.userElo + '</span>',
                '    <span class="jc-tac-pill" id="jc-tac-streak-pill">🔥 0</span>',
                '    <span class="jc-tac-pill green" id="jc-tac-db-pill">59.3L DB</span>',
                '  </div>',
                '  <div style="display:flex;gap:5px;">',
                '    <button type="button" class="jc-tac-btn" style="padding:3px 7px;font-size:10.5px;" onclick="openPuzzleHistoryModal()">📜 History</button>',
                '    <button type="button" class="jc-tac-btn exit" onclick="exitNativeTacticsMode()">✕ Exit</button>',
                '  </div>',
                '</div>',
                '<div id="jc-tactics-analysis-banner">',
                '  <span>🔍 Free Analysis (White &amp; Black Unlocked)</span>',
                '  <button type="button" class="jc-tac-btn primary" style="padding:4px 8px;font-size:11px;" onclick="exitTacticsFreeAnalysis()">↩ Back to Puzzle</button>',
                '</div>',
                '<div class="jc-tac-msg" id="jc-tac-coach-msg">Loading puzzle...</div>',
                '<div class="jc-tac-controls">',
                '  <button type="button" class="jc-tac-btn hint" id="jc-tac-hint-btn" onclick="requestHint()">💡 Hint 1/3</button>',
                '  <button type="button" class="jc-tac-btn" onclick="retryCurrentPuzzle()">↺ Retry</button>',
                '  <button type="button" class="jc-tac-btn" onclick="flipBoardUI()">⇄ Flip</button>',
                '  <button type="button" class="jc-tac-btn" onclick="skipNativePuzzle()">⏭ Skip</button>',
                '</div>',
                '<div class="jc-tac-row2">',
                '  <button type="button" class="jc-tac-btn" onclick="loadPreviousSessionPuzzle()">◀ Prev</button>',
                '  <button type="button" class="jc-tac-btn" onclick="enterTacticsFreeAnalysis()">🔍 Analyze</button>',
                '  <button type="button" class="jc-tac-btn primary" id="jc-tac-next-btn" onclick="fetchNextNativePuzzle(true)">Next Puzzle →</button>',
                '</div>',
                '<div class="jc-tac-filters">',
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
                '  <select id="jc-tac-rating-select" onchange="onNativeTacticsRatingChange()">',
                '    <option value="auto">⚡ Auto (' + tacticsState.userElo + ' Elo)</option>',
                '    <option value="400">400 Elo (Beginner)</option>',
                '    <option value="800">800 Elo (Casual)</option>',
                '    <option value="1200">1200 Elo (Club)</option>',
                '    <option value="1600">1600 Elo (Tournament)</option>',
                '    <option value="2000">2000 Elo (Expert)</option>',
                '    <option value="2400">2400+ Elo (Master/GM)</option>',
                '  </select>',
                '</div>'
            ].join("");
            anchor.parentNode.insertBefore(bar, anchor.nextSibling);
        }

        if (!document.getElementById("jc-solved-popup")) {
            var sp = document.createElement("div");
            sp.id = "jc-solved-popup";
            sp.innerHTML = [
                '<div class="jc-modal-card">',
                '  <div class="jc-modal-head">',
                '    <div>',
                '      <div style="color:#f0c15c;font-size:11px;font-weight:800;text-transform:uppercase;">★ Tactics Solved</div>',
                '      <div style="font-size:17px;font-weight:800;margin-top:2px;" id="jc-solved-title">Brilliant Solution!</div>',
                '    </div>',
                '    <button type="button" class="jc-modal-close" onclick="closeSolvedPopup()">✕</button>',
                '  </div>',
                '  <div style="font-size:12px;color:#cfcfcf;margin-bottom:10px;" id="jc-solved-meta">Rating: -- • Level: --</div>',
                '  <div style="background:#161512;border-left:3px solid #81b64c;padding:8px 10px;border-radius:5px;font-size:12px;color:#eaeaea;margin-bottom:12px;" id="jc-solved-note"></div>',
                '  <div style="display:grid;grid-template-columns:1fr 1fr;gap:7px;">',
                '    <button type="button" class="jc-tac-btn primary" style="grid-column:span 2;padding:10px;" onclick="closeSolvedPopup(); fetchNextNativePuzzle(false);">Next Puzzle →</button>',
                '    <button type="button" class="jc-tac-btn hint" style="padding:9px;" onclick="closeSolvedPopup(); enterTacticsFreeAnalysis();">🔍 Analyze Position</button>',
                '    <button type="button" class="jc-tac-btn" style="padding:9px;" onclick="closeSolvedPopup(); loadPreviousSessionPuzzle();">◀ Previous</button>',
                '    <button type="button" class="jc-tac-btn" style="padding:8px;" onclick="closeSolvedPopup(); retryCurrentPuzzle();">↺ Retry</button>',
                '    <button type="button" class="jc-tac-btn" style="padding:8px;" onclick="closeSolvedPopup(); openPuzzleHistoryModal();">📜 History</button>',
                '  </div>',
                '</div>'
            ].join("");
            document.body.appendChild(sp);
        }

        if (!document.getElementById("jc-history-modal")) {
            var hm = document.createElement("div");
            hm.id = "jc-history-modal";
            hm.innerHTML = [
                '<div class="jc-modal-card" style="max-width:420px;">',
                '  <div class="jc-modal-head">',
                '    <div>',
                '      <div style="color:#81b64c;font-size:11px;font-weight:800;text-transform:uppercase;">📜 Permanent Tracker (SQLite)</div>',
                '      <div style="font-size:16px;font-weight:800;margin-top:2px;">Solved Puzzles History</div>',
                '    </div>',
                '    <button type="button" class="jc-modal-close" onclick="closePuzzleHistoryModal()">✕</button>',
                '  </div>',
                '  <div id="jc-history-list" style="font-size:12px;color:#ccc;">Loading history...</div>',
                '</div>'
            ].join("");
            document.body.appendChild(hm);
        }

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
                '    Today\'s Daily Puzzle is ready on your main Johnny Chess board with sound, move trails, and 3-step hints.',
                '  </div>',
                '  <div style="display:flex;gap:8px;">',
                '    <button type="button" class="jc-tac-btn primary" style="flex:2;padding:9px;" onclick="acceptDailyPuzzlePopup()">▶ Solve on Main Board</button>',
                '    <button type="button" class="jc-tac-btn" style="flex:1;padding:9px;" onclick="dismissDailyPuzzlePopup()">Close</button>',
                '  </div>',
                '</div>'
            ].join("");
            document.body.appendChild(pop);
        }
    }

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
        var lvl = (window.activePuzzle && window.activePuzzle.hintLevel) ? window.activePuzzle.hintLevel : 0;
        var nextLvl = Math.min(3, lvl + 1);
        btn.textContent = (nextLvl === 1) ? "💡 Hint 1/3" : ((nextLvl === 2) ? "💡 Piece 2/3" : "💡 Arrow 3/3");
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
        var dEl = document.getElementById("jc-tac-db-pill");
        if (rEl && tacticsState.currentPuzzle) {
            rEl.textContent = "★ Puzzle: " + (tacticsState.currentPuzzle.rating || tacticsState.targetRating);
        }
        if (eEl) eEl.textContent = "🏆 Elo: " + tacticsState.userElo;
        if (sEl) {
            sEl.textContent = tacticsState.rushActive
                ? ("⚡ Rush: " + tacticsState.rushScore + " (" + tacticsState.rushSecondsLeft + "s)")
                : ("🔥 " + tacticsState.streak);
        }
        if (dEl) {
            dEl.textContent = (tacticsState.bundleMode === "full_bundle") ? "59.3L Bundle ✓" : "Starter 2K";
        }
        var rSel = document.getElementById("jc-tac-rating-select");
        if (rSel) {
            if (rSel.options[0]) rSel.options[0].text = "⚡ Auto (" + liveElo + " Elo)";
            rSel.value = tacticsState.ratingPref;
        }
        var setRating = document.getElementById("setting-tactics-rating");
        if (setRating) {
            if (setRating.options[0] && setRating.options[0].value === "auto") {
                setRating.options[0].text = "Auto (" + liveElo + " Elo)";
            }
            setRating.value = tacticsState.ratingPref;
        }
        var langSel = document.getElementById("setting-tactics-lang");
        if (langSel) langSel.value = getTacticsLang();
        var evalChk = document.getElementById("setting-tactics-eval-bar");
        if (evalChk) evalChk.checked = isTacticsEvalEnabled();

        updateHintButtonLabel();
    }

    function pushRatingToBackend(cb) {
        var liveElo = detectPlayerCareerElo();
        var sendElo = (tacticsState.ratingPref === "auto") ? liveElo : parseInt(tacticsState.ratingPref, 10);
        sendElo = Math.min(2800, Math.max(400, sendElo || 1200));
        tacticsState.targetRating = sendElo;

        fetch("/api/puzzles/config", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ rating: sendElo })
        })
        .then(function(r) { return r.json(); })
        .then(function() { if (cb) cb(); })
        .catch(function() { if (cb) cb(); });
    }

    function refreshDashboardInfo() {
        fetch("/api/puzzles/dashboard")
            .then(function(r) { return r.json(); })
            .then(function(data) {
                if (data && data.profile && data.profile.streak !== undefined) {
                    tacticsState.streak = data.profile.streak;
                }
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
        var ab = document.getElementById("jc-tactics-analysis-banner");
        if (ab) ab.style.display = "none";

        tacticsState.currentPuzzle = pzData;
        if (pushToStack !== false) {
            tacticsState.sessionStack = tacticsState.sessionStack.slice(0, tacticsState.sessionIdx + 1);
            tacticsState.sessionStack.push(pzData);
            tacticsState.sessionIdx = tacticsState.sessionStack.length - 1;
        }

        pauseMatchClock();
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
                busy: false
            };
            if (typeof renderBoard === "function") renderBoard();
            syncBadges();
            updateOptionalEvalBar();

            var turnLabel = (sideToMove === "w") ? "White to move" : "Black to move";
            var themeShort = themeList[0] || "Tactics";
            var setupNote = pzData.setup_move_san ? (" (Opp played " + pzData.setup_move_san + ")") : "";
            setCoachMsg("🧩 " + turnLabel + setupNote + " • " + themeShort + " • " + window.activePuzzle.rating + " Elo", "");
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
            // Lock board briefly while opponent plays setup move after 1.2s delay
            window.activePuzzle = { id: pzData.puzzle_id || "PZ", isRunning: true, busy: true, hintLevel: 0 };
            if (typeof renderBoard === "function") renderBoard();
            syncBadges();
            setCoachMsg("👀 Watch opponent's move (" + (pzData.rating || tacticsState.targetRating) + " Elo)...", "");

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
        if (titleEl) titleEl.textContent = "Puzzle Solved! ★";
        if (metaEl) metaEl.textContent = "Rating: " + pz.rating + " Elo • Level: " + lvl + " • #" + pz.id;
        if (noteEl) noteEl.textContent = (res && res.feedback) || ("Solved (" + pz.theme + ")");
        pop.style.display = "flex";
    }

    window.closeSolvedPopup = function() {
        var pop = document.getElementById("jc-solved-popup");
        if (pop) pop.style.display = "none";
    };

    // Free Analysis Mode: Unlock BOTH White & Black moves freely!
    window.enterTacticsFreeAnalysis = function() {
        tacticsState.freeAnalysis = true;
        if (window.activePuzzle) window.activePuzzle.isRunning = false;
        window.isAnalysisBranchMode = true;
        window.gameMode = "pvp"; // unlocks both White & Black pieces!
        clearTacticsVisuals();
        var ab = document.getElementById("jc-tactics-analysis-banner");
        if (ab) ab.style.display = "flex";
        setCoachMsg("🔍 Free Analysis active — move White or Black pieces freely.", "");
        updateOptionalEvalBar();
    };

    window.exitTacticsFreeAnalysis = function() {
        tacticsState.freeAnalysis = false;
        window.isAnalysisBranchMode = false;
        window.gameMode = "pvb";
        var ab = document.getElementById("jc-tactics-analysis-banner");
        if (ab) ab.style.display = "none";
        if (tacticsState.currentPuzzle) {
            window.retryCurrentPuzzle();
        }
    };

    window.loadPreviousSessionPuzzle = function() {
        if (tacticsState.sessionIdx > 0) {
            tacticsState.sessionIdx--;
            loadPuzzleOnNativeBoard(tacticsState.sessionStack[tacticsState.sessionIdx], false);
        } else {
            setCoachMsg("No previous puzzle in this session — check 📜 History for past puzzles.", "");
        }
    };

    // Native board move intercept
    window.checkPuzzlePlayerMove = function(userMoveUci) {
        if (tacticsState.freeAnalysis) {
            updateOptionalEvalBar();
            return false; // allow completely free White & Black moves!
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
                mode: tacticsState.mode,
                lang: getTacticsLang(),
                used_hint: !!pz.usedHint,
                first_attempt: !!pz.firstAttempt
            })
        })
        .then(function(r) { return r.json(); })
        .then(function(res) {
            pz.busy = false;
            if (res && res.profile && res.profile.streak !== undefined) {
                tacticsState.streak = res.profile.streak;
                localStorage.setItem("jc_tactics_streak", String(tacticsState.streak));
            }
            if (res && res.elo_update && res.elo_update.new_elo) {
                tacticsState.userElo = res.elo_update.new_elo;
                localStorage.setItem("jc_tactics_user_elo", String(tacticsState.userElo));
            }
            syncBadges();
            updateOptionalEvalBar();

            if (res && res.correct === true) {
                pz.userStep++;
                pz.hintLevel = 0;
                updateHintButtonLabel();
                var toSq = userMoveUci.slice(2, 4);
                flashBestMoveBadge(toSq);
                playClassicBestMoveChime();

                var isSolved = !!(res.solved === true || pz.userStep >= pz.totalUserMoves);
                var coachNote = res.feedback || "★ Best move!";

                if (isSolved) {
                    pz.isRunning = false;
                    if (tacticsState.rushActive) {
                        tacticsState.rushScore++;
                        syncBadges();
                        setCoachMsg("⚡ Rush +1! Loading next...", "win");
                        playNativeEffect("game-end");
                        setTimeout(function() { window.fetchNextNativePuzzle(false); }, 550);
                    } else {
                        setCoachMsg("🏆 " + coachNote, "win");
                        playNativeEffect("game-end");
                        setTimeout(function() { openSolvedPopup(pz, res); }, 450);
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
                            setCoachMsg("✓ Opponent played " + mObj.san + " — find the next winning move!", "");
                        }
                    }, 520);
                }
            } else {
                pz.firstAttempt = false;
                var errNote = (res && (res.feedback || res.error)) || "✘ Not the best move! Try again or tap 💡 Hint.";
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
        var ab = document.getElementById("jc-tactics-analysis-banner");
        if (ab) ab.style.display = "none";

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
        updateHintButtonLabel();
        if (typeof renderBoard === "function") renderBoard();
        updateOptionalEvalBar();
        setCoachMsg("↺ Puzzle restarted! Find the best move.", "");
    };

    // ChessBase 3-Step Progressive Hint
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
        if (typeof _origHint === "function") _origHint();
    };

    // Permanent Puzzle History Modal
    window.openPuzzleHistoryModal = function() {
        buildTacticsUI();
        var hm = document.getElementById("jc-history-modal");
        var list = document.getElementById("jc-history-list");
        if (!hm || !list) return;
        hm.style.display = "flex";
        list.innerHTML = "Loading saved puzzle history...";

        fetch("/api/puzzles/history")
            .then(function(r) { return r.json(); })
            .then(function(data) {
                var items = (data && data.history) || [];
                if (!items.length) {
                    list.innerHTML = '<div style="padding:14px;text-align:center;color:#999;">No solved puzzles yet. Solve a puzzle to start your permanent history!</div>';
                    return;
                }
                window._jcHistCache = items;
                var html = "";
                for (var i = 0; i < items.length; i++) {
                    var it = items[i];
                    html +=
                        '<div class="jc-hist-item">' +
                        '  <div class="jc-hist-meta">' +
                        '    <span style="color:#f0c15c;font-weight:800;">★ ' + it.rating + ' Elo • ' + it.level + '</span>' +
                        '    <span style="color:#888;">' + (it.solved_at || "") + '</span>' +
                        '  </div>' +
                        '  <div style="font-size:11px;color:#a4e066;margin-bottom:4px;">#' + it.puzzle_id + ' • ' + (it.themes || "tactics") + '</div>' +
                        '  <div class="jc-hist-actions">' +
                        '    <button type="button" class="jc-tac-btn primary" style="flex:1.5;padding:5px;font-size:11px;" onclick="loadHistoryItemOnBoard(' + i + ')">▶ Analyze on Board</button>' +
                        '    <button type="button" class="jc-tac-btn" style="flex:1;padding:5px;font-size:11px;" onclick="copyHistoryField(' + i + ', \'pgn\')">📋 PGN</button>' +
                        '    <button type="button" class="jc-tac-btn" style="flex:1;padding:5px;font-size:11px;" onclick="copyHistoryField(' + i + ', \'fen_after_setup\')">📋 FEN</button>' +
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
        }
        pauseMatchClock();
        game.reset();
        game.load(it.fen_after_setup || it.fen_initial);
        window.gameHistory = [{ fen: game.fen(), move: null, moveObj: null, soundType: "move", evalScore: 50.0, evalText: "0.0", cp: 0 }];
        window.historyIndex = 0;
        window.playerColor = game.turn();
        window.currentBoardOrientation = game.turn();
        if (typeof renderBoard === "function") renderBoard();
        window.enterTacticsFreeAnalysis();
        setCoachMsg("📜 Loaded History #" + it.puzzle_id + " (" + it.rating + " Elo • " + it.level + ") — Free Analysis!", "");
    };

    window.copyHistoryField = function(idx, field) {
        var it = window._jcHistCache && window._jcHistCache[idx];
        if (!it) return;
        var val = it[field] || "";
        if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(val).then(function() {
                alert((field === "pgn" ? "PGN" : "FEN") + " copied to clipboard!");
            });
        } else {
            prompt("Copy " + (field === "pgn" ? "PGN" : "FEN") + ":", val);
        }
    };

    window.fetchNextNativePuzzle = function(advanceIfUnsolved) {
        buildTacticsUI();
        pauseMatchClock();
        var url = "/api/puzzles/next?mode=" + encodeURIComponent(tacticsState.mode);
        if (tacticsState.theme) url += "&theme=" + encodeURIComponent(tacticsState.theme);
        if (tacticsState.rushActive) url += "&rush_step=" + tacticsState.rushScore;

        if (advanceIfUnsolved && window.activePuzzle && window.activePuzzle.id && tacticsState.mode !== "daily") {
            url += "&skip_id=" + encodeURIComponent(window.activePuzzle.id);
        }

        setCoachMsg("⏳ Loading puzzle (" + tacticsState.targetRating + " Elo)...", "");
        fetch(url)
            .then(function(r) { return r.json(); })
            .then(function(data) {
                if (data && data.profile && data.profile.streak !== undefined) {
                    tacticsState.streak = data.profile.streak;
                }
                if (data && data.ok && data.puzzle) {
                    loadPuzzleOnNativeBoard(data.puzzle, true);
                } else {
                    setCoachMsg("Could not load puzzle — check bundle status.", "err");
                }
            })
            .catch(function() {
                setCoachMsg("Server connection error.", "err");
            });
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
        window.fetchNextNativePuzzle(false);
    };

    window.onNativeTacticsRatingChange = function(overridePref) {
        var pref = overridePref;
        if (!pref) {
            var sel = document.getElementById("jc-tac-rating-select");
            pref = sel ? sel.value : "auto";
        }
        tacticsState.ratingPref = String(pref);
        localStorage.setItem("jc_tactics_rating_pref", tacticsState.ratingPref);
        syncBadges();
        pushRatingToBackend(function() {
            if (tacticsState.active) window.fetchNextNativePuzzle(false);
        });
    };

    window.onTacticsLangChange = function(sel) {
        localStorage.setItem("jc_tactics_lang", sel.value || "en");
    };

    window.onTacticsEvalBarToggle = function(chk) {
        localStorage.setItem("jc_tactics_eval_bar", chk.checked ? "on" : "off");
        applyEvalBarVisibility();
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
        tacticsState.active = true;
        tacticsState.freeAnalysis = false;
        document.body.classList.add("jc-tactics-active");
        applyEvalBarVisibility();

        if (opts && opts.mode) {
            tacticsState.mode = opts.mode;
            tacticsState.theme = opts.theme || "";
            var sel = document.getElementById("jc-tac-mode-select");
            if (sel) sel.value = opts.mode;
        }
        syncBadges();
        refreshDashboardInfo();
        pushRatingToBackend(function() {
            window.fetchNextNativePuzzle(false);
        });
    };

    window.exitNativeTacticsMode = function() {
        tacticsState.active = false;
        tacticsState.freeAnalysis = false;
        document.body.classList.remove("jc-tactics-active");
        if (tacticsState.setupTimerId) {
            clearTimeout(tacticsState.setupTimerId);
            tacticsState.setupTimerId = null;
        }
        if (tacticsState.rushTimerId) {
            clearInterval(tacticsState.rushTimerId);
            tacticsState.rushTimerId = null;
        }
        tacticsState.rushActive = false;
        if (window.activePuzzle) window.activePuzzle.isRunning = false;
        window.isAnalysisBranchMode = false;
        clearTacticsVisuals();

        if (tacticsState.savedMatch && typeof game !== "undefined") {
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
})();
