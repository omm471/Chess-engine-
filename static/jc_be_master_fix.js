/* JOHNNY_CHESS_MASTER_FIX_V6 — ES5-safe, 32-bit & Android WebView safe */
(function () {
  "use strict";

  var LOCAL_PIECE_SETS = {"classic_neo": {"prefix": "/static/pieces/classic_neo/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "chessis": {"prefix": "/static/pieces/chessis/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "cburnett": {"prefix": "/static/pieces/cburnett/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "merida": {"prefix": "/static/pieces/merida/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "3d_staunton": {"prefix": "/static/pieces/3d_staunton/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "alpha": {"prefix": "/static/pieces/alpha/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "chessnut": {"prefix": "/static/pieces/chessnut/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "companion": {"prefix": "/static/pieces/companion/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "cardinal": {"prefix": "/static/pieces/cardinal/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "chesscom_neo_wood": {"prefix": "/static/pieces/chesscom_neo_wood/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_glass": {"prefix": "/static/pieces/chesscom_glass/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_gothic": {"prefix": "/static/pieces/chesscom_gothic/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_wood": {"prefix": "/static/pieces/chesscom_wood/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_classic": {"prefix": "/static/pieces/chesscom_classic/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_3d_wood": {"prefix": "/static/pieces/chesscom_3d_wood/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_3d_staunton": {"prefix": "/static/pieces/chesscom_3d_staunton/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_icy_sea": {"prefix": "/static/pieces/chesscom_icy_sea/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_club": {"prefix": "/static/pieces/chesscom_club/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_tournament": {"prefix": "/static/pieces/chesscom_tournament/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_marble": {"prefix": "/static/pieces/chesscom_marble/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_bases": {"prefix": "/static/pieces/chesscom_bases/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_alpha": {"prefix": "/static/pieces/chesscom_alpha/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_modern": {"prefix": "/static/pieces/chesscom_modern/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_condal": {"prefix": "/static/pieces/chesscom_condal/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_cases": {"prefix": "/static/pieces/chesscom_cases/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_book": {"prefix": "/static/pieces/chesscom_book/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_3d_chesskid": {"prefix": "/static/pieces/chesscom_3d_chesskid/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_3d_plastic": {"prefix": "/static/pieces/chesscom_3d_plastic/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_8_bit": {"prefix": "/static/pieces/chesscom_8_bit/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "alfonso": {"prefix": "/static/pieces/alfonso/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "chesscases": {"prefix": "/static/pieces/chesscases/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "cute": {"prefix": "/static/pieces/cute/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "fantasy": {"prefix": "/static/pieces/fantasy/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "kosal": {"prefix": "/static/pieces/kosal/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "leipzig": {"prefix": "/static/pieces/leipzig/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "pirat": {"prefix": "/static/pieces/pirat/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "regular": {"prefix": "/static/pieces/regular/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "chesscom_neo": {"prefix": "/static/pieces/chesscom_neo/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}};
  var BADGE_RE = /(?:badge|mark|grade|great|brilliant|blunder|mistake|inaccuracy|book|best|miss|icon|eval|coach|arrow|dot|hint|check|star|trophy|flag)/i;

  function getG() {
    try { if (typeof game !== "undefined" && game) return game; } catch (e) {}
    return window.game || null;
  }

  /* =========================================================================
     FIX 1: BULLETPROOF PIECE RENDERING IN BOARD EDITOR
     (Eliminates Blue '!' Great badge on bR & Invisible bK on Reset forever!)
     ========================================================================= */
  function parseSafePieceUrl(rawUrl) {
    if (!rawUrl || rawUrl === "none" || rawUrl.indexOf("data:") === 0) return null;
    var u = String(rawUrl).replace(/^url\(["']?/, "").replace(/["']?\)$/, "").trim();
    if (!u || BADGE_RE.test(u)) return null;
    var m = u.match(/^(.*)([wb])([_-]?)([kqrbnp])(\.(?:svg|png|webp)(?:\?.*)?)$/i);
    if (!m) return null;
    return {
      prefix: m[1],
      sep: m[3] || "",
      cUpper: (m[2] === m[2].toUpperCase()),
      pUpper: (m[4] === m[4].toUpperCase()),
      ext: m[5]
    };
  }

  function detectAuthoritativePieceTpl() {
    /* 1. Scan real #board pieces ONLY (strictly rejecting badge/mark/icon elements!) */
    var mainBoard = document.getElementById("board");
    if (mainBoard) {
      var imgs = mainBoard.querySelectorAll("img");
      for (var i = 0; i < imgs.length; i++) {
        var im = imgs[i];
        var cls = String((im.className || "") + " " + (im.id || ""));
        if (BADGE_RE.test(cls)) continue;
        var tpl = parseSafePieceUrl(im.getAttribute("src") || "");
        if (tpl) return tpl;
      }
      var divs = mainBoard.querySelectorAll("[style], .piece, .piece-417db");
      for (var j = 0; j < divs.length; j++) {
        var dv = divs[j];
        var dcls = String((dv.className || "") + " " + (dv.id || ""));
        if (BADGE_RE.test(dcls)) continue;
        var bg = (dv.style && dv.style.backgroundImage) || "";
        if (!bg && window.getComputedStyle) bg = window.getComputedStyle(dv).backgroundImage || "";
        var tpl2 = parseSafePieceUrl(bg);
        if (tpl2) return tpl2;
      }
    }

    /* 2. Check active Piece Style dropdown against real disk sets */
    var sels = document.querySelectorAll("select");
    for (var s = 0; s < sels.length; s++) {
      var sid = String((sels[s].id || "") + " " + (sels[s].name || "")).toLowerCase();
      var lbl = sels[s].parentElement ? String(sels[s].parentElement.textContent || "").toLowerCase() : "";
      if (sid.indexOf("piece") !== -1 || lbl.indexOf("piece style") !== -1) {
        var val = String(sels[s].value || "").toLowerCase();
        for (var k in LOCAL_PIECE_SETS) {
          if (val.indexOf(k) !== -1 || k.indexOf(val) !== -1) return LOCAL_PIECE_SETS[k];
        }
      }
    }

    /* 3. Guaranteed local disk fallback */
    if (LOCAL_PIECE_SETS.neo) return LOCAL_PIECE_SETS.neo;
    for (var anyK in LOCAL_PIECE_SETS) return LOCAL_PIECE_SETS[anyK];
    return { prefix: "/static/pieces/neo/", sep: "", cUpper: false, pUpper: true, ext: ".png" };
  }

  function buildVerifiedPieceUrl(tpl, code) {
    if (!code || code.length < 2) return "";
    var c = tpl.cUpper ? code.charAt(0).toUpperCase() : code.charAt(0).toLowerCase();
    var p = tpl.pUpper ? code.charAt(1).toUpperCase() : code.charAt(1).toLowerCase();
    return tpl.prefix + c + (tpl.sep || "") + p + tpl.ext;
  }

  function applySafeVisual(el, tpl, code) {
    if (!el || !code) return;
    var url = buildVerifiedPieceUrl(tpl, code);
    var img = el.tagName === "IMG" ? el : (el.querySelector ? el.querySelector("img") : null);
    if (img) {
      if (img.getAttribute("src") !== url) {
        img.onerror = function () {
          var fb = LOCAL_PIECE_SETS.neo || { prefix: "/static/pieces/neo/", sep: "", cUpper: false, pUpper: true, ext: ".png" };
          img.onerror = null;
          img.src = buildVerifiedPieceUrl(fb, code);
        };
        img.src = url;
      }
      el.style.backgroundImage = "none";
    } else {
      el.style.backgroundImage = 'url("' + url + '")';
      el.style.backgroundSize = "contain";
      el.style.backgroundRepeat = "no-repeat";
      el.style.backgroundPosition = "center";
      el.style.opacity = "1";
      el.style.visibility = "visible";
    }
  }

  function sanitizeBoardEditorPieces() {
    var ov = document.getElementById("jc-be-overlay");
    if (!ov || !ov.classList.contains("open")) return;
    var tpl = detectAuthoritativePieceTpl();

    /* 1. Fix all palette buttons (wK..bP) */
    var palBtns = ov.querySelectorAll(".jc-be-pal-btn[data-piece]");
    for (var i = 0; i < palBtns.length; i++) {
      var code = palBtns[i].getAttribute("data-piece");
      var vis = palBtns[i].querySelector(".jc-be-piece-el") || palBtns[i].firstElementChild;
      if (vis && code) applySafeVisual(vis, tpl, code);
    }

    /* 2. Fix To Move buttons -> ALWAYS crisp White Pawn / Black Pawn */
    var tw = document.getElementById("jc-be-turn-w");
    var tb = document.getElementById("jc-be-turn-b");
    if (tw && tw.firstElementChild) applySafeVisual(tw.firstElementChild, tpl, "wP");
    if (tb && tb.firstElementChild) applySafeVisual(tb.firstElementChild, tpl, "bP");

    /* 3. Fix all pieces currently on the 8x8 Board Editor grid */
    var boardPieces = ov.querySelectorAll("#jc-be-board .jc-be-piece-el[data-p]");
    for (var j = 0; j < boardPieces.length; j++) {
      var pc = boardPieces[j].getAttribute("data-p");
      if (pc) applySafeVisual(boardPieces[j], tpl, pc);
    }

    /* 4. Fix drag ghost if it ever picked up a badge URL */
    var ghost = document.getElementById("jc-be-drag-ghost");
    if (ghost && ghost.style.display === "block") {
      var gbg = ghost.style.backgroundImage || "";
      if (BADGE_RE.test(gbg)) {
        var activePal = ov.querySelector(".jc-be-pal-btn.active[data-piece]");
        if (activePal) applySafeVisual(ghost, tpl, activePal.getAttribute("data-piece"));
      }
    }
  }

  /* Run sanitizer automatically whenever Board Editor opens or user interacts inside it */
  /* Disabled V6 220ms piece clobber — replaced by V7 Exact Live Sync */

  /* =========================================================================
     FIX 2: CLEAN SLATE ON BOARD EDITOR 'DONE'
     (Clears stale Great/Blunder banner, old opening, captured trays & clocks!)
     ========================================================================= */
  function clearStaleMatchChrome(fen) {
    /* 1. Clear stale move-classification banners (Great Bf6 / Blunder Bc1 etc.) */
    var allDivs = document.querySelectorAll("div, p, span");
    for (var i = 0; i < allDivs.length; i++) {
      var el = allDivs[i];
      if (el.closest && (el.closest("#jc-be-overlay") || el.closest("#jc-be-live-bar") || el.closest("#settings-modal") || el.closest("#board"))) continue;
      var idCls = String((el.id || "") + " " + (el.className || "")).toLowerCase();
      if (/(?:coach|feedback|classif|move-banner|review-banner|eval-comment|move-comment|move-desc)/.test(idCls) && el.offsetHeight > 0 && el.offsetHeight < 160) {
        if (!el.querySelector("#board") && !el.querySelector("canvas")) {
          el.style.display = "none";
        }
      }
    }

    /* 2. Remove stale board move-badge overlays (!, ??, ★, etc.) */
    var boardEl = document.getElementById("board");
    if (boardEl) {
      var badges = boardEl.querySelectorAll(".move-badge, .badge, .classification-badge, .move-mark, img[src*='badge'], img[src*='great'], img[src*='blunder'], img[src*='brilliant']");
      for (var b = 0; b < badges.length; b++) {
        if (badges[b].parentNode) badges[b].parentNode.removeChild(badges[b]);
      }
    }

    /* 3. Update Opening banner to Custom Position */
    var opEl = document.getElementById("opening-name") || document.getElementById("opening-display") || document.querySelector(".opening-name, .opening-bar");
    if (opEl) opEl.textContent = "\u265E Custom Position (Board Editor)";

    /* 4. Clear stale captured pieces trays & reset stale player labels/clocks */
    var capIds = ["captured-white", "captured-black", "white-captured", "black-captured", "top-captured", "bottom-captured"];
    for (var c = 0; c < capIds.length; c++) {
      var ce = document.getElementById(capIds[c]);
      if (ce) ce.innerHTML = "";
    }
    var clkIds = ["white-clock", "black-clock", "top-clock", "bottom-clock", "timer-white", "timer-black"];
    for (var t = 0; t < clkIds.length; t++) {
      var ck = document.getElementById(clkIds[t]);
      if (ck) ck.textContent = "--:--";
    }
    var nameIds = ["top-player-name", "bottom-player-name", "black-player-name", "white-player-name", "black-name", "white-name"];
    for (var n = 0; n < nameIds.length; n++) {
      var ne = document.getElementById(nameIds[n]);
      if (ne) {
        var isBlack = /black|top/i.test(nameIds[n]);
        ne.textContent = isBlack ? "Black (Custom)" : "White (Custom)";
      }
    }
  }

  document.addEventListener("click", function (ev) {
    var doneBtn = ev.target && ev.target.closest ? ev.target.closest("#jc-be-done-btn") : null;
    if (!doneBtn) return;
    setTimeout(function () {
      var ov = document.getElementById("jc-be-overlay");
      if (ov && ov.classList.contains("open")) return;
      var g = getG();
      clearStaleMatchChrome(g ? g.fen() : "");
      /* Force immediate eval bar refresh for the new custom position */
      lastEvalFen = "";
      refreshMainEvalBarNow(true);
    }, 110);
  }, false);

  /* =========================================================================
     FIX 3: 'vs Bot' & 'BvB' OPEN JOHNNY CHESS'S REAL 'New Game Setup' MODAL!
     (All 34 Chessis Bots + Stockfish 14-19 + Fairy-stockfish + Time Controls!)
     ========================================================================= */
  window.__jcCustomStartFen = null;
  var openingSetupFromEditor = false;

  function findNewGameModal() {
    var byId = document.getElementById("new-game-modal") || document.getElementById("newGameModal") || document.getElementById("setup-modal");
    if (byId) return byId;
    var els = document.querySelectorAll("div, section");
    for (var i = 0; i < els.length; i++) {
      var h = els[i].querySelector("h1, h2, h3, .modal-title");
      if (h && /New Game Setup/i.test(h.textContent || "")) {
        return els[i].closest(".modal, [id*='modal'], [class*='modal']") || els[i];
      }
    }
    return null;
  }

  function findGameModeSelect(modal) {
    if (!modal) return null;
    var sels = modal.querySelectorAll("select");
    for (var i = 0; i < sels.length; i++) {
      var opts = sels[i].options;
      for (var j = 0; j < opts.length; j++) {
        if (/Bot vs Engine|Player vs Bot|Bot vs Bot/i.test(opts[j].textContent || "")) {
          return sels[i];
        }
      }
    }
    return null;
  }

  function updateSetupCustomBanner(modal) {
    if (!modal) return;
    var existing = document.getElementById("jc-setup-custom-fen-banner");
    if (!window.__jcCustomStartFen) {
      if (existing && existing.parentNode) existing.parentNode.removeChild(existing);
      return;
    }
    if (!existing) {
      existing = document.createElement("div");
      existing.id = "jc-setup-custom-fen-banner";
      existing.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:8px;margin:6px 0 10px 0;padding:8px 10px;border-radius:9px;background:rgba(240,193,92,0.14);border:1px solid #f0c15c;color:#f5e6ba;font-size:12px;font-weight:700;";
      existing.innerHTML =
        '<span>\u265E Starting from Custom Board Editor Position</span>' +
        '<button type="button" id="jc-clear-custom-fen-btn" style="background:#262420;border:1px solid #555;color:#e8e5dc;border-radius:6px;padding:3px 8px;font-size:11px;cursor:pointer;">Use Standard</button>';
      var targetParent = modal.querySelector(".modal-body, .modal-content") || modal;
      var modeSel = findGameModeSelect(modal);
      if (modeSel && modeSel.parentElement && modeSel.parentElement.parentElement) {
        modeSel.parentElement.parentElement.insertBefore(existing, modeSel.parentElement);
      } else {
        targetParent.insertBefore(existing, targetParent.firstChild);
      }
      var clrBtn = document.getElementById("jc-clear-custom-fen-btn");
      if (clrBtn) {
        clrBtn.onclick = function () {
          window.__jcCustomStartFen = null;
          updateSetupCustomBanner(modal);
        };
      }
    }
  }

  function openRealNewGameSetupForCustom(kind) {
    /* Close any legacy fake custom bot modal if present */
    var fakeModals = document.querySelectorAll("#jc-be-bot-modal, .jc-be-bot-modal");
    for (var f = 0; f < fakeModals.length; f++) fakeModals[f].style.display = "none";

    var g = getG();
    if (!g || typeof g.fen !== "function") return;
    window.__jcCustomStartFen = g.fen();

    openingSetupFromEditor = true;
    var modal = findNewGameModal();
    var opened = false;
    if (modal && modal.id && typeof window.openModal === "function") {
      try { window.openModal(modal.id); opened = true; } catch (e) {}
    }
    if (!opened) {
      /* Click the real bottom "New Game" button */
      var btns = document.querySelectorAll("button");
      for (var i = 0; i < btns.length; i++) {
        if (btns[i].closest && (btns[i].closest("#jc-be-overlay") || btns[i].closest("#jc-be-live-bar"))) continue;
        if (/^New Game$/i.test((btns[i].textContent || "").trim())) {
          btns[i].click();
          opened = true;
          break;
        }
      }
    }

    setTimeout(function () {
      openingSetupFromEditor = false;
      var m = findNewGameModal();
      if (!m) return;
      updateSetupCustomBanner(m);
      var sel = findGameModeSelect(m);
      if (sel) {
        var wantRe = (kind === "bvb") ? /Bot vs Engine|Bot vs Bot|Engine vs Engine/i : /Player vs Bot.*Unrated|Player vs Bot/i;
        for (var j = 0; j < sel.options.length; j++) {
          if (wantRe.test(sel.options[j].textContent || "")) {
            sel.selectedIndex = j;
            break;
          }
        }
        try { sel.dispatchEvent(new Event("change", { bubbles: true })); } catch (e) {}
        if (typeof sel.onchange === "function") {
          try { sel.onchange(); } catch (e) {}
        }
      }
    }, 90);
  }

  /* Intercept clicks on Board Editor Live Bar's "vs Bot" & "BvB" buttons (capture phase!) */
  document.addEventListener("click", function (ev) {
    var btn = ev.target && ev.target.closest ? ev.target.closest("button") : null;
    if (!btn) return;
    var inBar = btn.closest && btn.closest("#jc-be-live-bar");
    if (!inBar) return;
    var id = btn.id || "";
    var txt = (btn.textContent || "").toLowerCase();
    if (id === "jc-be-mode-pvb" || txt.indexOf("vs bot") !== -1 || txt.indexOf("vs sf") !== -1) {
      ev.preventDefault();
      ev.stopImmediatePropagation();
      openRealNewGameSetupForCustom("pvb");
      return;
    }
    if (id === "jc-be-mode-bvb" || txt.indexOf("bvb") !== -1 || txt.indexOf("bot vs bot") !== -1) {
      ev.preventDefault();
      ev.stopImmediatePropagation();
      openRealNewGameSetupForCustom("bvb");
      return;
    }
  }, true);

  /* If user opens New Game normally (NOT from Board Editor), clear custom FEN banner */
  document.addEventListener("click", function (ev) {
    if (openingSetupFromEditor) return;
    var btn = ev.target && ev.target.closest ? ev.target.closest("button") : null;
    if (!btn) return;
    if (btn.closest && (btn.closest("#jc-be-overlay") || btn.closest("#jc-be-live-bar"))) return;
    var txt = (btn.textContent || "").trim();
    if (/^New Game$|^New Game Setup$/i.test(txt)) {
      window.__jcCustomStartFen = null;
      setTimeout(function () { updateSetupCustomBanner(findNewGameModal()); }, 80);
    }
  }, true);

  /* Apply saved Custom FEN right after New Game Setup starts the match! */
  function applyCustomFenAfterMatchStart(customFen) {
    var g = getG();
    if (!g || typeof g.load !== "function") return;
    if (typeof window.shutdownJohnnyBoardEditorLive === "function") {
      window.shutdownJohnnyBoardEditorLive();
    }
    var ok = g.load(customFen);
    if (!ok) return;

    var initRec = { fen: g.fen(), move: null, moveObj: null, evalScore: 50.0, evalText: "0.0", cp: 0 };
    try {
      if (typeof gameHistory !== "undefined") { gameHistory = [initRec]; historyIndex = 0; }
    } catch (e) {}
    window.gameHistory = [initRec];
    window.historyIndex = 0;

    try { if (typeof selectedSquare !== "undefined") selectedSquare = null; } catch (e) {}
    try { if (typeof currentLegalMoves !== "undefined") currentLegalMoves = []; } catch (e) {}
    if (typeof window.renderBoard === "function") window.renderBoard();
    if (typeof window.updateStatus === "function") window.updateStatus();

    var opEl = document.getElementById("opening-name") || document.getElementById("opening-display");
    if (opEl) opEl.textContent = "\u265E Custom Position Match";

    /* Trigger bot/engine move if it's bot/engine's turn on the custom FEN */
    setTimeout(function () {
      var gm = "";
      try { gm = String((typeof gameMode !== "undefined" ? gameMode : window.gameMode) || "").toLowerCase(); } catch (e) {}
      var needAutoMove = /bvb|bot_vs|engine|duel|ai_vs/i.test(gm);
      if (!needAutoMove && /bot|ai|pve|stockfish/i.test(gm)) {
        var pc = "w";
        try { pc = (typeof playerColor !== "undefined" ? playerColor : window.playerColor) || "w"; } catch (e) {}
        if (g.turn() !== pc) needAutoMove = true;
      }
      if (needAutoMove) {
        var fns = ["triggerBotMove", "makeBotMove", "requestBotMove", "playBotMove", "checkBotTurn", "runBotTurn", "makeEngineMove"];
        for (var i = 0; i < fns.length; i++) {
          if (typeof window[fns[i]] === "function") {
            try { window[fns[i]](); } catch (e) {}
            break;
          }
        }
      }
      lastEvalFen = "";
      refreshMainEvalBarNow(true);
    }, 260);
  }

  /* Detect click on Start Match button inside New Game Setup modal */
  document.addEventListener("click", function (ev) {
    if (!window.__jcCustomStartFen) return;
    var btn = ev.target && ev.target.closest ? ev.target.closest("button") : null;
    if (!btn) return;
    var modal = findNewGameModal();
    if (!modal || !modal.contains(btn)) return;
    var txt = (btn.textContent || "").trim();
    if (/Start|Play Match|Begin|Fight|Launch/i.test(txt) && !/Close|Cancel|Use Standard/i.test(txt)) {
      var fenToLoad = window.__jcCustomStartFen;
      window.__jcCustomStartFen = null;
      setTimeout(function () { applyCustomFenAfterMatchStart(fenToLoad); }, 90);
      setTimeout(function () {
        var g = getG();
        if (g && g.fen().indexOf("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR") === 0) {
          applyCustomFenAfterMatchStart(fenToLoad);
        }
      }, 320);
    }
  }, false);

  /* =========================================================================
     FIX 4: LIVE MAIN BOARD EVAL BAR SYNCHRONIZER
     (Fixes frozen '0.0' Eval Bar in Live Matches AND Game Review '<' '>'!)
     ========================================================================= */
  var evalCache = {};
  var lastEvalFen = "";
  var evalReqSeq = 0;

  function isMainEvalBarVisible() {
    try {
      if (localStorage.getItem("jc_show_main_eval_bar_v1") === "off") return false;
      if (document.body && document.body.classList.contains("jc-hide-main-eval-bar")) return false;
    } catch (e) {}
    return true;
  }

  function evalToPct(cp, mate) {
    if (mate !== null && mate !== undefined) return mate > 0 ? 96 : 4;
    if (typeof cp === "number" && isFinite(cp)) {
      var val = Math.abs(cp) > 35 ? cp : (cp * 100);
      var cl = Math.max(-1000, Math.min(1000, val));
      return Math.max(4, Math.min(96, Math.round(50 + (cl / 1000) * 46)));
    }
    return 50;
  }

  function paintMainEvalBar(pct, scoreText) {
    if (!isMainEvalBarVisible()) return;
    var p = Math.max(4, Math.min(96, Number(pct) || 50));
    var txt = String(scoreText || "0.0");

    /* 1. Try native Johnny Chess updater if present */
    try { if (typeof window.updateEvalBar === "function") window.updateEvalBar(p, txt); } catch (e) {}

    /* 2. Direct DOM update for all known fill/text/thumb elements */
    var fillIds = ["eval-fill", "eval-bar-fill", "evalBarFill", "eval-white-bar", "eval-white"];
    for (var i = 0; i < fillIds.length; i++) {
      var fe = document.getElementById(fillIds[i]);
      if (fe) fe.style.width = p + "%";
    }
    var txtIds = ["eval-text", "eval-score", "eval-val", "eval-bar-text", "eval-label", "evalScore"];
    for (var j = 0; j < txtIds.length; j++) {
      var te = document.getElementById(txtIds[j]);
      if (te) te.textContent = txt;
    }

    /* 3. Structural sync for the horizontal bar below #board (including slider/thumb if present!) */
    var bar = document.querySelector(".jc-main-eval-bar-target") || document.getElementById("eval-bar-container") || document.getElementById("eval-bar");
    if (bar) {
      var rng = bar.querySelector('input[type="range"]');
      if (rng) rng.value = String(p);
      var kids = bar.children;
      for (var k = 0; k < kids.length; k++) {
        var kd = kids[k];
        var cls = String((kd.id || "") + " " + (kd.className || "")).toLowerCase();
        if (/fill|white|progress/.test(cls)) kd.style.width = p + "%";
        else if (/thumb|knob|handle|dot|marker/.test(cls)) kd.style.left = p + "%";
        else if (/text|score|val|label/.test(cls)) kd.textContent = txt;
      }
    }
  }

  function refreshMainEvalBarNow(force) {
    if (!isMainEvalBarVisible()) return;
    var ov = document.getElementById("jc-be-overlay");
    if (ov && ov.classList.contains("open")) return;
    if (document.body && document.body.classList.contains("jc-tactics-active")) return;

    var g = getG();
    if (!g || typeof g.fen !== "function") return;
    var fen = g.fen();
    if (!force && fen === lastEvalFen) return;
    lastEvalFen = fen;

    /* Check Game History / Report cache first (instant on '<' '>' Game Review!) */
    try {
      var hist = (typeof gameHistory !== "undefined" && Array.isArray(gameHistory)) ? gameHistory : window.gameHistory;
      var idx = (typeof historyIndex !== "undefined") ? historyIndex : window.historyIndex;
      if (Array.isArray(hist) && typeof idx === "number" && hist[idx] && hist[idx].fen === fen) {
        var rec = hist[idx];
        if (rec.cp !== undefined && rec.cp !== null && (rec.cp !== 0 || (rec.evalText && rec.evalText !== "0.0"))) {
          paintMainEvalBar(evalToPct(rec.cp, rec.mate), rec.evalText || ((rec.cp >= 0 ? "+" : "") + (rec.cp / 100).toFixed(1)));
          return;
        }
      }
    } catch (e) {}

    /* Check local FEN eval cache */
    if (evalCache[fen]) {
      paintMainEvalBar(evalCache[fen].pct, evalCache[fen].text);
      return;
    }

    /* Skip background eval ONLY during extreme Bullet scramble (< 7s left) to preserve full speed */
    var activeRem = window.__jcGetActiveClockSec ? window.__jcGetActiveClockSec() : 999;
    if (activeRem > 0 && activeRem < 7) return;

    var seq = ++evalReqSeq;
    fetch("/api/board_editor/engine", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fen: fen, movetime: 110, elo: 0 })
    })
    .then(function (r) { return r.json(); })
    .then(function (d) {
      if (seq !== evalReqSeq || !d || !d.ok) return;
      var pct = evalToPct(d.cp, d.mate);
      var txt = d.eval_text || "0.0";
      evalCache[fen] = { pct: pct, text: txt };
      paintMainEvalBar(pct, txt);
      /* Also persist onto current gameHistory entry so '<' '>' review is instant */
      try {
        var h2 = (typeof gameHistory !== "undefined" && Array.isArray(gameHistory)) ? gameHistory : window.gameHistory;
        var i2 = (typeof historyIndex !== "undefined") ? historyIndex : window.historyIndex;
        if (Array.isArray(h2) && typeof i2 === "number" && h2[i2] && h2[i2].fen === fen) {
          h2[i2].cp = d.cp;
          h2[i2].mate = d.mate;
          h2[i2].evalScore = pct;
          h2[i2].evalText = txt;
        }
      } catch (e) {}
    })
    .catch(function () {});
  }

  setInterval(function () { refreshMainEvalBarNow(false); }, 350);

  /* =========================================================================
     FIX 5: BULLET / LOW-TIME PANIC MODE (Auto-Speed When Clock <= 15s!)
     + ZERO-OVERHEAD EVAL CAPTURE FROM ENGINE MOVE RESPONSES
     ========================================================================= */
  function parseClockTextToSec(txt) {
    var m = String(txt || "").trim().match(/^(\d{1,2}):(\d{2})(?:\.(\d))?$/);
    if (!m) return -1;
    return parseInt(m[1], 10) * 60 + parseInt(m[2], 10) + (m[3] ? parseInt(m[3], 10) / 10 : 0);
  }

  window.__jcGetActiveClockSec = function () {
    var g = getG();
    var turn = g ? g.turn() : "w";
    try {
      if (turn === "w" && typeof whiteTime === "number" && whiteTime > 0) return whiteTime;
      if (turn === "b" && typeof blackTime === "number" && blackTime > 0) return blackTime;
    } catch (e) {}
    /* Fallback: read visible MM:SS clock pill for active side */
    var ids = (turn === "w") ? ["white-clock", "timer-white", "bottom-clock"] : ["black-clock", "timer-black", "top-clock"];
    for (var i = 0; i < ids.length; i++) {
      var el = document.getElementById(ids[i]);
      if (el) {
        var sec = parseClockTextToSec(el.textContent);
        if (sec > 0) return sec;
      }
    }
    /* Scan all clock-like badges (e.g. 00:06) and take the smaller active one */
    var minSec = 9999;
    var nodes = document.querySelectorAll("div, span");
    for (var j = 0; j < nodes.length; j++) {
      if (nodes[j].children && nodes[j].children.length > 0) continue;
      var s = parseClockTextToSec(nodes[j].textContent);
      if (s > 0 && s < minSec) minSec = s;
    }
    return minSec < 9999 ? minSec : 999;
  };

  if (typeof window.fetch === "function" && !window.fetch.__jcMasterWrapped) {
    var origFetch = window.fetch;
    var wrappedFetch = function (input, init) {
      var url = (typeof input === "string") ? input : (input && input.url ? input.url : "");
      var lowUrl = String(url).toLowerCase();
      var isEngineMoveCall = (
        init && init.method && init.method.toUpperCase() === "POST" &&
        typeof init.body === "string" &&
        lowUrl.indexOf("/api/board_editor/engine") === -1 &&
        lowUrl.indexOf("puzzle") === -1 &&
        lowUrl.indexOf("opening") === -1 &&
        /(?:move|engine|bot|best|stockfish|fairy)/.test(lowUrl)
      );

      if (isEngineMoveCall) {
        try {
          var bodyObj = JSON.parse(init.body);
          if (bodyObj && typeof bodyObj === "object" && bodyObj.fen) {
            var rem = window.__jcGetActiveClockSec();
            if (rem > 0 && rem < 900) {
              bodyObj.remaining_sec = rem;
              if (rem <= 15) {
                var capDepth = rem <= 2.5 ? 2 : (rem <= 6 ? 3 : (rem <= 10 ? 5 : 7));
                var capMs = rem <= 2.5 ? 30 : (rem <= 6 ? 65 : (rem <= 10 ? 110 : 170));
                if (bodyObj.depth !== undefined) bodyObj.depth = Math.min(Number(bodyObj.depth) || capDepth, capDepth);
                if (bodyObj.movetime !== undefined) bodyObj.movetime = Math.min(Number(bodyObj.movetime) || capMs, capMs);
                if (bodyObj.time_ms !== undefined) bodyObj.time_ms = Math.min(Number(bodyObj.time_ms) || capMs, capMs);
                bodyObj.time_scramble = true;
              }
              var newInit = {};
              for (var k in init) newInit[k] = init[k];
              newInit.body = JSON.stringify(bodyObj);
              init = newInit;
            }
          }
        } catch (e) {}
      }

      var p = origFetch.call(this, input, init);
      if (isEngineMoveCall) {
        p.then(function (resp) {
          try {
            resp.clone().json().then(function (d) {
              if (!d || typeof d !== "object") return;
              var cp = (d.cp !== undefined ? d.cp : (d.eval_cp !== undefined ? d.eval_cp : null));
              var mate = (d.mate !== undefined ? d.mate : null);
              if (cp !== null || mate !== null) {
                var pct = evalToPct(cp, mate);
                var txt = d.eval_text || d.score_text || (mate !== null ? ((mate > 0 ? "+" : "-") + "M" + Math.abs(mate)) : ((cp >= 0 ? "+" : "") + (cp / 100).toFixed(1)));
                paintMainEvalBar(pct, txt);
              }
            }).catch(function () {});
          } catch (e) {}
        }).catch(function () {});
      }
      return p;
    };
    wrappedFetch.__jcMasterWrapped = true;
    window.fetch = wrappedFetch;
  }
})();
