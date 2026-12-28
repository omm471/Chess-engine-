(function() {
    "use strict";

    var state = {
        lastHistoryLen: 0,
        turnStartTs: performance.now(),
        initialWhiteSec: 600,
        initialBlackSec: 600,
        whiteRemExact: 600,
        blackRemExact: 600,
        incrementSec: 0,
        isTimed: true
    };

    function formatClkTag(totalSec) {
        var s = Math.max(0, Number(totalSec) || 0);
        var h = Math.floor(s / 3600);
        var m = Math.floor((s % 3600) / 60);
        var rem = s % 60;
        var secInt = Math.floor(rem);
        var tenths = Math.floor((rem - secInt) * 10);
        return h + ":" + String(m).padStart(2, "0") + ":" + String(secInt).padStart(2, "0") + "." + tenths;
    }

    function formatShortSec(sec) {
        var s = Math.max(0, Number(sec) || 0);
        if (s >= 60) {
            var m = Math.floor(s / 60);
            var r = (s % 60).toFixed(0).padStart(2, "0");
            return m + "m " + r + "s";
        }
        return s.toFixed(1) + "s";
    }

    function resetTimingForNewGame() {
        var wt = (typeof whiteTime !== "undefined") ? Number(whiteTime) : 600;
        var bt = (typeof blackTime !== "undefined") ? Number(blackTime) : 600;
        var inc = (typeof whiteIncrement !== "undefined") ? Number(whiteIncrement) : 0;
        var inf = (typeof isInfiniteTime !== "undefined") ? !!isInfiniteTime : (wt <= 0 && bt <= 0);

        state.initialWhiteSec = wt > 0 ? wt : 600;
        state.initialBlackSec = bt > 0 ? bt : 600;
        state.whiteRemExact = state.initialWhiteSec;
        state.blackRemExact = state.initialBlackSec;
        state.incrementSec = inc || 0;
        state.isTimed = !inf;
        state.turnStartTs = performance.now();
        state.lastHistoryLen = (window.gameHistory && window.gameHistory.length) ? window.gameHistory.length : 1;
    }

    function recordLatestMoveTime() {
        if (!window.gameHistory || !Array.isArray(window.gameHistory)) return;
        if (document.body && document.body.classList.contains("jc-tactics-active")) return;
        if (typeof isAnalysisBranchMode !== "undefined" && isAnalysisBranchMode) return;

        var len = window.gameHistory.length;
        if (len <= 1) {
            state.lastHistoryLen = len;
            state.turnStartTs = performance.now();
            return;
        }

        if (len > state.lastHistoryLen) {
            var now = performance.now();
            var spent = Math.max(0.1, Math.round(((now - state.turnStartTs) / 1000) * 10) / 10);
            var rec = window.gameHistory[len - 1];

            if (rec && rec.moveObj && rec.timeSpent === undefined) {
                rec.timeSpent = spent;
                var col = rec.moveObj.color || ((len - 1) % 2 === 1 ? "w" : "b");

                if (state.isTimed) {
                    if (col === "w") {
                        state.whiteRemExact = Math.max(0, state.whiteRemExact - spent + state.incrementSec);
                        // Keep synced within 1.5s of integer whiteTime if available
                        if (typeof whiteTime !== "undefined" && Math.abs(state.whiteRemExact - whiteTime) > 2.0) {
                            state.whiteRemExact = Math.max(0, Number(whiteTime));
                        }
                        rec.clkRemaining = Math.round(state.whiteRemExact * 10) / 10;
                    } else {
                        state.blackRemExact = Math.max(0, state.blackRemExact - spent + state.incrementSec);
                        if (typeof blackTime !== "undefined" && Math.abs(state.blackRemExact - blackTime) > 2.0) {
                            state.blackRemExact = Math.max(0, Number(blackTime));
                        }
                        rec.clkRemaining = Math.round(state.blackRemExact * 10) / 10;
                    }
                    rec.clkTag = formatClkTag(rec.clkRemaining);
                } else {
                    rec.emtTag = formatClkTag(spent);
                }
            }

            state.lastHistoryLen = len;
            state.turnStartTs = now;
        } else if (len < state.lastHistoryLen) {
            // Undo / takeback occurred
            state.lastHistoryLen = len;
            state.turnStartTs = performance.now();
        }
    }

    // Build PGN movetext with standard Chess.com / Lichess {[%clk H:MM:SS.d]} tags
    function buildTimedMovetext() {
        if (!window.gameHistory || window.gameHistory.length <= 1) return "";
        var parts = [];
        for (var i = 1; i < window.gameHistory.length; i++) {
            var rec = window.gameHistory[i];
            if (!rec || !rec.moveObj || !rec.moveObj.san) continue;
            var san = rec.moveObj.san;
            var moveNo = Math.ceil(i / 2);
            var isWhite = (i % 2 === 1);
            var prefix = isWhite ? (moveNo + ". ") : "";
            var tag = "";
            if (rec.clkTag) {
                tag = " {[%clk " + rec.clkTag + "]}";
            } else if (rec.emtTag) {
                tag = " {[%emt " + rec.emtTag + "]}";
            }
            parts.push(prefix + san + tag);
        }
        return parts.join(" ");
    }

    function isClkExportEnabled() {
        try { return localStorage.getItem("jc_include_pgn_clk") !== "off"; } catch (e) { return true; }
    }
    window.jcTogglePgnClkExport = function(on) {
        try { localStorage.setItem("jc_include_pgn_clk", on ? "on" : "off"); } catch (e) {}
        var boxes = document.querySelectorAll("#branded-pgn-box, #share-pgn-box, #share-modal textarea");
        if (boxes.length && typeof window.buildBrandedPGN === "function") {
            var basePgn = window.buildBrandedPGN();
            for (var i = 0; i < boxes.length; i++) {
                boxes[i].value = on ? enhancePgnString(basePgn) : basePgn.replace(/\s*\{\[%(?:clk|emt)[^}]*\]\}/g, "");
            }
        }
    };
    window.jcApplyPgnClocksToHistory = function(rawPgn) {
        /* JC_V50_TIMELESS_PGN */
        var _hasClkTags = /\[%\s*(?:clk|emt)\s+/i.test(String(rawPgn || ''));
        window.__jcImportedPgnHasClocks = _hasClkTags;
        try {
            if (document.body) {
                if (!_hasClkTags && (window.__jcPgnWorkspaceActive || window.gameMode === 'archive')) {
                    document.body.classList.add('jc-pgn-no-clocks');
                } else if (_hasClkTags) {
                    document.body.classList.remove('jc-pgn-no-clocks');
                }
            }
            if (!_hasClkTags && Array.isArray(window.gameHistory)) {
                for (var _ci = 0; _ci < window.gameHistory.length; _ci++) {
                    var _cr = window.gameHistory[_ci];
                    if (_cr) { delete _cr.clk; delete _cr.emt; delete _cr.whiteClock; delete _cr.blackClock; delete _cr.moveTime; }
                }
            }
        } catch (_e) {}
        if (!rawPgn || !window.gameHistory || window.gameHistory.length <= 1) return;
        var matches = [];
        var re = /\{\[%(clk|emt)\s+(\d+):(\d+):(\d+(?:\.\d+)?)\]\}/gi;
        var m;
        while ((m = re.exec(rawPgn)) !== null) {
            var sec = parseInt(m[2], 10) * 3600 + parseInt(m[3], 10) * 60 + parseFloat(m[4]);
            matches.push({ kind: m[1].toLowerCase(), sec: sec });
        }
        if (!matches.length) return;
        var prevW = null, prevB = null;
        for (var i = 0; i < matches.length && (i + 1) < window.gameHistory.length; i++) {
            var rec = window.gameHistory[i + 1];
            var it = matches[i];
            var isW = (i % 2 === 0);
            if (it.kind === "emt") {
                rec.timeSpent = Math.max(0.1, Math.round(it.sec * 10) / 10);
                rec.emtTag = formatClkTag(it.sec);
            } else {
                var prev = isW ? prevW : prevB;
                if (prev !== null) rec.timeSpent = Math.max(0.1, Math.round(Math.max(0.1, prev - it.sec) * 10) / 10);
                else rec.timeSpent = 0.5;
                if (isW) prevW = it.sec; else prevB = it.sec;
                rec.clkRemaining = it.sec;
                rec.clkTag = formatClkTag(it.sec);
            }
        }
    };

    function enhancePgnString(rawPgn) {
        if (!isClkExportEnabled()) return rawPgn ? rawPgn.replace(/\s*\{\[%(?:clk|emt)[^}]*\]\}/g, "") : rawPgn;
        if (!rawPgn || (document.body && document.body.classList.contains("jc-tactics-active"))) return rawPgn;
        if (!window.gameHistory || window.gameHistory.length <= 1) return rawPgn;

        var hasTiming = window.gameHistory.some(function(r) { return r && (r.clkTag || r.emtTag); });
        if (!hasTiming) return rawPgn;

        var timedMoves = buildTimedMovetext();
        if (!timedMoves) return rawPgn;

        // Preserve existing PGN headers and inject [TimeControl "..."]
        var lines = rawPgn.split(/\r?\n/);
        var headers = [];
        var hasTimeControl = false;
        var resultTag = "*";

        for (var i = 0; i < lines.length; i++) {
            var ln = lines[i].trim();
            if (ln.indexOf("[") === 0 && ln.lastIndexOf("]") === ln.length - 1) {
                if (/^\[TimeControl\s/i.test(ln)) hasTimeControl = true;
                var rm = ln.match(/^\[Result\s+"([^"]+)"\]/i);
                if (rm) resultTag = rm[1];
                headers.push(ln);
            }
        }

        if (!hasTimeControl) {
            var tcVal = state.isTimed ? (Math.round(state.initialWhiteSec) + "+" + Math.round(state.incrementSec)) : "-";
            headers.push('[TimeControl "' + tcVal + '"]');
        }

        return headers.join("\n") + "\n\n" + timedMoves + " " + resultTag;
    }

    function injectTimeChartStyles() {
        if (document.getElementById("jc-move-time-css")) return;
        var st = document.createElement("style");
        st.id = "jc-move-time-css";
        st.textContent = [
            "#jc-move-time-panel { background:#161512; border:1px solid #312f2c; border-radius:8px; padding:10px; margin-top:10px; text-align:left; }",
            ".jc-mt-head { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:6px; margin-bottom:8px; }",
            ".jc-mt-title { color:#f0c15c; font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:0.4px; }",
            ".jc-mt-summary { display:grid; grid-template-columns:1fr 1fr; gap:6px; margin-bottom:8px; }",
            ".jc-mt-card { background:#1e1d1a; border:1px solid #2e2c29; border-radius:6px; padding:6px 8px; font-size:11px; color:#ccc; }",
            ".jc-mt-card b { color:#fff; }",
            ".jc-mt-list { max-height:220px; overflow-y:auto; padding-right:2px; }",
            ".jc-mt-row { display:grid; grid-template-columns:28px 1fr 1fr; gap:6px; align-items:center; padding:4px 0; border-bottom:1px solid #24221f; font-size:11px; }",
            ".jc-mt-num { color:#888; font-weight:700; text-align:right; font-size:10.5px; }",
            ".jc-mt-cell { display:flex; flex-direction:column; gap:2px; }",
            ".jc-mt-top { display:flex; justify-content:space-between; font-size:10.5px; }",
            ".jc-mt-san { color:#eee; font-weight:700; }",
            ".jc-mt-sec { color:#aaa; font-variant-numeric:tabular-nums; }",
            ".jc-mt-bar-bg { width:100%; height:6px; background:#262421; border-radius:3px; overflow:hidden; }",
            ".jc-mt-bar-w { height:100%; background:#e6e6e6; border-radius:3px; }",
            ".jc-mt-bar-b { height:100%; background:#5c9ded; border-radius:3px; }"
        ].join("\n");
        document.head.appendChild(st);
    }

    window.renderMoveTimeComparison = function(containerId) {
        injectTimeChartStyles();
        var host = document.getElementById(containerId);
        if (!host) return;

        var hist = window.gameHistory || [];
        if (hist.length <= 1) {
            host.innerHTML = '<div style="color:#888;font-size:11.5px;padding:6px 0;">Play moves to see White vs Black move-time comparison.</div>';
            return;
        }

        var pairs = [];
        var maxSec = 1.0;
        var wTotal = 0, wCnt = 0, wMax = 0;
        var bTotal = 0, bCnt = 0, bMax = 0;

        for (var i = 1; i < hist.length; i += 2) {
            var wRec = hist[i];
            var bRec = hist[i + 1];
            var wSec = (wRec && wRec.timeSpent !== undefined) ? Number(wRec.timeSpent) : null;
            var bSec = (bRec && bRec.timeSpent !== undefined) ? Number(bRec.timeSpent) : null;

            if (wSec !== null) {
                wTotal += wSec; wCnt++;
                if (wSec > wMax) wMax = wSec;
                if (wSec > maxSec) maxSec = wSec;
            }
            if (bSec !== null) {
                bTotal += bSec; bCnt++;
                if (bSec > bMax) bMax = bSec;
                if (bSec > maxSec) maxSec = bSec;
            }

            pairs.push({
                num: Math.ceil(i / 2),
                wSan: (wRec && wRec.moveObj) ? wRec.moveObj.san : "",
                wSec: wSec,
                bSan: (bRec && bRec.moveObj) ? bRec.moveObj.san : "",
                bSec: bSec
            });
        }

        if (wCnt === 0 && bCnt === 0) {
            host.style.display = "none";
            return;
        }
        host.style.display = "block";
        var wAvg = wCnt ? (wTotal / wCnt).toFixed(1) + "s" : "--";
        var bAvg = bCnt ? (bTotal / bCnt).toFixed(1) + "s" : "--";

        var html = [
            '<div class="jc-mt-head">',
            '  <span class="jc-mt-title">⏱ Move Time Comparison (White vs Black)</span>',
            '  <label style="display:inline-flex;align-items:center;gap:4px;font-size:10px;color:#81b64c;font-weight:700;cursor:pointer;white-space:nowrap;"><input type="checkbox" ' + (isClkExportEnabled() ? 'checked ' : '') + 'onchange="window.jcTogglePgnClkExport(this.checked)" style="width:13px;height:13px;accent-color:#81b64c;"> Attach [%clk] to PGN</label>',
            '</div>',
            '<div class="jc-mt-summary">',
            '  <div class="jc-mt-card">♔ White Avg: <b>' + wAvg + '</b> • Max: <b>' + (wCnt ? formatShortSec(wMax) : "--") + '</b></div>',
            '  <div class="jc-mt-card">♚ Black Avg: <b>' + bAvg + '</b> • Max: <b>' + (bCnt ? formatShortSec(bMax) : "--") + '</b></div>',
            '</div>',
            '<div class="jc-mt-list">'
        ];

        for (var p = 0; p < pairs.length; p++) {
            var row = pairs[p];
            var wPct = row.wSec !== null ? Math.max(4, Math.round((row.wSec / maxSec) * 100)) : 0;
            var bPct = row.bSec !== null ? Math.max(4, Math.round((row.bSec / maxSec) * 100)) : 0;

            html.push(
                '<div class="jc-mt-row">' +
                '  <div class="jc-mt-num">' + row.num + '.</div>' +
                '  <div class="jc-mt-cell">' +
                '    <div class="jc-mt-top"><span class="jc-mt-san">' + row.wSan + '</span><span class="jc-mt-sec">' + (row.wSec !== null ? formatShortSec(row.wSec) : "--") + '</span></div>' +
                '    <div class="jc-mt-bar-bg"><div class="jc-mt-bar-w" style="width:' + wPct + '%;"></div></div>' +
                '  </div>' +
                '  <div class="jc-mt-cell">' +
                '    <div class="jc-mt-top"><span class="jc-mt-san">' + row.bSan + '</span><span class="jc-mt-sec">' + (row.bSec !== null ? formatShortSec(row.bSec) : "--") + '</span></div>' +
                '    <div class="jc-mt-bar-bg"><div class="jc-mt-bar-b" style="width:' + bPct + '%;"></div></div>' +
                '  </div>' +
                '</div>'
            );
        }

        html.push('</div>');
        host.innerHTML = html.join("");
    };

    function injectTimePanelIntoReportModal() {
        var modal = document.getElementById("deep-report-modal") || document.getElementById("report-modal") || document.getElementById("kundli-modal");
        if (!modal) {
            var graph = document.getElementById("kundli-eval-graph");
            if (graph) modal = graph.closest(".modal-content") || graph.parentElement;
        }
        if (!modal) return;
        var content = modal.querySelector(".modal-content") || modal;
        var panel = document.getElementById("jc-move-time-panel");
        if (!panel) {
            panel = document.createElement("div");
            panel.id = "jc-move-time-panel";
            content.appendChild(panel);
        }
        window.renderMoveTimeComparison("jc-move-time-panel");
    }

    // Hook everything cleanly after all scripts load
    window.addEventListener("load", function() {
        resetTimingForNewGame();

        if (typeof window.startGame === "function" && !window.startGame._jcTimeWrapped) {
            var _origStart = window.startGame;
            window.startGame = function() {
                var out = _origStart.apply(this, arguments);
                setTimeout(resetTimingForNewGame, 30);
                return out;
            };
            window.startGame._jcTimeWrapped = true;
        }

        if (typeof window.renderBoard === "function" && !window.renderBoard._jcTimeWrapped) {
            var _origRender = window.renderBoard;
            window.renderBoard = function() {
                recordLatestMoveTime();
                return _origRender.apply(this, arguments);
            };
            window.renderBoard._jcTimeWrapped = true;
        }

        if (typeof window.openShareModal === "function" && !window.openShareModal._jcTimeWrapped) {
            var _origShare = window.openShareModal;
            function _stripClkComments(pgnStr) {
                if (!pgnStr) return pgnStr;
                return String(pgnStr)
                    .replace(/\s*\{\s*\[%clk[^\}]*\]\s*\}/g, "")
                    .replace(/\s*\[%clk[^\]]*\]/g, "");
            }
            function _hasActualClockData(samplePgn) {
                try {
                    if (samplePgn && /\[%clk\s+\d/.test(samplePgn)) {
                        if (state.isTimed && !(typeof isInfiniteTime !== "undefined" && isInfiniteTime)) return true;
                    }
                    if (!state.isTimed) return false;
                    if (typeof isInfiniteTime !== "undefined" && isInfiniteTime) return false;
                    if (typeof gameHistory !== "undefined" && Array.isArray(gameHistory)) {
                        for (var k = 1; k < gameHistory.length; k++) {
                            var m = gameHistory[k];
                            if (!m) continue;
                            if ((typeof m.moveTimeSec === "number" && m.moveTimeSec > 0) ||
                                (typeof m.spentSec === "number" && m.spentSec > 0) ||
                                m.clkTag || m.clkStr || m.clockAfter != null) {
                                return true;
                            }
                        }
                    }
                } catch (e) {}
                return false;
            }
            window.openShareModal = function() {
                var out = _origShare.apply(this, arguments);
                setTimeout(function() {
                    var sm = document.getElementById("share-modal");
                    var boxes = document.querySelectorAll("#branded-pgn-box, #share-pgn-box, #share-pgn-text, #pgn-box, #share-modal textarea");
                    var firstVal = "";
                    for (var b = 0; b < boxes.length; b++) {
                        if (boxes[b].value) { firstVal = boxes[b].value; break; }
                    }
                    var hasData = _hasActualClockData(firstVal);
                    var shouldCheck = hasData && isClkExportEnabled();

                    if (sm) {
                        var row = document.getElementById("jc-share-clk-row");
                        if (!row) {
                            var ta = sm.querySelector("textarea");
                            if (ta && ta.parentNode) {
                                row = document.createElement("label");
                                row.id = "jc-share-clk-row";
                                row.style.cssText = "display:flex;align-items:center;justify-content:space-between;background:#181715;border:1px solid #312f2c;border-radius:5px;padding:6px 8px;margin-top:6px;font-size:11px;color:#d8d8d8;cursor:pointer;";
                                row.innerHTML = '<span id="jc-share-clk-lbl">⏱ Include Move Timestamps ([%clk]) in PGN</span><input id="jc-share-clk-chk" type="checkbox" style="width:16px;height:16px;accent-color:#81b64c;">';
                                ta.parentNode.insertBefore(row, ta.nextSibling);
                            }
                        }
                        var chk = document.getElementById("jc-share-clk-chk");
                        var lbl = document.getElementById("jc-share-clk-lbl");
                        if (chk) {
                            chk.checked = shouldCheck;
                            chk.onchange = function() {
                                if (typeof window.jcTogglePgnClkExport === "function") {
                                    window.jcTogglePgnClkExport(this.checked);
                                }
                                var curBoxes = document.querySelectorAll("#branded-pgn-box, #share-pgn-box, #share-pgn-text, #pgn-box, #share-modal textarea");
                                for (var j = 0; j < curBoxes.length; j++) {
                                    if (!curBoxes[j].value) continue;
                                    curBoxes[j].value = this.checked
                                        ? enhancePgnString(_stripClkComments(curBoxes[j].value))
                                        : _stripClkComments(curBoxes[j].value);
                                }
                            };
                        }
                        if (lbl) {
                            lbl.textContent = hasData
                                ? "⏱ Include Move Timestamps ([%clk]) in PGN"
                                : "⏱ Include Move Timestamps ([%clk]) in PGN (No clock data)";
                        }
                    }

                    for (var i = 0; i < boxes.length; i++) {
                        if (!boxes[i].value) continue;
                        boxes[i].value = shouldCheck
                            ? enhancePgnString(_stripClkComments(boxes[i].value))
                            : _stripClkComments(boxes[i].value);
                    }
                }, 110);
                return out;
            };
            window.openShareModal._jcTimeWrapped = true;
        }

        if (typeof window.openDeepReport === "function" && !window.openDeepReport._jcTimeWrapped) {
            var _origReport = window.openDeepReport;
            window.openDeepReport = function() {
                var out = _origReport.apply(this, arguments);
                setTimeout(injectTimePanelIntoReportModal, 220);
                return out;
            };
            window.openDeepReport._jcTimeWrapped = true;
        }
    });
})();
