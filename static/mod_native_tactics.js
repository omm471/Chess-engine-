(function() {
    "use strict";

    var STEP_MODE = "ply";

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

    var savedRatingPref = localStorage.getItem("jc_tactics_rating_pref") || "auto";
    var initialElo = detectPlayerCareerElo();

    var tacticsState = {
        active: false,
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
        savedMatch: null,
        savedTopName: "",
        savedTopSub: "",
        currentPuzzle: null
    };

    function todayKey() {
        var d = new Date();
        return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
    }

    function apiStepIndex(userStep) {
        return (STEP_MODE === "ply") ? (userStep * 2 + 1) : userStep;
    }

    function clearTacticsArrow() {
        var svg = document.getElementById("arrow-overlay");
        if (svg) svg.innerHTML = "";
        var board = document.getElementById("board");
        if (board) {
            var prev = board.querySelectorAll(".jc-tac-hint-sq");
            for (var i = 0; i < prev.length; i++) {
                prev[i].classList.remove("jc-tac-hint-sq");
                prev[i].style.boxShadow = "";
            }
        }
    }

    function drawTacticsArrow(fromSq, toSq) {
        if (!fromSq || !toSq || fromSq.length < 2 || toSq.length < 2) return;
        var svg = document.getElementById("arrow-overlay");
        if (!svg) return;

        var isFlipped = (typeof window.currentBoardOrientation !== "undefined" && window.currentBoardOrientation === "b");
        function sqCenter(sq) {
            var file = sq.charCodeAt(0) - 97; // 0..7
            var rank = parseInt(sq[1], 10) - 1; // 0..7
            var col = isFlipped ? (7 - file) : file;
            var row = isFlipped ? rank : (7 - rank);
            return { x: col * 40 + 20, y: row * 40 + 20 };
        }

        var p1 = sqCenter(fromSq.toLowerCase());
        var p2 = sqCenter(toSq.toLowerCase());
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
            '  stroke="rgba(129, 182, 76, 0.92)" stroke-width="7" stroke-linecap="round" ' +
            '  marker-end="url(#jc-tac-arrowhead)" />';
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
            "#jc-native-tactics-bar { display:none; background:#1c1b18; border:1px solid #383530; border-radius:8px; padding:9px 10px; margin-top:4px; width:100%; box-sizing:border-box; }",
            "body.jc-tactics-active #jc-native-tactics-bar { display:block !important; }",
            ".jc-tac-top { display:flex; justify-content:space-between; align-items:center; gap:6px; margin-bottom:7px; }",
            ".jc-tac-badges { display:flex; flex-wrap:wrap; gap:5px; align-items:center; }",
            ".jc-tac-pill { background:#262421; border:1px solid #3c3934; color:#e6e6e6; padding:3px 7px; border-radius:10px; font-size:10.5px; font-weight:700; }",
            ".jc-tac-pill.green { background:#1e2b18; border-color:#81b64c; color:#a4e066; }",
            ".jc-tac-pill.gold { background:#2b2415; border-color:#f0c15c; color:#f0c15c; }",
            ".jc-tac-msg { background:#161512; border-left:3px solid #81b64c; color:#f0f0f0; padding:7px 9px; border-radius:5px; font-size:12px; font-weight:600; line-height:1.35; margin-bottom:7px; text-align:left; }",
            ".jc-tac-msg.err { border-left-color:#e63946; color:#ffb3b8; }",
            ".jc-tac-msg.win { border-left-color:#f0c15c; background:#232016; color:#ffe69c; }",
            ".jc-tac-controls { display:grid; grid-template-columns:repeat(4, 1fr); gap:5px; }",
            ".jc-tac-btn { background:#2b2926; border:1px solid #45423d; color:#fff; padding:8px 4px; border-radius:6px; font-size:11.5px; font-weight:700; cursor:pointer; text-align:center; }",
            ".jc-tac-btn:active { transform:scale(0.98); }",
            ".jc-tac-btn.primary { background:#81b64c; border-color:#81b64c; color:#111; grid-column:span 4; padding:9px; font-size:12.5px; }",
            ".jc-tac-btn.hint { background:#253342; border-color:#5c9ded; color:#9ecbff; }",
            ".jc-tac-btn.exit { background:#361e1e; border-color:#ca3431; color:#ff9494; padding:3px 8px; font-size:10.5px; }",
            ".jc-tac-filters { display:grid; grid-template-columns:1fr 1fr; gap:6px; margin-top:7px; }",
            ".jc-tac-filters select { width:100%; background:#161512; border:1px solid #3c3934; color:#fff; padding:6px 7px; border-radius:5px; font-size:11px; }",
            "#jc-daily-puzzle-popup { position:fixed; inset:0; background:rgba(0,0,0,0.75); z-index:99999; display:none; align-items:center; justify-content:center; padding:16px; }",
            ".jc-daily-card { background:#1e1d1a; border:1px solid #81b64c; border-radius:12px; max-width:350px; width:100%; padding:16px; box-shadow:0 12px 32px rgba(0,0,0,0.7); text-align:left; color:#fff; }",
            ".jc-daily-head { display:flex; justify-content:space-between; align-items:center; margin-bottom:8px; }",
            ".jc-daily-close { background:#2c2a26; border:1px solid #444; color:#ccc; width:28px; height:28px; border-radius:50%; font-size:14px; cursor:pointer; }"
        ].join("\n");
        document.head.appendChild(st);
    }

    function buildTacticsUI() {
        injectStyles();
        var anchor = document.getElementById("front-match-bar");
        if (anchor && !document.getElementById("jc-native-tactics-bar")) {
            var bar = document.createElement("div");
            bar.id = "jc-native-tactics-bar";
            bar.innerHTML = [
                '<div class="jc-tac-top">',
                '  <div class="jc-tac-badges">',
                '    <span class="jc-tac-pill gold" id="jc-tac-rating-pill">★ Puzzle: --</span>',
                '    <span class="jc-tac-pill green" id="jc-tac-elo-pill">🏆 My Elo: ' + tacticsState.userElo + '</span>',
                '    <span class="jc-tac-pill" id="jc-tac-streak-pill">🔥 0</span>',
                '    <span class="jc-tac-pill green" id="jc-tac-db-pill">59.3L DB</span>',
                '  </div>',
                '  <button type="button" class="jc-tac-btn exit" onclick="exitNativeTacticsMode()">✕ Exit</button>',
                '</div>',
                '<div class="jc-tac-msg" id="jc-tac-coach-msg">Loading puzzle...</div>',
                '<div class="jc-tac-controls">',
                '  <button type="button" class="jc-tac-btn hint" onclick="requestHint()">💡 Hint</button>',
                '  <button type="button" class="jc-tac-btn" onclick="retryCurrentPuzzle()">↺ Retry</button>',
                '  <button type="button" class="jc-tac-btn" onclick="flipBoardUI()">⇄ Flip</button>',
                '  <button type="button" class="jc-tac-btn" onclick="skipNativePuzzle()">⏭ Skip</button>',
                '  <button type="button" class="jc-tac-btn primary" id="jc-tac-next-btn" onclick="fetchNextNativePuzzle()">Next Puzzle →</button>',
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

        if (!document.getElementById("jc-daily-puzzle-popup")) {
            var pop = document.createElement("div");
            pop.id = "jc-daily-puzzle-popup";
            pop.innerHTML = [
                '<div class="jc-daily-card">',
                '  <div class="jc-daily-head">',
                '    <div>',
                '      <div style="color:#81b64c;font-size:10.5px;font-weight:800;text-transform:uppercase;">📅 Daily Tactics Challenge</div>',
                '      <div style="font-size:16px;font-weight:800;margin-top:2px;" id="jc-daily-date-label">Today\'s Puzzle Ready</div>',
                '    </div>',
                '    <button type="button" class="jc-daily-close" onclick="dismissDailyPuzzlePopup()" title="Close">✕</button>',
                '  </div>',
                '  <div style="font-size:12px;color:#cfcfcf;line-height:1.45;margin-bottom:12px;">',
                '    Aaj ka Daily Puzzle aapke asli Johnny Chess board (sound, move trail aur hint arrows ke saath) par taiyar hai.',
                '  </div>',
                '  <div style="display:flex;gap:8px;">',
                '    <button type="button" class="jc-tac-btn primary" style="grid-column:auto;flex:2;padding:9px;" onclick="acceptDailyPuzzlePopup()">▶ Solve on Main Board</button>',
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

    function loadPuzzleOnNativeBoard(pzData) {
        if (!pzData || typeof game === "undefined") return;
        tacticsState.currentPuzzle = pzData;

        var fenInitial = pzData.fen_initial || "";
        var fenAfter = pzData.fen_after_setup || pzData.fen || "";
        var setupUci = pzData.setup_move || "";

        if (!fenInitial && !fenAfter) {
            setCoachMsg("Puzzle FEN missing — loading next...", "err");
            return;
        }

        clearTacticsArrow();
        if (typeof clearCustomAnnotations === "function") clearCustomAnnotations();

        game.reset();
        window.gameHistory = [];
        window.historyIndex = 0;

        if (fenInitial && setupUci && setupUci.length >= 4 && game.load(fenInitial)) {
            window.gameHistory.push({
                fen: game.fen(),
                move: null,
                moveObj: null,
                soundType: "move",
                evalScore: 50.0,
                evalText: "0.0",
                cp: 0
            });
            var sFrom = setupUci.slice(0, 2);
            var sTo = setupUci.slice(2, 4);
            var sPromo = setupUci.length > 4 ? setupUci[4] : undefined;
            var setupMoveObj = game.move({ from: sFrom, to: sTo, promotion: sPromo });
            if (setupMoveObj) {
                window.gameHistory.push({
                    fen: game.fen(),
                    move: setupMoveObj.san,
                    moveObj: setupMoveObj,
                    soundType: setupMoveObj.captured ? "capture" : "move",
                    evalScore: 50.0,
                    evalText: "0.0",
                    cp: 0
                });
                window.historyIndex = 1;
                if (typeof playSoundForMove === "function") {
                    try { playSoundForMove(setupMoveObj); } catch (e) {}
                }
            } else if (fenAfter) {
                game.load(fenAfter);
                window.gameHistory = [{ fen: game.fen(), move: null, moveObj: null, soundType: "move", evalScore: 50.0, evalText: "0.0", cp: 0 }];
                window.historyIndex = 0;
            }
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
        }

        var sideToMove = game.turn();
        window.playerColor = sideToMove;
        window.currentBoardOrientation = sideToMove;
        if (typeof isAnalysisBranchMode !== "undefined") window.isAnalysisBranchMode = false;

        var themeList = Array.isArray(pzData.themes)
            ? pzData.themes
            : String(pzData.themes || pzData.theme || "Tactics").split(/[,\s]+/).filter(Boolean);

        window.activePuzzle = {
            id: pzData.puzzle_id || pzData.id || "PZ",
            rating: pzData.rating || tacticsState.targetRating,
            theme: themeList.join(", ") || "Tactics",
            initialFen: game.fen(),
            userStep: 0,
            totalUserMoves: parseInt(pzData.total_user_moves || "1", 10),
            isRunning: true,
            usedHint: false,
            firstAttempt: true,
            busy: false
        };

        if (typeof renderBoard === "function") renderBoard();
        syncBadges();

        var turnLabel = (sideToMove === "w") ? "White to move" : "Black to move";
        var themeShort = themeList[0] || "Tactics";
        var setupNote = pzData.setup_move_san ? (" (Opp: " + pzData.setup_move_san + ")") : "";
        setCoachMsg("🧩 " + turnLabel + setupNote + " • " + themeShort + " • " + window.activePuzzle.rating + " Elo", "");
    }

    // Native board move intercept
    window.checkPuzzlePlayerMove = function(userMoveUci) {
        if (!window.activePuzzle || !window.activePuzzle.isRunning) return false;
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
        clearTacticsArrow();
        setCoachMsg("Checking move...", "");

        var controller = (typeof AbortController !== "undefined") ? new AbortController() : null;
        var timer = setTimeout(function() { if (controller) controller.abort(); }, 6000);

        fetch("/api/puzzles/validate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            signal: controller ? controller.signal : undefined,
            body: JSON.stringify({
                puzzle_id: pz.id,
                step_index: apiStepIndex(pz.userStep),
                move_uci: userMoveUci,
                mode: tacticsState.mode,
                used_hint: !!pz.usedHint,
                first_attempt: !!pz.firstAttempt
            })
        })
        .then(function(r) {
            clearTimeout(timer);
            return r.json();
        })
        .then(function(res) {
            pz.busy = false;
            if (res && res.profile && res.profile.streak !== undefined) {
                tacticsState.streak = res.profile.streak;
                localStorage.setItem("jc_tactics_streak", String(tacticsState.streak));
                syncBadges();
            }

            var isCorrect = !!(res && (res.correct === true || res.valid === true || res.status === "correct" || res.status === "solved"));
            if (isCorrect) {
                pz.userStep++;
                var isSolved = !!(res.solved === true || res.completed === true || res.status === "solved" || pz.userStep >= pz.totalUserMoves);
                var coachNote = res.message || res.explanation || res.feedback || "";

                if (isSolved) {
                    pz.isRunning = false;
                    if (tacticsState.rushActive) {
                        tacticsState.rushScore++;
                        syncBadges();
                        setCoachMsg("⚡ Rush +1! Loading next...", "win");
                        if (typeof playSound === "function") playSound("game-end");
                        setTimeout(function() { window.fetchNextNativePuzzle(); }, 500);
                    } else {
                        setCoachMsg("🏆 Solved! (" + pz.rating + " Elo)" + (coachNote ? " — " + coachNote : " — Tap Next Puzzle!"), "win");
                        if (typeof playSound === "function") playSound("game-end");
                    }
                    return;
                }

                setCoachMsg("✓ Best move! Opponent replying...", "");
                var oppUci = res.reply_move || res.reply_uci || res.opponent_move || res.next_move || "";
                if (oppUci && oppUci.length >= 4) {
                    setTimeout(function() {
                        if (!window.activePuzzle || !window.activePuzzle.isRunning) return;
                        var from = oppUci.slice(0, 2);
                        var to = oppUci.slice(2, 4);
                        var promo = oppUci.length > 4 ? oppUci[4] : undefined;
                        var mObj = game.move({ from: from, to: to, promotion: promo });
                        if (mObj) {
                            window.gameHistory.push({
                                fen: game.fen(),
                                move: mObj.san,
                                moveObj: mObj,
                                soundType: mObj.captured ? "capture" : "move",
                                evalScore: 50.0,
                                evalText: "0.0",
                                cp: 0
                            });
                            window.historyIndex = window.gameHistory.length - 1;
                            if (typeof renderBoard === "function") renderBoard();
                            if (typeof playSoundForMove === "function") playSoundForMove(mObj);
                            setCoachMsg("✓ Opponent played " + mObj.san + ". Find the next winning move!", "");
                        }
                    }, 380);
                }
            } else {
                pz.firstAttempt = false;
                var errNote = (res && (res.message || res.feedback)) || "✘ Not the best move! Try again or tap 💡 Hint.";
                setTimeout(function() {
                    game.undo();
                    if (window.gameHistory && window.gameHistory.length > 1) {
                        window.gameHistory.pop();
                        window.historyIndex = window.gameHistory.length - 1;
                    }
                    if (typeof renderBoard === "function") renderBoard();
                    if (typeof playSound === "function") playSound("illegal");
                    setCoachMsg(errNote, "err");
                }, 200);
            }
        })
        .catch(function() {
            clearTimeout(timer);
            pz.busy = false;
            game.undo();
            if (window.gameHistory && window.gameHistory.length > 1) {
                window.gameHistory.pop();
                window.historyIndex = window.gameHistory.length - 1;
            }
            if (typeof renderBoard === "function") renderBoard();
            setCoachMsg("Validation timeout — move reverted, try again.", "err");
        });

        return true;
    };

    window.retryCurrentPuzzle = function() {
        var pz = window.activePuzzle;
        if (!pz || !pz.initialFen || typeof game === "undefined") return;
        clearTacticsArrow();
        game.reset();
        game.load(pz.initialFen);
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
        pz.userStep = 0;
        pz.isRunning = true;
        pz.busy = false;
        if (typeof renderBoard === "function") renderBoard();
        setCoachMsg("↺ Puzzle restarted! Find the best move.", "");
    };

    var _origHint = window.requestHint;
    window.requestHint = function() {
        if (window.activePuzzle && window.activePuzzle.isRunning) {
            var pz = window.activePuzzle;
            pz.usedHint = true;
            setCoachMsg("💡 Drawing hint arrow...", "");
            fetch("/api/puzzles/hint", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    puzzle_id: pz.id,
                    step_index: apiStepIndex(pz.userStep),
                    level: 2
                })
            })
            .then(function(r) { return r.json(); })
            .then(function(res) {
                var uci = "";
                if (res) {
                    uci = res.uci || res.move_uci || res.hint_uci || res.best_move || res.move || "";
                    if (!uci) {
                        // Scan any string property matching UCI square pattern
                        for (var k in res) {
                            if (typeof res[k] === "string" && /^[a-h][1-8][a-h][1-8][qrbn]?$/i.test(res[k].trim())) {
                                uci = res[k].trim();
                                break;
                            }
                        }
                    }
                }
                var from = (res && (res.from || res.from_sq || res.arrow_from)) || (uci.length >= 4 ? uci.slice(0, 2) : "");
                var to = (res && (res.to || res.to_sq || res.arrow_to)) || (uci.length >= 4 ? uci.slice(2, 4) : "");
                if (from && to) {
                    drawTacticsArrow(from, to);
                    setCoachMsg("💡 Hint Arrow: " + from.toUpperCase() + " → " + to.toUpperCase(), "");
                } else {
                    var txt = (res && (res.hint || res.message || res.text)) || "Look for a forcing check or capture!";
                    setCoachMsg("💡 Hint: " + txt, "");
                }
            })
            .catch(function() {
                setCoachMsg("Could not fetch hint.", "err");
            });
            return;
        }
        if (typeof _origHint === "function") _origHint();
    };

    window.fetchNextNativePuzzle = function() {
        buildTacticsUI();
        var url = "/api/puzzles/next?mode=" + encodeURIComponent(tacticsState.mode);
        if (tacticsState.theme) url += "&theme=" + encodeURIComponent(tacticsState.theme);
        if (tacticsState.rushActive) url += "&rush_step=" + tacticsState.rushScore;

        setCoachMsg("⏳ Loading puzzle (" + tacticsState.targetRating + " Elo)...", "");
        fetch(url)
            .then(function(r) { return r.json(); })
            .then(function(data) {
                if (data && data.profile && data.profile.streak !== undefined) {
                    tacticsState.streak = data.profile.streak;
                }
                if (data && data.ok && data.puzzle) {
                    loadPuzzleOnNativeBoard(data.puzzle);
                } else {
                    setCoachMsg("Could not load puzzle — check bundle status.", "err");
                }
            })
            .catch(function() {
                setCoachMsg("Server connection error.", "err");
            });
    };

    window.skipNativePuzzle = function() {
        if (window.activePuzzle && window.activePuzzle.id) {
            fetch("/api/puzzles/skip", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ puzzle_id: window.activePuzzle.id })
            }).catch(function() {});
        }
        tacticsState.streak = 0;
        syncBadges();
        window.fetchNextNativePuzzle();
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
        window.fetchNextNativePuzzle();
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
            if (tacticsState.active) window.fetchNextNativePuzzle();
        });
    };

    window.enterNativeTacticsMode = function(opts) {
        buildTacticsUI();
        if (!tacticsState.active && typeof game !== "undefined") {
            tacticsState.savedMatch = {
                fen: game.fen(),
                history: (window.gameHistory || []).slice(),
                idx: window.historyIndex || 0,
                playerColor: window.playerColor || "w"
            };
        }
        tacticsState.active = true;
        document.body.classList.add("jc-tactics-active");

        if (opts && opts.mode) {
            tacticsState.mode = opts.mode;
            tacticsState.theme = opts.theme || "";
            var sel = document.getElementById("jc-tac-mode-select");
            if (sel) sel.value = opts.mode;
        }
        syncBadges();
        refreshDashboardInfo();
        pushRatingToBackend(function() {
            window.fetchNextNativePuzzle();
        });
    };

    window.exitNativeTacticsMode = function() {
        tacticsState.active = false;
        document.body.classList.remove("jc-tactics-active");
        if (tacticsState.rushTimerId) {
            clearInterval(tacticsState.rushTimerId);
            tacticsState.rushTimerId = null;
        }
        tacticsState.rushActive = false;
        if (window.activePuzzle) window.activePuzzle.isRunning = false;
        clearTacticsArrow();

        if (tacticsState.savedMatch && typeof game !== "undefined") {
            game.load(tacticsState.savedMatch.fen);
            window.gameHistory = tacticsState.savedMatch.history;
            window.historyIndex = tacticsState.savedMatch.idx;
            window.playerColor = tacticsState.savedMatch.playerColor;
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
        pushRatingToBackend(refreshDashboardInfo);

        var autoChk = document.getElementById("setting-auto-daily-puzzle");
        if (autoChk) {
            autoChk.checked = (localStorage.getItem("jc_auto_daily_popup") !== "off");
        }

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
