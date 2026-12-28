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
    ecoItems: [], dueItems: [],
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
        if (typeof window.playSnd === "function") { window.playSnd("illegal"); return; }
        playWoodClick(0, 130, 0.25, 0.09);
        return;
      }
      var s = String(san || "");
      var sType = "move";
      if (s.indexOf("#") !== -1) sType = "gameover";
      else if (s.indexOf("+") !== -1) sType = "check";
      else if (/^O-O(-O)?/.test(s)) sType = "castle";
      else if (s.indexOf("=") !== -1) sType = "promote";
      else if (s.indexOf("x") !== -1) sType = "capture";
      if (typeof window.playSnd === "function") {
        window.playSnd(sType);
        return;
      }
      playWoodClick(0.00, sType === "capture" ? 130 : 185, 0.42, 0.06);
    } catch (e) {}
  }

  function showOaToast(msg) {
    window.__jcShowOaToast = showOaToast;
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
          var dc = document.getElementById("jc-oa-due-chip");
          if (dc) { dc.textContent = "📅 Due (" + (d.due_reviews || 0) + ")"; dc.classList.toggle("due-has", (d.due_reviews || 0) > 0); }
        }
      }).catch(function () {});
  }

  function fetchCatalog() {
    var q = state.searchQuery.trim();
    if (state.activeFilter === "due" && !q) {
      fetch("/api/openings/review/due").then(function (r) { return r.json(); }).then(function (d) {
        state.dueItems = (d && d.items) ? d.items : [];
        var dc = document.getElementById("jc-oa-due-chip");
        if (dc) { dc.textContent = "📅 Due (" + state.dueItems.length + ")"; dc.classList.toggle("due-has", state.dueItems.length > 0); }
        renderCatalogBody();
      }).catch(function () {});
      return;
    }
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

  // --- STEP 3 (V7): Real New Game Setup + Book-Guided Bot Sparring (ZERO Glitch!) ---
  function renderSparBanner(lineObj) {
    var old = document.getElementById("jc-oa-spar-banner");
    if (old) old.remove();
    if (!lineObj) return;

    var bar = document.createElement("div");
    bar.id = "jc-oa-spar-banner";
    bar.style.cssText =
      "position:fixed;bottom:10px;left:50%;transform:translateX(-50%);z-index:99980;" +
      "background:#1f2a1b;color:#d6f5bc;border:1px solid #769656;border-radius:10px;" +
      "padding:7px 12px;font-size:12px;font-weight:700;display:flex;align-items:center;gap:10px;" +
      "box-shadow:0 6px 22px rgba(0,0,0,0.65);max-width:94vw;";
    var firstMoves = (lineObj.steps || []).slice(0, 6).map(function (s) { return s.san; }).join(" ");
    bar.innerHTML =
      '<span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' +
        '📖 <strong>' + escapeHtml(lineObj.name) + '</strong> (' + escapeHtml(lineObj.side.toUpperCase()) + ') · ' + escapeHtml(firstMoves) +
      '</span>' +
      '<button type="button" id="jc-oa-spar-stop" style="background:#3a3733;color:#fff;border:none;border-radius:5px;padding:3px 7px;font-size:11px;font-weight:800;cursor:pointer;flex:0 0 auto;">✕ Exit</button>';
    document.body.appendChild(bar);

    document.getElementById("jc-oa-spar-stop").onclick = function () {
      fetch("/api/openings/spar/clear", { method: "POST" }).catch(function () {});
      window.__jcActiveAcademyOpening = null;
      if (window.__jcStrictSpar) window.__jcStrictSpar.active = false;
      bar.remove();
      showOaToast("Opening Sparring ended — Free Play active.");
    };
  }

  function openRealNewGameSetupForSide(wantSide) {
    if (typeof window.openSetupModal === "function") {
      window.openSetupModal();
    }
    setTimeout(function () {
      var mSel = document.getElementById("setup-mode");
      if (mSel && mSel.value !== "pvb" && mSel.value !== "pvb_unrated") {
        mSel.value = "pvb";
        if (typeof window.toggleSetupMode === "function") window.toggleSetupMode();
      }
      var rad = document.querySelector('input[name="play_color"][value="' + (wantSide === "black" ? "b" : "w") + '"]');
      if (rad) { rad.checked = true; rad.dispatchEvent(new Event("change", { bubbles: true })); }
    }, 120);
  }

  function startLiveSparWithLine(lineObj) {
    if (!lineObj || !lineObj.steps || !lineObj.steps.length) return;
    stopAutoPlay();
    var ov = document.getElementById("jc-oa-overlay");
    if (ov) ov.classList.remove("is-open");

    var userSide = (lineObj.side === "black") ? "black" : "white";

    fetch("/api/openings/spar/set", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: lineObj.name,
        eco: lineObj.eco,
        side: userSide,
        steps: lineObj.steps
      })
    }).catch(function () {});

    window.__jcStrictSpar = {
      active: true,
      name: lineObj.name,
      eco: lineObj.eco,
      side: userSide,
      steps: lineObj.steps
    };
    window.__jcActiveAcademyOpening = {
      eco: lineObj.eco,
      name: lineObj.name + (lineObj.variation ? (": " + lineObj.variation) : ""),
      plies: lineObj.steps.length
    };

    openRealNewGameSetupForSide(userSide);
    renderSparBanner(lineObj);
    showOaToast("⚔️ Pick any Bot & tap Play! Bot will follow " + lineObj.name + " book moves.");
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
      playOaChessSound(animateStep.san, false, animateStep.fen_after, animateStep.fen_before);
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
      flyer.style.transform = "translate3d(" + (fPos.col * 100) + "%, " + (fPos.row * 100) + "%, 0)";
      boardBox.appendChild(flyer);
      requestAnimationFrame(function () { requestAnimationFrame(function () { flyer.style.transform = "translate3d(" + (tPos.col * 100) + "%, " + (tPos.row * 100) + "%, 0)"; }); });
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
          playOaChessSound(prevMv ? prevMv.san : "e4", false, prevMv ? prevMv.fen_after : "", prevMv ? prevMv.fen_before : "");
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

  function fmtGames(n) {
    n = Number(n || 0);
    if (n >= 1000000) return (n / 1000000).toFixed(1) + "M games";
    if (n >= 1000) return (n / 1000).toFixed(1) + "K games";
    return n + " games";
  }

  function buildWdlHtml(it) {
    var w = Number(it.w_pct || 46.5), d = Number(it.d_pct || 21.0), b = Number(it.b_pct || 32.5);
    return '<div class="jc-oa-wdl-wrap">' +
      '<div class="jc-oa-wdl-top">' +
        '<span>♔ ' + w.toFixed(0) + '% · ½ ' + d.toFixed(0) + '% · ♚ ' + b.toFixed(0) + '%</span>' +
        '<span style="color:#a9d18e;font-weight:700;">👥 ' + fmtGames(it.games_played) + '</span>' +
      '</div>' +
      '<div class="jc-oa-wdl-bar">' +
        '<div class="jc-oa-wdl-w" style="width:' + w + '%;"></div>' +
        '<div class="jc-oa-wdl-d" style="width:' + d + '%;"></div>' +
        '<div class="jc-oa-wdl-b" style="width:' + b + '%;"></div>' +
      '</div>' +
      (it.history_note ? ('<div class="jc-oa-hist">🏛️ ' + escapeHtml(it.history_note) + '</div>') : '') +
    '</div>';
  }

  function bindVariationsButtons(body) {
    body.querySelectorAll("[data-var-family]").forEach(function (btn) {
      btn.onclick = function () {
        var fam = btn.getAttribute("data-var-family");
        var card = btn.closest(".jc-oa-card");
        if (!card) return;

        var existingHere = card.querySelector(".jc-oa-var-box");
        if (existingHere) {
          if (existingHere._jcCleanup) existingHere._jcCleanup();
          existingHere.remove();
          return;
        }

        // Keep only 1 variation drawer open at a time so RAM stays tiny on Win7 32-bit
        document.querySelectorAll("#jc-oa-overlay .jc-oa-var-box").forEach(function (other) {
          if (other._jcCleanup) other._jcCleanup();
          other.remove();
        });

        var box = document.createElement("div");
        box.className = "jc-oa-var-box";
        box.innerHTML = '<div style="font-size:11px;color:#a9d18e;">Loading all variations...</div>';
        card.appendChild(box);

        fetch("/api/openings/variations?name=" + encodeURIComponent(fam) + "&limit=300")
          .then(function (r) { return r.json(); })
          .then(function (d) {
            if (!box.parentNode) return;
            var allList = (d && d.variations) ? d.variations : [];
            if (!allList.length) {
              box.innerHTML = '<div style="font-size:11px;color:#9e9a92;">No extra variations found.</div>';
              return;
            }

            box.innerHTML =
              '<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">' +
                '<span class="jc-oa-var-cnt" style="font-size:11px;font-weight:800;color:#a9d18e;">All ' + allList.length + ' Variations</span>' +
                '<input type="text" class="jc-oa-var-flt" placeholder="Filter variation..." style="background:#141311;color:#fff;border:1px solid #3c3934;border-radius:5px;padding:3px 7px;font-size:11px;width:145px;"/>' +
              '</div>' +
              '<div class="jc-oa-var-scroll"></div>';

            var listEl = box.querySelector(".jc-oa-var-scroll");
            var cntEl = box.querySelector(".jc-oa-var-cnt");
            var fltInp = box.querySelector(".jc-oa-var-flt");

            function renderAllVars(qStr) {
              var ql = (qStr || "").toLowerCase().trim();
              var items = ql ? allList.filter(function (v) {
                return (v.eco + " " + v.variation + " " + (v.sub_variation || "") + " " + v.san_moves).toLowerCase().indexOf(ql) !== -1;
              }) : allList;

              cntEl.textContent = ql ? (items.length + " / " + allList.length + " Vars") : ("All " + allList.length + " Variations");
              var html = "";
              for (var i = 0; i < items.length; i++) {
                var v = items[i];
                html +=
                  '<div class="jc-oa-var-item">' +
                    '<div style="min-width:0;flex:1;">' +
                      '<div class="jc-oa-var-title">' + escapeHtml(v.eco + " · " + v.variation + (v.sub_variation ? (" — " + v.sub_variation) : "")) + '</div>' +
                      '<div class="jc-oa-var-sub">' + escapeHtml(v.san_moves) + ' · W ' + Math.round(v.w_pct || 46) + '% / D ' + Math.round(v.d_pct || 21) + '% / B ' + Math.round(v.b_pct || 33) + '%</div>' +
                    '</div>' +
                    '<div style="display:flex;gap:4px;flex:0 0 auto;">' +
                      '<button type="button" class="jc-oa-btn primary" data-v-eco="' + v.id + '" data-v-mode="learn" style="padding:4px 8px;font-size:11px;">Learn</button>' +
                      '<button type="button" class="jc-oa-btn subtle" data-v-eco="' + v.id + '" data-v-mode="drill" style="padding:4px 8px;font-size:11px;">Drill</button>' +
                    '</div>' +
                  '</div>';
              }
              listEl.innerHTML = html;
            }

            listEl.onclick = function (ev) {
              var b = ev.target && ev.target.closest("[data-v-eco]");
              if (!b) return;
              openLine(b.getAttribute("data-v-eco"), b.getAttribute("data-v-mode"), true);
            };

            fltInp.oninput = function (e) {
              renderAllVars(e.target.value);
              listEl.scrollTop = 0;
            };

            box._jcCleanup = function () {
              allList = null;
              if (listEl) listEl.innerHTML = "";
            };

            renderAllVars("");
          }).catch(function () {
            if (box.parentNode) box.innerHTML = '<div style="font-size:11px;color:#ff8a84;">Failed to load variations.</div>';
          });
      };
    });
  }

  function renderCatalogBody() {
    var body = document.getElementById("jc-oa-body");
    if (!body) return;
    var q = state.searchQuery.trim();

    // 1. Daily Spaced-Repetition Due-Review Queue
    if (state.activeFilter === "due" && !q) {
      if (!state.dueItems.length) {
        body.innerHTML = '<div style="padding:32px 18px;text-align:center;color:#a9d18e;font-size:13px;">✅ All caught up! No due reviews right now.<div style="color:#9e9a92;font-size:11.5px;margin-top:6px;">Practice Drills or take an Opening Test — any mistake automatically queues here for Spaced Repetition.</div></div>';
        return;
      }
      body.innerHTML =
        '<div class="jc-oa-search-banner"><span>📅 ' + state.dueItems.length + ' line(s) due for Spaced-Repetition Review</span><button type="button" class="jc-oa-btn primary" id="jc-oa-due-go" style="flex:0 0 auto;padding:4px 10px;font-size:11px;">▶ Drill Next</button></div>' +
        '<div class="jc-oa-list">' + state.dueItems.map(function (it) {
          return '<div class="jc-oa-card">' +
            '<div class="jc-oa-card-head"><h4>' + escapeHtml(it.name) + '</h4><span class="jc-oa-meta trap">' + escapeHtml(it.eco) + ' · Mistakes: ' + (it.wrong_count || 0) + '</span></div>' +
            '<div class="jc-oa-var">' + escapeHtml(it.variation) + '</div>' +
            buildWdlHtml(it) +
            '<div class="jc-oa-prog-row"><div class="jc-oa-bar-wrap"><div class="jc-oa-bar-fill" style="width:' + Math.round(it.mastery_pct || 0) + '%;"></div></div><span class="jc-oa-prog-txt">' + Math.round(it.mastery_pct || 0) + '%</span></div>' +
            '<div class="jc-oa-actions">' +
              '<button type="button" class="jc-oa-btn primary" data-due-id="' + escapeHtml(it.id) + '" data-due-eco="' + (it.is_eco ? "1" : "0") + '" data-due-mode="drill">⚡ Drill Now</button>' +
              '<button type="button" class="jc-oa-btn subtle" data-due-id="' + escapeHtml(it.id) + '" data-due-eco="' + (it.is_eco ? "1" : "0") + '" data-due-mode="learn">Learn</button>' +
            '</div>' +
          '</div>';
        }).join("") + '</div>';
      var go = document.getElementById("jc-oa-due-go");
      if (go) go.onclick = function () { openLine(state.dueItems[0].id, "drill", !!state.dueItems[0].is_eco); };
      body.querySelectorAll("[data-due-id]").forEach(function (b) {
        b.onclick = function () { openLine(b.getAttribute("data-due-id"), b.getAttribute("data-due-mode"), b.getAttribute("data-due-eco") === "1"); };
      });
      return;
    }

    // 2. Global 3,865 ECO Search View
    var isEcoView = (state.activeFilter === "eco" || q.length > 0);
    if (isEcoView) {
      var banner = q
        ? '<div class="jc-oa-search-banner"><span>Showing ' + state.ecoItems.length + ' matches across ALL 3,865 ECO openings</span><button type="button" id="jc-oa-clr-search" style="background:none;border:none;color:#fff;font-weight:800;cursor:pointer;">Clear ✕</button></div>'
        : "";
      if (!state.ecoItems.length) {
        body.innerHTML = banner + '<div style="padding:28px;text-align:center;color:#9e9a92;font-size:13px;">No openings matched "' + escapeHtml(q) + '".</div>';
      } else {
        body.innerHTML = banner + '<div class="jc-oa-list">' + state.ecoItems.map(function (it) {
          var vBtn = (it.variation_count > 1) ? ('<button type="button" class="jc-oa-btn subtle" data-var-family="' + escapeHtml(it.main_name) + '">🌿 Vars (' + it.variation_count + ')</button>') : '';
          return '<div class="jc-oa-card">' +
            '<div class="jc-oa-card-head"><h4>' + escapeHtml(it.main_name) + '</h4><span class="jc-oa-meta">' + escapeHtml(it.eco) + ' · ' + it.plies + 'p</span></div>' +
            '<div class="jc-oa-var">' + escapeHtml(it.variation) + (it.sub_variation ? (' — ' + escapeHtml(it.sub_variation)) : '') + '</div>' +
            '<div class="jc-oa-sum">' + escapeHtml(it.san_moves) + '</div>' +
            buildWdlHtml(it) +
            '<div class="jc-oa-actions">' +
              '<button type="button" class="jc-oa-btn primary" data-open-eco="' + it.id + '" data-mode="learn">Learn</button>' +
              '<button type="button" class="jc-oa-btn subtle" data-open-eco="' + it.id + '" data-mode="drill">Drill</button>' +
              vBtn +
            '</div>' +
          '</div>';
        }).join("") + '</div>';
        body.querySelectorAll("[data-open-eco]").forEach(function (b) {
          b.onclick = function () { openLine(b.getAttribute("data-open-eco"), b.getAttribute("data-mode"), true); };
        });
        bindVariationsButtons(body);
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

    // 3. Curated Tier View (with W/D/L % Bar + History + Variations Group button)
    if (!state.items.length) {
      body.innerHTML = '<div style="padding:28px;text-align:center;color:#9e9a92;font-size:13px;">No lessons in this filter. Try "All" or "All 3,865 ECO".</div>';
      return;
    }

    body.innerHTML = '<div class="jc-oa-list">' + state.items.map(function (it) {
      var mPct = Math.round(it.mastery_pct || 0);
      var metaLabel = it.eco + " · " + (it.side === "white" ? "White" : "Black") + (it.kind === "trap" ? " · Trap" : "");
      var vBtn = (it.variation_count > 1) ? ('<button type="button" class="jc-oa-btn subtle" data-var-family="' + escapeHtml(it.name) + '">🌿 Variations (' + it.variation_count + ')</button>') : '';
      return '<div class="jc-oa-card">' +
        '<div class="jc-oa-card-head">' +
          '<h4>' + escapeHtml(it.name) + '</h4>' +
          '<span class="jc-oa-meta ' + (it.kind === "trap" ? "trap" : "") + '">' + escapeHtml(metaLabel) + '</span>' +
        '</div>' +
        '<div class="jc-oa-var">' + escapeHtml(it.variation) + (it.sub_variation ? (' — ' + escapeHtml(it.sub_variation)) : '') + '</div>' +
        '<div class="jc-oa-sum">' + escapeHtml(it.summary) + '</div>' +
        buildWdlHtml(it) +
        '<div class="jc-oa-prog-row">' +
          '<div class="jc-oa-bar-wrap"><div class="jc-oa-bar-fill" style="width:' + mPct + '%;"></div></div>' +
          '<span class="jc-oa-prog-txt">' + mPct + '%</span>' +
        '</div>' +
        '<div class="jc-oa-actions">' +
          '<button type="button" class="jc-oa-btn primary" data-open-id="' + escapeHtml(it.id) + '" data-mode="learn">Learn</button>' +
          '<button type="button" class="jc-oa-btn subtle" data-open-id="' + escapeHtml(it.id) + '" data-mode="drill">Drill</button>' +
          vBtn +
        '</div>' +
      '</div>';
    }).join("") + '</div>';

    body.querySelectorAll("[data-open-id]").forEach(function (b) {
      b.onclick = function () { openLine(b.getAttribute("data-open-id"), b.getAttribute("data-mode"), false); };
    });
    bindVariationsButtons(body);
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
          '<button type="button" class="jc-oa-chip" data-flt="due" id="jc-oa-due-chip">📅 Due (0)</button><button type="button" class="jc-oa-chip" data-flt="eco">All 3,865 ECO</button>' +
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
  function _isStartingPosName(nm) {
    return !nm || /^starting\s+position$/i.test(String(nm).trim());
  }
  function _parseEcoOpeningText(txt) {
    if (!txt) return null;
    var clean = String(txt).replace(/\s+/g, " ").trim();
    var m = clean.match(/([A-E]\d{2})\s*[:\-]\s*([^·|\n]{3,80})/);
    if (!m) return null;
    var name = m[2].replace(/\s*(Book|Theory|Out of Book|Deviation).*$/i, "").trim();
    if (!name || _isStartingPosName(name)) return null;
    return { eco: m[1].toUpperCase(), name: name };
  }
  function detectLiveOpeningFromHeader() {
    if (typeof window.gameHistory !== "undefined" && Array.isArray(window.gameHistory) && window.gameHistory.length <= 1) {
      _lastSeenLiveEco = null;
    }
    var ob = document.getElementById("opening-bar");
    if (ob) {
      var parsedBar = _parseEcoOpeningText(ob.textContent || "");
      if (parsedBar) {
        _lastSeenLiveEco = parsedBar;
        return _lastSeenLiveEco;
      }
    }
    if (typeof window.gameHistory !== "undefined" && Array.isArray(window.gameHistory)) {
      for (var h = window.gameHistory.length - 1; h >= 0; h--) {
        var rec = window.gameHistory[h];
        if (!rec) continue;
        var rawOp = rec.opening || rec.openingName || rec.opening_name || "";
        if (typeof rawOp === "object" && rawOp) {
          var oName = rawOp.name || rawOp.opening || "";
          if (oName && !_isStartingPosName(oName)) {
            _lastSeenLiveEco = { eco: rawOp.eco || "", name: String(oName).trim() };
            return _lastSeenLiveEco;
          }
        } else if (typeof rawOp === "string" && rawOp.trim()) {
          var parsedRec = _parseEcoOpeningText(rawOp);
          if (parsedRec) {
            _lastSeenLiveEco = parsedRec;
            return _lastSeenLiveEco;
          }
          if (!_isStartingPosName(rawOp)) {
            _lastSeenLiveEco = { eco: rec.eco || "", name: rawOp.trim() };
            return _lastSeenLiveEco;
          }
        }
      }
    }
    var nodes = document.querySelectorAll("div, span");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!el.offsetParent || el.children.length > 2) continue;
      var parsedNode = _parseEcoOpeningText(el.textContent || "");
      if (parsedNode) {
        _lastSeenLiveEco = parsedNode;
        return _lastSeenLiveEco;
      }
    }
    return (_lastSeenLiveEco && !_isStartingPosName(_lastSeenLiveEco.name)) ? _lastSeenLiveEco : null;
  }

  function injectGameReportOpeningSync() {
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
    
    /* JC_V50_OA_PGN_SYNC */
    try {
      if (window.__jcPgnWorkspaceActive && Array.isArray(window.gameHistory) && window.gameHistory.length > 1) {
        var _pgnOp = null;
        for (var _oi = window.gameHistory.length - 1; _oi >= 1; _oi--) {
          var _or = window.gameHistory[_oi];
          if (_or && _or.opening_book && String(_or.opening_book).trim()) {
            var _rawOb = String(_or.opening_book).trim();
            var _mEco = _rawOb.match(/^([A-E]\d{2})\s*[:\-]\s*(.+)$/i);
            _pgnOp = _mEco ? { eco: _mEco[1].toUpperCase(), name: _mEco[2].trim() } : { eco: "", name: _rawOb };
            break;
          }
        }
        if (!_pgnOp && typeof window.__jcRawImportedPgn === "string" && window.__jcRawImportedPgn) {
          var _hEco = window.__jcRawImportedPgn.match(/\[ECO\s+"([^"]+)"\]/i);
          var _hOp  = window.__jcRawImportedPgn.match(/\[Opening\s+"([^"]+)"\]/i);
          if (_hOp || _hEco) _pgnOp = { eco: _hEco ? _hEco[1] : "", name: _hOp ? _hOp[1] : "Imported Opening" };
        }
        if (_pgnOp && typeof op !== "undefined") {
          op = Object.assign({}, op || {}, _pgnOp);
        } else if (typeof op !== "undefined" && op && document.getElementById("opening-bar")) {
          /* Never keep Mara's stale background opening when PGN history has different moves */
          var _sanSeq = [];
          for (var _si = 1; _si < Math.min(window.gameHistory.length, 25); _si++) {
            var _sr = window.gameHistory[_si];
            if (_sr && _sr.moveObj && _sr.moveObj.san) _sanSeq.push(_sr.moveObj.san);
          }
          if (_sanSeq.length >= 2 && typeof window.__jcMatchOpeningFromSan === "function") {
            var _matched = window.__jcMatchOpeningFromSan(_sanSeq);
            if (_matched) op = _matched;
          }
        }
        if (op && op.name) {
          var _obar = document.getElementById("opening-bar");
          if (_obar) _obar.textContent = (op.eco ? (op.eco + ": ") : "") + op.name;
        }
      }
    } catch (_oaErr) {}

    var existing = document.getElementById("jc-oa-report-sync");
    if (!op || !op.name || _isStartingPosName(op.name)) {
      if (existing && existing.parentNode) existing.parentNode.removeChild(existing);
      return;
    }

    var sig = (op.eco || "") + "|" + op.name;
    if (existing && existing.getAttribute("data-jc-op-sig") === sig && reportBox.contains(existing)) {
      return;
    }
    if (existing && existing.parentNode) existing.parentNode.removeChild(existing);

    var bar = document.createElement("div");
    bar.id = "jc-oa-report-sync";
    bar.setAttribute("data-jc-op-sig", sig);
    bar.innerHTML =
      '<div style="font-size:12px;color:#e8e6e3;">' +
        '<strong style="color:#a9d18e;">Opening Sync:</strong> ' + escapeHtml((op.eco ? (op.eco + ": ") : "") + op.name) +
      '</div>' +
      '<button type="button" class="jc-oa-btn primary" id="jc-oa-fix-op-btn" style="flex:0 0 auto;padding:6px 12px;">📖 Practice This Opening</button>';
    reportBox.appendChild(bar);

    var btn = document.getElementById("jc-oa-fix-op-btn");
    if (btn) {
      btn.onclick = function () {
        var query = String(op.name || "").split(":")[0].split(",")[0].trim();
        if (!query || _isStartingPosName(query)) query = op.eco || "";
        if (typeof window.closeModal === "function") {
          try { window.closeModal("kundli-modal"); } catch (e) {}
        }
        window.openJohnnyOpeningAcademy({ search: query });
      };
    }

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

// --- V7: Universal Main-Board Theme, Piece Style & Animation Speed Sync ---
(function () {
  if (window.__jcOaThemeSyncV7) return;
  window.__jcOaThemeSyncV7 = true;

  function sampleMainBoardColors() {
    var lightSels = [
      '[data-square="a8"]', '[data-sq="a8"]', '.square-a8',
      '#myBoard .white-1e1d7', '.board-b72b1 .white-1e1d7',
      '.sq-light', '.square-light', '.light-square', '.white-square'
    ];
    var darkSels = [
      '[data-square="b8"]', '[data-sq="b8"]', '.square-b8',
      '#myBoard .black-3c85d', '.board-b72b1 .black-3c85d',
      '.sq-dark', '.square-dark', '.dark-square', '.black-square'
    ];

    function pickOutsideAcademy(sels) {
      for (var i = 0; i < sels.length; i++) {
        var list = document.querySelectorAll(sels[i]);
        for (var j = 0; j < list.length; j++) {
          if (list[j].closest && list[j].closest("#jc-oa-overlay")) continue;
          var bg = window.getComputedStyle(list[j]).backgroundColor;
          if (bg && bg !== "rgba(0, 0, 0, 0)" && bg !== "transparent") return bg;
        }
      }
      return null;
    }

    var wc = pickOutsideAcademy(lightSels);
    var bc = pickOutsideAcademy(darkSels);
    if (wc && bc && wc !== bc) return { light: wc, dark: bc };

    var allDivs = document.querySelectorAll("div");
    for (var d = 0; d < allDivs.length; d++) {
      var box = allDivs[d];
      if (box.closest && box.closest("#jc-oa-overlay")) continue;
      if (box.children.length === 64) {
        var c0 = window.getComputedStyle(box.children[0]).backgroundColor;
        var c1 = window.getComputedStyle(box.children[1]).backgroundColor;
        if (c0 && c1 && c0 !== c1 && c0 !== "rgba(0, 0, 0, 0)") {
          return { light: c0, dark: c1 };
        }
      }
    }
    return null;
  }

  function getAnimationDurationMs() {
    var dur = 260;
    try {
      var sels = document.querySelectorAll("select");
      for (var i = 0; i < sels.length; i++) {
        var opt = sels[i].options[sels[i].selectedIndex];
        var val = (opt && opt.textContent) || "";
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

    var bPref = localStorage.getItem("jc_last_board_style") || "";
    if (bPref.indexOf("chesscom_") === 0) {
      var texUrl = "/static/boards/" + bPref + ".png";
      cssRules +=
        '#jc-oa-grid { background-image: url("' + texUrl + '") !important; background-size: 100% 100% !important; }\n' +
        '#jc-oa-grid .jc-oa-sq.light, #jc-oa-grid .jc-oa-sq.dark { background-color: transparent !important; }\n';
    } else {
      var cols = sampleMainBoardColors();
      if (cols) {
        cssRules +=
          "#jc-oa-grid { background-image: none !important; }\n" +
          "#jc-oa-grid .jc-oa-sq.light { background-color: " + cols.light + " !important; color: " + cols.dark + " !important; }\n" +
          "#jc-oa-grid .jc-oa-sq.dark  { background-color: " + cols.dark + " !important; color: " + cols.light + " !important; }\n";
      }
    }

    if (styleTag.textContent !== cssRules) {
      styleTag.textContent = cssRules;
    }
  }

  setInterval(syncAcademyThemeFromMainBoard, 500);
})();
