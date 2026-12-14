(function() {
    "use strict";

    var STEP_MODE = "zero";

    var tacticsState = {
        active: false,
        mode: "rated",
        theme: "",
        targetRating: parseInt(localStorage.getItem("jc_tactics_target_elo") || "1200", 10),
        userElo: parseInt(localStorage.getItem("jc_tactics_user_elo") || "1200", 10),
        streak: parseInt(localStorage.getItem("jc_tactics_streak") || "0", 10),
        bundleTotal: 0,
        bundleMode: "starter_pack",
        rushActive: false,
        rushScore: 0,
        rushSecondsLeft: 180,
        rushTimerId: null,
        savedMatch: null,
        currentPuzzle: null
    };

    function todayKey() {
        var d = new Date();
        var y = d.getFullYear();
        var m = String(d.getMonth() + 1).padStart(2, "0");
        var day = String(d.getDate()).padStart(2, "0");
        return y + "-" + m + "-" + day;
    }

    function apiStepIndex(userStep) {
        return (STEP_MODE === "ply") ? (userStep * 2 + 1) : userStep;
    }

    function injectStyles() {
        if (document.getElementById("jc-native-tactics-css")) return;
        var st = document.createElement("style");
        st.id = "jc-native-tactics-css";
        st.textContent = [
            "#jc-native-tactics-bar { display:none; background:#1c1b18; border:1px solid #383530; border-radius:8px; padding:10px; margin-top:6px; width:100%; box-sizing:border-box; }",
            "#jc-native-tactics-bar.active { display:block; }",
            ".jc-tac-top { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:6px; margin-bottom:8px; }",
            ".jc-tac-badges { display:flex; flex-wrap:wrap; gap:5px; align-items:center; }",
            ".jc-tac-pill { background:#262421; border:1px solid #3c3934; color:#e6e6e6; padding:3px 8px; border-radius:12px; font-size:11px; font-weight:700; }",
            ".jc-tac-pill.green { background:#1e2b18; border-color:#81b64c; color:#a4e066; }",
            ".jc-tac-pill.gold { background:#2b2415; border-color:#f0c15c; color:#f0c15c; }",
            ".jc-tac-msg { background:#161512; border-left:3px solid #81b64c; color:#eaeaea; padding:8px 10px; border-radius:5px; font-size:12px; line-height:1.4; margin-bottom:8px; text-align:left; }",
            ".jc-tac-msg.err { border-left-color:#e63946; color:#ffb3b8; }",
            ".jc-tac-msg.win { border-left-color:#f0c15c; background:#232016; }",
            ".jc-tac-controls { display:flex; flex-wrap:wrap; gap:6px; align-items:center; }",
            ".jc-tac-btn { flex:1 1 auto; min-width:62px; background:#2b2926; border:1px solid #45423d; color:#fff; padding:8px 10px; border-radius:6px; font-size:12px; font-weight:700; cursor:pointer; }",
            ".jc-tac-btn:hover { background:#383530; }",
            ".jc-tac-btn.primary { background:#81b64c; border-color:#81b64c; color:#111; }",
            ".jc-tac-btn.hint { background:#253342; border-color:#5c9ded; color:#9ecbff; }",
            ".jc-tac-btn.exit { background:#361e1e; border-color:#ca3431; color:#ff9494; }",
            ".jc-tac-filters { display:flex; gap:6px; margin-top:8px; }",
            ".jc-tac-filters select { flex:1; background:#161512; border:1px solid #3c3934; color:#fff; padding:6px 8px; border-radius:5px; font-size:11.5px; }",
            "#jc-daily-puzzle-popup { position:fixed; inset:0; background:rgba(0,0,0,0.72); z-index:99999; display:none; align-items:center; justify-content:center; padding:16px; }",
            ".jc-daily-card { background:#1e1d1a; border:1px solid #81b64c; border-radius:12px; max-width:360px; width:100%; padding:18px; box-shadow:0 12px 32px rgba(0,0,0,0.65); text-align:left; color:#fff; }",
            ".jc-daily-head { display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; }",
            ".jc-daily-close { background:#2c2a26; border:1px solid #444; color:#ccc; width:30px; height:30px; border-radius:50%; font-size:15px; cursor:pointer; }"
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
                '    <span class="jc-tac-pill gold" id="jc-tac-rating-pill">★ Rating: --</span>',
                '    <span class="jc-tac-pill green" id="jc-tac-elo-pill">🏆 Elo: 1200</span>',
                '    <span class="jc-tac-pill" id="jc-tac-streak-pill">🔥 0</span>',
                '    <span class="jc-tac-pill" id="jc-tac-db-pill">59.3L DB</span>',
                '  </div>',
                '  <button type="button" class="jc-tac-btn exit" style="flex:0 0 auto;padding:4px 9px;font-size:11px;" onclick="exitNativeTacticsMode()">✕ Exit Tactics</button>',
                '</div>',
                '<div class="jc-tac-msg" id="jc-tac-coach-msg">Loading tactics puzzle on main board...</div>',
                '<div class="jc-tac-controls">',
                '  <button type="button" class="jc-tac-btn hint" onclick="requestHint()">💡 Hint Arrow</button>',
                '  <button type="button" class="jc-tac-btn" onclick="retryCurrentPuzzle()">↺ Retry</button>',
                '  <button type="button" class="jc-tac-btn" onclick="flipBoardUI()">⇄ Flip</button>',
                '  <button type="button" class="jc-tac-btn" onclick="skipNativePuzzle()">⏭ Skip</button>',
                '  <button type="button" class="jc-tac-btn primary" id="jc-tac-next-btn" onclick="fetchNextNativePuzzle()">Next Puzzle →</button>',
                '</div>',
                '<div class="jc-tac-filters">',
                '  <select id="jc-tac-mode-select" onchange="onNativeTacticsFilterChange()">',
                '    <option value="rated">🎯 Rated Tactics (Auto Elo)</option>',
                '    <option value="daily">📅 Daily Puzzle</option>',
                '    <option value="rush_3m">⚡ Puzzle Rush (3 Min)</option>',
                '    <option value="theme:mateIn1">👑 Mate in 1</option>',
                '    <option value="theme:mateIn2">⚔️ Mate in 2</option>',
                '    <option value="theme:fork">🍴 Fork Tactics</option>',
                '    <option value="theme:pin">📌 Pin & Skewer</option>',
                '    <option value="theme:sacrifice">🔥 Sacrifice</option>',
                '    <option value="theme:endgame">🏁 Endgame</option>',
                '  </select>',
                '  <select id="jc-tac-rating-select" onchange="onNativeTacticsRatingChange()">',
                '    <option value="400">400 Elo (Beginner)</option>',
                '    <option value="800">800 Elo (Casual)</option>',
                '    <option value="1000">1000 Elo (Club)</option>',
                '    <option value="1200" selected>1200 Elo (Intermediate)</option>',
                '    <option value="1500">1500 Elo (Tournament)</option>',
                '    <option value="1800">1800 Elo (Advanced)</option>',
                '    <option value="2100">2100 Elo (Master)</option>',
                '    <option value="2400">2400 Elo (GM Level)</option>',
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
                '      <div style="color:#81b64c;font-size:11px;font-weight:800;text-transform:uppercase;letter-spacing:0.6px;">📅 Daily Tactics Challenge</div>',
                '      <div style="font-size:17px;font-weight:800;margin-top:2px;" id="jc-daily-date-label">Today\'s Puzzle Ready</div>',
                '    </div>',
                '    <button type="button" class="jc-daily-close" onclick="dismissDailyPuzzlePopup()" title="Close">✕</button>',
                '  </div>',
                '  <div style="font-size:12.5px;color:#cfcfcf;line-height:1.45;margin-bottom:14px;">',
                '    Naya din shuru ho gaya hai! Aaj ka Daily Puzzle aapke asli Johnny Chess board (sound, trail aur hint arrows ke saath) par taiyar hai.',
                '  </div>',
                '  <div style="display:flex;gap:8px;">',
                '    <button type="button" class="jc-tac-btn primary" style="flex:2;padding:10px;" onclick="acceptDailyPuzzlePopup()">▶ Solve on Main Board</button>',
                '    <button type="button" class="jc-tac-btn" style="flex:1;padding:10px;" onclick="dismissDailyPuzzlePopup()">Close</button>',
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
        if (typeof safeText === "function") safeText("status", text);
    }

    function syncBadges() {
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
                : ("🔥 Streak: " + tacticsState.streak);
        }
        if (dEl) {
            if (tacticsState.bundleMode === "full_bundle" && tacticsState.bundleTotal > 0) {
                dEl.textContent = "59.3L Bundle ✓";
                dEl.className = "jc-tac-pill green";
            } else {
                dEl.textContent = "Starter 2K";
            }
        }
        var rSel = document.getElementById("jc-tac-rating-select");
        if (rSel) rSel.value = String(tacticsState.targetRating);
        var setRating = document.getElementById("setting-tactics-rating");
        if (setRating) setRating.value = String(tacticsState.targetRating);
    }

    function refreshDashboardInfo() {
        fetch("/api/puzzles/dashboard")
            .then(function(r) { return r.json(); })
            .then(function(data) {
                if (data && data.profile) {
                    if (data.profile.puzzle_elo) tacticsState.userElo = data.profile.puzzle_elo;
                    if (data.profile.target_rating) tacticsState.targetRating = data.profile.target_rating;
                    if (data.profile.streak !== undefined) tacticsState.streak = data.profile.streak;
                }
                if (data && data.source) {
                    tacticsState.bundleMode = data.source.mode || "starter_pack";
                    tacticsState.bundleTotal = data.source.total_puzzles || 0;
                    var badge = document.getElementById("setting-tactics-db-status");
                    if (badge) {
                        badge.textContent = (tacticsState.bundleMode === "full_bundle")
                            ? ("Connected: " + tacticsState.bundleTotal.toLocaleString() + " Puzzles (RAM Buffer Active)")
                            : (data.source.extracting ? "Extracting 59.3L Bundle in background..." : "Starter Pack (2,000 Puzzles)");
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
            setCoachMsg("Puzzle FEN missing — trying next...", "err");
            return;
        }

        if (typeof clearArrows === "function") clearArrows();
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
            hintLevel: 0,
            firstAttempt: true,
            busy: false
        };

        if (typeof renderBoard === "function") renderBoard();
        syncBadges();

        var turnLabel = (sideToMove === "w") ? "White to move" : "Black to move";
        var themeShort = themeList[0] || "Tactics";
        var setupNote = pzData.setup_move_san ? (" (Opponent played " + pzData.setup_move_san + ")") : "";
        setCoachMsg("🧩 " + turnLabel + setupNote + " • " + themeShort + " • " + window.activePuzzle.rating + " Elo", "");
    }

    // Native board move intercept (called by mod_core.js after user moves on #board)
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
        if (typeof clearArrows === "function") clearArrows();
        setCoachMsg("Checking move...", "");

        fetch("/api/puzzles/validate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                puzzle_id: pz.id,
                step_index: apiStepIndex(pz.userStep),
                move_uci: userMoveUci,
                mode: tacticsState.mode,
                used_hint: !!pz.usedHint,
                first_attempt: !!pz.firstAttempt
            })
        })
        .then(function(r) { return r.json(); })
        .then(function(res) {
            pz.busy = false;
            if (res && res.profile) {
                tacticsState.userElo = res.profile.puzzle_elo || tacticsState.userElo;
                tacticsState.streak = res.profile.streak || 0;
                localStorage.setItem("jc_tactics_user_elo", String(tacticsState.userElo));
                localStorage.setItem("jc_tactics_streak", String(tacticsState.streak));
                syncBadges();
            }

            var isCorrect = !!(res && (res.correct === true || res.valid === true));
            if (isCorrect) {
                pz.userStep++;
                pz.hintLevel = 0;
                var isSolved = !!(res.solved === true || res.completed === true || pz.userStep >= pz.totalUserMoves);
                var coachNote = res.message || res.explanation || res.feedback || "";

                if (isSolved) {
                    pz.isRunning = false;
                    if (tacticsState.rushActive) {
                        tacticsState.rushScore++;
                        syncBadges();
                        setCoachMsg("⚡ Rush +1! Loading next puzzle...", "win");
                        if (typeof playSound === "function") playSound("game-end");
                        setTimeout(function() { window.fetchNextNativePuzzle(); }, 550);
                    } else {
                        var winMsg = "🏆 Brilliant! Puzzle Solved (" + pz.rating + " Elo)" + (coachNote ? " — " + coachNote : " — Tap Next Puzzle!");
                        setCoachMsg(winMsg, "win");
                        if (typeof playSound === "function") playSound("game-end");
                    }
                    return;
                }

                setCoachMsg("✓ Best move!" + (coachNote ? " " + coachNote : " Opponent replying..."), "");
                var oppUci = res.reply_move || res.opponent_move || res.reply_uci || res.next_move || "";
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
                    }, 400);
                }
            } else {
                pz.firstAttempt = false;
                var errNote = (res && (res.message || res.feedback)) || "✘ Not the best move! Try again or tap Hint Arrow.";
                setTimeout(function() {
                    game.undo();
                    if (window.gameHistory && window.gameHistory.length > 1) {
                        window.gameHistory.pop();
                        window.historyIndex = window.gameHistory.length - 1;
                    }
                    if (typeof renderBoard === "function") renderBoard();
                    if (typeof playSound === "function") playSound("illegal");
                    setCoachMsg(errNote, "err");
                }, 220);
            }
        })
        .catch(function() {
            pz.busy = false;
            setCoachMsg("Validation error — check server connection.", "err");
        });

        return true;
    };

    window.retryCurrentPuzzle = function() {
        var pz = window.activePuzzle;
        if (!pz || !pz.initialFen || typeof game === "undefined") return;
        if (typeof clearArrows === "function") clearArrows();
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
        pz.hintLevel = 0;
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
            pz.hintLevel = Math.min(2, (pz.hintLevel || 0) + 1);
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
                var uci = (res && (res.uci || res.move_uci || res.hint_uci)) || "";
                var from = (res && (res.from || res.arrow_from)) || (uci.length >= 4 ? uci.slice(0, 2) : "");
                var to = (res && (res.to || res.arrow_to)) || (uci.length >= 4 ? uci.slice(2, 4) : "");
                if (from && to && typeof window.drawArrow === "function") {
                    window.drawArrow(from, to, "rgba(129, 182, 76, 0.92)");
                }
                var txt = (res && (res.hint || res.message || res.text)) || (from && to ? ("Move " + from.toUpperCase() + " → " + to.toUpperCase()) : "Look for a forcing check or capture!");
                setCoachMsg("💡 Hint: " + txt, "");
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

        setCoachMsg("⏳ Loading puzzle from 59.3L database...", "");
        fetch(url)
            .then(function(r) { return r.json(); })
            .then(function(data) {
                if (data && data.profile) {
                    tacticsState.userElo = data.profile.puzzle_elo || tacticsState.userElo;
                    tacticsState.streak = data.profile.streak || tacticsState.streak;
                }
                if (data && data.ok && data.puzzle) {
                    loadPuzzleOnNativeBoard(data.puzzle);
                } else {
                    setCoachMsg("Could not load puzzle — check bundle status in Settings.", "err");
                }
            })
            .catch(function() {
                setCoachMsg("Server connection error while loading puzzle.", "err");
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

    window.onNativeTacticsRatingChange = function(overrideRating) {
        var r = overrideRating;
        if (!r) {
            var sel = document.getElementById("jc-tac-rating-select");
            r = sel ? parseInt(sel.value, 10) : 1200;
        }
        tacticsState.targetRating = r;
        localStorage.setItem("jc_tactics_target_elo", String(r));
        syncBadges();
        fetch("/api/puzzles/config", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ rating: r })
        }).then(function() {
            if (tacticsState.active) window.fetchNextNativePuzzle();
        }).catch(function() {});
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
        var matchBar = document.getElementById("front-match-bar");
        var tacBar = document.getElementById("jc-native-tactics-bar");
        if (matchBar) matchBar.style.display = "none";
        if (tacBar) tacBar.classList.add("active");

        if (opts && opts.mode) {
            tacticsState.mode = opts.mode;
            tacticsState.theme = opts.theme || "";
            var sel = document.getElementById("jc-tac-mode-select");
            if (sel) sel.value = opts.mode;
        }
        refreshDashboardInfo();
        window.fetchNextNativePuzzle();
    };

    window.exitNativeTacticsMode = function() {
        tacticsState.active = false;
        if (tacticsState.rushTimerId) {
            clearInterval(tacticsState.rushTimerId);
            tacticsState.rushTimerId = null;
        }
        tacticsState.rushActive = false;
        if (window.activePuzzle) window.activePuzzle.isRunning = false;
        if (typeof clearArrows === "function") clearArrows();

        var matchBar = document.getElementById("front-match-bar");
        var tacBar = document.getElementById("jc-native-tactics-bar");
        if (tacBar) tacBar.classList.remove("active");
        if (matchBar) matchBar.style.display = "";

        if (tacticsState.savedMatch && typeof game !== "undefined") {
            game.load(tacticsState.savedMatch.fen);
            window.gameHistory = tacticsState.savedMatch.history;
            window.historyIndex = tacticsState.savedMatch.idx;
            window.playerColor = tacticsState.savedMatch.playerColor;
            window.currentBoardOrientation = window.playerColor;
            if (typeof renderBoard === "function") renderBoard();
        }
        setCoachMsg("Returned to standard game mode.", "");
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
        refreshDashboardInfo();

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
