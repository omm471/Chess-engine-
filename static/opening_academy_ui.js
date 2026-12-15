/* Johnny Chess Opening Academy — v4 (Zero-Blink Animation + Always-Visible Tiers + Step 3 Match Sync) */
(function () {
  if (window.__jcOpeningAcademyV4) return;
  window.__jcOpeningAcademyV4 = true;

  var START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
  var FILES = ["a", "b", "c", "d", "e", "f", "g", "h"];
  var FEN_PIECE_MAP = {
    K: "wK", Q: "wQ", R: "wR", B: "wB", N: "wN", P: "wP",
    k: "bK", q: "bQ", r: "bR", b: "bB", n: "bN", p: "bP"
  };

  var TIER_META = [
    { id: "beginner",     short: "Beginner",     elo: "400–1000",  goal: "Center control, fast development, king safety & avoiding cheap traps." },
    { id: "intermediate", short: "Intermediate", elo: "1000–1600", goal: "Pawn structures, solid Black defenses & tactical motifs." },
    { id: "pro",          short: "Pro",          elo: "1600–2000", goal: "Dynamic imbalances, sharp theory & move-order precision." },
    { id: "master",       short: "Master",       elo: "2000–2399", goal: "Anti-theory weapons, prophylaxis & positional planning." },
    { id: "grandmaster",  short: "GM",           elo: "2400+",     goal: "Deep 15–25 move concrete book lines & endgame transitions." }
  ];

  var state = {
    stats: null,
    activeTier: "beginner",
    activeFilter: "all", // all | white | black | trap | eco
    activeGroup: "",
    searchQuery: "",
    filterDrawerOpen: false,
    items: [],
    ecoItems: [],
    view: "catalog", // catalog | trainer
    mode: "learn",   // learn | drill
    panelTab: "coach",
    line: null,
    stepIdx: 0,
    orientation: "white",
    selectedSq: null,
    drillMistakes: 0,
    drillHintShown: false,
    drillFinished: false,
    autoTimer: null,
    bookMoves: [],
    statusText: "",
    statusKind: "info",
    trainerDomReady: false,
    renderedOrientation: ""
  };

  // --- Consistent Piece URL matching user's active Settings ---
  function pieceImgUrl(code) {
    var pref = (localStorage.getItem("jc_last_piece_style") || "chesscom_neo").trim().toLowerCase();
    pref = pref.replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
    if (!pref || pref === "classic_offline" || pref === "offline_classic" || pref === "classic" || pref === "blindfold") {
      return "/static/pieces/chesscom_neo/" + code + ".png";
    }
    if (pref.indexOf("chesscom_") === 0) {
      return "/static/pieces/" + pref + "/" + code + ".png";
    }
    return "/static/pieces/" + pref + "/" + code + ".svg";
  }

  // --- Realistic Chess Sound Engine (Native Hook + Move/Capture/Castle/Check/Mate) ---
  var _oaAudioCtx = null;
  function getOaCtx() {
    var AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    if (!_oaAudioCtx) _oaAudioCtx = new AC();
    if (_oaAudioCtx.state === "suspended") _oaAudioCtx.resume();
    return _oaAudioCtx;
  }

  function playWoodClick(delay, freq, peakGain, dur) {
    var ctx = getOaCtx();
    if (!ctx) return;
    var now = ctx.currentTime + (delay || 0);
    // Warm wooden thump (low body + short transient)
    var osc = ctx.createOscillator();
    var g = ctx.createGain();
    osc.type = "triangle";
    osc.frequency.setValueAtTime(freq || 180, now);
    osc.frequency.exponentialRampToValueAtTime(52, now + (dur || 0.065));
    g.gain.setValueAtTime(peakGain || 0.42, now);
    g.gain.exponentialRampToValueAtTime(0.001, now + (dur || 0.07));
    osc.connect(g);
    g.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + (dur || 0.075) + 0.01);
  }

  function playOaChessSound(san, isWrong) {
    try {
      if (isWrong) {
        playWoodClick(0, 130, 0.25, 0.09);
        playWoodClick(0.08, 100, 0.25, 0.11);
        return;
      }
      var s = String(san || "");
      var isMate = s.indexOf("#") !== -1;
      var isCheck = !isMate && s.indexOf("+") !== -1;
      var isCastle = /^O-O(-O)?/.test(s);
      var isCap = s.indexOf("x") !== -1;

      // 1. Always use Main App's active Sound Theme Pack (e.g. Chess.com Original) first!
      if (window.__jcNativeBridgeV6 && typeof window.__jcNativeBridgeV6.playSound === "function") {
        var nativeKey = isMate ? "game-end" : (isCheck ? "check" : (isCastle ? "castle" : (isCap ? "capture" : "move")));
        if (window.__jcNativeBridgeV6.playSound(nativeKey)) return;
      }
      if (typeof window.playSound === "function") {
        if (isMate) window.playSound("game-end");
        else if (isCheck) window.playSound("check");
        else if (isCastle) window.playSound("castle");
        else if (isCap) window.playSound("capture");
        else window.playSound("move");
        return;
      }
      if (typeof window.playMoveSound === "function") {
        window.playMoveSound(isCap ? "capture" : (isCastle ? "castle" : "move"));
        return;
      }

      if (isCastle) {
        playWoodClick(0.00, 195, 0.46, 0.06);
        playWoodClick(0.095, 148, 0.50, 0.065);
      } else if (isMate) {
        playWoodClick(0.00, 140, 0.52, 0.07);
        var ctx = getOaCtx();
        if (ctx) {
          [523.25, 659.25, 783.99, 1046.5].forEach(function (f, idx) {
            var osc = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime + 0.04 + idx * 0.07;
            osc.type = "triangle";
            osc.frequency.setValueAtTime(f, t);
            g.gain.setValueAtTime(0.28, t);
            g.gain.exponentialRampToValueAtTime(0.001, t + 0.30);
            osc.connect(g); g.connect(ctx.destination);
            osc.start(t); osc.stop(t + 0.32);
          });
        }
      } else if (isCheck) {
        playWoodClick(0.00, 165, 0.40, 0.06);
        var ctx2 = getOaCtx();
        if (ctx2) {
          [660, 880].forEach(function (f, idx) {
            var osc = ctx2.createOscillator(), g = ctx2.createGain(), t = ctx2.currentTime + idx * 0.055;
            osc.type = "sine";
            osc.frequency.setValueAtTime(f, t);
            g.gain.setValueAtTime(0.22, t);
            g.gain.exponentialRampToValueAtTime(0.001, t + 0.13);
            osc.connect(g); g.connect(ctx2.destination);
            osc.start(t); osc.stop(t + 0.14);
          });
        }
      } else if (isCap) {
        playWoodClick(0.00, 130, 0.56, 0.075);
      } else {
        playWoodClick(0.00, 185, 0.40, 0.058);
      }
    } catch (e) {}
  }

  function showOaToast(msg) {
    var old = document.getElementById("jc-oa-toast");
    if (old) old.remove();
    var t = document.createElement("div");
    t.id = "jc-oa-toast";
    t.textContent = msg;
    t.style.cssText =
      "position:fixed;top:54px;left:50%;transform:translateX(-50%);z-index:99999;" +
      "background:#262421;color:#a9d18e;border:1px solid #769656;border-radius:8px;" +
      "padding:8px 14px;font-size:12px;font-weight:700;box-shadow:0 6px 20px rgba(0,0,0,0.6);" +
      "max-width:92vw;text-align:center;pointer-events:none;";
    document.body.appendChild(t);
    setTimeout(function () { if (t.parentNode) t.remove(); }, 3200);
  }

  function escapeHtml(s) {
    return String(s || "").replace(/[&<>"']/g, function (m) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[m];
    });
  }

  function parseFenBoard(fen) {
    var boardMap = {};
    var rows = (fen || START_FEN).split(" ")[0].split("/");
    for (var r = 0; r < 8 && r < rows.length; r++) {
      var rank = 8 - r, fileIdx = 0;
      for (var c = 0; c < rows[r].length; c++) {
        var ch = rows[r][c];
        if (ch >= "1" && ch <= "8") fileIdx += parseInt(ch, 10);
        else if (FEN_PIECE_MAP[ch]) { boardMap[FILES[fileIdx] + rank] = FEN_PIECE_MAP[ch]; fileIdx++; }
      }
    }
    return boardMap;
  }

  function sqToGridPos(sq, orientation) {
    var f = FILES.indexOf(sq[0]);
    var r = parseInt(sq[1], 10);
    return {
      col: orientation === "white" ? f : (7 - f),
      row: orientation === "white" ? (8 - r) : (r - 1)
    };
  }

  function buildArrowSvg(fromSq, toSq, orientation, color) {
    if (!fromSq || !toSq) return "";
    var aPos = sqToGridPos(fromSq, orientation);
    var bPos = sqToGridPos(toSq, orientation);
    var ax = aPos.col * 100 + 50, ay = aPos.row * 100 + 50;
    var bx = bPos.col * 100 + 50, by = bPos.row * 100 + 50;
    var dx = bx - ax, dy = by - ay;
    var len = Math.sqrt(dx * dx + dy * dy) || 1;
    var x2 = bx - (dx / len) * 22, y2 = by - (dy / len) * 22;
    var col = color || "rgba(129, 182, 76, 0.88)";
    return (
      '<defs><marker id="jcOaHead" markerWidth="4" markerHeight="4" refX="2.2" refY="2" orient="auto">' +
      '<polygon points="0 0, 4 2, 0 4" fill="' + col + '"/></marker></defs>' +
      '<line x1="' + ax + '" y1="' + ay + '" x2="' + x2 + '" y2="' + y2 + '" ' +
      'stroke="' + col + '" stroke-width="18" stroke-linecap="round" marker-end="url(#jcOaHead)"/>'
    );
  }

  function stopAutoPlay() {
    if (state.autoTimer) { clearInterval(state.autoTimer); state.autoTimer = null; }
  }

  function getCurrentFen() {
    if (!state.line || !state.line.steps || state.stepIdx <= 0) return START_FEN;
    var idx = Math.min(state.stepIdx, state.line.steps.length) - 1;
    return state.line.steps[idx].fen_after || START_FEN;
  }

  function fetchStats() {
    fetch("/api/openings/stats")
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d && d.ok) {
          state.stats = d;
          var pill = document.getElementById("jc-oa-count-pill");
          if (pill) pill.textContent = d.eco_total + " ECO";
        }
      }).catch(function () {});
  }

  function fetchCatalog() {
    var q = state.searchQuery.trim();
    if (state.activeFilter === "eco" || q.length > 0) {
      // Global search across ALL tiers when q is non-empty!
      var u = "/api/openings/eco_search?tier=" + encodeURIComponent(q ? "" : state.activeTier) +
              "&group=" + encodeURIComponent(state.activeGroup) +
              "&q=" + encodeURIComponent(q) + "&limit=45";
      fetch(u).then(function (r) { return r.json(); }).then(function (d) {
        state.ecoItems = (d && d.openings) ? d.openings : [];
        renderCatalogBody();
      }).catch(function () {});
      return;
    }

    var kind = (state.activeFilter === "trap") ? "trap" : "";
    var side = (state.activeFilter === "white" || state.activeFilter === "black") ? state.activeFilter : "";
    var url = "/api/openings/curriculum?tier=" + encodeURIComponent(state.activeTier) +
              "&kind=" + encodeURIComponent(kind) +
              "&side=" + encodeURIComponent(side) +
              "&group=" + encodeURIComponent(state.activeGroup);
    fetch(url).then(function (r) { return r.json(); }).then(function (d) {
      if (d && d.ok) {
        state.items = d.items || [];
        renderCatalogBody();
      }
    }).catch(function () {});
  }

  function fetchBookForCurrentFen() {
    fetch("/api/openings/book?fen=" + encodeURIComponent(getCurrentFen()))
      .then(function (r) { return r.json(); })
      .then(function (d) {
        state.bookMoves = (d && d.ok && d.moves) ? d.moves : [];
        if (state.view === "trainer" && state.panelTab === "book") updateTrainerPanelOnly();
      }).catch(function () {});
  }

  // --- STEP 3 (V5 Fixed): Play Bot from EXACT Current Move with Full Board Sync ---
  function startLiveSparWithLine(lineObj) {
    if (!lineObj || !lineObj.steps) return;
    stopAutoPlay();
    var ov = document.getElementById("jc-oa-overlay");
    if (ov) ov.classList.remove("is-open");

    // Only load moves up to the EXACT step the user is currently viewing!
    // (If user is at step 0, start fresh from Move 1; if at step k, start cleanly at step k)
    var upto = Math.max(0, Math.min(state.stepIdx || 0, lineObj.steps.length));
    var sans = lineObj.steps.slice(0, upto).map(function (s) { return s.san; });
    var userSide = (lineObj.side === "black") ? "black" : "white";
    var synced = false;

    try {
      // 1. Prefer in-scope Native Bridge V6 (resets premoves, syncs visual board + bot turn cleanly)
      if (window.__jcNativeBridgeV6 && typeof window.__jcNativeBridgeV6.loadOpening === "function") {
        var res = window.__jcNativeBridgeV6.loadOpening(sans, userSide);
        synced = !!(res && res.ok);
      }
      // 2. Direct global fallback (game + board + UI refresh)
      if (!synced && typeof game !== "undefined" && game && typeof game.reset === "function") {
        game.reset();
        for (var i = 0; i < sans.length; i++) {
          game.move(sans[i]);
        }
        var targetFen = game.fen();
        var bObj = (typeof board !== "undefined" && board) ? board : (window.board || window.chessBoard || null);
        if (bObj) {
          if (typeof bObj.orientation === "function") bObj.orientation(userSide);
          if (typeof bObj.position === "function") bObj.position(targetFen, false);
        }
        if (typeof window.playerColor !== "undefined") window.playerColor = (userSide === "black" ? "b" : "w");
        if (typeof window.renderBoard === "function") window.renderBoard();
        if (typeof window.updateStatus === "function") window.updateStatus();
        if (typeof window.updateMoveHistory === "function") window.updateMoveHistory();
        if (typeof window.renderMoveHistory === "function") window.renderMoveHistory();
        if (typeof window.updateOpeningName === "function") window.updateOpeningName();
        if (typeof window.updateEvaluation === "function") window.updateEvaluation();
        synced = !!bObj;
      }
    } catch (e) {}

    window.__jcActiveAcademyOpening = {
      eco: lineObj.eco,
      name: lineObj.name + (lineObj.variation ? (": " + lineObj.variation) : ""),
      plies: upto
    };

    if (synced) {
      var msg = upto === 0
        ? ("⚔️ Fresh Game (" + userSide.toUpperCase() + ") — Play " + lineObj.name + " from Move 1!")
        : ("⚔️ Playing Bot from Move " + Math.ceil(upto / 2) + " (" + lineObj.eco + " " + lineObj.name + ")");
      showOaToast(msg);

      // Bot move is already triggered inside __jcNativeBridgeV6.loadOpening; skip duplicate call
      if (false) //
      setTimeout(function () {
        try {
          if (typeof game !== "undefined" && game && !game.game_over()) {
            var turnSide = game.turn() === "w" ? "white" : "black";
            if (turnSide !== userSide) {
              if (typeof makeBestMove === "function") makeBestMove();
              else if (typeof makeBotMove === "function") makeBotMove();
              else if (typeof requestBotMove === "function") requestBotMove();
              else if (typeof getBotMove === "function") getBotMove();
            }
          }
        } catch (e) {}
      }, 350);
    } else {
      showOaToast("⚔️ Opening ready — Tap New Game to start playing vs Bot.");
    }
  }

  // --- Live Move-by-Move Dynamic ECO & Variation Header Lookup ---
  function updateLiveVariationHeader() {
    var subEl = document.getElementById("jc-oa-live-var");
    if (!subEl || !state.line) return;
    var steps = state.line.steps || [];
    if (state.stepIdx <= 0) {
      subEl.textContent = "A00 · Starting Position — Target: " + state.line.variation;
      return;
    }
    var playedSans = steps.slice(0, state.stepIdx).map(function (s) { return s.san; }).join(" ");
    fetch("/api/openings/identify?moves=" + encodeURIComponent(playedSans))
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d || !d.ok) return;
        var curSub = document.getElementById("jc-oa-live-var");
        if (curSub) {
          curSub.textContent = (d.eco || state.line.eco) + " · " + (d.full_name || state.line.variation);
        }
      }).catch(function () {});
  }

  function openLine(lineId, mode, isEco) {
    stopAutoPlay();
    var ep = isEco ? ("/api/openings/eco/" + encodeURIComponent(lineId)) : ("/api/openings/line/" + encodeURIComponent(lineId));
    fetch(ep).then(function (r) { return r.json(); }).then(function (d) {
      if (!d || !d.ok || !d.line) return;
      state.line = d.line;
      state.view = "trainer";
      state.mode = mode || "learn";
      state.panelTab = "coach";
      state.orientation = d.line.side === "black" ? "black" : "white";
      state.stepIdx = 0;
      state.selectedSq = null;
      state.drillMistakes = 0;
      state.drillHintShown = false;
      state.drillFinished = false;
      state.trainerDomReady = false;
      state.statusText = state.mode === "drill"
        ? ("Play " + state.orientation.toUpperCase() + "'s theory move on the board.")
        : "Follow the green arrow and tap Next.";
      state.statusKind = "info";
      renderChromeVisibility();
      mountTrainerSkeleton();
      syncTrainerBoardInPlace(null);
      updateTrainerPanelOnly();
      fetchBookForCurrentFen();
      if (state.mode === "drill") maybeAutoPlayOpponentMove();
    }).catch(function () {});
  }

  function advanceStepAnimated(newIdx, animateStep) {
    var prevIdx = state.stepIdx;
    state.stepIdx = newIdx;
    if (animateStep) {
      playOaChessSound(animateStep.san, false);
    }
    syncTrainerBoardInPlace(animateStep);
    updateTrainerPanelOnly();
    updateLiveVariationHeader();
    fetchBookForCurrentFen();
  }

  function maybeAutoPlayOpponentMove() {
    if (state.mode !== "drill" || !state.line || state.drillFinished) return;
    var steps = state.line.steps || [];
    if (state.stepIdx >= steps.length) { finishDrill(); return; }
    var nextStep = steps[state.stepIdx];
    if (nextStep.turn !== state.orientation) {
      setTimeout(function () {
        if (state.mode !== "drill" || !state.line) return;
        state.selectedSq = null;
        state.drillHintShown = false;
        advanceStepAnimated(state.stepIdx + 1, nextStep);
        if (state.stepIdx >= steps.length) finishDrill();
      }, 400);
    }
  }

  function finishDrill() {
    if (state.drillFinished || !state.line) return;
    state.drillFinished = true;
    state.statusText = state.drillMistakes === 0
      ? "Perfect! 0 mistakes — Mastery updated."
      : ("Completed with " + state.drillMistakes + " mistake(s) — Scheduled for review.");
    state.statusKind = "ok";
    updateTrainerPanelOnly();

    fetch("/api/openings/drill/result", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ line_id: state.line.id, correct: true, mistakes: state.drillMistakes })
    })
    .then(function (r) { return r.json(); })
    .then(function (d) {
      if (d && d.ok && state.line) {
        state.line.progress = state.line.progress || {};
        state.line.progress.mastery_pct = d.mastery_pct;
        state.statusText = "Mastery: " + d.mastery_pct + "% · Next review in " + d.interval_days + "d";
        updateTrainerPanelOnly();
      }
    }).catch(function () {});
  }

  function handleSquareTap(sq) {
    if (!state.line || state.mode !== "drill" || state.drillFinished) return;
    var steps = state.line.steps || [];
    if (state.stepIdx >= steps.length) return;
    var expected = steps[state.stepIdx];
    if (expected.turn !== state.orientation) return;

    var boardMap = parseFenBoard(getCurrentFen());
    var pieceOnSq = boardMap[sq];
    var myPrefix = state.orientation === "white" ? "w" : "b";

    if (!state.selectedSq) {
      if (pieceOnSq && pieceOnSq[0] === myPrefix) { state.selectedSq = sq; syncTrainerBoardInPlace(null); }
      return;
    }
    if (state.selectedSq === sq) { state.selectedSq = null; syncTrainerBoardInPlace(null); return; }
    if (pieceOnSq && pieceOnSq[0] === myPrefix) { state.selectedSq = sq; syncTrainerBoardInPlace(null); return; }

    if ((state.selectedSq + sq) === expected.uci.slice(0, 4)) {
      state.selectedSq = null;
      state.drillHintShown = false;
      state.statusText = "Correct! " + expected.san + " — " + (expected.note || "");
      state.statusKind = "ok";
      advanceStepAnimated(state.stepIdx + 1, expected);
      maybeAutoPlayOpponentMove();
    } else {
      state.drillMistakes++;
      state.selectedSq = null;
      state.statusText = "Not the theory move. Try again or tap Hint.";
      state.statusKind = "err";
      playOaChessSound("", true);
      syncTrainerBoardInPlace(null);
      updateTrainerPanelOnly();
      var wrongEl = document.querySelector('#jc-oa-grid .jc-oa-sq[data-sq="' + sq + '"]');
      if (wrongEl) {
        wrongEl.classList.add("wrong-flash");
        setTimeout(function () { wrongEl.classList.remove("wrong-flash"); }, 380);
      }
    }
  }

  // --- ZERO-BLINK PERSISTENT BOARD SKELETON + IN-PLACE DIFF & GLIDE ANIMATION ---
  function mountTrainerSkeleton() {
    var body = document.getElementById("jc-oa-body");
    if (!body || !state.line) return;

    body.innerHTML =
      '<div class="jc-oa-trainer-top">' +
        '<div style="display:flex;align-items:center;gap:8px;min-width:0;">' +
          '<button type="button" class="jc-oa-btn subtle" id="jc-oa-back" style="flex:0 0 auto;padding:5px 9px;">←</button>' +
          '<div style="min-width:0;">' +
            '<div style="font-size:13.5px;font-weight:800;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' + escapeHtml(state.line.name) + '</div>' +
            '<div id="jc-oa-live-var" style="font-size:11px;color:#a9d18e;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' + escapeHtml(state.line.eco + " · " + state.line.variation) + '</div>' +
          '</div>' +
        '</div>' +
        '<div class="jc-oa-seg">' +
          '<button type="button" id="jc-oa-sw-learn">Learn</button>' +
          '<button type="button" id="jc-oa-sw-drill">Drill</button>' +
        '</div>' +
      '</div>' +
      '<div class="jc-oa-trainer">' +
        '<div>' +
          '<div class="jc-oa-board-box" id="jc-oa-board-box">' +
            '<div class="jc-oa-board-grid" id="jc-oa-grid"></div>' +
            '<svg class="jc-oa-trail-svg" id="jc-oa-trail-svg" viewBox="0 0 800 800"></svg><svg class="jc-oa-arrow-svg" id="jc-oa-arrow-svg" viewBox="0 0 800 800"></svg>' +
          '</div>' +
          '<div class="jc-oa-controls" id="jc-oa-controls"></div>' +
        '</div>' +
        '<div class="jc-oa-panel">' +
          '<div class="jc-oa-ptabs">' +
            '<button type="button" class="jc-oa-ptab" data-ptab="coach">Coach</button>' +
            '<button type="button" class="jc-oa-ptab" data-ptab="moves" id="jc-oa-tab-moves">Moves</button>' +
            '<button type="button" class="jc-oa-ptab" data-ptab="book">Master Book</button>' +
          '</div>' +
          '<div class="jc-oa-pbody" id="jc-oa-pbody"></div>' +
        '</div>' +
      '</div>';

    document.getElementById("jc-oa-back").onclick = function () {
      stopAutoPlay();
      state.view = "catalog";
      state.trainerDomReady = false;
      renderChromeVisibility();
      fetchCatalog();
    };
    document.getElementById("jc-oa-sw-learn").onclick = function () {
      stopAutoPlay();
      state.mode = "learn";
      state.drillHintShown = false;
      state.statusText = "Guided Learn active.";
      state.statusKind = "info";
      syncTrainerBoardInPlace(null);
      updateTrainerPanelOnly();
    };
    document.getElementById("jc-oa-sw-drill").onclick = function () {
      openLine(state.line.id.replace(/^eco_/, ""), "drill", state.line.id.indexOf("eco_") === 0);
    };
    body.querySelectorAll(".jc-oa-ptab").forEach(function (t) {
      t.onclick = function () { state.panelTab = t.getAttribute("data-ptab"); updateTrainerPanelOnly(); };
    });

    state.trainerDomReady = true;
    state.renderedOrientation = "";
    buildPersistentSquares();
  }

  function buildPersistentSquares() {
    var grid = document.getElementById("jc-oa-grid");
    if (!grid) return;
    grid.innerHTML = "";
    for (var row = 0; row < 8; row++) {
      for (var col = 0; col < 8; col++) {
        var fileIdx = state.orientation === "white" ? col : (7 - col);
        var rank = state.orientation === "white" ? (8 - row) : (row + 1);
        var sq = FILES[fileIdx] + rank;
        var sqDiv = document.createElement("div");
        sqDiv.className = "jc-oa-sq " + (((fileIdx + rank) % 2 === 1) ? "light" : "dark");
        sqDiv.setAttribute("data-sq", sq);
        if (col === 0) {
          var cr = document.createElement("span");
          cr.className = "jc-oa-coord-r";
          cr.textContent = String(rank);
          sqDiv.appendChild(cr);
        }
        if (row === 7) {
          var cf = document.createElement("span");
          cf.className = "jc-oa-coord-f";
          cf.textContent = FILES[fileIdx];
          sqDiv.appendChild(cf);
        }
        (function (squareName) {
          sqDiv.onclick = function () { handleSquareTap(squareName); };
        })(sq);
        grid.appendChild(sqDiv);
      }
    }
    state.renderedOrientation = state.orientation;
  }

  function syncTrainerBoardInPlace(animateStep) {
    if (!state.trainerDomReady || !state.line) return;
    if (state.renderedOrientation !== state.orientation) {
      buildPersistentSquares();
    }

    var steps = state.line.steps || [];
    var boardMap = parseFenBoard(getCurrentFen());
    var lastStep = state.stepIdx > 0 ? steps[state.stepIdx - 1] : null;
    var nextStep = state.stepIdx < steps.length ? steps[state.stepIdx] : null;

    var grid = document.getElementById("jc-oa-grid");
    var boardBox = document.getElementById("jc-oa-board-box");
    if (!grid || !boardBox) return;

    // Smooth Glowing Piece Trail + Glide Animation (including Castling Rook!)
    function spawnPieceGlide(fromSq, toSq, pieceCode, trailColor) {
      var fPos = sqToGridPos(fromSq, state.orientation);
      var tPos = sqToGridPos(toSq, state.orientation);

      // Draw fading luminous motion trail behind the moving piece
      var trailSvg = document.getElementById("jc-oa-trail-svg");
      if (trailSvg) {
        var ax = fPos.col * 100 + 50, ay = fPos.row * 100 + 50;
        var bx = tPos.col * 100 + 50, by = tPos.row * 100 + 50;
        var ns = "http://www.w3.org/2000/svg";
        var ln = document.createElementNS(ns, "line");
        ln.setAttribute("x1", String(ax));
        ln.setAttribute("y1", String(ay));
        ln.setAttribute("x2", String(bx));
        ln.setAttribute("y2", String(by));
        ln.setAttribute("stroke", trailColor || "rgba(255, 215, 70, 0.72)");
        ln.setAttribute("class", "jc-oa-trail-line");
        trailSvg.appendChild(ln);
        setTimeout(function () { if (ln.parentNode) ln.remove(); }, 440);
      }

      var flyer = document.createElement("img");
      flyer.className = "jc-oa-fly-piece";
      flyer.src = pieceImgUrl(pieceCode);
      flyer.onerror = function () { this.src = "/static/pieces/chesscom_neo/" + pieceCode + ".png"; };
      flyer.style.left = "0";
      flyer.style.top = "0";
      flyer.style.transform = "translate(" + (fPos.col * 100) + "%, " + (fPos.row * 100) + "%)";
      boardBox.appendChild(flyer);
      flyer.getBoundingClientRect();
      flyer.style.transform = "translate(" + (tPos.col * 100) + "%, " + (tPos.row * 100) + "%)";
      setTimeout(function () {
        if (flyer.parentNode) flyer.remove();
        var destImg = grid.querySelector('.jc-oa-sq[data-sq="' + toSq + '"] img');
        if (destImg) destImg.style.visibility = "visible";
      }, 340);
    }

    var hideDestSet = {};
    if (animateStep && animateStep.from && animateStep.to && boardMap[animateStep.to]) {
      var movedCode = boardMap[animateStep.to];
      hideDestSet[animateStep.to] = true;
      var isCap = animateStep.san && animateStep.san.indexOf("x") !== -1;
      spawnPieceGlide(animateStep.from, animateStep.to, movedCode, isCap ? "rgba(248, 113, 113, 0.78)" : "rgba(250, 204, 21, 0.72)");

      // Animate Rook too during Castling (O-O / O-O-O)
      if (/^O-O(-O)?/.test(animateStep.san || "")) {
        var rMap = { "e1g1": ["h1", "f1", "wR"], "e1c1": ["a1", "d1", "wR"], "e8g8": ["h8", "f8", "bR"], "e8c8": ["a8", "d8", "bR"] };
        var rInfo = rMap[animateStep.from + animateStep.to];
        if (rInfo) {
          hideDestSet[rInfo[1]] = true;
          spawnPieceGlide(rInfo[0], rInfo[1], rInfo[2], "rgba(129, 182, 76, 0.65)");
        }
      }
    }

    var sqEls = grid.querySelectorAll(".jc-oa-sq");
    for (var i = 0; i < sqEls.length; i++) {
      var el = sqEls[i];
      var sq = el.getAttribute("data-sq");
      el.classList.toggle("selected", state.selectedSq === sq);
      el.classList.toggle("last-move", !!(lastStep && (lastStep.from === sq || lastStep.to === sq)));
      var isHint = !!(state.mode === "drill" && state.drillHintShown && nextStep && (nextStep.from === sq || nextStep.to === sq));
      el.classList.toggle("hint-from", isHint);

      var wantPiece = boardMap[sq] || "";
      var existingImg = el.querySelector("img");
      if (wantPiece) {
        if (!existingImg) {
          existingImg = document.createElement("img");
          existingImg.setAttribute("data-oa-code", wantPiece);
          existingImg.src = pieceImgUrl(wantPiece);
          existingImg.onerror = (function (c) {
            return function () { this.src = "/static/pieces/chesscom_neo/" + c + ".png"; };
          })(wantPiece);
          el.appendChild(existingImg);
        } else if (existingImg.getAttribute("data-oa-code") !== wantPiece) {
          existingImg.setAttribute("data-oa-code", wantPiece);
          existingImg.src = pieceImgUrl(wantPiece);
        }
        existingImg.style.visibility = !!hideDestSet[sq] ? "hidden" : "visible";
      } else if (existingImg) {
        existingImg.remove();
      }
    }

    var arrowSvg = document.getElementById("jc-oa-arrow-svg");
    if (arrowSvg) {
      if (nextStep && (state.mode === "learn" || state.drillHintShown)) {
        arrowSvg.innerHTML = buildArrowSvg(
          nextStep.from, nextStep.to, state.orientation,
          state.mode === "drill" ? "rgba(250, 204, 21, 0.9)" : "rgba(129, 182, 76, 0.88)"
        );
      } else {
        arrowSvg.innerHTML = "";
      }
    }
  }

  function updateTrainerPanelOnly() {
    if (!state.trainerDomReady || !state.line) return;
    var steps = state.line.steps || [];
    var lastStep = state.stepIdx > 0 ? steps[state.stepIdx - 1] : null;
    var nextStep = state.stepIdx < steps.length ? steps[state.stepIdx] : null;

    var swL = document.getElementById("jc-oa-sw-learn");
    var swD = document.getElementById("jc-oa-sw-drill");
    if (swL) swL.classList.toggle("active", state.mode === "learn");
    if (swD) swD.classList.toggle("active", state.mode === "drill");

    var tabM = document.getElementById("jc-oa-tab-moves");
    if (tabM) tabM.textContent = "Moves (" + state.stepIdx + "/" + steps.length + ")";

    document.querySelectorAll("#jc-oa-overlay .jc-oa-ptab").forEach(function (t) {
      t.classList.toggle("active", t.getAttribute("data-ptab") === state.panelTab);
    });

    // Update Controls Row (with Step 3 "⚔️ Play vs Bot"!)
    var ctrl = document.getElementById("jc-oa-controls");
    if (ctrl) {
      ctrl.innerHTML =
        '<button type="button" class="jc-oa-btn subtle" id="jc-oa-flip">⇅ Flip</button>' +
        (state.mode === "learn"
          ? '<button type="button" class="jc-oa-btn subtle" id="jc-oa-prev">◀</button>' +
            '<button type="button" class="jc-oa-btn primary" id="jc-oa-next">Next ▶</button>' +
            '<button type="button" class="jc-oa-btn subtle" id="jc-oa-auto">' + (state.autoTimer ? "⏸" : "▶ Auto") + '</button>'
          : '<button type="button" class="jc-oa-btn subtle" id="jc-oa-hint">💡 Hint</button>' +
            '<button type="button" class="jc-oa-btn primary" id="jc-oa-restart">↺ Restart</button>') +
        '<button type="button" class="jc-oa-btn spar" id="jc-oa-spar">⚔️ Play Bot</button>';

      document.getElementById("jc-oa-flip").onclick = function () {
        state.orientation = state.orientation === "white" ? "black" : "white";
        syncTrainerBoardInPlace(null);
      };
      document.getElementById("jc-oa-spar").onclick = function () {
        startLiveSparWithLine(state.line);
      };
      var bPrev = document.getElementById("jc-oa-prev");
      if (bPrev) bPrev.onclick = function () {
        stopAutoPlay();
        if (state.stepIdx > 0) {
          var prevMv = steps[state.stepIdx - 1];
          playOaChessSound(prevMv ? prevMv.san : "e4", false);
          advanceStepAnimated(state.stepIdx - 1, null);
        }
      };
      var bNext = document.getElementById("jc-oa-next");
      if (bNext) bNext.onclick = function () {
        stopAutoPlay();
        if (state.stepIdx < steps.length) advanceStepAnimated(state.stepIdx + 1, steps[state.stepIdx]);
      };
      var bAuto = document.getElementById("jc-oa-auto");
      if (bAuto) bAuto.onclick = function () {
        if (state.autoTimer) { stopAutoPlay(); updateTrainerPanelOnly(); return; }
        if (state.stepIdx >= steps.length) advanceStepAnimated(0, null);
        state.autoTimer = setInterval(function () {
          if (state.stepIdx < steps.length) advanceStepAnimated(state.stepIdx + 1, steps[state.stepIdx]);
          else { stopAutoPlay(); updateTrainerPanelOnly(); }
        }, 950);
        updateTrainerPanelOnly();
      };
      var bHint = document.getElementById("jc-oa-hint");
      if (bHint) bHint.onclick = function () {
        state.drillHintShown = true;
        if (nextStep) {
          state.statusText = "Hint: " + nextStep.san + " (" + nextStep.from + " → " + nextStep.to + ")";
          state.statusKind = "info";
        }
        syncTrainerBoardInPlace(null);
        updateTrainerPanelOnly();
      };
      var bRestart = document.getElementById("jc-oa-restart");
      if (bRestart) bRestart.onclick = function () {
        openLine(state.line.id.replace(/^eco_/, ""), "drill", state.line.id.indexOf("eco_") === 0);
      };
    }

    var pbody = document.getElementById("jc-oa-pbody");
    if (!pbody) return;
    if (state.panelTab === "coach") {
      var noteHtml = "";
      if (state.mode === "learn") {
        noteHtml = lastStep
          ? ('<strong>Move ' + Math.ceil(lastStep.ply / 2) + (lastStep.turn === "white" ? ". " : "... ") + escapeHtml(lastStep.san) + ':</strong> ' + escapeHtml(lastStep.note))
          : ('<strong>' + escapeHtml(state.line.name) + ':</strong> ' + escapeHtml(state.line.summary));
      } else {
        noteHtml = state.drillFinished
          ? ('<strong>Line Completed!</strong> ' + escapeHtml(state.line.name) + ' — ' + escapeHtml(state.line.variation))
          : (nextStep && nextStep.turn === state.orientation
              ? ('<strong>Your turn (' + state.orientation.toUpperCase() + '):</strong> Tap piece & target square for move ' + Math.ceil(nextStep.ply / 2) + '.')
              : '<strong>Opponent moving...</strong>');
      }
      pbody.innerHTML = '<div class="jc-oa-note">' + noteHtml + '</div>' +
        (state.statusText ? '<div class="jc-oa-status ' + state.statusKind + '">' + escapeHtml(state.statusText) + '</div>' : '');
    } else if (state.panelTab === "moves") {
      pbody.innerHTML = '<div class="jc-oa-moves-strip">' + steps.map(function (s, idx) {
        var num = (idx % 2 === 0) ? (Math.floor(idx / 2) + 1 + ". ") : "";
        var hidden = (state.mode === "drill" && idx >= state.stepIdx);
        return '<span class="jc-oa-mv-chip ' + (idx === state.stepIdx - 1 ? "active" : "") + '" data-ply="' + (idx + 1) + '">' + escapeHtml(hidden ? (num + "?") : (num + s.san)) + '</span>';
      }).join("") + '</div>';
      if (state.mode === "learn") {
        pbody.querySelectorAll(".jc-oa-mv-chip").forEach(function (ch) {
          ch.onclick = function () {
            stopAutoPlay();
            advanceStepAnimated(parseInt(ch.getAttribute("data-ply"), 10), null);
          };
        });
      }
    } else {
      pbody.innerHTML = (state.bookMoves && state.bookMoves.length)
        ? state.bookMoves.slice(0, 6).map(function (m) {
            return '<div class="jc-oa-book-row"><strong>' + escapeHtml(m.san) + '</strong><span style="color:#a9d18e;">' + m.pct + '%</span></div>';
          }).join("")
        : '<div style="font-size:12px;color:#9e9a92;">Out of master book at this position.</div>';
    }
  }

  function renderChromeVisibility() {
    var showCatalogChrome = (state.view === "catalog");
    ["jc-oa-tiers", "jc-oa-toolbar", "jc-oa-side-tabs", "jc-oa-drawer"].forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      if (id === "jc-oa-drawer") {
        el.classList.toggle("open", showCatalogChrome && state.filterDrawerOpen);
      } else {
        el.style.display = showCatalogChrome ? "" : "none";
      }
    });
  }

  function renderTiers() {
    var box = document.getElementById("jc-oa-tiers");
    if (!box) return;
    box.innerHTML = TIER_META.map(function (t) {
      return '<button type="button" class="jc-oa-tier-btn ' + (state.activeTier === t.id ? "active" : "") + '" data-tier="' + t.id + '">' +
        escapeHtml(t.short) + '<small>' + escapeHtml(t.elo) + '</small></button>';
    }).join("");
    box.querySelectorAll(".jc-oa-tier-btn").forEach(function (b) {
      b.onclick = function () {
        stopAutoPlay();
        state.activeTier = b.getAttribute("data-tier");
        state.searchQuery = "";
        var sInp = document.getElementById("jc-oa-search");
        if (sInp) sInp.value = "";
        state.view = "catalog";
        renderTiers();
        fetchCatalog();
      };
    });
    var activeObj = TIER_META.find(function (x) { return x.id === state.activeTier; });
    var hint = document.getElementById("jc-oa-goal-hint");
    if (hint && activeObj) hint.textContent = activeObj.short + " (" + activeObj.elo + "): " + activeObj.goal;
  }

  function renderCatalogBody() {
    var body = document.getElementById("jc-oa-body");
    if (!body) return;
    var q = state.searchQuery.trim();
    var isEcoView = (state.activeFilter === "eco" || q.length > 0);

    if (isEcoView) {
      var banner = q
        ? '<div class="jc-oa-search-banner"><span>Showing ' + state.ecoItems.length + ' matches across ALL 3,865 ECO openings</span><button type="button" id="jc-oa-clr-search" style="background:none;border:none;color:#fff;font-weight:800;cursor:pointer;">Clear ✕</button></div>'
        : "";
      if (!state.ecoItems.length) {
        body.innerHTML = banner + '<div style="padding:28px;text-align:center;color:#9e9a92;font-size:13px;">No openings matched "' + escapeHtml(q) + '".</div>';
      } else {
        body.innerHTML = banner + '<div class="jc-oa-list">' + state.ecoItems.map(function (it) {
          return '<div class="jc-oa-card">' +
            '<div class="jc-oa-card-head"><h4>' + escapeHtml(it.main_name) + '</h4><span class="jc-oa-meta">' + escapeHtml(it.eco) + ' · ' + it.plies + 'p</span></div>' +
            '<div class="jc-oa-var">' + escapeHtml(it.variation) + (it.sub_variation ? (' — ' + escapeHtml(it.sub_variation)) : '') + '</div>' +
            '<div class="jc-oa-sum">' + escapeHtml(it.san_moves) + '</div>' +
            '<div class="jc-oa-actions">' +
              '<button type="button" class="jc-oa-btn primary" data-open-eco="' + it.id + '" data-mode="learn">Learn</button>' +
              '<button type="button" class="jc-oa-btn subtle" data-open-eco="' + it.id + '" data-mode="drill">Drill</button>' +
            '</div>' +
          '</div>';
        }).join("") + '</div>';
        body.querySelectorAll("[data-open-eco]").forEach(function (b) {
          b.onclick = function () { openLine(b.getAttribute("data-open-eco"), b.getAttribute("data-mode"), true); };
        });
      }
      var clr = document.getElementById("jc-oa-clr-search");
      if (clr) clr.onclick = function () {
        state.searchQuery = "";
        var sInp = document.getElementById("jc-oa-search");
        if (sInp) sInp.value = "";
        fetchCatalog();
      };
      return;
    }

    if (!state.items.length) {
      body.innerHTML = '<div style="padding:28px;text-align:center;color:#9e9a92;font-size:13px;">No lessons in this filter. Try "All" or "3,865 ECO".</div>';
      return;
    }

    body.innerHTML = '<div class="jc-oa-list">' + state.items.map(function (it) {
      var mPct = Math.round(it.mastery_pct || 0);
      var metaLabel = it.eco + " · " + (it.side === "white" ? "White" : "Black") + (it.kind === "trap" ? " · Trap" : "");
      return '<div class="jc-oa-card">' +
        '<div class="jc-oa-card-head">' +
          '<h4>' + escapeHtml(it.name) + '</h4>' +
          '<span class="jc-oa-meta ' + (it.kind === "trap" ? "trap" : "") + '">' + escapeHtml(metaLabel) + '</span>' +
        '</div>' +
        '<div class="jc-oa-var">' + escapeHtml(it.variation) + (it.sub_variation ? (' — ' + escapeHtml(it.sub_variation)) : '') + '</div>' +
        '<div class="jc-oa-sum">' + escapeHtml(it.summary) + '</div>' +
        '<div class="jc-oa-prog-row">' +
          '<div class="jc-oa-bar-wrap"><div class="jc-oa-bar-fill" style="width:' + mPct + '%;"></div></div>' +
          '<span class="jc-oa-prog-txt">' + mPct + '%</span>' +
        '</div>' +
        '<div class="jc-oa-actions">' +
          '<button type="button" class="jc-oa-btn primary" data-open-id="' + escapeHtml(it.id) + '" data-mode="learn">Learn</button>' +
          '<button type="button" class="jc-oa-btn subtle" data-open-id="' + escapeHtml(it.id) + '" data-mode="drill">Drill</button>' +
        '</div>' +
      '</div>';
    }).join("") + '</div>';

    body.querySelectorAll("[data-open-id]").forEach(function (b) {
      b.onclick = function () { openLine(b.getAttribute("data-open-id"), b.getAttribute("data-mode"), false); };
    });
  }

  function ensureModalMounted() {
    if (document.getElementById("jc-oa-overlay")) return;
    var ov = document.createElement("div");
    ov.id = "jc-oa-overlay";
    ov.innerHTML =
      '<div class="jc-oa-shell">' +
        '<div class="jc-oa-header">' +
          '<div class="jc-oa-title-wrap">' +
            '<span class="jc-oa-title">Opening Academy</span>' +
            '<span class="jc-oa-count-pill" id="jc-oa-count-pill">Offline</span>' +
          '</div>' +
          '<button type="button" class="jc-oa-close" id="jc-oa-close" aria-label="Close">✕</button>' +
        '</div>' +
        '<div class="jc-oa-tiers" id="jc-oa-tiers"></div>' +
        '<div class="jc-oa-toolbar" id="jc-oa-toolbar">' +
          '<input type="text" class="jc-oa-search" id="jc-oa-search" placeholder="Search ANY of 3,865 openings (e.g. Semi-Slav, B90)..."/>' +
          '<button type="button" class="jc-oa-filter-toggle" id="jc-oa-filter-btn">⚙ Groups</button>' +
        '</div>' +
        '<div class="jc-oa-side-tabs" id="jc-oa-side-tabs">' +
          '<button type="button" class="jc-oa-chip active" data-flt="all">All Popular</button>' +
          '<button type="button" class="jc-oa-chip" data-flt="white">White</button>' +
          '<button type="button" class="jc-oa-chip" data-flt="black">Black</button>' +
          '<button type="button" class="jc-oa-chip" data-flt="trap">Traps</button>' +
          '<button type="button" class="jc-oa-chip" data-flt="eco">All 3,865 ECO</button>' +
        '</div>' +
        '<div class="jc-oa-drawer" id="jc-oa-drawer">' +
          '<select class="jc-oa-select" id="jc-oa-group-sel">' +
            '<option value="">All Opening Groups</option>' +
            '<option value="Open Games (1.e4 e5)">Open Games (1.e4 e5)</option>' +
            '<option value="Semi-Open (1.e4 vs c5/c6/e6)">Semi-Open (1.e4 vs c5/c6/e6)</option>' +
            '<option value="Closed Games (1.d4 d5)">Closed Games (1.d4 d5)</option>' +
            '<option value="Indian Defenses (1.d4 Nf6)">Indian Defenses (1.d4 Nf6)</option>' +
            '<option value="Flank Openings (1.c4 / 1.Nf3)">Flank Openings (1.c4 / 1.Nf3)</option>' +
          '</select>' +
          '<div class="jc-oa-goal-hint" id="jc-oa-goal-hint"></div>' +
        '</div>' +
        '<div id="jc-oa-body"></div>' +
      '</div>';
    document.body.appendChild(ov);

    document.getElementById("jc-oa-close").onclick = function () {
      stopAutoPlay();
      ov.classList.remove("is-open");
    };
    document.getElementById("jc-oa-filter-btn").onclick = function () {
      state.filterDrawerOpen = !state.filterDrawerOpen;
      renderChromeVisibility();
    };
    ov.querySelectorAll(".jc-oa-chip").forEach(function (c) {
      c.onclick = function () {
        ov.querySelectorAll(".jc-oa-chip").forEach(function (x) { x.classList.remove("active"); });
        c.classList.add("active");
        state.activeFilter = c.getAttribute("data-flt");
        fetchCatalog();
      };
    });
    document.getElementById("jc-oa-group-sel").onchange = function (e) {
      state.activeGroup = e.target.value;
      var fb = document.getElementById("jc-oa-filter-btn");
      if (fb) fb.classList.toggle("has-active", !!state.activeGroup);
      fetchCatalog();
    };
    var st = null;
    document.getElementById("jc-oa-search").oninput = function (e) {
      state.searchQuery = e.target.value || "";
      clearTimeout(st);
      st = setTimeout(fetchCatalog, 180);
    };
  }

  window.openJohnnyOpeningAcademy = function (opts) {
    ensureModalMounted();
    var ov = document.getElementById("jc-oa-overlay");
    ov.classList.add("is-open");
    fetchStats();
    if (opts && opts.lineId) {
      openLine(opts.lineId, opts.mode || "learn", !!opts.isEco);
    } else if (opts && opts.search) {
      state.view = "catalog";
      state.searchQuery = opts.search;
      renderTiers();
      renderChromeVisibility();
      var sInp = document.getElementById("jc-oa-search");
      if (sInp) sInp.value = opts.search;
      fetchCatalog();
    } else {
      state.view = "catalog";
      renderTiers();
      renderChromeVisibility();
      fetchCatalog();
    }
  };

  // --- STEP 3: Live Opening Detection + Game Report 1-Click "Practice Opening" ---
  var _lastSeenLiveEco = null;
  function detectLiveOpeningFromHeader() {
    var nodes = document.querySelectorAll("div, span");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!el.offsetParent || el.children.length > 2) continue;
      var tx = (el.textContent || "").trim();
      var m = tx.match(/^([A-E]\d{2}):\s*(.{3,80})$/);
      if (m) {
        _lastSeenLiveEco = { eco: m[1], name: m[2].trim() };
        return _lastSeenLiveEco;
      }
    }
    return _lastSeenLiveEco;
  }

  function injectGameReportOpeningSync() {
    if (document.getElementById("jc-oa-report-sync")) return;
    var tables = document.querySelectorAll("table");
    var reportBox = null;
    for (var i = 0; i < tables.length; i++) {
      if (!tables[i].offsetParent) continue;
      var t = tables[i].textContent || "";
      if (t.indexOf("Average CPL") !== -1 && t.indexOf("Est. Rating") !== -1) {
        reportBox = tables[i].parentElement;
        break;
      }
    }
    if (!reportBox) return;

    var op = detectLiveOpeningFromHeader() || window.__jcActiveAcademyOpening;
    if (!op || !op.name) return;

    var bar = document.createElement("div");
    bar.id = "jc-oa-report-sync";
    bar.innerHTML =
      '<div style="font-size:12px;color:#e8e6e3;">' +
        '<strong style="color:#a9d18e;">Opening Sync:</strong> ' + escapeHtml((op.eco ? (op.eco + ": ") : "") + op.name) +
      '</div>' +
      '<button type="button" class="jc-oa-btn primary" id="jc-oa-fix-op-btn" style="flex:0 0 auto;padding:6px 12px;">📖 Practice This Opening</button>';
    reportBox.appendChild(bar);

    document.getElementById("jc-oa-fix-op-btn").onclick = function () {
      var query = op.name.split(":")[0].trim();
      window.openJohnnyOpeningAcademy({ search: query });
    };

    // Sync opening stats to SQLite in background
    fetch("/api/openings/sync_game", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ eco: op.eco || "GEN", opening_name: op.name })
    }).catch(function () {});
  }

  function closeSidebarIfOpen() {
    var nodes = document.querySelectorAll("button, span, div");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!el.offsetParent || el.children.length > 0) continue;
      var t = (el.textContent || "").trim();
      if (t === "✕" || t === "×" || t === "X") {
        var r = el.getBoundingClientRect();
        if (r.top < 140 && r.left > 120 && r.left < 380) { el.click(); return; }
      }
    }
  }

  function mountSidebarOnly() {
    var oldTop = document.getElementById("jc-oa-open-btn");
    if (oldTop) oldTop.remove();
    if (document.getElementById("jc-oa-sidebar-btn")) return;

    var nodes = document.querySelectorAll("button, a, div");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      var tx = (el.textContent || "").replace(/\s+/g, " ").trim();
      if (/Tactics\s*&\s*Puzzles/i.test(tx) && tx.length < 48 && el.children.length <= 5) {
        var row = el.closest("button") || el;
        if (!row.parentNode || row.querySelectorAll("button").length > 1) continue;
        var sb = document.createElement("button");
        sb.id = "jc-oa-sidebar-btn";
        sb.type = "button";
        sb.innerHTML =
          '<span style="display:flex;align-items:center;gap:8px;"><span>📖</span><span>Opening Academy</span></span>' +
          '<span style="color:#8bc34a;font-weight:800;">→</span>';
        sb.onclick = function () {
          closeSidebarIfOpen();
          window.openJohnnyOpeningAcademy();
        };
        row.parentNode.insertBefore(sb, row.nextSibling);
        break;
      }
    }
  }

  setInterval(function () {
    mountSidebarOnly();
    detectLiveOpeningFromHeader();
    injectGameReportOpeningSync();
  }, 450);
  window.addEventListener("load", mountSidebarOnly);
})();


