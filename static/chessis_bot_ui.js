/* ============================================================================
   static/chessis_bot_ui.js (v4.4 Complete)
   - Chess.com-style GM Opening Variety (CSCP v2 Trie first + Polyglot deeper fallback)
     with optional Pure Engine toggle in Settings
   - Full 34-bot ELO/personality lock (never resets Kasimir 3300 to Mara)
   - Analysis Free-Play ("What-If") mainline protection + Back to Real Game button
   - Auto-Hardware Detection + Live Engine Config Sync + Book Delay + Explainer
   ============================================================================ */

(function() {
    "use strict";

    var TIER_ORDER = [
        { id: "rookies",  label: "Rookies"  },
        { id: "club",     label: "Club"     },
        { id: "advanced", label: "Advanced" },
        { id: "experts",  label: "Experts"  },
        { id: "masters",  label: "Masters"  }
    ];

    var DEFAULT_EXTRA_AUDIO = {
        challenge: "audio/challenge_chime.mp3",
        genius: "audio/genius_sparkle.ogg",
        low_time_beep: "audio/low_time_beep.ogg"
    };

    var savedActive = localStorage.getItem("chessis_v4_active_bot")
        || localStorage.getItem("chessis_v3_active_bot")
        || "bot_04_natural_mara";
    var savedSelected = localStorage.getItem("chessis_v4_selected_bot")
        || localStorage.getItem("chessis_v3_selected_bot")
        || savedActive;

    var ChessisState = {
        manifest: null,
        hardware: null,
        autoHardware: localStorage.getItem("chessis_auto_hardware") !== "off",
        engineBinary: localStorage.getItem("chessis_engine_binary") || "auto",
        explainerLang: localStorage.getItem("chessis_explainer_lang") || "en",
        openingMode: localStorage.getItem("chessis_opening_mode") || "variety",
        bvbEditSlot: "w",
        bvbWhiteBotId: localStorage.getItem("chessis_bvb_white_bot") || "bot_04_natural_mara",
        bvbBlackBotId: localStorage.getItem("chessis_bvb_black_bot") || "bot_10_natural_kasimir",
        bveBotId: localStorage.getItem("chessis_bve_bot") || "bot_10_natural_kasimir",
        bveBotSide: localStorage.getItem("chessis_bve_side") || "w",
        bveEngineCfg: { path: "", preset: "sf15", name: "Stockfish 15" },
        botsList: [],
        botsByTier: {},
        botsMap: {},
        tierMeta: [],
        pieceThemes: {},
        audioPacks: {},
        extraAudio: Object.assign({}, DEFAULT_EXTRA_AUDIO),
        selectedBotId: savedSelected,
        activeBotId: savedActive,
        activeTier: localStorage.getItem("chessis_v4_active_tier")
            || localStorage.getItem("chessis_v3_active_tier")
            || "club",
        pieceTheme: localStorage.getItem("saved_chess_piece_style") || "chessis",
        soundPack: localStorage.getItem("chessis_sound_pack") || "chesscom",
        audioCache: {},
        isBotThinking: false,
        bookDelayTimerId: null,
        humanTurnStartedAt: null,
        lastOpeningName: ""
    };

    window.ChessisState = ChessisState;

    function byId(id) {
        return document.getElementById(id);
    }

    function escapeHtml(str) {
        return String(str || "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    function styleLabel(style) {
        var s = String(style || "natural").toLowerCase();
        if (s === "aggressive") return "Aggressive";
        if (s === "defensive") return "Defensive";
        return "Natural";
    }

    function getBotAvatarUrl(bot) {
        if (!bot || !bot.svg) return "";
        return "/bundle/assets/" + bot.svg;
    }

    function persistActiveBot(botId) {
        if (!botId) return;
        ChessisState.activeBotId = botId;
        ChessisState.selectedBotId = botId;
        localStorage.setItem("chessis_v4_active_bot", botId);
        localStorage.setItem("chessis_v4_selected_bot", botId);
        localStorage.setItem("chessis_v3_active_bot", botId);
        localStorage.setItem("chessis_v3_selected_bot", botId);
    }

    function getActiveBot() {
        if (ChessisState.activeBotId && ChessisState.botsMap[ChessisState.activeBotId]) {
            return ChessisState.botsMap[ChessisState.activeBotId];
        }
        return (
            ChessisState.botsMap["bot_04_natural_mara"] ||
            ChessisState.botsList[0] ||
            null
        );
    }

    function clearPendingBookDelay() {
        if (ChessisState.bookDelayTimerId) {
            clearTimeout(ChessisState.bookDelayTimerId);
            ChessisState.bookDelayTimerId = null;
        }
    }

    // =========================================================================
    // 0. ANALYSIS FREE-PLAY MAINLINE PROTECTION ("BACK TO REAL GAME")
    // =========================================================================
    window.syncAnalysisBranchBar = function() {
        var bar = byId("chessis-branch-bar");
        if (!bar) return;
        var hasBackup = Boolean(window._jcMainlineBackup && Array.isArray(window._jcMainlineBackup.history) && window._jcMainlineBackup.history.length > 0);
        bar.classList.toggle("active", Boolean(hasBackup));
    };

    window.restoreRealGameMainline = function() {
        if (!window._jcMainlineBackup || !Array.isArray(window._jcMainlineBackup.history)) return;
        var bk = window._jcMainlineBackup;
        window._jcMainlineBackup = null;
        gameHistory = bk.history.slice();
        historyIndex = Math.min(bk.idx, gameHistory.length - 1);
        matchEnded = Boolean(bk.matchEnded);
        isAnalysisBranchMode = Boolean(bk.wasAnalysisMode);
        if (gameHistory[historyIndex] && gameHistory[historyIndex].fen) {
            game.load(gameHistory[historyIndex].fen);
        }
        if (typeof renderBoard === "function") renderBoard();
        if (typeof updateMoveHistoryUI === "function") updateMoveHistoryUI();
        if (typeof updateCoachReasoningBanner === "function") updateCoachReasoningBanner();
        if (typeof drawAllEvalGraphs === "function") drawAllEvalGraphs();
        var st = byId("status");
        if (st) st.textContent = "Returned to original game (Move " + historyIndex + ")";
        window.syncAnalysisBranchBar();
    };

    // =========================================================================
    // 1. AUTO HARDWARE DETECTION BADGE & LIVE ENGINE CONFIG SYNC
    // =========================================================================
    function formatHardwareBadge(hw) {
        if (!hw) return "Auto: Detecting...";
        var ramGb = hw.ram_mb ? Math.max(1, Math.round(hw.ram_mb / 1024)) : "?";
        var cores = hw.cores || 1;
        var tier = String(hw.tier || "low").toLowerCase();
        if (tier === "high") {
            return "Auto: High-Spec (" + ramGb + "GB / " + cores + " Cores)";
        }
        if (tier === "mid" || tier === "medium") {
            return "Auto: Balanced (" + ramGb + "GB / " + cores + " Cores)";
        }
        return "Auto: Low-Spec Safe Mode (" + ramGb + "GB / " + cores + " Cores)";
    }

    function renderHardwareUI(data) {
        if (!data) return;
        var hw = data.hardware || data;
        ChessisState.hardware = hw;

        var badge = byId("chessis-hw-badge");
        if (badge) badge.textContent = formatHardwareBadge(hw);

        var autoToggle = byId("setting-auto-hardware");
        if (autoToggle) autoToggle.value = ChessisState.autoHardware ? "on" : "off";

        var engSel = byId("setting-chessis-engine");
        if (engSel) engSel.value = ChessisState.autoHardware ? "auto" : (ChessisState.engineBinary || "auto");

        var langSel = byId("setting-explainer-lang");
        if (langSel) langSel.value = ChessisState.explainerLang || "en";

        var opModeSel = byId("setting-opening-mode");
        if (opModeSel) opModeSel.value = ChessisState.openingMode || "variety";

        if (ChessisState.autoHardware && hw.recommended) {
            var rec = hw.recommended;
            var tSel = byId("engine-threads");
            if (tSel && rec.threads) {
                var targetT = String(rec.threads);
                if (!Array.from(tSel.options).some(function(o) { return o.value === targetT; })) {
                    var optT = document.createElement("option"); optT.value = targetT; optT.textContent = targetT + " Cores"; tSel.appendChild(optT);
                }
                tSel.value = targetT;
            }
            var hSel = byId("engine-hash");
            if (hSel && rec.hash_mb) {
                var targetH = String(rec.hash_mb);
                var hasOpt = Array.from(hSel.options).some(function(o) { return o.value === targetH; });
                if (!hasOpt) {
                    var opt = document.createElement("option");
                    opt.value = targetH;
                    opt.textContent = targetH + " MB";
                    hSel.insertBefore(opt, hSel.firstChild);
                }
                hSel.value = targetH;
            }
            var nnueEl = byId("setting-use-nnue");
            if (nnueEl) nnueEl.checked = Boolean(rec.use_nnue);
        }

        var pill = byId("top-engine-pill");
        if (pill && data.active_config) {
            var ac = data.active_config;
            var engLabel = ac.engine_label || "Stockfish";
            pill.textContent = engLabel + " • " + (ac.threads || 1) + "C/" + (ac.hash_mb || 16) + "MB" + (ac.use_nnue ? " NNUE" : "");
        }
    }

    window.onChessisAutoHardwareChange = function() {
        var sel = byId("setting-auto-hardware");
        ChessisState.autoHardware = !sel || sel.value !== "off";
        localStorage.setItem("chessis_auto_hardware", ChessisState.autoHardware ? "on" : "off");
        if (ChessisState.autoHardware) {
            var engSel = byId("setting-chessis-engine");
            if (engSel) engSel.value = "auto";
            ChessisState.engineBinary = "auto";
            localStorage.setItem("chessis_engine_binary", "auto");
        }
        window.syncChessisEngineConfig();
    };

    window.onChessisEngineBinaryChange = function() {
        var engSel = byId("setting-chessis-engine");
        if (!engSel) return;
        ChessisState.engineBinary = engSel.value || "auto";
        localStorage.setItem("chessis_engine_binary", ChessisState.engineBinary);
        if (ChessisState.engineBinary !== "auto") {
            ChessisState.autoHardware = false;
            localStorage.setItem("chessis_auto_hardware", "off");
            var autoSel = byId("setting-auto-hardware");
            if (autoSel) autoSel.value = "off";
        }
        window.syncChessisEngineConfig();
    };

    window.onChessisExplainerLangChange = function() {
        var sel = byId("setting-explainer-lang");
        if (!sel) return;
        ChessisState.explainerLang = sel.value || "en";
        localStorage.setItem("chessis_explainer_lang", ChessisState.explainerLang);
    };

    window.onChessisOpeningModeChange = function() {
        var sel = byId("setting-opening-mode");
        if (!sel) return;
        ChessisState.openingMode = sel.value || "variety";
        localStorage.setItem("chessis_opening_mode", ChessisState.openingMode);
    };

    window.syncChessisEngineConfig = function(overrides) {
        var ov = overrides || {};
        var threadsEl = byId("engine-threads");
        var hashEl = byId("engine-hash");
        var nnueEl = byId("setting-use-nnue");
        var depthEl = byId("setup-depth-slider");
        var thinkEl = byId("setup-think-time");
        var engSel = byId("setting-chessis-engine");

        var payload = {
            auto_hardware: ChessisState.autoHardware,
            bot_id: ChessisState.activeBotId,
            dual_engine: (typeof gameMode !== "undefined" && (gameMode === "bve" || gameMode === "bvb"))
        };

        if (!ChessisState.autoHardware) {
            var engName = (ov.engine_name !== undefined) ? ov.engine_name : (engSel ? engSel.value : ChessisState.engineBinary);
            if (engName && engName !== "auto") payload.engine_name = engName;
            if (threadsEl) payload.threads = parseInt(threadsEl.value, 10) || 1;
            if (hashEl) payload.hash_mb = parseInt(hashEl.value, 10) || 16;
            if (nnueEl) payload.use_nnue = Boolean(nnueEl.checked);
        }

        if (ov.depth_override !== undefined) {
            payload.depth_override = ov.depth_override;
        } else if (depthEl && !ChessisState.autoHardware) {
            payload.depth_override = parseInt(depthEl.value, 10) || 0;
        }

        if (ov.movetime_override !== undefined) {
            payload.movetime_override = ov.movetime_override;
        } else if (thinkEl && !ChessisState.autoHardware) {
            var sec = parseFloat(thinkEl.value);
            if (!isNaN(sec) && sec > 0) payload.movetime_override = Math.round(sec * 1000);
        }

        $.ajax({
            url: "/api/engine-config",
            method: "POST",
            contentType: "application/json",
            data: JSON.stringify(payload),
            success: function(res) {
                if (res && res.status === "ok") {
                    renderHardwareUI(res);
                }
            }
        });
    };

    var _origApplyLiveEngineHardware = window.applyLiveEngineHardware;
    window.applyLiveEngineHardware = function(isManualUserChange) {
        if (isManualUserChange === true) {
            ChessisState.autoHardware = false;
            localStorage.setItem("chessis_auto_hardware", "off");
            var autoSel = byId("setting-auto-hardware");
            if (autoSel) autoSel.value = "off";
        }
        if (typeof _origApplyLiveEngineHardware === "function") {
            _origApplyLiveEngineHardware();
        }
        window.syncChessisEngineConfig();
    };

    // =========================================================================
    // 2. PIECE THEME OVERRIDE (/api/piece/<theme>/<piece_code>)
    // =========================================================================
    window.getPieceImageUrl = function(color, type) {
        var sel = byId("setting-piece-style");
        var saved = localStorage.getItem("jc_user_piece_style_v2") || localStorage.getItem("jc_last_piece_style") || localStorage.getItem("saved_chess_piece_style");
        var theme = (sel && sel.value && sel.value !== "neo") ? sel.value : (saved || ChessisState.pieceTheme || "chesscom_neo");
        if (theme === "neo") theme = "chesscom_neo";
        var code = String(color || "w").toLowerCase() + String(type || "p").toUpperCase();
        if (theme === "wikipedia") {
            return "/static/img/chesspieces/wikipedia/" + code + ".png";
        }
        if (theme.indexOf("chesscom_") === 0) {
            return "/static/pieces/" + encodeURIComponent(theme) + "/" + code + ".png";
        }
        if (theme === "classic_neo") {
            return "/static/pieces/classic_neo/" + code + ".svg";
        }
        return "/api/piece/" + encodeURIComponent(theme) + "/" + encodeURIComponent(code);
    };

    var _origApplyThemeAndPieces = window.applyThemeAndPieces;
    window.applyThemeAndPieces = function() {
        var pSel = byId("setting-piece-style");
        if (pSel && pSel.value) {
            ChessisState.pieceTheme = pSel.value;
            localStorage.setItem("saved_chess_piece_style", pSel.value);
            localStorage.setItem("jc_last_piece_style", pSel.value);
        }
        if (typeof _origApplyThemeAndPieces === "function") {
            _origApplyThemeAndPieces();
        } else if (typeof renderBoard === "function") {
            renderBoard();
        }
    };

    // =========================================================================
    // 3. SOUND THEME ENGINE + MUTE SYNC
    // =========================================================================
    var CHESSCOM_SOUND_MAP = {
        move: "/sound/move-self.mp3",
        capture: "/sound/capture.mp3",
        check: "/sound/move-check.mp3",
        castle: "/sound/castle.mp3",
        promotion: "/sound/promote.mp3",
        promote: "/sound/promote.mp3",
        enpassant: "/sound/capture.mp3",
        checkmate: "/sound/game-end.webm",
        gameover: "/sound/game-end.webm",
        "game-end": "/sound/game-end.webm",
        start: "/sound/game-start.mp3",
        illegal: "/sound/illegal.mp3",
        notify: "/sound/notify.mp3",
        premove: "/sound/premove.mp3",
        tenseconds: "/sound/tenseconds.mp3"
    };

    function getSoundUrlForEvent(eventKey) {
        if (!ChessisState.soundPack || ChessisState.soundPack === "chesscom") {
            return CHESSCOM_SOUND_MAP[eventKey] || CHESSCOM_SOUND_MAP.move;
        }
        var pack = ChessisState.audioPacks[ChessisState.soundPack] || ChessisState.audioPacks["default"];
        var rel = "";
        if (pack) {
            if (pack[eventKey]) rel = pack[eventKey];
            else if (eventKey === "promote" && pack.promotion) rel = pack.promotion;
            else if (eventKey === "start" && ChessisState.extraAudio.challenge) rel = ChessisState.extraAudio.challenge;
            else if (eventKey === "notify" && ChessisState.extraAudio.genius) rel = ChessisState.extraAudio.genius;
            else if (eventKey === "tenseconds" && ChessisState.extraAudio.low_time_beep) rel = ChessisState.extraAudio.low_time_beep;
            else if (pack.move) rel = pack.move;
        }
        if (!rel) return CHESSCOM_SOUND_MAP[eventKey] || CHESSCOM_SOUND_MAP.move;
        return "/bundle/" + rel.replace(/^\/+/, "");
    }

    var _jcAudioCtx = null;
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
    };

    window.detectMoveSoundType = function(chessInstanceAfterMove, moveObj) {
        if (!moveObj) return "move";
        try {
            if (chessInstanceAfterMove.in_checkmate()) return "checkmate";
            if (chessInstanceAfterMove.in_draw() || chessInstanceAfterMove.in_stalemate()) return "gameover";
            if (chessInstanceAfterMove.in_check()) return "check";
        } catch (e) {}
        var flags = moveObj.flags || "";
        if (flags.indexOf("k") !== -1 || flags.indexOf("q") !== -1 || moveObj.san === "O-O" || moveObj.san === "O-O-O") return "castle";
        if (flags.indexOf("p") !== -1 || moveObj.promotion || (moveObj.san && moveObj.san.indexOf("=") !== -1)) return "promotion";
        if (flags.indexOf("e") !== -1) return "enpassant";
        if (moveObj.captured || flags.indexOf("c") !== -1 || (moveObj.san && moveObj.san.indexOf("x") !== -1)) return "capture";
        return "move";
    };

    window.onChessisSoundPackChange = function() {
        var sel = byId("setting-sound-pack");
        if (!sel) return;
        ChessisState.soundPack = sel.value || "default";
        localStorage.setItem("chessis_sound_pack", ChessisState.soundPack);
        if (typeof soundEnabled === "undefined" || soundEnabled) window.playSnd("move");
    };

    var _origSaveSettings = window.saveSettings;
    window.saveSettings = function() {
        var spSel = byId("setting-sound-pack");
        if (spSel && spSel.value) {
            ChessisState.soundPack = spSel.value;
            localStorage.setItem("chessis_sound_pack", spSel.value);
        }
        var pSel = byId("setting-piece-style");
        if (pSel && pSel.value) {
            ChessisState.pieceTheme = pSel.value;
            localStorage.setItem("saved_chess_piece_style", pSel.value);
        }
        var langSel = byId("setting-explainer-lang");
        if (langSel && langSel.value) {
            ChessisState.explainerLang = langSel.value;
            localStorage.setItem("chessis_explainer_lang", langSel.value);
        }
        var opSel = byId("setting-opening-mode");
        if (opSel && opSel.value) {
            ChessisState.openingMode = opSel.value;
            localStorage.setItem("chessis_opening_mode", opSel.value);
        }
        if (typeof _origSaveSettings === "function") _origSaveSettings();
        localStorage.setItem("chessis_sound_enabled", soundEnabled ? "on" : "off");
        window.syncChessisEngineConfig();
    };

    // =========================================================================
    // 4. ACTIVE GAME OPPONENT BAR (ZERO 2500/2800+ TEXT) & OPENING BANNER
    // =========================================================================
    function getBotBarPosition() {
        if (typeof gameMode === "undefined" || gameMode !== "pvb" || gameMode === "archive") return null;
        var botColor = (playerColor === "w") ? "b" : "w";
        var topIsBot = (currentBoardOrientation !== botColor);
        return topIsBot ? "top" : "bottom";
    }

    function setAvatarSlot(slot, isBot, botObj) {
        var wrap = byId(slot + "-avatar-wrap");
        var img = byId(slot + "-bot-avatar");
        var fallback = byId(slot + "-avatar-fallback");
        var pills = byId(slot + "-bot-pills");
        var thinkBadge = byId(slot + "-bot-thinking");

        if (!wrap) return;
        wrap.classList.toggle("is-bot-avatar", Boolean(isBot));
        wrap.classList.toggle("is-thinking", Boolean(isBot && ChessisState.isBotThinking));

        if (isBot && botObj && botObj.svg && img) {
            img.src = getBotAvatarUrl(botObj);
            img.alt = botObj.name;
            img.style.display = "block";
            if (fallback) fallback.style.display = "none";
        } else {
            if (img) img.style.display = "none";
            if (fallback) fallback.style.display = "inline";
        }

        if (pills) {
            if (isBot && botObj) {
                var styleClass = "style-" + String(botObj.style || "natural").toLowerCase();
                pills.innerHTML =
                    '<span class="chessis-elo-pill">' + escapeHtml(botObj.elo) + '</span>' +
                    '<span class="chessis-style-pill ' + styleClass + '">' + escapeHtml(styleLabel(botObj.style).toUpperCase()) + '</span>';
                pills.style.display = "inline-flex";
            } else {
                pills.innerHTML = "";
                pills.style.display = "none";
            }
        }

        if (thinkBadge) {
            thinkBadge.classList.toggle("active", Boolean(isBot && ChessisState.isBotThinking));
        }
    }

    window.syncChessisOpponentBar = function() {
        var bot = getActiveBot();
        var botPos = getBotBarPosition();
        if (botPos === "top" && bot) {
            setAvatarSlot("top", true, bot);
            setAvatarSlot("bottom", false, null);
            var topName = byId("top-player-name");
            if (topName) topName.textContent = bot.name + (bot.flag ? " " + bot.flag : "");
        } else if (botPos === "bottom" && bot) {
            setAvatarSlot("bottom", true, bot);
            setAvatarSlot("top", false, null);
            var botName = byId("bottom-player-name");
            if (botName) botName.textContent = bot.name + (bot.flag ? " " + bot.flag : "");
        } else {
            setAvatarSlot("top", false, null);
            setAvatarSlot("bottom", false, null);
        }
        window.syncAnalysisBranchBar();
    };

    function setBotThinkingUI(thinking) {
        ChessisState.isBotThinking = Boolean(thinking);
        window.syncChessisOpponentBar();
    }

    function updateOpeningBanner(openingName, isBook) {
        var bar = byId("opening-bar");
        if (!bar) return;
        var inReview = (typeof isAnalysisBranchMode !== "undefined" && isAnalysisBranchMode)
            || (typeof historyIndex !== "undefined" && typeof gameHistory !== "undefined" && historyIndex < gameHistory.length - 1);
        if (openingName) {
            if (!inReview) {
                ChessisState.lastOpeningName = openingName;
                window._jcLockedGameOpening = openingName;
            }
            var shown = window._jcLockedGameOpening || openingName;
            bar.classList.toggle("chessis-book-active", Boolean(isBook && !inReview));
            bar.title = shown;
            bar.innerHTML =
                (isBook && !inReview ? '<span class="chessis-book-tag">BOOK</span>' : "") +
                '<span class="chessis-opening-text">' + escapeHtml(shown) + '</span>';
        } else if (typeof gameHistory !== "undefined" && gameHistory.length <= 1) {
            ChessisState.lastOpeningName = "";
            window._jcLockedGameOpening = "";
            bar.classList.remove("chessis-book-active");
            bar.title = "A00: Starting Position";
            bar.innerHTML = '<span class="chessis-opening-text">A00: Starting Position</span>';
        }
    }

    // =========================================================================
    // 5. TWO-STAGE BOT MOVE PIPELINE + AUTHENTIC CHESSIS BOOK THINK DELAY
    // =========================================================================
    function collectHistorySan() {
        var list = [];
        if (typeof gameHistory !== "undefined" && Array.isArray(gameHistory)) {
            for (var i = 1; i < gameHistory.length; i++) {
                var rec = gameHistory[i];
                if (rec && rec.moveObj && rec.moveObj.san) {
                    list.push(rec.moveObj.san);
                }
            }
        }
        return list;
    }

    function commitBotMoveResponse(data, bot, expectedFen) {
        setBotThinkingUI(false);
        if (!data || !data.move_uci || isAnalysisBranchMode || isMatchOver()) return;
        if (expectedFen && game.fen() !== expectedFen) return;

        var moveObj = parseAndApplyUciMove(data.move_uci);
        if (!moveObj && data.move_san) {
            try { moveObj = game.move(data.move_san); } catch (e) {}
        }
        if (!moveObj) {
            var legals = game.moves({ verbose: true });
            if (legals.length > 0) moveObj = game.move(legals[0]);
        }
        if (!moveObj) return;

        if (!isInfiniteTime && !isMatchOver()) {
            if (moveObj.color === "w") whiteTime += whiteIncrement;
            else blackTime += blackIncrement;
            updateTimer();
        }

        var sndType = window.detectMoveSoundType(game, moveObj);
        var prevEvRec = (Array.isArray(gameHistory) && gameHistory.length > 0) ? gameHistory[gameHistory.length - 1] : null;
        var instantEv = (prevEvRec && prevEvRec.evalScore !== undefined)
            ? { score: prevEvRec.evalScore, text: prevEvRec.evalText || "0.0", cp: prevEvRec.cp || 0 }
            : { score: 50.0, text: "0.0", cp: 0 };

        var displayOpening = data.opening_name_localized || data.opening_name || "";

        gameHistory.push({
            fen: game.fen(),
            move: { from: moveObj.from, to: moveObj.to },
            moveObj: moveObj,
            soundType: sndType,
            bestMoveUci: data.move_uci || "",
            bestMoveSan: data.move_san || moveObj.san || "",
            opening_book: displayOpening,
            in_book: data.source === "book",
            evalScore: instantEv.score,
            evalText: instantEv.text,
            cp: instantEv.cp
        });
        historyIndex = gameHistory.length - 1;

        if (displayOpening) updateOpeningBanner(displayOpening, data.source === "book");

        var coachEl = byId("coach-bubble");
        if (coachEl) {
            var chatLine = data.chat ? (escapeHtml(data.chat) + " • ") : "";
            var reasonText = data.reasoning ? escapeHtml(data.reasoning) : "";
            var srcLabel = data.source === "book"
                ? (chatLine + "Opening Book" + (displayOpening ? " • " + escapeHtml(displayOpening) : "") + (reasonText ? " • " + reasonText : ""))
                : (chatLine + escapeHtml(bot.elo) + " ELO" + (reasonText ? " • " + reasonText : ""));
            coachEl.title = (bot.name + ": " + (data.chat || data.reasoning || displayOpening || ""));
            coachEl.innerHTML = "<b>" + escapeHtml(bot.name) + ":</b> " + srcLabel;
        }

        processMoveVisuals(moveObj, historyIndex);

        if (displayOpening) updateOpeningBanner(displayOpening, data.source === "book");
        window.syncChessisOpponentBar();

        ChessisState.humanTurnStartedAt = Date.now();

        if (!isMatchOver() && !isAnalysisBranchMode && typeof isAutoBotMode === "function" && isAutoBotMode()) {
            if (aiMoveTimerId) clearTimeout(aiMoveTimerId);
            aiMoveTimerId = setTimeout(window.makeAiMove, 300);
            return;
        }

        if (!isMatchOver() && !isAnalysisBranchMode && gameMode === "pvb" && game.turn() === playerColor && premoveQueue.length > 0) {
            var nextPm = premoveQueue.shift();
            var legalCheck = game.moves({ square: nextPm.from, verbose: true }).find(function(m) { return m.to === nextPm.to; });
            if (legalCheck) {
                setTimeout(function() { executeHumanMove(nextPm.from, nextPm.to); }, 80);
            } else {
                premoveQueue = [];
                renderBoard();
            }
        }
    }

    var _origMakeAiMove = window.makeAiMove;
    window.makeAiMove = function() {
        if (typeof isAnalysisBranchMode !== "undefined" && isAnalysisBranchMode) return;
        if (typeof isMatchOver === "function" && isMatchOver()) return;

        if (typeof gameMode !== "undefined" && gameMode === "eve") {
            if (typeof _origMakeAiMove === "function") return _origMakeAiMove();
            return;
        }
        if (typeof gameMode !== "undefined" && gameMode === "pvb" && game.turn() === playerColor) {
            return;
        }

        var bot = getActiveBot();
        if (!bot) return;

        clearPendingBookDelay();
        var requestFen = game.fen();
        var turnSide = game.turn();
        var botSideStr = (turnSide === "w") ? "WHITE" : "BLACK";
        var historySan = collectHistorySan();
        var userThinkMs = ChessisState.humanTurnStartedAt ? Math.max(0, Date.now() - ChessisState.humanTurnStartedAt) : null;

        var thinkSliderEl = byId("setup-think-time");
        var reqThinkSec = thinkSliderEl ? parseFloat(thinkSliderEl.value) : NaN;
        var reqThinkMs = (Number.isFinite(reqThinkSec) && reqThinkSec > 0) ? Math.round(reqThinkSec * 1000) : null;
        var depthSliderEl = byId("setup-depth-slider");
        var reqDepthVal = depthSliderEl ? parseInt(depthSliderEl.value, 10) : NaN;
        var reqDepth = (Number.isFinite(reqDepthVal) && reqDepthVal >= 4) ? reqDepthVal : null;
        var reqStartedAt = Date.now();

        setBotThinkingUI(true);
        var statusEl = byId("status");
        if (statusEl) statusEl.textContent = bot.name + " (" + bot.elo + ") thinking...";

        activeAiXhr = $.ajax({
            url: "/api/bot-move",
            method: "POST",
            contentType: "application/json",
            data: JSON.stringify({
                fen: requestFen,
                history_san: historySan,
                bot_id: ChessisState.activeBotId || bot.id,
                bot_side: botSideStr,
                user_think_ms: userThinkMs,
                lang: ChessisState.explainerLang || "en",
                opening_mode: ChessisState.openingMode || "variety",
                think_time_ms: reqThinkMs,
                depth: reqDepth,
                dual_engine: (typeof gameMode !== "undefined" && (gameMode === "bve" || gameMode === "bvb")),
                remaining_ms: (typeof isInfiniteTime !== "undefined" && !isInfiniteTime) ? Math.max(500, Math.round(((turnSide === "w" ? whiteTime : blackTime) || 0) * 1000)) : null,
                increment_ms: (typeof isInfiniteTime !== "undefined" && !isInfiniteTime) ? Math.max(0, Math.round(((turnSide === "w" ? whiteIncrement : blackIncrement) || 0) * 1000)) : 0,
                is_infinite: (typeof isInfiniteTime !== "undefined") ? Boolean(isInfiniteTime) : true,
                time_mgmt_mode: localStorage.getItem("jc_time_mgmt_mode") || "human_smart"
            }),
            timeout: 35000,
            success: function(data) {
                activeAiXhr = null;
                if (!data || !data.move_uci || isAnalysisBranchMode || isMatchOver()) {
                    setBotThinkingUI(false);
                    if (data && data.error && statusEl) {
                        statusEl.textContent = "Bot error: " + data.error;
                    }
                    return;
                }

                var elapsedMs = Math.max(0, Date.now() - reqStartedAt);
                var serverDelay = (typeof data.delay_ms === "number" && data.delay_ms > 0) ? data.delay_ms : 0;
                var targetPaceMs = (serverDelay && serverDelay >= 80) ? serverDelay : ((reqThinkMs && reqThinkMs >= 200) ? reqThinkMs : 600);
                var delayMs = Math.max(0, targetPaceMs - elapsedMs);

                if (delayMs > 0) {
                    ChessisState.bookDelayTimerId = setTimeout(function() {
                        ChessisState.bookDelayTimerId = null;
                        commitBotMoveResponse(data, bot, requestFen);
                    }, delayMs);
                } else {
                    commitBotMoveResponse(data, bot, requestFen);
                }
            },
            error: function(xhr, textStatus) {
                activeAiXhr = null;
                if (textStatus === "abort" || (xhr && xhr.statusText === "abort") || (typeof isMatchOver === "function" && isMatchOver()) || isAnalysisBranchMode) {
                    setBotThinkingUI(false);
                    return;
                }
                if (!window._jcBotRetryOnce && game.fen() === requestFen) {
                    window._jcBotRetryOnce = true;
                    if (statusEl) statusEl.textContent = "Reconnecting bot engine...";
                    setTimeout(function() {
                        window._jcBotRetryOnce = false;
                        if (game.fen() === requestFen && !isMatchOver() && !isAnalysisBranchMode) window.makeAiMove();
                    }, 900);
                    return;
                }
                setBotThinkingUI(false);
                var msg = (xhr && xhr.responseJSON && xhr.responseJSON.error) ? xhr.responseJSON.error : "Could not reach Chessis bot engine.";
                if (statusEl) statusEl.textContent = msg;
            }
        });
    };

    // =========================================================================
    // 6. EMBEDDED 34-BOT CHESSIS PICKER INSIDE NEW GAME SETUP MODAL
    // =========================================================================
    function renderSelectedPreview() {
        var box = byId("chessis-selected-preview");
        if (!box) return;
        var bot = ChessisState.botsMap[ChessisState.selectedBotId] || getActiveBot();
        if (!bot) return;
        var styleCls = "style-" + String(bot.style || "natural").toLowerCase();
        var total = ChessisState.botsList.length || 34;
        box.innerHTML =
            '<img class="chessis-preview-avatar" src="' + escapeHtml(getBotAvatarUrl(bot)) + '" alt="' + escapeHtml(bot.name) + '">' +
            '<div class="chessis-preview-info">' +
                '<div class="chessis-preview-row">' +
                    '<span class="chessis-preview-name">' + escapeHtml(bot.name) + ' ' + escapeHtml(bot.flag || "") + '</span>' +
                    '<span class="chessis-elo-pill">' + escapeHtml(bot.elo) + ' ELO</span>' +
                    '<span class="chessis-style-pill ' + styleCls + '">' + escapeHtml(styleLabel(bot.style).toUpperCase()) + '</span>' +
                '</div>' +
                '<div class="chessis-preview-sub">Bot ' + escapeHtml(bot.index) + ' of ' + escapeHtml(total) + ' • Tier: ' + escapeHtml(String(bot.tier || "").toUpperCase()) + '</div>' +
            '</div>';

        var botNameInput = byId("setup-bot-name");
        if (botNameInput) botNameInput.value = bot.name;
    }

    function renderTierTabs() {
        var wrap = byId("chessis-tier-tabs");
        if (!wrap) return;
        var html = "";
        ChessisState.tierMeta.forEach(function(t) {
            var isAct = (t.id === ChessisState.activeTier);
            html +=
                '<button type="button" class="chessis-tier-tab' + (isAct ? " active" : "") + '" data-tier="' + escapeHtml(t.id) + '">' +
                    '<span class="chessis-tier-tab-name">' + escapeHtml(t.label) + "</span>" +
                    '<span class="chessis-tier-tab-elo">' + escapeHtml(t.eloRange) + "</span>" +
                "</button>";
        });
        wrap.innerHTML = html;
        wrap.querySelectorAll(".chessis-tier-tab").forEach(function(btn) {
            btn.addEventListener("click", function() {
                ChessisState.activeTier = btn.getAttribute("data-tier");
                localStorage.setItem("chessis_v4_active_tier", ChessisState.activeTier);
                renderTierTabs();
                renderBotCards();
            });
        });
    }

    function renderBotCards() {
        var grid = byId("chessis-bot-grid");
        if (!grid) return;
        var list = ChessisState.botsByTier[ChessisState.activeTier] || [];
        if (!list.length) {
            grid.innerHTML = '<div style="color:#888;padding:10px;font-size:11px;grid-column:1/-1;">Loading bots from manifest...</div>';
            return;
        }
        var html = "";
        list.forEach(function(b) {
            var isSel = (b.id === ChessisState.selectedBotId);
            var styleCls = "style-" + String(b.style || "natural").toLowerCase();
            html +=
                '<div class="chessis-bot-card' + (isSel ? " selected" : "") + '" data-bot-id="' + escapeHtml(b.id) + '">' +
                    '<img class="chessis-bot-card-avatar" src="' + escapeHtml(getBotAvatarUrl(b)) + '" alt="' + escapeHtml(b.name) + '" loading="lazy">' +
                    '<div class="chessis-bot-card-name">' + escapeHtml(b.name) + ' ' + escapeHtml(b.flag || "") + '</div>' +
                    '<div class="chessis-bot-card-style ' + styleCls + '">' + escapeHtml(styleLabel(b.style)) + '</div>' +
                    '<div class="chessis-bot-card-elo">' + escapeHtml(b.elo) + '</div>' +
                "</div>";
        });
        grid.innerHTML = html;

        grid.querySelectorAll(".chessis-bot-card").forEach(function(card) {
            card.addEventListener("click", function() {
                var pickedId = card.getAttribute("data-bot-id");
                if (!pickedId) return;
                var m = (byId("setup-mode") || {}).value || "pvb";
                if (m === "bvb") {
                    if (ChessisState.bvbEditSlot === "w") {
                        ChessisState.bvbWhiteBotId = pickedId;
                        localStorage.setItem("chessis_bvb_white_bot", pickedId);
                    } else {
                        ChessisState.bvbBlackBotId = pickedId;
                        localStorage.setItem("chessis_bvb_black_bot", pickedId);
                    }
                    ChessisState.selectedBotId = pickedId;
                    renderBvbSlotBar();
                } else if (m === "bve") {
                    ChessisState.bveBotId = pickedId;
                    ChessisState.selectedBotId = pickedId;
                    localStorage.setItem("chessis_bve_bot", pickedId);
                } else {
                    ChessisState.selectedBotId = pickedId;
                    localStorage.setItem("chessis_v4_selected_bot", pickedId);
                    localStorage.setItem("chessis_v3_selected_bot", pickedId);
                }
                renderSelectedPreview();
                renderBotCards();
            });
        });
    }

    function renderBvbSlotBar() {
        var wInfo = byId("chessis-bvb-slot-w-info");
        var bInfo = byId("chessis-bvb-slot-b-info");
        var wBtn = byId("chessis-bvb-slot-w");
        var bBtn = byId("chessis-bvb-slot-b");
        var wb = ChessisState.botsMap[ChessisState.bvbWhiteBotId] || getActiveBot();
        var bb = ChessisState.botsMap[ChessisState.bvbBlackBotId] || getActiveBot();
        if (wInfo && wb) wInfo.textContent = wb.name + " (" + wb.elo + ")";
        if (bInfo && bb) bInfo.textContent = bb.name + " (" + bb.elo + ")";
        if (wBtn) wBtn.classList.toggle("active", ChessisState.bvbEditSlot === "w");
        if (bBtn) bBtn.classList.toggle("active", ChessisState.bvbEditSlot === "b");
    }

    window.chessisSelectBvbSlot = function(slot) {
        ChessisState.bvbEditSlot = (slot === "b") ? "b" : "w";
        var targetId = (ChessisState.bvbEditSlot === "w") ? ChessisState.bvbWhiteBotId : ChessisState.bvbBlackBotId;
        if (targetId && ChessisState.botsMap[targetId]) {
            ChessisState.selectedBotId = targetId;
            if (ChessisState.botsMap[targetId].tier) ChessisState.activeTier = ChessisState.botsMap[targetId].tier;
        }
        renderBvbSlotBar();
        renderSelectedPreview();
        renderTierTabs();
        renderBotCards();
    };

    function syncSetupPickerVisibility() {
        var modeSel = byId("setup-mode");
        var mode = modeSel ? modeSel.value : "pvb";
        var isPvb = (mode === "pvb" || mode === "pvb_unrated");
        var usesChessisPicker = (isPvb || mode === "bvb" || mode === "bve");

        var pvpGroup = byId("setup-pvp-names-group");
        var uGroup = byId("setup-username-group");
        var colorGroup = byId("setup-color-group");
        var eveGroup = byId("setup-eve-group");
        var wBotGroup = byId("setup-white-bot-group");
        var bBotGroup = byId("setup-black-bot-group");
        var picker = byId("chessis-setup-picker-group");
        var legacyRow = byId("setup-black-bot-legacy-row");
        var persGroup = byId("setup-personality-group");
        var thinkGroup = byId("setup-think-group");
        var depthGroup = byId("setup-depth-group");
        var unratedBadge = byId("chessis-unrated-badge");
        var bvbBar = byId("chessis-bvb-side-bar");
        var bveCtrls = byId("setup-bve-controls");
        var oppLbl = byId("opponent-elo-label");

        if (pvpGroup) pvpGroup.style.display = (mode === "pvp") ? "flex" : "none";
        if (uGroup) uGroup.style.display = isPvb ? "block" : "none";
        if (colorGroup) colorGroup.style.display = isPvb ? "flex" : "none";
        if (eveGroup) eveGroup.style.display = (mode === "eve") ? "flex" : "none";
        if (wBotGroup) wBotGroup.style.display = "none";
        if (bBotGroup) bBotGroup.style.display = usesChessisPicker ? "block" : "none";
        if (picker) picker.style.display = usesChessisPicker ? "block" : "none";
        if (legacyRow) legacyRow.style.display = "none";
        if (persGroup) persGroup.style.display = "none";
        if (unratedBadge) unratedBadge.style.display = (mode === "pvb_unrated") ? "block" : "none";
        if (bvbBar) bvbBar.style.display = (mode === "bvb") ? "grid" : "none";
        if (bveCtrls) bveCtrls.style.display = (mode === "bve") ? "flex" : "none";

        var showSliders = (usesChessisPicker || mode === "eve");
        if (thinkGroup) thinkGroup.style.display = showSliders ? "block" : "none";
        if (depthGroup) depthGroup.style.display = showSliders ? "block" : "none";

        if (oppLbl) {
            if (mode === "bvb") oppLbl.textContent = "Select White & Black Bots (34 Chessis Bots):";
            else if (mode === "bve") oppLbl.textContent = "Select Chessis Bot & Stockfish Engine:";
            else if (mode === "pvb_unrated") oppLbl.textContent = "Choose Opponent Bot (Unrated Casual):";
            else oppLbl.textContent = "Choose Chessis Bot (34 Bots):";
        }

        if (mode === "bvb") {
            var targetId = (ChessisState.bvbEditSlot === "w") ? ChessisState.bvbWhiteBotId : ChessisState.bvbBlackBotId;
            if (targetId && ChessisState.botsMap[targetId]) ChessisState.selectedBotId = targetId;
            renderBvbSlotBar();
        } else if (mode === "bve") {
            if (ChessisState.bveBotId && ChessisState.botsMap[ChessisState.bveBotId]) {
                ChessisState.selectedBotId = ChessisState.bveBotId;
            }
            var bveEng = byId("setup-bve-engine");
            var wEng = byId("setup-white-engine");
            if (bveEng && wEng && wEng.options.length > 1 && bveEng.options.length <= 1) {
                bveEng.innerHTML = wEng.innerHTML;
            }
        }
        renderSelectedPreview();
        renderTierTabs();
        renderBotCards();
    }

    var _origToggleSetupMode = window.toggleSetupMode;
    window.toggleSetupMode = function() {
        if (typeof _origToggleSetupMode === "function") _origToggleSetupMode();
        syncSetupPickerVisibility();
    };

    var _origOpenSetupModal = window.openSetupModal;
    window.openSetupModal = function() {
        if (typeof _origOpenSetupModal === "function") _origOpenSetupModal();
        ChessisState.selectedBotId = ChessisState.activeBotId || ChessisState.selectedBotId;
        var cur = ChessisState.botsMap[ChessisState.selectedBotId];
        if (cur && cur.tier) ChessisState.activeTier = cur.tier;
        renderSelectedPreview();
        renderTierTabs();
        renderBotCards();
        syncSetupPickerVisibility();
    };

    var _origToggleSetupFields = window.toggleSetupFields;
    window.toggleSetupFields = function() {
        if (typeof _origToggleSetupFields === "function") _origToggleSetupFields();
        syncSetupPickerVisibility();
    };

    var _origApplySetupAndStart = window.applySetupAndStart;
    window.applySetupAndStart = function() {
        clearPendingBookDelay();
        window._jcMainlineBackup = null;
        window.syncAnalysisBranchBar();
        var modeSel = byId("setup-mode");
        var mode = modeSel ? modeSel.value : "pvb";
        if (mode === "pvb") {
            var bot = ChessisState.botsMap[ChessisState.selectedBotId] || getActiveBot();
            if (bot) {
                persistActiveBot(bot.id);
                var legSel = byId("setup-black-bot");
                if (legSel) {
                    var eloStr = String(bot.elo);
                    if (!Array.from(legSel.options).some(function(o) { return o.value === eloStr; })) {
                        var opt = document.createElement("option");
                        opt.value = eloStr;
                        opt.textContent = eloStr;
                        legSel.appendChild(opt);
                    }
                    legSel.value = eloStr;
                }
                var legName = byId("setup-bot-name");
                if (legName) legName.value = bot.name;

                $.ajax({
                    url: "/api/new-game",
                    method: "POST",
                    contentType: "application/json",
                    data: JSON.stringify({ bot_id: bot.id })
                });
            }
        }
        if (typeof _origApplySetupAndStart === "function") _origApplySetupAndStart();
        window.syncChessisOpponentBar();
        setTimeout(window.syncChessisOpponentBar, 60); setTimeout(window.syncChessisOpponentBar, 160); setTimeout(window.syncChessisOpponentBar, 320);
        ChessisState.humanTurnStartedAt = Date.now();
    };

    var _origFlipBoardUI = window.flipBoardUI;
    window.flipBoardUI = function() {
        if (typeof _origFlipBoardUI === "function") _origFlipBoardUI();
        window.syncChessisOpponentBar();
    };

    var _origStartGame = window.startGame;
    window.startGame = function(playStartSound) {
        clearPendingBookDelay();
        window._jcMainlineBackup = null;
        window.syncAnalysisBranchBar();
        setBotThinkingUI(false);
        updateOpeningBanner("", false);
        if (typeof _origStartGame === "function") _origStartGame(playStartSound);
        window.syncChessisOpponentBar();
        setTimeout(window.syncChessisOpponentBar, 60); setTimeout(window.syncChessisOpponentBar, 160); setTimeout(window.syncChessisOpponentBar, 320);
        ChessisState.humanTurnStartedAt = Date.now();
    };

    var _origTakebackMove = window.takebackMove;
    window.takebackMove = function() {
        clearPendingBookDelay();
        setBotThinkingUI(false);
        if (typeof _origTakebackMove === "function") _origTakebackMove();
        window.syncChessisOpponentBar();
        ChessisState.humanTurnStartedAt = Date.now();
    };

    // =========================================================================
    // 7. DYNAMIC BOOTSTRAP FROM GET /api/manifest & GET /api/hardware
    // =========================================================================
    function buildDynamicManifestState(manifest) {
        ChessisState.manifest = manifest;
        ChessisState.botsList = Array.isArray(manifest.bots) ? manifest.bots : [];
        ChessisState.botsMap = {};
        ChessisState.botsByTier = {};
        TIER_ORDER.forEach(function(t) { ChessisState.botsByTier[t.id] = []; });

        ChessisState.botsList.forEach(function(b) {
            ChessisState.botsMap[b.id] = b;
            var tid = b.tier || "club";
            if (!ChessisState.botsByTier[tid]) ChessisState.botsByTier[tid] = [];
            ChessisState.botsByTier[tid].push(b);
        });

        ChessisState.tierMeta = TIER_ORDER.map(function(t) {
            var arr = ChessisState.botsByTier[t.id] || [];
            var minElo = arr.length ? arr[0].elo : 0;
            var maxElo = arr.length ? arr[arr.length - 1].elo : 0;
            return {
                id: t.id,
                label: t.label,
                eloRange: arr.length ? (minElo + "–" + maxElo) : ""
            };
        });

        if (!ChessisState.botsMap[ChessisState.activeBotId]) {
            var fallbackId = ChessisState.botsMap["bot_04_natural_mara"]
                ? "bot_04_natural_mara"
                : (ChessisState.botsList[0] ? ChessisState.botsList[0].id : "");
            persistActiveBot(fallbackId);
        }
        if (!ChessisState.botsMap[ChessisState.selectedBotId]) {
            ChessisState.selectedBotId = ChessisState.activeBotId;
        }
        var activeBot = getActiveBot();
        if (activeBot && activeBot.tier) ChessisState.activeTier = activeBot.tier;

        ChessisState.pieceThemes = manifest.piece_themes || {};
        var pSel = byId("setting-piece-style");
        if (pSel) {
            var existingChesscomGrp = pSel.querySelector('optgroup[data-jc="chesscom"]');
            pSel.innerHTML = "";
            if (existingChesscomGrp) pSel.appendChild(existingChesscomGrp);
            var priority = { "chessis": 0, "cburnett": 1, "merida": 2, "3d-staunton": 3 };
            var keys = Object.keys(ChessisState.pieceThemes).sort(function(a, b) {
                var pa = (priority[a] !== undefined) ? priority[a] : 99;
                var pb = (priority[b] !== undefined) ? priority[b] : 99;
                return pa !== pb ? (pa - pb) : a.localeCompare(b);
            });
            keys.forEach(function(key) {
                var opt = document.createElement("option");
                opt.value = key;
                opt.textContent = key.replace(/[-_]/g, " ").replace(/\b\w/g, function(c) { return c.toUpperCase(); });
                pSel.appendChild(opt);
            });
            var wikiOpt = document.createElement("option");
            wikiOpt.value = "wikipedia";
            wikiOpt.textContent = "Classic (Offline)";
            pSel.appendChild(wikiOpt);

            var savedPiece = localStorage.getItem("jc_user_piece_style_v2") || localStorage.getItem("jc_last_piece_style") || localStorage.getItem("saved_chess_piece_style") || "chesscom_neo";
            if (savedPiece === "neo") savedPiece = "chesscom_neo";
            if (pSel.querySelector('option[value="' + savedPiece + '"]')) {
                pSel.value = savedPiece;
            } else if (ChessisState.pieceThemes[savedPiece] || savedPiece === "wikipedia") {
                pSel.value = savedPiece;
            }
            ChessisState.pieceTheme = savedPiece;
        }

        ChessisState.audioPacks = manifest.audio_packs || {};
        ChessisState.extraAudio = Object.assign({}, DEFAULT_EXTRA_AUDIO, manifest.extra_audio || {});
        var sSel = byId("setting-sound-pack");
        if (sSel) {
            sSel.innerHTML = "";
            var ccOpt = document.createElement("option");
            ccOpt.value = "chesscom";
            ccOpt.textContent = "Chess.com (Original)";
            sSel.appendChild(ccOpt);
            Object.keys(ChessisState.audioPacks).forEach(function(packId) {
                var opt = document.createElement("option");
                opt.value = packId;
                opt.textContent = "Chessis " + packId.charAt(0).toUpperCase() + packId.slice(1);
                sSel.appendChild(opt);
            });
            if (!localStorage.getItem("chessis_v55_sound_migrated")) {
                localStorage.setItem("chessis_sound_pack", "chesscom");
                localStorage.setItem("chessis_v55_sound_migrated", "1");
            }
            var savedSound = localStorage.getItem("chessis_sound_pack") || "chesscom";
            if (savedSound !== "chesscom" && !ChessisState.audioPacks[savedSound]) savedSound = "chesscom";
            sSel.value = savedSound;
            ChessisState.soundPack = savedSound;
        }

        renderSelectedPreview();
        renderTierTabs();
        renderBotCards();
        syncSetupPickerVisibility();
        window.syncChessisOpponentBar();
        setTimeout(window.syncChessisOpponentBar, 80);
        if (typeof renderBoard === "function") renderBoard();
    }

    function initChessisV44() {
        var savedSoundOn = localStorage.getItem("chessis_sound_enabled");
        if (savedSoundOn === "off") soundEnabled = false;
        else if (savedSoundOn === "on") soundEnabled = true;

        var modeSel = byId("setup-mode");
        if (modeSel) modeSel.addEventListener("change", syncSetupPickerVisibility);

        var depthEl = byId("setup-depth-slider");
        if (depthEl) {
            depthEl.addEventListener("change", function() {
                window.syncChessisEngineConfig({ depth_override: parseInt(depthEl.value, 10) || 0 });
            });
        }
        var thinkEl = byId("setup-think-time");
        if (thinkEl) {
            thinkEl.addEventListener("change", function() {
                var sec = parseFloat(thinkEl.value);
                if (!isNaN(sec) && sec > 0) {
                    window.syncChessisEngineConfig({ movetime_override: Math.round(sec * 1000) });
                }
            });
        }

        $.getJSON("/api/manifest", function(manifest) {
            if (manifest && manifest.bots) buildDynamicManifestState(manifest);
        });

        $.getJSON("/api/hardware", function(hwData) {
            if (hwData) renderHardwareUI(hwData);
        });
    }

    $(document).ready(function() {
        initChessisV44();
    });

    // =========================================================================
    // 9. v4.6 ENGINE/BOT MODES (pvb_unrated, bvb 34-bot, bve Bot vs Engine)
    //    & REAL CHESSIS OPENING PREVIEW MODAL
    // =========================================================================
    function parseEngVal(rawVal) {
        if (!rawVal) return { path: "", preset: "sf15", name: "Stockfish 15" };
        if (rawVal.indexOf("|||") !== -1) {
            var p = rawVal.split("|||");
            return {
                path: p[0] || "",
                preset: p[1] || "",
                name: (p[2] || "Stockfish").split("(")[0].trim()
            };
        }
        return { path: "", preset: "", name: rawVal };
    }

    function paintSideBarNative(slot, sideLabel, botObj, engineName, isThinkingNow) {
        var labelEl = byId(slot + "-player-label");
        var nameEl = byId(slot + "-player-name");
        var pills = byId(slot + "-bot-pills");
        var wrap = byId(slot + "-avatar-wrap");
        var img = byId(slot + "-bot-avatar");
        var fallback = byId(slot + "-avatar-fallback");
        var thinkBadge = byId(slot + "-bot-thinking");

        if (labelEl) labelEl.textContent = sideLabel;

        if (botObj) {
            setAvatarSlot(slot, true, botObj);
            if (nameEl) nameEl.textContent = botObj.name + (botObj.flag ? " " + botObj.flag : "");
            if (wrap) wrap.classList.toggle("is-thinking", Boolean(isThinkingNow));
            if (thinkBadge) thinkBadge.classList.toggle("active", Boolean(isThinkingNow));
        } else if (engineName) {
            setAvatarSlot(slot, false, null);
            if (fallback) {
                fallback.textContent = "⚡";
                fallback.style.display = "inline";
            }
            if (img) img.style.display = "none";
            if (nameEl) nameEl.textContent = engineName;
            if (pills) {
                pills.innerHTML = '<span class="chessis-style-pill style-aggressive">ENGINE</span>';
                pills.style.display = "inline-flex";
            }
            if (wrap) wrap.classList.toggle("is-thinking", Boolean(isThinkingNow));
            if (thinkBadge) thinkBadge.classList.toggle("active", Boolean(isThinkingNow));
        }
    }

    var _baseSyncOppBar = window.syncChessisOpponentBar;
    window.syncChessisOpponentBar = function() {
        var liveEloPill = byId("live-player-elo-pill");
        if (typeof gameMode !== "undefined" && gameMode === "bvb") {
            if (liveEloPill) liveEloPill.style.display = "none";
            var wb = ChessisState.botsMap[ChessisState.bvbWhiteBotId] || getActiveBot();
            var bb = ChessisState.botsMap[ChessisState.bvbBlackBotId] || getActiveBot();
            var orient = (typeof currentBoardOrientation !== "undefined") ? currentBoardOrientation : "w";
            var turn = (typeof game !== "undefined" && game) ? game.turn() : "w";
            var wThink = ChessisState.isBotThinking && turn === "w";
            var bThink = ChessisState.isBotThinking && turn === "b";
            if (orient === "w") {
                paintSideBarNative("bottom", "White", wb, null, wThink);
                paintSideBarNative("top", "Black", bb, null, bThink);
            } else {
                paintSideBarNative("bottom", "Black", bb, null, bThink);
                paintSideBarNative("top", "White", wb, null, wThink);
            }
            window.syncAnalysisBranchBar();
            return;
        }
        if (typeof gameMode !== "undefined" && gameMode === "bve") {
            if (liveEloPill) liveEloPill.style.display = "none";
            var bot = ChessisState.botsMap[ChessisState.bveBotId] || getActiveBot();
            var engName = (ChessisState.bveEngineCfg && ChessisState.bveEngineCfg.name) ? ChessisState.bveEngineCfg.name : "Stockfish";
            var orient2 = (typeof currentBoardOrientation !== "undefined") ? currentBoardOrientation : "w";
            var whiteIsBot = (ChessisState.bveBotSide === "w");
            var turn2 = (typeof game !== "undefined" && game) ? game.turn() : "w";
            var wThink2 = ChessisState.isBotThinking && turn2 === "w";
            var bThink2 = ChessisState.isBotThinking && turn2 === "b";
            if (orient2 === "w") {
                paintSideBarNative("bottom", "White", whiteIsBot ? bot : null, whiteIsBot ? null : engName, wThink2);
                paintSideBarNative("top", "Black", whiteIsBot ? null : bot, whiteIsBot ? engName : null, bThink2);
            } else {
                paintSideBarNative("bottom", "Black", whiteIsBot ? null : bot, whiteIsBot ? engName : null, bThink2);
                paintSideBarNative("top", "White", whiteIsBot ? bot : null, whiteIsBot ? null : engName, wThink2);
            }
            window.syncAnalysisBranchBar();
            return;
        }
        if (liveEloPill && typeof gameMode !== "undefined" && gameMode === "pvb") {
            liveEloPill.style.display = "";
        }
        if (typeof _baseSyncOppBar === "function") _baseSyncOppBar();
    };

    var _baseApplySetup = window.applySetupAndStart;
    window.applySetupAndStart = function() {
        var modeSel = byId("setup-mode");
        var rawMode = modeSel ? modeSel.value : "pvb";

        if (rawMode === "pvb_unrated") {
            window.isRatedMatch = false;
            if (modeSel) modeSel.value = "pvb";
            if (typeof _baseApplySetup === "function") _baseApplySetup();
            if (modeSel) modeSel.value = "pvb_unrated";
            var st = byId("status");
            if (st) st.textContent = "Unrated Casual Match — Your turn!";
            return;
        }

        window.isRatedMatch = (rawMode === "pvb");

        function ensureSelectValue(selId, val) {
            var s = byId(selId);
            if (!s) return;
            var sv = String(val);
            if (!Array.from(s.options).some(function(o) { return o.value === sv; })) {
                var opt = document.createElement("option");
                opt.value = sv; opt.textContent = sv;
                s.appendChild(opt);
            }
            s.value = sv;
        }

        window._jcPgnMeta = null;
        window._jcLockedGameOpening = "";
        if (rawMode === "bvb") {
            var wb = ChessisState.botsMap[ChessisState.bvbWhiteBotId] || getActiveBot();
            var bb = ChessisState.botsMap[ChessisState.bvbBlackBotId] || getActiveBot();
            var wDisplay = wb ? (wb.name + " (" + wb.elo + " ELO)") : "White Bot";
            var bDisplay = bb ? (bb.name + " (" + bb.elo + " ELO)") : "Black Bot";
            if (wb) {
                ensureSelectValue("setup-white-bot", wb.elo);
                var wInp = byId("setup-white-bot-name");
                if (wInp) wInp.value = wb.name;
            }
            if (bb) {
                ensureSelectValue("setup-black-bot", bb.elo);
                var bInp = byId("setup-bot-name");
                if (bInp) bInp.value = bb.name;
            }
            $.ajax({
                url: "/api/new-game", method: "POST",
                contentType: "application/json",
                data: JSON.stringify({ bot_id: ChessisState.bvbWhiteBotId })
            });
            if (typeof _baseApplySetup === "function") _baseApplySetup();
            window.gameMode = "bvb";
            try { gameMode = "bvb"; } catch (e) {}
            window.currentWhiteElo = wb ? String(wb.elo) : "1600";
            window.currentBlackElo = bb ? String(bb.elo) : "3000";
            window.activeWhiteDisplayName = wDisplay;
            window.activeBlackDisplayName = bDisplay;
            window.syncChessisOpponentBar();
            setTimeout(function() {
                window.activeWhiteDisplayName = wDisplay;
                window.activeBlackDisplayName = bDisplay;
                window.syncChessisOpponentBar();
            }, 120);
            return;
        }

        if (rawMode === "bve") {
            var engRaw = (byId("setup-bve-engine") || {}).value || "";
            var sideChoice = (byId("setup-bve-side") || {}).value || "bot_white";
            ChessisState.bveBotSide = (sideChoice === "engine_white") ? "b" : "w";
            ChessisState.bveEngineCfg = parseEngVal(engRaw);
            try {
                localStorage.setItem("chessis_bve_bot", ChessisState.bveBotId);
                localStorage.setItem("chessis_bve_side", ChessisState.bveBotSide);
            } catch (e) {}

            var bveBot = ChessisState.botsMap[ChessisState.bveBotId] || getActiveBot();
            var depthVal = parseInt((byId("setup-depth-slider") || {}).value, 10) || 16;
            var botDisp = bveBot ? (bveBot.name + " (" + bveBot.elo + " ELO)") : "Chessis Bot";
            var engDisp = (ChessisState.bveEngineCfg.name || "Stockfish") + " [D" + depthVal + "]";
            var wDisp = (ChessisState.bveBotSide === "w") ? botDisp : engDisp;
            var bDisp = (ChessisState.bveBotSide === "w") ? engDisp : botDisp;

            if (modeSel) modeSel.value = "eve";
            if (typeof _baseApplySetup === "function") _baseApplySetup();
            if (modeSel) modeSel.value = "bve";
            window.gameMode = "bve";
            try { gameMode = "bve"; } catch (e) {}
            window.activeWhiteDisplayName = wDisp;
            window.activeBlackDisplayName = bDisp;
            window.currentWhiteElo = (ChessisState.bveBotSide === "w" && bveBot) ? String(bveBot.elo) : "3000";
            window.currentBlackElo = (ChessisState.bveBotSide === "b" && bveBot) ? String(bveBot.elo) : "3000";

            $.ajax({
                url: "/api/new-game", method: "POST",
                contentType: "application/json",
                data: JSON.stringify({ bot_id: ChessisState.bveBotId })
            });
            window.syncChessisOpponentBar();
            setTimeout(function() {
                window.activeWhiteDisplayName = wDisp;
                window.activeBlackDisplayName = bDisp;
                window.syncChessisOpponentBar();
            }, 120);
            return;
        }

        if (typeof _baseApplySetup === "function") _baseApplySetup();
    };

    function runEngineTurnInBve(engCfg) {
        if (typeof isAnalysisBranchMode !== "undefined" && isAnalysisBranchMode) return;
        if (typeof isMatchOver === "function" && isMatchOver()) return;

        var statusEl = byId("status");
        if (statusEl) statusEl.textContent = (engCfg.name || "Stockfish") + " thinking...";

        var liveThink = window.engineThinkTime || 1.0;
        var liveDepth = window.engineMaxDepth || 14;
        activeAiXhr = $.ajax({
            url: "/ai_move",
            method: "POST",
            data: {
                fen: game.fen(),
                history_san: JSON.stringify(collectHistorySan()),
                opening_mode: ChessisState.openingMode || "variety",
                remaining_ms: (typeof isInfiniteTime !== "undefined" && !isInfiniteTime) ? Math.max(500, Math.round(((game.turn() === "w" ? whiteTime : blackTime) || 0) * 1000)) : "",
                increment_ms: (typeof isInfiniteTime !== "undefined" && !isInfiniteTime) ? Math.max(0, Math.round(((game.turn() === "w" ? whiteIncrement : blackIncrement) || 0) * 1000)) : 0,
                is_infinite: (typeof isInfiniteTime !== "undefined") ? (isInfiniteTime ? "true" : "false") : "true",
                level: "2800",
                think_time: liveThink,
                depth: Math.max(liveDepth, 22),
                engine_path: engCfg.path || "",
                engine_preset: engCfg.preset || "",
                _t: Date.now()
            },
            timeout: 22000,
            success: function(data) {
                activeAiXhr = null;
                if (!data || !data.move || isAnalysisBranchMode || (typeof isMatchOver === "function" && isMatchOver())) return;
                var moveObj = (typeof parseAndApplyUciMove === "function") ? parseAndApplyUciMove(data.move) : null;
                if (!moveObj) {
                    var legals = game.moves({ verbose: true });
                    if (legals.length) moveObj = game.move(legals[0]);
                }
                if (!moveObj) return;

                if (!isInfiniteTime && !isMatchOver()) {
                    if (moveObj.color === "w") whiteTime += whiteIncrement; else blackTime += blackIncrement;
                    if (typeof updateTimer === "function") updateTimer();
                }
                var sndType = (typeof detectMoveSoundType === "function") ? detectMoveSoundType(game, moveObj) : "move";
                var _prevBve = (Array.isArray(gameHistory) && gameHistory.length > 0) ? gameHistory[gameHistory.length - 1] : null; var instantEv = (_prevBve && _prevBve.evalScore !== undefined) ? { score: _prevBve.evalScore, text: _prevBve.evalText || "0.0", cp: _prevBve.cp || 0 } : { score: 50.0, text: "0.0", cp: 0 };
                gameHistory.push({
                    fen: game.fen(),
                    move: { from: moveObj.from, to: moveObj.to },
                    moveObj: moveObj,
                    soundType: sndType,
                    bestMoveUci: data.best_uci || "",
                    bestMoveSan: data.best_san || "",
                    evalScore: instantEv.score,
                    evalText: instantEv.text,
                    cp: instantEv.cp
                });
                historyIndex = gameHistory.length - 1;
                // CRITICAL FIX: Call processMoveVisuals() on Stockfish engine turns in Bot vs Engine too!
                // Previously skipping this left raw material-count 0 on engine plies while bot plies had live Stockfish evals,
                // creating a 0/-500 sawtooth graph and fake 29.9%/26.2% accuracy!
                if (typeof processMoveVisuals === "function") {
                    processMoveVisuals(moveObj, historyIndex);
                } else {
                    if (typeof playSnd === "function") playSnd(sndType);
                    if (typeof renderBoard === "function") renderBoard();
                    if (typeof updateStatus === "function") updateStatus();
                }

                if (!isAnalysisBranchMode && !isMatchOver() && gameMode === "bve") {
                    if (aiMoveTimerId) clearTimeout(aiMoveTimerId);
                    aiMoveTimerId = setTimeout(window.makeAiMove, 320);
                }
            },
            error: function() {
                activeAiXhr = null;
                if (statusEl) statusEl.textContent = "Engine move error.";
            }
        });
    }

    var _baseMakeAiMoveV46 = window.makeAiMove;
    window.makeAiMove = function() {
        if (typeof isAnalysisBranchMode !== "undefined" && isAnalysisBranchMode) return;
        if (typeof isMatchOver === "function" && isMatchOver()) return;

        var mode = (typeof gameMode !== "undefined") ? gameMode : "pvb";
        if (mode === "bvb") {
            var turn = game.turn();
            ChessisState.activeBotId = (turn === "w") ? ChessisState.bvbWhiteBotId : ChessisState.bvbBlackBotId;
            return _baseMakeAiMoveV46();
        }
        if (mode === "bve") {
            var turn2 = game.turn();
            if (turn2 === ChessisState.bveBotSide) {
                ChessisState.activeBotId = ChessisState.bveBotId;
                return _baseMakeAiMoveV46();
            } else {
                runEngineTurnInBve(ChessisState.bveEngineCfg);
                return;
            }
        }
        return _baseMakeAiMoveV46();
    };

    // --- CHESSIS-STYLE OPENING PREVIEW MODAL (100% Real DB + Instant Local Fallback) ---
    var opState = { data: null, ply: 0, flipped: false, timer: null };

    function stopOpPlayback() {
        if (opState.timer) { clearInterval(opState.timer); opState.timer = null; }
        var btn = byId("chessis-op-play-btn");
        if (btn) btn.textContent = "▶";
    }

    function getOpPieceUrl(fenChar) {
        var color = (fenChar === fenChar.toUpperCase()) ? "w" : "b";
        var type = fenChar.toLowerCase();
        var code = color + type.toUpperCase();
        var savedP = "";
        try { savedP = localStorage.getItem("jc_last_piece_style") || localStorage.getItem("saved_chess_piece_style") || "chesscom_neo"; } catch (e) {}
        if (savedP && savedP.indexOf("chesscom_") === 0) {
            return "/static/pieces/" + savedP + "/" + code + ".png";
        }
        if (typeof window.getPieceImageUrl === "function") {
            return window.getPieceImageUrl(color, type);
        }
        return "/static/pieces/chesscom_neo/" + code + ".png";
    }

    function renderOpMiniBoard(fen) {
        var boardEl = byId("chessis-op-board");
        if (!boardEl || !fen) return;
        var placement = fen.split(" ")[0];
        var rows = placement.split("/");
        var grid = [];
        for (var r = 0; r < 8; r++) {
            var rowArr = [];
            var s = rows[r] || "";
            for (var i = 0; i < s.length; i++) {
                var ch = s[i];
                if (ch >= "1" && ch <= "8") {
                    for (var k = 0; k < parseInt(ch, 10); k++) rowArr.push("");
                } else {
                    rowArr.push(ch);
                }
            }
            grid.push(rowArr);
        }
        var html = "";
        for (var dr = 0; dr < 8; dr++) {
            for (var dc = 0; dc < 8; dc++) {
                var rr = opState.flipped ? (7 - dr) : dr;
                var cc = opState.flipped ? (7 - dc) : dc;
                var isLight = ((rr + cc) % 2 === 0);
                var pc = grid[rr] ? grid[rr][cc] : "";
                html += '<div class="chessis-op-sq ' + (isLight ? 'light' : 'dark') + '">';
                if (pc) {
                    var fbCode = ((pc === pc.toUpperCase()) ? "w" : "b") + pc.toUpperCase();
                    html += '<img src="' + getOpPieceUrl(pc) + '" onerror="this.onerror=null;this.src=\'/api/piece/cburnett/' + fbCode + '\';" alt="' + pc + '">';
                }
                html += '</div>';
            }
        }
        boardEl.innerHTML = html;
    }

    function renderOpModal() {
        var d = opState.data;
        if (!d) return;
        var titleEl = byId("chessis-op-title");
        if (titleEl) titleEl.textContent = (d.eco ? d.eco + ": " : "") + (d.name || "Opening");

        var statsEl = byId("chessis-op-stats");
        if (statsEl && d.stats) {
            statsEl.textContent = "W " + d.stats.w + "%  •  D " + d.stats.d + "%  •  B " + d.stats.b + "%";
        }
        var styleEl = byId("chessis-op-style");
        if (styleEl) styleEl.textContent = d.style || "Natural";

        var gamesEl = byId("chessis-op-games");
        if (gamesEl) {
            if (d.games && d.games > 0) {
                gamesEl.textContent = "(" + Number(d.games).toLocaleString() + " games)";
                gamesEl.style.display = "inline-block";
            } else {
                gamesEl.style.display = "none";
            }
        }

        var movesEl = byId("chessis-op-moves");
        if (movesEl) {
            var mvs = d.moves_san || [];
            if (!mvs.length) {
                movesEl.innerHTML = '<span style="color:#8b97ad;">Starting position — play moves to explore openings.</span>';
            } else {
                var out = [];
                for (var i = 0; i < mvs.length; i++) {
                    var ply = i + 1;
                    if (i % 2 === 0) out.push('<span style="color:#7d8ca3;margin-left:3px;">' + (Math.floor(i / 2) + 1) + '.</span>');
                    var act = (ply === opState.ply) ? " active" : "";
                    out.push('<span class="chessis-op-mv' + act + '" data-ply="' + ply + '">' + escapeHtml(mvs[i]) + '</span>');
                }
                movesEl.innerHTML = out.join(" ");
                movesEl.querySelectorAll(".chessis-op-mv").forEach(function(sp) {
                    sp.onclick = function() {
                        stopOpPlayback();
                        opState.ply = parseInt(sp.getAttribute("data-ply"), 10) || 0;
                        renderOpModal();
                    };
                });
            }
        }

        var fens = d.fens || [];
        var maxPly = Math.max(0, fens.length - 1);
        var idx = Math.max(0, Math.min(opState.ply, maxPly));
        if (fens[idx]) renderOpMiniBoard(fens[idx]);
        var prevBtn = byId("chessis-op-prev-btn");
        var nextBtn = byId("chessis-op-next-btn");
        if (prevBtn) { prevBtn.disabled = (idx <= 0); prevBtn.style.opacity = (idx <= 0) ? "0.35" : "1"; }
        if (nextBtn) { nextBtn.disabled = (idx >= maxPly); nextBtn.style.opacity = (idx >= maxPly) ? "0.35" : "1"; }
    }

    function buildLocalFallbackOpening(openingText, histSan) {
        var fens = ["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"];
        var validMvs = [];
        if (typeof Chess === "function") {
            var tmp = new Chess();
            fens = [tmp.fen()];
            for (var i = 0; i < Math.min(histSan.length, 16); i++) {
                var mv = tmp.move(histSan[i]);
                if (!mv) break;
                validMvs.push(mv.san);
                fens.push(tmp.fen());
            }
        }
        return {
            eco: "",
            name: openingText || "Current Opening",
            moves_san: validMvs,
            fens: fens,
            style: "Natural",
            stats: { w: 48.0, d: 16.0, b: 36.0 },
            games: 0
        };
    }

    window.openOpeningPreviewModal = function() {
        stopOpPlayback();
        var opBar = byId("opening-bar");
        var openingText = opBar ? opBar.textContent.trim() : "";
        var histSan = collectHistorySan();

        // Render immediately with local fallback so the board is NEVER blank!
        opState.flipped = (typeof currentBoardOrientation !== "undefined" && currentBoardOrientation === "b");
        opState.data = buildLocalFallbackOpening(openingText, histSan);
        opState.ply = opState.data.moves_san.length;

        var modal = byId("opening-preview-modal");
        if (modal) modal.style.display = "flex";
        renderOpModal();

        // Fetch real Chessis database stats & full opening line from backend
        $.ajax({
            url: "/api/opening-preview",
            method: "POST",
            contentType: "application/json",
            data: JSON.stringify({ opening_text: openingText, history_san: histSan }),
            success: function(resp) {
                if (resp && Array.isArray(resp.fens) && resp.fens.length) {
                    opState.data = resp;
                    opState.ply = (resp.moves_san && resp.moves_san.length) ? resp.moves_san.length : 0;
                    renderOpModal();
                }
            }
        });
    };

    window.closeOpeningPreviewModal = function() {
        stopOpPlayback();
        var modal = byId("opening-preview-modal");
        if (modal) modal.style.display = "none";
    };

    window.openingPreviewFlip = function() {
        opState.flipped = !opState.flipped;
        renderOpModal();
    };

    window.openingPreviewStep = function(delta) {
        stopOpPlayback();
        if (!opState.data || !opState.data.fens) return;
        var maxPly = opState.data.fens.length - 1;
        opState.ply = Math.max(0, Math.min(maxPly, opState.ply + delta));
        renderOpModal();
    };

    window.openingPreviewTogglePlay = function() {
        if (!opState.data || !opState.data.fens || opState.data.fens.length <= 1) return;
        if (opState.timer) { stopOpPlayback(); return; }
        var maxPly = opState.data.fens.length - 1;
        if (opState.ply >= maxPly) opState.ply = 0;
        var btn = byId("chessis-op-play-btn");
        if (btn) btn.textContent = "❚❚";
        renderOpModal();
        opState.timer = setInterval(function() {
            if (opState.ply >= maxPly) { stopOpPlayback(); return; }
            opState.ply++;
            renderOpModal();
        }, 650);
    };

    function loadOpLineToMain(startPractice) {
        if (!opState.data) return;
        var allMvs = opState.data.moves_san || [];
        var cut = opState.ply > 0 ? opState.ply : allMvs.length;
        var mvs = allMvs.slice(0, cut);
        window.closeOpeningPreviewModal();
        if (typeof startGame === "function") startGame(false);
        if (typeof game === "undefined") return;

        game.reset();
        gameHistory = [{ fen: game.fen(), move: null, moveObj: null, evalScore: 50.0, evalText: "0.0", cp: 0 }];
        for (var i = 0; i < mvs.length; i++) {
            var mvObj = game.move(mvs[i]);
            if (!mvObj) break;
            var ev = window.computeInstantEvalFromFen ? window.computeInstantEvalFromFen(game.fen()) : { score: 50.0, text: "0.0", cp: 0 };
            gameHistory.push({
                fen: game.fen(),
                move: { from: mvObj.from, to: mvObj.to },
                moveObj: mvObj,
                soundType: (typeof detectMoveSoundType === "function") ? detectMoveSoundType(game, mvObj) : "move",
                evalScore: ev.score,
                evalText: ev.text,
                cp: ev.cp
            });
        }
        historyIndex = gameHistory.length - 1;
        if (startPractice) {
            window.isRatedMatch = false;
            window.gameMode = "pvb";
            if (typeof isAnalysisBranchMode !== "undefined") isAnalysisBranchMode = false;
        }
        if (typeof renderBoard === "function") renderBoard();
        if (typeof updateStatus === "function") updateStatus();
        if (typeof window.syncChessisOpponentBar === "function") window.syncChessisOpponentBar();
        var st = byId("status");
        if (st) {
            st.textContent = startPractice
                ? ("Practice: " + (opState.data.name || "Opening") + " — Play on!")
                : ("Loaded on Main Board: " + (opState.data.name || "Opening"));
        }
        if (startPractice && typeof gameMode !== "undefined" && gameMode === "pvb" && game.turn() !== playerColor) {
            setTimeout(window.makeAiMove, 350);
        }
    }

    window.openingPreviewPractice = function() { loadOpLineToMain(true); };
    window.openingPreviewToMainBoard = function() { loadOpLineToMain(false); };
    window.openingPreviewOpenExplorer = function() {
        var fullName = (opState.data && opState.data.name) ? String(opState.data.name).trim() : "";
        var ecoCode = (opState.data && opState.data.eco) ? String(opState.data.eco).trim() : "";
        var colonParts = fullName.split(":").map(function(s) { return s.trim(); }).filter(Boolean);
        var varQuery = (colonParts.length > 1) ? colonParts[colonParts.length - 1] : fullName.split(",")[0].trim();
        var baseQuery = colonParts.length ? colonParts[0].split(",")[0].trim() : "";
        window.closeOpeningPreviewModal();

        var openedAcademy = false;
        if (typeof window.openOpeningAcademy === "function") {
            window.openOpeningAcademy();
            openedAcademy = true;
        } else if (typeof window.jcOpenOpeningAcademy === "function") {
            window.jcOpenOpeningAcademy();
            openedAcademy = true;
        } else {
            var btns = document.querySelectorAll("button, .sidebar-nav-item");
            for (var i = 0; i < btns.length; i++) {
                if ((btns[i].textContent || "").indexOf("Opening Academy") !== -1) {
                    btns[i].click();
                    openedAcademy = true;
                    break;
                }
            }
        }
        if (openedAcademy && fullName && fullName.toLowerCase() !== "starting position") {
            setTimeout(function() {
                var oaOverlay = document.getElementById("jc-oa-overlay") || document.querySelector("[id*='oa-overlay'], [id*='opening-academy']");
                if (!oaOverlay) return;
                var tabBtns = oaOverlay.querySelectorAll("button");
                for (var t = 0; t < tabBtns.length; t++) {
                    var tt = (tabBtns[t].textContent || "").toLowerCase();
                    if (tt.indexOf("3,865") !== -1 || tt.indexOf("3865") !== -1 || tt.indexOf("all eco") !== -1) {
                        tabBtns[t].click();
                        break;
                    }
                }
                var inp = oaOverlay.querySelector("input[type='text'], input[type='search'], input");
                if (!inp) return;
                function trySearch(q) {
                    inp.value = q;
                    inp.dispatchEvent(new Event("input", { bubbles: true }));
                }
                var primaryQ = varQuery || fullName;
                trySearch(primaryQ);
                setTimeout(function() {
                    var bodyTxt = (oaOverlay.textContent || "").toLowerCase();
                    var noMatch = bodyTxt.indexOf("0 matches") !== -1 || bodyTxt.indexOf("no openings") !== -1 || oaOverlay.querySelectorAll("button").length < 8;
                    if (noMatch) {
                        var shortVar = varQuery.split(" ")[0];
                        if (shortVar && shortVar.length >= 4 && shortVar !== primaryQ) {
                            trySearch(shortVar);
                            setTimeout(function() {
                                var b2 = (oaOverlay.textContent || "").toLowerCase();
                                if (b2.indexOf("0 matches") !== -1 || b2.indexOf("no openings") !== -1) {
                                    if (ecoCode) trySearch(ecoCode);
                                    else if (baseQuery) trySearch(baseQuery);
                                }
                            }, 200);
                        } else if (baseQuery) {
                            trySearch(baseQuery);
                        }
                    }
                }, 220);
            }, 260);
            return;
        }
        if (!openedAcademy && typeof openOpeningTrainerModal === "function") {
            openOpeningTrainerModal();
        }
    };

    var opBarEl = byId("opening-bar");
    if (opBarEl && !opBarEl._v46Bound) {
        opBarEl._v46Bound = true;
        opBarEl.title = "Tap to view opening moves, win stats & practice";
        opBarEl.addEventListener("click", function() {
            window.openOpeningPreviewModal();
        });
    }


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


    // =========================================================================
    // 11. NEW GAME SETUP: DIFFERENT OPENING TOGGLE
    // =========================================================================
    window.onSetupOpeningVarietyToggle = function(chk) {
        var on = Boolean(chk && chk.checked);
        ChessisState.openingMode = on ? "variety" : "exact";
        localStorage.setItem("chessis_opening_mode", ChessisState.openingMode);
        var setSel = byId("setting-opening-mode");
        if (setSel) setSel.value = ChessisState.openingMode;
        var lbl = byId("setup-opening-variety-state");
        if (lbl) {
            lbl.textContent = on ? "ON" : "OFF";
            lbl.style.color = on ? "#81b64c" : "#9ca3af";
        }
    };

    function injectSetupOpeningVarietyToggle() {
        if (byId("setup-opening-variety-group")) return;
        var tcSel = byId("setup-time");
        if (!tcSel || !tcSel.parentNode || !tcSel.parentNode.parentNode) return;
        var tcGroup = tcSel.parentNode;
        var isOn = (ChessisState.openingMode || "variety") !== "exact";

        var wrap = document.createElement("div");
        wrap.id = "setup-opening-variety-group";
        wrap.className = "setup-group";
        wrap.style.cssText = "background:#1a1917;border:1px solid #33312e;border-radius:6px;padding:8px 10px;margin-top:6px;";
        wrap.innerHTML =
            '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">' +
                '<div style="font-size:13px;font-weight:700;color:#e5e7eb;">Different Opening</div>' +
                '<label style="display:inline-flex;align-items:center;gap:6px;cursor:pointer;font-size:11px;font-weight:800;white-space:nowrap;">' +
                    '<input type="checkbox" id="setup-opening-variety-toggle" ' + (isOn ? 'checked ' : '') +
                    'onchange="window.onSetupOpeningVarietyToggle(this)" style="width:17px;height:17px;accent-color:#81b64c;cursor:pointer;">' +
                    '<span id="setup-opening-variety-state" style="color:' + (isOn ? '#81b64c' : '#9ca3af') + ';">' + (isOn ? 'ON' : 'OFF') + '</span>' +
                '</label>' +
            '</div>';

        var customGroup = byId("custom-time-group");
        var anchor = (customGroup && customGroup.parentNode === tcGroup.parentNode) ? customGroup : tcGroup;
        if (anchor.nextSibling) anchor.parentNode.insertBefore(wrap, anchor.nextSibling);
        else anchor.parentNode.appendChild(wrap);
    }

    $(document).ready(function() {
        injectSetupOpeningVarietyToggle();
    });
    var _v63OpenSetup = window.openSetupModal;
    window.openSetupModal = function() {
        if (typeof _v63OpenSetup === "function") _v63OpenSetup();
        injectSetupOpeningVarietyToggle();
        var chk = byId("setup-opening-variety-toggle");
        if (chk) {
            chk.checked = (ChessisState.openingMode || "variety") !== "exact";
            window.onSetupOpeningVarietyToggle(chk);
        }
    };


    // =========================================================================
    // 12. NEW GAME SETUP: BOT TIME MANAGEMENT MODE SELECTOR
    // =========================================================================
    window.onSetupTimeMgmtChange = function(val) {
        var safe = (val === "strict_slider" || val === "fast") ? val : "human_smart";
        localStorage.setItem("jc_time_mgmt_mode", safe);
    };

    function injectSetupTimeMgmtControl() {
        if (byId("setup-time-mgmt-group")) return;
        var anchor = byId("setup-opening-variety-group") || (byId("setup-time") ? byId("setup-time").parentNode : null);
        if (!anchor || !anchor.parentNode) return;

        var saved = localStorage.getItem("jc_time_mgmt_mode") || "human_smart";
        var wrap = document.createElement("div");
        wrap.id = "setup-time-mgmt-group";
        wrap.className = "setup-group";
        wrap.style.cssText = "margin-top:6px;";
        wrap.innerHTML =
            '<label>Time Management:</label>' +
            '<select id="setup-time-mgmt" onchange="window.onSetupTimeMgmtChange(this.value)">' +
                '<option value="human_smart"' + (saved === "human_smart" ? ' selected' : '') + '>Human Smart (Fast Opening, Deep Tactics)</option>' +
                '<option value="strict_slider"' + (saved === "strict_slider" ? ' selected' : '') + '>Strict Slider (Fixed Think Time)</option>' +
                '<option value="fast"' + (saved === "fast" ? ' selected' : '') + '>Fast / Instant Moves</option>' +
            '</select>';

        if (anchor.nextSibling) anchor.parentNode.insertBefore(wrap, anchor.nextSibling);
        else anchor.parentNode.appendChild(wrap);
    }

    $(document).ready(function() { injectSetupTimeMgmtControl(); });
    var _v65OpenSetup = window.openSetupModal;
    window.openSetupModal = function() {
        if (typeof _v65OpenSetup === "function") _v65OpenSetup();
        injectSetupTimeMgmtControl();
        var sel = byId("setup-time-mgmt");
        if (sel) sel.value = localStorage.getItem("jc_time_mgmt_mode") || "human_smart";
    };

})();
