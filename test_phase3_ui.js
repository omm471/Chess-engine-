// Johnny Chess Phase 3 UI behavior tests (Node, no dependencies, DOM/jQuery stubs).
// Usage: node test_phase3_ui.js [project_root]
"use strict";
var vm = require("vm"), fs = require("fs"), path = require("path");
var ROOT = process.argv[2] || process.cwd();
var results = [];
function check(name, cond, info) {
    results.push(!!cond);
    console.log("  [" + (cond ? "PASS" : "FAIL") + "] " + name + (info ? " " + info : ""));
}
function read(rel) { return fs.readFileSync(path.join(ROOT, rel), "utf8"); }

// ------------------------------------------------------------------ DOM stub
function makeEnv() {
    var byId = {};
    function El(tag) {
        this.tagName = tag; this.children = []; this.style = {}; this.className = ""; this.parentNode = null;
        this._text = ""; this._inner = ""; this.attrs = {}; this.dataset = {}; this.value = ""; this.checked = false;
        var self = this;
        this.classList = {
            _s: {}, add: function(c) { this._s[c] = 1; }, remove: function(c) { delete this._s[c]; },
            toggle: function(c, f) { if (f === undefined ? !this._s[c] : f) this._s[c] = 1; else delete this._s[c]; },
            contains: function(c) { return !!this._s[c]; }
        };
    }
    El.prototype = {
        get id() { return this._id || ""; },
        set id(v) { this._id = v; byId[v] = this; },
        get textContent() { return this._text; },
        set textContent(v) { this._text = String(v); },
        get innerHTML() { return this._inner; },
        set innerHTML(v) { this._inner = String(v); if (v === "") { this.children = []; this._text = ""; } },
        get firstChild() { return this.children[0] || null; },
        appendChild: function(c) { c.parentNode = this; this.children.push(c); if (c._id) byId[c._id] = c; return c; },
        insertBefore: function(c, ref) { c.parentNode = this; var i = this.children.indexOf(ref); if (i < 0) this.children.push(c); else this.children.splice(i, 0, c); if (c._id) byId[c._id] = c; return c; },
        removeChild: function(c) { var i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); return c; },
        setAttribute: function(k, v) { this.attrs[k] = v; }, getAttribute: function(k) { return this.attrs[k]; },
        querySelector: function() { return null; }, querySelectorAll: function() { return []; },
        addEventListener: function() {}, focus: function() {}, closest: function() { return null; },
        get text() { return this._text + this.children.map(function(c) { return c.text; }).join(" "); }
    };
    var listeners = { doc: {}, win: {} };
    var events = [];
    var store = {};
    function Storage() {}
    Storage.prototype.getItem = function(k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; };
    Storage.prototype.setItem = function(k, v) { store[k] = String(v); };
    Storage.prototype.removeItem = function(k) { delete store[k]; };
    var ls = new Storage();
    var fetchCalls = [];
    var handlers = [];
    var doc = {
        hidden: false, body: new El("body"), head: new El("head"),
        getElementById: function(id) { return byId[id] || null; },
        createElement: function(t) { return new El(t); },
        querySelector: function() { return null; }, querySelectorAll: function() { return []; },
        addEventListener: function(n, f) { (listeners.doc[n] = listeners.doc[n] || []).push(f); },
        createEvent: function() { return { initCustomEvent: function(n, b, c, d) { this.type = n; this.detail = d; } }; }
    };
    var sb = {
        console: console, setTimeout: setTimeout, clearTimeout: clearTimeout, setInterval: setInterval, clearInterval: clearInterval,
        Storage: Storage, localStorage: ls, document: doc, Date: Date, Math: Math, JSON: JSON, parseInt: parseInt, parseFloat: parseFloat,
        isFinite: isFinite, Number: Number, String: String, Object: Object, Array: Array, RegExp: RegExp, Promise: Promise, encodeURIComponent: encodeURIComponent,
        prompt: function() {}, navigator: {}, location: { search: "" },
        CustomEvent: function(n, o) { this.type = n; this.detail = o && o.detail; }
    };
    sb.window = sb;
    sb.addEventListener = function(n, f) { (listeners.win[n] = listeners.win[n] || []).push(f); };
    sb.dispatchEvent = function(e) { events.push(e); (listeners.win[e.type] || []).forEach(function(f) { f(e); }); return true; };
    sb.fetch = function(url, opts) {
        fetchCalls.push({ url: url, opts: opts || {}, body: opts && opts.body ? JSON.parse(opts.body) : null });
        var resp = {};
        for (var i = 0; i < handlers.length; i++) { if (url.indexOf(handlers[i][0]) >= 0) { resp = handlers[i][1](url, opts); break; } }
        return Promise.resolve({ json: function() { return Promise.resolve(resp); } });
    };
    return { sb: sb, El: El, byId: byId, listeners: listeners, events: events, store: store, fetchCalls: fetchCalls, handlers: handlers, doc: doc };
}

