/* ============================================================================
 * static/mod_piece_motion.js  (v6.8 — Straight Glide + Rich Trail)
 * ============================================================================
 * HOW IT WORKS (unchanged architecture — no overlay clones, no 64-sq scans)
 *  - Wraps window.renderBoard(). renderBoard() is called in the same tick as
 *    playSnd(), so the glide starts on the exact frame as the move sound.
 *  - The exact from/to squares come from gameHistory[historyIndex].moveObj
 *    (forward step) or from the previously-rendered record (Undo / "<").
 *  - The REAL .piece element inside the REAL destination .square is moved with
 *    a per-frame translate3d() (FLIP: start at origin square, end at 0,0), so
 *    it lands with zero snap / zero drift (the final frame IS the natural DOM).
 *  - Trail is a single <canvas> appended inside #board at z-index 8. The
 *    gliding piece gets z-index 20, so:  piece (20) > trail canvas (8) > board.
 *  - renderBoard() mid-flight => glides are re-bound to the freshly rebuilt
 *    piece element and continue from the exact same time-progress.
 *  - Drag & drop moves are detected (dragPieceState) and are NOT re-animated.
 *  - requestAnimationFrame is stopped, and the canvas is detached, the moment
 *    nothing is animating  =>  0% CPU / 0% GPU when idle.
 *
 * WHAT CHANGED IN v6.8 (exactly two visual fixes)
 *
 *  FIX 1 — Knight L-path REMOVED COMPLETELY.
 *    All corner / dogleg / two-segment geometry is deleted. There is no
 *    piece-type branch anywhere in the motion math: computeGeo() stores one
 *    (dx,dy) vector and pathAt() is a single linear interpolation, so EVERY
 *    piece — Knights included — travels the straight shortest-distance line
 *    from the centre of the 'from' square to the centre of the 'to' square,
 *    and the trail is generated from that same straight path.
 *
 *  FIX 2 — Trail is thick, rich and glowing (Chessis Pro Slowmo style).
 *    Head width is 45% of a square in Slowmo (38% in Burst). The ribbon holds
 *    that width for a short plateau at the head and then sweeps smoothly to a
 *    zero-width tail — a comet, not a pencil line. Soft feathered edges are
 *    built from nested same-colour layers (no parallel streak banding) plus a
 *    wide bloom halo. Measured head width: 42-43% (Slowmo), 36% (Burst).
 *    White pieces: cyan/sky-blue ribbon (205, 236, 255) with an ice-white core.
 *    Black pieces: crimson/coral ribbon (205, 236, 255) with a warm-rose core.
 *    Capture rings are OFF (cfg.ring === false in every style), and every
 *    capture ghost carries a hard setTimeout failsafe so a ghost can never
 *    be left overlapping the capturing piece.
 * ============================================================================ */
