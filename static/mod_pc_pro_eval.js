/* ============================================================================
   static/mod_pc_pro_eval.js
   1. Chessis-Style Progressive Auto-Depth Eval Bar (12 -> 15 -> 18 -> 22, RAM-aware)
   2. PC Streamer Right-Click Arrows & Highlights + Left-Click Clear All
   3. PC Keyboard Shortcuts + Sidebar "Keyboard Shortcuts" Modal
   ============================================================================ */
(function () {
    "use strict";

    // =========================================================================
    // 1. PROGRESSIVE AUTO-DEPTH EVAL BAR (Depth 12 -> 15 -> 18 -> 22)
    // =========================================================================
    var _progXhr = null;
    var _progTimer = null;
    var _progSeq = 0;

    function getDeviceDepthLadder() {
        var mem = Number(navigator.deviceMemory || 0);
        var cores = Number(navigator.hardwareConcurrency || 2);
        // Low-RAM 1GB 32-bit PC -> safe ladder up to 16; modern phone/PC -> up to 22
        if ((mem > 0 && mem <= 2) || cores <= 2) {
            return [
                { depth: 6,  time: 0.02 },
                { depth: 12, time: 0.22 },
                { depth: 16, time: 0.70 }
            ];
        }
        return [
            { depth: 6,  time: 0.02 },
            { depth: 12, time: 0.18 },
            { depth: 16, time: 0.50 },
            { depth: 20, time: 1.10 }
        ];
    }


    function formatSideEvalWithDepth(rawTxt, depthVal) {
        var clean = String(rawTxt || "0.0").trim().replace(/^[+-]/, "");
        if (!clean) clean = "0.0";
        var prefix = (clean === "0.0" || clean === "0.00" || clean.charAt(0).toUpperCase() === "M") ? "" : "+";
        var dStr = (depthVal && Number(depthVal) > 0) ? (" (depth: " + depthVal + ")") : "";
        return prefix + clean + dStr;
    }

    function paintEvalBarWithDepth(idx) {
        if (typeof gameHistory === "undefined" || !gameHistory[idx]) return;
        var rec = gameHistory[idx];
        var whitePct = (rec.evalScore !== undefined) ? Number(rec.evalScore) : 50.0;
        var label = formatSideEvalWithDepth(rec.evalText || "0.0", rec.evalDepth || 0);
        var orient = (typeof currentBoardOrientation !== "undefined") ? currentBoardOrientation : "w";
        var botEl = document.getElementById("eval-text-bottom");
        var topEl = document.getElementById("eval-text-top");
        if (orient === "w") {
            if (botEl) botEl.textContent = (whitePct >= 50) ? label : "";
            if (topEl) topEl.textContent = (whitePct < 50) ? label : "";
        } else {
            if (topEl) topEl.textContent = (whitePct >= 50) ? label : "";
            if (botEl) botEl.textContent = (whitePct < 50) ? label : "";
        }
    }

    function cancelProgressiveEval() {
        _progSeq++;
        if (_progTimer) { clearTimeout(_progTimer); _progTimer = null; }
        if (_progXhr && _progXhr.abort) {
            try { _progXhr.abort(); } catch (e) {}
        }
        _progXhr = null;
    }

    function runProgressiveEvalForCurrentPos() {
        if (typeof game === "undefined" || typeof gameHistory === "undefined") return;
        if (document.body && document.body.classList.contains("jc-tactics-active")) return;

        cancelProgressiveEval();
        var mySeq = _progSeq;
        var idx = (typeof historyIndex === "number") ? historyIndex : (gameHistory.length - 1);
        var rec = gameHistory[idx];
        var fen = (rec && rec.fen) ? rec.fen : game.fen();
        var ladder = getDeviceDepthLadder();

        function step(stageIdx) {
            if (mySeq !== _progSeq || stageIdx >= ladder.length) return;
            var cfg = ladder[stageIdx];
            _progXhr = $.ajax({
                url: "/eval",
                method: "POST",
                data: { fen: fen, depth: cfg.depth, time: cfg.time, mpv2: (stageIdx === 0 ? 1 : 0), _t: Date.now() },
                timeout: 8000,
                success: function (data) {
                    if (mySeq !== _progSeq || !data) return;
                    if (gameHistory[idx]) {
                        gameHistory[idx].evalScore = data.score;
                        gameHistory[idx].evalText = data.text;
                        if (data.cp !== undefined) gameHistory[idx].cp = data.cp;
                        if (data.best_san) {
                            gameHistory[idx].nextBestSan = data.best_san;
                            gameHistory[idx].nextBestUci = data.best_uci || "";
                        }
                    }
                    var dVal = data.depth || cfg.depth;
                    if (gameHistory[idx]) gameHistory[idx].evalDepth = dVal;
                    if (historyIndex === idx) {
                        if (typeof updateEvalBar === "function") updateEvalBar(idx);
                        paintEvalBarWithDepth(idx);
                    }
                    var eb = document.getElementById("eval-wrapper");
                    if (eb) eb.title = "Eval: " + (data.text || "0.0") + " (depth: " + dVal + ")";

                    // Deepen to next stage smoothly
                    _progTimer = setTimeout(function () { step(stageIdx + 1); }, 90);
                }
            });
        }

        step(0);
    }

    // Hook into renderBoard / navigation so progressive eval auto-runs on every move
    var _lastFenProg = "";
    function checkAndTriggerProgEval() {
        if (typeof gameHistory === "undefined" || typeof historyIndex !== "number") return;
        var rec = gameHistory[historyIndex];
        var fen = rec ? rec.fen : "";
        if (fen && fen !== _lastFenProg) {
            _lastFenProg = fen;
            runProgressiveEvalForCurrentPos();
        }
    }

    window.addEventListener("load", function () {
        if (typeof window.updateEvalBar === "function" && !window.updateEvalBar._jcDepthWrapped) {
            var origUEB = window.updateEvalBar;
            window.updateEvalBar = function (idx) {
                var out = origUEB.apply(this, arguments);
                paintEvalBarWithDepth(idx);
                return out;
            };
            window.updateEvalBar._jcDepthWrapped = true;
        }
        if (typeof window.renderBoard === "function" && !window.renderBoard._jcProgEvalWrapped) {
            var origRB = window.renderBoard;
            window.renderBoard = function () {
                var r = origRB.apply(this, arguments);
                checkAndTriggerProgEval();
                return r;
            };
            window.renderBoard._jcProgEvalWrapped = true;
        }
    });

    // =========================================================================
    // 2. PC STREAMER RIGHT-CLICK ARROWS & HIGHLIGHTS + LEFT-CLICK CLEAR
    // =========================================================================
    var pcArrows = [];      // [{from, to, color}]
    var pcHighlights = {};  // { "e4": "rgba(...)" }
    var rcStartSq = null;

    function getPcArrowColor(e) {
        if (e && e.shiftKey) return "rgba(235, 97, 80, 0.88)";   // Shift+Right = Red
        if (e && e.ctrlKey)  return "rgba(92, 157, 237, 0.88)";  // Ctrl+Right  = Blue
        if (e && e.altKey)   return "rgba(129, 182, 76, 0.88)";  // Alt+Right   = Green
        return "rgba(255, 170, 0, 0.88)";                        // Default     = Chess.com Orange
    }

    function ensurePcSvgLayer() {
        var boardEl = document.getElementById("board");
        if (!boardEl) return null;
        var svg = document.getElementById("jc-pc-arrow-layer");
        if (!svg) {
            svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
            svg.setAttribute("id", "jc-pc-arrow-layer");
            svg.setAttribute("viewBox", "0 0 320 320");
            svg.style.cssText = "position:absolute;top:0;left:0;width:100%;height:100%;pointer-events:none;z-index:45;";
            boardEl.style.position = "relative";
            boardEl.appendChild(svg);
        }
        return svg;
    }

    function sqCenter(sq) {
        var orient = (typeof currentBoardOrientation !== "undefined") ? currentBoardOrientation : "w";
        var file = sq.charCodeAt(0) - 97;
        var rank = parseInt(sq[1], 10) - 1;
        var col = (orient === "w") ? file : (7 - file);
        var row = (orient === "w") ? (7 - rank) : rank;
        return { x: col * 40 + 20, y: row * 40 + 20, col: col, row: row };
    }

    function renderPcAnnotations() {
        var svg = ensurePcSvgLayer();
        if (!svg) return;
        var html = "";
        // Highlights
        Object.keys(pcHighlights).forEach(function (sq) {
            var p = sqCenter(sq);
            html += '<rect x="' + (p.col * 40) + '" y="' + (p.row * 40) + '" width="40" height="40" fill="' + pcHighlights[sq] + '" opacity="0.55" />';
        });
        // Arrows
        pcArrows.forEach(function (a, i) {
            var p1 = sqCenter(a.from), p2 = sqCenter(a.to);
            var dx = p2.x - p1.x, dy = p2.y - p1.y;
            var ang = Math.atan2(dy, dx), len = Math.hypot(dx, dy);
            var ex = p1.x + Math.max(8, len - 11) * Math.cos(ang);
            var ey = p1.y + Math.max(8, len - 11) * Math.sin(ang);
            var mid = "jc-pc-ah-" + i;
            html += '<defs><marker id="' + mid + '" markerWidth="4.5" markerHeight="4.5" refX="2.8" refY="2.25" orient="auto">' +
                    '<polygon points="0 0, 4.5 2.25, 0 4.5" fill="' + a.color + '" /></marker></defs>' +
                    '<line x1="' + p1.x + '" y1="' + p1.y + '" x2="' + ex + '" y2="' + ey + '" ' +
                    'stroke="' + a.color + '" stroke-width="7.2" stroke-linecap="round" marker-end="url(#' + mid + ')" />';
        });
        svg.innerHTML = html;
    }

    window.clearAllPcAnnotations = function () {
        pcArrows = [];
        pcHighlights = {};
        var svg = document.getElementById("jc-pc-arrow-layer");
        if (svg) svg.innerHTML = "";
        if (typeof clearArrows === "function") clearArrows();
    };

    function bindPcRightClickArrows() {
        var boardEl = document.getElementById("board");
        if (!boardEl || boardEl.dataset.pcArrowsBound === "1") return;
        boardEl.dataset.pcArrowsBound = "1";

        boardEl.addEventListener("contextmenu", function (e) { e.preventDefault(); });

        boardEl.addEventListener("mousedown", function (e) {
            if (e.button === 0) {
                // Left-click anywhere on board immediately clears all drawn arrows & highlights!
                if (pcArrows.length > 0 || Object.keys(pcHighlights).length > 0) {
                    window.clearAllPcAnnotations();
                }
                return;
            }
            if (e.button === 2 && typeof getSquareAtPoint === "function") {
                e.preventDefault();
                rcStartSq = getSquareAtPoint(e.clientX, e.clientY);
            }
        });

        window.addEventListener("mouseup", function (e) {
            if (e.button !== 2 || !rcStartSq) return;
            var endSq = (typeof getSquareAtPoint === "function") ? getSquareAtPoint(e.clientX, e.clientY) : null;
            var col = getPcArrowColor(e);
            if (endSq) {
                if (endSq === rcStartSq) {
                    if (pcHighlights[endSq]) delete pcHighlights[endSq];
                    else pcHighlights[endSq] = col;
                } else {
                    var existsIdx = pcArrows.findIndex(function (a) { return a.from === rcStartSq && a.to === endSq; });
                    if (existsIdx >= 0) pcArrows.splice(existsIdx, 1);
                    else pcArrows.push({ from: rcStartSq, to: endSq, color: col });
                }
                renderPcAnnotations();
            }
            rcStartSq = null;
        });
    }

    // =========================================================================
    // 3. PC KEYBOARD SHORTCUTS + SIDEBAR "SHORTCUTS" MODAL
    // =========================================================================
    function buildShortcutsModal() {
        if (document.getElementById("jc-shortcuts-modal")) return;
        var div = document.createElement("div");
        div.id = "jc-shortcuts-modal";
        div.className = "modal-overlay";
        div.style.cssText = "display:none;position:fixed;inset:0;background:rgba(0,0,0,0.78);z-index:99999;align-items:center;justify-content:center;padding:14px;";
        div.innerHTML = [
            '<div style="background:#1e1d1a;border:1px solid #81b64c;border-radius:12px;max-width:420px;width:100%;padding:16px;color:#eee;box-shadow:0 12px 32px rgba(0,0,0,0.75);">',
            '  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">',
            '    <div style="font-size:16px;font-weight:800;color:#81b64c;">⌨️ PC Keyboard &amp; Mouse Shortcuts</div>',
            '    <button type="button" onclick="closeShortcutsModal()" style="background:#2c2a26;border:1px solid #444;color:#ccc;width:28px;height:28px;border-radius:50%;cursor:pointer;">✕</button>',
            '  </div>',
            '  <div style="font-size:12.5px;line-height:1.75;color:#ddd;">',
            '    <div><b>Right-Click Drag:</b> Draw Orange Arrow (Shift=Red, Ctrl=Blue, Alt=Green)</div>',
            '    <div><b>Right-Click Square:</b> Highlight / Unhighlight Square</div>',
            '    <div><b>Left-Click Board:</b> Clear All Arrows &amp; Highlights</div>',
            '    <hr style="border:0;border-top:1px solid #333;margin:8px 0;">',
            '    <div><b>← / → Arrow Keys:</b> Previous / Next Move</div>',
            '    <div><b>↑ / ↓ Arrow Keys:</b> Jump to Start / Live Move</div>',
            '    <div><b>F :</b> Flip Board Orientation</div>',
            '    <div><b>H :</b> Engine Hint Arrow</div>',
            '    <div><b>Z :</b> Takeback / Undo Move</div>',
            '    <div><b>N :</b> Open New Game Setup</div>',
            '    <div><b>Esc :</b> Clear Arrows &amp; Close Open Popups</div>',
            '    <div><b>? :</b> Open / Close this Shortcuts Guide</div>',
            '  </div>',
            '</div>'
        ].join("");
        div.addEventListener("click", function (e) { if (e.target === div) window.closeShortcutsModal(); });
        document.body.appendChild(div);
    }

    window.openShortcutsModal = function () {
        buildShortcutsModal();
        if (typeof toggleSidebarDrawer === "function") toggleSidebarDrawer(false);
        var m = document.getElementById("jc-shortcuts-modal");
        if (m) m.style.display = "flex";
    };

    window.closeShortcutsModal = function () {
        var m = document.getElementById("jc-shortcuts-modal");
        if (m) m.style.display = "none";
    };

    function injectSidebarShortcutButton() {
        if (document.getElementById("jc-sidebar-shortcuts-btn")) return;
        var drawer = document.getElementById("chess-sidebar-drawer");
        if (!drawer) return;
        var btn = document.createElement("button");
        btn.id = "jc-sidebar-shortcuts-btn";
        btn.type = "button";
        btn.className = "sidebar-nav-item";
        btn.style.cssText = "width:100%;text-align:left;background:#262421;border:1px solid #3c3934;color:#f0f0f0;padding:10px 12px;border-radius:8px;margin-top:6px;font-size:13px;font-weight:700;cursor:pointer;";
        btn.innerHTML = "⌨️ Keyboard Shortcuts";
        btn.onclick = function () { window.openShortcutsModal(); };
        drawer.appendChild(btn);
    }

    document.addEventListener("keydown", function (e) {
        var tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : "";
        if (tag === "input" || tag === "textarea" || tag === "select") return;

        if (e.key === "ArrowLeft")  { e.preventDefault(); if (typeof goBackward === "function") goBackward(); }
        else if (e.key === "ArrowRight") { e.preventDefault(); if (typeof goForward === "function") goForward(); }
        else if (e.key === "ArrowUp")    { e.preventDefault(); if (typeof goToStart === "function") goToStart(); }
        else if (e.key === "ArrowDown")  { e.preventDefault(); if (typeof goLive === "function") goLive(); }
        else if (e.key === "f" || e.key === "F") { if (typeof flipBoardUI === "function") flipBoardUI(); }
        else if (e.key === "h" || e.key === "H") { if (typeof requestHint === "function") requestHint(); }
        else if (e.key === "z" || e.key === "Z") { if (typeof takebackMove === "function") takebackMove(); }
        else if (e.key === "n" || e.key === "N") { if (typeof openSetupModal === "function") openSetupModal(); }
        else if (e.key === "?") {
            var m = document.getElementById("jc-shortcuts-modal");
            if (m && m.style.display === "flex") window.closeShortcutsModal();
            else window.openShortcutsModal();
        }
        else if (e.key === "Escape") {
            window.clearAllPcAnnotations();
            window.closeShortcutsModal();
        }
    });

    window.addEventListener("load", function () {
        bindPcRightClickArrows();
        buildShortcutsModal();
        injectSidebarShortcutButton();
        checkAndTriggerProgEval();
    });

    // Sync Main Game "Show Eval Bar on Board" setting cleanly (#jc-show-main-eval-bar)
    // Main Board = ON by default; Puzzles = OFF by default (managed by mod_native_tactics.js)
    function forceMainEvalBarVisible(show) {
        var targets = [];
        var w = document.getElementById("eval-wrapper");
        if (w) targets.push(w);
        var cList = document.querySelectorAll(".eval-bar-container, .jc-main-eval-bar-target");
        for (var i = 0; i < cList.length; i++) {
            if (targets.indexOf(cList[i]) === -1) targets.push(cList[i]);
        }
        for (var j = 0; j < targets.length; j++) {
            var el = targets[j];
            el.classList.remove("jc-mg-hide");
            if (show) {
                el.style.removeProperty("display");
                el.style.removeProperty("visibility");
                el.style.removeProperty("opacity");
                if (window.getComputedStyle && window.getComputedStyle(el).display === "none") {
                    el.style.setProperty("display", "flex", "important");
                }
            } else {
                el.style.setProperty("display", "none", "important");
            }
        }
    }

    function syncMainEvalBarSetting(fromUser) {
        if (document.body && document.body.classList.contains("jc-tactics-active")) return;
        var sel = document.getElementById("jc-show-main-eval-bar") || document.getElementById("setting-eval-bar") || document.getElementById("setting-show-eval");
        var isOn = true;
        if (fromUser && sel) {
            isOn = (sel.type === "checkbox") ? !!sel.checked : (String(sel.value).toLowerCase() !== "off");
            try { localStorage.setItem("jc_show_main_eval_bar_v1", isOn ? "on" : "off"); } catch (e) {}
        } else {
            try { isOn = localStorage.getItem("jc_show_main_eval_bar_v1") !== "off"; } catch (e) {}
            if (sel && sel.type !== "checkbox") sel.value = isOn ? "on" : "off";
        }
        window.showEvalBar = isOn;
        if (document.body) {
            if (isOn) document.body.classList.remove("jc-hide-main-eval-bar");
            else document.body.classList.add("jc-hide-main-eval-bar");
        }
        forceMainEvalBarVisible(isOn);
        if (isOn) {
            if (typeof updateEvalBar === "function" && typeof historyIndex === "number") updateEvalBar(historyIndex);
            runProgressiveEvalForCurrentPos();
        } else {
            cancelProgressiveEval();
        }
    }
    document.addEventListener("change", function (e) {
        if (e && e.target && (e.target.id === "jc-show-main-eval-bar" || e.target.id === "setting-eval-bar" || e.target.id === "setting-show-eval")) {
            syncMainEvalBarSetting(true);
        }
    }, true);
    document.addEventListener("click", function (e) {
        var btn = e.target && e.target.closest ? e.target.closest("button") : null;
        if (btn && /Save\s*&\s*Apply/i.test((btn.textContent || "").trim())) {
            setTimeout(function () { syncMainEvalBarSetting(true); }, 90);
        }
    }, true);
    window.addEventListener("load", function () {
        setTimeout(function () { syncMainEvalBarSetting(false); }, 450);
    });
})();
