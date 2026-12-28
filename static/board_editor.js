/* JOHNNY_BOARD_EDITOR_V1 — ES5-safe, 32-bit & Android WebView safe */
(function () {
  "use strict";

  var START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
  var EMPTY_FEN = "8/8/8/8/8/8/8/8 w - - 0 1";
  var FILES = ["a", "b", "c", "d", "e", "f", "g", "h"];
  var WHITE_PIECES = ["wK", "wQ", "wR", "wB", "wN", "wP"];
  var BLACK_PIECES = ["bK", "bQ", "bR", "bB", "bN", "bP"];
  var SAVED_KEY = "jc_board_editor_saved_fens_v1";

  var state = {
    isOpen: false,
    board: null,         // 8x8 array: r=0 is rank 8, r=7 is rank 1
    turn: "w",
    castling: { K: true, Q: true, k: true, q: true },
    flipped: false,
    tool: "wK",          // piece code like "wK" or "erase"
    undoStack: [],
    redoStack: [],
    savedFens: [],
    savedIdx: -1,
    pieceTpl: null,      // { prefix: "...", ext: ".svg" } detected live from Johnny Chess
    boardTheme: {
      textured: false,
      boardBgImg: "",
      boardBgColor: "#769656",
      lightBg: "#eeeed2",
      darkBg: "#769656"
    },
    dragging: null,      // { piece, fromR, fromC, fromPalette, active, startX, startY }
    erasingSwipe: false,
    toastTimer: null,
    arrowTimer: null,
    exactPieceMap: {},
    exactSvgMap: {}
  };
  window.__jcBeState = state;

  /* Fallback Unicode / crisp SVG if no external piece image URL can be detected */
  var UNICODE_MAP = {
    wK: "\u2654", wQ: "\u2655", wR: "\u2656", wB: "\u2657", wN: "\u2658", wP: "\u2659",
    bK: "\u265A", bQ: "\u265B", bR: "\u265C", bB: "\u265D", bN: "\u265E", bP: "\u265F"
  };

  function sfx(kind) {
    try {
      if (typeof window.playSnd === "function") {
        window.playSnd(kind);
        return;
      }
    } catch (e) {}
  }

  function showToast(msg, cls) {
    var t = document.getElementById("jc-be-toast");
    if (!t) return;
    t.textContent = msg;
    t.className = cls || "";
    t.style.display = "block";
    if (state.toastTimer) clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(function () {
      t.style.display = "none";
    }, 2600);
  }

  /* =========================================================================
     LIVE SYNC WITH JOHNNY CHESS THEME, PIECE SET, SOUND & ANIMATIONS
     ========================================================================= */
  function detectLiveThemeAndPieces() {
    try { if (typeof window.__jcBeRefreshVisualCacheV7 === "function") window.__jcBeRefreshVisualCacheV7(); } catch (e) {}
    /* 1. Detect Board Theme from live #board */
    var mainBoard = document.getElementById("board");
    if (mainBoard && window.getComputedStyle) {
      var bcs = window.getComputedStyle(mainBoard);
      var bImg = bcs.backgroundImage || "";
      var hasBoardImg = (bImg && bImg !== "none" && bImg.indexOf("url(") !== -1);
      var lBg = "#eeeed2", dBg = "#769656";
      var sqLightHasImg = false;
      var lightCounts = {}, darkCounts = {};
      var allSqs = mainBoard.querySelectorAll("[data-square]");
      for (var si = 0; si < allSqs.length; si++) {
        var sqNode = allSqs[si];
        var sqName = sqNode.getAttribute("data-square") || "";
        if (sqName.length !== 2) continue;
        var clsLow = String(sqNode.className || "").toLowerCase();
        if (/highlight|last-move|selected|check|premove|hint|legal|active/.test(clsLow)) continue;
        var scs = window.getComputedStyle(sqNode);
        var bgc = scs.backgroundColor || "";
        if (!bgc || bgc === "rgba(0, 0, 0, 0)" || bgc === "transparent") continue;
        var fIdx = FILES.indexOf(sqName.charAt(0));
        var rIdx = 8 - parseInt(sqName.charAt(1), 10);
        if (fIdx < 0 || isNaN(rIdx)) continue;
        var isLt = ((fIdx + rIdx) % 2 === 0);
        if (isLt) {
          lightCounts[bgc] = (lightCounts[bgc] || 0) + 1;
          if (scs.backgroundImage && scs.backgroundImage !== "none") sqLightHasImg = true;
        } else {
          darkCounts[bgc] = (darkCounts[bgc] || 0) + 1;
        }
      }
      var bestL = 0, bestD = 0, k;
      for (k in lightCounts) { if (lightCounts[k] > bestL) { bestL = lightCounts[k]; lBg = k; } }
      for (k in darkCounts)  { if (darkCounts[k] > bestD)  { bestD = darkCounts[k];  dBg = k; } }
      state.boardTheme.textured = !!(hasBoardImg && !sqLightHasImg);
      state.boardTheme.boardBgImg = hasBoardImg ? bImg : "";
      state.boardTheme.boardBgColor = (bcs.backgroundColor && bcs.backgroundColor !== "rgba(0, 0, 0, 0)") ? bcs.backgroundColor : dBg;
      state.boardTheme.lightBg = lBg;
      state.boardTheme.darkBg = dBg;
    }

    /* 2. Universal Live Piece Style Detector (Neo, Glass, Classic, Merida, Offline, SVG/PNG/WebP, any casing!) */
    function parsePieceUrlTemplate(rawUrl) {
      if (!rawUrl || rawUrl === "none" || rawUrl.indexOf("data:") === 0) return null;
      var u = rawUrl.replace(/^url\(["']?/, "").replace(/["']?\)$/, "");
      /* Match wK / wk / WK / w_k / w-k / w_K before extension */
      var m = u.match(/^(.*)([wb])([_-]?)([kqrbnp])(\.(?:svg|png|webp|jpg)(?:\?.*)?)$/i);
      if (!m) return null;
      var cPart = m[2], sep = m[3] || "", pPart = m[4];
      var cUpper = (cPart === cPart.toUpperCase());
      var pUpper = (pPart === pPart.toUpperCase());
      return { prefix: m[1], sep: sep, cUpper: cUpper, pUpper: pUpper, ext: m[5] };
    }

    var detected = null;
    if (mainBoard) {
      /* Scan ALL elements inside #board (img src, inline style, AND computed CSS background-image) */
      var nodes = mainBoard.querySelectorAll("img, div, span, i");
      for (var i = 0; i < nodes.length; i++) {
        var nd = nodes[i];
        if (nd.tagName === "IMG") {
          detected = parsePieceUrlTemplate(nd.getAttribute("src") || "");
          if (detected) break;
        }
        var bg = (nd.style && nd.style.backgroundImage) || "";
        if (!bg && window.getComputedStyle) {
          var cls = String(nd.className || "");
          if (cls && !/square|coord|rank|file/i.test(cls)) {
            bg = window.getComputedStyle(nd).backgroundImage || "";
          }
        }
        if (bg && bg !== "none") {
          detected = parsePieceUrlTemplate(bg);
          if (detected) break;
        }
      }
    }
    /* Also check Johnny Chess global helpers if #board happened to be empty */
    var helperFns = ["getPieceImageUrl", "getPieceUrl", "getPieceSrc", "pieceUrl", "getPieceImg"];
    for (var hi = 0; !detected && hi < helperFns.length; hi++) {
      if (typeof window[helperFns[hi]] === "function") {
        try {
          detected = parsePieceUrlTemplate(String(window[helperFns[hi]]("wK") || ""));
        } catch (e) {}
      }
    }
    /* Fallback: check Settings Piece Style dropdown directly */
    if (!detected) {
      var sels = document.querySelectorAll("select");
      for (var si2 = 0; si2 < sels.length; si2++) {
        var sEl = sels[si2];
        var sid = String((sEl.id || "") + " " + (sEl.name || "")).toLowerCase();
        var sval = String(sEl.value || "");
        if (/piece/.test(sid) && sval) {
          var lowV = sval.toLowerCase();
          if (lowV.indexOf("glass") !== -1) detected = { prefix: "/static/pieces/glass/", sep: "", cUpper: false, pUpper: true, ext: ".png" };
          else if (lowV.indexOf("merida") !== -1) detected = { prefix: "/static/pieces/merida/", sep: "", cUpper: false, pUpper: true, ext: ".svg" };
          else if (lowV.indexOf("classic") !== -1) detected = { prefix: "/static/pieces/classic/", sep: "", cUpper: false, pUpper: true, ext: ".png" };
          if (detected) break;
        }
      }
    }
    if (detected) {
      state.pieceTpl = detected;
    }
    try { if (typeof window.__jcBeDeepDetectPieces === "function") window.__jcBeDeepDetectPieces(); } catch (e) {}
  }

  function pieceUrl(code) {
    if (!code) return "";
    if (state.pieceTpl) {
      var c = state.pieceTpl.cUpper ? code.charAt(0).toUpperCase() : code.charAt(0).toLowerCase();
      var p = state.pieceTpl.pUpper ? code.charAt(1).toUpperCase() : code.charAt(1).toLowerCase();
      return state.pieceTpl.prefix + c + (state.pieceTpl.sep || "") + p + state.pieceTpl.ext;
    }
    return "/static/pieces/neo/" + code + ".png";
  }

  function applyPieceVisual(el, code) {
    if (typeof window.__jcBeApplyPieceVisualV7 === "function") {
      if (window.__jcBeApplyPieceVisualV7(el, code)) return;
    }
    el.innerHTML = "";
    if (!code) {
      el.style.backgroundImage = "none";
      return;
    }
    if (state.exactPieceMap && state.exactPieceMap[code]) {
      el.style.backgroundImage = 'url("' + state.exactPieceMap[code] + '")';
      el.style.color = "";
      return;
    }
    if (state.exactSvgMap && state.exactSvgMap[code]) {
      el.style.backgroundImage = "none";
      el.innerHTML = state.exactSvgMap[code];
      var sv = el.querySelector("svg");
      if (sv) { sv.style.width = "100%"; sv.style.height = "100%"; sv.style.display = "block"; }
      return;
    }
    var url = pieceUrl(code);
    if (url) {
      el.style.backgroundImage = 'url("' + url + '")';
      el.style.color = "";
    } else {
      el.style.backgroundImage = "none";
      el.textContent = UNICODE_MAP[code] || "";
    }
  }

  /* =========================================================================
     FEN PARSER / GENERATOR + STANDARD CASTLING VALIDATION
     ========================================================================= */
  function emptyBoard() {
    var b = [];
    for (var r = 0; r < 8; r++) {
      b.push(["", "", "", "", "", "", "", ""]);
    }
    return b;
  }

  function cloneBoard(b) {
    var out = [];
    for (var r = 0; r < 8; r++) out.push(b[r].slice());
    return out;
  }

  function parseFen(fenStr) {
    var s = String(fenStr || "").trim();
    if (!s) return null;
    var parts = s.split(/\s+/);
    var rows = parts[0].split("/");
    if (rows.length !== 8) return null;
    var b = emptyBoard();
    for (var r = 0; r < 8; r++) {
      var c = 0;
      var row = rows[r];
      for (var i = 0; i < row.length; i++) {
        var ch = row.charAt(i);
        if (ch >= "1" && ch <= "8") {
          c += parseInt(ch, 10);
        } else if ("KQRBNPkqrbnp".indexOf(ch) !== -1) {
          if (c > 7) return null;
          var color = (ch === ch.toUpperCase()) ? "w" : "b";
          b[r][c] = color + ch.toUpperCase();
          c++;
        } else {
          return null;
        }
      }
      if (c !== 8) return null;
    }
    var turn = (parts[1] === "b") ? "b" : "w";
    var cStr = parts[2] || "-";
    var cast = {
      K: cStr.indexOf("K") !== -1,
      Q: cStr.indexOf("Q") !== -1,
      k: cStr.indexOf("k") !== -1,
      q: cStr.indexOf("q") !== -1
    };
    return { board: b, turn: turn, castling: cast };
  }

  function castlingAvailability(b, flag) {
    /* Standard chess home-square rules only */
    if (flag === "K") {
      if (b[7][4] !== "wK") return { ok: false, reason: "Castling right unavailable: white king must be on e1." };
      if (b[7][7] !== "wR") return { ok: false, reason: "Castling right unavailable: white rook must be on h1." };
      return { ok: true };
    }
    if (flag === "Q") {
      if (b[7][4] !== "wK") return { ok: false, reason: "Castling right unavailable: white king must be on e1." };
      if (b[7][0] !== "wR") return { ok: false, reason: "Castling right unavailable: white rook must be on a1." };
      return { ok: true };
    }
    if (flag === "k") {
      if (b[0][4] !== "bK") return { ok: false, reason: "Castling right unavailable: black king must be on e8." };
      if (b[0][7] !== "bR") return { ok: false, reason: "Castling right unavailable: black rook must be on h8." };
      return { ok: true };
    }
    if (flag === "q") {
      if (b[0][4] !== "bK") return { ok: false, reason: "Castling right unavailable: black king must be on e8." };
      if (b[0][0] !== "bR") return { ok: false, reason: "Castling right unavailable: black rook must be on a8." };
      return { ok: true };
    }
    return { ok: false, reason: "Invalid castling flag." };
  }

  function reconcileCastling() {
    var flags = ["K", "Q", "k", "q"];
    for (var i = 0; i < flags.length; i++) {
      var f = flags[i];
      if (state.castling[f] && !castlingAvailability(state.board, f).ok) {
        state.castling[f] = false;
      }
    }
  }

  function buildFen() {
    reconcileCastling();
    var rows = [];
    for (var r = 0; r < 8; r++) {
      var line = "";
      var empty = 0;
      for (var c = 0; c < 8; c++) {
        var p = state.board[r][c];
        if (!p) {
          empty++;
        } else {
          if (empty > 0) { line += String(empty); empty = 0; }
          line += (p.charAt(0) === "w") ? p.charAt(1).toUpperCase() : p.charAt(1).toLowerCase();
        }
      }
      if (empty > 0) line += String(empty);
      rows.push(line);
    }
    var cStr = "";
    if (state.castling.K) cStr += "K";
    if (state.castling.Q) cStr += "Q";
    if (state.castling.k) cStr += "k";
    if (state.castling.q) cStr += "q";
    if (!cStr) cStr = "-";
    return rows.join("/") + " " + state.turn + " " + cStr + " - 0 1";
  }

  /* =========================================================================
     UNDO / REDO & RECENT SAVED POSITIONS
     ========================================================================= */
  function snapshot() {
    return {
      board: cloneBoard(state.board),
      turn: state.turn,
      castling: { K: state.castling.K, Q: state.castling.Q, k: state.castling.k, q: state.castling.q },
      flipped: state.flipped
    };
  }

  function pushUndo() {
    state.undoStack.push(snapshot());
    if (state.undoStack.length > 60) state.undoStack.shift();
    state.redoStack = [];
  }

  function applySnapshot(snap) {
    state.board = cloneBoard(snap.board);
    state.turn = snap.turn;
    state.castling = { K: snap.castling.K, Q: snap.castling.Q, k: snap.castling.k, q: snap.castling.q };
    state.flipped = !!snap.flipped;
  }

  function loadSavedFens() {
    try {
      var raw = localStorage.getItem(SAVED_KEY);
      var arr = raw ? JSON.parse(raw) : [];
      state.savedFens = Array.isArray(arr) ? arr : [];
    } catch (e) {
      state.savedFens = [];
    }
    state.savedIdx = state.savedFens.length - 1;
  }

  function pushSavedFen(fen) {
    if (!fen) return;
    var idx = state.savedFens.indexOf(fen);
    if (idx !== -1) state.savedFens.splice(idx, 1);
    state.savedFens.push(fen);
    if (state.savedFens.length > 30) state.savedFens.shift();
    state.savedIdx = state.savedFens.length - 1;
    try {
      localStorage.setItem(SAVED_KEY, JSON.stringify(state.savedFens));
    } catch (e) {}
  }

  /* =========================================================================
     VALIDATE POSITION BEFORE DONE
     ========================================================================= */
  function validateForDone(fen) {
    var wK = 0, bK = 0, badPawn = false;
    for (var r = 0; r < 8; r++) {
      for (var c = 0; c < 8; c++) {
        var p = state.board[r][c];
        if (p === "wK") wK++;
        else if (p === "bK") bK++;
        if ((r === 0 || r === 7) && (p === "wP" || p === "bP")) badPawn = true;
      }
    }
    if (wK !== 1 || bK !== 1) {
      return { ok: false, msg: "Position must have exactly 1 White King and 1 Black King." };
    }
    if (badPawn) {
      return { ok: false, msg: "Pawns cannot be placed on rank 1 or rank 8." };
    }
    if (typeof window.Chess === "function") {
      try {
        var testG = new window.Chess();
        if (!testG.load(fen)) {
          return { ok: false, msg: "Invalid chess position FEN." };
        }
        /* Ensure the side NOT to move is not already in check */
        var toks = fen.split(" ");
        toks[1] = (toks[1] === "w") ? "b" : "w";
        var oppG = new window.Chess();
        if (oppG.load(toks.join(" ")) && typeof oppG.in_check === "function" && oppG.in_check()) {
          return { ok: false, msg: "The non-moving side's king cannot already be in check." };
        }
      } catch (e) {}
    }
    return { ok: true };
  }

  /* =========================================================================
     SWAP SIDES + PAWN DIRECTION ARROWS
     ========================================================================= */
  function showPawnDirectionArrows() {
    var layer = document.getElementById("jc-be-arrows-layer");
    if (!layer) return;
    /* White pawns move toward rank 8 (r=0), Black pawns move toward rank 1 (r=7) */
    var wUp = !state.flipped;
    var svg = [
      '<svg viewBox="0 0 800 800" style="width:100%;height:100%;display:block;">',
      '  <defs>',
      '    <marker id="jcBeArrW" markerWidth="6" markerHeight="6" refX="4" refY="3" orient="auto">',
      '      <path d="M0,0 L6,3 L0,6 Z" fill="rgba(129,182,76,0.88)"/>',
      '    </marker>',
      '    <marker id="jcBeArrB" markerWidth="6" markerHeight="6" refX="4" refY="3" orient="auto">',
      '      <path d="M0,0 L6,3 L0,6 Z" fill="rgba(240,193,92,0.88)"/>',
      '    </marker>',
      '  </defs>',
      '  <line x1="250" y1="' + (wUp ? 640 : 160) + '" x2="250" y2="' + (wUp ? 440 : 360) + '" stroke="rgba(129,182,76,0.85)" stroke-width="14" stroke-linecap="round" marker-end="url(#jcBeArrW)"/>',
      '  <line x1="550" y1="' + (wUp ? 160 : 640) + '" x2="550" y2="' + (wUp ? 360 : 440) + '" stroke="rgba(240,193,92,0.85)" stroke-width="14" stroke-linecap="round" marker-end="url(#jcBeArrB)"/>',
      '</svg>'
    ].join("");
    layer.innerHTML = svg;
    if (state.arrowTimer) clearTimeout(state.arrowTimer);
    state.arrowTimer = setTimeout(function () {
      layer.innerHTML = "";
    }, 2400);
  }

  function performSwapSides() {
    pushUndo();
    var nb = emptyBoard();
    for (var r = 0; r < 8; r++) {
      for (var c = 0; c < 8; c++) {
        nb[7 - r][7 - c] = state.board[r][c];
      }
    }
    state.board = nb;
    state.flipped = !state.flipped;
    reconcileCastling();
    sfx("notify");
    renderAll();
    showPawnDirectionArrows();
    showToast("Sides swapped — arrows show pawn direction", "ok");
  }

  /* =========================================================================
     RENDERING
     ========================================================================= */
  function renderPaletteIcons() {
    var wTurn = document.getElementById("jc-be-turn-w");
    var bTurn = document.getElementById("jc-be-turn-b");
    if (wTurn) {
      wTurn.className = "jc-be-turn-btn" + (state.turn === "w" ? " active" : "");
      applyPieceVisual(wTurn.firstChild, "wP");
    }
    if (bTurn) {
      bTurn.className = "jc-be-turn-btn" + (state.turn === "b" ? " active" : "");
      applyPieceVisual(bTurn.firstChild, "bP");
    }

    var er = document.getElementById("jc-be-eraser-btn");
    if (er) er.className = "jc-be-eraser-btn" + (state.tool === "erase" ? " active" : "");

    var palBtns = document.querySelectorAll(".jc-be-pal-btn");
    for (var i = 0; i < palBtns.length; i++) {
      var btn = palBtns[i];
      var code = btn.getAttribute("data-piece");
      btn.className = "jc-be-pal-btn" + (code.charAt(0) === "b" ? " black-row" : "") + (state.tool === code ? " active" : "");
      applyPieceVisual(btn.firstChild, code);
    }
  }

  function renderCastlingButtons() {
    reconcileCastling();
    var flags = ["K", "Q", "k", "q"];
    for (var i = 0; i < flags.length; i++) {
      var f = flags[i];
      var btn = document.getElementById("jc-be-cast-" + f);
      if (!btn) continue;
      var avail = castlingAvailability(state.board, f).ok;
      btn.className = "jc-be-castle-btn" + (state.castling[f] ? " active" : "") + (!avail ? " unavailable" : "");
    }
  }

  function renderBoardGrid(popR, popC) {
    var boardEl = document.getElementById("jc-be-board");
    if (!boardEl) return;

    if (state.boardTheme.textured && state.boardTheme.boardBgImg) {
      boardEl.style.backgroundImage = state.boardTheme.boardBgImg;
      boardEl.style.backgroundColor = state.boardTheme.boardBgColor;
    } else {
      boardEl.style.backgroundImage = "none";
      boardEl.style.backgroundColor = state.boardTheme.darkBg;
    }

    var html = [];
    for (var vr = 0; vr < 8; vr++) {
      for (var vc = 0; vc < 8; vc++) {
        var r = state.flipped ? (7 - vr) : vr;
        var c = state.flipped ? (7 - vc) : vc;
        var isLight = ((r + c) % 2 === 0);
        var sqCls = "jc-be-sq " + (isLight ? "light" : "dark") + (state.boardTheme.textured ? " textured" : "");
        var bgStyle = state.boardTheme.textured ? "" : (' style="background-color:' + (isLight ? state.boardTheme.lightBg : state.boardTheme.darkBg) + ';"');
        var rankLbl = (vc === 0) ? '<span class="jc-be-coord-rank">' + (8 - r) + '</span>' : "";
        var fileLbl = (vr === 7) ? '<span class="jc-be-coord-file">' + FILES[c] + '</span>' : "";
        var p = state.board[r][c];
        var popCls = (popR === r && popC === c) ? " pop-in" : "";
        var pDiv = p ? '<div class="jc-be-piece-el' + popCls + '" data-p="' + p + '"></div>' : "";
        html.push('<div class="' + sqCls + '" data-r="' + r + '" data-c="' + c + '"' + bgStyle + '>' + rankLbl + fileLbl + pDiv + '</div>');
      }
    }
    boardEl.innerHTML = html.join("");

    try { if (typeof window.__jcBeApplyBoardThemeV7 === "function") window.__jcBeApplyBoardThemeV7(boardEl); } catch (e) {}
    var pieces = boardEl.querySelectorAll(".jc-be-piece-el");
    for (var i = 0; i < pieces.length; i++) {
      applyPieceVisual(pieces[i], pieces[i].getAttribute("data-p"));
    }
  }

  function renderFenAndHistory() {
    var fen = buildFen();
    var inp = document.getElementById("jc-be-fen-input");
    if (inp && document.activeElement !== inp) inp.value = fen;
    try { if (typeof window.__jcBeOnEditorFenChanged === "function") window.__jcBeOnEditorFenChanged(fen); } catch (e) {}
    var badge = document.getElementById("jc-be-turn-badge");
    if (badge) {
      badge.className = state.turn;
      badge.textContent = state.turn.toUpperCase();
    }
    var uBtn = document.getElementById("jc-be-undo-btn");
    var rBtn = document.getElementById("jc-be-redo-btn");
    var pBtn = document.getElementById("jc-be-prev-saved");
    var nBtn = document.getElementById("jc-be-next-saved");
    var meta = document.getElementById("jc-be-saved-meta");
    if (uBtn) uBtn.disabled = (state.undoStack.length === 0);
    if (rBtn) rBtn.disabled = (state.redoStack.length === 0);
    if (pBtn) pBtn.disabled = (state.savedFens.length === 0 || state.savedIdx <= 0);
    if (nBtn) nBtn.disabled = (state.savedFens.length === 0 || state.savedIdx >= state.savedFens.length - 1);
    if (meta) {
      meta.textContent = state.savedFens.length ? ("Saved " + (state.savedIdx + 1) + "/" + state.savedFens.length) : "No saved";
    }
  }

  function renderAll(popR, popC) {
    renderBoardGrid(popR, popC);
    renderPaletteIcons();
    renderCastlingButtons();
    renderFenAndHistory();
  }

  /* =========================================================================
     INTERACTION: TAP-TO-PLACE, ERASER SWIPE, DRAG FROM PALETTE OR BOARD
     ========================================================================= */
  function getSquareFromPoint(x, y) {
    var boardEl = document.getElementById("jc-be-board");
    if (!boardEl) return null;
    var rect = boardEl.getBoundingClientRect();
    if (x < rect.left || x > rect.right || y < rect.top || y > rect.bottom) return null;
    var vc = Math.floor(((x - rect.left) / rect.width) * 8);
    var vr = Math.floor(((y - rect.top) / rect.height) * 8);
    if (vc < 0 || vc > 7 || vr < 0 || vr > 7) return null;
    var r = state.flipped ? (7 - vr) : vr;
    var c = state.flipped ? (7 - vc) : vc;
    return { r: r, c: c };
  }

  function setHoverSquare(sq) {
    var boardEl = document.getElementById("jc-be-board");
    if (!boardEl) return;
    var prev = boardEl.querySelectorAll(".hover-target");
    for (var i = 0; i < prev.length; i++) prev[i].classList.remove("hover-target");
    if (!sq) return;
    var target = boardEl.querySelector('[data-r="' + sq.r + '"][data-c="' + sq.c + '"]');
    if (target) target.classList.add("hover-target");
  }

  function showDragGhost(piece, x, y) {
    var g = document.getElementById("jc-be-drag-ghost");
    if (!g) return;
    applyPieceVisual(g, piece);
    g.style.left = x + "px";
    g.style.top = y + "px";
    g.style.display = "block";
  }

  function hideDragGhost() {
    var g = document.getElementById("jc-be-drag-ghost");
    if (g) g.style.display = "none";
  }

  function getPoint(ev) {
    if (ev.changedTouches && ev.changedTouches.length) {
      return { x: ev.changedTouches[0].clientX, y: ev.changedTouches[0].clientY };
    }
    if (ev.touches && ev.touches.length) {
      return { x: ev.touches[0].clientX, y: ev.touches[0].clientY };
    }
    return { x: ev.clientX, y: ev.clientY };
  }

  function onPointerDown(ev) {
    if (!state.isOpen) return;
    var pt = getPoint(ev);

    /* 1. Palette button press -> select piece + prepare drag-from-palette */
    var palBtn = ev.target && ev.target.closest ? ev.target.closest(".jc-be-pal-btn") : null;
    if (palBtn) {
      ev.preventDefault();
      var pCode = palBtn.getAttribute("data-piece");
      state.tool = pCode;
      renderPaletteIcons();
      state.dragging = { piece: pCode, fromPalette: true, fromR: -1, fromC: -1, active: false, startX: pt.x, startY: pt.y };
      return;
    }

    /* 2. Board press */
    var sqEl = ev.target && ev.target.closest ? ev.target.closest(".jc-be-sq") : null;
    if (sqEl) {
      ev.preventDefault();
      var r = parseInt(sqEl.getAttribute("data-r"), 10);
      var c = parseInt(sqEl.getAttribute("data-c"), 10);
      var cur = state.board[r][c];

      if (state.tool === "erase") {
        state.erasingSwipe = true;
        if (cur) {
          pushUndo();
          state.board[r][c] = "";
          sfx("capture");
          renderAll();
        }
        return;
      }

      if (cur) {
        /* Start potential drag of existing piece; if tap without drag, replace/toggle with selected piece */
        state.dragging = { piece: cur, fromPalette: false, fromR: r, fromC: c, active: false, startX: pt.x, startY: pt.y };
      } else {
        /* Empty square -> stamp selected piece immediately */
        pushUndo();
        state.board[r][c] = state.tool;
        sfx("move");
        renderAll(r, c);
      }
    }
  }

  function onPointerMove(ev) {
    if (!state.isOpen) return;
    if (!state.dragging && !state.erasingSwipe) return;
    var pt = getPoint(ev);

    if (state.erasingSwipe) {
      ev.preventDefault();
      var esq = getSquareFromPoint(pt.x, pt.y);
      if (esq && state.board[esq.r][esq.c]) {
        pushUndo();
        state.board[esq.r][esq.c] = "";
        sfx("capture");
        renderAll();
      }
      return;
    }

    var d = state.dragging;
    var dist = Math.abs(pt.x - d.startX) + Math.abs(pt.y - d.startY);
    if (!d.active && dist > 8) {
      d.active = true;
      if (!d.fromPalette) {
        /* Temporarily dim source piece */
        var src = document.querySelector('#jc-be-board [data-r="' + d.fromR + '"][data-c="' + d.fromC + '"] .jc-be-piece-el');
        if (src) src.style.opacity = "0.25";
      }
    }
    if (d.active) {
      ev.preventDefault();
      showDragGhost(d.piece, pt.x, pt.y);
      setHoverSquare(getSquareFromPoint(pt.x, pt.y));
    }
  }

  function onPointerUp(ev) {
    if (!state.isOpen) return;
    if (state.erasingSwipe) {
      state.erasingSwipe = false;
      return;
    }
    if (!state.dragging) return;
    var d = state.dragging;
    state.dragging = null;
    hideDragGhost();
    setHoverSquare(null);

    var pt = getPoint(ev);
    var sq = getSquareFromPoint(pt.x, pt.y);

    if (d.active) {
      /* Completed Drag-and-Drop */
      if (d.fromPalette) {
        if (sq) {
          pushUndo();
          var hadPiece = !!state.board[sq.r][sq.c];
          state.board[sq.r][sq.c] = d.piece;
          sfx(hadPiece ? "capture" : "move");
          renderAll(sq.r, sq.c);
        }
      } else {
        pushUndo();
        state.board[d.fromR][d.fromC] = "";
        if (sq) {
          var cap = !!state.board[sq.r][sq.c] && !(sq.r === d.fromR && sq.c === d.fromC);
          state.board[sq.r][sq.c] = d.piece;
          sfx(cap ? "capture" : "move");
          renderAll(sq.r, sq.c);
        } else {
          /* Dragged off board -> delete piece! */
          sfx("capture");
          renderAll();
        }
      }
      return;
    }

    /* Short tap on an occupied square (not a drag) */
    if (!d.fromPalette) {
      pushUndo();
      if (state.board[d.fromR][d.fromC] === state.tool) {
        state.board[d.fromR][d.fromC] = "";
        sfx("capture");
        renderAll();
      } else {
        state.board[d.fromR][d.fromC] = state.tool;
        sfx("move");
        renderAll(d.fromR, d.fromC);
      }
    }
  }

  /* =========================================================================
     BUILD MODAL DOM ONCE
     ========================================================================= */
  function ensureEditorDOM() {
    if (document.getElementById("jc-be-overlay")) return;

    var ov = document.createElement("div");
    ov.id = "jc-be-overlay";

    var palHtml = [];
    for (var i = 0; i < WHITE_PIECES.length; i++) {
      palHtml.push('<button type="button" class="jc-be-pal-btn" data-piece="' + WHITE_PIECES[i] + '"><div class="jc-be-piece-el"></div></button>');
    }
    for (var j = 0; j < BLACK_PIECES.length; j++) {
      palHtml.push('<button type="button" class="jc-be-pal-btn black-row" data-piece="' + BLACK_PIECES[j] + '"><div class="jc-be-piece-el"></div></button>');
    }

    ov.innerHTML = [
      '<div class="jc-be-wrap">',
      '  <div class="jc-be-head">',
      '    <div class="jc-be-title"><span>\u265E Board Editor</span><span class="jc-be-title-badge">Standard</span></div>',
      '    <div class="jc-be-head-actions">',
      '      <button type="button" class="jc-be-icon-btn" id="jc-be-settings-btn" title="Board Theme, Piece Style & Sound Settings">\u2699 Theme</button>',
      '    </div>',
      '  </div>',

      '  <div class="jc-be-top-controls">',
      '    <div class="jc-be-left-grid">',
      '      <button type="button" class="jc-be-tool-btn green" id="jc-be-reset-btn"><span class="ico">\u21BA</span><span>Reset</span></button>',
      '      <button type="button" class="jc-be-tool-btn danger" id="jc-be-clear-btn"><span class="ico">\uD83D\uDDD1</span><span>Clear</span></button>',
      '      <button type="button" class="jc-be-tool-btn accent" id="jc-be-flip-btn"><span class="ico">\u21C5</span><span>Flip</span></button>',
      '      <button type="button" class="jc-be-tool-btn" id="jc-be-swap-btn"><span class="ico">\u21C4</span><span>Swap sides</span></button>',
      '    </div>',
      '    <div class="jc-be-right-panel">',
      '      <div class="jc-be-subcol">',
      '        <div class="jc-be-sublbl">To move</div>',
      '        <div class="jc-be-turn-col">',
      '          <button type="button" class="jc-be-turn-btn active" id="jc-be-turn-w" title="White to move"><div class="jc-be-piece-el"></div></button>',
      '          <button type="button" class="jc-be-turn-btn" id="jc-be-turn-b" title="Black to move"><div class="jc-be-piece-el"></div></button>',
      '        </div>',
      '      </div>',
      '      <div class="jc-be-subcol">',
      '        <div class="jc-be-sublbl">Castling \u2022 <span>Standard</span></div>',
      '        <div class="jc-be-castle-grid">',
      '          <button type="button" class="jc-be-castle-btn" id="jc-be-cast-K" data-flag="K">O-O</button>',
      '          <button type="button" class="jc-be-castle-btn" id="jc-be-cast-Q" data-flag="Q">O-O-O</button>',
      '          <button type="button" class="jc-be-castle-btn" id="jc-be-cast-k" data-flag="k">O-O</button>',
      '          <button type="button" class="jc-be-castle-btn" id="jc-be-cast-q" data-flag="q">O-O-O</button>',
      '        </div>',
      '      </div>',
      '    </div>',
      '  </div>',

      '  <div class="jc-be-board-shell">',
      '    <div id="jc-be-board"></div>',
      '    <div id="jc-be-arrows-layer"></div>',
      '  </div>',
      '  <div id="jc-be-editor-eval-wrap" title="Live Engine Evaluation">',
      '    <div id="jc-be-editor-eval-fill"></div>',
      '    <span id="jc-be-editor-eval-label">0.00</span>',
      '    <span id="jc-be-editor-eval-tag">Live Eval</span>',
      '  </div>',

      '  <div class="jc-be-palette">',
      '    <button type="button" class="jc-be-eraser-btn" id="jc-be-eraser-btn" title="Erase pieces (tap or swipe)"><span>\u232B</span><small>Erase</small></button>',
      '    <div class="jc-be-pieces-grid">' + palHtml.join("") + '</div>',
      '  </div>',

      '  <div class="jc-be-fen-box">',
      '    <div class="jc-be-fen-top">',
      '      <span class="jc-be-fen-lbl">FEN POSITION</span>',
      '      <div class="jc-be-fen-btns">',
      '        <button type="button" class="jc-be-mini-btn" id="jc-be-paste-fen">Paste Copied Fen</button>',
      '        <button type="button" class="jc-be-mini-btn copy" id="jc-be-copy-fen">Copy Fen</button>',
      '      </div>',
      '    </div>',
      '    <div class="jc-be-fen-input-row">',
      '      <div id="jc-be-turn-badge" class="w">W</div>',
      '      <input type="text" id="jc-be-fen-input" spellcheck="false" autocomplete="off" />',
      '    </div>',
      '  </div>',

      '  <div class="jc-be-hist-row">',
      '    <div class="jc-be-hist-group">',
      '      <button type="button" class="jc-be-hist-btn" id="jc-be-undo-btn" title="Undo edit">\u21B6 Undo</button>',
      '      <button type="button" class="jc-be-hist-btn" id="jc-be-redo-btn" title="Redo edit">\u21B7 Redo</button>',
      '    </div>',
      '    <div class="jc-be-hist-group">',
      '      <span class="jc-be-saved-meta" id="jc-be-saved-meta"></span>',
      '      <button type="button" class="jc-be-hist-btn" id="jc-be-prev-saved" title="Previous saved position">\u25C0</button>',
      '      <button type="button" class="jc-be-hist-btn" id="jc-be-next-saved" title="Next saved position">\u25B6</button>',
      '    </div>',
      '  </div>',

      '  <div class="jc-be-footer">',
      '    <button type="button" class="jc-be-foot-btn cancel" id="jc-be-cancel-btn">CANCEL</button>',
      '    <button type="button" class="jc-be-foot-btn done" id="jc-be-done-btn">DONE</button>',
      '  </div>',
      '</div>',

      '<div id="jc-be-drag-ghost"></div>',
      '<div id="jc-be-toast"></div>',

      '<div id="jc-be-swap-modal">',
      '  <div class="jc-be-swap-card">',
      '    <h3>Pieces on the wrong sides?</h3>',
      '    <p>Use this when White and Black are set up on each other\'s half of the board. For example, White\'s pawns are on the 7th rank instead of the 2nd.</p>',
      '    <p>After the swap, arrows show which way the pawns move, so you can check the board is the right way round.</p>',
      '    <div class="jc-be-swap-actions">',
      '      <button type="button" class="jc-be-swap-cancel" id="jc-be-swap-cancel">Cancel</button>',
      '      <button type="button" class="jc-be-swap-confirm" id="jc-be-swap-confirm">Swap sides</button>',
      '    </div>',
      '  </div>',
      '</div>'
    ].join("\n");

    document.body.appendChild(ov);
    bindEditorEvents(ov);
  }

  function bindEditorEvents(ov) {
    /* Pointer / Touch Events */
    ov.addEventListener("mousedown", onPointerDown, false);
    window.addEventListener("mousemove", onPointerMove, false);
    window.addEventListener("mouseup", onPointerUp, false);
    ov.addEventListener("touchstart", onPointerDown, { passive: false });
    window.addEventListener("touchmove", onPointerMove, { passive: false });
    window.addEventListener("touchend", onPointerUp, false);

    /* Eraser */
    document.getElementById("jc-be-eraser-btn").onclick = function () {
      state.tool = "erase";
      sfx("notify");
      renderPaletteIcons();
    };

    /* Reset */
    document.getElementById("jc-be-reset-btn").onclick = function () {
      pushUndo();
      var p = parseFen(START_FEN);
      state.board = p.board;
      state.turn = p.turn;
      state.castling = p.castling;
      sfx("notify");
      renderAll();
    };

    /* Clear */
    document.getElementById("jc-be-clear-btn").onclick = function () {
      pushUndo();
      var p = parseFen(EMPTY_FEN);
      state.board = p.board;
      state.turn = p.turn;
      state.castling = p.castling;
      sfx("capture");
      renderAll();
    };

    /* Flip (Animated) */
    document.getElementById("jc-be-flip-btn").onclick = function () {
      var bEl = document.getElementById("jc-be-board");
      state.flipped = !state.flipped;
      sfx("notify");
      if (bEl) {
        bEl.classList.add("flipping");
        setTimeout(function () {
          renderBoardGrid();
          bEl.classList.remove("flipping");
        }, 120);
      } else {
        renderBoardGrid();
      }
    };

    /* Swap sides confirmation modal */
    var swapModal = document.getElementById("jc-be-swap-modal");
    document.getElementById("jc-be-swap-btn").onclick = function () {
      swapModal.classList.add("open");
    };
    document.getElementById("jc-be-swap-cancel").onclick = function () {
      swapModal.classList.remove("open");
    };
    document.getElementById("jc-be-swap-confirm").onclick = function () {
      swapModal.classList.remove("open");
      performSwapSides();
    };

    /* To move */
    document.getElementById("jc-be-turn-w").onclick = function () {
      if (state.turn !== "w") { pushUndo(); state.turn = "w"; sfx("notify"); renderPaletteIcons(); renderFenAndHistory(); }
    };
    document.getElementById("jc-be-turn-b").onclick = function () {
      if (state.turn !== "b") { pushUndo(); state.turn = "b"; sfx("notify"); renderPaletteIcons(); renderFenAndHistory(); }
    };

    /* Standard Castling toggles with validation toast */
    var cFlags = ["K", "Q", "k", "q"];
    for (var i = 0; i < cFlags.length; i++) {
      (function (flag) {
        document.getElementById("jc-be-cast-" + flag).onclick = function () {
          if (state.castling[flag]) {
            pushUndo();
            state.castling[flag] = false;
            sfx("notify");
            renderCastlingButtons();
            renderFenAndHistory();
          } else {
            var chk = castlingAvailability(state.board, flag);
            if (!chk.ok) {
              sfx("illegal");
              showToast(chk.reason, "err");
              return;
            }
            pushUndo();
            state.castling[flag] = true;
            sfx("notify");
            renderCastlingButtons();
            renderFenAndHistory();
          }
        };
      })(cFlags[i]);
    }

    /* Live editable FEN input */
    var fenInp = document.getElementById("jc-be-fen-input");
    fenInp.onchange = function () {
      var parsed = parseFen(fenInp.value);
      if (!parsed) {
        sfx("illegal");
        showToast("Invalid FEN string", "err");
        renderFenAndHistory();
        return;
      }
      pushUndo();
      state.board = parsed.board;
      state.turn = parsed.turn;
      state.castling = parsed.castling;
      sfx("notify");
      renderAll();
    };

    /* Copy FEN */
    document.getElementById("jc-be-copy-fen").onclick = function () {
      var fen = buildFen();
      function doneCopy() {
        sfx("notify");
        showToast("FEN copied to clipboard!", "ok");
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(fen).then(doneCopy, function () {
          try { fenInp.select(); document.execCommand("copy"); doneCopy(); } catch (e) {}
        });
      } else {
        try { fenInp.select(); document.execCommand("copy"); doneCopy(); } catch (e) {}
      }
    };

    /* Paste Copied FEN */
    document.getElementById("jc-be-paste-fen").onclick = function () {
      function applyPasted(txt) {
        var parsed = parseFen(txt);
        if (!parsed) {
          sfx("illegal");
          showToast("Clipboard does not contain a valid FEN", "err");
          return;
        }
        pushUndo();
        state.board = parsed.board;
        state.turn = parsed.turn;
        state.castling = parsed.castling;
        sfx("notify");
        renderAll();
        showToast("FEN pasted!", "ok");
      }
      if (navigator.clipboard && navigator.clipboard.readText) {
        navigator.clipboard.readText().then(function (txt) {
          if (txt && txt.trim()) applyPasted(txt);
          else {
            var manual = window.prompt("Paste FEN string:", buildFen());
            if (manual) applyPasted(manual);
          }
        }, function () {
          var manual = window.prompt("Paste FEN string:", buildFen());
          if (manual) applyPasted(manual);
        });
      } else {
        var manual = window.prompt("Paste FEN string:", buildFen());
        if (manual) applyPasted(manual);
      }
    };

    /* Undo / Redo */
    document.getElementById("jc-be-undo-btn").onclick = function () {
      if (!state.undoStack.length) return;
      state.redoStack.push(snapshot());
      applySnapshot(state.undoStack.pop());
      sfx("notify");
      renderAll();
    };
    document.getElementById("jc-be-redo-btn").onclick = function () {
      if (!state.redoStack.length) return;
      state.undoStack.push(snapshot());
      applySnapshot(state.redoStack.pop());
      sfx("notify");
      renderAll();
    };

    /* Saved Recent Positions Prev / Next */
    document.getElementById("jc-be-prev-saved").onclick = function () {
      if (state.savedIdx <= 0) return;
      state.savedIdx--;
      var p = parseFen(state.savedFens[state.savedIdx]);
      if (p) {
        pushUndo();
        state.board = p.board; state.turn = p.turn; state.castling = p.castling;
        sfx("notify");
        renderAll();
      }
    };
    document.getElementById("jc-be-next-saved").onclick = function () {
      if (state.savedIdx >= state.savedFens.length - 1) return;
      state.savedIdx++;
      var p = parseFen(state.savedFens[state.savedIdx]);
      if (p) {
        pushUndo();
        state.board = p.board; state.turn = p.turn; state.castling = p.castling;
        sfx("notify");
        renderAll();
      }
    };

    /* Open Johnny Chess's own Settings modal & re-sync theme/pieces/sound live! */
    document.getElementById("jc-be-settings-btn").onclick = function () {
      var opened = false;
      if (typeof window.openModal === "function" && document.getElementById("settings-modal")) {
        try {
          var sm = document.getElementById("settings-modal");
          sm.style.zIndex = "99990";
          window.openModal("settings-modal");
          opened = true;
        } catch (e) {}
      }
      if (!opened) {
        var sBtn = document.querySelector('[onclick*="settings-modal"], #settings-btn, .settings-btn');
        if (sBtn) {
          var sm2 = document.getElementById("settings-modal");
          if (sm2) sm2.style.zIndex = "99990";
          sBtn.click();
        }
      }
    };

    /* Live sync whenever user changes any Theme / Piece / Sound / Animation control in Settings */
    document.addEventListener("change", function () {
      if (!state.isOpen) return;
      setTimeout(function () {
        detectLiveThemeAndPieces();
        renderAll();
      }, 120);
    }, true);
    document.addEventListener("click", function (ev) {
      if (!state.isOpen) return;
      var inSettings = ev.target && ev.target.closest && ev.target.closest("#settings-modal");
      if (inSettings) {
        setTimeout(function () {
          detectLiveThemeAndPieces();
          renderAll();
        }, 140);
      }
    }, true);

    /* CANCEL */
    document.getElementById("jc-be-cancel-btn").onclick = function () {
      window.closeJohnnyBoardEditor();
    };

    /* DONE -> Validate & Load into Johnny Chess Main Board */
    document.getElementById("jc-be-done-btn").onclick = function () {
      var fen = buildFen();
      var v = validateForDone(fen);
      if (!v.ok) {
        sfx("illegal");
        showToast(v.msg, "err");
        return;
      }
      pushSavedFen(fen);
      applyFenToMainBoard(fen);
      sfx("start");
      window.closeJohnnyBoardEditor();
    };
  }

  function applyFenToMainBoard(fen) {
    /* Exit Tactics cleanly if active so custom position loads on main Analysis/Play board */
    try {
      if (document.body.classList.contains("jc-tactics-active") && typeof window.exitNativeTacticsMode === "function") {
        window.exitNativeTacticsMode();
      }
    } catch (e) {}

    var g = null;
    try { if (typeof game !== "undefined" && game) g = game; } catch (e) {}
    if (!g && window.game) g = window.game;

    if (g && typeof g.load === "function") {
      g.load(fen);
      try { window.selectedSquare = null; window.currentLegalMoves = []; } catch (e) {}
      try { if (typeof selectedSquare !== "undefined") selectedSquare = null; } catch (e) {}
      try { if (typeof currentLegalMoves !== "undefined") currentLegalMoves = []; } catch (e) {}
      try { if (typeof clearArrows === "function") clearArrows(); } catch (e) {}

      /* Reset game history cleanly to the new custom FEN */
      var initRec = {
        fen: g.fen(),
        move: null,
        moveObj: null,
        evalScore: 50.0,
        evalText: "0.0",
        cp: 0
      };
      try {
        if (typeof gameHistory !== "undefined") { gameHistory = [initRec]; historyIndex = 0; }
      } catch (e) {}
      window.gameHistory = [initRec];
      window.historyIndex = 0;

      /* Switch to Free Analysis / Practice mode so user can explore or play vs Stockfish */
      try { if (typeof gameMode !== "undefined") gameMode = "analysis"; } catch (e) {}
      window.gameMode = "analysis";
      try { window.currentBoardOrientation = state.flipped ? "b" : "w"; } catch (e) {}

      if (typeof window.renderBoard === "function") window.renderBoard();
      if (typeof window.updateStatus === "function") window.updateStatus();
      var fenBox = document.getElementById("fen-input") || document.getElementById("fen-box");
      if (fenBox) fenBox.value = g.fen();
      var stEl = document.getElementById("status");
      if (stEl) stEl.textContent = "Custom position loaded — " + (g.turn() === "w" ? "White" : "Black") + " to move";
    }
  }

  /* =========================================================================
     PUBLIC OPEN / CLOSE + MENU INJECTION
     ========================================================================= */
  window.openJohnnyBoardEditor = function (initialFen) {
    ensureEditorDOM();
    loadSavedFens();
    detectLiveThemeAndPieces();

    var startStr = initialFen;
    if (!startStr) {
      try {
        var g = (typeof game !== "undefined" && game) ? game : window.game;
        if (g && typeof g.fen === "function") startStr = g.fen();
      } catch (e) {}
    }
    var parsed = parseFen(startStr) || parseFen(START_FEN);
    state.board = parsed.board;
    state.turn = parsed.turn;
    state.castling = parsed.castling;
    state.flipped = (window.currentBoardOrientation === "b");
    state.undoStack = [];
    state.redoStack = [];
    state.isOpen = true;

    /* Close side menu/drawer if open */
    var openMenus = document.querySelectorAll(".drawer.open, .sidebar.open, #side-menu.open, .nav-drawer.open");
    for (var i = 0; i < openMenus.length; i++) openMenus[i].classList.remove("open");

    var ov = document.getElementById("jc-be-overlay");
    ov.classList.add("open");
    renderAll();
  };

  window.closeJohnnyBoardEditor = function () {
    state.isOpen = false;
    var ov = document.getElementById("jc-be-overlay");
    if (ov) ov.classList.remove("open");
    var sm = document.getElementById("jc-be-swap-modal");
    if (sm) sm.classList.remove("open");
  };

  function injectMenuEntry() { return; /* replaced by JC_BE_SIDEBAR_MENU_FIX_V3 */
    if (document.getElementById("jc-menu-board-editor")) return;

    /* 1. Try injecting cleanly into Johnny Chess's existing menu/drawer alongside Analysis / Puzzles / Openings */
    var candidates = document.querySelectorAll("button, a, div[onclick], li");
    var anchor = null;
    for (var i = 0; i < candidates.length; i++) {
      var el = candidates[i];
      if (el.closest && el.closest("#jc-be-overlay")) continue;
      var txt = (el.textContent || "").replace(/\s+/g, " ").trim();
      if (/^(Opening Academy|Openings|Analysis Board|Puzzles|Games Archive|Analyze Game)$/i.test(txt) && el.parentElement) {
        anchor = el;
        break;
      }
    }

    if (anchor && anchor.parentElement) {
      var clone = anchor.cloneNode(true);
      clone.id = "jc-menu-board-editor";
      clone.removeAttribute("onclick");
      clone.innerHTML = "\u265E Board Editor";
      clone.title = "Set up custom position (FEN / Board Editor)";
      clone.onclick = function (e) {
        if (e) { e.preventDefault(); e.stopPropagation(); }
        window.openJohnnyBoardEditor();
      };
      anchor.parentElement.insertBefore(clone, anchor.nextSibling);
      return;
    }

    /* 2. Clean fallback: add compact pill right beside the top Settings/Controls buttons */
    var settingsTrigger = document.querySelector('[onclick*="settings-modal"], #settings-btn');
    if (settingsTrigger && settingsTrigger.parentElement) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.id = "jc-menu-board-editor";
      btn.textContent = "\u265E Editor";
      btn.title = "Board Editor (Set up custom position)";
      btn.style.cssText = "background:#262420;border:1px solid #444038;color:#f0c15c;border-radius:8px;padding:5px 9px;font-size:11.5px;font-weight:700;cursor:pointer;margin-right:4px;";
      btn.onclick = function () { window.openJohnnyBoardEditor(); };
      settingsTrigger.parentElement.insertBefore(btn, settingsTrigger);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () { setTimeout(injectMenuEntry, 150); });
  } else {
    setTimeout(injectMenuEntry, 150);
  }
  window.addEventListener("load", function () { setTimeout(injectMenuEntry, 300); });
})();

/* JC_BE_SIDEBAR_MENU_FIX_V4 */
(function () {
  "use strict";

  function closeSidebarDrawer() {
    try {
      var drawer = document.querySelector("#side-menu, #sidebar, .sidebar, .side-menu, .nav-drawer, .drawer");
      if (drawer) drawer.classList.remove("open", "active", "show");
      var btns = document.querySelectorAll("button, span, div");
      for (var i = 0; i < btns.length; i++) {
        var b = btns[i];
        if (b.closest && b.closest("#jc-be-overlay")) continue;
        var t = (b.textContent || "").trim();
        var meta = ((b.getAttribute && b.getAttribute("onclick")) || "") + " " + (b.id || "") + " " + (b.className || "");
        if ((t === "×" || t === "✕" || t === "X") && /menu|drawer|side/i.test(meta)) {
          b.click();
          return;
        }
      }
      if (typeof window.closeMenu === "function") window.closeMenu();
    } catch (e) {}
  }

  function placeCleanSidebarBoardEditor() {
    /* Remove any old/stray Board Editor buttons first */
    var oldBtns = document.querySelectorAll("#jc-menu-board-editor");
    for (var k = 0; k < oldBtns.length; k++) {
      if (oldBtns[k].parentNode) oldBtns[k].parentNode.removeChild(oldBtns[k]);
    }

    /* Find "Opening Academy" as position anchor AND a clean dark menu item for exact visual style */
    var els = document.querySelectorAll("button, a, div[onclick], li");
    var openingBtn = null;
    var styleSample = null;
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (!el.parentElement) continue;
      if (el.closest && (el.closest("#jc-be-overlay") || el.closest("#settings-modal"))) continue;
      var txt = (el.textContent || "").replace(/\s+/g, " ").trim().toLowerCase();
      if (!txt || txt.length > 60) continue;
      if (!openingBtn && txt.indexOf("opening academy") !== -1) openingBtn = el;
      if (!styleSample && (txt.indexOf("saved games archive") !== -1 || txt.indexOf("solved puzzles history") !== -1 || txt.indexOf("engine & ui settings") !== -1)) {
        styleSample = el;
      }
    }
    if (!openingBtn || !openingBtn.parentElement) return;
    if (!styleSample) styleSample = openingBtn;

    var cs = window.getComputedStyle(styleSample);
    var btn = document.createElement("button");
    btn.type = "button";
    btn.id = "jc-menu-board-editor";
    btn.title = "Set up custom position (Board Editor)";

    /* Copy exact dark rectangular menu card look from Saved Games Archive / Opening Academy */
    btn.style.setProperty("display", "flex", "important");
    btn.style.setProperty("align-items", "center", "important");
    btn.style.setProperty("justify-content", "space-between", "important");
    btn.style.setProperty("width", "100%", "important");
    btn.style.setProperty("box-sizing", "border-box", "important");
    btn.style.setProperty("background", "#1f1e1a", "important");
    btn.style.setProperty("background-color", (cs.backgroundColor && cs.backgroundColor !== "rgba(0, 0, 0, 0)" && cs.backgroundColor !== "rgb(129, 182, 76)") ? cs.backgroundColor : "#1f1e1a", "important");
    btn.style.setProperty("color", "#f0eee9", "important");
    btn.style.setProperty("border", (cs.border && cs.border !== "0px none rgb(0, 0, 0)") ? cs.border : "1px solid #35322b", "important");
    btn.style.setProperty("border-radius", cs.borderRadius || "10px", "important");
    btn.style.setProperty("padding", (cs.padding && cs.padding !== "0px") ? cs.padding : "12px 14px", "important");
    btn.style.setProperty("min-height", "44px", "important");
    btn.style.setProperty("margin-top", cs.marginTop || "6px", "important");
    btn.style.setProperty("margin-bottom", cs.marginBottom || "6px", "important");
    btn.style.setProperty("font-size", cs.fontSize || "14px", "important");
    btn.style.setProperty("font-weight", cs.fontWeight || "700", "important");
    btn.style.setProperty("cursor", "pointer", "important");
    btn.style.setProperty("text-align", "left", "important");
    btn.style.setProperty("box-shadow", "none", "important");

    btn.innerHTML =
      '<span style="display:inline-flex;align-items:center;gap:10px;">' +
      '  <span style="font-size:16px;line-height:1;color:#f0c15c;">\u265E</span>' +
      '  <span style="color:#f0eee9;">Board Editor</span>' +
      '</span>' +
      '<span style="color:#9e9a8f;font-weight:700;font-size:14px;">\u2192</span>';

    btn.onclick = function (e) {
      if (e) { e.preventDefault(); e.stopPropagation(); }
      closeSidebarDrawer();
      if (typeof window.openJohnnyBoardEditor === "function") {
        window.openJohnnyBoardEditor();
      }
    };

    openingBtn.parentElement.insertBefore(btn, openingBtn);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () { setTimeout(placeCleanSidebarBoardEditor, 180); });
  } else {
    setTimeout(placeCleanSidebarBoardEditor, 180);
  }
  window.addEventListener("load", function () { setTimeout(placeCleanSidebarBoardEditor, 420); });
})();
/* END_JC_BE_SIDEBAR_MENU_FIX_V4 */

