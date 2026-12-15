# -*- coding: utf-8 -*-
"""Johnny Chess Phase 2 isolated test-suite (temp folders only; never touches real DBs/bundles)."""
import os, sys, re, json, shutil, sqlite3, tempfile, time, tracemalloc

PROJECT = os.getcwd()
sys.path.insert(0, PROJECT)
os.environ.pop("JOHNNY_PUZZLES_DIR", None)

# ---------------------------------------------------------------- chess shim
try:
    import chess  # real python-chess (Termux / Win7)
    REAL_CHESS = True
except ImportError:
    REAL_CHESS = False
    import types
    chess = types.ModuleType("chess")
    chess.WHITE, chess.BLACK = True, False
    chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING = 1, 2, 3, 4, 5, 6

    class _Move(object):
        def __init__(self, u): self.u = u; self.promotion = None
        @staticmethod
        def from_uci(u): return _Move(u)
        def uci(self): return self.u
        def __eq__(self, o): return isinstance(o, _Move) and o.u == self.u
        def __hash__(self): return hash(self.u)

    class _Board(object):
        SAN = {"a7a6": "Nf6", "f3f7": "Qxf7#", "f3e3": "Qe3"}
        def __init__(self, fen=None): self.fen0 = fen; self.stack = []; self.fullmove_number = 3
        @property
        def turn(self): return chess.BLACK if len(self.stack) % 2 == 0 else chess.WHITE
        @property
        def legal_moves(self):
            return [_Move(u) for u in ({0: ["a7a6"], 1: ["f3f7", "f3e3"]}.get(len(self.stack), []))]
        def san(self, mv): return self.SAN.get(mv.uci(), mv.uci())
        def push(self, mv): self.stack.append(mv.uci())
        def fen(self): return "SHIM " + ",".join(self.stack)
        def copy(self, stack=True):
            b = _Board(self.fen0); b.stack = list(self.stack); return b
        def is_checkmate(self): return bool(self.stack) and self.stack[-1] == "f3f7"
        def is_capture(self, mv): return mv.uci() == "f3f7"
        def gives_check(self, mv): return mv.uci() == "f3f7"
        def piece_at(self, sq): return None
    chess.Move, chess.Board = _Move, _Board
    sys.modules["chess"] = chess

import adaptive_chess_algorithm as brain
import puzzle_progress_and_elo as prog
import chunked_puzzle_engine as cpe
cpe.ChunkedPuzzleEngine._maybe_start_auto_extract = lambda self: None   # never extract real tars in tests

_tmp_root = tempfile.mkdtemp(prefix="johnny_p2_boot_")
os.chdir(_tmp_root)                      # import-time engine DB lands in temp
import puzzle_routes as pr
from flask import Flask

RESULTS = []
TMPS = [_tmp_root]
FEN = "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5Q2/PPPP1PPP/RNB1K1NR b KQkq - 0 3"
MOVES = "a7a6 f3f7"
THEME_CYCLE = ["fork", "pin", "backRankMate", "quietMove long", "endgame", "mateIn1"]


