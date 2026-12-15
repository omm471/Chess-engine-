/* JOHNNY_CLASSIC_CHESSCOM_POLISH_JS */
(function () {
  if (window.__johnnyClassicPolishLoaded) return;
  window.__johnnyClassicPolishLoaded = true;

  // --- A. Full-Width Board Resize Sync (keeps drag/drop & arrows 100% aligned) ---
  function syncBoardSize() {
    try {
      if (typeof board !== "undefined" && board && typeof board.resize === "function") {
        board.resize();
      }
    } catch (e) {}
  }
  window.addEventListener("load", function () {
    setTimeout(syncBoardSize, 180);
    setTimeout(syncBoardSize, 700);
  });
  window.addEventListener("resize", function () {
    clearTimeout(window.__jcResizeT);
    window.__jcResizeT = setTimeout(syncBoardSize, 120);
  });

  // --- B. Crisp Chess.com-Style Audio for Analysis / Replay (Castle, Check, Checkmate, Capture) ---
  var _ctx = null;
  function getAudioCtx() {
    var AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    if (!_ctx) _ctx = new AC();
    if (_ctx.state === "suspended") _ctx.resume();
    return _ctx;
  }

  function playWoodTap(delaySec, freq, gainVal) {
    var ctx = getAudioCtx();
    if (!ctx) return;
    var now = ctx.currentTime + (delaySec || 0);
    var osc = ctx.createOscillator();
    var g = ctx.createGain();
    osc.type = "triangle";
    osc.frequency.setValueAtTime(freq || 175, now);
    osc.frequency.exponentialRampToValueAtTime(55, now + 0.065);
    g.gain.setValueAtTime(gainVal || 0.42, now);
    g.gain.exponentialRampToValueAtTime(0.001, now + 0.075);
    osc.connect(g);
    g.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + 0.08);
  }

  function playAnalysisCue(kind) {
    var ctx = getAudioCtx();
    if (!ctx) return;
    var now = ctx.currentTime;

    if (kind === "castle") {
      // Classic double wooden rook+king slide sound (tok-tok)
      playWoodTap(0.00, 185, 0.45);
      playWoodTap(0.095, 145, 0.48);
      return;
    }

    if (kind === "check") {
      // Sharp check alert + wooden impact
      playWoodTap(0.00, 160, 0.35);
      [660, 880].forEach(function (f, idx) {
        var osc = ctx.createOscillator();
        var g = ctx.createGain();
        osc.type = "sawtooth";
        var t = now + idx * 0.055;
        osc.frequency.setValueAtTime(f, t);
        g.gain.setValueAtTime(0.22, t);
        g.gain.exponentialRampToValueAtTime(0.001, t + 0.14);
        osc.connect(g);
        g.connect(ctx.destination);
        osc.start(t);
        osc.stop(t + 0.15);
      });
      return;
    }

    if (kind === "checkmate") {
      // Dramatic Chess.com-style game-end checkmate chime
      playWoodTap(0.00, 130, 0.50);
      [523.25, 659.25, 783.99, 1046.5].forEach(function (f, idx) {
        var osc = ctx.createOscillator();
        var g = ctx.createGain();
        osc.type = "triangle";
        var t = now + 0.04 + idx * 0.07;
        osc.frequency.setValueAtTime(f, t);
        g.gain.setValueAtTime(0.32, t);
        g.gain.exponentialRampToValueAtTime(0.001, t + 0.35);
        osc.connect(g);
        g.connect(ctx.destination);
        osc.start(t);
        osc.stop(t + 0.36);
      });
      return;
    }

    if (kind === "capture") {
      playWoodTap(0.00, 135, 0.55);
      return;
    }
  }

  var _lastMoveBanner = "";
  function scanAnalysisMoveForSound() {
    var nodes = document.querySelectorAll("div, span, p");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!el.offsetParent || el.children.length > 3) continue;
      var tx = (el.textContent || "").trim();
      // Matches "Move 9: O-O ...", "Move 51: Qxg5+ ...", "Move 53: Qg7# ..."
      var m = tx.match(/^Move\s+\d+:\s*([A-Za-z0-9+=#-]+)/);
      if (m) {
        if (tx === _lastMoveBanner) return;
        _lastMoveBanner = tx;
        var san = m[1];
        if (san.indexOf("#") !== -1 || /Checkmate/i.test(tx)) {
          playAnalysisCue("checkmate");
        } else if (san.indexOf("+") !== -1) {
          playAnalysisCue("check");
        } else if (/^O-O(-O)?/.test(san)) {
          playAnalysisCue("castle");
        } else if (san.indexOf("x") !== -1) {
          playAnalysisCue("capture");
        }
        return;
      }
    }
  }

  // Also trigger quickly right after clicking <, >, Play, or move list items
  document.addEventListener("click", function (e) {
    var btn = e.target && e.target.closest("button");
    if (!btn) return;
    var t = (btn.textContent || "").trim();
    if (t === ">" || t === "<" || t === ">|" || t === "|<" || t === "Play") {
      setTimeout(scanAnalysisMoveForSound, 60);
      setTimeout(scanAnalysisMoveForSound, 180);
    }
  }, true);

  // --- C. Parse & Display Real PGN [WhiteElo] & [BlackElo] on Board Player Bars ---
  window.__jcPgnHeaders = null;

  function parsePgnHeaders(pgnText) {
    if (!pgnText || pgnText.indexOf("[") === -1) return null;
    function grab(tag) {
      var re = new RegExp('\\[' + tag + '\\s+"([^"]+)"\\]', "i");
      var m = pgnText.match(re);
      return m ? m[1].trim() : "";
    }
    var w = grab("White"), b = grab("Black"), we = grab("WhiteElo"), be = grab("BlackElo");
    if (!we && !be) return null;
    return { white: w, black: b, whiteElo: we, blackElo: be };
  }

  function applyPgnElosToBoard() {
    var h = window.__jcPgnHeaders;
    if (!h) return;
    var nodes = document.querySelectorAll("div, span");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!el.offsetParent || el.children.length > 4) continue;
      var tx = (el.textContent || "").trim();

      // Match Black player header (e.g. "Black Sven 1700 DEFENSIVE")
      if (h.blackElo && h.black && tx.indexOf(h.black) !== -1 && tx.length < 70) {
        el.querySelectorAll("span, div, strong").forEach(function (ch) {
          if (ch.children.length > 0) return;
          var ct = (ch.textContent || "").trim();
          if (/^\d{3,4}(\s*ELO)?$/i.test(ct) && ct !== h.blackElo) {
            ch.textContent = /ELO/i.test(ct) ? (h.blackElo + " ELO") : h.blackElo;
          }
        });
      }

      // Match White player header (e.g. "White dovoranovic 2300 ELO")
      if (h.whiteElo && h.white && tx.indexOf(h.white) !== -1 && tx.length < 70) {
        el.querySelectorAll("span, div, strong").forEach(function (ch) {
          if (ch.children.length > 0) return;
          var ct = (ch.textContent || "").trim();
          if (/^\d{3,4}(\s*ELO)?$/i.test(ct) && ct !== (h.whiteElo + " ELO") && ct !== h.whiteElo) {
            ch.textContent = /ELO/i.test(ct) ? (h.whiteElo + " ELO") : h.whiteElo;
          }
        });
      }
    }
  }

  // Capture PGN text when user clicks Analyze PGN or edits PGN textarea
  document.addEventListener("click", function (e) {
    var btn = e.target && e.target.closest("button");
    if (!btn) return;
    var t = (btn.textContent || "").trim();
    if (/Analyze PGN|Load PGN/i.test(t)) {
      document.querySelectorAll("textarea").forEach(function (ta) {
        var parsed = parsePgnHeaders(ta.value);
        if (parsed) window.__jcPgnHeaders = parsed;
      });
      setTimeout(applyPgnElosToBoard, 350);
    } else if (/New Game|Start Game/i.test(t)) {
      window.__jcPgnHeaders = null;
    }
  }, true);

  setInterval(function () {
    scanAnalysisMoveForSound();
    if (window.__jcPgnHeaders) applyPgnElosToBoard();
  }, 350);
})();


