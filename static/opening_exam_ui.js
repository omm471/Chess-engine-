/* Johnny Chess Opening Academy — Opening Test (Full Line Both Sides + Single Move + Identify + Due Review Sync) */
(function () {
  if (window.__jcOpeningExamV1) return;
  window.__jcOpeningExamV1 = true;

  var FILES = ["a", "b", "c", "d", "e", "f", "g", "h"];
  var FEN_MAP = { K:"wK", Q:"wQ", R:"wR", B:"wB", N:"wN", P:"wP", k:"bK", q:"bQ", r:"bR", b:"bB", n:"bN", p:"bP" };
  var S = {
    open: false, screen: "setup", tier: "all", count: 10, qtype: "full_line",
    questions: [], idx: 0, score: 0, answered: false, selSq: null,
    mistakes: [], history: [], bestPct: 0, totalExams: 0,
    sec: 0, timerId: null, grade: "", showHintArr: false
  };

  function esc(s) { return String(s || "").replace(/[&<>"']/g, function (m) { return ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" })[m]; }); }
  function fmtT(sec) { var m = Math.floor(sec / 60), r = sec % 60; return (m < 10 ? "0" : "") + m + ":" + (r < 10 ? "0" : "") + r; }
  function pieceUrl(code) {
    var pref = (localStorage.getItem("jc_last_piece_style") || "chesscom_neo").trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
    if (!pref || pref === "classic_offline" || pref === "offline_classic" || pref === "classic" || pref === "blindfold") return "/static/pieces/chesscom_neo/" + code + ".png";
    return pref.indexOf("chesscom_") === 0 ? ("/static/pieces/" + pref + "/" + code + ".png") : ("/static/pieces/" + pref + "/" + code + ".svg");
  }
  function playTestSnd(san, wrong) {
    if (typeof window.playSnd !== "function") return;
    if (wrong) { window.playSnd("illegal"); return; }
    var s = String(san || "");
    if (s.indexOf("#") !== -1) window.playSnd("gameover");
    else if (s.indexOf("+") !== -1) window.playSnd("check");
    else if (/^O-O/.test(s)) window.playSnd("castle");
    else if (s.indexOf("x") !== -1) window.playSnd("capture");
    else window.playSnd("move");
  }
  function flagDueReview(q) {
    if (!q || !q.line_id) return;
    fetch("/api/openings/review/flag_mistake", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ line_id: q.line_id, is_eco: !!q.is_eco })
    }).catch(function () {});
  }
  function parseFen(fen) {
    var map = {}, rows = String(fen || "").split(" ")[0].split("/");
    for (var r = 0; r < 8 && r < rows.length; r++) {
      var rk = 8 - r, fi = 0;
      for (var c = 0; c < rows[r].length; c++) {
        var ch = rows[r][c];
        if (ch >= "1" && ch <= "8") fi += parseInt(ch, 10);
        else if (FEN_MAP[ch]) { map[FILES[fi] + rk] = FEN_MAP[ch]; fi++; }
      }
    }
    return map;
  }
  function sqPos(sq, ori) { var f = FILES.indexOf(sq[0]), r = parseInt(sq[1], 10); return { col: ori === "white" ? f : (7 - f), row: ori === "white" ? (8 - r) : (r - 1) }; }
  function arrowSvg(fromSq, toSq, ori, col) {
    if (!fromSq || !toSq) return "";
    var a = sqPos(fromSq, ori), b = sqPos(toSq, ori);
    var ax = a.col * 100 + 50, ay = a.row * 100 + 50, bx = b.col * 100 + 50, by = b.row * 100 + 50;
    var dx = bx - ax, dy = by - ay, len = Math.sqrt(dx * dx + dy * dy) || 1;
    return '<defs><marker id="jcExArr" markerWidth="4" markerHeight="4" refX="2.2" refY="2" orient="auto"><polygon points="0 0, 4 2, 0 4" fill="' + col + '"/></marker></defs>' +
      '<line x1="' + ax + '" y1="' + ay + '" x2="' + (bx - (dx / len) * 22) + '" y2="' + (by - (dy / len) * 22) + '" stroke="' + col + '" stroke-width="18" stroke-linecap="round" marker-end="url(#jcExArr)"/>';
  }
  function stopTimer() { if (S.timerId) { clearInterval(S.timerId); S.timerId = null; } }

  function ensureStyles() {
    if (document.getElementById("jc-oa-exam-css")) return;
    var st = document.createElement("style");
    st.id = "jc-oa-exam-css";
    st.textContent =
      "#jc-oa-overlay .jc-oa-shell{position:relative;}" +
      "#jc-oa-exam-btn{background:#81b64c;color:#161512;border:none;border-radius:6px;padding:5px 11px;font-size:12px;font-weight:800;cursor:pointer;margin-right:6px;}" +
      "#jc-oa-exam-panel{display:none;position:absolute;inset:0;z-index:30;background:#262421;flex-direction:column;overflow:hidden;}" +
      "#jc-oa-exam-panel.open{display:flex;}" +
      ".jc-ex-head{flex-shrink:0;display:flex;align-items:center;justify-content:space-between;padding:10px 14px;background:#1f1d1a;border-bottom:1px solid #35322e;}" +
      ".jc-ex-body{flex:1 1 auto;overflow-y:auto;padding:12px;-webkit-overflow-scrolling:touch;}" +
      ".jc-ex-box{background:#1f1d1a;border:1px solid #35322e;border-radius:10px;padding:12px;margin-bottom:10px;}" +
      ".jc-ex-lbl{font-size:11.5px;font-weight:800;color:#a9d18e;margin-bottom:6px;text-transform:uppercase;letter-spacing:0.4px;}" +
      ".jc-ex-chips{display:flex;flex-wrap:wrap;gap:6px;}" +
      ".jc-ex-chip{background:#2c2a27;color:#d6d3cd;border:1px solid #403c37;border-radius:7px;padding:7px 11px;font-size:12px;font-weight:700;cursor:pointer;}" +
      ".jc-ex-chip.active{background:#81b64c;border-color:#81b64c;color:#161512;}" +
      ".jc-ex-pbar{height:5px;background:#1a1816;border-radius:3px;overflow:hidden;margin-bottom:10px;}" +
      ".jc-ex-pfill{height:100%;background:#81b64c;transition:width 0.25s;}" +
      ".jc-ex-grid-wrap{display:grid;grid-template-columns:minmax(270px,410px) 1fr;gap:12px;align-items:start;}" +
      "@media(max-width:768px){.jc-ex-grid-wrap{grid-template-columns:1fr;}}" +
      ".jc-ex-opt{width:100%;text-align:left;background:#2c2a27;color:#eceae6;border:1px solid #423e38;border-radius:7px;padding:9px 11px;font-size:12.5px;font-weight:700;cursor:pointer;margin-bottom:6px;}" +
      ".jc-ex-opt.ok{background:#233b1d;border-color:#81b64c;color:#c9f59d;}" +
      ".jc-ex-opt.bad{background:#421e1e;border-color:#e5484d;color:#ffb4b7;}" +
      ".jc-ex-grade{font-size:42px;font-weight:900;color:#81b64c;line-height:1;}" +
      ".jc-ex-row{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:7px 0;border-bottom:1px solid #2f2c28;font-size:12px;}" +
      ".jc-ex-row:last-child{border-bottom:none;}";
    document.head.appendChild(st);
  }

  function mirrorTheme() {
    var src = document.getElementById("jc-oa-live-theme-css");
    if (!src) return;
    var dst = document.getElementById("jc-exam-theme-mirror");
    if (!dst) { dst = document.createElement("style"); dst.id = "jc-exam-theme-mirror"; document.head.appendChild(dst); }
    var m = (src.textContent || "").replace(/#jc-oa-grid/g, "#jc-exam-grid");
    if (dst.textContent !== m) dst.textContent = m;
  }

  function ensurePanel() {
    ensureStyles();
    var shell = document.querySelector("#jc-oa-overlay .jc-oa-shell");
    if (!shell) return null;
    var p = document.getElementById("jc-oa-exam-panel");
    if (!p) { p = document.createElement("div"); p.id = "jc-oa-exam-panel"; shell.appendChild(p); }
    return p;
  }

  function openTestSetup() {
    stopTimer(); S.open = true; S.screen = "setup";
    var p = ensurePanel(); if (!p) return;
    p.classList.add("open");
    renderTest();
    fetch("/api/openings/exam/history").then(function (r) { return r.json(); }).then(function (d) {
      if (d && d.ok) { S.history = d.history || []; S.bestPct = d.best_pct || 0; S.totalExams = d.total_exams || 0; if (S.screen === "setup") renderTest(); }
    }).catch(function () {});
  }
  function closeTest() { stopTimer(); S.open = false; var p = document.getElementById("jc-oa-exam-panel"); if (p) p.classList.remove("open"); }

  function startTest() {
    var p = ensurePanel(); if (!p) return;
    p.innerHTML = '<div class="jc-ex-head"><strong>📝 Preparing Test...</strong><button type="button" class="jc-oa-close" id="jc-ex-x">✕</button></div><div class="jc-ex-body" style="text-align:center;padding:40px;color:#a9d18e;">Loading ' + S.count + ' test questions...</div>';
    document.getElementById("jc-ex-x").onclick = closeTest;
    fetch("/api/openings/exam/generate?tier=" + encodeURIComponent(S.tier) + "&count=" + S.count + "&qtype=" + encodeURIComponent(S.qtype))
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d || !d.ok || !d.questions || !d.questions.length) { openTestSetup(); return; }
        S.questions = d.questions; S.idx = 0; S.score = 0; S.answered = false; S.selSq = null; S.showHintArr = false;
        S.mistakes = []; S.sec = 0; S.screen = "run";
        stopTimer();
        S.timerId = setInterval(function () { S.sec++; var tEl = document.getElementById("jc-ex-timer"); if (tEl) tEl.textContent = fmtT(S.sec); }, 1000);
        if (typeof window.playSnd === "function") window.playSnd("start");
        renderTest();
      }).catch(openTestSetup);
  }

  function finishTest() {
    stopTimer(); S.screen = "result";
    fetch("/api/openings/exam/submit", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tier: S.tier, total_questions: S.questions.length, correct_count: S.score })
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (d && d.ok) { S.grade = d.grade; S.history = d.history || S.history; }
      if (typeof window.playSnd === "function") window.playSnd("notify");
      renderTest();
    }).catch(renderTest);
  }

  function onBoardTap(sq) {
    var q = S.questions[S.idx];
    if (!q || S.answered) return;

    // MODE A: FULL LINE (BOTH SIDES — User plays White AND Black moves from Move 1!)
    if (q.q_type === "full_line") {
      var plyIdx = q._plyIdx || 0;
      var st = q.steps[plyIdx];
      if (!st) return;
      var curFen = q._fenShow || q.fen;
      var bmap = parseFen(curFen), pc = bmap[sq], turnP = st.turn === "white" ? "w" : "b";

      if (!S.selSq) { if (pc && pc[0] === turnP) { S.selSq = sq; renderTestBoard(q, S.showHintArr); } return; }
      if (S.selSq === sq) { S.selSq = null; renderTestBoard(q, S.showHintArr); return; }
      if (pc && pc[0] === turnP) { S.selSq = sq; renderTestBoard(q, S.showHintArr); return; }

      var uci4 = S.selSq + sq;
      S.selSq = null;
      var fb = document.getElementById("jc-ex-fb");

      if (uci4 === st.uci.slice(0, 4)) {
        playTestSnd(st.san, false);
        q._fenShow = st.fen_after;
        q._lastF = st.from; q._lastT = st.to;
        q._plyIdx = plyIdx + 1;
        q._wrongStreak = 0;
        S.showHintArr = false;

        var mvStrip = document.getElementById("jc-ex-fl-moves");
        if (mvStrip) {
          mvStrip.textContent = q.steps.slice(0, q._plyIdx).map(function (x, i) { return (i % 2 === 0 ? ((i / 2 + 1) + ". ") : "") + x.san; }).join(" ");
        }

        if (q._plyIdx >= q.steps.length) {
          S.answered = true;
          var clean = !(q._hadMistake);
          if (clean) {
            S.score++;
            if (fb) fb.innerHTML = '<div class="jc-oa-status ok">✅ Perfect! All ' + q.steps.length + ' moves (White & Black) memorized cleanly!</div>';
          } else {
            S.mistakes.push({ title: q.title, eco: q.eco, answer: "Full line had " + (q._mistakeCount || 1) + " mistake(s) — Added to Due Review", line_id: q.line_id, is_eco: q.is_eco });
            flagDueReview(q);
            if (fb) fb.innerHTML = '<div class="jc-oa-status ok">✓ Line finished (' + (q._mistakeCount || 1) + ' mistake) — Queued in 📅 Due Review!</div>';
          }
          var nb = document.getElementById("jc-ex-next");
          if (nb) { nb.style.display = "block"; nb.textContent = (S.idx + 1 < S.questions.length) ? "Next Opening ▶" : "View Scorecard 🏆"; }
          var sc = document.getElementById("jc-ex-sc");
          if (sc) sc.textContent = "Score: " + S.score + "/" + (S.idx + 1);
          renderTestBoard(q, false);
        } else {
          var nxt = q.steps[q._plyIdx];
          var turnEl = document.getElementById("jc-ex-fl-turn");
          if (turnEl) turnEl.innerHTML = 'Move <strong>' + (q._plyIdx + 1) + '/' + q.steps.length + '</strong> · Play <strong>' + nxt.turn.toUpperCase() + '</strong>\'s move';
          if (fb) fb.innerHTML = '<div class="jc-oa-status ok">✓ ' + esc(st.san) + ' — Now play ' + nxt.turn.toUpperCase() + '!</div>';
          renderTestBoard(q, false);
        }
      } else {
        playTestSnd("", true);
        q._hadMistake = true;
        q._mistakeCount = (q._mistakeCount || 0) + 1;
        q._wrongStreak = (q._wrongStreak || 0) + 1;
        if (q._wrongStreak >= 2) S.showHintArr = true;
        if (fb) fb.innerHTML = '<div class="jc-oa-status err">✘ Not the book move for ' + st.turn.toUpperCase() + '! Try again' + (S.showHintArr ? (' — Hint: <strong>' + esc(st.san) + '</strong>') : ' or tap 💡 Hint.') + '</div>';
        renderTestBoard(q, S.showHintArr, sq);
      }
      return;
    }

    // MODE B: SINGLE BOARD MOVE
    if (q.q_type !== "board_move") return;
    var bm2 = parseFen(q.fen), pc2 = bm2[sq], myP = q.side === "white" ? "w" : "b";
    if (!S.selSq) { if (pc2 && pc2[0] === myP) { S.selSq = sq; renderTestBoard(q, false); } return; }
    if (S.selSq === sq) { S.selSq = null; renderTestBoard(q, false); return; }
    if (pc2 && pc2[0] === myP) { S.selSq = sq; renderTestBoard(q, false); return; }

    var m4 = S.selSq + sq; S.selSq = null; S.answered = true;
    var ok = (m4 === q.expected_uci.slice(0, 4));
    var fb2 = document.getElementById("jc-ex-fb");
    if (ok) {
      S.score++; playTestSnd(q.expected_san, false); q._fenShow = q.fen_after;
      renderTestBoard(q, true);
      if (fb2) fb2.innerHTML = '<div class="jc-oa-status ok">✅ Correct! ' + esc(q.expected_san) + ' — ' + esc(q.note) + '</div>';
    } else {
      playTestSnd("", true);
      S.mistakes.push({ title: q.title, eco: q.eco, answer: "Play " + q.expected_san + " (" + q.expected_from + "→" + q.expected_to + ")", line_id: q.line_id, is_eco: q.is_eco });
      flagDueReview(q);
      renderTestBoard(q, true, sq);
      if (fb2) fb2.innerHTML = '<div class="jc-oa-status err">✘ Wrong! Theory move was <strong>' + esc(q.expected_san) + '</strong> (' + esc(q.expected_from + "→" + q.expected_to) + ') · Added to Due Review</div>';
    }
    var nb2 = document.getElementById("jc-ex-next");
    if (nb2) { nb2.style.display = "block"; nb2.textContent = (S.idx + 1 < S.questions.length) ? "Next Question ▶" : "View Scorecard 🏆"; }
    var sc2 = document.getElementById("jc-ex-sc");
    if (sc2) sc2.textContent = "Score: " + S.score + "/" + (S.idx + 1);
  }

  function renderTestBoard(q, showArr, wrongSq) {
    var grid = document.getElementById("jc-exam-grid");
    if (!grid) return;
    var ori = q._ori || q.side || "white";
    var bmap = parseFen(q._fenShow || q.fen);
    var lf = q._lastF || q.last_from, lt = q._lastT || q.last_to;
    grid.innerHTML = "";
    for (var row = 0; row < 8; row++) {
      for (var col = 0; col < 8; col++) {
        var fi = ori === "white" ? col : (7 - col), rk = ori === "white" ? (8 - row) : (row + 1);
        var sq = FILES[fi] + rk;
        var d = document.createElement("div");
        d.className = "jc-oa-sq " + (((fi + rk) % 2 === 1) ? "light" : "dark");
        if (S.selSq === sq) d.classList.add("selected");
        if (lf === sq || lt === sq) d.classList.add("last-move");
        if (wrongSq === sq) d.classList.add("wrong-flash");
        if (col === 0) { var cr = document.createElement("span"); cr.className = "jc-oa-coord-r"; cr.textContent = String(rk); d.appendChild(cr); }
        if (row === 7) { var cf = document.createElement("span"); cf.className = "jc-oa-coord-f"; cf.textContent = FILES[fi]; d.appendChild(cf); }
        if (bmap[sq]) {
          var img = document.createElement("img");
          img.src = pieceUrl(bmap[sq]);
          img.onerror = (function (c) { return function () { this.src = "/static/pieces/chesscom_neo/" + c + ".png"; }; })(bmap[sq]);
          d.appendChild(img);
        }
        (function (sName) { d.onclick = function () { onBoardTap(sName); }; })(sq);
        grid.appendChild(d);
      }
    }
    var arr = document.getElementById("jc-exam-arrow");
    if (arr) {
      if (showArr && q.q_type === "full_line" && q.steps[q._plyIdx || 0]) {
        var cs = q.steps[q._plyIdx || 0];
        arr.innerHTML = arrowSvg(cs.from, cs.to, ori, "rgba(250, 204, 21, 0.92)");
      } else if (showArr && q.q_type === "board_move" && !q._fenShow) {
        arr.innerHTML = arrowSvg(q.expected_from, q.expected_to, ori, "rgba(129, 182, 76, 0.92)");
      } else {
        arr.innerHTML = "";
      }
    }
  }

  function renderTest() {
    var p = ensurePanel(); if (!p) return;
    mirrorTheme();

    if (S.screen === "setup") {
      var tiers = [["all","All Tiers"],["beginner","Beginner"],["intermediate","Intermediate"],["pro","Pro"],["master","Master"],["grandmaster","GM (2400+)"]];
      var formats = [
        ["full_line", "Full Line (Both Sides)"],
        ["mixed", "Mixed"],
        ["move", "Single Move"],
        ["identify", "Identify Opening"]
      ];
      var histHtml = S.history.length
        ? S.history.slice(0, 6).map(function (h) {
            return '<div class="jc-ex-row"><span><strong>' + esc(String(h.tier || "all").toUpperCase()) + '</strong> · ' + h.correct_count + '/' + h.total_questions + '</span><span style="color:#a9d18e;font-weight:800;">' + h.score_pct + '%</span></div>';
          }).join("")
        : '<div style="font-size:12px;color:#8f8b83;">No tests taken yet. Pick your settings and start!</div>';

      p.innerHTML =
        '<div class="jc-ex-head"><div style="font-size:15px;font-weight:800;color:#fff;">📝 Opening Test</div><button type="button" class="jc-oa-close" id="jc-ex-x">✕</button></div>' +
        '<div class="jc-ex-body">' +
          '<div class="jc-ex-box"><div class="jc-ex-lbl">1. Select Level</div><div class="jc-ex-chips">' +
            tiers.map(function (t) { return '<button type="button" class="jc-ex-chip ' + (S.tier === t[0] ? "active" : "") + '" data-t="' + t[0] + '">' + t[1] + '</button>'; }).join("") +
          '</div></div>' +
          '<div class="jc-ex-box"><div class="jc-ex-lbl">2. Questions</div><div class="jc-ex-chips">' +
            [10, 20, 50].map(function (n) { return '<button type="button" class="jc-ex-chip ' + (S.count === n ? "active" : "") + '" data-n="' + n + '">' + n + ' Questions</button>'; }).join("") +
          '</div></div>' +
          '<div class="jc-ex-box"><div class="jc-ex-lbl">3. Test Format</div><div class="jc-ex-chips">' +
            formats.map(function (f) { return '<button type="button" class="jc-ex-chip ' + (S.qtype === f[0] ? "active" : "") + '" data-f="' + f[0] + '">' + f[1] + '</button>'; }).join("") +
          '</div></div>' +
          '<button type="button" class="jc-oa-btn primary" id="jc-ex-start" style="width:100%;padding:12px;font-size:14px;margin-bottom:12px;">▶ Start ' + S.count + '-Question Test</button>' +
          '<div class="jc-ex-box"><div class="jc-ex-lbl">Recent Test History (Best: ' + S.bestPct + '% · Total: ' + S.totalExams + ')</div>' + histHtml + '</div>' +
        '</div>';

      document.getElementById("jc-ex-x").onclick = closeTest;
      document.getElementById("jc-ex-start").onclick = startTest;
      p.querySelectorAll("[data-t]").forEach(function (b) { b.onclick = function () { S.tier = b.getAttribute("data-t"); renderTest(); }; });
      p.querySelectorAll("[data-n]").forEach(function (b) { b.onclick = function () { S.count = parseInt(b.getAttribute("data-n"), 10); renderTest(); }; });
      p.querySelectorAll("[data-f]").forEach(function (b) { b.onclick = function () { S.qtype = b.getAttribute("data-f"); renderTest(); }; });
      return;
    }

    if (S.screen === "run") {
      var q = S.questions[S.idx];
      var pct = Math.round(((S.idx + 1) / Math.max(1, S.questions.length)) * 100);
      var promptHtml = "";
      if (q.q_type === "full_line") {
        var curSt = q.steps[q._plyIdx || 0] || q.steps[0];
        promptHtml =
          '<div style="font-size:14.5px;font-weight:800;color:#fff;margin-bottom:4px;">' + esc(q.eco + ": " + q.title) + '</div>' +
          '<div id="jc-ex-fl-turn" style="font-size:12px;color:#b7e48b;margin-bottom:6px;">Move <strong>' + ((q._plyIdx || 0) + 1) + '/' + q.steps.length + '</strong> · Play <strong>' + curSt.turn.toUpperCase() + '</strong>\'s move (Both Sides!)</div>' +
          '<div id="jc-ex-fl-moves" style="font-size:11.5px;color:#9e9a92;font-family:monospace;min-height:18px;margin-bottom:8px;">Play Move 1 on the board...</div>' +
          '<div style="display:flex;gap:6px;margin-bottom:6px;">' +
            '<button type="button" class="jc-oa-btn subtle" id="jc-ex-hint" style="padding:6px 10px;font-size:11.5px;">💡 Hint</button>' +
            '<button type="button" class="jc-oa-btn subtle" id="jc-ex-flip" style="padding:6px 10px;font-size:11.5px;">⇅ Flip</button>' +
          '</div>';
      } else if (q.q_type === "board_move") {
        promptHtml =
          '<div style="font-size:14px;font-weight:800;color:#fff;margin-bottom:4px;">' + esc(q.eco + ": " + q.title) + '</div>' +
          '<div style="font-size:12px;color:#b7e48b;margin-bottom:6px;">Play <strong>' + q.side.toUpperCase() + '</strong>\'s theory move on the board (Ply ' + q.ply + ')</div>' +
          '<div style="font-size:11.5px;color:#9e9a92;font-family:monospace;margin-bottom:8px;">' + esc(q.moves_so_far || "Starting Position") + '</div>';
      } else {
        promptHtml =
          '<div style="font-size:14px;font-weight:800;color:#fff;margin-bottom:4px;">Identify This Opening</div>' +
          '<div style="font-size:11.5px;color:#b7e48b;font-family:monospace;margin-bottom:10px;">' + esc(q.moves_so_far) + '</div>' +
          q.options.map(function (o, i) { return '<button type="button" class="jc-ex-opt" data-opt="' + i + '">' + esc(o) + '</button>'; }).join("");
      }

      p.innerHTML =
        '<div class="jc-ex-head">' +
          '<div style="display:flex;align-items:center;gap:10px;font-size:12.5px;font-weight:800;">' +
            '<span>Q ' + (S.idx + 1) + '/' + S.questions.length + '</span>' +
            '<span id="jc-ex-sc" style="color:#a9d18e;">Score: ' + S.score + '/' + S.idx + '</span>' +
            '<span id="jc-ex-timer" style="color:#f0c15c;font-family:monospace;">' + fmtT(S.sec) + '</span>' +
          '</div>' +
          '<button type="button" class="jc-oa-close" id="jc-ex-x">✕</button>' +
        '</div>' +
        '<div class="jc-ex-body">' +
          '<div class="jc-ex-pbar"><div class="jc-ex-pfill" style="width:' + pct + '%;"></div></div>' +
          '<div class="jc-ex-grid-wrap">' +
            '<div class="jc-oa-board-box"><div class="jc-oa-board-grid" id="jc-exam-grid"></div><svg class="jc-oa-arrow-svg" id="jc-exam-arrow" viewBox="0 0 800 800"></svg></div>' +
            '<div class="jc-ex-box">' + promptHtml + '<div id="jc-ex-fb"></div><button type="button" class="jc-oa-btn primary" id="jc-ex-next" style="display:none;width:100%;margin-top:10px;padding:10px;">Next Question ▶</button></div>' +
          '</div>' +
        '</div>';

      document.getElementById("jc-ex-x").onclick = openTestSetup;
      document.getElementById("jc-ex-next").onclick = function () {
        if (S.idx + 1 < S.questions.length) { S.idx++; S.answered = false; S.selSq = null; S.showHintArr = false; renderTest(); }
        else finishTest();
      };
      var hBtn = document.getElementById("jc-ex-hint");
      if (hBtn) hBtn.onclick = function () {
        var cs = q.steps[q._plyIdx || 0];
        if (!cs) return;
        q._hadMistake = true; q._mistakeCount = (q._mistakeCount || 0) + 1; S.showHintArr = true;
        var fb = document.getElementById("jc-ex-fb");
        if (fb) fb.innerHTML = '<div class="jc-oa-status info">💡 Hint: Play <strong>' + esc(cs.san) + '</strong> (' + esc(cs.from + "→" + cs.to) + ')</div>';
        renderTestBoard(q, true);
      };
      var fBtn = document.getElementById("jc-ex-flip");
      if (fBtn) fBtn.onclick = function () { q._ori = ((q._ori || "white") === "white") ? "black" : "white"; renderTestBoard(q, S.showHintArr); };

      p.querySelectorAll("[data-opt]").forEach(function (btn) {
        btn.onclick = function () {
          if (S.answered) return;
          S.answered = true;
          var chosen = q.options[parseInt(btn.getAttribute("data-opt"), 10)];
          var ok = (chosen === q.correct_option);
          var fb = document.getElementById("jc-ex-fb");
          if (ok) {
            S.score++; btn.classList.add("ok"); playTestSnd("e4", false);
            if (fb) fb.innerHTML = '<div class="jc-oa-status ok">✅ Spot on!</div>';
          } else {
            btn.classList.add("bad"); playTestSnd("", true);
            p.querySelectorAll("[data-opt]").forEach(function (b2) { if (q.options[parseInt(b2.getAttribute("data-opt"), 10)] === q.correct_option) b2.classList.add("ok"); });
            S.mistakes.push({ title: q.title, eco: q.eco, answer: q.correct_option, line_id: q.line_id, is_eco: q.is_eco });
            flagDueReview(q);
            if (fb) fb.innerHTML = '<div class="jc-oa-status err">✘ Correct: <strong>' + esc(q.correct_option) + '</strong> · Added to Due Review</div>';
          }
          var nb = document.getElementById("jc-ex-next");
          if (nb) { nb.style.display = "block"; nb.textContent = (S.idx + 1 < S.questions.length) ? "Next Question ▶" : "View Scorecard 🏆"; }
          var sc = document.getElementById("jc-ex-sc");
          if (sc) sc.textContent = "Score: " + S.score + "/" + (S.idx + 1);
        };
      });
      renderTestBoard(q, false);
      return;
    }

    var pctRes = Math.round((S.score * 100) / Math.max(1, S.questions.length));
    var grade = S.grade || (pctRes >= 95 ? "S" : pctRes >= 85 ? "A+" : pctRes >= 75 ? "A" : pctRes >= 60 ? "B" : pctRes >= 45 ? "C" : "D");
    var mHtml = S.mistakes.length
      ? S.mistakes.map(function (m, i) {
          return '<div class="jc-ex-row"><div><strong>' + esc(m.eco + " " + m.title) + '</strong><div style="color:#ff9b96;font-size:11px;">' + esc(m.answer) + '</div></div><button type="button" class="jc-oa-btn primary" data-prac="' + i + '" style="flex:0 0 auto;padding:5px 9px;">📖 Practice</button></div>';
        }).join("")
      : '<div style="color:#a9d18e;font-size:13px;font-weight:700;">🎉 Flawless score! Zero mistakes!</div>';

    p.innerHTML =
      '<div class="jc-ex-head"><div style="font-size:15px;font-weight:800;color:#fff;">🏆 Test Scorecard</div><button type="button" class="jc-oa-close" id="jc-ex-x">✕</button></div>' +
      '<div class="jc-ex-body">' +
        '<div class="jc-ex-box" style="text-align:center;">' +
          '<div class="jc-ex-grade">' + grade + '</div>' +
          '<div style="font-size:16px;font-weight:800;color:#fff;margin-top:6px;">' + S.score + ' / ' + S.questions.length + ' (' + pctRes + '%)</div>' +
          '<div style="font-size:12px;color:#9e9a92;margin-top:3px;">Level: ' + esc(S.tier.toUpperCase()) + ' · Time: ' + fmtT(S.sec) + '</div>' +
          '<div style="display:flex;gap:8px;margin-top:12px;">' +
            '<button type="button" class="jc-oa-btn primary" id="jc-ex-retake">↺ New Test</button>' +
            '<button type="button" class="jc-oa-btn subtle" id="jc-ex-done">← Academy</button>' +
          '</div>' +
        '</div>' +
        '<div class="jc-ex-box"><div class="jc-ex-lbl">Mistakes Added to 📅 Due Review (' + S.mistakes.length + ')</div>' + mHtml + '</div>' +
      '</div>';

    document.getElementById("jc-ex-x").onclick = closeTest;
    document.getElementById("jc-ex-done").onclick = closeTest;
    document.getElementById("jc-ex-retake").onclick = openTestSetup;
    p.querySelectorAll("[data-prac]").forEach(function (b) {
      b.onclick = function () {
        var m = S.mistakes[parseInt(b.getAttribute("data-prac"), 10)];
        closeTest();
        if (m && typeof window.openJohnnyOpeningAcademy === "function") window.openJohnnyOpeningAcademy({ lineId: m.line_id, mode: "learn", isEco: m.is_eco });
      };
    });
  }

  function mountTestButton() {
    var closeBtn = document.getElementById("jc-oa-close");
    if (!closeBtn || document.getElementById("jc-oa-exam-btn")) return;
    ensureStyles();
    var btn = document.createElement("button");
    btn.id = "jc-oa-exam-btn"; btn.type = "button"; btn.textContent = "📝 Test";
    btn.onclick = openTestSetup;
    var wrap = document.createElement("div");
    wrap.style.cssText = "display:flex;align-items:center;";
    closeBtn.parentNode.insertBefore(wrap, closeBtn);
    wrap.appendChild(btn);
    wrap.appendChild(closeBtn);
  }

  setInterval(function () { mountTestButton(); if (S.open) mirrorTheme(); }, 500);
})();
