/* JOHNNY_CLASSIC_CHESSCOM_POLISH_JS v6 */
(function () {
  if (window.__johnnyClassicV6) return;
  window.__johnnyClassicV6 = true;

  var NEO_PIECES_READY = true;
  var VALID_PIECE = /\b([wb][KQRBNP])\.(png|svg)/i;

  // --- A. Apply Offline Neo-Style HD SVG Pieces to Board & Dragged Pieces ---
  function upgradePiecesToClassicNeo() {
    if (!NEO_PIECES_READY) return;
    try {
      var imgs = document.querySelectorAll('#myBoard img, img.piece-417db');
      for (var i = 0; i < imgs.length; i++) {
        var img = imgs[i];
        var src = img.getAttribute("src") || "";
        if (!src || src.indexOf("/static/pieces/classic_neo/") !== -1) continue;
        var m = src.match(VALID_PIECE);
        if (m) {
          var code = m[1][0].toLowerCase() + m[1][1].toUpperCase();
          img.setAttribute("src", "/static/pieces/classic_neo/" + code + ".svg");
        }
      }
    } catch (e) {}
  }

  // Observe DOM so newly dropped/moved/promoted pieces immediately use Neo HD SVGs
  try {
    var obs = new MutationObserver(function () { upgradePiecesToClassicNeo(); });
    obs.observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ["src"] });
  } catch (e) {}

  // --- B. Edge-to-Edge Mobile Unlock + Desktop Puzzles Layout Cleanup ---
  function fixBoardAndDesktopLayout() {
    try {
      var mb = document.getElementById("myBoard");
      if (mb && window.innerWidth <= 768) {
        var p = mb.parentElement;
        while (p && p.tagName !== "BODY") {
          p.style.paddingLeft = "0px";
          p.style.paddingRight = "0px";
          p.style.marginLeft = "0px";
          p.style.marginRight = "0px";
          p.style.maxWidth = "100vw";
          p = p.parentElement;
        }
        mb.style.width = "100vw";
        mb.style.maxWidth = "100vw";
        mb.style.margin = "0";
      } else if (mb) {
        mb.style.width = "";
        mb.style.maxWidth = "";
        mb.style.margin = "";

        // Desktop: fix giant vertical gap above chessboard when Puzzles panel is open
        var p2 = mb.parentElement;
        for (var k = 0; k < 4 && p2 && p2.tagName !== "BODY"; k++) {
          var cs = getComputedStyle(p2);
          if (cs.display === "flex" && cs.flexDirection === "column" && (cs.justifyContent === "center" || cs.justifyContent === "space-between")) {
            p2.style.justifyContent = "flex-start";
          }
          p2 = p2.parentElement;
        }
      }

      // Vertically center the Puzzles header row & its 📜 ⚙️ X buttons cleanly
      var divs = document.querySelectorAll("div");
      for (var i = 0; i < divs.length; i++) {
        var d = divs[i];
        if (!d.offsetParent || d.offsetHeight > 110 || d.offsetHeight < 24) continue;
        var tx = d.textContent || "";
        if (tx.indexOf("Puzzles") !== -1 && tx.indexOf("🏆") !== -1) {
          d.style.alignItems = "center";
          d.querySelectorAll("button").forEach(function (b) {
            b.style.alignSelf = "center";
            b.style.marginTop = "0";
            b.style.marginBottom = "0";
          });
          break;
        }
      }

      if (typeof board !== "undefined" && board && typeof board.resize === "function") {
        board.resize();
      }
      upgradePiecesToClassicNeo();
    } catch (e) {}
  }

  window.addEventListener("load", function () {
    setTimeout(fixBoardAndDesktopLayout, 150);
    setTimeout(fixBoardAndDesktopLayout, 650);
  });
  window.addEventListener("resize", function () {
    clearTimeout(window.__jcResT);
    window.__jcResT = setTimeout(fixBoardAndDesktopLayout, 120);
  });

  // --- C. Rock-Solid Eval ON/OFF Toggle ---
  function getVerticalBarEl() {
    return document.getElementById("eval-bar-container") || document.getElementById("eval-bar");
  }

  function applyEvalVisibility(show, fromTactics) {
    document.body.classList.toggle("jc-eval-hidden", !show);
    if (!fromTactics) localStorage.setItem("jc_global_eval_bar", show ? "on" : "off");
    var btn = document.getElementById("jc-eval-toggle-btn");
    if (btn) {
      btn.textContent = show ? "Eval: ON" : "Eval: OFF";
      btn.classList.toggle("is-on", show);
    }
    var vBar = getVerticalBarEl();
    if (vBar && window.innerWidth > 768) {
      vBar.style.display = show ? "flex" : "none";
    }
    setTimeout(fixBoardAndDesktopLayout, 60);
  }

  function mountHeaderEvalBtn() {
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
      var nowShow = document.body.classList.contains("jc-eval-hidden");
      applyEvalVisibility(nowShow, false);
      document.querySelectorAll('input[type="checkbox"]').forEach(function (cb) {
        var box = cb.closest("label, div");
        var par = box && box.parentElement;
        var txt = ((box && box.textContent) || "") + " " + ((par && par.textContent) || "");
        if (/Eval\s*Bar/i.test(txt) && txt.length < 40 && cb.checked !== nowShow) cb.click();
      });
    };
    header.appendChild(btn);
    applyEvalVisibility(saved, false);
  }

  document.addEventListener("change", function (e) {
    var inp = e.target;
    if (!inp || inp.type !== "checkbox") return;
    var node = inp;
    for (var i = 0; i < 3 && node; i++) {
      var t = (node.textContent || "").trim();
      if (/Eval\s*Bar/i.test(t) && t.length < 45) {
        applyEvalVisibility(!!inp.checked, true);
        break;
      }
      node = node.parentElement;
    }
  }, true);

  // --- D. Pure Classic Horizontal Black/White Eval Bar below White Player (Mobile Only) ---
  function findMobileEvalAnchor() {
    var boardEl = document.getElementById("myBoard");
    var boardBottom = boardEl ? boardEl.getBoundingClientRect().bottom : 0;
    var divs = document.querySelectorAll("div");
    for (var i = 0; i < divs.length; i++) {
      var el = divs[i];
      if (!el.offsetParent || el.id === "jc-mobile-eval-wrap") continue;
      var r = el.getBoundingClientRect();
      if (r.top >= boardBottom - 10 && r.height >= 26 && r.height <= 90) {
        var tx = (el.textContent || "").trim();
        if (/White/i.test(tx) && (/ELO/i.test(tx) || /\d{2}:\d{2}/.test(tx))) return el;
      }
    }
    return boardEl ? (boardEl.parentElement || boardEl) : null;
  }

  function mountPureMobileEvalBar() {
    if (document.getElementById("jc-mobile-eval-wrap")) return;
    var anchor = findMobileEvalAnchor();
    if (!anchor || !anchor.parentNode) return;
    var wrap = document.createElement("div");
    wrap.id = "jc-mobile-eval-wrap";
    wrap.innerHTML =
      '<div id="jc-h-eval-track">' +
        '<div id="jc-h-eval-fill"></div>' +
        '<span id="jc-h-eval-left">0.0</span>' +
        '<span id="jc-h-eval-right"></span>' +
      '</div>';
    anchor.parentNode.insertBefore(wrap, anchor.nextSibling);
  }

  function syncHorizontalEvalBar() {
    var fillSrc = document.getElementById("eval-fill");
    var topTxt = document.getElementById("eval-text-top");
    var botTxt = document.getElementById("eval-text-bottom");
    var hFill = document.getElementById("jc-h-eval-fill");
    var hLeft = document.getElementById("jc-h-eval-left");
    var hRight = document.getElementById("jc-h-eval-right");
    if (!hFill || !hLeft || !hRight) return;

    var pct = 50;
    if (fillSrc && fillSrc.style.height) {
      var parsed = parseFloat(fillSrc.style.height);
      if (!isNaN(parsed)) pct = Math.max(3, Math.min(97, parsed));
    }
    hFill.style.width = pct + "%";

    var scoreTxt = ((botTxt && botTxt.textContent) || (topTxt && topTxt.textContent) || "0.0").trim();
    if (pct >= 50) {
      hLeft.textContent = scoreTxt || "0.0";
      hRight.textContent = "";
    } else {
      hLeft.textContent = "";
      hRight.textContent = scoreTxt || "0.0";
    }
  }

  // --- E. Analysis / Replay Sounds (Castle, Check, Checkmate, Capture) ---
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
      playWoodTap(0.00, 185, 0.45);
      playWoodTap(0.095, 145, 0.48);
    } else if (kind === "check") {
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
    } else if (kind === "checkmate") {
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
    } else if (kind === "capture") {
      playWoodTap(0.00, 135, 0.55);
    }
  }

  var _lastMoveBanner = "";
  function scanAnalysisMoveForSound() {
    var nodes = document.querySelectorAll("div, span, p");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!el.offsetParent || el.children.length > 3) continue;
      var tx = (el.textContent || "").trim();
      var m = tx.match(/^Move\s+\d+:\s*([A-Za-z0-9+=#-]+)/);
      if (m) {
        if (tx === _lastMoveBanner) return;
        _lastMoveBanner = tx;
        var san = m[1];
        if (san.indexOf("#") !== -1 || /Checkmate/i.test(tx)) playAnalysisCue("checkmate");
        else if (san.indexOf("+") !== -1) playAnalysisCue("check");
        else if (/^O-O(-O)?/.test(san)) playAnalysisCue("castle");
        else if (san.indexOf("x") !== -1) playAnalysisCue("capture");
        return;
      }
    }
  }

  // --- F. PGN Header [WhiteElo] & [BlackElo] Display ---
  window.__jcPgnHeaders = null;
  function parsePgnHeaders(pgnText) {
    if (!pgnText || pgnText.indexOf("[") === -1) return null;
    function grab(tag) {
      var m = pgnText.match(new RegExp('\\[' + tag + '\\s+"([^"]+)"\\]', "i"));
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
      if (h.blackElo && h.black && tx.indexOf(h.black) !== -1 && tx.length < 70) {
        el.querySelectorAll("span, div, strong").forEach(function (ch) {
          if (ch.children.length > 0) return;
          var ct = (ch.textContent || "").trim();
          if (/^\d{3,4}(\s*ELO)?$/i.test(ct)) {
            ch.textContent = /ELO/i.test(ct) ? (h.blackElo + " ELO") : h.blackElo;
          }
        });
      }
      if (h.whiteElo && h.white && tx.indexOf(h.white) !== -1 && tx.length < 70) {
        el.querySelectorAll("span, div, strong").forEach(function (ch) {
          if (ch.children.length > 0) return;
          var ct = (ch.textContent || "").trim();
          if (/^\d{3,4}(\s*ELO)?$/i.test(ct)) {
            ch.textContent = /ELO/i.test(ct) ? (h.whiteElo + " ELO") : h.whiteElo;
          }
        });
      }
    }
  }

  document.addEventListener("click", function (e) {
    var btn = e.target && e.target.closest("button");
    if (!btn) return;
    var t = (btn.textContent || "").trim();
    if (t === ">" || t === "<" || t === ">|" || t === "|<" || t === "Play") {
      setTimeout(scanAnalysisMoveForSound, 60);
      setTimeout(scanAnalysisMoveForSound, 180);
    } else if (/Analyze PGN|Load PGN/i.test(t)) {
      document.querySelectorAll("textarea").forEach(function (ta) {
        var parsed = parsePgnHeaders(ta.value);
        if (parsed) window.__jcPgnHeaders = parsed;
      });
      setTimeout(applyPgnElosToBoard, 350);
    } else if (/New Game|Start Game/i.test(t)) {
      window.__jcPgnHeaders = null;
    }
  }, true);

  // --- G. Keep #j-inline-puzzle-counter ALWAYS in the Board Column (NEVER inside Move History sidebar!) ---
  function keepPuzzleHudInBoardColumn() {
    var hud = document.getElementById("j-inline-puzzle-counter");
    if (!hud || hud.style.display === "none") return;
    var parText = (hud.parentElement && hud.parentElement.textContent) || "";
    if (parText.indexOf("MOVE HISTORY") !== -1) {
      // Relocate cleanly directly below the Puzzles header panel (in board column)
      var mb = document.getElementById("myBoard");
      var boardBox = mb && (mb.closest(".board-wrapper, #board-wrapper") || mb.parentElement);
      if (boardBox && boardBox.parentNode) {
        boardBox.parentNode.insertBefore(hud, boardBox);
      }
    }
  }

  var _lastTacticsEvalPref = localStorage.getItem("jc_tactics_eval_bar");
  setInterval(function () {
    mountHeaderEvalBtn();
    mountPureMobileEvalBar();
    syncHorizontalEvalBar();
    scanAnalysisMoveForSound();
    upgradePiecesToClassicNeo();
    keepPuzzleHudInBoardColumn();
    if (window.__jcPgnHeaders) applyPgnElosToBoard();

    var curPref = localStorage.getItem("jc_tactics_eval_bar");
    if (curPref !== _lastTacticsEvalPref) {
      _lastTacticsEvalPref = curPref;
      applyEvalVisibility(curPref === "on", true);
    }
  }, 350);
})();