// --- D. Eval Bar ON/OFF Toggle + Dynamic Board Auto-Resize Sync ---
(function () {
  if (window.__jcEvalToggleV2) return;
  window.__jcEvalToggleV2 = true;

  function resizeBoardNow() {
    try {
      if (typeof board !== "undefined" && board && typeof board.resize === "function") {
        board.resize();
      }
    } catch (e) {}
  }

  function applyEvalVisibility(show) {
    document.body.classList.toggle("jc-eval-hidden", !show);
    localStorage.setItem("jc_global_eval_bar", show ? "on" : "off");
    var btn = document.getElementById("jc-eval-toggle-btn");
    if (btn) {
      btn.textContent = show ? "Eval: ON" : "Eval: OFF";
      btn.classList.toggle("is-on", show);
    }
    setTimeout(resizeBoardNow, 60);
    setTimeout(resizeBoardNow, 220);
  }

  function mountEvalToggleBtn() {
    if (document.getElementById("jc-eval-toggle-btn")) return;
    var header = document.querySelector("header, .top-bar, .navbar");
    if (!header) return;
    var btn = document.createElement("button");
    btn.id = "jc-eval-toggle-btn";
    btn.type = "button";
    var saved = localStorage.getItem("jc_global_eval_bar") !== "off";
    btn.textContent = saved ? "Eval: ON" : "Eval: OFF";
    btn.classList.toggle("is-on", saved);
    btn.onclick = function () {
      var currentlyHidden = document.body.classList.contains("jc-eval-hidden");
      applyEvalVisibility(currentlyHidden);
    };
    header.appendChild(btn);
    applyEvalVisibility(saved);
  }

  // Sync with Puzzles "Eval Bar" checkbox if user clicks it
  document.addEventListener("change", function (e) {
    var inp = e.target;
    if (!inp || inp.type !== "checkbox") return;
    var parentTxt = (inp.parentElement && inp.parentElement.textContent) || "";
    if (/Eval Bar/i.test(parentTxt)) {
      applyEvalVisibility(!!inp.checked);
    }
  }, true);

  // Also detect if Puzzles panel itself hides #eval-bar
  setInterval(function () {
    mountEvalToggleBtn();
    var bar = document.getElementById("eval-bar-container") || document.getElementById("eval-bar");
    if (bar && !document.body.classList.contains("jc-eval-hidden")) {
      if (bar.style.display === "none") {
        document.body.classList.add("jc-eval-hidden");
        setTimeout(resizeBoardNow, 60);
      }
    }
  }, 600);
})();