/* JC_BE_POST_DONE_ENGINE_V6 */
(function () {
  "use strict";

  var KNOWN_EVAL_FILL_IDS = ["eval-fill"];
  var KNOWN_EVAL_TEXT_IDS = ["eval-wrapper", "eval-text-top", "eval-fill", "eval-text-bottom"];

  /* =========================================================================
     A. 100% FOOLPROOF LIVE PIECE STYLE DETECTOR (Glass, Club, Gothic, Wood,
        Classic, 3D Wood, 3D Staunton, Icy Sea, Tournament, Marble, Bases, Neo!)
     ========================================================================= */
  function getG() {
    try { if (typeof game !== "undefined" && game) return game; } catch (e) {}
    return window.game || null;
  }

  function cleanBgUrl(bg) {
    if (!bg || bg === "none") return "";
    var m = bg.match(/url\(["']?([^"')]+)["']?\)/i);
    return m ? m[1] : "";
  }

  function deriveTemplateFromKnownPiece(url, code) {
    if (!url || !code || url.indexOf("data:") === 0) return null;
    var qIdx = url.indexOf("?");
    var pathPart = (qIdx !== -1) ? url.slice(0, qIdx) : url;
    var queryPart = (qIdx !== -1) ? url.slice(qIdx) : "";
    var sl = pathPart.lastIndexOf("/");
    var dir = (sl !== -1) ? pathPart.slice(0, sl + 1) : "";
    var fname = (sl !== -1) ? pathPart.slice(sl + 1) : pathPart;
    var dot = fname.lastIndexOf(".");
    var stem = (dot !== -1) ? fname.slice(0, dot) : fname;
    var ext = (dot !== -1) ? (fname.slice(dot) + queryPart) : queryPart;

    var cLow = code.charAt(0).toLowerCase();
    var pLow = code.charAt(1).toLowerCase();
    var cUp = cLow.toUpperCase();
    var pUp = pLow.toUpperCase();

    /* Exact match for 2-char or 3-char piece names: wK, wk, WK, w_k, w-k, w_K, etc. */
    var m = stem.match(/^([wbWB])([_-]?)([kqrbnpKQRBNP])$/);
    if (m && m[1].toLowerCase() === cLow && m[3].toLowerCase() === pLow) {
      return {
        prefix: dir,
        sep: m[2] || "",
        cUpper: (m[1] === cUp),
        pUpper: (m[3] === pUp),
        ext: ext
      };
    }
    /* Match suffixed piece names like club_wk.png or piece-wK.svg */
    var m2 = stem.match(/^(.*[_-])([wbWB])([_-]?)([kqrbnpKQRBNP])$/);
    if (m2 && m2[2].toLowerCase() === cLow && m2[4].toLowerCase() === pLow) {
      return {
        prefix: dir + m2[1],
        sep: m2[3] || "",
        cUpper: (m2[2] === cUp),
        pUpper: (m2[4] === pUp),
        ext: ext
      };
    }
    return null;
  }

  window.__jcBeDeepDetectPieces = function () {
    var st = window.__jcBeState;
    if (!st) return;
    st.exactPieceMap = {};
    st.exactSvgMap = {};

    var mainBoard = document.getElementById("board");
    var g = getG();
    var tpl = null;

    /* 1. Scan live #board squares using game.get(sq) so we KNOW the exact piece on each square! */
    if (mainBoard) {
      var sqs = mainBoard.querySelectorAll("[data-square]");
      for (var i = 0; i < sqs.length; i++) {
        var sqEl = sqs[i];
        var sqName = sqEl.getAttribute("data-square") || "";
        var code = "";
        if (g && typeof g.get === "function" && sqName.length === 2) {
          var gp = g.get(sqName);
          if (gp && gp.color && gp.type) code = gp.color + gp.type.toUpperCase();
        }

        /* Check <img> inside square */
        var img = sqEl.querySelector("img");
        if (img) {
          var src = img.currentSrc || img.getAttribute("src") || "";
          if (src) {
            if (code) st.exactPieceMap[code] = src;
            if (!tpl && code) tpl = deriveTemplateFromKnownPiece(src, code);
            if (!tpl) {
              var mg = src.match(/^(.*)([wb])([_-]?)([kqrbnp])(\.(?:svg|png|webp|jpg)(?:\?.*)?)$/i);
              if (mg) tpl = { prefix: mg[1], sep: mg[3] || "", cUpper: (mg[2] === mg[2].toUpperCase()), pUpper: (mg[4] === mg[4].toUpperCase()), ext: mg[5] };
            }
          }
          continue;
        }

        /* Check inline <svg> inside square */
        var svgEl = sqEl.querySelector("svg");
        if (svgEl && code) {
          st.exactSvgMap[code] = svgEl.outerHTML;
          continue;
        }

        /* Check any child div/span with background-image */
        var kids = sqEl.querySelectorAll("div, span");
        for (var k = 0; k < kids.length; k++) {
          var kd = kids[k];
          var bg = (kd.style && kd.style.backgroundImage) || "";
          if ((!bg || bg === "none") && window.getComputedStyle) {
            bg = window.getComputedStyle(kd).backgroundImage || "";
          }
          var u = cleanBgUrl(bg);
          if (u) {
            if (code) st.exactPieceMap[code] = u;
            if (!tpl && code) tpl = deriveTemplateFromKnownPiece(u, code);
            if (!tpl) {
              var mbg = u.match(/^(.*)([wb])([_-]?)([kqrbnp])(\.(?:svg|png|webp|jpg)(?:\?.*)?)$/i);
              if (mbg) tpl = { prefix: mbg[1], sep: mbg[3] || "", cUpper: (mbg[2] === mbg[2].toUpperCase()), pUpper: (mbg[4] === mbg[4].toUpperCase()), ext: mbg[5] };
            }
            break;
          }
        }
      }
    }

    /* 2. Check Chess.com piece theme dropdown directly if still not detected */
    if (!tpl) {
      var sels = document.querySelectorAll("select");
      for (var s = 0; s < sels.length; s++) {
        var sel = sels[s];
        var labelTxt = "";
        if (sel.options && sel.selectedIndex >= 0) {
          labelTxt = (sel.options[sel.selectedIndex].text || "") + " " + (sel.value || "");
        }
        if (/glass|club|gothic|wood|classic|staunton|icy|tournament|marble|bases|merida|neo/i.test(labelTxt) && /piece/i.test((sel.id || "") + " " + (sel.name || "") + " " + ((sel.parentElement && sel.parentElement.textContent) || ""))) {
          var val = String(sel.value || "").trim();
          if (val && val.indexOf("http") === 0) {
            tpl = { prefix: val.replace(/\/?$/, "/"), sep: "", cUpper: false, pUpper: false, ext: ".png" };
          } else if (val) {
            /* Try standard Chess.com CDN/local folder pattern used by Johnny Chess */
            var slug = val.toLowerCase().replace(/^chess\.com\s*/i, "").replace(/\s+/g, "_");
            if (slug && slug !== "neo" && slug !== "offline") {
              tpl = { prefix: "/static/pieces/" + slug + "/", sep: "", cUpper: false, pUpper: false, ext: ".png" };
            }
          }
          break;
        }
      }
    }

    if (tpl) st.pieceTpl = tpl;
  };

  /* =========================================================================
     B. REAL JOHNNY CHESS BOT ROSTER DISCOVERY (Avatars, Names, ELOs, Styles!)
     ========================================================================= */
  function collectRealBots() {
    var bots = [];
    var seen = {};
    function pushBot(name, elo, avatarHtml, style) {
      var nm = String(name || "").trim();
      if (!nm) return;
      var key = nm.toLowerCase() + "_" + String(elo);
      if (seen[key]) return;
      seen[key] = 1;
      bots.push({
        name: nm,
        elo: parseInt(elo, 10) || 0,
        avatarHtml: avatarHtml || "\uD83E\uDD16",
        style: style || ""
      });
    }

    /* 1. Always include Stockfish Max at top */
    pushBot("Stockfish Max", 0, "\u2699\uFE0F", "3200+ MAX");

    /* 2. Check known global arrays from chessis_bot_ui.js / mod_core.js */
    var globalNames = ["CHESSIS_BOTS", "JOHNNY_BOTS", "BOT_PROFILES", "BOTS", "BOT_LIST", "ALL_BOTS", "bots"];
    for (var gi = 0; gi < globalNames.length; gi++) {
      var arr = window[globalNames[gi]];
      if (Array.isArray(arr) && arr.length) {
        for (var j = 0; j < arr.length; j++) {
          var b = arr[j];
          if (!b || typeof b !== "object") continue;
          var nm = b.name || b.title || b.label || "";
          var el = b.elo || b.rating || b.strength || 1000;
          var ava = "";
          if (b.avatar && /^https?:|^\/|^data:/.test(String(b.avatar))) {
            ava = '<img src="' + b.avatar + '" alt=""/>';
          } else if (b.img && /^https?:|^\/|^data:/.test(String(b.img))) {
            ava = '<img src="' + b.img + '" alt=""/>';
          } else {
            ava = b.avatar || b.emoji || b.icon || "\uD83E\uDD16";
          }
          var st = b.style || b.tag || b.personality || b.desc || "";
          var flag = b.flag ? (" " + b.flag) : "";
          pushBot(nm + flag, el, ava, st);
        }
      }
    }

    /* 3. Scrape live bot cards from Johnny Chess's own New Game Setup modal DOM! */
    var cardNodes = document.querySelectorAll("[data-bot-elo], [data-elo], .bot-card, .jc-bot-card, .chessis-bot-card, #new-game-modal button, #new-game-modal .card");
    for (var ci = 0; ci < cardNodes.length; ci++) {
      var nd = cardNodes[ci];
      if (nd.closest && nd.closest("#jc-be-bot-modal")) continue;
      var txt = (nd.textContent || "").replace(/\s+/g, " ").trim();
      var eloAttr = nd.getAttribute("data-bot-elo") || nd.getAttribute("data-elo") || "";
      var mElo = eloAttr ? [null, eloAttr] : txt.match(/\b([2-9]\d{2}|[1-3]\d{3})\b/);
      if (!mElo) continue;
      var eloNum = parseInt(mElo[1], 10);
      if (eloNum < 200 || eloNum > 3500) continue;
      var nameGuess = nd.getAttribute("data-bot-name") || nd.getAttribute("data-name") || "";
      if (!nameGuess) {
        nameGuess = txt.split(String(eloNum))[0].replace(/[^a-zA-Z0-9\s\-\.\u00C0-\u024F]/g, " ").trim();
      }
      if (!nameGuess || nameGuess.length > 26 || /new game|cancel|start|play/i.test(nameGuess)) continue;
      var imgEl = nd.querySelector("img");
      var avaHtml = imgEl ? ('<img src="' + (imgEl.getAttribute("src") || "") + '" alt=""/>') : "\uD83E\uDD16";
      var styleM = txt.match(/\b(DEFENSIVE|AGGRESSIVE|BALANCED|TACTICAL|POSITIONAL|GAMBIT|CHAOTIC|MASTER|GM|SOLID)\b/i);
      pushBot(nameGuess, eloNum, avaHtml, styleM ? styleM[1].toUpperCase() : "");
    }

    /* 4. Fallback curated Johnny Chess personalities if modal wasn't populated yet */
    if (bots.length < 4) {
      pushBot("Aarav (Beginner)", 400, "\uD83E\uDDD2", "CASUAL");
      pushBot("Min-jun \uD83C\uDDF0\uD83C\uDDF7", 550, "\uD83D\uDEE1\uFE0F", "DEFENSIVE");
      pushBot("Sofia (Rookie)", 800, "\uD83D\uDC69\u200D\uD83C\uDF93", "BALANCED");
      pushBot("Vikram (Club)", 1100, "\u265E", "TACTICAL");
      pushBot("Elena (Sharp)", 1400, "\u2694\uFE0F", "AGGRESSIVE");
      pushBot("Magnus Bot", 1800, "\uD83D\uDC51", "POSITIONAL");
      pushBot("Grandmaster", 2200, "\uD83C\uDFC6", "MASTER");
    }
    return bots;
  }

  /* =========================================================================
     C. LIVE STATE, EDITOR EVAL BAR & BOTTOM MAIN EVAL BAR SYNC
     ========================================================================= */
  var live = {
    active: false,
    mode: "analysis",
    humanSide: "w",
    pvbBot: { name: "Stockfish Max", elo: 0, avatarHtml: "\u2699\uFE0F", style: "MAX" },
    bvbWhite: { name: "Stockfish Max", elo: 0, avatarHtml: "\u2699\uFE0F", style: "MAX" },
    bvbBlack: { name: "Stockfish Max", elo: 0, avatarHtml: "\u2699\uFE0F", style: "MAX" },
    bvbRunning: false,
    lockedOrient: "w",
    lastManualFlipTs: 0,
    lastFen: "",
    reqSeq: 0,
    bvbTimer: null,
    pollTimer: null,
    edEvalTimer: null,
    edEvalSeq: 0,
    pickerKind: "pvb",    // "pvb" | "bvb"
    pickerSlot: "w"       // "w" | "b"
  };

  function evalToWhitePct(cp, mate) {
    if (mate !== null && mate !== undefined) return mate > 0 ? 96 : 4;
    if (typeof cp === "number" && isFinite(cp)) {
      var clamped = Math.max(-1000, Math.min(1000, cp));
      return Math.round(50 + (clamped / 1000) * 44);
    }
    return 50;
  }

  function isFenValidForEval(fen) {
    if (!fen) return false;
    var pl = fen.split(" ")[0] || "";
    var rows = pl.split("/");
    if (rows.length !== 8) return false;
    var wK = 0, bK = 0;
    for (var i = 0; i < pl.length; i++) {
      if (pl.charAt(i) === "K") wK++;
      else if (pl.charAt(i) === "k") bK++;
    }
    if (wK !== 1 || bK !== 1) return false;
    if (/[Pp]/.test(rows[0]) || /[Pp]/.test(rows[7])) return false;
    return true;
  }

  function updateEditorEvalUI(pct, label, tag) {
    var fill = document.getElementById("jc-be-editor-eval-fill");
    var lbl = document.getElementById("jc-be-editor-eval-label");
    var tg = document.getElementById("jc-be-editor-eval-tag");
    if (fill) fill.style.width = Math.max(4, Math.min(96, pct)) + "%";
    if (lbl) lbl.textContent = label;
    if (tg && tag !== undefined) tg.textContent = tag;
  }

  window.__jcBeOnEditorFenChanged = function (fen) {
    var ov = document.getElementById("jc-be-overlay");
    if (!ov || !ov.classList.contains("open")) return;
    if (live.edEvalTimer) clearTimeout(live.edEvalTimer);
    if (!isFenValidForEval(fen)) {
      updateEditorEvalUI(50, "\u2014", "Need both Kings");
      return;
    }
    updateEditorEvalUI(50, "...", "Evaluating...");
    live.edEvalTimer = setTimeout(function () {
      var mySeq = ++live.edEvalSeq;
      queryStockfish(fen, 190, 0, function (res) {
        if (mySeq !== live.edEvalSeq) return;
        if (!res) { updateEditorEvalUI(50, "\u2014", "Illegal pos"); return; }
        var pct = evalToWhitePct(res.cp, res.mate);
        var tag = (res.engine === "unlimited-fallback") ? "Unlimited Eval" : ("SF d" + (res.depth || 12));
        updateEditorEvalUI(pct, res.eval_text || "0.00", tag);
      });
    }, 280);
  };

  function syncMainEvalBar(res) {
    if (!res) return;
    var pct = evalToWhitePct(res.cp, res.mate);
    var txt = res.eval_text || "0.00";
    try { if (typeof window.updateEvalBar === "function") window.updateEvalBar(pct, txt); } catch (e) {}

    var i, el;
    var fillIds = KNOWN_EVAL_FILL_IDS.concat(["eval-fill", "eval-bar-fill", "evalBarFill", "eval-white-bar", "eval-bar-white"]);
    for (i = 0; i < fillIds.length; i++) {
      el = document.getElementById(fillIds[i]);
      if (el) el.style.width = pct + "%";
    }
    var txtIds = KNOWN_EVAL_TEXT_IDS.concat(["eval-text", "eval-score", "eval-val", "eval-bar-text", "eval-label", "eval-bar-score"]);
    for (i = 0; i < txtIds.length; i++) {
      el = document.getElementById(txtIds[i]);
      if (el) el.textContent = txt;
    }

    /* Visual fallback: update the tagged bottom eval bar directly if IDs differed */
    var barWrap = document.querySelector(".jc-main-eval-bar-target");
    if (barWrap) {
      var kids = barWrap.querySelectorAll("div, span");
      for (var j = 0; j < kids.length; j++) {
        var kd = kids[j];
        var t = (kd.textContent || "").trim();
        if (t && /^[+\-]?(\d+\.\d+|M\d+|#M?\d+)$/.test(t) && kd.children.length === 0) {
          kd.textContent = txt;
        }
        var bg = window.getComputedStyle(kd).backgroundColor || "";
        if (/rgb\(\s*(2[2-5]\d|255)\s*,\s*(2[2-5]\d|255)\s*,\s*(2[1-5]\d|255)\s*\)/.test(bg) && kd.offsetHeight >= 10) {
          kd.style.width = pct + "%";
        }
      }
    }
  }

  /* =========================================================================
     D. ORIENTATION LOCK (NO AUTO-FLIP) + CLOCK PAUSE + ON-DEMAND HINT ARROW
     ========================================================================= */
  function getBoardOrient() {
    var b = document.getElementById("board");
    if (b) {
      var firstSq = b.querySelector("[data-square]");
      if (firstSq) {
        var nm = firstSq.getAttribute("data-square") || "";
        if (nm === "h1") return "b";
        if (nm === "a8") return "w";
      }
    }
    return window.currentBoardOrientation || "w";
  }

  document.addEventListener("click", function (ev) {
    var b = ev.target && ev.target.closest ? ev.target.closest("button") : null;
    if (!b || (b.closest && b.closest("#jc-be-overlay"))) return;
    var txt = (b.textContent || "").trim().toLowerCase();
    var oc = (b.getAttribute && b.getAttribute("onclick")) || "";
    if (txt === "flip" || /flip/i.test(oc) || /flip/i.test(b.id || "")) {
      live.lastManualFlipTs = Date.now();
      setTimeout(function () { if (live.active) live.lockedOrient = getBoardOrient(); }, 120);
    }
  }, true);

  function wrapFlipOnce() {
    if (typeof window.flipBoard === "function" && !window.flipBoard.__jcBeWrapped) {
      var origFlip = window.flipBoard;
      var wrapped = function () {
        if (live.active && (Date.now() - live.lastManualFlipTs > 450)) return;
        var res = origFlip.apply(this, arguments);
        if (live.active) live.lockedOrient = getBoardOrient();
        return res;
      };
      wrapped.__jcBeWrapped = true;
      window.flipBoard = wrapped;
    }
  }

  function enforceLockedOrientation() {
    if (!live.active) return;
    if (Date.now() - live.lastManualFlipTs < 700) return;
    var cur = getBoardOrient();
    if (cur && live.lockedOrient && cur !== live.lockedOrient) {
      live.lastManualFlipTs = Date.now();
      if (typeof window.flipBoard === "function") window.flipBoard();
    }
  }

  function pauseMainMatchClock() {
    try { if (typeof timerInterval !== "undefined" && timerInterval) { clearInterval(timerInterval); timerInterval = null; } } catch (e) {}
    try { if (window.timerInterval) { clearInterval(window.timerInterval); window.timerInterval = null; } } catch (e) {}
    try { if (typeof pauseTimer === "function") pauseTimer(); } catch (e) {}
  }

  function clearHintArrow() {
    var old = document.getElementById("jc-be-board-hint-svg");
    if (old && old.parentNode) old.parentNode.removeChild(old);
  }

  function drawHintArrowOnDemand(uci) {
    clearHintArrow();
    if (uci && uci.length >= 4 && typeof window.jcDrawSleekThinArrow === 'function') { window.jcDrawSleekThinArrow(uci.slice(0,2), uci.slice(2,4), 'rgba(255, 170, 0, 0.90)'); return; }
    if (!uci || uci.length < 4) return;
    var boardEl = document.getElementById("board");
    if (!boardEl) return;
    var fEl = boardEl.querySelector('[data-square="' + uci.slice(0, 2) + '"]');
    var tEl = boardEl.querySelector('[data-square="' + uci.slice(2, 4) + '"]');
    if (!fEl || !tEl) return;
    var br = boardEl.getBoundingClientRect();
    if (br.width < 120 || br.height < 120) return;
    var fr = fEl.getBoundingClientRect();
    var tr = tEl.getBoundingClientRect();
    var x1 = ((fr.left + fr.width / 2 - br.left) / br.width) * 100;
    var y1 = ((fr.top + fr.height / 2 - br.top) / br.height) * 100;
    var x2 = ((tr.left + tr.width / 2 - br.left) / br.width) * 100;
    var y2 = ((tr.top + tr.height / 2 - br.top) / br.height) * 100;

    var svgNS = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(svgNS, "svg");
    svg.id = "jc-be-board-hint-svg";
    svg.setAttribute("viewBox", "0 0 100 100");
    svg.innerHTML =
      '<defs><marker id="jcBeSfHead" markerWidth="4" markerHeight="4" refX="2.4" refY="2" orient="auto">' +
      '<path d="M0,0 L4,2 L0,4 Z" fill="rgba(129,182,76,0.95)"/></marker></defs>' +
      '<line x1="' + x1.toFixed(2) + '" y1="' + y1.toFixed(2) + '" x2="' + x2.toFixed(2) + '" y2="' + y2.toFixed(2) +
      '" stroke="rgba(129,182,76,0.9)" stroke-width="2.2" stroke-linecap="round" marker-end="url(#jcBeSfHead)"/>';
    if (window.getComputedStyle(boardEl).position === "static") boardEl.style.position = "relative";
    boardEl.appendChild(svg);
  }

  document.addEventListener("click", function (ev) {
    if (!live.active) return;
    var btn = ev.target && ev.target.closest ? ev.target.closest("button") : null;
    if (!btn || (btn.closest && (btn.closest("#jc-be-overlay") || btn.closest("#jc-be-live-bar") || btn.closest("#jc-be-bot-modal")))) return;
    var txt = (btn.textContent || "").trim().toLowerCase();
    if (txt === "hint" || btn.id === "hint-btn") {
      ev.preventDefault();
      ev.stopImmediatePropagation();
      var g = getG();
      if (!g) return;
      var fenNow = g.fen();
      setLiveText(null, "Calculating Hint...");
      queryStockfish(fenNow, 360, 0, function (res) {
        if (!live.active) return;
        var g2 = getG();
        if (!g2 || g2.fen() !== fenNow) return;
        if (res && res.uci) {
          drawHintArrowOnDemand(res.uci);
          syncMainEvalBar(res);
          setLiveText(res.eval_text || "0.00", "Hint: " + res.uci);
        } else {
          setLiveText("\u2014", "No legal move");
        }
      });
    }
  }, true);

  /* =========================================================================
     E. ENGINE CALL + MOVE APPLICATION
     ========================================================================= */
  function queryStockfish(fen, movetime, elo, onResult) {
    fetch("/api/board_editor/engine", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fen: fen, movetime: movetime || 260, elo: elo || 0 })
    })
    .then(function (r) { return r.json(); })
    .then(function (d) {
      if (d && d.ok && d.uci) onResult(d);
      else onResult(null, (d && d.error) ? d.error : "Engine unavailable");
    })
    .catch(function (err) { onResult(null, String(err || "Network error")); });
  }

  function applyEngineMoveToGame(uci) {
    var g = getG();
    if (!g || !uci || uci.length < 4) return false;
    var mv = g.move({
      from: uci.slice(0, 2),
      to: uci.slice(2, 4),
      promotion: uci.length > 4 ? uci.charAt(4).toLowerCase() : "q"
    });
    if (!mv) return false;
    clearHintArrow();
    var rec = { fen: g.fen(), move: { from: mv.from, to: mv.to }, moveObj: mv };
    try {
      if (Array.isArray(window.gameHistory)) { window.gameHistory.push(rec); window.historyIndex = window.gameHistory.length - 1; }
      if (typeof gameHistory !== "undefined" && Array.isArray(gameHistory) && gameHistory !== window.gameHistory) { gameHistory.push(rec); historyIndex = gameHistory.length - 1; }
    } catch (e) {}
    if (typeof window.renderBoard === "function") window.renderBoard();
    if (typeof window.playSnd === "function") {
      if (g.in_checkmate && g.in_checkmate()) window.playSnd("gameover");
      else if (g.in_check && g.in_check()) window.playSnd("check");
      else if (mv.captured) window.playSnd("capture");
      else window.playSnd("move");
    }
    return true;
  }

  /* =========================================================================
     F. CLEAN EXIT ON X (RETURNS DIRECTLY TO NORMAL CHESS BOARD, NO AUTO-FLIP!)
     ========================================================================= */
  function stopBvb() {
    live.bvbRunning = false;
    if (live.bvbTimer) { clearTimeout(live.bvbTimer); live.bvbTimer = null; }
  }

  function setMainGameMode(m) {
    try { if (typeof gameMode !== "undefined") gameMode = m; } catch (e) {}
    window.gameMode = m;
  }

  function shutdownLiveCustomMode(restoreNormalGame) {
    stopBvb();
    clearHintArrow();
    live.active = false;
    window.__jcBeLockOrientation = false;
    if (live.pollTimer) { clearInterval(live.pollTimer); live.pollTimer = null; }
    var bar = document.getElementById("jc-be-live-bar");
    if (bar) bar.classList.remove("open");
    var bm = document.getElementById("jc-be-bot-modal");
    if (bm) bm.classList.remove("open");
    var oldPill = document.getElementById("jc-be-restore-pill");
    if (oldPill && oldPill.parentNode) oldPill.parentNode.removeChild(oldPill);

    if (restoreNormalGame) {
      /* Restore normal chess cleanly (no leftover 15Q board, no Pass-and-Play auto-flip!) */
      setMainGameMode("bot");
      var g = getG();
      if (g && typeof g.reset === "function") {
        g.reset();
        var initRec = { fen: g.fen(), move: null, moveObj: null, evalScore: 50.0, evalText: "0.0", cp: 0 };
        try { if (typeof gameHistory !== "undefined") { gameHistory = [initRec]; historyIndex = 0; } } catch (e) {}
        window.gameHistory = [initRec];
        window.historyIndex = 0;
        if (typeof window.renderBoard === "function") window.renderBoard();
        if (typeof window.updateStatus === "function") window.updateStatus();
        syncMainEvalBar({ cp: 0, mate: null, eval_text: "0.0" });
        var stEl = document.getElementById("status");
        if (stEl) stEl.textContent = "White's turn";
      }
    }
  }
  window.shutdownJohnnyBoardEditorLive = shutdownLiveCustomMode;

  document.addEventListener("click", function (ev) {
    if (!live.active) return;
    var el = ev.target && ev.target.closest ? ev.target.closest("button, a, div[onclick]") : null;
    if (!el || (el.closest && (el.closest("#jc-be-overlay") || el.closest("#jc-be-live-bar") || el.closest("#jc-be-bot-modal")))) return;
    var txt = (el.textContent || "").replace(/\s+/g, " ").trim().toLowerCase();
    var oc = String((el.getAttribute && el.getAttribute("onclick")) || "").toLowerCase();
    if (txt === "new game" || txt.indexOf("new game setup") !== -1 || txt.indexOf("tactics & puzzles") !== -1 || txt.indexOf("opening academy") !== -1 || /startnewgame|resetgame|opennewgame/i.test(oc)) {
      shutdownLiveCustomMode(false);
    }
  }, true);

  /* =========================================================================
     G. REAL BOT AVATAR PICKER MODAL (NO VERTICAL SPACE WASTED ON MAIN BOARD!)
     ========================================================================= */
  function ensureBotPickerModal() {
    var m = document.getElementById("jc-be-bot-modal");
    if (m) return m;
    m = document.createElement("div");
    m.id = "jc-be-bot-modal";
    m.innerHTML = [
      '<div class="jc-be-bot-card-wrap">',
      '  <div class="jc-be-bot-head">',
      '    <h3 id="jc-be-bot-title">\uD83E\uDD16 Choose Johnny Chess Bot</h3>',
      '    <button type="button" class="jc-be-slim-btn close-x" id="jc-be-bot-x">\u2715</button>',
      '  </div>',
      '  <div class="jc-be-bot-tabs" id="jc-be-bot-tabs">',
      '    <button type="button" class="jc-be-bot-tab active" id="jc-be-btab-w">White: Stockfish Max</button>',
      '    <button type="button" class="jc-be-bot-tab" id="jc-be-btab-b">Black: Stockfish Max</button>',
      '  </div>',
      '  <div class="jc-be-bot-list" id="jc-be-bot-list"></div>',
      '  <div class="jc-be-bot-foot">',
      '    <button type="button" class="jc-be-bot-cancel" id="jc-be-bot-cancel">Cancel</button>',
      '    <button type="button" class="jc-be-bot-start" id="jc-be-bot-start">\u25B6 Start</button>',
      '  </div>',
      '</div>'
    ].join("");
    document.body.appendChild(m);

    document.getElementById("jc-be-bot-x").onclick = function () { m.classList.remove("open"); };
    document.getElementById("jc-be-bot-cancel").onclick = function () { m.classList.remove("open"); };
    document.getElementById("jc-be-btab-w").onclick = function () {
      live.pickerSlot = "w";
      renderBotModalList();
    };
    document.getElementById("jc-be-btab-b").onclick = function () {
      live.pickerSlot = "b";
      renderBotModalList();
    };
    document.getElementById("jc-be-bot-start").onclick = function () {
      m.classList.remove("open");
      clearHintArrow();
      if (live.pickerKind === "pvb") {
        stopBvb();
        live.mode = "pvb";
        live.humanSide = (live.pickerSlot === "b") ? "b" : "w";
        setMainGameMode("pvp");
        syncBarButtons();
        setLiveText(null, "You (" + (live.humanSide === "w" ? "White" : "Black") + ") vs " + live.pvbBot.name);
        live.lastFen = "";
        tickLivePosition(true);
      } else {
        live.mode = "bvb";
        live.bvbRunning = true;
        setMainGameMode("pvp");
        syncBarButtons();
        setLiveText(null, live.bvbWhite.name + " vs " + live.bvbBlack.name);
        scheduleBvbStep();
      }
    };
    return m;
  }

  function renderBotModalList() {
    var bots = collectRealBots();
    var titleEl = document.getElementById("jc-be-bot-title");
    var tW = document.getElementById("jc-be-btab-w");
    var tB = document.getElementById("jc-be-btab-b");
    var startBtn = document.getElementById("jc-be-bot-start");
    var listEl = document.getElementById("jc-be-bot-list");

    if (live.pickerKind === "pvb") {
      titleEl.textContent = "\uD83E\uDD16 Play Custom Position vs Bot";
      tW.textContent = "Play as White";
      tB.textContent = "Play as Black";
      tW.className = "jc-be-bot-tab" + (live.pickerSlot === "w" ? " active" : "");
      tB.className = "jc-be-bot-tab" + (live.pickerSlot === "b" ? " active" : "");
      startBtn.textContent = "\u25B6 Play vs " + live.pvbBot.name;
    } else {
      titleEl.textContent = "\u2694\uFE0F Bot vs Bot Fight Setup";
      tW.textContent = "W: " + live.bvbWhite.name;
      tB.textContent = "B: " + live.bvbBlack.name;
      tW.className = "jc-be-bot-tab" + (live.pickerSlot === "w" ? " active" : "");
      tB.className = "jc-be-bot-tab" + (live.pickerSlot === "b" ? " active" : "");
      startBtn.textContent = "\u25B6 Start Fight";
    }

    var activeSel = (live.pickerKind === "pvb") ? live.pvbBot : (live.pickerSlot === "w" ? live.bvbWhite : live.bvbBlack);
    var html = [];
    for (var i = 0; i < bots.length; i++) {
      var b = bots[i];
      var isSel = (activeSel && activeSel.name === b.name && activeSel.elo === b.elo);
      var sub = (b.elo > 0 ? (b.elo + " ELO") : "MAX") + (b.style ? (" \u2022 " + b.style) : "");
      html.push(
        '<button type="button" class="jc-be-bot-item' + (isSel ? " selected" : "") + '" data-bidx="' + i + '">' +
        '  <div class="jc-be-bot-ava">' + b.avatarHtml + '</div>' +
        '  <div class="jc-be-bot-meta">' +
        '    <div class="jc-be-bot-name">' + b.name + '</div>' +
        '    <div class="jc-be-bot-sub">' + sub + '</div>' +
        '  </div>' +
        '</button>'
      );
    }
    listEl.innerHTML = html.join("");

    var items = listEl.querySelectorAll(".jc-be-bot-item");
    for (var j = 0; j < items.length; j++) {
      (function (btnEl) {
        btnEl.onclick = function () {
          var chosen = bots[parseInt(btnEl.getAttribute("data-bidx"), 10)];
          if (!chosen) return;
          if (live.pickerKind === "pvb") live.pvbBot = chosen;
          else if (live.pickerSlot === "w") live.bvbWhite = chosen;
          else live.bvbBlack = chosen;
          renderBotModalList();
        };
      })(items[j]);
    }
  }

  function openBotPicker(kind) {
    ensureBotPickerModal();
    live.pickerKind = kind;
    var g = getG();
    live.pickerSlot = (kind === "pvb") ? (g ? g.turn() : "w") : "w";
    renderBotModalList();
    document.getElementById("jc-be-bot-modal").classList.add("open");
  }

  /* =========================================================================
     H. ULTRA-SLIM 1-LINE CUSTOM BAR ABOVE MAIN BOARD
     ========================================================================= */
  function insertLiveBarSafely(bar) {
    if (bar.parentNode) bar.parentNode.removeChild(bar);
    var boardEl = document.getElementById("board");
    if (!boardEl) { document.body.insertBefore(bar, document.body.firstChild); return; }
    var target = boardEl;
    var p = target.parentElement;
    for (var step = 0; step < 6 && p && p !== document.body; step++) {
      var cs = window.getComputedStyle(p);
      var isHorizFlex = (cs.display === "flex" || cs.display === "inline-flex") && (cs.flexDirection === "row" || cs.flexDirection === "row-reverse");
      var isBoardBox = /board/i.test((p.id || "") + " " + (p.className || ""));
      var isAspectLocked = cs.aspectRatio && cs.aspectRatio !== "auto";
      if (isHorizFlex || isBoardBox || isAspectLocked) {
        target = p;
        p = target.parentElement;
      } else {
        break;
      }
    }
    if (target.parentElement) target.parentElement.insertBefore(bar, target);
    else document.body.insertBefore(bar, document.body.firstChild);
  }

  function ensureLiveBar() {
    var oldPill = document.getElementById("jc-be-restore-pill");
    if (oldPill && oldPill.parentNode) oldPill.parentNode.removeChild(oldPill);

    var bar = document.getElementById("jc-be-live-bar");
    if (bar && bar.getAttribute("data-v") === "6") {
      insertLiveBarSafely(bar);
      return bar;
    }
    if (bar && bar.parentNode) bar.parentNode.removeChild(bar);

    bar = document.createElement("div");
    bar.id = "jc-be-live-bar";
    bar.setAttribute("data-v", "6");
    bar.style.flex = "0 0 auto";
    bar.innerHTML = [
      '<div class="jc-be-slim-row">',
      '  <span class="jc-be-live-eval-score" id="jc-be-live-score">0.00</span>',
      '  <button type="button" class="jc-be-slim-btn active" id="jc-be-mode-ana">\uD83D\uDD0D Analysis</button>',
      '  <button type="button" class="jc-be-slim-btn gold" id="jc-be-mode-pvb">\uD83E\uDD16 vs Bot</button>',
      '  <button type="button" class="jc-be-slim-btn gold" id="jc-be-mode-bvb">\u2694\uFE0F BvB</button>',
      '  <button type="button" class="jc-be-slim-btn" id="jc-be-reopen-ed">\u270E Edit</button>',
      '  <button type="button" class="jc-be-slim-btn close-x" id="jc-be-live-close" title="Exit Custom Mode & Return to Normal Game">\u2715</button>',
      '</div>',
      '<div class="jc-be-slim-status" id="jc-be-live-pv">Custom Analysis \u2022 tap Hint for arrow</div>'
    ].join("");

    insertLiveBarSafely(bar);

    document.getElementById("jc-be-mode-ana").onclick = function () {
      stopBvb();
      clearHintArrow();
      live.mode = "analysis";
      setMainGameMode("pvp");
      syncBarButtons();
      setLiveText(null, "Self-Analysis \u2022 tap Hint for arrow");
      live.lastFen = "";
      tickLivePosition(true);
    };
    document.getElementById("jc-be-mode-pvb").onclick = function () {
      stopBvb();
      openBotPicker("pvb");
    };
    document.getElementById("jc-be-mode-bvb").onclick = function () {
      if (live.mode === "bvb" && live.bvbRunning) {
        stopBvb();
        syncBarButtons();
        setLiveText(null, "Paused \u2014 tap BvB to resume/change bots");
      } else {
        openBotPicker("bvb");
      }
    };
    document.getElementById("jc-be-reopen-ed").onclick = function () {
      stopBvb();
      clearHintArrow();
      if (typeof window.openJohnnyBoardEditor === "function") window.openJohnnyBoardEditor();
    };
    document.getElementById("jc-be-live-close").onclick = function () {
      shutdownLiveCustomMode(true);
    };
    return bar;
  }

  function setLiveText(score, info) {
    var sc = document.getElementById("jc-be-live-score");
    var pvEl = document.getElementById("jc-be-live-pv");
    if (sc && score !== null && score !== undefined) sc.textContent = score;
    if (pvEl && info !== null && info !== undefined) pvEl.textContent = info;
  }

  function syncBarButtons() {
    var aBtn = document.getElementById("jc-be-mode-ana");
    var pBtn = document.getElementById("jc-be-mode-pvb");
    var bBtn = document.getElementById("jc-be-mode-bvb");
    if (aBtn) aBtn.className = "jc-be-slim-btn" + (live.mode === "analysis" ? " active" : "");
    if (pBtn) pBtn.className = "jc-be-slim-btn gold" + (live.mode === "pvb" ? " active" : "");
    if (bBtn) {
      bBtn.className = "jc-be-slim-btn gold" + (live.mode === "bvb" ? " active" : "");
      bBtn.textContent = (live.mode === "bvb" && live.bvbRunning) ? "\u23F8 Pause" : "\u2694\uFE0F BvB";
    }
  }

  function scheduleBvbStep() {
    if (live.bvbTimer) { clearTimeout(live.bvbTimer); live.bvbTimer = null; }
    if (!live.active || live.mode !== "bvb" || !live.bvbRunning) return;
    var g = getG();
    if (!g) return;
    if (typeof g.game_over === "function" && g.game_over()) {
      var winner = (g.in_checkmate && g.in_checkmate())
        ? ((g.turn() === "w" ? live.bvbBlack.name : live.bvbWhite.name) + " wins by Checkmate!")
        : "Draw / Game Over!";
      stopBvb();
      syncBarButtons();
      setLiveText("Over", winner);
      return;
    }
    var fenSnap = g.fen();
    var side = g.turn();
    var curBot = (side === "w") ? live.bvbWhite : live.bvbBlack;
    setLiveText(null, curBot.name + " thinking...");
    queryStockfish(fenSnap, 260, curBot.elo, function (res, err) {
      if (!live.active || live.mode !== "bvb" || !live.bvbRunning) return;
      var gNow = getG();
      if (!gNow || gNow.fen() !== fenSnap) return;
      if (!res || !res.uci) {
        stopBvb();
        syncBarButtons();
        setLiveText("Over", err || "No legal moves");
        return;
      }
      syncMainEvalBar(res);
      setLiveText(res.eval_text || "0.00", live.bvbWhite.name + " vs " + live.bvbBlack.name);
      if (applyEngineMoveToGame(res.uci)) {
        live.lastFen = gNow.fen();
        live.bvbTimer = setTimeout(scheduleBvbStep, 430);
      }
    });
  }

  function tickLivePosition(force) {
    if (!live.active) return;
    pauseMainMatchClock();
    enforceLockedOrientation();
    var g = getG();
    if (!g || typeof g.fen !== "function") return;
    var fenNow = g.fen();
    if (!force && fenNow === live.lastFen) return;
    live.lastFen = fenNow;
    clearHintArrow();

    if (typeof g.game_over === "function" && g.game_over()) {
      var endMsg = (g.in_checkmate && g.in_checkmate())
        ? ("Checkmate! " + (g.turn() === "w" ? "Black" : "White") + " wins")
        : "Game Over (Draw)";
      setLiveText("End", endMsg);
      return;
    }

    var turnNow = g.turn();
    var stEl = document.getElementById("status");
    if (stEl) stEl.textContent = (turnNow === "w" ? "White" : "Black") + " to move";

    if (live.mode === "pvb" && turnNow !== live.humanSide) {
      setLiveText(null, live.pvbBot.name + " thinking...");
      var pvbSeq = ++live.reqSeq;
      queryStockfish(fenNow, 280, live.pvbBot.elo, function (res, err) {
        if (pvbSeq !== live.reqSeq || !live.active || live.mode !== "pvb") return;
        var g2 = getG();
        if (!g2 || g2.fen() !== fenNow) return;
        if (res && res.uci && applyEngineMoveToGame(res.uci)) {
          syncMainEvalBar(res);
          setLiveText(res.eval_text || "0.00", "Your turn vs " + live.pvbBot.name);
          live.lastFen = g2.fen();
        } else {
          setLiveText("\u2014", err || "No legal move");
        }
      });
      return;
    }

    if (live.mode === "bvb") return;

    var seq = ++live.reqSeq;
    queryStockfish(fenNow, 230, 0, function (res) {
      if (seq !== live.reqSeq || !live.active) return;
      var gNow = getG();
      if (!gNow || gNow.fen() !== fenNow) return;
      if (!res) return;
      syncMainEvalBar(res);
      var lbl = (live.mode === "pvb")
        ? ("Your turn vs " + live.pvbBot.name)
        : ((turnNow === "w" ? "White" : "Black") + " to move \u2022 tap Hint for arrow");
      setLiveText(res.eval_text || "0.00", lbl);
    });
  }

  document.addEventListener("click", function (ev) {
    var btn = ev.target && ev.target.closest ? ev.target.closest("#jc-be-done-btn") : null;
    if (!btn) return;
    setTimeout(function () {
      var ov = document.getElementById("jc-be-overlay");
      if (ov && ov.classList.contains("open")) return;

      wrapFlipOnce();
      pauseMainMatchClock();
      setMainGameMode("pvp");
      window.__jcBeLockOrientation = true;
      live.lockedOrient = getBoardOrient();

      var bar = ensureLiveBar();
      bar.classList.add("open");
      live.active = true;
      live.mode = "analysis";
      live.bvbRunning = false;
      live.lastFen = "";
      clearHintArrow();
      syncBarButtons();

      if (typeof window.renderBoard === "function") window.renderBoard();

      if (live.pollTimer) clearInterval(live.pollTimer);
      live.pollTimer = setInterval(function () {
        if (!live.active) return;
        if (document.body && document.body.classList.contains("jc-tactics-active")) return;
        tickLivePosition(false);
      }, 320);

      setTimeout(function () { tickLivePosition(true); }, 140);
    }, 90);
  }, false);
})();
/* END_JC_BE_POST_DONE_ENGINE_V6 */

