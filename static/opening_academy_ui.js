/* Johnny Chess Opening Academy — Clean Classic UI (v3) */
(function () {
  if (window.__jcOpeningAcademyV3) return;
  window.__jcOpeningAcademyV3 = true;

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
    activeFilter: "all",
    activeGroup: "",
    searchQuery: "",
    filterDrawerOpen: false,
    items: [],
    ecoItems: [],
    view: "catalog", // catalog | trainer
    mode: "learn",   // learn | drill
    panelTab: "coach", // coach | moves | book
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
    statusKind: "info"
  };

  function pieceImgUrl(code) { return "/static/pieces/chesscom_neo/" + code + ".png"; }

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

  function sqToSvgCenter(sq, orientation) {
    var f = FILES.indexOf(sq[0]);
    var r = parseInt(sq[1], 10);
    var col = orientation === "white" ? f : (7 - f);
    var row = orientation === "white" ? (8 - r) : (r - 1);
    return { x: col * 100 + 50, y: row * 100 + 50 };
  }

  function buildArrowSvg(fromSq, toSq, orientation, color) {
    if (!fromSq || !toSq) return "";
    var a = sqToSvgCenter(fromSq, orientation);
    var b = sqToSvgCenter(toSq, orientation);
    var dx = b.x - a.x, dy = b.y - a.y;
    var len = Math.sqrt(dx * dx + dy * dy) || 1;
    var x2 = b.x - (dx / len) * 22, y2 = b.y - (dy / len) * 22;
    var col = color || "rgba(129, 182, 76, 0.88)";
    return (
      '<defs><marker id="jcOaHead" markerWidth="4" markerHeight="4" refX="2.2" refY="2" orient="auto">' +
      '<polygon points="0 0, 4 2, 0 4" fill="' + col + '"/></marker></defs>' +
      '<line x1="' + a.x + '" y1="' + a.y + '" x2="' + x2 + '" y2="' + y2 + '" ' +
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
      })
      .catch(function () {});
  }

  function fetchCatalog() {
    if (state.activeFilter === "eco" || state.searchQuery.trim().length > 0) {
      var u = "/api/openings/eco_search?tier=" + encodeURIComponent(state.activeTier) +
              "&group=" + encodeURIComponent(state.activeGroup) +
              "&q=" + encodeURIComponent(state.searchQuery.trim()) + "&limit=40";
      fetch(u).then(function (r) { return r.json(); }).then(function (d) {
        state.ecoItems = (d && d.openings) ? d.openings : [];
        renderBody();
      }).catch(function () {});
      return;
    }

    var kind = (state.activeFilter === "opening" || state.activeFilter === "trap") ? state.activeFilter : "";
    var url = "/api/openings/curriculum?tier=" + encodeURIComponent(state.activeTier) +
              "&kind=" + encodeURIComponent(kind) +
              "&group=" + encodeURIComponent(state.activeGroup);
    fetch(url).then(function (r) { return r.json(); }).then(function (d) {
      if (d && d.ok) {
        var list = d.items || [];
        if (state.activeFilter === "due") {
          list = list.filter(function (x) { return x.due_review || x.mastery_pct < 80; });
        }
        state.items = list;
        renderBody();
      }
    }).catch(function () {});
  }

  function fetchBookForCurrentFen() {
    fetch("/api/openings/book?fen=" + encodeURIComponent(getCurrentFen()))
      .then(function (r) { return r.json(); })
      .then(function (d) {
        state.bookMoves = (d && d.ok && d.moves) ? d.moves : [];
        if (state.view === "trainer" && state.panelTab === "book") renderTrainerView();
      })
      .catch(function () {});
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
      state.statusText = state.mode === "drill"
        ? ("Play " + state.orientation.toUpperCase() + "'s theory move on the board.")
        : "Follow the green arrow and tap Next.";
      state.statusKind = "info";
      renderChromeVisibility();
      renderBody();
      fetchBookForCurrentFen();
      if (state.mode === "drill") maybeAutoPlayOpponentMove();
    }).catch(function () {});
  }

  function maybeAutoPlayOpponentMove() {
    if (state.mode !== "drill" || !state.line || state.drillFinished) return;
    var steps = state.line.steps || [];
    if (state.stepIdx >= steps.length) { finishDrill(); return; }
    if (steps[state.stepIdx].turn !== state.orientation) {
      setTimeout(function () {
        if (state.mode !== "drill" || !state.line) return;
        state.stepIdx++;
        state.selectedSq = null;
        state.drillHintShown = false;
        renderTrainerView();
        fetchBookForCurrentFen();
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
    renderTrainerView();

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
        renderTrainerView();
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
      if (pieceOnSq && pieceOnSq[0] === myPrefix) { state.selectedSq = sq; renderTrainerView(); }
      return;
    }
    if (state.selectedSq === sq) { state.selectedSq = null; renderTrainerView(); return; }
    if (pieceOnSq && pieceOnSq[0] === myPrefix) { state.selectedSq = sq; renderTrainerView(); return; }

    if ((state.selectedSq + sq) === expected.uci.slice(0, 4)) {
      state.stepIdx++;
      state.selectedSq = null;
      state.drillHintShown = false;
      state.statusText = "Correct! " + expected.san + " — " + (expected.note || "");
      state.statusKind = "ok";
      renderTrainerView();
      fetchBookForCurrentFen();
      maybeAutoPlayOpponentMove();
    } else {
      state.drillMistakes++;
      state.selectedSq = null;
      state.statusText = "Not the theory move. Try again or tap Hint.";
      state.statusKind = "err";
      renderTrainerView();
      var wrongEl = document.querySelector('#jc-oa-overlay .jc-oa-sq[data-sq="' + sq + '"]');
      if (wrongEl) {
        wrongEl.classList.add("wrong-flash");
        setTimeout(function () { wrongEl.classList.remove("wrong-flash"); }, 400);
      }
    }
  }

  function renderChromeVisibility() {
    var showCatalogChrome = (state.view === "catalog");
    ["jc-oa-tiers", "jc-oa-toolbar", "jc-oa-drawer"].forEach(function (id) {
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
        escapeHtml(t.short) + '</button>';
    }).join("");
    box.querySelectorAll(".jc-oa-tier-btn").forEach(function (b) {
      b.onclick = function () {
        stopAutoPlay();
        state.activeTier = b.getAttribute("data-tier");
        state.view = "catalog";
        renderTiers();
        fetchCatalog();
      };
    });
    var activeObj = TIER_META.find(function (x) { return x.id === state.activeTier; });
    var hint = document.getElementById("jc-oa-goal-hint");
    if (hint && activeObj) {
      hint.textContent = activeObj.short + " (" + activeObj.elo + "): " + activeObj.goal;
    }
  }

  function updateFilterButtonBadge() {
    var btn = document.getElementById("jc-oa-filter-btn");
    if (!btn) return;
    var active = (state.activeFilter !== "all" || state.activeGroup !== "");
    btn.classList.toggle("has-active", active);
    btn.textContent = active ? "⚙ Filter •" : "⚙ Filter";
  }

  function renderTrainerView() {
    var body = document.getElementById("jc-oa-body");
    if (!body || !state.line) return;
    var steps = state.line.steps || [];
    var boardMap = parseFenBoard(getCurrentFen());
    var lastStep = state.stepIdx > 0 ? steps[state.stepIdx - 1] : null;
    var nextStep = state.stepIdx < steps.length ? steps[state.stepIdx] : null;

    var gridHtml = "";
    for (var row = 0; row < 8; row++) {
      for (var col = 0; col < 8; col++) {
        var fileIdx = state.orientation === "white" ? col : (7 - col);
        var rank = state.orientation === "white" ? (8 - row) : (row + 1);
        var sq = FILES[fileIdx] + rank;
        var cls = "jc-oa-sq " + (((fileIdx + rank) % 2 === 1) ? "light" : "dark");
        if (state.selectedSq === sq) cls += " selected";
        if (lastStep && (lastStep.from === sq || lastStep.to === sq)) cls += " last-move";
        if (state.mode === "drill" && state.drillHintShown && nextStep && (nextStep.from === sq || nextStep.to === sq)) {
          cls += " hint-from";
        }
        var pCode = boardMap[sq];
        var coordR = (col === 0) ? '<span class="jc-oa-coord-r">' + rank + '</span>' : "";
        var coordF = (row === 7) ? '<span class="jc-oa-coord-f">' + FILES[fileIdx] + '</span>' : "";
        var imgTag = pCode ? '<img src="' + pieceImgUrl(pCode) + '" onerror="this.src=\'/static/pieces/classic_neo/' + pCode + '.svg\'" alt="' + pCode + '"/>' : "";
        gridHtml += '<div class="' + cls + '" data-sq="' + sq + '">' + coordR + coordF + imgTag + '</div>';
      }
    }

    var arrowSvg = "";
    if (nextStep && (state.mode === "learn" || state.drillHintShown)) {
      arrowSvg = buildArrowSvg(nextStep.from, nextStep.to, state.orientation, state.mode === "drill" ? "rgba(250, 204, 21, 0.9)" : "rgba(129, 182, 76, 0.88)");
    }

    // Tabbed Panel Content
    var tabHtml = "";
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
      tabHtml = '<div class="jc-oa-note">' + noteHtml + '</div>' +
        (state.statusText ? '<div class="jc-oa-status ' + state.statusKind + '">' + escapeHtml(state.statusText) + '</div>' : '');
    } else if (state.panelTab === "moves") {
      tabHtml = '<div class="jc-oa-moves-strip">' + steps.map(function (s, idx) {
        var num = (idx % 2 === 0) ? (Math.floor(idx / 2) + 1 + ". ") : "";
        var hidden = (state.mode === "drill" && idx >= state.stepIdx);
        return '<span class="jc-oa-mv-chip ' + (idx === state.stepIdx - 1 ? "active" : "") + '" data-ply="' + (idx + 1) + '">' + escapeHtml(hidden ? (num + "?") : (num + s.san)) + '</span>';
      }).join("") + '</div>';
    } else {
      tabHtml = (state.bookMoves && state.bookMoves.length)
        ? state.bookMoves.slice(0, 6).map(function (m) {
            return '<div class="jc-oa-book-row"><strong>' + escapeHtml(m.san) + '</strong><span style="color:#a9d18e;">' + m.pct + '%</span></div>';
          }).join("")
        : '<div style="font-size:12px;color:#9e9a92;">Out of master book at this position.</div>';
    }

    body.innerHTML =
      '<div class="jc-oa-trainer-top">' +
        '<div style="display:flex;align-items:center;gap:8px;min-width:0;">' +
          '<button type="button" class="jc-oa-btn subtle" id="jc-oa-back" style="flex:0 0 auto;padding:5px 9px;">←</button>' +
          '<div style="min-width:0;">' +
            '<div style="font-size:13.5px;font-weight:800;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' + escapeHtml(state.line.name) + '</div>' +
            '<div style="font-size:11px;color:#a9d18e;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' + escapeHtml(state.line.eco + " · " + state.line.variation) + '</div>' +
          '</div>' +
        '</div>' +
        '<div class="jc-oa-seg">' +
          '<button type="button" id="jc-oa-sw-learn" class="' + (state.mode === "learn" ? "active" : "") + '">Learn</button>' +
          '<button type="button" id="jc-oa-sw-drill" class="' + (state.mode === "drill" ? "active" : "") + '">Drill</button>' +
        '</div>' +
      '</div>' +
      '<div class="jc-oa-trainer">' +
        '<div>' +
          '<div class="jc-oa-board-box">' +
            '<div class="jc-oa-board-grid">' + gridHtml + '</div>' +
            '<svg class="jc-oa-arrow-svg" viewBox="0 0 800 800">' + arrowSvg + '</svg>' +
          '</div>' +
          '<div class="jc-oa-controls">' +
            '<button type="button" class="jc-oa-btn subtle" id="jc-oa-flip">⇅ Flip</button>' +
            (state.mode === "learn"
              ? '<button type="button" class="jc-oa-btn subtle" id="jc-oa-prev">◀</button><button type="button" class="jc-oa-btn primary" id="jc-oa-next">Next ▶</button><button type="button" class="jc-oa-btn subtle" id="jc-oa-auto">' + (state.autoTimer ? "⏸" : "▶ Auto") + '</button>'
              : '<button type="button" class="jc-oa-btn subtle" id="jc-oa-hint">💡 Hint</button><button type="button" class="jc-oa-btn primary" id="jc-oa-restart">↺ Restart</button>') +
          '</div>' +
        '</div>' +
        '<div class="jc-oa-panel">' +
          '<div class="jc-oa-ptabs">' +
            '<button type="button" class="jc-oa-ptab ' + (state.panelTab === "coach" ? "active" : "") + '" data-ptab="coach">Coach</button>' +
            '<button type="button" class="jc-oa-ptab ' + (state.panelTab === "moves" ? "active" : "") + '" data-ptab="moves">Moves (' + state.stepIdx + '/' + steps.length + ')</button>' +
            '<button type="button" class="jc-oa-ptab ' + (state.panelTab === "book" ? "active" : "") + '" data-ptab="book">Master Book</button>' +
          '</div>' +
          '<div class="jc-oa-pbody">' + tabHtml + '</div>' +
        '</div>' +
      '</div>';

    body.querySelectorAll(".jc-oa-sq").forEach(function (sqEl) {
      sqEl.onclick = function () { handleSquareTap(sqEl.getAttribute("data-sq")); };
    });
    body.querySelectorAll(".jc-oa-ptab").forEach(function (t) {
      t.onclick = function () { state.panelTab = t.getAttribute("data-ptab"); renderTrainerView(); };
    });
    if (state.mode === "learn") {
      body.querySelectorAll(".jc-oa-mv-chip").forEach(function (ch) {
        ch.onclick = function () {
          stopAutoPlay();
          state.stepIdx = parseInt(ch.getAttribute("data-ply"), 10);
          renderTrainerView();
          fetchBookForCurrentFen();
        };
      });
    }

    document.getElementById("jc-oa-back").onclick = function () {
      stopAutoPlay();
      state.view = "catalog";
      renderChromeVisibility();
      fetchCatalog();
    };
    document.getElementById("jc-oa-flip").onclick = function () {
      state.orientation = state.orientation === "white" ? "black" : "white";
      renderTrainerView();
    };
    document.getElementById("jc-oa-sw-learn").onclick = function () {
      stopAutoPlay();
      state.mode = "learn";
      state.drillHintShown = false;
      state.statusText = "Guided Learn active.";
      state.statusKind = "info";
      renderTrainerView();
    };
    document.getElementById("jc-oa-sw-drill").onclick = function () {
      openLine(state.line.id.replace(/^eco_/, ""), "drill", state.line.id.indexOf("eco_") === 0);
    };

    var bPrev = document.getElementById("jc-oa-prev");
    if (bPrev) bPrev.onclick = function () {
      stopAutoPlay();
      if (state.stepIdx > 0) { state.stepIdx--; renderTrainerView(); fetchBookForCurrentFen(); }
    };
    var bNext = document.getElementById("jc-oa-next");
    if (bNext) bNext.onclick = function () {
      stopAutoPlay();
      if (state.stepIdx < steps.length) { state.stepIdx++; renderTrainerView(); fetchBookForCurrentFen(); }
    };
    var bAuto = document.getElementById("jc-oa-auto");
    if (bAuto) bAuto.onclick = function () {
      if (state.autoTimer) { stopAutoPlay(); renderTrainerView(); return; }
      if (state.stepIdx >= steps.length) state.stepIdx = 0;
      state.autoTimer = setInterval(function () {
        if (state.stepIdx < steps.length) { state.stepIdx++; renderTrainerView(); fetchBookForCurrentFen(); }
        else { stopAutoPlay(); renderTrainerView(); }
      }, 1050);
      renderTrainerView();
    };
    var bHint = document.getElementById("jc-oa-hint");
    if (bHint) bHint.onclick = function () {
      state.drillHintShown = true;
      if (nextStep) { state.statusText = "Hint: " + nextStep.san + " (" + nextStep.from + " → " + nextStep.to + ")"; state.statusKind = "info"; }
      renderTrainerView();
    };
    var bRestart = document.getElementById("jc-oa-restart");
    if (bRestart) bRestart.onclick = function () {
      openLine(state.line.id.replace(/^eco_/, ""), "drill", state.line.id.indexOf("eco_") === 0);
    };
  }

  function renderBody() {
    var body = document.getElementById("jc-oa-body");
    if (!body) return;
    if (state.view === "trainer" && state.line) { renderTrainerView(); return; }

    var isEcoView = (state.activeFilter === "eco" || state.searchQuery.trim().length > 0);
    if (isEcoView) {
      if (!state.ecoItems.length) {
        body.innerHTML = '<div style="padding:28px;text-align:center;color:#9e9a92;font-size:13px;">No openings matched your search.</div>';
        return;
      }
      body.innerHTML = '<div class="jc-oa-list">' + state.ecoItems.map(function (it) {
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
      return;
    }

    if (!state.items.length) {
      body.innerHTML = '<div style="padding:28px;text-align:center;color:#9e9a92;font-size:13px;">No lessons in this filter. Open ⚙ Filter or switch tier.</div>';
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
          '<input type="text" class="jc-oa-search" id="jc-oa-search" placeholder="Search openings, traps, ECO (e.g. Sicilian, C50)..."/>' +
          '<button type="button" class="jc-oa-filter-toggle" id="jc-oa-filter-btn">⚙ Filter</button>' +
        '</div>' +
        '<div class="jc-oa-drawer" id="jc-oa-drawer">' +
          '<div class="jc-oa-pill-row">' +
            '<button type="button" class="jc-oa-pill active" data-flt="all">All</button>' +
            '<button type="button" class="jc-oa-pill" data-flt="opening">Openings</button>' +
            '<button type="button" class="jc-oa-pill" data-flt="trap">Traps</button>' +
            '<button type="button" class="jc-oa-pill" data-flt="due">Due Reviews</button>' +
            '<button type="button" class="jc-oa-pill" data-flt="eco">3,500+ ECO Book</button>' +
          '</div>' +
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

    ov.querySelectorAll(".jc-oa-pill").forEach(function (p) {
      p.onclick = function () {
        ov.querySelectorAll(".jc-oa-pill").forEach(function (x) { x.classList.remove("active"); });
        p.classList.add("active");
        state.activeFilter = p.getAttribute("data-flt");
        updateFilterButtonBadge();
        fetchCatalog();
      };
    });

    document.getElementById("jc-oa-group-sel").onchange = function (e) {
      state.activeGroup = e.target.value;
      updateFilterButtonBadge();
      fetchCatalog();
    };

    var st = null;
    document.getElementById("jc-oa-search").oninput = function (e) {
      state.searchQuery = e.target.value || "";
      clearTimeout(st);
      st = setTimeout(fetchCatalog, 220);
    };
  }

  window.openJohnnyOpeningAcademy = function (opts) {
    ensureModalMounted();
    var ov = document.getElementById("jc-oa-overlay");
    ov.classList.add("is-open");
    fetchStats();
    if (opts && opts.lineId) {
      openLine(opts.lineId, opts.mode || "learn", !!opts.isEco);
    } else {
      state.view = "catalog";
      renderTiers();
      renderChromeVisibility();
      updateFilterButtonBadge();
      fetchCatalog();
    }
  };

  function closeSidebarIfOpen() {
    var nodes = document.querySelectorAll("button, span, div");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!el.offsetParent || el.children.length > 0) continue;
      var t = (el.textContent || "").trim();
      if (t === "✕" || t === "×" || t === "X") {
        var r = el.getBoundingClientRect();
        if (r.top < 140 && r.left > 120 && r.left < 380) {
          el.click();
          return;
        }
      }
    }
  }

  function mountSidebarOnly() {
    // Remove old top-bar button so top header stays 100% clean
    var oldTop = document.getElementById("jc-oa-open-btn");
    if (oldTop) oldTop.remove();

    if (document.getElementById("jc-oa-sidebar-btn")) return;

    // Place cleanly right BELOW "Tactics & Puzzles (59.3L)" inside Sidebar Menu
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

  setInterval(mountSidebarOnly, 400);
  window.addEventListener("load", mountSidebarOnly);
})();