// --- E. Chessis Mobile Horizontal Eval + Engine/Coach/Opening Dock ---
(function () {
  if (window.__jcChessisDockV4) return;
  window.__jcChessisDockV4 = true;

  var _mode = localStorage.getItem("jc_dock_mode") || "engine"; // engine | coach | opening
  var _lastFen = "";
  var _lastReasoning = null;
  var _fetchTimer = null;

  function findWhitePlayerAnchor() {
    var boardEl = document.getElementById("myBoard") || document.querySelector(".board-b72b1");
    var boardBottom = boardEl ? boardEl.getBoundingClientRect().bottom : 0;
    var nodes = document.querySelectorAll("div");
    var best = null;
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!el.offsetParent || el.id === "jc-chessis-dock") continue;
      var r = el.getBoundingClientRect();
      if (r.top >= boardBottom - 10 && r.height >= 28 && r.height <= 90) {
        var tx = (el.textContent || "").trim();
        if (/White/i.test(tx) && (/ELO/i.test(tx) || /\d{2}:\d{2}/.test(tx))) {
          best = el;
          break;
        }
      }
    }
    if (best) return best;
    return boardEl ? (boardEl.parentElement || boardEl) : null;
  }

  function readOpeningName() {
    var nodes = document.querySelectorAll("div, span, button");
    for (var i = 0; i < nodes.length; i++) {
      if (!nodes[i].offsetParent || nodes[i].children.length > 2) continue;
      var tx = (nodes[i].textContent || "").trim();
      if (/^[A-E]\d{2}:\s+/.test(tx)) return tx.replace(/\s*>\s*$/, "");
    }
    return "Only in book positions";
  }

  function renderDockInfo() {
    var infoEl = document.getElementById("jc-dock-info");
    var modeBtn = document.getElementById("jc-mode-btn");
    if (!infoEl || !modeBtn) return;

    var icons = { engine: "⚡ Engine ▾", coach: "💬 Coach ▾", opening: "📖 Book ▾" };
    modeBtn.textContent = icons[_mode] || "⚡ Engine ▾";

    document.querySelectorAll(".jc-mode-opt").forEach(function (b) {
      b.classList.toggle("active", b.getAttribute("data-mode") === _mode);
    });

    if (_mode === "opening") {
      infoEl.innerHTML = '<span class="jc-badge">Opening</span>' + readOpeningName();
      return;
    }

    if (_lastReasoning && _lastReasoning.ok) {
      if (_mode === "coach") {
        infoEl.innerHTML = '<span class="jc-badge">★ ' + (_lastReasoning.motif || "Coach") + '</span>' + (_lastReasoning.summary || "");
      } else {
        var ev = _lastReasoning.eval || "0.0";
        var pv = _lastReasoning.pv_line || "Analyzing...";
        infoEl.innerHTML = '<span class="jc-badge">' + ev + '</span>' + pv;
      }
    } else {
      infoEl.innerHTML = '<span class="jc-badge">' + (_mode === "coach" ? "Coach" : "Engine") + '</span>Ready — play a move to see line';
    }
  }

  function syncHorizontalEval() {
    var fillSrc = document.getElementById("eval-fill");
    var topTxt = document.getElementById("eval-text-top");
    var botTxt = document.getElementById("eval-text-bottom");
    var hFill = document.getElementById("jc-h-eval-fill");
    var hLbl = document.getElementById("jc-h-eval-label");
    var eyeBtn = document.getElementById("jc-dock-eye");

    var isHidden = document.body.classList.contains("jc-eval-hidden");
    if (eyeBtn) {
      eyeBtn.textContent = isHidden ? "Eval OFF" : "Eval ON";
      eyeBtn.classList.toggle("is-off", isHidden);
    }

    if (!hFill || !hLbl) return;
    var pct = 50;
    if (fillSrc && fillSrc.style.height) {
      var parsed = parseFloat(fillSrc.style.height);
      if (!isNaN(parsed)) pct = Math.max(4, Math.min(96, parsed));
    }
    hFill.style.width = pct + "%";

    var tVal = ((botTxt && botTxt.textContent) || (topTxt && topTxt.textContent) || "0.0").trim();
    if (_lastReasoning && _lastReasoning.ok && _lastReasoning.is_checkmate) {
      hLbl.textContent = _lastReasoning.summary.split("!")[0] + "!";
    } else if (/^[+-]?M\d+/i.test(tVal)) {
      var mNum = tVal.replace(/[^\d]/g, "");
      hLbl.textContent = (pct >= 50 ? "White" : "Black") + " mates in " + (mNum || "1");
    } else {
      hLbl.textContent = tVal || "0.0";
    }
  }

  function fetchReasoningForFen(fen) {
    clearTimeout(_fetchTimer);
    _fetchTimer = setTimeout(function () {
      fetch("/api/puzzles/engine_reasoning", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fen: fen })
      })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d && d.ok) {
          _lastReasoning = d;
          renderDockInfo();
          syncHorizontalEval();
        }
      })
      .catch(function () {});
    }, 420);
  }

  function mountDock() {
    if (document.getElementById("jc-chessis-dock")) return;
    var anchor = findWhitePlayerAnchor();
    if (!anchor || !anchor.parentNode) return;

    var dock = document.createElement("div");
    dock.id = "jc-chessis-dock";
    dock.innerHTML =
      '<div class="jc-dock-row">' +
        '<button id="jc-mode-btn" type="button">⚡ Engine ▾</button>' +
        '<div id="jc-h-eval-track"><div id="jc-h-eval-fill"></div><div id="jc-h-eval-label">0.0</div></div>' +
        '<button id="jc-dock-eye" type="button">Eval ON</button>' +
      '</div>' +
      '<div id="jc-dock-info"></div>' +
      '<div id="jc-mode-menu">' +
        '<button type="button" class="jc-mode-opt" data-mode="engine"><div>Engine lines<small>Live Stockfish PV &amp; eval</small></div><span>⚡</span></button>' +
        '<button type="button" class="jc-mode-opt" data-mode="coach"><div>Coach<small>Best move &amp; mate explanation</small></div><span>💬</span></button>' +
        '<button type="button" class="jc-mode-opt" data-mode="opening"><div>Opening<small>Book name &amp; variation</small></div><span>📖</span></button>' +
      '</div>';

    anchor.parentNode.insertBefore(dock, anchor.nextSibling);

    var menu = document.getElementById("jc-mode-menu");
    document.getElementById("jc-mode-btn").onclick = function (e) {
      e.stopPropagation();
      menu.style.display = (menu.style.display === "block") ? "none" : "block";
    };
    document.addEventListener("click", function () { menu.style.display = "none"; });

    dock.querySelectorAll(".jc-mode-opt").forEach(function (btn) {
      btn.onclick = function (e) {
        e.stopPropagation();
        _mode = btn.getAttribute("data-mode");
        localStorage.setItem("jc_dock_mode", _mode);
        menu.style.display = "none";
        renderDockInfo();
      };
    });

    document.getElementById("jc-dock-eye").onclick = function () {
      var hidden = document.body.classList.contains("jc-eval-hidden");
      document.body.classList.toggle("jc-eval-hidden", !hidden);
      localStorage.setItem("jc_global_eval_bar", hidden ? "on" : "off");
      syncHorizontalEval();
    };

    renderDockInfo();
    syncHorizontalEval();
  }

  setInterval(function () {
    mountDock();
    syncHorizontalEval();
    try {
      if (window.innerWidth <= 768 && typeof game !== "undefined" && game && typeof game.fen === "function") {
        var f = game.fen();
        if (f && f !== _lastFen) {
          _lastFen = f;
          if (_mode !== "opening") fetchReasoningForFen(f);
          else renderDockInfo();
        }
      }
    } catch (e) {}
  }, 400);
})();