// --- V6: Live Sync Main Board Theme, Piece Style & Animation Speed (Slowmo) into Academy ---
(function () {
  if (window.__jcOaThemeSyncV6) return;
  window.__jcOaThemeSyncV6 = true;

  function getAnimationDurationMs() {
    var dur = 260; // Smooth unhurried default
    try {
      var sels = document.querySelectorAll("select");
      for (var i = 0; i < sels.length; i++) {
        var val = (sels[i].options[sels[i].selectedIndex] && sels[i].options[sels[i].selectedIndex].textContent) || "";
        if (/Slowmo/i.test(val)) dur = Math.max(dur, 320);
        if (/Slow\s*\(0\.5x\)/i.test(val)) dur = 420;
        else if (/Fast\s*\(2/i.test(val)) dur = 140;
        else if (/Instant/i.test(val)) dur = 40;
      }
    } catch (e) {}
    return dur;
  }

  function syncAcademyThemeFromMainBoard() {
    var styleTag = document.getElementById("jc-oa-live-theme-css");
    if (!styleTag) {
      styleTag = document.createElement("style");
      styleTag.id = "jc-oa-live-theme-css";
      document.head.appendChild(styleTag);
    }

    var durMs = getAnimationDurationMs();
    var cssRules =
      ".jc-oa-fly-piece { transition: transform " + durMs + "ms cubic-bezier(0.22, 1, 0.36, 1) !important; }\n" +
      ".jc-oa-trail-line { animation-duration: " + Math.round(durMs * 1.75) + "ms !important; }\n";

    // Check if user selected an official Chess.com PNG Board Texture
    var bPref = localStorage.getItem("jc_last_board_style") || "";
    if (bPref.indexOf("chesscom_") === 0) {
      var texUrl = "/static/boards/" + bPref + ".png";
      cssRules +=
        '#jc-oa-grid { background-image: url("' + texUrl + '") !important; background-size: 100% 100% !important; }\n' +
        '#jc-oa-grid .jc-oa-sq.light, #jc-oa-grid .jc-oa-sq.dark { background-color: transparent !important; }\n';
    } else {
      // Otherwise sample the EXACT computed light/dark square colors from the Main Board!
      var wSq = document.querySelector("#myBoard .white-1e1d7, .board-b72b1 .white-1e1d7, .sq-light, .square-light");
      var bSq = document.querySelector("#myBoard .black-3c85d, .board-b72b1 .black-3c85d, .sq-dark, .square-dark");
      if (wSq && bSq) {
        var wc = window.getComputedStyle(wSq).backgroundColor;
        var bc = window.getComputedStyle(bSq).backgroundColor;
        if (wc && bc && wc !== "rgba(0, 0, 0, 0)" && bc !== "rgba(0, 0, 0, 0)") {
          cssRules +=
            "#jc-oa-grid .jc-oa-sq.light { background-color: " + wc + " !important; color: " + bc + " !important; }\n" +
            "#jc-oa-grid .jc-oa-sq.dark  { background-color: " + bc + " !important; color: " + wc + " !important; }\n";
        }
      }
    }

    if (styleTag.textContent !== cssRules) {
      styleTag.textContent = cssRules;
    }
  }

  setInterval(syncAcademyThemeFromMainBoard, 700);
})();