function wait(ms) { return new Promise(function(r) { setTimeout(r, ms); }); }

function puzzleResp(id, bucket, extra) {
    var plan = Object.assign({ bucket: bucket, why_picked: "why-" + bucket, manual: false, rated: true }, extra || {});
    return {
        ok: true, why_picked: plan.why_picked, plan: plan,
        puzzle: { puzzle_id: id, fen_initial: "F0", fen_after_setup: "F1", setup_move: "", player_color: "white", rating: 1250, themes: ["fork"], total_user_moves: 1 },
        profile: { puzzle_elo: 1234, rating: 1234.4, rd: 95, provisional: false, streak: 2 }
    };
}

async function main() {
    // ========================================================== mod_native_tactics.js
    console.log("\n== Puzzles UI (mod_native_tactics.js) ==");
    var tacSrc = read("static/mod_native_tactics.js");
    check("no /api/puzzles/record_result call in Puzzles UI", !/fetch\(\s*["']\/api\/puzzles\/record_result/.test(tacSrc));

    var E = makeEnv();
    E.store["career_elo"] = "1777";                    // MAIN-GAME Elo must never leak into the puzzle rating
    E.store["jc_tactics_rating_pref"] = "1200";        // legacy fixed-target pref must not re-seed on startup
    var calls = E.fetchCalls;
    E.handlers.push(["/api/puzzles/dashboard", function() { return { profile: { puzzle_elo: 1100, rating: 1100.2, rd: 120, provisional: true, streak: 0 }, source: { mode: "full_bundle", total_puzzles: 5930000 } }; }]);
    var ctx = vm.createContext(E.sb);
    // game stub for board loading
    E.sb.game = { _f: "", reset: function() {}, load: function(f) { this._f = f; return true; }, fen: function() { return this._f; }, turn: function() { return "w"; },
                  move: function() { return null; }, undo: function() {}, in_checkmate: function() { return false; } };
    E.sb.renderBoard = function() {};
    var ok = true;
    try { vm.runInContext(tacSrc, ctx, { filename: "mod_native_tactics.js" }); } catch (e) { ok = false; console.log(e.stack); }
    check("patched file executes", ok && typeof E.sb.fetchNextNativePuzzle === "function");

    var coachHost = new E.El("div"); var coach = new E.El("div"); coach.id = "jc-tac-coach-msg"; coachHost.appendChild(coach);
    var pill = new E.El("span"); pill.id = "jc-tac-elo-pill";
    var modeSel = new E.El("select"); modeSel.id = "jc-tac-mode-select"; modeSel.value = "rated";
    var tier = new E.El("select"); tier.id = "jc-tac-tier-select";
    var band = new E.El("select"); band.id = "jc-tac-band-select";
    var rated = new E.El("input"); rated.id = "jc-drawer-rated-chk";
    var note = new E.El("div"); note.id = "jc-drawer-manual-note";

    (E.listeners.doc["DOMContentLoaded"] || []).forEach(function(f) { try { f(); } catch (e) { console.log(e.stack); } });
    await wait(30);
    check("startup NEVER calls /api/puzzles/config (no re-seed)", !calls.some(function(c) { return c.url.indexOf("/api/puzzles/config") >= 0; }));
    check("main-game Elo (1777) not used as puzzle rating; server Glicko shown", pill.text.indexOf("1777") < 0 && /1100/.test(pill.text) && /\?/.test(pill.text) && /±120/.test(pill.text), pill.text);

    var buckets = [["weakness", "Weakness"], ["review", "Spaced Review"], ["boss", "Boss"], ["band_mastery", "Band Mastery"], ["casual", "Casual"]];
    for (var i = 0; i < buckets.length; i++) {
        E.handlers.unshift(["/api/puzzles/next", function(b) { return function() { return puzzleResp("P_" + b, b); }; }(buckets[i][0])]);
        calls.length = 0;
        E.sb.fetchNextNativePuzzle(false);
        await wait(25);
        var pl = E.byId["jc-tac-plan-line"];
        var chipTxt = pl && pl.children[0] ? pl.children[0].text : "";
        check("bucket '" + buckets[i][0] + "' shown as '" + buckets[i][1] + "' with why_picked",
              pl && chipTxt.indexOf(buckets[i][1]) >= 0 && pl.text.indexOf("why-" + buckets[i][0]) >= 0, chipTxt);
        E.handlers.shift();
    }
    check("auto request uses mode=rated and no manual params", calls[0] && calls[0].url === "/api/puzzles/next?mode=rated", calls[0] && calls[0].url);
    check("rating pill = server Glicko with RD", /1234/.test(pill.text) && /±95/.test(pill.text) && pill.text.indexOf("?") < 0, pill.text);

    // ---- manual mode
    E.handlers.unshift(["/api/puzzles/next", function() { return puzzleResp("M1", "manual", { manual: true, rated: false, why_picked: "Manual selection" }); }]);
    tier.value = "advanced"; band.value = ""; rated.checked = false;
    calls.length = 0; E.sb.onNativeTacticsManualChange(); await wait(20);
    check("tier -> mode=manual&track=advanced (unrated)", calls[0].url === "/api/puzzles/next?mode=manual&track=advanced", calls[0].url);
    var pl = E.byId["jc-tac-plan-line"];
    check("manual shows Manual + Unrated chips", pl.children[0].text.indexOf("Manual") >= 0 && pl.children[1].text === "Unrated");
    rated.checked = true; calls.length = 0; E.sb.onNativeTacticsManualChange(); await wait(20);
    check("rated practice -> mode=manual_rated&rated=1", calls[0].url === "/api/puzzles/next?mode=manual_rated&track=advanced&rated=1", calls[0].url);
    rated.checked = false; band.value = "1700"; tier.value = ""; calls.length = 0; E.sb.onNativeTacticsManualChange(); await wait(20);
    check("band 1700 -> mode=manual&band=1700 and tier auto-aligned", calls[0].url === "/api/puzzles/next?mode=manual&track=advanced&band=1700", calls[0].url);
    check("manual note describes unrated practice", /Unrated practice/.test(note.text));
    modeSel.value = "theme:pin"; tier.value = ""; band.value = ""; calls.length = 0;
    E.sb.onNativeTacticsManualChange();   // clears tier/band first (theme mode still manual)
    calls.length = 0; E.sb.onNativeTacticsFilterChange(); await wait(20);
    check("theme pick -> mode=manual&theme=pin", calls[0].url === "/api/puzzles/next?mode=manual&theme=pin", calls[0].url);

    // ---- no-match message (manual never falls back)
    E.handlers.shift();
    var keepPuzzle = E.sb.activePuzzle;
    E.handlers.unshift(["/api/puzzles/next", function() { return { ok: false, puzzle: null, plan: { bucket: "manual", manual: true, rated: false, no_match: "x" }, message: "No unseen puzzles match your manual selection.", profile: { rating: 1234.4, rd: 95 } }; }]);
    calls.length = 0; E.sb.fetchNextNativePuzzle(false); await wait(20);
    check("ok:false shows the server message clearly", coach.text.indexOf("No unseen puzzles match your manual selection.") >= 0 && /err/.test(coach.className), coach.text);
    check("no-match offers 'Back to Auto' and loads nothing", E.byId["jc-tac-plan-line"].text.indexOf("Back to Auto") >= 0 && E.sb.activePuzzle === keepPuzzle && calls.length === 1);
    E.handlers.shift();
    E.handlers.unshift(["/api/puzzles/next", function() { return puzzleResp("A9", "band_mastery"); }]);
    calls.length = 0; E.sb.resetToAutoSelection(); await wait(20);
    check("Back to Auto requests mode=rated again", calls[0].url === "/api/puzzles/next?mode=rated", calls[0].url);

    // ---- validate: time_sec, served mode, rating feedback, single record path
    E.sb.activePuzzle.startedAt = Date.now() - 12000;
    E.handlers.unshift(["/api/puzzles/validate", function() {
        return { ok: true, correct: true, solved: true, feedback: "Nice!", profile: { streak: 3 },
                 tracker: { guest_mode: false, rated: true, delta: 12, rating: 1246.2, rd: 88, hint_count: 0, review_event: null, tilt_or_flow_state: "normal" },
                 elo_update: { new_elo: 1246, rating: 1246.2, rd: 88, elo_delta: 12 } };
    }]);
    calls.length = 0; E.events.length = 0;
    E.sb.checkPuzzlePlayerMove("e2e4"); await wait(40);
    var v = calls.filter(function(c) { return c.url.indexOf("/api/puzzles/validate") >= 0; })[0];
    check("validate sends real time_sec (~12s)", v && v.body.time_sec >= 11 && v.body.time_sec <= 14, v && ("time_sec=" + v.body.time_sec));
    check("validate sends served mode + first_attempt + move", v.body.mode === "rated" && v.body.first_attempt === true && v.body.move_uci === "e2e4");
    check("rating pill updated from tracker/elo_update (Glicko + RD)", /1246/.test(pill.text) && /±88/.test(pill.text), pill.text);
    check("jc:puzzle-result event dispatched once with tracker", E.events.length === 1 && E.events[0].type === "jc:puzzle-result" && E.events[0].detail.tracker.delta === 12);
    check("coach shows +12 rating", /\+12 rating/.test(coach.text), coach.text);
    check("no /record_result call anywhere during solve", !calls.some(function(c) { return c.url.indexOf("record_result") >= 0; }));

    // wrong first move
    E.sb.activePuzzle.isRunning = true; E.sb.activePuzzle.busy = false; E.sb.activePuzzle.userStep = 0; E.sb.activePuzzle.firstAttempt = true;
    E.handlers.shift();
    E.handlers.unshift(["/api/puzzles/validate", function() {
        return { ok: true, correct: false, solved: false, feedback: "No.", tracker: { rated: true, delta: -9, rating: 1237.0, rd: 86, hint_count: 0 }, elo_update: { rating: 1237.0, rd: 86, new_elo: 1237, elo_delta: -9 } };
    }]);
    E.sb.checkPuzzlePlayerMove("a2a3"); await wait(300);
    check("failed first move shows -9 rating + pill drops", /-9 rating/.test(coach.text) && /1237/.test(pill.text), coach.text);

    // guest result
    E.sb.activePuzzle.isRunning = true; E.sb.activePuzzle.busy = false;
    E.handlers.shift();
    E.handlers.unshift(["/api/puzzles/validate", function() { return { ok: true, correct: false, tracker: { guest_mode: true }, elo_update: null, feedback: "x" }; }]);
    E.sb.checkPuzzlePlayerMove("a2a4"); await wait(300);
    check("Guest result keeps rating and says nothing recorded", /1237/.test(pill.text) && /Guest mode/.test(coach.text), coach.text);

    // ---- one-shot rating set
    calls.length = 0;
    E.sb.confirm = function() { return false; };
    E.sb.onNativeTacticsRatingChange("1200"); await wait(10);
    check("declining the confirm does NOT call /config", calls.length === 0);
    E.sb.confirm = function() { return true; };
    E.handlers.unshift(["/api/puzzles/config", function() { return { ok: true, profile: { puzzle_elo: 1200, rating: 1200, rd: 250, provisional: true } }; }]);
    E.sb.onNativeTacticsRatingChange("1200"); await wait(30);
    var cfg = calls.filter(function(c) { return c.url.indexOf("/api/puzzles/config") >= 0; });
    check("explicit confirmed choice calls /config once with that level", cfg.length === 1 && cfg[0].body.rating === 1200);
    check("pill now provisional at 1200", /1200\?/.test(pill.text) && /±250/.test(pill.text), pill.text);
    calls.length = 0; E.sb.onNativeTacticsRatingChange("auto"); await wait(10);
    check("choosing Auto never calls /config", !calls.some(function(c) { return c.url.indexOf("/config") >= 0; }));

    // ========================================================== mod_analysis.js
    console.log("\n== Game Report -> Brain hook (mod_analysis.js) ==");
    var anaSrc = read("static/mod_analysis.js");
    var A = makeEnv();
    var ajaxCalls = [];
    function chain() { return new Proxy(function() {}, { get: function(t, p) { return p === "length" ? 0 : chain(); }, apply: function() { return chain(); } }); }
    A.sb.$ = Object.assign(function() { return chain(); }, {
        ajax: function(o) { ajaxCalls.push(o); return chain(); }, post: function() { return chain(); }
    });
    A.sb.jQuery = A.sb.$;
    vm.createContext(A.sb);
    A.sb.isMatchOver = function() { return true; };
    vm.runInContext("var gameMode='pvb'; var playerColor='b'; var isAnalysisBranchMode=false; var currentWhiteElo='1800'; var currentBlackElo='1500';" +
        "var gameHistory=[{fen:'a',cp:0},{fen:'b',cp:5,moveObj:{from:'e2',to:'e4',color:'w',san:'e4'}},{fen:'c',cp:9,moveObj:{from:'e7',to:'e5',color:'b',san:'e5'}}];", A.sb);
    A.store["chess_player_elo"] = "1337";
    var anaOk = true;
    try { vm.runInContext(anaSrc, A.sb, { filename: "mod_analysis.js" }); } catch (e) { anaOk = false; console.log(e.stack); }
    check("patched mod_analysis executes", anaOk && typeof A.sb.runFullGameClassifierSync === "function");
    A.sb.runFullGameClassifierSync();
    var fin = ajaxCalls[ajaxCalls.length - 1]; var pay = JSON.parse(fin.data);
    check("final /classify_game payload has player_color + result key + opponent ELO",
          pay.player_color === "black" && pay.log_serious === true && pay.opponent_elo === 1800 && ("result" in pay) && pay.moves.length === 2, JSON.stringify({ pc: pay.player_color, log: pay.log_serious, opp: pay.opponent_elo }));
    A.sb._jcRunLivePartialClassifierSync(2, 0);
    var part = JSON.parse(ajaxCalls[ajaxCalls.length - 1].data);
    check("partial live syncs carry player_color but NEVER log_serious", part.player_color === "black" && part.log_serious === false);
    vm.runInContext("isAnalysisBranchMode=true;", A.sb); A.sb.runFullGameClassifierSync();
    var br = JSON.parse(ajaxCalls[ajaxCalls.length - 1].data);
    check("What-If / imported analysis is never logged", br.log_serious === false && br.player_color === "black");
    vm.runInContext("isAnalysisBranchMode=false; gameMode='pvp';", A.sb); A.sb.runFullGameClassifierSync();
    check("pvp / bot-vs-bot games are never logged", JSON.parse(ajaxCalls[ajaxCalls.length - 1].data).log_serious === false);
    vm.runInContext("gameMode='pvb'; playerColor='w';", A.sb); A.sb.runFullGameClassifierSync();
    var wp = JSON.parse(ajaxCalls[ajaxCalls.length - 1].data);
    check("playing White -> player_color white, opponent = black bot", wp.player_color === "white" && wp.opponent_elo === 1337 || wp.player_color === "white" && wp.opponent_elo > 0, "opp=" + wp.opponent_elo);
    A.sb.isMatchOver = function() { return false; }; A.sb.runFullGameClassifierSync();
    check("unfinished game is never logged", JSON.parse(ajaxCalls[ajaxCalls.length - 1].data).log_serious === false);
    A.sb.isMatchOver = function() { return true; };

    var host = new A.El("div"), verdict = new A.El("div"); verdict.id = "kundli-verdict-text"; host.appendChild(verdict);
    A.sb.showAlgoLogNote({ ok: true, recorded: true, mode: "serious", sent: { blunders: 3, blunder_phase: "middlegame", missed_motifs: ["fork", "backRankMate"] }, weak_moves: 4 });
    var nt = A.byId["jc-algo-log-note"];
    check("serious log -> concise note with phase, motifs, blunder count",
          nt && /Weak areas logged for your next puzzle sessions/.test(nt.text) && /Middlegame/.test(nt.text) && /Forks/.test(nt.text) && /Back-rank mates/.test(nt.text) && /3 blunders/.test(nt.text), nt && nt.text);
    A.sb.showAlgoLogNote({ skipped: "already_logged" });
    check("already_logged keeps the earlier note", /Weak areas logged/.test(nt.text));
    A.sb.showAlgoLogNote({ skipped: "guest_mode" });
    check("guest mode note says it was not added", /Guest mode/.test(nt.text) && /not added/.test(nt.text));
    A.sb.showAlgoLogNote({ ok: true, recorded: true, sent: { blunders: 0, blunder_phase: "", missed_motifs: [] }, weak_moves: 0 });
    check("clean game note", /Clean game/.test(nt.text));
    A.sb.showAlgoLogNote({ skipped: "player_color_missing" });
    check("other skips hide the note", nt.style.display === "none");
    var before = nt.text; A.sb.showAlgoLogNote(undefined);
    check("older server (no algo_log) leaves report untouched", nt.text === before);
    check("note wired into the final-sync success handler", /showAlgoLogNote\(resp\.algo_log\)/.test(anaSrc));

    // ========================================================== index.html
    console.log("\n== Dashboard / Index (templates/index.html) ==");
    var idx = read("templates/index.html");
    check("solved modal no longer POSTs /api/puzzles/record_result", !/fetch\(\s*["']\/api\/puzzles\/record_result/.test(idx));
    check("dashboard surfaces RD / provisional / due reviews / flow-tilt", /Provisional/.test(idx) && /reviews? due|review' \+ \(due/.test(idx) && /Flow: raising difficulty/.test(idx) && /Tilt: easing difficulty/.test(idx) && /d\.rd/.test(idx));
    check("listens for jc:puzzle-result", /addEventListener\("jc:puzzle-result"/.test(idx));
    var keep = ["opening_academy_ui.css", "opening_academy_ui.js", "opening_exam_ui.js", "JOHNNY_V6_CLASSIC_ALGO_SUITE", "JOHNNY_V3_RESTORED_UI_ADDON"];
    check("Opening Academy assets/hook markers still present", keep.every(function(k) { return idx.indexOf(k) >= 0; }));
    var core = read("static/mod_core.js");
    check("mod_core.js opening sparring guard untouched", (core.match(/__jcStrictSpar/g) || []).length >= 4);


    // ---- render the Puzzle Progress & Coach Algorithm dashboard for real
    var inl = (idx.match(/<script(?![^>]*\bsrc=)[^>]*>[\s\S]*?<\/script>/g) || []).filter(function(x) { return x.indexOf("refreshJohnnyProgressStats") >= 0; })[0] || "";
    inl = inl.replace(/^<script[^>]*>/, "").replace(/<\/script>$/, "");
    var D = makeEnv();
    D.sb.setInterval = function() {};
    ["j-prog-body", "j-prog-backdrop", "j-tab-prog", "j-tab-algo", "j-prog-close", "j-elo-toast"].forEach(function(id) { var e = new D.El("div"); e.id = id; });
    D.sb.AudioContext = undefined;
    var statsObj = { ok: true, elo: 1203, rating: 1203.4, rd: 120, volatility: 0.06, provisional: true, best_elo: 1250, streak: 2, points: 10,
        total_solved: 5, total_puzzles: 100, total_pct: 5, current_puzzle_rating: 1250, play_mode: "serious",
        tilt_or_flow_state: "flow", due_reviews_count: 3, next_recommendation_reason: "Band mastery: next unseen puzzle in your 1200 Elo band.",
        active_track: { key: "intermediate", label: "Intermediate", range: "1000-1599", solved: 1, total: 10, pct: 10 },
        active_band: { band: 1200, label: "1200 Band", solved: 1, total: 5, pct: 20 }, tracks: [],
        algo: { advice: "hi", target_next_elo: 1300, adaptive_offset: 50, win_streak: 3, serious_games_logged: 1,
                all_topics: [{ key: "fork", label: "Fork Tactics", mastery: 55, effective_mastery: 40, attempts: 6, solved: 3, hints_total: 1, avg_sec: 20, game_weakness: 12 }] } };
    D.handlers.push(["/api/puzzles/progress_stats", function() { return statsObj; }]);
    vm.createContext(D.sb);
    var dashOk = true;
    try { vm.runInContext(inl, D.sb); } catch (e) { dashOk = false; console.log(e.stack); }
    await wait(30);
    var body = D.byId["j-prog-body"].innerHTML;
    check("dashboard 'Levels' tab shows rating ± RD, Provisional, due reviews, flow", dashOk && /1203\?/.test(body) && /±120/.test(body) && /Provisional · RD ±120/.test(body) && /3 reviews due/.test(body) && /Flow: raising difficulty/.test(body), body.slice(0, 160));
    D.byId["j-tab-algo"].onclick(); await wait(5);
    body = D.byId["j-prog-body"].innerHTML;
    check("dashboard 'Adaptive Algorithm' tab shows chips + next pick + game-weakness tag", /Provisional/.test(body) && /Next pick:/.test(body) && /Band mastery: next unseen/.test(body) && /from your games/.test(body));
    statsObj.provisional = false; statsObj.rd = 62; statsObj.tilt_or_flow_state = "tilt"; statsObj.due_reviews_count = 1;
    D.sb.refreshJohnnyProgressStats(); await wait(20); D.byId["j-tab-prog"].onclick(); await wait(5);
    body = D.byId["j-prog-body"].innerHTML;
    check("established + tilt + singular review wording", /Established · RD ±62/.test(body) && /Tilt: easing difficulty/.test(body) && /1 review due/.test(body));
    D.events.length = 0;
    (D.listeners.win["jc:puzzle-result"] || []).forEach(function(f) {
        f({ type: "jc:puzzle-result", detail: { solved: true, tracker: { rated: true, delta: 12, rating: 1246.2, rd: 88, hint_count: 0 } } });
    });
    check("jc:puzzle-result handler shows toast", /Puzzle rating 1246 \(\+12\)/.test(D.byId["j-elo-toast"].textContent), D.byId["j-elo-toast"].textContent);

    var ok2 = results.every(Boolean);
    console.log("\n" + (ok2 ? "ALL PHASE 3 UI TESTS PASSED" : "SOME PHASE 3 UI TESTS FAILED") + "  (" + results.filter(Boolean).length + "/" + results.length + " checks passed)");
    process.exit(ok2 ? 0 : 1);
}
main().catch(function(e) { console.log(e.stack); process.exit(1); });