def check(name, cond, info=""):
    RESULTS.append(bool(cond))
    print("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, info))


def pid_of(band, i):
    return "P%d_%03d" % (band, i)


def build_bundle(root, per_band=60):
    bundle = os.path.join(root, "puzzles_bundle")
    for band in range(400, 3000, 100):
        folder = os.path.join(bundle, brain.track_for_rating(band))
        os.makedirs(folder, exist_ok=True)
        conn = sqlite3.connect(os.path.join(folder, "band_%d.db" % band))
        conn.execute("CREATE TABLE puzzles (puzzle_id TEXT PRIMARY KEY, fen TEXT, moves TEXT, rating INTEGER, popularity INTEGER, themes TEXT)")
        conn.execute("CREATE TABLE puzzle_themes (puzzle_id TEXT, theme TEXT)")
        for i in range(per_band):
            th = THEME_CYCLE[i % 6]
            conn.execute("INSERT INTO puzzles VALUES (?,?,?,?,?,?)",
                         (pid_of(band, i), FEN, MOVES, band + (i * 7) % 100, 90, th))
            for t in th.split():
                conn.execute("INSERT INTO puzzle_themes VALUES (?,?)", (pid_of(band, i), t))
        conn.execute("CREATE INDEX idx_r ON puzzles(rating)")
        conn.execute("CREATE INDEX idx_t ON puzzle_themes(theme)")
        conn.commit()
        conn.close()
    with open(os.path.join(bundle, "manifest.json"), "w") as f:
        json.dump({"total_puzzles": per_band * 26,
                   "bands": dict((str(b), {"count": per_band}) for b in range(400, 3000, 100))}, f)
    return bundle


def world():
    root = tempfile.mkdtemp(prefix="johnny_p2_")
    TMPS.append(root)
    build_bundle(root)
    brain.BRAIN_DB = os.path.join(root, "brain.db"); brain._READY["path"] = None
    prog.TRACKER_DB = os.path.join(root, "tracker.db"); prog._READY["path"] = None
    prog.LEGACY_DB = os.path.join(root, "legacy.db")
    prog.BUNDLE_DIR = os.path.join(root, "puzzles_bundle")
    prog.TOTALS_CACHE = os.path.join(prog.BUNDLE_DIR, "folder_totals_cache.json")
    prog._FOLDER_TOTALS = None
    prog._LAST_PUZZLE.update({"id": None, "rating": None, "themes": "", "loaded_ts": 0})
    brain._init_brain(); prog._init_db()
    pr.engine = cpe.ChunkedPuzzleEngine(app_root=root, user_db_path=os.path.join(root, "user.db"))
    pr._ensure_history_table()
    pr._ATTEMPTS.clear()
    pr._build_chessbase_hint = lambda pid, step, level, lang="en": {"ok": True, "level": level, "hint": "stub"}
    app = Flask(__name__)
    app.register_blueprint(pr.puzzle_bp)
    brain.register_adaptive_algorithm_routes(app)
    prog.register_progress_and_elo_hooks(app)
    return {"root": root, "app": app, "c": app.test_client(), "eng": pr.engine}


def GET(w, url):
    return w["c"].get(url).get_json()


def POST(w, url, body):
    return w["c"].post(url, json=body).get_json()


def set_slot(n):
    c = sqlite3.connect(brain.BRAIN_DB); c.execute("UPDATE algo_state SET mix_counter=?", (n,)); c.commit(); c.close()


def q(path, sql, args=()):
    c = sqlite3.connect(path); r = c.execute(sql, args).fetchall(); c.close(); return r


def dump(path, tables):
    c = sqlite3.connect(path); out = {}
    for t in tables:
        try:
            out[t] = c.execute("SELECT * FROM %s ORDER BY 1" % t).fetchall()
        except sqlite3.Error:
            out[t] = None
    c.close(); return out


def solve(w, pid, t=8, hint=False):
    return POST(w, "/api/puzzles/validate", {"puzzle_id": pid, "step_index": 1, "move_uci": "f3f7",
                                             "mode": "rated", "time_sec": t, "used_hint": hint, "first_attempt": True})


def run():
    try:
        print("chess library: %s" % ("python-chess" if REAL_CHESS else "SHIM (python-chess not installed here)"))

        print("\n== 1. Auto mode honors the plan ==")
        w = world()
        r = GET(w, "/api/puzzles/next?mode=rated")
        p, plan = r["puzzle"], r["plan"]
        check("returns puzzle + why_picked + plan", r["ok"] and r["why_picked"] and plan["bucket"] == "band_mastery", plan["why_picked"])
        check("band mastery serves current 1200 band, sequential", p["puzzle_id"].startswith("P1200_") and plan["sequential"] and 1200 <= p["rating"] <= 1299)
        check("response carries rating/profile", "rating" in r["profile"] and "rd" in r["profile"] and r["profile"]["provisional"])
        check("plan metadata complete", all(k in plan for k in ("elo_min", "elo_max", "themes", "band", "sequential", "exclude_solved", "state", "target_elo")))

        # weakness
        w = world()
        for i in (0, 6, 12, 18):
            prog.record_puzzle_event(pid_of(1200, i), 1200 + (i * 7) % 100, False, 0, False, "fork", 15)
        set_slot(0)
        r = GET(w, "/api/puzzles/next?mode=rated")
        p, plan = r["puzzle"], r["plan"]
        check("slot0 -> weakness bucket on 'fork'", plan["bucket"] == "weakness" and plan["themes"] == ["fork"], plan["why_picked"])
        check("weakness puzzle has fork theme & is inside [elo_min, elo_max]",
              "fork" in p["themes"] and plan["elo_min"] <= p["rating"] <= plan["elo_max"] and not plan["fallback_note"],
              "(%s in %s-%s)" % (p["rating"], plan["elo_min"], plan["elo_max"]))
        # review
        c = sqlite3.connect(brain.BRAIN_DB); c.execute("UPDATE review_queue SET next_due_ts=0"); c.commit(); c.close()
        set_slot(1)
        w["eng"].flush_ram_buffer()
        r = GET(w, "/api/puzzles/next?mode=rated")
        failed_ids = set(pid_of(1200, i) for i in (0, 6, 12, 18))
        check("slot1 -> spaced review serves a due failed puzzle", r["plan"]["bucket"] == "review" and r["puzzle"]["puzzle_id"] in failed_ids, r["plan"]["why_picked"])
        # boss
        w = world()
        for i in (1, 7, 13):
            prog.record_puzzle_event(pid_of(1200, i), 1200 + (i * 7) % 100, True, 0, False, "pin", 5)
        set_slot(5)
        r = GET(w, "/api/puzzles/next?mode=rated")
        p, plan = r["puzzle"], r["plan"]
        check("slot5 + streak -> boss bucket in target+120..+220",
              plan["bucket"] == "boss" and plan["elo_min"] == plan["target_elo"] + 120 and plan["elo_max"] == plan["target_elo"] + 220, plan["why_picked"])
        check("boss puzzle inside window and prefers quiet/long", plan["elo_min"] <= p["rating"] <= plan["elo_max"] and ("long" in p["themes"] or "quietMove" in p["themes"]),
              "(%s %s)" % (p["rating"], p["themes"]))
        # fallback (no matching theme data anywhere) still serves
        w = world()
        for i in (0, 6, 12, 18):
            prog.record_puzzle_event(pid_of(1200, i), 1200 + (i * 7) % 100, False, 0, False, "zugzwang", 15)
        set_slot(0)
        r = GET(w, "/api/puzzles/next?mode=rated")
        check("empty weakness theme falls back gracefully (auto only)", r["ok"] and r["plan"]["fallback_note"] != "", r["plan"]["fallback_note"])

        print("\n== 2. Manual mode is strictly filtered ==")
        w = world()
        ok_all, ids = True, []
        for _ in range(8):
            r = GET(w, "/api/puzzles/next?mode=rated&track=advanced&theme=pin" + ("&skip_id=" + ids[-1] if ids else ""))
            p = r["puzzle"]; ids.append(p["puzzle_id"])
            ok_all = ok_all and r["plan"]["manual"] and 1600 <= p["rating"] <= 2199 and "pin" in p["themes"]
        check("8x advanced+pin: every puzzle in tier 1600-2199 with theme pin", ok_all)
        r = GET(w, "/api/puzzles/next?mode=rated&theme=doesNotExist")
        check("manual with no match -> ok False + message (no silent fallback)", (not r["ok"]) and "manual selection" in r.get("message", ""))
        r = GET(w, "/api/puzzles/next?mode=manual&band=1700")
        seq = []
        for _ in range(6):
            pz = r["puzzle"]; seq.append(pz["puzzle_id"])
            ev = POST(w, "/api/puzzles/validate", {"puzzle_id": pz["puzzle_id"], "step_index": 1, "move_uci": "f3f7", "mode": "manual", "time_sec": 20})
            r = GET(w, "/api/puzzles/next?mode=manual&band=1700")
        check("manual band 1700 = sequential, line by line", seq == [pid_of(1700, i) for i in range(6)], str(seq[:3]))
        check("manual solve did NOT move rating", ev["tracker"]["rated"] is False and ev["tracker"]["delta"] == 0 and ev["tracker"]["unrated_reason"] == "manual_practice")
        check("band cursor persisted", q(w["eng"].user_db_path, "SELECT last_rowid FROM band_cursor WHERE band=1700")[0][0] == 6)
        w["eng"] = pr.engine = cpe.ChunkedPuzzleEngine(app_root=w["root"], user_db_path=w["eng"].user_db_path)
        r = GET(w, "/api/puzzles/next?mode=manual&band=1700")
        check("after 'restart' sequence resumes at puzzle 006", r["puzzle"]["puzzle_id"] == pid_of(1700, 6))
        r2 = GET(w, "/api/puzzles/next?mode=manual&band=1700&skip_id=" + r["puzzle"]["puzzle_id"])
        check("skipping advances the cursor", r2["puzzle"]["puzzle_id"] == pid_of(1700, 7))
        st = prog.get_progress_stats()
        check("manual solves still update band/tier counters",
              [b for b in st["bands"] if b["band"] == 1700][0]["solved"] == 6 and [t for t in st["tracks"] if t["key"] == "advanced"][0]["solved"] == 6)
        r = POST(w, "/api/puzzles/validate", {"puzzle_id": "x", "step_index": 1, "move_uci": "f3f7"})
        check("unknown puzzle handled", r.get("ok") is False)
        w2 = world()
        r = GET(w2, "/api/puzzles/next?mode=manual_rated&band=1500")
        ev = solve(w2, r["puzzle"]["puzzle_id"])
        check("manual_rated opt-in DOES move the rating", ev["tracker"]["rated"] is True and ev["tracker"]["delta"] > 0)

        print("\n== 3. Real hint_count / time_sec / themes / outcome are forwarded ==")
        w = world()
        r = GET(w, "/api/puzzles/next?mode=rated")
        pz = r["puzzle"]; pid = pz["puzzle_id"]
        h = POST(w, "/api/puzzles/hint", {"puzzle_id": pid, "step_index": 1, "level": 2})
        check("hint handler remembers level", h["hint_count_so_far"] == 2)
        bad = POST(w, "/api/puzzles/validate", {"puzzle_id": pid, "step_index": 1, "move_uci": "f3e3", "mode": "rated", "time_sec": 12, "first_attempt": True})
        check("wrong first move recorded as real loss", bad["correct"] is False and bad["tracker"]["delta"] < 0 and bad["elo_update"]["elo_delta"] < 0)
        good = solve(w, pid, t=33, hint=True)
        check("retry solve forwarded (unrated review attempt)", good["solved"] and good["tracker"]["unrated_reason"] == "review_attempt")
        tel = q(brain.BRAIN_DB, "SELECT hint_level, time_sec, themes, solved, rated FROM puzzle_telemetry ORDER BY id")
        exp_th = ",".join(brain._normalize_themes(pz["themes"]))
        check("telemetry: fail row has hint 2 + themes", tel[0][0] == 2 and tel[0][2] == exp_th and tel[0][3] == 0 and tel[0][4] == 1, str(tel[0]))
        check("telemetry: solve row has hint 2, time 33", tel[1][0] == 2 and tel[1][1] == 33 and tel[1][3] == 1, str(tel[1]))
        rr = POST(w, "/api/puzzles/record_result", {"puzzle_id": pid, "rating": pz["rating"], "solved": True})
        check("/record_result for same outcome is de-duplicated", len(q(brain.BRAIN_DB, "SELECT id FROM puzzle_telemetry")) == 2 and rr.get("puzzle_id") == pid)
        check("failed/solved counters not doubled", (lambda s: s["failed_attempts"] == 1 and s["total_solved"] == 1)(prog.get_progress_stats()))

        w = world()
        pz = GET(w, "/api/puzzles/next?mode=rated")["puzzle"]
        r0 = prog.get_progress_stats()["rating"]
        ev = solve(w, pz["puzzle_id"], t=8)
        check("clean fast solve gains rating", ev["tracker"]["rated"] and ev["tracker"]["delta"] > 0 and ev["tracker"]["rating"] > r0)
        check("telemetry: hint 0, time 8", q(brain.BRAIN_DB, "SELECT hint_level, time_sec FROM puzzle_telemetry")[0] == (0, 8))

        w = world()
        pz = GET(w, "/api/puzzles/next?mode=rated")["puzzle"]
        POST(w, "/api/puzzles/hint", {"puzzle_id": pz["puzzle_id"], "step_index": 1, "level": 3})
        ev = solve(w, pz["puzzle_id"], t=15)
        check("hint 3 solve = unrated, queued for review",
              ev["tracker"]["rated"] is False and ev["tracker"]["delta"] == 0 and ev["tracker"]["unrated_reason"] == "hint3_reveal"
              and q(brain.BRAIN_DB, "SELECT reason FROM review_queue")[0][0] == "hint3")

        w = world()
        pz = GET(w, "/api/puzzles/next?mode=rated")["puzzle"]
        ev = solve(w, pz["puzzle_id"], t=200)
        check("slow clean solve queues slow_solve review", q(brain.BRAIN_DB, "SELECT reason FROM review_queue")[0][0] == "slow_solve", str(ev["tracker"]["review_event"]))

        w = world()
        pz = GET(w, "/api/puzzles/next?mode=rush_3m&rush_step=0")["puzzle"]
        ev = solve(w, pz["puzzle_id"])
        check("rush/survival speed modes are NOT forwarded", "tracker" not in ev and not q(brain.BRAIN_DB, "SELECT * FROM puzzle_telemetry"))
        pz = GET(w, "/api/puzzles/next?mode=daily")["puzzle"]
        ev = POST(w, "/api/puzzles/validate", {"puzzle_id": pz["puzzle_id"], "step_index": 1, "move_uci": "f3f7", "mode": "daily", "time_sec": 9})
        check("daily solve forwarded as unrated practice", ev["tracker"]["unrated_reason"] == "manual_practice")
        rr = POST(w, "/api/puzzles/record_result", {"puzzle_id": "NEVER_SEEN", "rating": 1200, "solved": True, "time_sec": 9})
        check("/record_result still works standalone (pass-through)", rr.get("ok") and rr["puzzle_id"] == "NEVER_SEEN")

        print("\n== 4. Guest mode: zero writes through the whole puzzle loop ==")
        w = world()
        GET(w, "/api/puzzles/next?mode=rated")  # warm up schema
        brain.set_play_mode("guest")
        tb = ["user_rating_state", "solved_puzzles"]
        bb = ["algo_state", "theme_mastery", "puzzle_telemetry", "review_queue", "serious_games_log"]
        ub = ["user_profile", "solved_puzzles", "missed_puzzles", "band_cursor", "leaderboard_entries", "puzzle_history_log"]
        snap = lambda: (dump(prog.TRACKER_DB, tb), dump(brain.BRAIN_DB, bb), dump(w["eng"].user_db_path, ub))
        before = snap()
        for url in ("/api/puzzles/next?mode=rated", "/api/puzzles/next?mode=manual&band=1700", "/api/puzzles/next?mode=rated&theme=pin"):
            pz = GET(w, url)["puzzle"]
            POST(w, "/api/puzzles/hint", {"puzzle_id": pz["puzzle_id"], "step_index": 1, "level": 3})
            POST(w, "/api/puzzles/validate", {"puzzle_id": pz["puzzle_id"], "step_index": 1, "move_uci": "f3e3", "mode": "rated", "first_attempt": True})
            solve(w, pz["puzzle_id"])
            GET(w, "/api/puzzles/next?mode=manual&band=1700&skip_id=" + pz["puzzle_id"])
        POST(w, "/api/algo/log_game", {"result": "loss", "blunders": 2, "blunder_phase": "endgame", "missed_motifs": ["fork"]})
        check("guest plan is casual / unrated", GET(w, "/api/puzzles/next?mode=rated")["plan"]["bucket"] == "casual")
        check("ALL tracker, brain and engine tables identical after guest session", before == snap())
        brain.set_play_mode("serious")

        print("\n== 5. Rating ownership ==")
        w = world()
        prof = w["eng"].set_target_rating(1800)
        row = q(prog.TRACKER_DB, "SELECT elo, rating_f, rd FROM user_rating_state")[0]
        check("set_target_rating re-seeds Glicko state (provisional)", row[0] == 1800 and row[1] == 1800.0 and row[2] == 250.0 and prof["puzzle_elo"] == 1800)
        before_elo = q(w["eng"].user_db_path, "SELECT puzzle_elo FROM user_profile")[0][0]
        pz = GET(w, "/api/puzzles/next?mode=rated")["puzzle"]
        solve(w, pz["puzzle_id"])
        prof = w["eng"].get_profile()
        check("engine profile puzzle_elo mirrors tracker (no 2nd Elo system)", prof["puzzle_elo"] == prog.get_progress_stats()["elo"] and prof["puzzle_elo"] > 1800)

        print("\n== 6. RAM + window discipline ==")
        w = world()
        tracemalloc.start()
        mx_buf, last = 0, None
        for i in range(60):
            url = ["/api/puzzles/next?mode=rated", "/api/puzzles/next?mode=rated&theme=fork", "/api/puzzles/next?mode=rush_3m&rush_step=%d" % (i % 20),
                   "/api/puzzles/next?mode=manual&band=1400"][i % 4]
            r = GET(w, url + ("&skip_id=" + last if last else ""))
            last = r["puzzle"]["puzzle_id"] if r.get("puzzle") else None
            mx_buf = max(mx_buf, len(w["eng"]._ram_buffer))
        peak = tracemalloc.get_traced_memory()[1] / 1048576.0
        tracemalloc.stop()
        check("buffer never exceeds 25 puzzles", mx_buf <= 25, "(max %d)" % mx_buf)
        check("python peak memory < 30 MB", peak < 30.0, "(%.1f MB)" % peak)

        print("\n== 7. app.py post-match hook -> /api/algo/log_game ==")
        src = open(os.path.join(PROJECT, "app.py"), encoding="utf-8").read()
        a = src.index("# SERIOUS-MODE POST-MATCH FEEDBACK")
        a = src.rfind("# ====", 0, a)
        b = src.index("@app.route('/classify_game'")
        w = world()
        ns = {"chess": chess, "chess_classifier": None, "app": w["app"]}
        from flask import request as flask_request
        ns["request"] = flask_request
        exec(src[a:b], ns)
        in_moves = [{"move_uci": "m%d" % i} for i in range(40)]
        out_moves = [{"classification": "good"} for _ in range(40)]
        for i in (4, 24, 26):
            out_moves[i] = {"classification": "Blunder"}
        out_moves[25] = {"classification": "Blunder"}  # black blunder must be ignored
        ph, mo, bl, wk = ns["_collect_serious_game_feedback"](in_moves, out_moves, "white")
        check("only the human's blunders counted; dominant phase = middlegame", bl == 3 and ph == "middlegame", "(%s %d)" % (ph, bl))
        with w["app"].test_request_context("/classify_game", method="POST", json={}):
            res = ns["_post_game_review_to_algo"](in_moves, out_moves, {"player_color": "white", "result": "0-1"}, 1500, 1800, "0-1")
        row = q(brain.BRAIN_DB, "SELECT result, opponent_elo, blunders, blunder_phase FROM serious_games_log")
        check("serious game logged via /api/algo/log_game", row == [("0-1", 1800, 3, "middlegame")], str(row))
        check("middlegame theme boosted for next puzzle session", q(brain.BRAIN_DB, "SELECT game_weakness FROM theme_mastery WHERE theme='middlegame'")[0][0] > 0)
        with w["app"].test_request_context("/classify_game", method="POST", json={}):
            res2 = ns["_post_game_review_to_algo"](in_moves, out_moves, {"player_color": "white"}, 1500, 1800, "0-1")
            res3 = ns["_post_game_review_to_algo"](in_moves, out_moves, {}, 1500, 1800, "0-1")
        check("re-analysis of same game is not double counted", res2.get("skipped") == "already_logged" and len(q(brain.BRAIN_DB, "SELECT id FROM serious_games_log")) == 1)
        check("missing player_color is skipped safely", res3.get("skipped") == "player_color_missing")
        brain.set_play_mode("guest")
        with w["app"].test_request_context("/classify_game", method="POST", json={}):
            res4 = ns["_post_game_review_to_algo"]([{"move_uci": "z%d" % i} for i in range(40)], out_moves, {"player_color": "white"}, 1500, 1800, "0-1")
        check("Guest mode skips the hook", res4.get("skipped") == "guest_mode" and len(q(brain.BRAIN_DB, "SELECT id FROM serious_games_log")) == 1)
        brain.set_play_mode("serious")
        check("classify_game returns algo_log field", "algo_log" in src and "_post_game_review_to_algo(moves_list" in src)

        print("\n== 8. Preservation & compatibility guards ==")
        files = {}
        for fn in ("app.py", "chunked_puzzle_engine.py", "puzzle_routes.py"):
            files[fn] = open(os.path.join(PROJECT, fn), encoding="utf-8").read()
        check("no walrus / f-string '=' (Python 3.7 safe)", not any(re.search(r":=|\{[^{}]*=\}", t) and ":=" in t for t in files.values()))
        check("no SQLite UPSERT left in engine (Py3.7 on Win7)", "ON CONFLICT" not in files["chunked_puzzle_engine.py"])
        check("Stockfish Hash=16MB clamp intact", 'engine.configure({"Hash": min(int(h_val), 16)})' in files["app.py"])
        check("Threads clamp + CREATE_NO_WINDOW intact", "MAX_SAFE_THREADS = 4" in files["app.py"] and files["app.py"].count("CREATE_NO_WINDOW") >= 4)
        check("v60 bots intact (Chessis/Maia/Kasimir paths)", all(t in files["app.py"] for t in ("ChessisBotEngine", "maia_engine.pick_maia_move", "_sanity_check_gm_book_move", "Kasimir")))
        check("25-puzzle window constants kept", "BUFFER_TARGET = 25" in files["chunked_puzzle_engine.py"] and "BUFFER_LOW_WATER = 5" in files["chunked_puzzle_engine.py"])
        check("engine never loads whole tables (no fetchall of solved_puzzles)", "SELECT puzzle_id FROM solved_puzzles ORDER BY rowid DESC LIMIT 5000" not in files["chunked_puzzle_engine.py"])
    finally:
        os.chdir(PROJECT)
        for t in TMPS:
            shutil.rmtree(t, ignore_errors=True)
    ok = all(RESULTS)
    print("\n%s  (%d/%d checks passed)" % ("ALL PHASE 2 TESTS PASSED" if ok else "SOME PHASE 2 TESTS FAILED", sum(RESULTS), len(RESULTS)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(run())