/* JC_BE_EXACT_VISUAL_SYNC_V7 */
(function () {
  "use strict";

  var LOCAL_SETS = {"classic_neo": {"prefix": "/static/pieces/classic_neo/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "chessis": {"prefix": "/static/pieces/chessis/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "cburnett": {"prefix": "/static/pieces/cburnett/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "merida": {"prefix": "/static/pieces/merida/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "3d_staunton": {"prefix": "/static/pieces/3d_staunton/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "alpha": {"prefix": "/static/pieces/alpha/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "chessnut": {"prefix": "/static/pieces/chessnut/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "companion": {"prefix": "/static/pieces/companion/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "cardinal": {"prefix": "/static/pieces/cardinal/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "chesscom_neo_wood": {"prefix": "/static/pieces/chesscom_neo_wood/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_glass": {"prefix": "/static/pieces/chesscom_glass/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_gothic": {"prefix": "/static/pieces/chesscom_gothic/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_wood": {"prefix": "/static/pieces/chesscom_wood/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_classic": {"prefix": "/static/pieces/chesscom_classic/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_3d_wood": {"prefix": "/static/pieces/chesscom_3d_wood/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_3d_staunton": {"prefix": "/static/pieces/chesscom_3d_staunton/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_icy_sea": {"prefix": "/static/pieces/chesscom_icy_sea/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_club": {"prefix": "/static/pieces/chesscom_club/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_tournament": {"prefix": "/static/pieces/chesscom_tournament/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_marble": {"prefix": "/static/pieces/chesscom_marble/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_bases": {"prefix": "/static/pieces/chesscom_bases/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_alpha": {"prefix": "/static/pieces/chesscom_alpha/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_modern": {"prefix": "/static/pieces/chesscom_modern/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_condal": {"prefix": "/static/pieces/chesscom_condal/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_cases": {"prefix": "/static/pieces/chesscom_cases/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_book": {"prefix": "/static/pieces/chesscom_book/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_3d_chesskid": {"prefix": "/static/pieces/chesscom_3d_chesskid/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_3d_plastic": {"prefix": "/static/pieces/chesscom_3d_plastic/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "chesscom_8_bit": {"prefix": "/static/pieces/chesscom_8_bit/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}, "alfonso": {"prefix": "/static/pieces/alfonso/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "chesscases": {"prefix": "/static/pieces/chesscases/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "cute": {"prefix": "/static/pieces/cute/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "fantasy": {"prefix": "/static/pieces/fantasy/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "kosal": {"prefix": "/static/pieces/kosal/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "leipzig": {"prefix": "/static/pieces/leipzig/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "pirat": {"prefix": "/static/pieces/pirat/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "regular": {"prefix": "/static/pieces/regular/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".svg"}, "chesscom_neo": {"prefix": "/static/pieces/chesscom_neo/", "sep": "", "cUpper": false, "pUpper": true, "ext": ".png"}};
  var FILES = ["a", "b", "c", "d", "e", "f", "g", "h"];
  /* Only reject real move-classification badges — NEVER generic words like "icon"! */
  var STRICT_BADGE_RE = /(?:move-badge|classification-badge|grade-badge|move-mark|brilliant|blunder|inaccuracy|mistake|great-move|best-move|book-move|miss-move)/i;
  var STRICT_BADGE_URL_RE = /(?:badge|brilliant|blunder|inaccuracy|mistake|great|bestmove|classify|mark|star|exclamation)/i;

  var cache = {
    pieceMode: "url",       // "url" | "svg_map" | "data_map"
    pieceTpl: null,         // { prefix, sep, cUpper, pUpper, ext }
    pieceDataMap: {},       // code -> data:... URL (for offline SVG/data-URI piece sets)
    pieceSvgMap: {},        // code -> outerHTML of <svg> (for inline SVG piece sets)
    theme: {
      mode: "solid",        // "full_board" | "per_square" | "solid"
      boardBgImg: "",
      boardBgSize: "100% 100%",
      boardBgPos: "center",
      boardBgColor: "#769656",
      lightBgColor: "#eeeed2",
      darkBgColor: "#769656",
      lightBgImg: "",
      darkBgImg: "",
      lightBgSize: "cover",
      darkBgSize: "cover",
      lightBgPos: "center",
      darkBgPos: "center"
    }
  };

  function normKey(s) {
    return String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");
  }

  function parsePieceUrl(rawUrl) {
    if (!rawUrl || rawUrl === "none") return null;
    var u = String(rawUrl).replace(/^url\(["']?/, "").replace(/["']?\)$/, "").trim();
    if (!u || u.indexOf("data:") === 0) return null;
    if (STRICT_BADGE_URL_RE.test(u)) return null;
    var m = u.match(/^(.*)([wb])([_-]?)([kqrbnp])(\.(?:svg|png|webp)(?:\?.*)?)$/i);
    if (!m) return null;
    return {
      key: m[1] + "|" + (m[3] || "") + "|" + (m[2] === m[2].toUpperCase() ? "1" : "0") + "|" + (m[4] === m[4].toUpperCase() ? "1" : "0") + "|" + m[5],
      tpl: {
        prefix: m[1],
        sep: m[3] || "",
        cUpper: (m[2] === m[2].toUpperCase()),
        pUpper: (m[4] === m[4].toUpperCase()),
        ext: m[5]
      }
    };
  }

  function inferPieceCodeFromElement(el) {
    if (!el) return "";
    var attrs = [
      el.getAttribute && el.getAttribute("data-piece"),
      el.getAttribute && el.getAttribute("data-p"),
      el.getAttribute && el.getAttribute("alt"),
      el.getAttribute && el.getAttribute("title"),
      el.className
    ];
    for (var i = 0; i < attrs.length; i++) {
      var a = String(attrs[i] || "");
      var m = a.match(/(?:^|[\s_-])([wb])([KQRBNP])(?:$|[\s_-])/);
      if (m) return m[1] + m[2];
    }
    return "";
  }

  function getPieceCodeFromMainGame(sqName) {
    if (!sqName || sqName.length !== 2) return "";
    try {
      var g = (typeof game !== "undefined" && game) ? game : window.game;
      if (g && typeof g.get === "function") {
        var pc = g.get(sqName);
        if (pc && pc.color && pc.type) return pc.color + pc.type.toUpperCase();
      }
    } catch (e) {}
    return "";
  }

  function getSquareNameFromEl(sqEl, idx, total) {
    var nm = (sqEl.getAttribute && (sqEl.getAttribute("data-square") || sqEl.getAttribute("data-sq") || sqEl.getAttribute("data-coord"))) || "";
    if (/^[a-h][1-8]$/.test(nm)) return nm;
    var idm = String(sqEl.id || "").match(/([a-h][1-8])$/);
    if (idm) return idm[1];
    if (total === 64) {
      var r = Math.floor(idx / 8);
      var c = idx % 8;
      var flipped = (window.currentBoardOrientation === "b");
      var f = flipped ? FILES[7 - c] : FILES[c];
      var rk = flipped ? (r + 1) : (8 - r);
      return f + String(rk);
    }
    return "";
  }

  function collectMainSquares(mainBoard) {
    var sqs = mainBoard.querySelectorAll("[data-square]");
    if (sqs.length === 64) return sqs;
    sqs = mainBoard.querySelectorAll("[data-sq]");
    if (sqs.length === 64) return sqs;
    sqs = mainBoard.querySelectorAll(".square, .sq, [class*='square-']");
    if (sqs.length === 64) return sqs;
    /* Fallback: direct div children of #board (excluding overlays/svgs) */
    var out = [];
    for (var i = 0; i < mainBoard.children.length; i++) {
      var ch = mainBoard.children[i];
      if (ch.tagName === "DIV" && !/arrow|svg|overlay|hint/i.test((ch.id || "") + " " + (ch.className || ""))) {
        out.push(ch);
      }
    }
    return out;
  }

  function isRealBgImage(bg) {
    return !!(bg && bg !== "none" && (bg.indexOf("url(") !== -1 || bg.indexOf("gradient(") !== -1));
  }

  function isTransparentColor(c) {
    return !c || c === "transparent" || c === "rgba(0, 0, 0, 0)";
  }

  function pickMostFrequent(map) {
    var bestK = "", bestN = 0, k;
    for (k in map) {
      if (map[k] > bestN) { bestN = map[k]; bestK = k; }
    }
    return bestK;
  }

  function refreshExactVisualCache() {
    var mainBoard = document.getElementById("board");

    /* =====================================================================
       A. EXACT LIVE PIECE STYLE DETECTION (Majority Vote from Live #board!)
       ===================================================================== */
    var urlVotes = {};
    var urlTemplates = {};
    var dataMap = {};
    var svgMap = {};
    var dataCount = 0;
    var svgCount = 0;

    if (mainBoard) {
      var sqs = collectMainSquares(mainBoard);
      /* 1. Scan piece elements inside #board */
      var imgs = mainBoard.querySelectorAll("img");
      for (var i = 0; i < imgs.length; i++) {
        var im = imgs[i];
        var cls = String((im.className || "") + " " + (im.id || ""));
        if (STRICT_BADGE_RE.test(cls)) continue;
        /* Ignore full-board background <img> */
        var w = im.offsetWidth || 0;
        var bw = mainBoard.offsetWidth || 300;
        if (w > bw * 0.5) continue;

        var src = im.getAttribute("src") || "";
        if (src.indexOf("data:image/") === 0) {
          var sqParent = im.closest ? im.closest("[data-square], [data-sq], .square, .sq") : im.parentElement;
          var sqNm = sqParent ? (sqParent.getAttribute("data-square") || sqParent.getAttribute("data-sq") || "") : "";
          var code = inferPieceCodeFromElement(im) || getPieceCodeFromMainGame(sqNm);
          if (code && !dataMap[code]) { dataMap[code] = src; dataCount++; }
          continue;
        }
        var parsed = parsePieceUrl(src);
        if (parsed) {
          urlVotes[parsed.key] = (urlVotes[parsed.key] || 0) + 1;
          urlTemplates[parsed.key] = parsed.tpl;
        }
      }

      /* 2. Scan CSS background-image pieces */
      var els = mainBoard.querySelectorAll("div, span, i");
      for (var j = 0; j < els.length; j++) {
        var el = els[j];
        var ecls = String((el.className || "") + " " + (el.id || ""));
        if (STRICT_BADGE_RE.test(ecls)) continue;
        if (el.getAttribute && (el.getAttribute("data-square") || el.getAttribute("data-sq"))) continue;
        var bg = (el.style && el.style.backgroundImage) || "";
        if (!bg && window.getComputedStyle && /piece/i.test(ecls)) {
          bg = window.getComputedStyle(el).backgroundImage || "";
        }
        if (!bg || bg === "none") continue;
        var p2 = parsePieceUrl(bg);
        if (p2) {
          urlVotes[p2.key] = (urlVotes[p2.key] || 0) + 1;
          urlTemplates[p2.key] = p2.tpl;
        }
      }

      /* 3. Scan inline <svg> pieces (e.g. Neo Classic Offline if rendered as inline SVG!) */
      if (Object.keys(urlVotes).length === 0 && dataCount === 0 && sqs.length > 0) {
        for (var s = 0; s < sqs.length; s++) {
          var sqEl = sqs[s];
          var sv = sqEl.querySelector ? sqEl.querySelector("svg") : null;
          if (!sv) continue;
          if (STRICT_BADGE_RE.test(String(sv.className || ""))) continue;
          var sn = getSquareNameFromEl(sqEl, s, sqs.length);
          var scode = inferPieceCodeFromElement(sv) || getPieceCodeFromMainGame(sn);
          if (scode && !svgMap[scode]) {
            svgMap[scode] = sv.outerHTML;
            svgCount++;
          }
        }
      }
    }

    var winningUrlKey = pickMostFrequent(urlVotes);
    if (winningUrlKey && urlTemplates[winningUrlKey]) {
      cache.pieceMode = "url";
      cache.pieceTpl = urlTemplates[winningUrlKey];
    } else if (dataCount >= 2) {
      cache.pieceMode = "data_map";
      cache.pieceDataMap = dataMap;
    } else if (svgCount >= 2) {
      cache.pieceMode = "svg_map";
      cache.pieceSvgMap = svgMap;
    } else {
      /* Safe EXACT-match fallback against Piece Style dropdown (NEVER substring-match neo_wood!) */
      var picked = null;
      var sels = document.querySelectorAll("select");
      for (var si = 0; si < sels.length; si++) {
        var sid = String((sels[si].id || "") + " " + (sels[si].name || "")).toLowerCase();
        var parTxt = sels[si].parentElement ? String(sels[si].parentElement.textContent || "").toLowerCase() : "";
        if (sid.indexOf("piece") !== -1 || parTxt.indexOf("piece style") !== -1) {
          var nv = normKey(sels[si].value);
          var nTxt = normKey(sels[si].options[sels[si].selectedIndex] ? sels[si].options[sels[si].selectedIndex].text : "");
          for (var k in LOCAL_SETS) {
            var nk = normKey(k);
            if (nk === nv || nk === nTxt || ("chesscom" + nk) === nv) {
              picked = LOCAL_SETS[k];
              break;
            }
          }
          break;
        }
      }
      if (!picked) {
        picked = LOCAL_SETS["chesscom_neo"] || LOCAL_SETS["neo"] || { prefix: "/static/pieces/neo/", sep: "", cUpper: false, pUpper: true, ext: ".png" };
      }
      cache.pieceMode = "url";
      cache.pieceTpl = picked;
    }

    /* =====================================================================
       B. EXACT LIVE BOARD THEME DETECTION (Fixes Warm Wood (ofl) & ALL Themes!)
       ===================================================================== */
    if (!mainBoard || !window.getComputedStyle) return;

    var bcs = window.getComputedStyle(mainBoard);
    var boardBgImg = isRealBgImage(bcs.backgroundImage) ? bcs.backgroundImage : "";
    var boardBgSize = bcs.backgroundSize || "100% 100%";
    var boardBgPos = bcs.backgroundPosition || "center";
    var boardBgColor = !isTransparentColor(bcs.backgroundColor) ? bcs.backgroundColor : "#769656";

    /* Also check immediate wrapper OR full-board background <img> (some textured themes use those!) */
    if (!boardBgImg && mainBoard.parentElement) {
      var pcs = window.getComputedStyle(mainBoard.parentElement);
      if (isRealBgImage(pcs.backgroundImage)) {
        boardBgImg = pcs.backgroundImage;
        boardBgSize = pcs.backgroundSize || "100% 100%";
        boardBgPos = pcs.backgroundPosition || "center";
      }
    }
    if (!boardBgImg) {
      var bgImgs = mainBoard.querySelectorAll("img");
      var mbw = mainBoard.offsetWidth || 300;
      for (var bi = 0; bi < bgImgs.length; bi++) {
        if ((bgImgs[bi].offsetWidth || 0) > mbw * 0.7 && bgImgs[bi].getAttribute("src")) {
          boardBgImg = 'url("' + bgImgs[bi].getAttribute("src") + '")';
          boardBgSize = "100% 100%";
          break;
        }
      }
    }

    var allSqs = collectMainSquares(mainBoard);
    var lColVotes = {}, dColVotes = {};
    var lImgVotes = {}, dImgVotes = {};
    var lTransparent = 0, dTransparent = 0;
    var lImgMeta = {}, dImgMeta = {};

    for (var qi = 0; qi < allSqs.length; qi++) {
      var sq = allSqs[qi];
      var qcls = String(sq.className || "").toLowerCase();
      if (/highlight|last-move|selected|check|premove|hint|legal|active/.test(qcls)) continue;
      var qname = getSquareNameFromEl(sq, qi, allSqs.length);
      var isLt;
      if (qname.length === 2) {
        var fi = FILES.indexOf(qname.charAt(0));
        var ri = 8 - parseInt(qname.charAt(1), 10);
        isLt = ((fi + ri) % 2 === 0);
      } else {
        isLt = ((Math.floor(qi / 8) + (qi % 8)) % 2 === 0);
      }
      var scs = window.getComputedStyle(sq);
      var bgc = scs.backgroundColor || "";
      var bgi = scs.backgroundImage || "";

      if (isTransparentColor(bgc)) {
        if (isLt) lTransparent++; else dTransparent++;
      } else {
        if (isLt) lColVotes[bgc] = (lColVotes[bgc] || 0) + 1;
        else dColVotes[bgc] = (dColVotes[bgc] || 0) + 1;
      }
      if (isRealBgImage(bgi)) {
        if (isLt) {
          lImgVotes[bgi] = (lImgVotes[bgi] || 0) + 1;
          lImgMeta[bgi] = { size: scs.backgroundSize || "cover", pos: scs.backgroundPosition || "center" };
        } else {
          dImgVotes[bgi] = (dImgVotes[bgi] || 0) + 1;
          dImgMeta[bgi] = { size: scs.backgroundSize || "cover", pos: scs.backgroundPosition || "center" };
        }
      }
    }

    var winLCol = pickMostFrequent(lColVotes) || "#eeeed2";
    var winDCol = pickMostFrequent(dColVotes) || "#769656";
    var winLImg = pickMostFrequent(lImgVotes);
    var winDImg = pickMostFrequent(dImgVotes);

    cache.theme.boardBgImg = boardBgImg;
    cache.theme.boardBgSize = boardBgSize;
    cache.theme.boardBgPos = boardBgPos;
    cache.theme.boardBgColor = boardBgColor;
    cache.theme.lightBgColor = winLCol;
    cache.theme.darkBgColor = winDCol;
    cache.theme.lightBgImg = winLImg;
    cache.theme.darkBgImg = winDImg;
    if (winLImg && lImgMeta[winLImg]) {
      cache.theme.lightBgSize = lImgMeta[winLImg].size;
      cache.theme.lightBgPos = lImgMeta[winLImg].pos;
    }
    if (winDImg && dImgMeta[winDImg]) {
      cache.theme.darkBgSize = dImgMeta[winDImg].size;
      cache.theme.darkBgPos = dImgMeta[winDImg].pos;
    }

    if (winLImg || winDImg) {
      cache.theme.mode = "per_square";
    } else if (boardBgImg && (lTransparent >= 12 || dTransparent >= 12)) {
      cache.theme.mode = "full_board";
    } else {
      cache.theme.mode = "solid";
    }
  }

  function buildUrlFor(code) {
    if (!code || code.length < 2 || !cache.pieceTpl) return "";
    var t = cache.pieceTpl;
    var c = t.cUpper ? code.charAt(0).toUpperCase() : code.charAt(0).toLowerCase();
    var p = t.pUpper ? code.charAt(1).toUpperCase() : code.charAt(1).toLowerCase();
    return t.prefix + c + (t.sep || "") + p + t.ext;
  }

  window.__jcBeRefreshVisualCacheV7 = refreshExactVisualCache;

  window.__jcBeApplyPieceVisualV7 = function (el, code) {
    if (!el) return false;
    if (!code) {
      el.innerHTML = "";
      el.style.backgroundImage = "none";
      return true;
    }
    if (!cache.pieceTpl && cache.pieceMode === "url") refreshExactVisualCache();

    /* Also check Johnny Chess's own global piece helper if we have a missing code in svg/data mode */
    if (cache.pieceMode === "data_map" && cache.pieceDataMap[code]) {
      el.innerHTML = "";
      el.style.backgroundImage = 'url("' + cache.pieceDataMap[code] + '")';
      el.style.backgroundSize = "contain";
      el.style.backgroundRepeat = "no-repeat";
      el.style.backgroundPosition = "center";
      return true;
    }
    if (cache.pieceMode === "svg_map" && cache.pieceSvgMap[code]) {
      el.style.backgroundImage = "none";
      el.innerHTML = cache.pieceSvgMap[code];
      var s = el.querySelector("svg");
      if (s) { s.style.width = "100%"; s.style.height = "100%"; s.style.pointerEvents = "none"; }
      return true;
    }
    if (cache.pieceTpl) {
      el.innerHTML = "";
      el.style.backgroundImage = 'url("' + buildUrlFor(code) + '")';
      el.style.backgroundSize = "contain";
      el.style.backgroundRepeat = "no-repeat";
      el.style.backgroundPosition = "center";
      return true;
    }
    return false;
  };

  window.__jcBeApplyBoardThemeV7 = function (boardEl) {
    if (!boardEl) return;
    var t = cache.theme;
    var sqs = boardEl.querySelectorAll(".jc-be-sq");

    if (t.mode === "full_board" && t.boardBgImg) {
      boardEl.style.backgroundImage = t.boardBgImg;
      boardEl.style.backgroundSize = "100% 100%";
      boardEl.style.backgroundPosition = "center";
      boardEl.style.backgroundColor = t.boardBgColor;
      for (var i = 0; i < sqs.length; i++) {
        sqs[i].style.setProperty("background-color", "transparent", "important");
        sqs[i].style.setProperty("background-image", "none", "important");
      }
    } else if (t.mode === "per_square") {
      boardEl.style.backgroundImage = t.boardBgImg || "none";
      boardEl.style.backgroundColor = t.darkBgColor;
      for (var j = 0; j < sqs.length; j++) {
        var isLt = sqs[j].classList.contains("light");
        sqs[j].style.setProperty("background-color", isLt ? t.lightBgColor : t.darkBgColor, "important");
        sqs[j].style.setProperty("background-image", isLt ? (t.lightBgImg || "none") : (t.darkBgImg || "none"), "important");
        sqs[j].style.backgroundSize = isLt ? t.lightBgSize : t.darkBgSize;
        sqs[j].style.backgroundPosition = isLt ? t.lightBgPos : t.darkBgPos;
      }
    } else {
      boardEl.style.backgroundImage = "none";
      boardEl.style.backgroundColor = t.darkBgColor;
      for (var k = 0; k < sqs.length; k++) {
        var lt = sqs[k].classList.contains("light");
        sqs[k].style.setProperty("background-color", lt ? t.lightBgColor : t.darkBgColor, "important");
        sqs[k].style.setProperty("background-image", "none", "important");
      }
    }

    /* Update coordinate colors to contrast cleanly against active theme */
    var coords = boardEl.querySelectorAll(".jc-be-coord-rank, .jc-be-coord-file");
    for (var c = 0; c < coords.length; c++) {
      var parentSq = coords[c].parentElement;
      if (!parentSq) continue;
      if (t.mode === "full_board") {
        coords[c].style.color = parentSq.classList.contains("light") ? "rgba(25,22,18,0.82)" : "rgba(245,242,235,0.88)";
      } else {
        coords[c].style.color = parentSq.classList.contains("light") ? t.darkBgColor : t.lightBgColor;
      }
    }
  };
})();
/* END_JC_BE_EXACT_VISUAL_SYNC_V7 */
