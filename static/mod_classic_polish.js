/* JOHNNY_CLASSIC_CHESSCOM_POLISH_JS v7 */
(function () {
  if (window.__johnnyClassicV7) return;
  window.__johnnyClassicV7 = true;

  var NEO_PIECES_READY = true;
  var VALID_CODE = /^[wb][KQRBNP]$/;

  // --- A. Proper "Neo Classic (Offline)" Option in Piece Style Dropdown (Zero Hijacking!) ---
  function findPieceStyleSelect() {
    var sels = document.querySelectorAll("select");
    for (var i = 0; i < sels.length; i++) {
      var opts = sels[i].options;
      for (var j = 0; j < opts.length; j++) {
        var t = (opts[j].textContent || "").trim();
        if (t === "Merida" || t === "Chessis" || t === "Classic (Offline)") {
          return sels[i];
        }
      }
    }
    return null;
  }

  function isNeoSelected() {
    return NEO_PIECES_READY && localStorage.getItem("jc_use_neo_offline") === "1";
  }

  function applyNeoIfSelected() {
    if (!isNeoSelected()) return;
    try {
      var imgs = document.querySelectorAll("img.piece-417db");
      for (var i = 0; i < imgs.length; i++) {
        var img = imgs[i];
        var code = img.getAttribute("data-piece") || "";
        if (!VALID_CODE.test(code)) continue;
        var target = "/static/pieces/classic_neo/" + code + ".svg";
        if (img.getAttribute("src") !== target) {
          img.setAttribute("src", target);
        }
      }
    } catch (e) {}
  }

  function mountNeoOptionInDropdown() {
    if (!NEO_PIECES_READY) return;
    var sel = findPieceStyleSelect();
    if (!sel) return;

    if (!sel.querySelector('option[value="classic_neo"]')) {
      var opt = document.createElement("option");
      opt.value = "classic_neo";
      opt.textContent = "Neo Classic (Offline)";
      sel.insertBefore(opt, sel.firstChild);
    }

    if (!sel.__jcNeoBound) {
      sel.__jcNeoBound = true;
      if (isNeoSelected()) {
        sel.value = "classic_neo";
      }
      sel.addEventListener("change", function () {
        if (sel.value === "classic_neo") {
          localStorage.setItem("jc_use_neo_offline", "1");
          setTimeout(applyNeoIfSelected, 40);
        } else {
          localStorage.setItem("jc_use_neo_offline", "0");
        }
      });
    }
  }

  // Fallback ONLY when an online piece style fails to load (e.g., offline or 429) — never hijacks working styles
  window.addEventListener("error", function (e) {
    var img = e.target;
    if (!img || img.tagName !== "IMG" || !img.classList.contains("piece-417db")) return;
    if (img.dataset.jcFallbackDone || !NEO_PIECES_READY) return;
    var code = img.getAttribute("data-piece") || "";
    if (VALID_CODE.test(code)) {
      img.dataset.jcFallbackDone = "1";
      img.setAttribute("src", "/static/pieces/classic_neo/" + code + ".svg");
    }
  }, true);

  // Scoped observer: runs ONLY when user explicitly chose "Neo Classic (Offline)"
  try {
    var obs = new MutationObserver(function () {
      if (isNeoSelected()) applyNeoIfSelected();
    });
    obs.observe(document.documentElement, { childList: true, subtree: true });
  } catch (e) {}

  // --- B. Eval ON/OFF Toggle ---
  function getVerticalBarEl() {
    return document.getElementById("eval-bar-container") || document.getElementById("eval-bar");
  }

  function safeBoardResize() {
    try {
      if (typeof board !== "undefined" && board && typeof board.resize === "function") {
        board.resize();
      }
      if (isNeoSelected()) applyNeoIfSelected();
    } catch (e) {}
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
    setTimeout(safeBoardResize, 60);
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

  // --- C. Pure Classic Horizontal Black/White Eval Bar below White Player (Mobile Only) ---
  function findMobileEvalAnchor() {
    var boardEl = document.querySelector(".board-b72b1");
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
    if (window.__jcEvalSpringActive) return;
    if (document.body && (document.body.classList.contains("jc-tactics-active") || document.body.classList.contains("jc-daily-mode") || document.body.classList.contains("jc-mygame-active"))) {
      if (!document.body.classList.contains("jc-tactics-show-eval")) return;
    }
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

    var scoreTxt = ((botTxt && botTxt.textContent) || (topTxt && topTxt.textContent) || "0.0").replace(/\s*\(depth:\s*\d+\)/gi, "").trim();
    if (pct >= 50) {
      hLeft.textContent = scoreTxt || "0.0";
      hRight.textContent = "";
    } else {
      hLeft.textContent = "";
      hRight.textContent = scoreTxt || "0.0";
    }
  }

  // --- D. Analysis / Replay Sounds (Castle, Check, Checkmate, Capture) ---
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

  // --- E. PGN Header [WhiteElo] & [BlackElo] Display ---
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
    if (/Save & Apply/i.test(t)) {
      var sel = findPieceStyleSelect();
      if (sel) {
        localStorage.setItem("jc_use_neo_offline", sel.value === "classic_neo" ? "1" : "0");
      }
      setTimeout(applyNeoIfSelected, 80);
      setTimeout(applyNeoIfSelected, 300);
    } else if (t === ">" || t === "<" || t === ">|" || t === "|<" || t === "Play") {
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

  var _lastTacticsEvalPref = localStorage.getItem("jc_tactics_eval_bar");
  setInterval(function () {
    mountHeaderEvalBtn();
    mountNeoOptionInDropdown();
    mountPureMobileEvalBar();
    syncHorizontalEvalBar();
    scanAnalysisMoveForSound();
    if (isNeoSelected()) applyNeoIfSelected();
    if (window.__jcPgnHeaders) applyPgnElosToBoard();

    var curPref = localStorage.getItem("jc_tactics_eval_bar");
    if (curPref !== _lastTacticsEvalPref) {
      _lastTacticsEvalPref = curPref;
      if (document.body && document.body.classList.contains("jc-tactics-active")) {
        document.body.classList.toggle("jc-tactics-show-eval", curPref === "on");
      }
    }
  }, 1200);

  window.addEventListener("load", function () {
    setTimeout(function () {
      mountNeoOptionInDropdown();
      if (isNeoSelected()) applyNeoIfSelected();
    }, 250);
  });
})();

// --- F. Official Chess.com Pieces & Boards + Distinct Offline Styles (v9) ---
(function () {
  if (window.__jcAssetLoaderV9) return;
  window.__jcAssetLoaderV9 = true;

  var CATALOG = {"pieces": [], "boards": []};
  fetch("/static/chesscom_assets_catalog.json?v=9")
    .then(function (r) { return r.json(); })
    .then(function (d) {
      if (d && Array.isArray(d.pieces)) CATALOG.pieces = d.pieces;
      if (d && Array.isArray(d.boards)) CATALOG.boards = d.boards;
      bindDropdowns();
      applySelectedAssets();
    })
    .catch(function () {});

  var ALT_TO_CODE = {
    K: "wK", Q: "wQ", R: "wR", B: "wB", N: "wN", P: "wP",
    k: "bK", q: "bQ", r: "bR", b: "bB", n: "bN", p: "bP"
  };

  function getPieceCodeFromImg(img) {
    var dp = (img.getAttribute("data-piece") || "").trim();
    if (/^[wb][KQRBNP]$/.test(dp)) return dp;
    var src = img.getAttribute("src") || "";
    var m = src.match(/\/([wb][kqrbnp])(?:\.(?:png|svg|webp))?(?:\?|$)/i);
    if (m) return m[1][0].toLowerCase() + m[1][1].toUpperCase();
    var alt = (img.getAttribute("alt") || "").trim();
    if (ALT_TO_CODE[alt]) return ALT_TO_CODE[alt];
    return "";
  }

  function styleToFolderAndExt(val) {
    var s = (val || "").trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
    if (!s || /blindfold/i.test(s) || s === "classic_offline" || s === "offline_classic" || s === "classic") {
      return null;
    }
    if (s.indexOf("chesscom_") === 0) {
      return { folder: s, ext: ".png" };
    }
    var map = {
      classic_neo: "classic_neo",
      chessis: "chessis",
      cburnett: "cburnett",
      merida: "merida",
      "3d_staunton": "3d_staunton",
      alfonso: "alfonso",
      alpha: "alpha",
      chesscases: "chesscases",
      chessnut: "chessnut",
      companion: "companion",
      cute: "cute",
      fantasy: "fantasy",
      kosal: "kosal",
      leipzig: "leipzig",
      pirat: "pirat",
      regular: "regular"
    };
    return { folder: map[s] || "chesscom_neo", ext: ".svg" };
  }

  function findDropdowns() {
    var pieceSel = null, boardSel = null;
    var sels = document.querySelectorAll("select");
    for (var i = 0; i < sels.length; i++) {
      var opts = Array.prototype.map.call(sels[i].options, function (o) { return (o.textContent || "").trim(); });
      if (opts.indexOf("Merida") !== -1 || opts.indexOf("Chessis") !== -1 || opts.indexOf("Classic (Offline)") !== -1) {
        pieceSel = sels[i];
      } else if (opts.indexOf("Classic Green") !== -1 || opts.some(function (t) { return /Walnut|Icy Sea|Tournament|Green/i.test(t); })) {
        boardSel = sels[i];
      }
    }
    return { pieceSel: pieceSel, boardSel: boardSel };
  }

  function bindDropdowns() {
    var dd = findDropdowns();

    // 1. Add Official Chess.com Piece Sets optgroup to Piece Style dropdown
    if (dd.pieceSel && CATALOG.pieces.length > 0 && !dd.pieceSel.querySelector('optgroup[data-jc="chesscom"]')) {
      var prev = dd.pieceSel.value;
      var grp = document.createElement("optgroup");
      grp.label = "★ Chess.com Official (Offline)";
      grp.setAttribute("data-jc", "chesscom");
      CATALOG.pieces.forEach(function (item) {
        var opt = document.createElement("option");
        opt.value = item.id;
        opt.textContent = item.label;
        grp.appendChild(opt);
      });
      dd.pieceSel.insertBefore(grp, dd.pieceSel.firstChild);
      var savedP = localStorage.getItem("jc_user_piece_style_v2") || localStorage.getItem("jc_last_piece_style") || "chesscom_neo";
      if (savedP === "neo") savedP = "chesscom_neo";
      if (savedP && dd.pieceSel.querySelector('option[value="' + savedP + '"]')) {
        dd.pieceSel.value = savedP;
        try {
          localStorage.setItem("saved_chess_piece_style", savedP);
          localStorage.setItem("jc_last_piece_style", savedP);
        } catch (e) {}
        if (window.ChessisState) window.ChessisState.pieceTheme = savedP;
        if (typeof window.renderBoard === "function") window.renderBoard();
      } else if (prev) {
        dd.pieceSel.value = prev;
      }
    }

    if (dd.pieceSel && !dd.pieceSel.__jcBoundV9) {
      dd.pieceSel.__jcBoundV9 = true;
      dd.pieceSel.addEventListener("change", function () {
        localStorage.setItem("jc_last_piece_style", dd.pieceSel.value); localStorage.setItem("saved_chess_piece_style", dd.pieceSel.value);
        setTimeout(applySelectedAssets, 50);
      });
    }

    // 2. Add Official Chess.com Board Textures optgroup to Board Theme dropdown
    if (dd.boardSel && CATALOG.boards.length > 0 && !dd.boardSel.querySelector('optgroup[data-jc="chesscom-boards"]')) {
      var prevB = dd.boardSel.value;
      var bgrp = document.createElement("optgroup");
      bgrp.label = "★ Chess.com Boards (Offline)";
      bgrp.setAttribute("data-jc", "chesscom-boards");
      CATALOG.boards.forEach(function (item) {
        var opt = document.createElement("option");
        opt.value = item.id;
        opt.textContent = item.label;
        bgrp.appendChild(opt);
      });
      dd.boardSel.insertBefore(bgrp, dd.boardSel.firstChild);
      var savedB = localStorage.getItem("jc_last_board_style");
      if (savedB && dd.boardSel.querySelector('option[value="' + savedB + '"]')) {
        dd.boardSel.value = savedB;
      } else if (prevB) {
        dd.boardSel.value = prevB;
      }
    }

    if (dd.boardSel && !dd.boardSel.__jcBoardBoundV9) {
      dd.boardSel.__jcBoardBoundV9 = true;
      dd.boardSel.addEventListener("change", function () {
        localStorage.setItem("jc_last_board_style", dd.boardSel.value);
        setTimeout(applySelectedBoardTexture, 50);
      });
    }
  }

  function applySelectedBoardTexture() {
    var dd = findDropdowns();
    var bVal = dd.boardSel ? dd.boardSel.value : (localStorage.getItem("jc_last_board_style") || "");
    var styleTag = document.getElementById("jc-chesscom-board-tex");
    if (!bVal || bVal.indexOf("chesscom_") !== 0) {
      if (styleTag) styleTag.remove();
      return;
    }
    var texUrl = "/static/boards/" + bVal + ".png";
    if (!styleTag) {
      styleTag = document.createElement("style");
      styleTag.id = "jc-chesscom-board-tex";
      document.head.appendChild(styleTag);
    }
    styleTag.textContent =
      '#myBoard .board-b72b1 {' +
      '  background-image: url("' + texUrl + '") !important;' +
      '  background-size: 100% 100% !important;' +
      '  background-repeat: no-repeat !important;' +
      '}' +
      '#myBoard .white-1e1d7, #myBoard .black-3c85d {' +
      '  background-color: transparent !important;' +
      '}';
  }

  function applySelectedAssets() {
    applySelectedBoardTexture();
    var dd = findDropdowns();
    var val = dd.pieceSel ? dd.pieceSel.value : (localStorage.getItem("jc_last_piece_style") || "");
    var spec = styleToFolderAndExt(val);
    if (!spec) return;

    var imgs = document.querySelectorAll("img");
    for (var i = 0; i < imgs.length; i++) {
      var img = imgs[i];
      if (img.closest && img.closest('#jc-oa-overlay')) continue;
      var code = getPieceCodeFromImg(img);
      if (!code) continue;
      var src = img.getAttribute("src") || "";
      if (src.indexOf("data:image/") === 0 && spec.folder !== "classic_neo" && spec.folder.indexOf("chesscom_") !== 0) {
        continue;
      }
      var target = "/static/pieces/" + spec.folder + "/" + code + spec.ext;
      if (src !== target) {
        img.setAttribute("src", target);
      }
    }
  }

  // Fallback ONLY if an online asset ever fails to load
  window.addEventListener("error", function (e) {
    var img = e.target;
    if (!img || img.tagName !== "IMG" || img.dataset.jcFixedV9) return;
    var code = getPieceCodeFromImg(img);
    if (!code) return;
    img.dataset.jcFixedV9 = "1";
    img.setAttribute("src", "/static/pieces/chesscom_neo/" + code + ".png");
  }, true);

  document.addEventListener("click", function (e) {
    var btn = e.target && e.target.closest("button");
    if (!btn) return;
    if (/Save & Apply/i.test((btn.textContent || "").trim())) {
      var dd = findDropdowns();
      if (dd.pieceSel) localStorage.setItem("jc_last_piece_style", dd.pieceSel.value); localStorage.setItem("saved_chess_piece_style", dd.pieceSel.value);
      if (dd.boardSel) localStorage.setItem("jc_last_board_style", dd.boardSel.value);
      setTimeout(applySelectedAssets, 90);
      setTimeout(applySelectedAssets, 320);
    }
  }, true);

  setInterval(function () {
    bindDropdowns();
    applySelectedAssets();
  }, 1400);
})();


// --- G. Make Genuine Chess.com Neo the Default Piece Style ---
(function () {
  if (window.__jcDefaultNeoV10) return;
  window.__jcDefaultNeoV10 = true;
  var cur = localStorage.getItem("jc_last_piece_style");
  if (!cur || cur === "classic_neo" || cur === "Classic (Offline)" || cur === "classic_offline") {
    localStorage.setItem("jc_last_piece_style", "chesscom_neo");
  }
})();

// --- H. V13: True Performance Est. Rating/Accuracy + Auto-Ladder Matchmaking ---
(function () {
  if (window.__jcV13Loaded) return;
  window.__jcV13Loaded = true;

  // Complete ordered 34-bot ladder tiers so Auto-Mode can click the exact Tier Tab first
  var TIER_TABS = [
    { key: "Rookies",  lo: 400,  hi: 1000 },
    { key: "Club",     lo: 1050, hi: 1600 },
    { key: "Advanced", lo: 1650, hi: 1900 },
    { key: "Experts",  lo: 1950, hi: 2200 },
    { key: "Masters",  lo: 2300, hi: 3200 }
  ];

  function showToast(msg) {
    var old = document.getElementById("jc-automatch-toast");
    if (old) old.remove();
    var t = document.createElement("div");
    t.id = "jc-automatch-toast";
    t.textContent = msg;
    t.style.cssText =
      "position:fixed;top:54px;left:50%;transform:translateX(-50%);z-index:99999;" +
      "background:#262421;color:#a9d18e;border:1px solid #769656;border-radius:8px;" +
      "padding:7px 14px;font-size:12px;font-weight:700;box-shadow:0 6px 20px rgba(0,0,0,0.55);" +
      "white-space:nowrap;pointer-events:none;";
    document.body.appendChild(t);
    setTimeout(function () { if (t.parentNode) t.remove(); }, 3200);
  }

  // --- PART 1: STRICT PERFORMANCE-BASED ACCURACY & ESTIMATED RATING ---
  function computeTrueAccuracy(acpl, blunders, mistakes, misses, totalMoves) {
    var c = Math.max(0, Number(acpl) || 0);
    // Calibrated exponential curve: 10 CPL->94%, 30 CPL->82.5%, 63 CPL->66.6%, 120 CPL->45.9%
    var base = 103.1668 * Math.exp(-0.0062 * c) - 3.1668;
    var tm = Math.max(1, totalMoves || 1);
    var bRate = (blunders || 0) / tm;
    var mRate = ((mistakes || 0) + (misses || 0)) / tm;
    // Steep penalty for blunders/mistakes so blunder-heavy games NEVER get 84%
    var penalty = Math.min(40, bRate * 55 + mRate * 22);
    var acc = Math.max(5.0, Math.min(99.8, base - penalty));
    return Math.round(acc * 10) / 10;
  }

  function computePureEstRating(acc, acpl, blunders) {
    // Pure performance rating (ZERO bias from profile Elo!)
    // Higher accuracy & lower CPL ALWAYS produces higher Est. Rating
    var norm = Math.max(0, Math.min(1, acc / 100.0));
    var perf = 120 + Math.pow(norm, 2.05) * 2600;
    if (blunders >= 2 && acc < 70) perf = Math.min(perf, 1250);
    if (blunders >= 4) perf = Math.min(perf, 850);
    if (blunders >= 6) perf = Math.min(perf, 550);
    var rounded = Math.round(perf / 25) * 25;
    return Math.max(100, Math.min(2900, rounded));
  }

  function fixGameReportMetrics() {
    var tables = document.querySelectorAll("table");
    var metricTable = null, qualityTable = null;
    for (var i = 0; i < tables.length; i++) {
      if (!tables[i].offsetParent) continue;
      var txt = tables[i].textContent || "";
      if (txt.indexOf("Average CPL") !== -1 && txt.indexOf("Est. Rating") !== -1) metricTable = tables[i];
      if (txt.indexOf("Move Quality") !== -1 && txt.indexOf("Blunder") !== -1) qualityTable = tables[i];
    }
    if (!metricTable) return;

    // Read move quality counts for White (col 1) and Black (col 2)
    var qW = { total: 0, blunder: 0, mistake: 0, miss: 0 };
    var qB = { total: 0, blunder: 0, mistake: 0, miss: 0 };
    if (qualityTable) {
      qualityTable.querySelectorAll("tr").forEach(function (tr) {
        var tds = tr.querySelectorAll("td");
        if (tds.length < 3) return;
        var lbl = (tds[0].textContent || "").toLowerCase();
        var vw = parseInt(tds[1].textContent, 10) || 0;
        var vb = parseInt(tds[2].textContent, 10) || 0;
        qW.total += vw;
        qB.total += vb;
        if (lbl.indexOf("blunder") !== -1) { qW.blunder = vw; qB.blunder = vb; }
        else if (lbl.indexOf("mistake") !== -1) { qW.mistake = vw; qB.mistake = vb; }
        else if (lbl.indexOf("miss") !== -1) { qW.miss = vw; qB.miss = vb; }
      });
    }

    var accRow = null, cplRow = null, estRow = null;
    metricTable.querySelectorAll("tr").forEach(function (tr) {
      var tds = tr.querySelectorAll("td");
      if (tds.length < 3) return;
      var lbl = (tds[0].textContent || "").trim();
      if (/^Accuracy$/i.test(lbl)) accRow = tds;
      else if (/^Average CPL$/i.test(lbl)) cplRow = tds;
      else if (/^Est\.\s*Rating$/i.test(lbl)) estRow = tds;
    });

    if (!cplRow || !estRow || !accRow) return;
    var cplW = parseFloat(cplRow[1].textContent);
    var cplB = parseFloat(cplRow[2].textContent);
    if (isNaN(cplW) || isNaN(cplB)) return;

    var sig = cplW + "|" + cplB + "|" + qW.blunder + "|" + qB.blunder + "|" + qW.total + "|" + qB.total;
    if (metricTable.dataset.jcV13Sig === sig) return;
    metricTable.dataset.jcV13Sig = sig;

    var trueAccW = computeTrueAccuracy(cplW, qW.blunder, qW.mistake, qW.miss, qW.total);
    var trueAccB = computeTrueAccuracy(cplB, qB.blunder, qB.mistake, qB.miss, qB.total);
    var trueEstW = computePureEstRating(trueAccW, cplW, qW.blunder);
    var trueEstB = computePureEstRating(trueAccB, cplB, qB.blunder);

    accRow[1].textContent = trueAccW.toFixed(1) + "%";
    accRow[2].textContent = trueAccB.toFixed(1) + "%";
    estRow[1].textContent = String(trueEstW);
    estRow[2].textContent = String(trueEstB);

    // Also sync Coach Summary line at the bottom of the Game Report
    var container = metricTable.closest("div") && metricTable.closest("div").parentElement;
    if (container) {
      container.querySelectorAll("div, p, span").forEach(function (el) {
        if (el.children.length > 1) return;
        var tx = el.textContent || "";
        if (/Coach Summary:/i.test(tx) && /accuracy\s*\(Est\./i.test(tx)) {
          el.textContent = tx.replace(
            /\d+(?:\.\d+)?%\s*accuracy\s*\(Est\.\s*\d+/i,
            trueAccW.toFixed(1) + "% accuracy (Est. " + trueEstW
          );
        }
      });
    }
  }

  // --- PART 2 (V15): RATING-THRESHOLD AUTO-MATCHMAKING & ACCURATE ELO SYNC ---
  function getSpacedText(el) {
    if (!el) return "";
    var parts = [];
    try {
      var walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null, false);
      var n;
      while ((n = walk.nextNode())) {
        var s = (n.nodeValue || "").trim();
        if (s) parts.push(s);
      }
      return parts.join(" ").replace(/\s+/g, " ").trim();
    } catch (e) {
      return (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
    }
  }

  function stripEmojis(s) {
    return (s || "")
      .replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]/g, " ")
      .replace(/[^\w\s-]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function eloToModalTierKey(elo) {
    if (elo < 1000) return "beginner";
    if (elo < 1600) return "intermediate";
    if (elo < 2200) return "advanced";
    if (elo < 2400) return "master";
    return "grandmaster";
  }

  function pickTierTabForPlayerElo(playerElo) {
    if (playerElo <= 1000) return "Rookies";
    if (playerElo <= 1600) return "Club";
    if (playerElo <= 1900) return "Advanced";
    if (playerElo <= 2200) return "Experts";
    return "Masters";
  }

  function getCheckmateModal() {
    var divs = document.querySelectorAll("div");
    for (var i = 0; i < divs.length; i++) {
      var d = divs[i];
      if (!d.offsetParent) continue;
      var tx = d.textContent || "";
      if (tx.indexOf("New Match") !== -1 && tx.indexOf("Download Current Match PGN") !== -1 && d.offsetWidth > 240 && d.offsetWidth < 580) {
        return d;
      }
    }
    return null;
  }

  function getSetupModal() {
    var divs = document.querySelectorAll("div");
    for (var i = 0; i < divs.length; i++) {
      var d = divs[i];
      if (!d.offsetParent) continue;
      var tx = d.textContent || "";
      if (tx.indexOf("New Game Setup") !== -1 && tx.indexOf("Choose Chessis Bot") !== -1 && d.offsetWidth > 240 && d.offsetWidth < 640) {
        return d;
      }
    }
    return null;
  }

  function readLiveMatchInfo(modal) {
    var playerElo = null, oppName = "", oppElo = null;

    // 1. Read authoritative Player Elo & Opponent Elo directly from Checkmate modal first
    if (modal) {
      var mTxt = getSpacedText(modal);
      var mRat = mTxt.match(/Rating:\s*(\d{3,4})\s*ELO/i);
      if (mRat) playerElo = parseInt(mRat[1], 10);

      var mOpp = mTxt.match(/VS\s+([A-Za-zÀ-ÿ-]+)\s*\((\d{3,4})\s*ELO\)/i)
              || mTxt.match(/([A-Za-zÀ-ÿ-]+)\s*\((\d{3,4})\s*ELO\)\s+won/i);
      if (mOpp) {
        oppName = mOpp[1].trim();
        oppElo = parseInt(mOpp[2], 10);
      }
    }

    // 2. Fallback to live board player bars (White Player XXX ELO / Black BotName XXX)
    var nodes = document.querySelectorAll("div, span");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (el.children.length > 6) continue;
      var tx = getSpacedText(el);
      if (tx.length > 90) continue;

      if (!playerElo) {
        var mw = tx.match(/White\s+Player\s+(\d{3,4})\s*ELO/i);
        if (mw) playerElo = parseInt(mw[1], 10);
      }
      if (!oppElo) {
        var clean = stripEmojis(tx);
        var mb = clean.match(/Black\s+([A-Za-zÀ-ÿ-]+)\s+(?:\d{3,4}\s+ELO\s+)?(\d{3,4})\s+(?:AGGRESSIVE|DEFENSIVE|NATURAL|TACTICAL|POSITIONAL|BALANCED|SOLID|WILD|SHARP)/i);
        if (mb) {
          oppName = mb[1].trim();
          oppElo = parseInt(mb[2], 10);
        }
      }
    }

    if (!playerElo) playerElo = parseInt(localStorage.getItem("jc_main_player_elo") || "400", 10);
    else localStorage.setItem("jc_main_player_elo", String(playerElo));

    return { playerElo: playerElo, oppName: oppName, oppElo: oppElo };
  }

  function computeRealEloDelta(myElo, oppElo, score) {
    var K = myElo >= 2100 ? 16 : 24;
    var expected = 1.0 / (1.0 + Math.pow(10.0, (oppElo - myElo) / 400.0));
    var delta = Math.round(K * (score - expected));
    if (score === 1.0 && delta < 0) delta = 0;
    if (score === 0.0 && delta > 0) delta = 0;
    return delta;
  }

  function enhanceCheckmateModal() {
    var modal = getCheckmateModal();
    if (!modal) return;

    var info = readLiveMatchInfo(modal);
    var modalText = getSpacedText(modal);

    // 1. Fix clamped -8/+8 Elo ONLY when oppElo is genuinely known
    var playerWon = /Player won/i.test(modalText);
    var playerLost = /won by checkmate|won on time|Player resigned/i.test(modalText) && !playerWon;
    var isDraw = /Draw|Stalemate|Repetition/i.test(modalText);
    var score = playerWon ? 1.0 : (playerLost ? 0.0 : (isDraw ? 0.5 : null));

    var leaves = modal.querySelectorAll("div, span, strong");
    if (score !== null && info.oppElo) {
      for (var j = 0; j < leaves.length; j++) {
        var rEl = leaves[j];
        if (rEl.children.length > 0) continue;
        var rt = (rEl.textContent || "").trim();
        var rm = rt.match(/^Rating:\s*(\d{3,4})\s*ELO\s*\(([+-]?\d+)\)/i);
        if (rm && !rEl.dataset.jcTrueEloDone) {
          var shownAfter = parseInt(rm[1], 10);
          var oldDelta = parseInt(rm[2], 10);
          if (oldDelta !== -8) {
            rEl.dataset.jcTrueEloDone = "1";
            info.playerElo = shownAfter;
            localStorage.setItem("jc_main_player_elo", String(shownAfter));
            break;
          }
          var beforeElo = shownAfter - oldDelta;
          var trueDelta = computeRealEloDelta(beforeElo, info.oppElo, score);
          var trueAfter = Math.max(400, beforeElo + trueDelta);
          var signStr = trueDelta >= 0 ? ("+" + trueDelta) : String(trueDelta);
          rEl.textContent = "Rating: " + trueAfter + " ELO (" + signStr + ")";
          rEl.dataset.jcTrueEloDone = "1";
          info.playerElo = trueAfter;
          localStorage.setItem("jc_main_player_elo", String(trueAfter));
          break;
        }
      }
    }

    // 2. Sync Tier Dropdown to Player's REAL Elo
    var cb = modal.querySelector('input[type="checkbox"]');
    var sel = modal.querySelector("select");
    if (cb && sel && cb.checked && sel.dataset.jcSyncedElo !== String(info.playerElo)) {
      var wantTier = eloToModalTierKey(info.playerElo);
      for (var o = 0; o < sel.options.length; o++) {
        var ot = (sel.options[o].textContent || "").toLowerCase();
        if (ot.indexOf(wantTier) !== -1) {
          sel.selectedIndex = o;
          sel.dispatchEvent(new Event("change", { bubbles: true }));
          break;
        }
      }
      sel.dataset.jcSyncedElo = String(info.playerElo);
    }

    // 3. Display accurate "Player (XXX)" in VS card
    for (var i = 0; i < leaves.length; i++) {
      var el = leaves[i];
      if (el.children.length > 0) continue;
      var t = (el.textContent || "").trim();
      if (t === "Player" || /^Player\s*\(\d{3,4}\)$/.test(t)) {
        var wantP = "Player (" + info.playerElo + ")";
        if (t !== wantP) el.textContent = wantP;
      }
    }
  }

  // --- PART 3 (V17): BULLETPROOF TIER-SWITCH AUTO-MATCH ENGINE ---
  var TIER_SPECS = [
    { name: "Rookies",  lo: 400,  hi: 1000 },
    { name: "Club",     lo: 1050, hi: 1600 },
    { name: "Advanced", lo: 1650, hi: 1900 },
    { name: "Experts",  lo: 1950, hi: 2200 },
    { name: "Masters",  lo: 2300, hi: 3200 }
  ];

  function getTargetTierSpec(playerElo) {
    if (playerElo <= 1000) return TIER_SPECS[0];
    if (playerElo <= 1600) return TIER_SPECS[1];
    if (playerElo <= 1900) return TIER_SPECS[2];
    if (playerElo <= 2200) return TIER_SPECS[3];
    return TIER_SPECS[4];
  }

  function fireRealClick(el) {
    if (!el) return;
    try { el.click(); } catch (e) {}
    try {
      el.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, view: window }));
    } catch (e) {}
  }

  function clickTierTabInSetup(setupModal, tabName) {
    var want = tabName.toLowerCase();
    var all = setupModal.querySelectorAll("button, div, span, li, a");
    var matches = [];

    for (var i = 0; i < all.length; i++) {
      var el = all[i];
      if (!el.offsetParent) continue;
      var spaced = getSpacedText(el).toLowerCase();
      // Match ANY element starting with "rookies"/"club"/etc. (no hyphen regex that fails on en-dash!)
      if (spaced.indexOf(want) === 0 && spaced.length <= 32) {
        // Avoid matching the whole tab-bar container that includes multiple tier names
        var otherCount = 0;
        for (var k = 0; k < TIER_SPECS.length; k++) {
          var tn = TIER_SPECS[k].name.toLowerCase();
          if (tn !== want && spaced.indexOf(tn) !== -1) otherCount++;
        }
        if (otherCount === 0) {
          matches.push(el);
        }
      }
    }

    if (matches.length === 0) return false;

    // Sort smallest/tightest first, then click the element AND its clickable parent tab container
    matches.sort(function (a, b) { return a.innerHTML.length - b.innerHTML.length; });
    var target = matches[0];
    var clickable = target.closest("button, [onclick], [role='button']") || target;
    fireRealClick(clickable);
    if (clickable.parentElement && clickable.parentElement !== setupModal) {
      var pText = getSpacedText(clickable.parentElement).toLowerCase();
      if (pText.indexOf(want) === 0 && pText.length <= 32) {
        fireRealClick(clickable.parentElement);
      }
    }
    return true;
  }

  function findBotCardsInSetup(setupModal) {
    var byKey = {};
    var nodes = setupModal.querySelectorAll("div, button");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!el.offsetParent || el.querySelectorAll("div, button").length > 8) continue;
      var spaced = getSpacedText(el);
      if (spaced.length < 7 || spaced.length > 65) continue;
      if (spaced.indexOf("Tier:") !== -1 || spaced.indexOf("Bots)") !== -1 || spaced.indexOf("Bot ") !== -1) continue;

      var clean = stripEmojis(spaced);
      var m = clean.match(/^([A-Za-zÀ-ÿ-]+)\s+(Aggressive|Defensive|Natural|Tactical|Positional|Balanced|Solid|Wild|Sharp)\s+(\d{3,4})$/i);
      if (m) {
        var name = m[1];
        var elo = parseInt(m[3], 10);
        if (elo < 300 || elo > 3500) continue;
        var key = name.toLowerCase() + "_" + elo;
        if (!byKey[key] || el.innerHTML.length < byKey[key].el.innerHTML.length) {
          byKey[key] = { el: el, name: name, elo: elo };
        }
      }
    }
    return Object.keys(byKey).map(function (k) { return byKey[k]; }).sort(function (a, b) {
      return a.elo - b.elo;
    });
  }

  function clickPlayButtonInModal(setupModal, toastText) {
    var btns = setupModal.querySelectorAll("button");
    for (var b = 0; b < btns.length; b++) {
      var bt = (btns[b].textContent || "").trim();
      if (/^(Play|Start Match|Start Game)$/i.test(bt)) {
        fireRealClick(btns[b]);
        if (toastText) showToast(toastText);
        return true;
      }
    }
    return false;
  }

  function readAuthoritativePlayerElo(modal) {
    // 1. Live board White Player badge (e.g. "White Player 657 ELO") is updated directly by the app
    var nodes = document.querySelectorAll("div, span");
    for (var i = 0; i < nodes.length; i++) {
      if (nodes[i].children.length > 5) continue;
      var tx = getSpacedText(nodes[i]);
      if (tx.length > 75) continue;
      var mw = tx.match(/White\s+Player\s+(\d{3,4})\s*ELO/i);
      if (mw) return parseInt(mw[1], 10);
    }
    // 2. Fallback to Checkmate modal Rating text
    var info = readLiveMatchInfo(modal);
    return info.playerElo;
  }

  function runV17RatingAutoMatch(playerElo) {
    var tier = getTargetTierSpec(playerElo);
    var modalWait = 0;

    var poller = setInterval(function () {
      modalWait++;
      var setupModal = getSetupModal();
      if (!setupModal) {
        if (modalWait > 35) clearInterval(poller);
        return;
      }
      clearInterval(poller);

      setupModal.style.opacity = "0";
      setTimeout(function () { if (setupModal) setupModal.style.opacity = ""; }, 1600);

      // 1. Ensure Rated Match mode
      var sels = setupModal.querySelectorAll("select");
      for (var s = 0; s < sels.length; s++) {
        for (var o = 0; o < sels[s].options.length; o++) {
          if (/Player vs Bot.*Rated/i.test(sels[s].options[o].textContent || "")) {
            if (sels[s].selectedIndex !== o) {
              sels[s].selectedIndex = o;
              sels[s].dispatchEvent(new Event("change", { bubbles: true }));
            }
            break;
          }
        }
      }

      // 2. Switch to exact Tier Tab & STRICTLY verify cards belong to that tier (NEVER pick wrong tier!)
      clickTierTabInSetup(setupModal, tier.name);
      var tabRetries = 0;
      var tabWait = setInterval(function () {
        tabRetries++;
        var cards = findBotCardsInSetup(setupModal);
        var inTargetTier = cards.filter(function (c) {
          return c.elo >= tier.lo && c.elo <= tier.hi;
        });

        if (inTargetTier.length === 0) {
          if (tabRetries < 14) {
            clickTierTabInSetup(setupModal, tier.name);
            return;
          }
          // Safety stop: never start a wrong-tier bot if tab couldn't switch
          clearInterval(tabWait);
          setupModal.style.opacity = "";
          return;
        }

        clearInterval(tabWait);

        // Pick lowest bot in target tier with bot.elo >= playerElo (e.g. 657 -> Youssef 850!)
        var chosen = null;
        for (var c = 0; c < inTargetTier.length; c++) {
          if (inTargetTier[c].elo >= playerElo) {
            chosen = inTargetTier[c];
            break;
          }
        }
        if (!chosen) chosen = inTargetTier[inTargetTier.length - 1];

        var clickTarget = chosen.el.closest("button, [onclick]") || chosen.el;
        fireRealClick(clickTarget);

        setTimeout(function () {
          var toast = "🎯 Auto-Match (" + playerElo + " ELO): " + chosen.name + " (" + chosen.elo + " ELO)";
          clickPlayButtonInModal(setupModal, toast);
          setupModal.style.opacity = "";
        }, 120);
      }, 85);
    }, 55);
  }

  document.addEventListener("click", function (e) {
    var btn = e.target && e.target.closest("button");
    if (!btn) return;
    var label = (btn.textContent || "").trim();

    if (/^New Match$/i.test(label)) {
      var modal = getCheckmateModal();
      if (!modal) return;
      var cb = modal.querySelector('input[type="checkbox"]');
      var sel = modal.querySelector("select");
      var isAuto = cb ? !!cb.checked : false;
      if (sel) delete sel.dataset.jcSyncedElo;

      if (!isAuto) return;

      var realElo = readAuthoritativePlayerElo(modal);
      runV17RatingAutoMatch(realElo);
    }
  }, true);

  setInterval(function () {
    /* Unified with chess_classifier.py & mod_analysis.js */
    enhanceCheckmateModal();
  }, 350);
})();
