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
      applyEvalVisibility(curPref === "on", true);
    }
  }, 400);

  window.addEventListener("load", function () {
    setTimeout(function () {
      mountNeoOptionInDropdown();
      if (isNeoSelected()) applyNeoIfSelected();
    }, 250);
  });
})();


// --- F. Universal Offline Piece Loader v8 (Main Board + Opening Explorer) ---
(function () {
  if (window.__jcPieceLoaderV8) return;
  window.__jcPieceLoaderV8 = true;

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

  function styleToFolder(val) {
    var s = (val || "").trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
    var map = {
      classic_neo: "classic_neo", neo: "classic_neo",
      chessis: "chessis", cburnett: "cburnett", merida: "merida",
      "3d_staunton": "3d_staunton", staunton: "3d_staunton",
      alpha: "alpha", chessnut: "chessnut", companion: "companion",
      alfonso: "cardinal", chesscases: "cardinal", cute: "cardinal"
    };
    return map[s] || "classic_neo";
  }

  function findPieceSelect() {
    var sels = document.querySelectorAll("select");
    for (var i = 0; i < sels.length; i++) {
      for (var j = 0; j < sels[i].options.length; j++) {
        var t = (sels[i].options[j].textContent || "").trim();
        if (t === "Merida" || t === "Chessis" || t === "Classic (Offline)") return sels[i];
      }
    }
    return null;
  }

  function getActiveOfflineFolder() {
    var sel = findPieceSelect();
    var val = sel ? sel.value : (localStorage.getItem("jc_last_piece_style") || "");
    if (!val || /blindfold/i.test(val)) return null;
    if (/classic_offline|offline_classic|^classic$/i.test(val)) return null;
    return styleToFolder(val);
  }

  function repairAllVisiblePieces(forceNeo) {
    var folder = forceNeo ? "classic_neo" : getActiveOfflineFolder();
    if (!folder) return;
    var imgs = document.querySelectorAll("img");
    for (var i = 0; i < imgs.length; i++) {
      var img = imgs[i];
      var code = getPieceCodeFromImg(img);
      if (!code) continue;
      var src = img.getAttribute("src") || "";
      if (src.indexOf("data:image/") === 0 && !forceNeo) continue;
      var target = "/static/pieces/" + folder + "/" + code + ".svg";
      // Replace if broken OR if user selected Neo Classic / non-classic offline folder
      var isBroken = img.complete && img.naturalWidth === 0;
      if (forceNeo || isBroken || (src.indexOf("/static/pieces/" + folder + "/") === -1 && src.indexOf("data:image/") !== 0)) {
        if (src !== target) img.setAttribute("src", target);
      }
    }
  }

  // Catch ANY broken piece image immediately (Main Board + Opening Explorer)
  window.addEventListener("error", function (e) {
    var img = e.target;
    if (!img || img.tagName !== "IMG" || img.dataset.jcFixedV8) return;
    var code = getPieceCodeFromImg(img);
    if (!code) return;
    var folder = getActiveOfflineFolder() || "classic_neo";
    img.dataset.jcFixedV8 = "1";
    img.setAttribute("src", "/static/pieces/" + folder + "/" + code + ".svg");
  }, true);

  function bindPieceDropdownCleanly() {
    var sel = findPieceSelect();
    if (!sel) return;
    var prevVal = sel.value;
    if (!sel.querySelector('option[value="classic_neo"]')) {
      var opt = document.createElement("option");
      opt.value = "classic_neo";
      opt.textContent = "Neo Classic (Offline)";
      sel.appendChild(opt);
      // Restore previous real selection so browser doesn't falsely show Neo
      if (prevVal) sel.value = prevVal;
    }
    if (!sel.__jcV8Bound) {
      sel.__jcV8Bound = true;
      var saved = localStorage.getItem("jc_last_piece_style");
      if (saved === "classic_neo") sel.value = "classic_neo";
      sel.addEventListener("change", function () {
        localStorage.setItem("jc_last_piece_style", sel.value);
        localStorage.setItem("jc_use_neo_offline", sel.value === "classic_neo" ? "1" : "0");
        setTimeout(function () { repairAllVisiblePieces(sel.value === "classic_neo"); }, 60);
      });
    }
  }

  document.addEventListener("click", function (e) {
    var btn = e.target && e.target.closest("button");
    if (!btn) return;
    if (/Save & Apply/i.test((btn.textContent || "").trim())) {
      var sel = findPieceSelect();
      if (sel) {
        localStorage.setItem("jc_last_piece_style", sel.value);
        localStorage.setItem("jc_use_neo_offline", sel.value === "classic_neo" ? "1" : "0");
        setTimeout(function () { repairAllVisiblePieces(sel.value === "classic_neo"); }, 100);
        setTimeout(function () { repairAllVisiblePieces(sel.value === "classic_neo"); }, 350);
      }
    }
  }, true);

  setInterval(function () {
    bindPieceDropdownCleanly();
    var sel = findPieceSelect();
    var isNeo = (sel && sel.value === "classic_neo") || localStorage.getItem("jc_last_piece_style") === "classic_neo";
    repairAllVisiblePieces(isNeo);
  }, 450);
})();