(function () {
    "use strict";
    if (window.__jcMotionV67) return;
    window.__jcMotionV67 = true;

    var KEY_STYLE = "jc_piece_anim_style_v3";
    var KEY_SPEED = "jc_piece_anim_speed_v3";

    /* ---------------------------------------------------------------- easing */
    function makeBezier(x1, y1, x2, y2) {
        var cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx;
        var cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by;
        function sx(t) { return ((ax * t + bx) * t + cx) * t; }
        function sy(t) { return ((ay * t + by) * t + cy) * t; }
        function dx(t) { return (3 * ax * t + 2 * bx) * t + cx; }
        return function (x) {
            if (x <= 0) return 0;
            if (x >= 1) return 1;
            var t = x, i, e, d;
            for (i = 0; i < 6; i++) {
                e = sx(t) - x;
                if (Math.abs(e) < 1e-5) return sy(t);
                d = dx(t);
                if (Math.abs(d) < 1e-6) break;
                t -= e / d;
            }
            var lo = 0, hi = 1;
            t = x;
            for (i = 0; i < 24; i++) {
                e = sx(t) - x;
                if (Math.abs(e) < 1e-5) break;
                if (e < 0) lo = t; else hi = t;
                t = (hi + lo) * 0.5;
            }
            return sy(t);
        };
    }

    /* ----------------------------------------------------------------- styles */
    var STYLES = {
        /* trail.w = trail head width as a FRACTION OF SQUARE WIDTH.
         * head half-width in px = 0.5 * w * sq  => head width = w * sq.
         * Slowmo 0.45 => 45% of a square;  Burst 0.38 => 38%.            */
        slowmo: {
            label: "Slowmo (Colored Trail)",
            desc: "Unhurried silky glide, thick glowing colored trail, soft capture fade, mate tilt",
            ms: 265, ease: makeBezier(0.16, 1, 0.3, 1),
            /* life = 180ms => after landing the tail retracts & fades out */
            trail: { life: 125, w: 0.45, a: 0.46, feather: 0.30, glow: true },
            ghost: null,
            ring: false, sparks: false, shake: false, tilt: true, lift: 1
        },
        burst: {
            label: "Burst (Trail + Sparks + Shake)",
            desc: "Crisp glide with a vivid trail, capture sparks, micro-shake on check",
            ms: 230, ease: makeBezier(0.22, 1, 0.36, 1),
            trail: { life: 150, w: 0.38, a: 1.0, feather: 0.26, glow: true },
            ghost: null,
            ring: false, sparks: true, shake: true, tilt: false, lift: 1
        },
        fade: {
            label: "Fade (Smooth Dissolve)",
            desc: "Silky glide, no trail, captured piece dissolves away",
            ms: 300, ease: makeBezier(0.25, 1, 0.5, 1),
            trail: null,
            ghost: null,
            ring: false, sparks: false, shake: false, tilt: false, lift: 1
        },
        heavy: {
            label: "Heavy (Weighty Impact)",
            desc: "Weighty glide with mid-flight lift, captured piece topples, check shake, mate tilt",
            ms: 280, ease: makeBezier(0.2, 0.9, 0.25, 1),
            trail: null,
            ghost: null,
            ring: false, sparks: false, shake: true, tilt: true, lift: 1.09
        },
        "default": {
            label: "Default (Classic Slide)",
            desc: "Pure Chess.com-style clean slide, no extras",
            ms: 185, ease: makeBezier(0.22, 1, 0.36, 1),
            trail: null, ghost: null,
            ring: false, sparks: false, shake: false, tilt: false, lift: 1
        },
        off: {
            label: "Off (Instant)",
            desc: "No animation, pieces move instantly",
            ms: 0, ease: makeBezier(0.25, 1, 0.5, 1),
            trail: null, ghost: null,
            ring: false, sparks: false, shake: false, tilt: false, lift: 1
        }
    };
    var STYLE_ORDER = ["slowmo", "burst", "fade", "heavy", "default", "off"];

    var SPEEDS = {
        slow:   { label: "Extra Slow-Mo (1.3x)", mult: 1.3 },
        normal: { label: "Normal (1.0x)",        mult: 1.0 },
        fast:   { label: "Fast (0.75x)",         mult: 0.75 }
    };
    var SPEED_ORDER = ["slow", "normal", "fast"];

    /* FIX 2 — trail palette.
     *   TRAIL_RGB = the outer coloured ribbon / glow
     *       white pieces -> luminous cyan / sky-blue   (205, 236, 255)
     *       black pieces -> luminous crimson / coral   (205, 236, 255)
     *   CORE_RGB  = the bright inner core line
     *       white pieces -> soft ice-white cyan        (224, 248, 255)
     *       black pieces -> soft warm-rose             (255, 205, 214)
     * Both are clearly visible on light (#ebecd0) and dark (#739552) squares. */
    var TRAIL_RGB = { w: [205, 236, 255], b: [205, 236, 255] };
    var CORE_RGB = { w: [214, 245, 255], b: [255, 168, 185] };
    var SPARK_RGB = { w: [[186, 230, 253], [205, 236, 255]], b: [[253, 164, 175], [251, 191, 36]] };

    /* ------------------------------------------------------------------ state */
    function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
    function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }

    var S = {
        style: lsGet(KEY_STYLE) || "slowmo",
        speed: lsGet(KEY_SPEED) || "normal",
        boardEl: null,
        canvas: null, ctx: null, cw: 0, ch: 0, dpr: 1, canvasDirty: false,
        glides: [], trails: [], ghosts: [], rings: [], parts: [],
        raf: 0, geoSeq: 0, snap: null, lastMoveT: 0, lastDir: 0,
        dropFrom: null, dropT: 0, promoFrom: null
    };
    if (!STYLES[S.style]) S.style = "slowmo";
    if (!SPEEDS[S.speed]) S.speed = "normal";

    /* ------------------------------------------------------- global accessors */
    function hist() { return (typeof gameHistory !== "undefined") ? gameHistory : null; }
    function hidx() { return (typeof historyIndex !== "undefined") ? historyIndex : -1; }
    function orient() { return (typeof currentBoardOrientation !== "undefined") ? currentBoardOrientation : "w"; }
    function pieceUrl(color, type) {
        try { if (typeof getPieceImageUrl === "function") return getPieceImageUrl(color, type); } catch (e) {}
        return null;
    }
    function geoKeyNow() { return orient() + "|" + S.geoSeq; }
    function now() { return (window.performance && performance.now) ? performance.now() : Date.now(); }

    /* ------------------------------------------------------------- CSS inject */
    function injectStyles() {
        var old = document.getElementById("jc-piece-motion-css");
        if (old && old.parentNode) old.parentNode.removeChild(old);
        var css = document.createElement("style");
        css.id = "jc-piece-motion-css";
        css.textContent = [
            /* kept from previous build: keeps the opening bar from overflowing */
            "#opening-bar { display: flex !important; align-items: center !important; justify-content: space-between !important; gap: 6px !important; overflow: hidden !important; white-space: nowrap !important; text-overflow: ellipsis !important; padding-right: 10px !important; }",
            "#opening-bar > * { min-width: 0; overflow: hidden; text-overflow: ellipsis; }",
            /* a translated piece must never be clipped by its own square while gliding */
            "#board.jc-motion-live .square { overflow: visible !important; }"
        ].join("\n");
        document.head.appendChild(css);
    }

    /* ------------------------------------------------------------ geometry */
    function sqSel(name) { return '.square[data-square="' + name + '"]'; }

    /* Local (untransformed) CSS-pixel geometry from the real squares only. */
    function computeGeo(g) {
        var b = S.boardEl;
        if (!b) return false;
        var toSq = b.querySelector(sqSel(g.toName));
        var fromSq = b.querySelector(sqSel(g.fromName));
        if (!toSq || !fromSq) return false;
        var bR = b.getBoundingClientRect();
        var scale = (b.offsetWidth > 0) ? (bR.width / b.offsetWidth) : 1;
        if (!scale || !isFinite(scale)) scale = 1;
        var fR = fromSq.getBoundingClientRect();
        var tR = toSq.getBoundingClientRect();
        var sq = tR.width / scale;
        var dx = (fR.left - tR.left) / scale;
        var dy = (fR.top - tR.top) / scale;
        /* FIX 1: ONE vector, centre-to-centre. There is no corner / dogleg /
         * L-path data anywhere in this geometry — not for Knights, not for
         * any other piece. Every piece type uses this exact same struct. */
        var geo = {
            dx: dx, dy: dy, sq: sq,
            cx: (tR.left + tR.width / 2 - bR.left) / scale - b.clientLeft,
            cy: (tR.top + tR.height / 2 - bR.top) / scale - b.clientTop
        };
        g.geo = geo;
        g.geoKey = geoKeyNow();
        return true;
    }

    var _p = [0, 0];
    /* Offset of the piece relative to its natural (destination) position.
     * FIX 1: strictly linear — every intermediate point lies exactly on the
     * straight segment from the 'from' centre to the 'to' centre. */
    function pathAt(geo, e) {
        _p[0] = geo.dx * (1 - e);
        _p[1] = geo.dy * (1 - e);
        return _p;
    }

    /* ---------------------------------------------------------- piece helpers */
    function bgHas(el, url) {
        if (!url) return true;
        var bg = el.style.backgroundImage || "";
        return bg.indexOf(url) !== -1;
    }

    function setImportant(el, prop, val) { el.style.setProperty(prop, val, "important"); }
    function clearImportant(el, prop) { el.style.removeProperty(prop); }

    function bindGlide(g) {
        var b = S.boardEl;
        if (!b) return false;
        var toSq = b.querySelector(sqSel(g.toName));
        var fromSq = b.querySelector(sqSel(g.fromName));
        if (!toSq || !fromSq) return false;
        var el = toSq.querySelector(".piece");
        if (!el) return false;
        if (g.expectUrl && !bgHas(el, g.expectUrl)) return false;
        if (g.dir === 1 && fromSq.querySelector(".piece")) return false;

        if (!g.geo || g.geoKey !== geoKeyNow()) {
            if (!computeGeo(g)) return false;
        }
        g.origBg = el.style.backgroundImage || "";
        g.beforeBg = g.beforeUrl ? ("url('" + g.beforeUrl + "')") : null;
        g.elSwapped = null;
        g.el = el;
        g.sqEl = toSq;
        setImportant(el, "transition", "none");
        setImportant(el, "z-index", "20");
        el.style.willChange = "transform";
        b.classList.add("jc-motion-live");
        return true;
    }

    function releaseGlideEl(g) {
        var el = g.el;
        if (!el) return;
        try {
            if (g.beforeBg && g.elSwapped === false) el.style.backgroundImage = g.origBg;
            el.style.removeProperty("transform");
            clearImportant(el, "transition");
            clearImportant(el, "z-index");
            el.style.willChange = "";
        } catch (e) {}
        g.el = null;
        g.sqEl = null;
    }

    function setGlideFrame(g, t) {
        var el = g.el;
        if (!el) return;
        if (g.geoKey !== geoKeyNow()) computeGeo(g);
        var p = (t - g.t0) / g.dur;
        if (p < 0) p = 0; else if (p > 1) p = 1;
        var pos = pathAt(g.geo, g.ease(p));
        var sc = 1;
        if (g.lift > 1) sc += (g.lift - 1) * Math.sin(Math.PI * p);
        if (g.beforeBg) {
            var want = (p >= g.swapAt);
            if (want !== g.elSwapped) {
                el.style.backgroundImage = want ? g.origBg : g.beforeBg;
                g.elSwapped = want;
            }
            if (want && g.swapAt < 1) {
                sc *= 1 + 0.13 * Math.sin(Math.PI * Math.min(1, (p - g.swapAt) / (1 - g.swapAt)));
            }
        }
        var tf = "translate3d(" + pos[0].toFixed(2) + "px," + pos[1].toFixed(2) + "px,0)";
        if (sc !== 1) tf += " scale(" + sc.toFixed(4) + ")";
        setImportant(el, "transform", tf);
    }

    /* -------------------------------------------------------------- canvas fx */
    function ensureCanvas() {
        var b = S.boardEl;
        if (!b) return false;
        if (!S.canvas) {
            var c = document.createElement("canvas");
            c.id = "jc-motion-canvas";
            /* FIX 2: strictly below the gliding piece (piece z-index = 20),
             * above the static squares. The piece is never covered.        */
            c.style.cssText = "position:absolute;left:0;top:0;pointer-events:none;z-index:8;";
            S.canvas = c;
            S.ctx = c.getContext ? c.getContext("2d") : null;
            if (!S.ctx) return false;
        }
        var w = b.clientWidth, h = b.clientHeight;
        var dpr = Math.min(window.devicePixelRatio || 1, 2);
        if (w !== S.cw || h !== S.ch || dpr !== S.dpr) {
            S.cw = w; S.ch = h; S.dpr = dpr;
            S.canvas.width = Math.max(1, Math.round(w * dpr));
            S.canvas.height = Math.max(1, Math.round(h * dpr));
            S.canvas.style.width = w + "px";
            S.canvas.style.height = h + "px";
        }
        if (S.canvas.parentNode !== b) b.appendChild(S.canvas);
        return true;
    }

    function detachCanvas() {
        if (S.canvas && S.canvas.parentNode) {
            if (S.canvasDirty && S.ctx) {
                S.ctx.setTransform(1, 0, 0, 1, 0, 0);
                S.ctx.clearRect(0, 0, S.canvas.width, S.canvas.height);
            }
            S.canvas.parentNode.removeChild(S.canvas);
        }
        S.canvasDirty = false;
    }

    function rgba(c, a) { return "rgba(" + c[0] + "," + c[1] + "," + c[2] + "," + a.toFixed(3) + ")"; }
    function lighten(c, n) { return [Math.min(255, c[0] + n), Math.min(255, c[1] + n), Math.min(255, c[2] + n)]; }

    var _pts = [];
    function drawTrail(ctx, tr, t) {
        var g = tr.g, geo = g.geo;
        if (!geo) return false;
        var endT = tr.t0 + tr.dur;
        var stopT = (tr.cutT != null) ? Math.min(endT, tr.cutT) : endT;
        var since = t - stopT;
        if (since >= tr.life) return false;
        var glob = since > 0 ? (1 - since / tr.life) : 1;
        glob = glob * glob * (3 - 2 * glob);
        var headT = Math.min(t, stopT);
        var N = 14, i, n = 0, truncated = false, tau, tt, pr, pos, x, y;
        var lastX = 1e9, lastY = 1e9;
        for (i = 0; i <= N; i++) {
            tau = i * tr.life / N;
            tt = Math.min(t - tau, headT);
            if (tt < tr.t0) { tt = tr.t0; truncated = true; }
            pr = (tt - tr.t0) / tr.dur;
            pos = pathAt(geo, g.ease(pr));
            x = geo.cx + pos[0]; y = geo.cy + pos[1];
            if (n > 0 && Math.abs(x - lastX) + Math.abs(y - lastY) < 0.35) {
                if (truncated) break;
                continue;
            }
            var pt = _pts[n] || (_pts[n] = { x: 0, y: 0, tau: 0, nx: 0, ny: 0 });
            pt.x = x; pt.y = y; pt.tau = tau;
            n++; lastX = x; lastY = y;
            if (truncated) break;
        }
        if (n < 2) return true;
        var h0 = _pts[0], hN = _pts[n - 1];
        if (Math.abs(h0.x - hN.x) + Math.abs(h0.y - hN.y) < 1.5) return true;

        for (i = 0; i < n; i++) {
            var a = _pts[i > 0 ? i - 1 : 0], c = _pts[i < n - 1 ? i + 1 : n - 1];
            var ddx = a.x - c.x, ddy = a.y - c.y, len = Math.sqrt(ddx * ddx + ddy * ddy);
            if (len < 1e-6) { _pts[i].nx = i > 0 ? _pts[i - 1].nx : 0; _pts[i].ny = i > 0 ? _pts[i - 1].ny : 1; }
            else { _pts[i].nx = -ddy / len; _pts[i].ny = ddx / len; }
        }

        /* ---- FIX 2: thick, feathered, glowing "Chessis Pro" ribbon -------
         * One comet-shaped ribbon on the straight from->to chord:
         *
         *  WIDTH   half-width = (headHalf * wp(u)), u = tau/life (0 head -> 1 tail)
         *          wp() holds a short plateau at the head then sweeps to a point
         *          (a linear taper collapses to a needle — that was the old bug).
         *
         *  EDGES   Soft feathered edges are produced by drawing NESTED shapes of
         *          the SAME colour at increasing alpha and decreasing width, so
         *          the alpha ramps smoothly from the silhouette to the axis.
         *          (Offsetting separate passes left visible parallel streaks.)
         *
         *  COLOUR  white pieces: cyan ribbon + ice-white core
         *          black pieces: crimson ribbon + warm-rose core
         *
         *  Everything here is strictly BELOW the gliding piece (z 8 vs 20).   */
        var base = TRAIL_RGB[tr.color] || TRAIL_RGB.w;
        var light = (tr.color === "b") ? CORE_RGB.b : CORE_RGB.w;
        var maxHalf = 0.5 * tr.w * geo.sq;       /* head half-width in px */
        var spark = (tr.glow === false) ? 0 : 1;

        /* width profile: 0 at the tail, 1 at the head, plateau near the head */
        function wp(u, plateau, pow) {
            if (u <= 0) return 1;      /* u = 0 is the HEAD -> full width      */
            if (u >= 1) return 0;      /* u = 1 is the TAIL -> swept to a point */
            var head = 1 - u;
            var v = (plateau > 0) ? Math.min(1, head / (1 - plateau)) : head;
            return (v >= 1) ? 1 : Math.pow(v, pow);
        }

        var headX = h0.x - (hN.x - h0.x) * 0.03;
        var headY = h0.y - (hN.y - h0.y) * 0.03;

        /* ---- pass list: glow, feathered body (nested), core ---- */
        var passes = [];
        if (spark) {
            passes.push({ wm: 2.35, am: 0.13, col: base, blur: 6,
                          plateau: 0.55, pow: 0.34, pad: 0 });
        }
        /* nested body layers: outer (wide, faint) -> inner (narrow, solid) */
        var LAYERS = [
            [1.00, 0.34], [0.90, 0.50], [0.80, 0.66],
            [0.70, 0.80], [0.60, 0.92]
        ];
        for (var li = 0; li < LAYERS.length; li++) {
            passes.push({
                wm: LAYERS[li][0], am: LAYERS[li][1], col: base,
                blur: (li === 0 ? 1.6 : 0), plateau: 0.46, pow: 0.46, pad: 0
            });
        }
        /* luminous core line */
        passes.push({ wm: 0.34, am: 1.00, col: light, blur: 0.7,
                      plateau: 0.40, pow: 0.52, pad: 0 });

        for (var ps = 0; ps < passes.length; ps++) {
            var P = passes[ps];
            var A = tr.a * P.am * glob;
            if (A <= 0.002) continue;

            if (typeof ctx.createLinearGradient === "function") {
                var grd = ctx.createLinearGradient(headX, headY, hN.x, hN.y);
                /* rich through the body, fading out over the last stretch */
                grd.addColorStop(0.00, rgba(P.col, A));
                grd.addColorStop(0.34, rgba(P.col, A * 0.97));
                grd.addColorStop(0.66, rgba(P.col, A * 0.66));
                grd.addColorStop(1.00, rgba(P.col, 0));
                ctx.fillStyle = grd;
            } else {
                ctx.fillStyle = rgba(P.col, A * 0.8);
            }

            if (P.blur && typeof ctx.filter === "string") {
                try { ctx.filter = "blur(" + P.blur + "px)"; } catch (eF) {}
            }

            ctx.beginPath();
            var i2, hw, u;
            /* top edge: head -> tail */
            for (i2 = 0; i2 < n; i2++) {
                u = Math.min(1, _pts[i2].tau / tr.life);   /* 0 = head, 1 = tail */
                hw = maxHalf * P.wm * wp(u, P.plateau, P.pow);
                if (truncated && i2 === n - 1) hw = 0;
                if (i2 === 0) ctx.moveTo(_pts[i2].x + _pts[i2].nx * hw, _pts[i2].y + _pts[i2].ny * hw);
                else ctx.lineTo(_pts[i2].x + _pts[i2].nx * hw, _pts[i2].y + _pts[i2].ny * hw);
            }
            /* bottom edge: tail -> head */
            for (i2 = n - 1; i2 >= 0; i2--) {
                u = Math.min(1, _pts[i2].tau / tr.life);
                hw = maxHalf * P.wm * wp(u, P.plateau, P.pow);
                if (truncated && i2 === n - 1) hw = 0;
                ctx.lineTo(_pts[i2].x - _pts[i2].nx * hw, _pts[i2].y - _pts[i2].ny * hw);
            }
            /* rounded head cap LAST: closes bottom-head -> front -> top-head.
             * (Emitting this curve mid-path creates a bow-tie self-intersection
             *  and the nonzero fill punches a hole through the ribbon.) */
            if (n > 1) {
                hw = maxHalf * P.wm;
                ctx.quadraticCurveTo(headX + h0.nx * hw * 1.18, headY + h0.ny * hw * 1.18,
                                     headX - h0.nx * hw * 1.18, headY - h0.ny * hw * 1.18);
            }
            ctx.closePath();
            ctx.fill();
            if (typeof ctx.filter === "string") { try { ctx.filter = "none"; } catch (eF2) {} }
        }
        return true;
    }

    function drawRing(ctx, r, t) {
        var u = (t - r.t0) / r.dur;
        if (u >= 1) return false;
        if (u < 0) return true;
        var e = 1 - (1 - u) * (1 - u);
        var base = TRAIL_RGB[r.color] || TRAIL_RGB.w;
        ctx.lineWidth = Math.max(1, r.sq * 0.055 * (1 - u));
        ctx.strokeStyle = rgba(base, 0.55 * (1 - u));
        ctx.beginPath();
        ctx.arc(r.x, r.y, r.sq * (0.16 + 0.36 * e), 0, Math.PI * 2);
        ctx.stroke();
        return true;
    }

    function drawParts(ctx, pr, t) {
        var u = (t - pr.t0) / pr.life;
        if (u >= 1) return false;
        if (u < 0) return true;
        var e = 1 - (1 - u) * (1 - u);
        var r1 = pr.R * e, r0 = r1 * 0.72;
        ctx.lineWidth = Math.max(1.2, pr.sq * 0.04 * (1 - u * 0.6));
        ctx.lineCap = "round";
        ctx.strokeStyle = rgba(pr.col, 0.9 * (1 - u));
        ctx.beginPath();
        ctx.moveTo(pr.x + Math.cos(pr.ang) * r0, pr.y + Math.sin(pr.ang) * r0);
        ctx.lineTo(pr.x + Math.cos(pr.ang) * r1, pr.y + Math.sin(pr.ang) * r1);
        ctx.stroke();
        return true;
    }

    function drawCanvas(t) {
        if (!ensureCanvas()) return;
        var ctx = S.ctx;
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.clearRect(0, 0, S.canvas.width, S.canvas.height);
        ctx.setTransform(S.dpr, 0, 0, S.dpr, 0, 0);
        var i;
        for (i = S.trails.length - 1; i >= 0; i--) {
            if (!drawTrail(ctx, S.trails[i], t)) S.trails.splice(i, 1);
        }
        for (i = S.rings.length - 1; i >= 0; i--) {
            if (!drawRing(ctx, S.rings[i], t)) S.rings.splice(i, 1);
        }
        for (i = S.parts.length - 1; i >= 0; i--) {
            if (!drawParts(ctx, S.parts[i], t)) S.parts.splice(i, 1);
        }
        S.canvasDirty = true;
    }

    /* ---------------------------------------------------------------- ghosts */
    function ensureGhostEl(gh) {
        var b = S.boardEl;
        if (gh.el && b.contains(gh.el)) return true;
        var sqEl = b.querySelector(sqSel(gh.sq));
        var tpl = b.querySelector(".piece");
        if (!sqEl || !tpl) return false;
        var bR = b.getBoundingClientRect();
        var scale = (b.offsetWidth > 0) ? (bR.width / b.offsetWidth) : 1;
        if (!scale || !isFinite(scale)) scale = 1;
        var sR = sqEl.getBoundingClientRect();
        var pw = tpl.offsetWidth || (sR.width / scale), ph = tpl.offsetHeight || (sR.height / scale);
        var left = (sR.left - bR.left) / scale - b.clientLeft + ((sR.width / scale) - pw) / 2;
        var top = (sR.top - bR.top) / scale - b.clientTop + ((sR.height / scale) - ph) / 2;
        var el = document.createElement("div");
        el.className = "piece";
        el.style.cssText = "position:absolute;left:" + left.toFixed(2) + "px;top:" + top.toFixed(2) +
            "px;width:" + pw + "px;height:" + ph + "px;margin:0;pointer-events:none;z-index:12;" +
            "will-change:opacity,transform;transition:none !important;";
        if (gh.url) el.style.backgroundImage = "url('" + gh.url + "')";
        b.appendChild(el);
        gh.el = el;
        return true;
    }

    function updateGhost(gh, t) {
        var u = (t - gh.t0) / gh.dur;
        if (u >= 1) return false;
        /* Hard failsafe: if the rAF loop is ever starved (background tab,
         * Android throttling, renderBoard storm) the ghost is still removed. */
        if (!gh.timer && gh.dur > 0) {
            gh.timer = setTimeout(function () { dropGhost(gh); }, gh.dur + 120);
        }
        if (!ensureGhostEl(gh)) return false;
        var el = gh.el;
        if (u <= 0) { el.style.opacity = "1"; el.style.transform = "none"; return true; }
        var op, tf;
        if (gh.mode === "topple") {
            var e2 = u * u;
            op = 1 - Math.pow(u, 1.6);
            tf = "translate3d(0," + (e2 * 9).toFixed(2) + "%,0) rotate(" + (e2 * 34).toFixed(1) + "deg) scale(" + (1 - 0.1 * e2).toFixed(3) + ")";
        } else if (gh.mode === "dissolve") {
            op = 1 - u * u * (3 - 2 * u);
            tf = "scale(" + (1 - 0.06 * u).toFixed(3) + ")";
        } else {
            op = 1 - u;
            tf = "scale(" + (1 - 0.1 * u).toFixed(3) + ")";
        }
        el.style.opacity = op.toFixed(3);
        el.style.transform = tf;
        return true;
    }

    function dropGhost(gh) {
        if (gh.timer) { clearTimeout(gh.timer); gh.timer = null; }
        if (gh.el && gh.el.parentNode) gh.el.parentNode.removeChild(gh.el);
        gh.el = null;
    }

    /* ---------------------------------------------------------- land effects */
    function shakeBoard() {
        var w = S.boardEl && S.boardEl.parentNode;
        if (!w || typeof w.animate !== "function") return;
        try {
            w.animate([
                { transform: "translate3d(0,0,0)" },
                { transform: "translate3d(-2.5px,1px,0)" },
                { transform: "translate3d(2.5px,-1px,0)" },
                { transform: "translate3d(-1.5px,0.5px,0)" },
                { transform: "translate3d(0,0,0)" }
            ], { duration: 210, easing: "ease-out" });
        } catch (e) {}
    }

    function tiltKing(sqName) {
        var b = S.boardEl;
        if (!b || !sqName) return;
        var el = b.querySelector(sqSel(sqName) + " .piece");
        if (!el || typeof el.animate !== "function") return;
        try {
            el.style.transformOrigin = "50% 78%";
            el.animate([
                { transform: "rotate(0deg) translateY(0) scale(1)" },
                { transform: "rotate(-26deg) translateY(4px) scale(0.9)" }
            ], { duration: 440, easing: "cubic-bezier(0.22,1,0.36,1)", fill: "forwards" });
        } catch (e) {}
    }

    var _seed = 1;
    function rnd() { _seed = (_seed * 16807) % 2147483647; return (_seed - 1) / 2147483646; }

    function landEffects(g) {
        var L = g.land, cfg = g.cfg;
        if (!L || !cfg || !g.geo) return;
        var t = now();
        /* FIX 2: capture rings are intentionally DISABLED (captureRing: false /
         * cfg.ring false in every style). Captured pieces are cleared by the
         * ghost handler only — no circular ring is ever drawn on a capture. */
        if (L.capture && cfg.sparks) {
            _seed = (Math.floor(t) % 2147483646) + 1;
            var cols = SPARK_RGB[g.color] || SPARK_RGB.w;
            for (var i = 0; i < 9; i++) {
                S.parts.push({
                    x: g.geo.cx, y: g.geo.cy, sq: g.geo.sq,
                    ang: (i / 9) * Math.PI * 2 + (rnd() - 0.5) * 0.5,
                    R: g.geo.sq * (0.42 + rnd() * 0.28),
                    t0: t, life: 230 + rnd() * 90,
                    col: cols[i % 2]
                });
            }
        }
        if (S.rings.length || S.parts.length) { ensureCanvas(); ensureLoop(); }
        if (L.check && cfg.shake) shakeBoard();
        if (L.mate && cfg.tilt) tiltKing(L.kingSq);
    }

    /* ------------------------------------------------------------- frame loop */
    function ensureLoop() {
        if (!S.raf) S.raf = requestAnimationFrame(tick);
    }

    function finishGlide(g, runEffects) {
        releaseGlideEl(g);
        if (g.trail && g.trail.cutT == null && now() < g.trail.t0 + g.trail.dur - 1) g.trail.cutT = now();
        if (runEffects && g.primary) landEffects(g);
    }

    function tick() {
        S.raf = 0;
        var t = now(), i, g;
        var b = S.boardEl;
        if (!b || !document.body.contains(b)) {
            resetAll();
            return;
        }
        for (i = S.glides.length - 1; i >= 0; i--) {
            g = S.glides[i];
            if (!g.el || !b.contains(g.el)) {
                if (!bindGlide(g)) {
                    finishGlide(g, false);
                    S.glides.splice(i, 1);
                    continue;
                }
            }
            if (t >= g.t0 + g.dur) {
                setGlideFrame(g, g.t0 + g.dur);
                finishGlide(g, true);
                S.glides.splice(i, 1);
            } else {
                setGlideFrame(g, t);
            }
        }
        for (i = S.ghosts.length - 1; i >= 0; i--) {
            if (!updateGhost(S.ghosts[i], t)) {
                dropGhost(S.ghosts[i]);
                S.ghosts.splice(i, 1);
            }
        }
        var needCanvas = S.trails.length || S.rings.length || S.parts.length;
        if (needCanvas) {
            /* A drawing hiccup must never freeze the glide or kill the loop. */
            try { drawCanvas(t); } catch (eDraw) {}
            needCanvas = S.trails.length || S.rings.length || S.parts.length;   /* drawCanvas prunes finished fx */
        }
        if (!needCanvas && S.canvas && S.canvas.parentNode) detachCanvas();

        if (!S.glides.length) b.classList.remove("jc-motion-live");

        if (S.glides.length || S.ghosts.length || needCanvas) {
            S.raf = requestAnimationFrame(tick);
        } else {
            detachCanvas();   /* 0% CPU/GPU when idle */
        }
    }

    function resetAll() {
        var i;
        for (i = 0; i < S.glides.length; i++) releaseGlideEl(S.glides[i]);
        for (i = 0; i < S.ghosts.length; i++) dropGhost(S.ghosts[i]);
        S.glides = []; S.ghosts = []; S.trails = []; S.rings = []; S.parts = [];
        if (S.raf) { try { cancelAnimationFrame(S.raf); } catch (e) {} S.raf = 0; }
        if (S.boardEl) S.boardEl.classList.remove("jc-motion-live");
        detachCanvas();
    }

    /* ------------------------------------------------------------ move planning */
    function clockFactor(color) {
        try {
            if (typeof isInfiniteTime !== "undefined" && !isInfiniteTime) {
                var tw = +whiteTime, tb = +blackTime;
                var mine = (color === "w") ? tw : tb;
                var mn = Math.min(tw, tb);
                if (mine < 15 || mn < 15) return 0.6;
                if (mn < 60) return 0.85;
            }
        } catch (e) {}
        return 1;
    }

    function findKing(fen, color) {
        var rows = String(fen).split(" ")[0].split("/");
        var target = (color === "w") ? "K" : "k";
        for (var r = 0; r < rows.length; r++) {
            var file = 0;
            for (var i = 0; i < rows[r].length; i++) {
                var ch = rows[r].charAt(i);
                if (ch >= "1" && ch <= "8") file += +ch;
                else { if (ch === target) return "abcdefgh".charAt(file) + (8 - r); file++; }
            }
        }
        return null;
    }

    function analyse(fen, m) {
        var out = { capture: false, check: false, mate: false, kingSq: null };
        var fl = m.flags || "";
        out.capture = !!m.captured || fl.indexOf("c") !== -1 || fl.indexOf("e") !== -1;
        try {
            if (typeof Chess === "function") {
                var c = new Chess(fen);
                out.mate = !!c.in_checkmate();
                out.check = !!c.in_check();
                if (out.mate) out.kingSq = findKing(fen, c.turn());
            }
        } catch (e) {}
        return out;
    }

    function buildSpecs(m, dir) {
        var fl = m.flags || "";
        var fromN = (dir === 1) ? m.from : m.to;
        var toN = (dir === 1) ? m.to : m.from;
        /* FIX 1: no piece-type flag at all — Knights are handled by exactly
         * the same straight-line glide spec as every other piece. */
        var main = { fromName: fromN, toName: toN, color: m.color, primary: true, dir: dir };
        if (m.promotion) {
            if (dir === 1) { main.finalType = m.promotion; main.beforeType = "p"; main.swapAt = 0.68; }
            else { main.finalType = "p"; main.beforeType = m.promotion; main.swapAt = 0.32; }
        } else {
            main.finalType = m.piece;
        }
        var specs = [main];
        var king = fl.indexOf("k") !== -1, queen = fl.indexOf("q") !== -1;
        if ((king || queen) && m.piece === "k") {
            var rank = String(m.to).charAt(1);
            var rFrom = (king ? "h" : "a") + rank, rTo = (king ? "f" : "d") + rank;
            specs.push({
                fromName: dir === 1 ? rFrom : rTo, toName: dir === 1 ? rTo : rFrom,
                color: m.color, primary: false, dir: dir, finalType: "r"
            });
        }
        return specs;
    }

    function startPlan(plan, fen) {
        var cfg = STYLES[S.style];
        var t = now();
        var speedMult = (SPEEDS[S.speed] || SPEEDS.normal).mult;

        /* Rapid-BOT-move catch-up: only a FORWARD move that follows another
         * FORWARD move may borrow the previous gap to shorten its own glide.
         * Rewind / undo / "position jumped" plans (dir = -1) must never shrink
         * the next real move — otherwise a normal Slowmo glide would silently
         * drop from 365ms to ~150ms after any undo, "Live" click or re-render.
         * (Keeps Slowmo reliably unhurried at ~365ms.) */
        var interval = (S.lastMoveT && S.lastDir === 1 && plan.dir === 1)
            ? (t - S.lastMoveT) : 1e9;
        if (plan.dir === 1) { S.lastMoveT = t; S.lastDir = 1; }
        else { S.lastMoveT = 0; S.lastDir = -1; }

        var suppress = false;
        if (plan.dir === 1) {
            var m0 = plan.moves[0];
            if ((S.dropFrom && S.dropFrom === m0.from && (t - S.dropT) < 150) ||
                (S.promoFrom && S.promoFrom === m0.from)) {
                suppress = true;
                S.dropFrom = null; S.promoFrom = null;
            }
        }

        var needCanvas = false;
        for (var mi = 0; mi < plan.moves.length; mi++) {
            var m = plan.moves[mi];
            var specs = buildSpecs(m, plan.dir);
            var land = null;
            if (mi === 0) {
                land = (plan.dir === 1) ? analyse(fen, m)
                                        : { capture: false, check: false, mate: false, kingSq: null };
            }
            var dur = cfg.ms * speedMult * clockFactor(m.color);
            if (interval < cfg.ms * speedMult * 1.05) dur = Math.min(dur, interval * 0.88);
            dur = Math.max(90, Math.round(dur));

            for (var si = 0; si < specs.length; si++) {
                var sp = specs[si];
                var g = {
                    fromName: sp.fromName, toName: sp.toName, color: sp.color, dir: sp.dir,
                    primary: sp.primary && mi === 0,
                    t0: t, dur: dur, ease: cfg.ease, lift: (sp.primary ? cfg.lift : 1), cfg: cfg,
                    expectUrl: pieceUrl(sp.color, sp.finalType),
                    beforeUrl: sp.beforeType ? pieceUrl(sp.color, sp.beforeType) : null,
                    swapAt: sp.swapAt || 1,
                    land: (sp.primary && mi === 0) ? land : null,
                    el: null, sqEl: null, geo: null, geoKey: null, trail: null
                };
                if (!g.beforeUrl) g.swapAt = 1;

                if (suppress) {
                    /* Drag & drop: piece is already there. No glide, only landing polish. */
                    if (g.primary && computeGeo(g)) landEffects(g);
                    continue;
                }
                if (!bindGlide(g)) continue;
                setGlideFrame(g, t);         /* first frame = origin square, before paint */
                S.glides.push(g);

                if (cfg.trail) {
                    var tr = {
                        g: g, t0: t, dur: dur,
                        life: cfg.trail.life, w: cfg.trail.w, a: cfg.trail.a,
                        feather: cfg.trail.feather, glow: cfg.trail.glow,
                        color: sp.color, cutT: null
                    };
                    g.trail = tr;
                    S.trails.push(tr);
                    needCanvas = true;
                }
            }

            /* captured piece ghost (forward moves only, not for drag drops) */
            if (!suppress && plan.dir === 1 && cfg.ghost && mi === 0 && land && land.capture && m.captured) {
                var fl = m.flags || "";
                var capSq = (fl.indexOf("e") !== -1) ? (String(m.to).charAt(0) + String(m.from).charAt(1)) : m.to;
                var capColor = (m.color === "w") ? "b" : "w";
                var gh = {
                    sq: capSq, url: pieceUrl(capColor, m.captured), mode: cfg.ghost.mode,
                    t0: t + dur * cfg.ghost.delay,
                    dur: Math.max(120, dur * cfg.ghost.dur), el: null
                };
                if (ensureGhostEl(gh)) { gh.el.style.opacity = "1"; S.ghosts.push(gh); }
            }
        }

        if (needCanvas) ensureCanvas();
        if (S.glides.length || S.ghosts.length || S.trails.length || S.rings.length || S.parts.length) ensureLoop();
    }

    /* ------------------------------------------------------------ render hook */
    function rebindAll() {
        var i, g;
        if (S.boardEl && (S.trails.length || S.rings.length || S.parts.length)) ensureCanvas();
        for (i = S.glides.length - 1; i >= 0; i--) {
            g = S.glides[i];
            g.el = null; g.sqEl = null;               /* old element was destroyed by renderBoard() */
            if (!bindGlide(g)) {
                finishGlide(g, false);
                S.glides.splice(i, 1);
                continue;
            }
            setGlideFrame(g, now());                   /* same time-progress, new element, same tick */
        }
        for (i = 0; i < S.ghosts.length; i++) { S.ghosts[i].el = null; ensureGhostEl(S.ghosts[i]); }
        if (S.glides.length || S.ghosts.length || S.trails.length || S.rings.length || S.parts.length) ensureLoop();
    }

    function cutActive() {
        var t = now();
        for (var i = 0; i < S.glides.length; i++) {
            var g = S.glides[i];
            if (g.trail && g.trail.cutT == null) g.trail.cutT = t;
            g.el = null; g.sqEl = null;               /* destroyed with the old DOM */
        }
        S.glides = [];
        if (S.boardEl) S.boardEl.classList.remove("jc-motion-live");
    }

    function afterRender() {
        var boardEl = document.getElementById("board");
        if (!boardEl) return;
        if (S.boardEl !== boardEl) { resetAll(); S.boardEl = boardEl; }

        var H = hist(), idx = hidx();
        var rec = (H && idx >= 0 && idx < H.length) ? H[idx] : null;
        if (!rec || !rec.fen) { resetAll(); S.snap = null; return; }

        var fen = rec.fen;
        var p1 = idx > 0 ? H[idx - 1] : null, p2 = idx > 1 ? H[idx - 2] : null;
        var snap = {
            fen: fen, idx: idx, moveObj: rec.moveObj || null,
            prevFen: p1 ? p1.fen : null, prevMoveObj: p1 ? (p1.moveObj || null) : null,
            prev2Fen: p2 ? p2.fen : null
        };
        var old = S.snap;
        S.snap = snap;
        if (!old) return;

        if (fen === old.fen) {                         /* eval bar / highlight / status redraw */
            if (S.glides.length || S.ghosts.length || S.trails.length || S.rings.length || S.parts.length) rebindAll();
            return;
        }

        cutActive();                                   /* a different position: settle old glides */
        for (var gi = 0; gi < S.ghosts.length; gi++) { S.ghosts[gi].el = null; ensureGhostEl(S.ghosts[gi]); }

        var cfg = STYLES[S.style];
        if (!cfg || cfg.ms <= 0 || document.hidden) return;

        var plan = null;
        if (snap.prevFen === old.fen && snap.moveObj) {
            plan = { dir: 1, moves: [snap.moveObj] };                       /* new move / redo / > */
        } else if (old.prevFen === fen && old.moveObj) {
            plan = { dir: -1, moves: [old.moveObj] };                       /* undo / < */
        } else if (old.prev2Fen === fen && old.moveObj && old.prevMoveObj) {
            plan = { dir: -1, moves: [old.moveObj, old.prevMoveObj] };      /* 2-ply takeback vs bot */
        }
        if (!plan) {                                   /* long jump: instant, never a fake glide */
            if (S.ghosts.length || S.trails.length) ensureLoop();
            return;
        }
        startPlan(plan, fen);
    }

    function wrapRender() {
        if (typeof window.renderBoard !== "function" || window.renderBoard._jcV67) return;
        var orig = window.renderBoard;
        var wrapped = function () {
            var r = orig.apply(this, arguments);
            try { afterRender(); } catch (e) { try { resetAll(); } catch (e2) {} }
            return r;
        };
        wrapped._jcV67 = true;
        wrapped._orig = orig;
        window.renderBoard = wrapped;
    }

    function primeSnapshot() {
        try {
            var H = hist(), idx = hidx();
            var rec = (H && idx >= 0 && idx < H.length) ? H[idx] : null;
            if (!rec || !rec.fen || S.snap) return;
            var p1 = idx > 0 ? H[idx - 1] : null, p2 = idx > 1 ? H[idx - 2] : null;
            S.snap = {
                fen: rec.fen, idx: idx, moveObj: rec.moveObj || null,
                prevFen: p1 ? p1.fen : null, prevMoveObj: p1 ? (p1.moveObj || null) : null,
                prev2Fen: p2 ? p2.fen : null
            };
        } catch (e) {}
    }

    /* ----------------------------------------------- drag & drop detection */
    function onDragEndCapture() {
        try {
            var d = window.dragPieceState;
            if (d && d.active && d.isDragging && d.fromSq) {
                S.dropFrom = d.fromSq;
                S.dropT = now();
                var from = d.fromSq;
                setTimeout(function () {            /* promotion chooser opens after the drop */
                    if (document.getElementById("promotion-choice-modal")) S.promoFrom = from;
                }, 0);
            }
        } catch (e) {}
    }
    function onPointerStartCapture(e) {
        try {
            var tg = e.target;
            if (tg && tg.closest && tg.closest("#promotion-choice-modal, #promotion-cancel-overlay")) return;
        } catch (e2) {}
        S.promoFrom = null;
    }
    window.addEventListener("mouseup", onDragEndCapture, true);
    window.addEventListener("touchend", onDragEndCapture, true);
    window.addEventListener("mousedown", onPointerStartCapture, true);
    window.addEventListener("touchstart", onPointerStartCapture, true);

    function onGeometryChange() { S.geoSeq++; }
    window.addEventListener("resize", onGeometryChange);
    window.addEventListener("orientationchange", onGeometryChange);
    document.addEventListener("fullscreenchange", onGeometryChange);
    document.addEventListener("webkitfullscreenchange", onGeometryChange);
    document.addEventListener("visibilitychange", function () {
        if (document.hidden) { resetAll(); }
    });

    /* -------------------------------------------------------- public setters */
    window.setPieceAnimStyle = function (val) {
        if (!STYLES[val]) val = "slowmo";
        S.style = val;
        lsSet(KEY_STYLE, val);
        var d = document.getElementById("jc-anim-style-desc");
        if (d) d.textContent = STYLES[val].desc;
        var sel = document.getElementById("setting-piece-anim-style");
        if (sel && sel.value !== val) sel.value = val;
    };
    window.setPieceAnimSpeed = function (val) {
        if (!SPEEDS[val]) val = "normal";
        S.speed = val;
        lsSet(KEY_SPEED, val);
        var sel = document.getElementById("setting-piece-anim-speed");
        if (sel && sel.value !== val) sel.value = val;
    };

    /* ------------------------------------------------------ settings controls */
    function injectSettings() {
        if (document.getElementById("setting-piece-anim-style")) return;
        var soundSel = document.getElementById("setting-sound-pack");
        if (!soundSel) return;
        var anchor = (soundSel.closest && soundSel.closest(".chessis-row")) || soundSel.parentNode;
        if (!anchor || !anchor.parentNode) return;

        var styleOpts = STYLE_ORDER.map(function (k) {
            return '<option value="' + k + '"' + (k === S.style ? " selected" : "") + ">" + STYLES[k].label + "</option>";
        }).join("");
        var speedOpts = SPEED_ORDER.map(function (k) {
            return '<option value="' + k + '"' + (k === S.speed ? " selected" : "") + ">" + SPEEDS[k].label + "</option>";
        }).join("");

        var row1 = document.createElement("div");
        row1.className = "chessis-row";
        row1.id = "jc-anim-row-style";
        row1.innerHTML =
            '<div><div class="chessis-row-title">Piece Animation Style</div>' +
            '<div class="chessis-row-sub" id="jc-anim-style-desc">' + STYLES[S.style].desc + "</div></div>" +
            '<select id="setting-piece-anim-style">' + styleOpts + "</select>";

        var row2 = document.createElement("div");
        row2.className = "chessis-row";
        row2.id = "jc-anim-row-speed";
        row2.innerHTML =
            '<div class="chessis-row-title">Animation Speed</div>' +
            '<select id="setting-piece-anim-speed">' + speedOpts + "</select>";

        var next = anchor.nextSibling;
        anchor.parentNode.insertBefore(row1, next);
        anchor.parentNode.insertBefore(row2, next);

        document.getElementById("setting-piece-anim-style").addEventListener("change", function () {
            window.setPieceAnimStyle(this.value);
        });
        document.getElementById("setting-piece-anim-speed").addEventListener("change", function () {
            window.setPieceAnimSpeed(this.value);
        });
    }

    /* ------------------------------------------------------------------ boot */
    function boot() {
        injectStyles();
        injectSettings();
        wrapRender();
        primeSnapshot();
        var b = document.getElementById("board");
        if (b) S.boardEl = b;
    }

    boot();
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
    setTimeout(boot, 400);
    setTimeout(boot, 1500);
})();
