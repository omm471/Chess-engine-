(function() {
    "use strict";

    // Protect real match auto-save (chess_active_match) while Tactics Mode is active
    var _origSetItem = Storage.prototype.setItem;
    Storage.prototype.setItem = function(key, val) {
        if (this === window.localStorage && key === "chess_active_match" && document.body && document.body.classList.contains("jc-tactics-active")) {
            return; // Never overwrite real match with a puzzle position!
        }
        return _origSetItem.apply(this, arguments);
    };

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
        track: "",
        band: "",
        theme: "",
        manualRated: false,
        userRd: 250,
        provisional: true,
        currentPlan: null,
        currentWhy: "",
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

    var _evalReqSeq = 0;
    function applyEvalToBar(sc, txt) {
        var fill = document.getElementById("eval-fill");
        var botTxt = document.getElementById("eval-text-bottom");
        var topTxt = document.getElementById("eval-text-top");
        var pct = Math.max(3, Math.min(97, Number(sc)));
        var _rawT = String(txt || "0.0").trim().replace(/^[+-]/, "");
        if (_rawT === "0.0" || _rawT === "0.00") { txt = "0.0"; }
        else if (pct > 50.5) { txt = "+" + _rawT; }
        else if (pct < 49.5) { txt = "-" + _rawT; }
        if (fill) fill.style.height = pct + "%";
        if (botTxt) botTxt.textContent = (sc >= 50) ? (txt || "0.0") : "";
        if (topTxt) topTxt.textContent = (sc < 50) ? (txt || "0.0") : "";
    }

    function updateOptionalEvalBar(forceEvenIfHidden, onDone) {
        if (!tacticsState.active || typeof game === "undefined") return;
        if (!forceEvenIfHidden && !isTacticsEvalEnabled()) return;
        var fenNow = game.fen();
        var mySeq = ++_evalReqSeq;
        var bodyStr = "fen=" + encodeURIComponent(fenNow) + "&depth=12&time=0.55&mode=local_fast";
        fetch("/deep_eval", {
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
            if (el.closest && (el.closest("#jc-tac-top-header") || el.closest("#jc-native-tactics-bar") || el.closest("#sidebar-drawer") || el.closest(".modal-overlay") || el.closest("#j-inline-puzzle-counter"))) continue;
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
            ".jc-pill.b-weak { background:#351d1d; border-color:#d96b6b; color:#ffb3b3; }",
            ".jc-pill.b-rev  { background:#2b2314; border-color:#e6a23c; color:#ffd791; }",
            ".jc-pill.b-boss { background:#291d36; border-color:#b17cf5; color:#dfc5ff; }",
            ".jc-pill.b-band { background:#1b2824; border-color:#4ba88d; color:#9de8d1; }",
            ".jc-pill.b-man  { background:#1c2533; border-color:#5c9ded; color:#a9d1ff; }",
            ".jc-pill.b-cas  { background:#2a2822; border-color:#9e9785; color:#d9d4c7; }",
            ".jc-drawer-reset { grid-column:span 2; background:#253342; border:1px solid #5c9ded; color:#a9d1ff; border-radius:5px; padding:6px 8px; font-size:11px; font-weight:700; cursor:pointer; }",
            "#jc-tac-plan-strip { display:none; align-items:center; background:#16181c; border:1px solid #2d323b; border-radius:5px; padding:5px 8px; margin-bottom:6px; font-size:11px; color:#c8d0dc; text-align:left; line-height:1.35; }",
            "#jc-tac-plan-strip.show { display:flex; }",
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
            ".jc-tac-msg { background:#141311; border-left:3px solid #81b64c; color:#f0f0f0; padding:7px 9px; border-radius:5px; font-size:11.8px; font-weight:600; line-height:1.42; margin-bottom:7px; text-align:left; white-space:pre-line; max-height:175px; overflow-y:auto; }",
            ".jc-tac-msg.err { border-left-color:#e63946; color:#ffb3b8; }",
            ".jc-tac-msg.win { border-left-color:#f0c15c; background:#232016; color:#ffe69c; }",
            ".jc-tac-msg.ana { border-left-color:#5c9ded; background:#17202b; color:#cfe5ff; }",
            ".jc-tac-controls { display:grid; grid-template-columns:1.15fr 0.9fr 0.9fr 1.25fr; gap:6px; }",
            ".jc-tac-btn { background:#2b2926; border:1px solid #45423d; color:#fff; padding:9px 4px; border-radius:6px; font-size:11.5px; font-weight:700; cursor:pointer; text-align:center; }",
            ".jc-tac-btn:active { transform:scale(0.97); }",
            ".jc-tac-btn.primary { background:#81b64c; border-color:#81b64c; color:#111; }",
            ".jc-tac-btn.hint { background:#253342; border-color:#5c9ded; color:#9ecbff; }",

            /* MODALS (Solved Popup, Daily Popup, Compact History) */
            "#jc-daily-puzzle-popup, #jc-solved-popup, #jc-history-modal { position:fixed; inset:0; background:rgba(0,0,0,0.75); z-index:99999; display:none; align-items:center; justify-content:center; padding:14px; }",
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
            ".jc-mini-btn { background:#282622; border:1px solid #403d38; color:#ddd; padding:4px 6px; border-radius:4px; font-size:10px; font-weight:700; cursor:pointer; }"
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
                    '    <span class="jc-pill" id="jc-tac-bucket-pill" style="display:none;"></span>',
                    '  </div>',
                    '  <div class="jc-top-actions">',
                    '    <button type="button" class="jc-icon-btn" onclick="openPuzzleHistoryModal()" title="Solved History">📜</button>',
                    '    <button type="button" class="jc-icon-btn" onclick="toggleTacticsFilterDrawer()" title="Mode & Rating">⚙</button>',
                    '    <button type="button" class="jc-icon-btn exit" onclick="exitNativeTacticsMode()" title="Exit Tactics">✕</button>',
                    '  </div>',
                    '</div>',
                    '<div id="jc-tac-filter-drawer">',
                    '  <select id="jc-tac-mode-select" onchange="onNativeTacticsFilterChange()">',
                    '    <option value="rated">🧠 Auto Brain (Rated)</option>',
                    '    <option value="daily">📅 Daily Puzzle</option>',
                    '    <option value="rush_3m">⚡ Puzzle Rush (3m)</option>',
                    '    <option value="mistakes">🩺 Missed Puzzles</option>',
                    '    <option value="theme:fork">🍴 Manual: Fork Tactics</option>',
                    '    <option value="theme:pin">📌 Manual: Pin &amp; Skewer</option>',
                    '    <option value="theme:skewer">🗡️ Manual: Skewer</option>',
                    '    <option value="theme:mateIn1">👑 Manual: Mate in 1</option>',
                    '    <option value="theme:mateIn2">⚔️ Manual: Mate in 2</option>',
                    '    <option value="theme:backRankMate">🏰 Manual: Back-Rank Mate</option>',
                    '    <option value="theme:sacrifice">🔥 Manual: Sacrifice</option>',
                    '    <option value="theme:discoveredAttack">💥 Manual: Discovered Attack</option>',
                    '    <option value="theme:deflection">↪ Manual: Deflection</option>',
                    '    <option value="theme:hangingPiece">🎁 Manual: Hanging Piece</option>',
                    '    <option value="theme:endgame">🏁 Manual: Endgame</option>',
                    '  </select>',
                    '  <select id="jc-tac-track-select" onchange="onNativeTacticsManualChange()">',
                    '    <option value="">🎯 Auto Tier (Brain)</option>',
                    '    <option value="beginner">Beginner (400-999)</option>',
                    '    <option value="intermediate">Intermediate (1000-1599)</option>',
                    '    <option value="advanced">Advanced (1600-2199)</option>',
                    '    <option value="master">Master (2200-2399)</option>',
                    '    <option value="grandmaster">Grandmaster (2400+)</option>',
                    '  </select>',
                    '  <select id="jc-tac-band-select" style="grid-column:span 2;" onchange="onNativeTacticsManualChange()">',
                    (function(){ var o = '<option value="">📚 Any Band (Auto)</option>'; for (var b=400; b<=2900; b+=100) o += '<option value="'+b+'">'+b+' Band ('+b+'-'+(b+99)+')</option>'; return o; })(),
                    '  </select>',
                    '  <div class="jc-drawer-toggles">',
                    '    <label class="jc-mini-toggle"><span>🏆 Rated Manual</span><input type="checkbox" id="jc-drawer-manual-rated-chk" onchange="onNativeTacticsManualChange()"></label>',
                    '    <label class="jc-mini-toggle"><span>📊 Eval Bar</span><input type="checkbox" id="jc-drawer-eval-chk" onchange="onTacticsEvalBarToggle(this)"></label>',
                    '    <label class="jc-mini-toggle" style="grid-column:span 2;"><span>🔍 Free Analysis</span><input type="checkbox" id="jc-drawer-analysis-chk" onchange="onTacticsDrawerAnalysisToggle(this)"></label>',
                    '  </div>',
                    '  <button type="button" class="jc-drawer-reset" id="jc-drawer-reset-auto-btn" style="display:none;" onclick="resetTacticsToAutoBrain()">↺ Back to Auto Brain (Rated)</button>',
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
                '<div id="jc-tac-plan-strip"><span id="jc-tac-plan-text"></span></div>',
                '<div class="jc-tac-msg" id="jc-tac-coach-msg">Loading puzzle...</div>',
                '<div class="jc-tac-controls">',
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
        } else if (window.activePuzzle && window.activePuzzle.isGameBlunder) {
            mid.textContent = "👁 Reveal";
            mid.onclick = function() {
                var pzR = window.activePuzzle;
                if (!pzR || !pzR.expectedUci) return;
                var eu = String(pzR.expectedUci);
                var itR = pzR.blunderItem || {};
                if (eu.length >= 4) drawTacticsArrow(eu.slice(0, 2), eu.slice(2, 4));
                if (pzR.lastWrongExplain && pzR.lastWrongExplain.ok) {
                    var ex0 = pzR.lastWrongExplain;
                    var _fb0 = ex0.future_best_text ? ("\n" + ex0.future_best_text) : "";
                    setCoachMsg("✘ " + ex0.why_tried_wrong + "\n\n✅ " + (ex0.why_best_right || (itR.best_san || eu)) + _fb0, "ana");
                    return;
                }
                setCoachMsg("👁 Best Move: " + (itR.best_san || eu) + " — Coach explaining...", "ana");
                fetch("/api/algo/explain_move_attempt", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        fen_before: pzR.initialFen,
                        tried_uci: pzR.lastWrongUci || "",
                        best_uci: pzR.expectedUci,
                        lang: getTacticsLang()
                    })
                })
                .then(function(r) { return r.json(); })
                .then(function(ex) {
                    if (!window.activePuzzle || window.activePuzzle.id !== pzR.id) return;
                    if (ex && ex.ok) {
                        var parts = [];
                        if (pzR.lastWrongUci && ex.why_tried_wrong) parts.push("✘ " + ex.why_tried_wrong);
                        parts.push("✅ " + (ex.why_best_right || (itR.best_san || eu)));
                        if (ex.future_best_text) parts.push(ex.future_best_text);
                        setCoachMsg(parts.join("\n"), "ana");
                    } else {
                        setCoachMsg("👁 Best Move: " + (itR.best_san || eu) + " (" + (itR.concept || "Tactic") + ") — " + (itR.reason || ""), "ana");
                    }
                }).catch(function() {});
            };
        } else {
            mid.textContent = "⏭ Skip";
            mid.onclick = function() { window.skipNativePuzzle(); };
        }
    }

    var BUCKET_META = {
        weakness: { i: "🎯", l: "Weakness", c: "b-weak" }, review: { i: "🔁", l: "Spaced Review", c: "b-rev" },
        boss: { i: "👑", l: "Boss Stretch", c: "b-boss" }, band_mastery: { i: "📚", l: "Band Mastery", c: "b-band" },
        manual: { i: "🔧", l: "Manual", c: "b-man" }, casual: { i: "🕊️", l: "Guest Casual", c: "b-cas" },
        legacy: { i: "⚡", l: "Standard", c: "b-band" }, daily: { i: "📅", l: "Daily", c: "b-band" },
        rush: { i: "⚡", l: "Puzzle Rush", c: "b-boss" }, mistakes: { i: "🩺", l: "Mistakes", c: "b-rev" }
    };

    function isManualActive() {
        return !!(tacticsState.track || tacticsState.band || tacticsState.theme ||
                  tacticsState.mode === "manual" || tacticsState.mode === "manual_rated");
    }

    function syncProfileObj(prof) {
        if (!prof || typeof prof !== "object") return;
        if (prof.puzzle_elo !== undefined) tacticsState.userElo = parseInt(prof.puzzle_elo, 10) || tacticsState.userElo;
        if (prof.rd !== undefined) tacticsState.userRd = Number(prof.rd);
        if (prof.provisional !== undefined) tacticsState.provisional = !!prof.provisional;
        if (prof.current_streak !== undefined) tacticsState.streak = parseInt(prof.current_streak, 10) || 0;
        if (prof.streak !== undefined) tacticsState.streak = parseInt(prof.streak, 10) || 0;
    }

    function updatePlanStrip(plan, whyPicked) {
        var strip = document.getElementById("jc-tac-plan-strip");
        var pTxt = document.getElementById("jc-tac-plan-text");
        var bPill = document.getElementById("jc-tac-bucket-pill");
        var bk = (plan && plan.bucket) ? String(plan.bucket) : (tacticsState.mode === "daily" ? "daily" : (tacticsState.rushActive ? "rush" : (tacticsState.mode === "mistakes" ? "mistakes" : "")));
        var m = BUCKET_META[bk] || null;
        if (bPill) {
            if (m) { bPill.textContent = m.i + " " + m.l; bPill.className = "jc-pill " + m.c; bPill.style.display = "inline-block"; }
            else { bPill.style.display = "none"; }
        }
        var why = String(whyPicked || (plan && plan.why_picked) || "").trim();
        if (strip && pTxt) {
            if (why) {
                var st = (plan && plan.state === "flow") ? "🔥 Flow · " : ((plan && plan.state === "tilt") ? "🛡️ Recovery · " : "");
                pTxt.textContent = (m ? (m.i + " ") : "") + st + why;
                strip.classList.add("show");
            } else { strip.classList.remove("show"); }
        }
    }

    function fmtTrackerToast(tr, solved) {
        if (!tr) return null;
        if (tr.guest_mode) return { text: "Guest Mode — Rating & history untouched", tone: "guest" };
        var rv = tr.review_event === "mastered" ? " • 🌟 Mastered!" : (tr.review_event === "advanced" ? " • 🔁 Review Advanced" : (tr.slow_solve ? " • ⏱ Slow → Review Queued" : (tr.review_event && tr.review_event.indexOf("queued") !== -1 ? " • 🔁 Queued for Review" : "")));
        if (tr.rated) {
            var d = Number(tr.delta || 0), sign = d >= 0 ? "+" : "";
            var rdT = tr.rd !== undefined && tr.rd !== null ? (" • RD ±" + Math.round(tr.rd)) : "";
            var ptT = (solved && tr.points_gain) ? (" • +" + tr.points_gain + " pts") : "";
            return { text: "Glicko-2: " + tr.new_elo + " (" + sign + d + ")" + rdT + ptT + rv, tone: d >= 0 ? "ok" : "err" };
        }
        var rm = { manual_practice: "Manual Practice (Counters updated, Elo untouched)", hint3_reveal: "Unrated (Hint 3 reveal)", review_attempt: "Spaced Review", already_solved: "Already solved" };
        return { text: (rm[tr.unrated_reason] || "Unrated") + rv, tone: solved ? "ok" : "guest" };
    }

    function syncBadges() {
        var rEl = document.getElementById("jc-tac-rating-pill");
        var eEl = document.getElementById("jc-tac-elo-pill");
        var sEl = document.getElementById("jc-tac-streak-pill");
        if (rEl && tacticsState.currentPuzzle) rEl.textContent = "★ " + (tacticsState.currentPuzzle.rating || tacticsState.userElo);
        if (eEl) {
            eEl.textContent = "🏆 " + tacticsState.userElo + (tacticsState.provisional ? "?" : "");
            eEl.title = "Glicko-2: " + tacticsState.userElo + " (RD ±" + Math.round(tacticsState.userRd) + ")";
        }
        if (sEl) sEl.textContent = tacticsState.rushActive ? ("⚡ " + tacticsState.rushScore + " (" + tacticsState.rushSecondsLeft + "s)") : ("🔥 " + tacticsState.streak);
        var trSel = document.getElementById("jc-tac-track-select"); if (trSel) trSel.value = tacticsState.track || "";
        var bdSel = document.getElementById("jc-tac-band-select"); if (bdSel) bdSel.value = tacticsState.band ? String(tacticsState.band) : "";
        var mrChk = document.getElementById("jc-drawer-manual-rated-chk"); if (mrChk) mrChk.checked = !!tacticsState.manualRated;
        var rstBtn = document.getElementById("jc-drawer-reset-auto-btn"); if (rstBtn) rstBtn.style.display = isManualActive() ? "block" : "none";
        var setR = document.getElementById("setting-tactics-rating");
        if (setR) {
            if (setR.options[0] && setR.options[0].value === "auto") setR.options[0].text = "Auto (Glicko-2: " + tacticsState.userElo + ")";
            setR.value = tacticsState.ratingPref;
        }
        var langSel = document.getElementById("setting-tactics-lang"); if (langSel) langSel.value = getTacticsLang();
        var evalChk = document.getElementById("setting-tactics-eval-bar"); if (evalChk) evalChk.checked = isTacticsEvalEnabled();
        var dEval = document.getElementById("jc-drawer-eval-chk"); if (dEval) dEval.checked = isTacticsEvalEnabled();
        var dAna = document.getElementById("jc-drawer-analysis-chk"); if (dAna) dAna.checked = !!tacticsState.freeAnalysis;
        var nxtB = document.getElementById("jc-tac-next-btn");
        if (nxtB) nxtB.textContent = "Next →";
        updateHintButtonLabel();
        updateMidButton();
    }

    function refreshDashboardInfo() {
        fetch("/api/puzzles/dashboard").then(function(r) { return r.json(); }).then(function(data) {
            if (data && data.profile) syncProfileObj(data.profile);
            if (data && data.source) {
                tacticsState.bundleMode = data.source.mode || "starter_pack";
                tacticsState.bundleTotal = data.source.total_puzzles || 0;
                var badge = document.getElementById("setting-tactics-db-status");
                if (badge) badge.textContent = (tacticsState.bundleMode === "full_bundle") ? ("Connected: " + tacticsState.bundleTotal.toLocaleString() + " Puzzles (25-Puzzle RAM Buffer)") : "Starter Pack (2,000 Puzzles)";
            }
            syncBadges();
        }).catch(function() {});
    }

    function loadPuzzleOnNativeBoard(pzData, pushToStack) {
        if (!pzData || typeof game === "undefined") return;
        if (tacticsState.setupTimerId) {
            clearTimeout(tacticsState.setupTimerId);
            tacticsState.setupTimerId = null;
        }
        tacticsState.freeAnalysis = false;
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
                servedMode: pzData.mode || tacticsState.mode || "rated",
                firstAttempt: true,
                busy: false,
                startedAt: Date.now()
            };
            if (typeof renderBoard === "function") renderBoard();
            syncBadges();
            updatePlanStrip(tacticsState.currentPlan || pzData.algo, tacticsState.currentWhy || pzData.why_picked);
            updateOptionalEvalBar();
            if (typeof window.refreshJohnnyProgressStats === "function") window.refreshJohnnyProgressStats();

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
        var _tr = fmtTrackerToast(res && res.tracker, true);
        if (metaEl) metaEl.textContent = "Rating: " + pz.rating + " Elo • " + lvl + " • #" + pz.id + (_tr ? (" | " + _tr.text) : "");
        if (noteEl) noteEl.textContent = (res && res.feedback) || ("Solved cleanly (" + pz.theme + ")");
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

        if (pz.isGameBlunder) {
            var exp4 = String(pz.expectedUci || "").slice(0, 4).toLowerCase();
            var got4 = String(userMoveUci || "").slice(0, 4).toLowerCase();
            var isOk = (got4 === exp4);
            if (!isOk && typeof game !== "undefined" && game.in_checkmate && game.in_checkmate()) isOk = true;
            if (window.gameHistory && window.gameHistory.length > 0) {
                var lr = window.gameHistory[window.gameHistory.length - 1];
                if (lr && lr.moveObj) playNativeMoveSnd(lr.moveObj);
            }
            if (isOk) {
                pz.isRunning = false;
                clearTacticsVisuals();
                flashBestMoveBadge(got4.slice(2, 4));
                playPuzzleSolvedRewardChime();
                var it = pz.blunderItem || {};
                it.solved = true;
                setCoachMsg("✅ Fixed! You found " + (it.best_san || pz.expectedUci) + " (" + (it.concept || "Best Move") + ")! " + (it.reason || ""), "win");
                var nxtBtn = document.getElementById("jc-tac-next-btn");
                if (nxtBtn) {
                    var hasMore = Array.isArray(pz.blunderSiblings) && ((pz.blunderIdx || 0) + 1 < pz.blunderSiblings.length);
                    nxtBtn.textContent = hasMore ? "Next Blunder →" : "All Fixed! ✓";
                }
                if (typeof window.invalidateGameBlunderCache === "function") window.invalidateGameBlunderCache();
                if (it.id) {
                    fetch("/api/algo/game_blunders/solve", {
                        method: "POST", headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ id: it.id })
                    }).then(function() {
                        if (typeof window.invalidateGameBlunderCache === "function") window.invalidateGameBlunderCache();
                    }).catch(function() {});
                }
                if (typeof window.showJohnnyAlgoToast === "function") {
                    window.showJohnnyAlgoToast("Fixed your Move " + (it.move_number || "") + " blunder (" + (it.concept || "Tactic") + ")!", "ok");
                }
            } else {
                var triedSanLocal = "";
                if (window.gameHistory && window.gameHistory.length > 0) {
                    var trRec = window.gameHistory[window.gameHistory.length - 1];
                    if (trRec && trRec.moveObj && trRec.moveObj.san) triedSanLocal = trRec.moveObj.san;
                }
                pz.lastWrongUci = got4;
                pz.lastWrongSan = triedSanLocal || got4;
                pz.lastWrongExplain = null;
                setTimeout(function() {
                    game.undo();
                    if (window.gameHistory && window.gameHistory.length > 1) {
                        window.gameHistory.pop();
                        window.historyIndex = window.gameHistory.length - 1;
                    }
                    if (typeof renderBoard === "function") renderBoard();
                    playNativeEffect("illegal");
                    setCoachMsg("✘ " + pz.lastWrongSan + " isn't best — Coach checking why...", "err");
                    fetch("/api/algo/explain_move_attempt", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            fen_before: pz.initialFen,
                            tried_uci: got4,
                            best_uci: pz.expectedUci,
                            lang: getTacticsLang()
                        })
                    })
                    .then(function(r) { return r.json(); })
                    .then(function(ex) {
                        if (!window.activePuzzle || window.activePuzzle.id !== pz.id) return;
                        if (ex && ex.ok) {
                            pz.lastWrongExplain = ex;
                            var _fw = ex.future_wrong_text ? ("\n" + ex.future_wrong_text) : "";
                            setCoachMsg("✘ " + (ex.why_tried_wrong || "Opponent has a strong reply.") + _fw, "err");
                        }
                    }).catch(function() {});
                }, 220);
            }
            return true;
        }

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

        var _elap = pz.startedAt ? Math.max(1, Math.min(600, Math.round((Date.now() - pz.startedAt) / 1000))) : 0;
        var _rmode = pz.servedMode || (isManualActive() ? (tacticsState.manualRated ? "manual_rated" : "manual") : tacticsState.mode);
        fetch("/api/puzzles/validate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                puzzle_id: pz.id,
                step_index: apiStepIndex(pz.userStep),
                move_uci: userMoveUci,
                mode: _rmode,
                lang: getTacticsLang(),
                used_hint: !!pz.usedHint,
                first_attempt: !!pz.firstAttempt,
                time_sec: _elap
            })
        })
        .then(function(r) { return r.json(); })
        .then(function(res) {
            pz.busy = false;
            if (res && res.profile) {
                syncProfileObj(res.profile);
                localStorage.setItem("jc_tactics_streak", String(tacticsState.streak));
            }
            if (res && res.elo_update && res.elo_update.new_elo) {
                tacticsState.userElo = res.elo_update.new_elo;
                if (res.elo_update.rd !== undefined && res.elo_update.rd !== null) {
                    tacticsState.userRd = Number(res.elo_update.rd);
                    tacticsState.provisional = tacticsState.userRd >= 110;
                }
            }
            var _tMsg = fmtTrackerToast(res && res.tracker, !!(res && res.solved));
            syncBadges();
            updateOptionalEvalBar();

            if (res && res.correct === true) {
                pz.userStep++;
                pz.hintLevel = 0;
                updateHintButtonLabel();
                var toSq = userMoveUci.slice(2, 4);
                flashBestMoveBadge(toSq);

                var isSolved = !!(res.solved === true || pz.userStep >= pz.totalUserMoves);
                var coachNote = res.feedback || "★ Best move!";

                if (isSolved) {
                    pz.isRunning = false;
                    if (_tMsg && typeof window.showJohnnyAlgoToast === "function") window.showJohnnyAlgoToast(_tMsg.text, _tMsg.tone);
                    if (typeof window.refreshJohnnyProgressStats === "function") window.refreshJohnnyProgressStats();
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
                var _was1 = !!pz.firstAttempt;
                pz.firstAttempt = false;
                if (_was1 && _tMsg && typeof window.showJohnnyAlgoToast === "function") window.showJohnnyAlgoToast(_tMsg.text, _tMsg.tone);
                if (_was1 && typeof window.refreshJohnnyProgressStats === "function") window.refreshJohnnyProgressStats();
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
        pz.startedAt = Date.now();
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
            if (pz.isGameBlunder) {
                pz.usedHint = true;
                pz.hintLevel = Math.min(3, (pz.hintLevel || 0) + 1);
                updateHintButtonLabel();
                var itH = pz.blunderItem || {};
                var eu = String(pz.expectedUci || "");
                if (pz.hintLevel === 1) {
                    setCoachMsg("💡 Hint 1/3 (" + (itH.concept || "Tactic") + "): " + (itH.reason || "Look for a stronger move than " + (itH.played_san || "") + "."), "");
                } else if (pz.hintLevel === 2 && eu.length >= 2) {
                    highlightOriginSquare(eu.slice(0, 2));
                    setCoachMsg("💡 Hint 2/3 (Piece): Move your piece from " + eu.slice(0, 2).toUpperCase() + ".", "");
                } else if (eu.length >= 4) {
                    drawTacticsArrow(eu.slice(0, 2), eu.slice(2, 4));
                    setCoachMsg("💡 Hint 3/3 (Arrow): Play " + (itH.best_san || eu) + " (" + eu.slice(0, 2).toUpperCase() + " → " + eu.slice(2, 4).toUpperCase() + ").", "");
                }
                return;
            }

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
                var _cTip = (res.level === 1) ? "Coach: Spot the idea first." : (res.level === 2 ? "Coach: Highlighted piece — partial rating credit." : "Coach: Exact move shown — queued for Spaced Review.");
                setCoachMsg("💡 " + (res.hint || "Look for a forcing move.") + " • " + _cTip, "");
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
        if (window.activePuzzle && window.activePuzzle.isGameBlunder && Array.isArray(window.activePuzzle.blunderSiblings)) {
            var nIdx = (window.activePuzzle.blunderIdx || 0) + 1;
            if (nIdx < window.activePuzzle.blunderSiblings.length) {
                window.startGameBlunderPractice(window.activePuzzle.blunderSiblings[nIdx], window.activePuzzle.blunderSiblings, nIdx);
                return;
            }
        }
        buildTacticsUI();
        pauseMatchClock();
        var isMan = isManualActive();
        var reqMode = tacticsState.mode;
        if (isMan && reqMode !== "daily" && reqMode !== "rush_3m" && reqMode !== "survival" && reqMode !== "mistakes") {
            reqMode = tacticsState.manualRated ? "manual_rated" : "manual";
        }
        var url = "/api/puzzles/next?mode=" + encodeURIComponent(reqMode);
        if (tacticsState.track) url += "&track=" + encodeURIComponent(tacticsState.track);
        if (tacticsState.band) url += "&band=" + encodeURIComponent(tacticsState.band);
        if (tacticsState.theme) url += "&theme=" + encodeURIComponent(tacticsState.theme);
        if (isMan && tacticsState.manualRated) url += "&rated=1";
        if (tacticsState.rushActive) url += "&rush_step=" + tacticsState.rushScore;
        if (advanceIfUnsolved && window.activePuzzle && window.activePuzzle.id && reqMode !== "daily") {
            url += "&skip_id=" + encodeURIComponent(window.activePuzzle.id);
        }
        setCoachMsg(isMan ? "⏳ Loading manual selection..." : "⏳ Brain picking your next puzzle...", "");
        fetch(url).then(function(r) { return r.json(); }).then(function(data) {
            if (data && data.profile) syncProfileObj(data.profile);
            if (data && data.ok && data.puzzle) {
                tacticsState.currentPlan = data.plan || data.puzzle.algo || null;
                tacticsState.currentWhy = data.why_picked || data.puzzle.why_picked || "";
                loadPuzzleOnNativeBoard(data.puzzle, true);
            } else {
                var msg = (data && data.message) || "No unseen puzzles match your selection.";
                if (window.activePuzzle) window.activePuzzle.isRunning = false;
                updatePlanStrip(data && data.plan ? data.plan : null, msg);
                setCoachMsg("⚠️ " + msg + " Open ⚙ to change filter or reset to Auto Brain.", "err");
                syncBadges();
            }
        }).catch(function() { setCoachMsg("Server connection error.", "err"); });
    };

    window.skipNativePuzzle = function() {
        var curId = (window.activePuzzle && window.activePuzzle.id) ? window.activePuzzle.id : "";
        tacticsState.streak = 0; syncBadges();
        if (curId) {
            fetch("/api/puzzles/skip", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ puzzle_id: curId }) })
                .then(function() { window.fetchNextNativePuzzle(false); }).catch(function() { window.fetchNextNativePuzzle(true); });
        } else { window.fetchNextNativePuzzle(true); }
    };

    window.resetTacticsToAutoBrain = function() {
        if (tacticsState.rushTimerId) { clearInterval(tacticsState.rushTimerId); tacticsState.rushTimerId = null; }
        tacticsState.rushActive = false; tacticsState.mode = "rated";
        tacticsState.track = ""; tacticsState.band = ""; tacticsState.theme = ""; tacticsState.manualRated = false;
        var mSel = document.getElementById("jc-tac-mode-select"); if (mSel) mSel.value = "rated";
        syncBadges();
        var d = document.getElementById("jc-tac-filter-drawer"); if (d) d.classList.remove("open");
        window.fetchNextNativePuzzle(false);
    };

    window.startManualTacticsSelection = function(opts) {
        opts = opts || {}; buildTacticsUI();
        if (!tacticsState.active) window.enterNativeTacticsMode({ skipInitialFetch: true });
        if (tacticsState.rushTimerId) { clearInterval(tacticsState.rushTimerId); tacticsState.rushTimerId = null; }
        tacticsState.rushActive = false;
        tacticsState.track = opts.track ? String(opts.track) : "";
        tacticsState.band = opts.band ? String(opts.band) : "";
        tacticsState.theme = opts.theme ? String(opts.theme) : "";
        tacticsState.manualRated = !!opts.rated;
        tacticsState.mode = tacticsState.manualRated ? "manual_rated" : "manual";
        syncBadges();
        var d = document.getElementById("jc-tac-filter-drawer"); if (d) d.classList.remove("open");
        window.fetchNextNativePuzzle(false);
    };

    window.onNativeTacticsFilterChange = function() {
        var sel = document.getElementById("jc-tac-mode-select"); if (!sel) return;
        var val = sel.value;
        if (tacticsState.rushTimerId) { clearInterval(tacticsState.rushTimerId); tacticsState.rushTimerId = null; }
        tacticsState.rushActive = false;
        if (val.indexOf("theme:") === 0) {
            tacticsState.mode = tacticsState.manualRated ? "manual_rated" : "manual";
            tacticsState.theme = val.slice(6);
        } else if (val === "rush_3m") {
            tacticsState.mode = "rush_3m"; tacticsState.track = ""; tacticsState.band = ""; tacticsState.theme = "";
            tacticsState.rushActive = true; tacticsState.rushScore = 0; tacticsState.rushSecondsLeft = 180;
            tacticsState.rushTimerId = setInterval(function() {
                tacticsState.rushSecondsLeft--; syncBadges();
                if (tacticsState.rushSecondsLeft <= 0) {
                    clearInterval(tacticsState.rushTimerId); tacticsState.rushTimerId = null; tacticsState.rushActive = false;
                    if (window.activePuzzle) window.activePuzzle.isRunning = false;
                    setCoachMsg("⏱ Time Up! Puzzle Rush Score: " + tacticsState.rushScore, "win");
                }
            }, 1000);
        } else if (val === "rated") {
            tacticsState.mode = "rated"; tacticsState.theme = "";
            if (!tacticsState.track && !tacticsState.band) tacticsState.manualRated = false;
        } else {
            if (tacticsState.setupTimerId) { clearTimeout(tacticsState.setupTimerId); tacticsState.setupTimerId = null; }
            tacticsState.mode = val; tacticsState.track = ""; tacticsState.band = ""; tacticsState.theme = "";
            tacticsState.sessionStack = []; tacticsState.sessionIdx = -1;
        }
        syncBadges();
        var d = document.getElementById("jc-tac-filter-drawer"); if (d) d.classList.remove("open");
        window.fetchNextNativePuzzle(false);
    };

    window.onNativeTacticsManualChange = function() {
        var trSel = document.getElementById("jc-tac-track-select"), bdSel = document.getElementById("jc-tac-band-select"), mrChk = document.getElementById("jc-drawer-manual-rated-chk");
        tacticsState.track = trSel ? (trSel.value || "") : "";
        tacticsState.band = bdSel ? (bdSel.value || "") : "";
        tacticsState.manualRated = mrChk ? !!mrChk.checked : false;
        tacticsState.mode = (tacticsState.track || tacticsState.band || tacticsState.theme) ? (tacticsState.manualRated ? "manual_rated" : "manual") : "rated";
        syncBadges();
        var d = document.getElementById("jc-tac-filter-drawer"); if (d) d.classList.remove("open");
        window.fetchNextNativePuzzle(false);
    };

    window.onNativeTacticsRatingChange = function(overridePref) {
        var pref = overridePref || ((document.getElementById("setting-tactics-rating") || {}).value) || "auto";
        tacticsState.ratingPref = String(pref);
        localStorage.setItem("jc_tactics_rating_pref", tacticsState.ratingPref);
        if (tacticsState.ratingPref === "auto") {
            syncBadges();
            if (typeof window.showJohnnyAlgoToast === "function") window.showJohnnyAlgoToast("Auto Glicko-2 active (" + tacticsState.userElo + " Elo)", "ok");
            return;
        }
        var num = Math.min(2800, Math.max(400, parseInt(tacticsState.ratingPref, 10) || 1200));
        fetch("/api/puzzles/config", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rating: num }) })
            .then(function(r) { return r.json(); })
            .then(function(res) {
                if (res && res.profile) syncProfileObj(res.profile);
                syncBadges();
                if (typeof window.showJohnnyAlgoToast === "function") window.showJohnnyAlgoToast("Puzzle rating re-seeded to " + num + " Elo (Provisional)", "ok");
                if (typeof window.refreshJohnnyProgressStats === "function") window.refreshJohnnyProgressStats();
                if (tacticsState.active) window.fetchNextNativePuzzle(false);
            }).catch(function() {});
    };

    window.onTacticsLangChange = function(sel) {
        localStorage.setItem("jc_tactics_lang", sel.value || "en");
    };

    window.onTacticsEvalBarToggle = function(chk) {
        localStorage.setItem("jc_tactics_eval_bar", chk.checked ? "on" : "off");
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


    window.startGameBlunderPractice = function(item, siblings, idx) {
        if (!item || !item.fen_before || typeof game === "undefined") return;
        buildTacticsUI();
        if (!tacticsState.active) window.enterNativeTacticsMode({ skipInitialFetch: true });
        if (tacticsState.setupTimerId) { clearTimeout(tacticsState.setupTimerId); tacticsState.setupTimerId = null; }
        tacticsState.freeAnalysis = false;
        pauseMatchClock();
        tagClutterElements();
        clearTacticsVisuals();
        if (typeof clearCustomAnnotations === "function") clearCustomAnnotations();

        var side = (String(item.player_color || "white").toLowerCase().indexOf("b") === 0) ? "b" : "w";
        game.reset();
        game.load(item.fen_before);
        window.playerColor = side;
        window.currentBoardOrientation = side;
        window.gameMode = "pvb";
        window.isAnalysisBranchMode = false;
        window.gameHistory = [{ fen: game.fen(), move: null, moveObj: null, soundType: "move", evalScore: 50.0, evalText: "0.0", cp: 0 }];
        window.historyIndex = 0;

        window.activePuzzle = {
            id: "GB_" + (item.id || "0"),
            isGameBlunder: true,
            blunderItem: item,
            blunderSiblings: Array.isArray(siblings) ? siblings : [item],
            blunderIdx: Number(idx || 0),
            expectedUci: item.best_uci,
            rating: 0,
            theme: item.concept || "Game Blunder",
            initialFen: game.fen(),
            initialHistory: window.gameHistory.slice(),
            isRunning: true,
            usedHint: false,
            hintLevel: 0,
            busy: false
        };

        if (typeof renderBoard === "function") renderBoard();
        var rEl = document.getElementById("jc-tac-rating-pill");
        if (rEl) rEl.textContent = "Move " + (item.move_number || 1);
        var bPill = document.getElementById("jc-tac-bucket-pill");
        if (bPill) { bPill.textContent = "🎮 My Game Blunder"; bPill.className = "jc-pill b-weak"; bPill.style.display = "inline-block"; }
        var strip = document.getElementById("jc-tac-plan-strip");
        var pTxt = document.getElementById("jc-tac-plan-text");
        if (strip && pTxt) {
            pTxt.textContent = "vs " + (item.opponent_name || "Bot") + " • " + (item.played_at || "") + " • Missed: " + (item.concept || "Best Move");
            strip.classList.add("show");
        }
        updateHintButtonLabel();
        updateMidButton();
        setCoachMsg("🎯 Your Game (Move " + (item.move_number || 1) + "): You played " + (item.played_san || "a blunder") + " (" + (item.severity || "blunder") + "). Find the missed " + (item.concept || "best move") + "!", "");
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
        if (!(opts && opts.skipInitialFetch)) window.fetchNextNativePuzzle(false);
    };

    window.exitNativeTacticsMode = function(skipRestore) {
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
        refreshDashboardInfo();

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
        var obs = new MutationObserver(function() {
            if (document.body.classList.contains("jc-tactics-active")) {
                tagClutterElements();
            }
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
                window._jcIsImportedPgn = false;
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