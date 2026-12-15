/* Johnny Chess Opening Academy UI (Step 2) */
(function () {
  if (window.__jcOpeningAcademyUI) return;
  window.__jcOpeningAcademyUI = true;

  var START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
  var FILES = ["a", "b", "c", "d", "e", "f", "g", "h"];
  var FEN_PIECE_MAP = {
    K: "wK", Q: "wQ", R: "wR", B: "wB", N: "wN", P: "wP",
    k: "bK", q: "bQ", r: "bR", b: "bB", n: "bN", p: "bP"
  };

  var state = {
    tiers: [],
    stats: null,
    activeTier: "beginner",
    activeFilter: "all", // all | opening | trap | due | eco
    activeGroup: "",
    searchQuery: "",
    items: [],
    ecoItems: [],
    // Trainer state
    view: "catalog", // catalog | trainer
    mode: "learn",   // learn | drill
    line: null,
    stepIdx: 0,      // number of plies applied (0..steps.length)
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

  function pieceImgUrl(code) {
    return "/static/pieces/chesscom_neo/" + code + ".png";
  }

  function parseFenBoard(fen) {
    var boardMap = {};
    var placement = (fen || START_FEN).split(" ")[0];
    var rows = placement.split("/");
    for (var r = 0; r < 8 && r < rows.length; r++) {
      var rank = 8 - r;
      var fileIdx = 0;
      for (var c = 0; c < rows[r].length; c++) {
        var ch = rows[r][c];
        if (ch >= "1" && ch <= "8") {
          fileIdx += parseInt(ch, 10);
        } else if (FEN_PIECE_MAP[ch]) {
          boardMap[FILES[fileIdx] + rank] = FEN_PIECE_MAP[ch];
          fileIdx++;
        }
      }
    }
    return boardMap;
  }

  function sqToSvgCenter(sq, orientation) {
    var f = FILES.indexOf(sq[0]);
    var r = parseInt(sq[1], 10); // 1..8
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
    var ux = dx / len, uy = dy / len;
    var x2 = b.x - ux * 22, y2 = b.y - uy * 22;
    var col = color || "rgba(34, 197, 94, 0.85)";
    return (
      '<defs><marker id="jcOaHead" markerWidth="4" markerHeight="4" refX="2.2" refY="2" orient="auto">' +
      '<polygon points="0 0, 4 2, 0 4" fill="' + col + '"/></marker></defs>' +
      '<line x1="' + a.x + '" y1="' + a.y + '" x2="' + x2 + '" y2="' + y2 + '" ' +
      'stroke="' + col + '" stroke-width="18" stroke-linecap="round" marker-end="url(#jcOaHead)"/>'
    );
  }

  function escapeHtml(s) {
    return String(s || "").replace(/[&<>"']/g, function (m) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[m];
    });
  }

  function stopAutoPlay() {
    if (state.autoTimer) {
      clearInterval(state.autoTimer);
      state.autoTimer = null;
    }
  }

  function fetchStats() {
    fetch("/api/openings/stats")
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d && d.ok) {
          state.stats = d;
          renderHeaderStats();
        }
      })
      .catch(function () {});
  }

  function fetchCatalog() {
    if (state.activeFilter === "eco" || state.searchQuery.trim().length > 0) {
      var u = "/api/openings/eco_search?tier=" + encodeURIComponent(state.activeTier) +
              "&group=" + encodeURIComponent(state.activeGroup) +
              "&q=" + encodeURIComponent(state.searchQuery.trim()) + "&limit=40";
      fetch(u)
        .then(function (r) { return r.json(); })
        .then(function (d) {
          state.ecoItems = (d && d.openings) ? d.openings : [];
          renderBody();
        })
        .catch(function () {});
      return;
    }

    var kind = (state.activeFilter === "opening" || state.activeFilter === "trap") ? state.activeFilter : "";
    var url = "/api/openings/curriculum?tier=" + encodeURIComponent(state.activeTier) +
              "&kind=" + encodeURIComponent(kind) +
              "&group=" + encodeURIComponent(state.activeGroup);
    fetch(url)
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d && d.ok) {
          state.tiers = d.tiers || state.tiers;
          var list = d.items || [];
          if (state.activeFilter === "due") {
            list = list.filter(function (x) { return x.due_review || x.mastery_pct < 80; });
          }
          state.items = list;
          renderTiers();
          renderBody();
        }
      })
      .catch(function () {});
  }

  function fetchBookForCurrentFen() {
    var fen = getCurrentFen();
    fetch("/api/openings/book?fen=" + encodeURIComponent(fen))
      .then(function (r) { return r.json(); })
      .then(function (d) {
        state.bookMoves = (d && d.ok && d.moves) ? d.moves : [];
        renderBookBox();
      })
      .catch(function () {});
  }

  function getCurrentFen() {
    if (!state.line || !state.line.steps || state.stepIdx <= 0) return START_FEN;
    var idx = Math.min(state.stepIdx, state.line.steps.length) - 1;
    return state.line.steps[idx].fen_after || START_FEN;
  }

  function openLine(lineId, mode, isEco) {
    stopAutoPlay();
    var ep = isEco ? ("/api/openings/eco/" + encodeURIComponent(lineId)) : ("/api/openings/line/" + encodeURIComponent(lineId));
    fetch(ep)
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d || !d.ok || !d.line) return;
        state.line = d.line;
        state.view = "trainer";
        state.mode = mode || "learn";
        state.orientation = d.line.side === "black" ? "black" : "white";
        state.stepIdx = 0;
        state.selectedSq = null;
        state.drillMistakes = 0;
        state.drillHintShown = false;
        state.drillFinished = false;
        state.statusText = state.mode === "drill"
          ? ("Drill started (" + state.orientation.toUpperCase() + "): Play your theory move on the board!")
          : "Guided Learn: Follow the green arrow and read why each move is played.";
        state.statusKind = "info";
        renderBody();
        fetchBookForCurrentFen();
        if (state.mode === "drill") {
          maybeAutoPlayOpponentMove();
        }
      })
      .catch(function () {});
  }

  function maybeAutoPlayOpponentMove() {
    if (state.mode !== "drill" || !state.line || state.drillFinished) return;
    var steps = state.line.steps || [];
    if (state.stepIdx >= steps.length) {
      finishDrill();
      return;
    }
    var nextStep = steps[state.stepIdx];
    if (nextStep.turn !== state.orientation) {
      setTimeout(function () {
        if (state.mode !== "drill" || !state.line) return;
        state.stepIdx++;
        state.selectedSq = null;
        state.drillHintShown = false;
        renderTrainerBoardAndSide();
        fetchBookForCurrentFen();
        if (state.stepIdx >= steps.length) {
          finishDrill();
        }
      }, 420);
    }
  }

  function finishDrill() {
    if (state.drillFinished || !state.line) return;
    state.drillFinished = true;
    var clean = state.drillMistakes === 0;
    state.statusText = clean
      ? "🏆 Perfect Drill! 0 mistakes — SM-2 Mastery updated!"
      : ("✅ Drill Complete (" + state.drillMistakes + " mistake" + (state.drillMistakes > 1 ? "s" : "") + ") — Scheduled for review!");
    state.statusKind = "ok";
    renderTrainerBoardAndSide();

    fetch("/api/openings/drill/result", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        line_id: state.line.id,
        correct: true,
        mistakes: state.drillMistakes
      })
    })
    .then(function (r) { return r.json(); })
    .then(function (d) {
      if (d && d.ok && state.line) {
        state.line.progress = state.line.progress || {};
        state.line.progress.mastery_pct = d.mastery_pct;
        state.statusText += " | Mastery: " + d.mastery_pct + "% (Next review: " + d.interval_days + "d)";
        renderTrainerBoardAndSide();
        fetchStats();
      }
    })
    .catch(function () {});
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
      if (pieceOnSq && pieceOnSq[0] === myPrefix) {
        state.selectedSq = sq;
        renderTrainerBoardAndSide();
      }
      return;
    }

    if (state.selectedSq === sq) {
      state.selectedSq = null;
      renderTrainerBoardAndSide();
      return;
    }

    // Re-select another friendly piece
    if (pieceOnSq && pieceOnSq[0] === myPrefix) {
      state.selectedSq = sq;
      renderTrainerBoardAndSide();
      return;
    }

    var attemptUci = state.selectedSq + sq;
    var wantUci = expected.uci.slice(0, 4);

    if (attemptUci === wantUci) {
      state.stepIdx++;
      state.selectedSq = null;
      state.drillHintShown = false;
      state.statusText = "✅ Correct! " + expected.san + " — " + (expected.note || "");
      state.statusKind = "ok";
      renderTrainerBoardAndSide();
      fetchBookForCurrentFen();
      maybeAutoPlayOpponentMove();
    } else {
      state.drillMistakes++;
      state.selectedSq = null;
      state.statusText = "❌ Not the theory move. Try again (or tap Hint).";
      state.statusKind = "err";
      renderTrainerBoardAndSide();
      var wrongEl = document.querySelector('#jc-oa-overlay .jc-oa-sq[data-sq="' + sq + '"]');
      if (wrongEl) {
        wrongEl.classList.add("wrong-flash");
        setTimeout(function () { wrongEl.classList.remove("wrong-flash"); }, 420);
      }
    }
  }

  function renderHeaderStats() {
    var el = document.getElementById("jc-oa-stats");
    if (!el || !state.stats) return;
    el.textContent =
      state.stats.eco_total + " Offline ECO Lines • " +
      state.stats.curated_total + " Curated Lessons/Traps • " +
      "Master Book: " + state.stats.polyglot_kb + " KB • " +
      "Avg Mastery: " + state.stats.avg_mastery_pct + "%";
  }

  function renderTiers() {
    var box = document.getElementById("jc-oa-tiers");
    if (!box) return;
    var tiers = state.tiers.length ? state.tiers : [
      { id: "beginner", label: "Beginner", elo_range: "400-1000", goal: "Center control, fast development & traps" },
      { id: "intermediate", label: "Intermediate", elo_range: "1000-1600", goal: "Pawn structures & reliable Black defenses" },
      { id: "pro", label: "Pro", elo_range: "1600-2000", goal: "Dynamic imbalances & sharp lines" },
      { id: "master", label: "Master", elo_range: "2000-2399", goal: "Anti-theory weapons & deep planning" },
      { id: "grandmaster", label: "Grandmaster", elo_range: "2400+", goal: "15-25 move concrete book lines" }
    ];
    box.innerHTML = tiers.map(function (t) {
      return '<button type="button" class="jc-oa-tier-btn ' + (state.activeTier === t.id ? "active" : "") + '" data-tier="' + t.id + '">' +
        escapeHtml(t.label) + '<small>' + escapeHtml(t.elo_range) + '</small></button>';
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

    var activeObj = tiers.find(function (x) { return x.id === state.activeTier; });
    var gBar = document.getElementById("jc-oa-goal");
    if (gBar && activeObj) {
      gBar.innerHTML = '<strong>' + escapeHtml(activeObj.label) + ' Focus (' + escapeHtml(activeObj.elo_range) + '):</strong> ' + escapeHtml(activeObj.goal);
    }
  }

  function renderBookBox() {
    var bk = document.getElementById("jc-oa-book-list");
    if (!bk) return;
    if (!state.bookMoves || state.bookMoves.length === 0) {
      bk.innerHTML = '<div style="font-size:11.5px;color:#9b9790;">Out of Polyglot master book at this position.</div>';
      return;
    }
    bk.innerHTML = state.bookMoves.slice(0, 6).map(function (m) {
      return '<div class="jc-oa-book-row"><span><strong>' + escapeHtml(m.san) + '</strong></span><span style="color:#a9d18e;">' + m.pct + '%</span></div>';
    }).join("");
  }

  function renderTrainerBoardAndSide() {
    var body = document.getElementById("jc-oa-body");
    if (!body || !state.line) return;
    var steps = state.line.steps || [];
    var fen = getCurrentFen();
    var boardMap = parseFenBoard(fen);
    var lastStep = state.stepIdx > 0 ? steps[state.stepIdx - 1] : null;
    var nextStep = state.stepIdx < steps.length ? steps[state.stepIdx] : null;

    var gridHtml = "";
    for (var row = 0; row < 8; row++) {
      for (var col = 0; col < 8; col++) {
        var fileIdx = state.orientation === "white" ? col : (7 - col);
        var rank = state.orientation === "white" ? (8 - row) : (row + 1);
        var sq = FILES[fileIdx] + rank;
        var isLight = ((fileIdx + rank) % 2 === 1);
        var cls = "jc-oa-sq " + (isLight ? "light" : "dark");
        if (state.selectedSq === sq) cls += " selected";
        if (lastStep && (lastStep.from === sq || lastStep.to === sq)) cls += " last-move";
        if (state.mode === "drill" && state.drillHintShown && nextStep) {
          if (nextStep.from === sq) cls += " hint-from";
          if (nextStep.to === sq) cls += " hint-to";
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
      arrowSvg = buildArrowSvg(nextStep.from, nextStep.to, state.orientation, state.mode === "drill" ? "rgba(250, 204, 21, 0.88)" : "rgba(34, 197, 94, 0.82)");
    }

    var noteHtml = "";
    if (state.mode === "learn") {
      if (lastStep) {
        noteHtml = '<strong>Move ' + Math.ceil(lastStep.ply / 2) + (lastStep.turn === "white" ? ". " : "... ") + escapeHtml(lastStep.san) + ':</strong> ' + escapeHtml(lastStep.note);
      } else {
        noteHtml = '<strong>Starting Position:</strong> ' + escapeHtml(state.line.summary) + (nextStep ? ('<br><span style="color:#8bc34a;">Next move: ' + escapeHtml(nextStep.san) + '</span>') : "");
      }
    } else {
      if (state.drillFinished) {
        noteHtml = '<strong>Completed!</strong> ' + escapeHtml(state.line.name) + ' — ' + escapeHtml(state.line.variation);
      } else if (nextStep && nextStep.turn === state.orientation) {
        noteHtml = '<strong>Your Turn (' + state.orientation.toUpperCase() + '):</strong> Tap piece and destination square for move ' + Math.ceil(nextStep.ply / 2) + '.';
      } else {
        noteHtml = '<strong>Opponent moving...</strong>';
      }
    }

    var movesHtml = steps.map(function (s, idx) {
      var num = (idx % 2 === 0) ? (Math.floor(idx / 2) + 1 + ". ") : "";
      var hiddenInDrill = (state.mode === "drill" && idx >= state.stepIdx);
      var lbl = hiddenInDrill ? (num + "?") : (num + s.san);
      return '<span class="jc-oa-mv-chip ' + (idx === state.stepIdx - 1 ? "active" : "") + '" data-ply="' + (idx + 1) + '">' + escapeHtml(lbl) + '</span>';
    }).join("");

    var masteryPct = (state.line.progress && state.line.progress.mastery_pct) ? state.line.progress.mastery_pct : 0;

    body.innerHTML =
      '<div class="jc-oa-trainer">' +
        '<div>' +
          '<div class="jc-oa-board-box">' +
            '<div class="jc-oa-board-grid" id="jc-oa-grid">' + gridHtml + '</div>' +
            '<svg class="jc-oa-arrow-svg" viewBox="0 0 800 800">' + arrowSvg + '</svg>' +
          '</div>' +
          '<div style="display:flex;gap:6px;margin-top:8px;max-width:420px;margin-left:auto;margin-right:auto;">' +
            '<button type="button" class="jc-oa-btn sec" id="jc-oa-back">← All Lines</button>' +
            '<button type="button" class="jc-oa-btn sec" id="jc-oa-flip">⇅ Flip</button>' +
            (state.mode === "learn"
              ? '<button type="button" class="jc-oa-btn sec" id="jc-oa-prev">◀ Prev</button><button type="button" class="jc-oa-btn learn" id="jc-oa-next">Next ▶</button><button type="button" class="jc-oa-btn drill" id="jc-oa-auto">' + (state.autoTimer ? "⏸ Pause" : "▶ Play") + '</button>'
              : '<button type="button" class="jc-oa-btn sec" id="jc-oa-hint">💡 Hint</button><button type="button" class="jc-oa-btn drill" id="jc-oa-restart">↺ Restart</button>') +
          '</div>' +
        '</div>' +
        '<div class="jc-oa-sidepanel">' +
          '<div class="jc-oa-box">' +
            '<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:6px;">' +
              '<div><span class="jc-oa-badge ' + (state.line.kind === "trap" ? "trap" : "opening") + '">' + escapeHtml(state.line.eco) + ' • ' + escapeHtml(state.line.kind) + '</span> ' +
              '<span class="jc-oa-badge side">Play ' + escapeHtml(state.line.side) + '</span></div>' +
              '<span style="font-size:11.5px;color:#a9d18e;font-weight:800;">Mastery: ' + masteryPct + '%</span>' +
            '</div>' +
            '<h4 style="margin:0 0 2px 0;font-size:16px;">' + escapeHtml(state.line.name) + '</h4>' +
            '<div class="jc-oa-var">' + escapeHtml(state.line.variation) + (state.line.sub_variation ? (' — ' + escapeHtml(state.line.sub_variation)) : '') + '</div>' +
            '<div class="jc-oa-mode-tabs" style="margin-top:8px;">' +
              '<button type="button" class="jc-oa-btn ' + (state.mode === "learn" ? "learn" : "sec") + '" id="jc-oa-sw-learn">📖 Guided Learn</button>' +
              '<button type="button" class="jc-oa-btn ' + (state.mode === "drill" ? "drill" : "sec") + '" id="jc-oa-sw-drill">🎯 MoveTrainer Drill</button>' +
            '</div>' +
          '</div>' +
          '<div class="jc-oa-box">' +
            '<div style="font-size:11px;color:#9b9790;font-weight:800;margin-bottom:4px;text-transform:uppercase;">Why This Move? (Coach)</div>' +
            '<div class="jc-oa-note">' + noteHtml + '</div>' +
            (state.statusText ? '<div class="jc-oa-status ' + state.statusKind + '">' + escapeHtml(state.statusText) + '</div>' : '') +
          '</div>' +
          '<div class="jc-oa-box">' +
            '<div style="font-size:11px;color:#9b9790;font-weight:800;margin-bottom:6px;text-transform:uppercase;">Theory Line (' + state.stepIdx + '/' + steps.length + ' plies)</div>' +
            '<div class="jc-oa-moves-strip">' + movesHtml + '</div>' +
          '</div>' +
          '<div class="jc-oa-box">' +
            '<div style="font-size:11px;color:#9b9790;font-weight:800;margin-bottom:4px;text-transform:uppercase;">Offline Polyglot Master Book</div>' +
            '<div id="jc-oa-book-list">Loading...</div>' +
          '</div>' +
        '</div>' +
      '</div>';

    // Bind square clicks
    body.querySelectorAll(".jc-oa-sq").forEach(function (sqEl) {
      sqEl.onclick = function () { handleSquareTap(sqEl.getAttribute("data-sq")); };
    });

    // Bind move chips (in Learn mode)
    if (state.mode === "learn") {
      body.querySelectorAll(".jc-oa-mv-chip").forEach(function (ch) {
        ch.onclick = function () {
          stopAutoPlay();
          state.stepIdx = parseInt(ch.getAttribute("data-ply"), 10);
          renderTrainerBoardAndSide();
          fetchBookForCurrentFen();
        };
      });
    }

    var bBack = document.getElementById("jc-oa-back");
    if (bBack) bBack.onclick = function () { stopAutoPlay(); state.view = "catalog"; fetchCatalog(); };

    var bFlip = document.getElementById("jc-oa-flip");
    if (bFlip) bFlip.onclick = function () {
      state.orientation = state.orientation === "white" ? "black" : "white";
      renderTrainerBoardAndSide();
    };

    var bPrev = document.getElementById("jc-oa-prev");
    if (bPrev) bPrev.onclick = function () {
      stopAutoPlay();
      if (state.stepIdx > 0) { state.stepIdx--; renderTrainerBoardAndSide(); fetchBookForCurrentFen(); }
    };

    var bNext = document.getElementById("jc-oa-next");
    if (bNext) bNext.onclick = function () {
      stopAutoPlay();
      if (state.stepIdx < steps.length) { state.stepIdx++; renderTrainerBoardAndSide(); fetchBookForCurrentFen(); }
    };

    var bAuto = document.getElementById("jc-oa-auto");
    if (bAuto) bAuto.onclick = function () {
      if (state.autoTimer) {
        stopAutoPlay();
        renderTrainerBoardAndSide();
        return;
      }
      if (state.stepIdx >= steps.length) state.stepIdx = 0;
      state.autoTimer = setInterval(function () {
        if (state.stepIdx < steps.length) {
          state.stepIdx++;
          renderTrainerBoardAndSide();
          fetchBookForCurrentFen();
        } else {
          stopAutoPlay();
          renderTrainerBoardAndSide();
        }
      }, 1100);
      renderTrainerBoardAndSide();
    };

    var bHint = document.getElementById("jc-oa-hint");
    if (bHint) bHint.onclick = function () {
      state.drillHintShown = true;
      if (nextStep) {
        state.statusText = "💡 Hint: Try " + nextStep.san + " (" + nextStep.from + " → " + nextStep.to + ")";
        state.statusKind = "info";
      }
      renderTrainerBoardAndSide();
    };

    var bRestart = document.getElementById("jc-oa-restart");
    if (bRestart) bRestart.onclick = function () {
      openLine(state.line.id.replace(/^eco_/, ""), "drill", state.line.id.indexOf("eco_") === 0);
    };

    var swL = document.getElementById("jc-oa-sw-learn");
    if (swL) swL.onclick = function () {
      stopAutoPlay();
      state.mode = "learn";
      state.drillHintShown = false;
      state.statusText = "Guided Learn mode active.";
      state.statusKind = "info";
      renderTrainerBoardAndSide();
    };

    var swD = document.getElementById("jc-oa-sw-drill");
    if (swD) swD.onclick = function () {
      openLine(state.line.id.replace(/^eco_/, ""), "drill", state.line.id.indexOf("eco_") === 0);
    };

    renderBookBox();
  }

  function renderBody() {
    var body = document.getElementById("jc-oa-body");
    if (!body) return;
    if (state.view === "trainer" && state.line) {
      renderTrainerBoardAndSide();
      return;
    }

    var isEcoView = (state.activeFilter === "eco" || state.searchQuery.trim().length > 0);
    if (isEcoView) {
      if (!state.ecoItems.length) {
        body.innerHTML = '<div style="padding:20px;text-align:center;color:#9b9790;">No ECO openings matched your search.</div>';
        return;
      }
      body.innerHTML = '<div class="jc-oa-grid">' + state.ecoItems.map(function (it) {
        return '<div class="jc-oa-card">' +
          '<div class="jc-oa-card-top">' +
            '<span class="jc-oa-badge eco">' + escapeHtml(it.eco) + ' • ' + it.plies + ' plies</span>' +
            '<span class="jc-oa-badge side">' + escapeHtml(it.opening_group.split(" ")[0]) + '</span>' +
          '</div>' +
          '<h4>' + escapeHtml(it.main_name) + '</h4>' +
          '<div class="jc-oa-var">' + escapeHtml(it.variation) + (it.sub_variation ? (' — ' + escapeHtml(it.sub_variation)) : '') + '</div>' +
          '<div class="jc-oa-sum">' + escapeHtml(it.san_moves) + '</div>' +
          '<div class="jc-oa-card-actions">' +
            '<button type="button" class="jc-oa-btn learn" data-open-eco="' + it.id + '" data-mode="learn">📖 Learn</button>' +
            '<button type="button" class="jc-oa-btn drill" data-open-eco="' + it.id + '" data-mode="drill">🎯 Drill</button>' +
          '</div>' +
        '</div>';
      }).join("") + '</div>';

      body.querySelectorAll("[data-open-eco]").forEach(function (btn) {
        btn.onclick = function () {
          openLine(btn.getAttribute("data-open-eco"), btn.getAttribute("data-mode"), true);
        };
      });
      return;
    }

    if (!state.items.length) {
      body.innerHTML = '<div style="padding:20px;text-align:center;color:#9b9790;">No lines in this filter. Try "All" or "3,500+ ECO Book".</div>';
      return;
    }

    body.innerHTML = '<div class="jc-oa-grid">' + state.items.map(function (it) {
      var mPct = Math.round(it.mastery_pct || 0);
      return '<div class="jc-oa-card">' +
        '<div class="jc-oa-card-top">' +
          '<span class="jc-oa-badge ' + (it.kind === "trap" ? "trap" : "opening") + '">' + escapeHtml(it.eco) + ' • ' + escapeHtml(it.kind) + '</span>' +
          '<span class="jc-oa-badge side">' + escapeHtml(it.side) + ' • ' + it.plies + ' plies</span>' +
        '</div>' +
        '<h4>' + escapeHtml(it.name) + '</h4>' +
        '<div class="jc-oa-var">' + escapeHtml(it.variation) + (it.sub_variation ? (' — ' + escapeHtml(it.sub_variation)) : '') + '</div>' +
        '<div class="jc-oa-sum">' + escapeHtml(it.summary) + '</div>' +
        '<div style="display:flex;justify-content:space-between;font-size:10.5px;color:#9b9790;">' +
          '<span>' + escapeHtml(it.opening_group) + '</span><span>Mastery: ' + mPct + '%</span>' +
        '</div>' +
        '<div class="jc-oa-bar-wrap"><div class="jc-oa-bar-fill" style="width:' + mPct + '%;"></div></div>' +
        '<div class="jc-oa-card-actions">' +
          '<button type="button" class="jc-oa-btn learn" data-open-id="' + escapeHtml(it.id) + '" data-mode="learn">📖 Learn</button>' +
          '<button type="button" class="jc-oa-btn drill" data-open-id="' + escapeHtml(it.id) + '" data-mode="drill">🎯 Drill</button>' +
        '</div>' +
      '</div>';
    }).join("") + '</div>';

    body.querySelectorAll("[data-open-id]").forEach(function (btn) {
      btn.onclick = function () {
        openLine(btn.getAttribute("data-open-id"), btn.getAttribute("data-mode"), false);
      };
    });
  }

  function ensureModalMounted() {
    if (document.getElementById("jc-oa-overlay")) return;
    var ov = document.createElement("div");
    ov.id = "jc-oa-overlay";
    ov.innerHTML =
      '<div class="jc-oa-shell">' +
        '<div class="jc-oa-header">' +
          '<div>' +
            '<div class="jc-oa-title">📖 Johnny Chess <span>Opening Academy</span></div>' +
            '<div class="jc-oa-stats" id="jc-oa-stats">Loading offline books...</div>' +
          '</div>' +
          '<button type="button" class="jc-oa-close" id="jc-oa-close">✕ Close</button>' +
        '</div>' +
        '<div class="jc-oa-tiers" id="jc-oa-tiers"></div>' +
        '<div class="jc-oa-goal-bar" id="jc-oa-goal"></div>' +
        '<div class="jc-oa-filters">' +
          '<button type="button" class="jc-oa-pill active" data-flt="all">All Curated</button>' +
          '<button type="button" class="jc-oa-pill" data-flt="opening">Openings</button>' +
          '<button type="button" class="jc-oa-pill" data-flt="trap">Traps Arena</button>' +
          '<button type="button" class="jc-oa-pill" data-flt="due">Due Reviews</button>' +
          '<button type="button" class="jc-oa-pill" data-flt="eco">3,500+ ECO Book</button>' +
          '<select class="jc-oa-select" id="jc-oa-group-sel">' +
            '<option value="">All Groups</option>' +
            '<option value="Open Games (1.e4 e5)">Open Games (1.e4 e5)</option>' +
            '<option value="Semi-Open (1.e4 vs c5/c6/e6)">Semi-Open (1.e4 vs c5/c6/e6)</option>' +
            '<option value="Closed Games (1.d4 d5)">Closed Games (1.d4 d5)</option>' +
            '<option value="Indian Defenses (1.d4 Nf6)">Indian Defenses (1.d4 Nf6)</option>' +
            '<option value="Flank Openings (1.c4 / 1.Nf3)">Flank Openings (1.c4 / 1.Nf3)</option>' +
          '</select>' +
          '<input type="text" class="jc-oa-search" id="jc-oa-search" placeholder="Search ECO or opening (e.g. Ruy Lopez, B90)..."/>' +
        '</div>' +
        '<div id="jc-oa-body"></div>' +
      '</div>';
    document.body.appendChild(ov);

    document.getElementById("jc-oa-close").onclick = function () {
      stopAutoPlay();
      ov.classList.remove("is-open");
    };

    ov.querySelectorAll(".jc-oa-pill").forEach(function (p) {
      p.onclick = function () {
        stopAutoPlay();
        ov.querySelectorAll(".jc-oa-pill").forEach(function (x) { x.classList.remove("active"); });
        p.classList.add("active");
        state.activeFilter = p.getAttribute("data-flt");
        state.view = "catalog";
        fetchCatalog();
      };
    });

    document.getElementById("jc-oa-group-sel").onchange = function (e) {
      state.activeGroup = e.target.value;
      state.view = "catalog";
      fetchCatalog();
    };

    var searchT = null;
    document.getElementById("jc-oa-search").oninput = function (e) {
      state.searchQuery = e.target.value || "";
      state.view = "catalog";
      clearTimeout(searchT);
      searchT = setTimeout(fetchCatalog, 220);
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
        if (r.top < 120 && r.left > 140 && r.left < 360) {
          el.click();
          return;
        }
      }
    }
  }

  function mountAcademyButtons() {
    // 1. Mount prominent button inside Sidebar Menu right above "Opening Explorer"
    if (!document.getElementById("jc-oa-sidebar-btn")) {
      var all = document.querySelectorAll("button, div, a, li");
      for (var i = 0; i < all.length; i++) {
        var el = all[i];
        var tx = (el.textContent || "").replace(/\s+/g, " ").trim();
        if (/^Opening Explorer\s*→?$/i.test(tx) && el.children.length <= 4 && el.parentNode) {
          var row = el.closest("button") || el;
          if (!row.parentNode) continue;
          var sb = document.createElement("button");
          sb.id = "jc-oa-sidebar-btn";
          sb.type = "button";
          sb.style.cssText =
            "width:100%;display:flex;align-items:center;justify-content:space-between;" +
            "padding:10px 12px;margin:6px 0;border-radius:8px;cursor:pointer;" +
            "background:#23311d;color:#c5f09e;border:1px solid #769656;" +
            "font-size:13px;font-weight:800;text-align:left;box-sizing:border-box;";
          sb.innerHTML = '<span>📖 Opening Academy (5 Tiers &amp; Traps)</span><span>→</span>';
          sb.onclick = function () {
            closeSidebarIfOpen();
            window.openJohnnyOpeningAcademy();
          };
          row.parentNode.insertBefore(sb, row);
          break;
        }
      }
    }

    // 2. Mount compact "📖 Academy" button directly in Top Bar next to Settings (⚙️)
    if (!document.getElementById("jc-oa-open-btn")) {
      var btns = document.querySelectorAll("button");
      for (var j = 0; j < btns.length; j++) {
        var b = btns[j];
        var r = b.getBoundingClientRect();
        var t = (b.textContent || "").trim();
        if (r.top >= 0 && r.top < 90 && r.right > window.innerWidth * 0.65 && (t.indexOf("⚙") !== -1 || (b.innerHTML || "").indexOf("gear") !== -1 || (b.getAttribute("title") || "").toLowerCase().indexOf("setting") !== -1)) {
          var topBtn = document.createElement("button");
          topBtn.id = "jc-oa-open-btn";
          topBtn.type = "button";
          topBtn.textContent = "📖 Academy";
          topBtn.onclick = function () { window.openJohnnyOpeningAcademy(); };
          b.parentNode.insertBefore(topBtn, b);
          break;
        }
      }
    }
  }

  setInterval(mountAcademyButtons, 400);
  window.addEventListener("load", mountAcademyButtons);
})();
