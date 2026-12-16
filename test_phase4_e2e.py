# -*- coding: utf-8 -*-
"""Johnny Chess Phase 4 End-to-End Real-World Integration & Guest Audit (temp DBs only)."""
import os, sys, shutil, sqlite3, tempfile
import chess
from flask import Flask

PROJECT = os.getcwd()
sys.path.insert(0, PROJECT)

import adaptive_chess_algorithm as brain
import puzzle_progress_and_elo as prog
import chess_classifier as clf
import opening_academy as oa

RESULTS = []
def check(name, cond, info=""):
    RESULTS.append(bool(cond))
    print("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, info))

def dump_tables(db_path):
    c = sqlite3.connect(db_path)
    out = {}
    for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
        out[t] = c.execute("SELECT * FROM [%s]" % t).fetchall()
    c.close()
    return out

def run():
    tmp = tempfile.mkdtemp(prefix="johnny_p4_")
    try:
        # Isolate Brain, Tracker & Opening Academy DBs
        brain.BRAIN_DB = os.path.join(tmp, "brain.db"); brain._READY["path"] = None
        prog.TRACKER_DB = os.path.join(tmp, "tracker.db"); prog._READY["path"] = None
        oa.DB_PATH = os.path.join(tmp, "oa.db")

        brain._init_brain()
        prog._init_db()
        oa.init_opening_academy_db(force_reseed=False)

        app = Flask(__name__)
        brain.register_adaptive_algorithm_routes(app)
        prog.register_progress_and_elo_hooks(app)
        oa.register_opening_academy(app)

        # Load real _collect_serious_game_feedback + _post_game_review_to_algo from app.py
        src = open(os.path.join(PROJECT, "app.py"), encoding="utf-8").read()
        a = src.index("# SERIOUS-MODE POST-MATCH FEEDBACK")
        a = src.rfind("# ====", 0, a)
        b = src.index("@app.route('/classify_game'")
        from datetime import datetime as _dt
        ns = {"chess": chess, "chess_classifier": clf, "app": app, "datetime": _dt}
        from flask import request as flask_request
        ns["request"] = flask_request
        exec(src[a:b], ns)

        print("\n== 1. Real chess_classifier.classify_full_game -> /api/algo/log_game ==")
        # Real game where White plays a blunder in middlegame missing a winning tactic
        b_sim = chess.Board()
        real_moves = []
        seq = [
            ("e4", 20, 20, "e2e4"), ("e5", 20, 20, "e7e5"),
            ("Nf3", 20, 20, "g1f3"), ("Nc6", 20, 20, "b8c6"),
            ("Bc4", 20, 20, "f1c4"), ("Nf6", 20, 20, "g8f6"),
            ("d3", 20, 20, "d2d3"), ("Bc5", 20, 20, "f8c5"),
            ("O-O", 20, 20, "e1g1"), ("d6", 20, 20, "d7d6"),
            ("Nc3", 20, 20, "b1c3"), ("O-O", 20, 20, "e8g8"),
            ("a3", 300, -350, "c3d5"), ("a6", -350, -350, "a7a6"),
            ("h3", 250, -400, "c1g5"), ("h6", -400, -400, "h7h6"),
            ("b4", 200, -450, "f3g5"), ("Ba7", -450, -450, "c5a7"),
        ]
        for san, cpb, cpa, best_u in seq:
            mv = b_sim.parse_san(san)
            real_moves.append({
                "fen_before": b_sim.fen(), "move_uci": mv.uci(),
                "cp_before": cpb, "cp_after": cpa, "best_uci": best_u
            })
            b_sim.push(mv)

        full_cls = clf.classify_full_game(real_moves, None, 1200)
        out_moves = full_cls["moves"]
        bl_keys = [m["key"] for m in out_moves if m["key"] == "blunder"]
        check("real chess_classifier detected White blunders", len(bl_keys) >= 2, "count=%d" % len(bl_keys))

        ph, mo, bl, wk = ns["_collect_serious_game_feedback"](real_moves, out_moves, "white")
        check("app.py parser reads real chess_classifier output (key/label)", bl >= 2, "blunders=%d phase=%s motifs=%s" % (bl, ph, mo))

        with app.test_request_context("/classify_game", method="POST", json={}):
            algo_res = ns["_post_game_review_to_algo"](real_moves, out_moves, {"player_color": "white", "result": "0-1"}, 1200, 1500, "0-1")
        check("serious game logged cleanly via in-process hook", algo_res.get("ok") is True and not algo_res.get("skipped"), str(algo_res))

        c_b = sqlite3.connect(brain.BRAIN_DB)
        gw_rows = c_b.execute("SELECT theme, game_weakness FROM theme_mastery WHERE game_weakness > 0").fetchall()
        c_b.close()
        check("game_weakness boosted in theme_mastery", len(gw_rows) >= 1, str(gw_rows))

        plan = brain.recommend_next_puzzle_plan(1200, rd=100.0)
        check("next Auto plan reflects weakness/mastery cleanly", plan.get("bucket") in ("weakness", "band_mastery", "review", "boss"), plan.get("why_picked", ""))


        # Verify real /classify_game HTTP route returns 200 (catches signature mismatch)
        import app as real_app_mod
        real_app_mod.chess_classifier = clf
        rc = real_app_mod.app.test_client()
        http_r = rc.post("/classify_game", json={"moves": real_moves, "player_elo": 1200, "white_elo": 1200, "black_elo": 1500, "result": "0-1", "player_color": "white", "log_serious": 0})
        check("real HTTP POST /classify_game returns 200 OK", http_r.status_code == 200 and (http_r.get_json() or {}).get("status") == "ok", "status=%s" % http_r.status_code)


        # Verify Game Blunders folder save & solve persistence
        folders = brain.get_game_blunder_folders()
        check("Game Blunders folder created for Serious game", len(folders) >= 1 and folders[0]["total"] >= 1, "folders=%d" % len(folders))
        if folders and folders[0]["items"]:
            bid = folders[0]["items"][0]["id"]
            brain.mark_game_blunder_solved(bid)
            folders2 = brain.get_game_blunder_folders()
            check("Game Blunder mark_solved updates fixed count", folders2[0]["solved"] == 1, "solved=%d" % folders2[0]["solved"])


        # Verify real-time wrong-move refutation + best-move coach explanation
        import engine_reasoning_connector as erc
        ex_res = erc.explain_blunder_attempt(
            "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 2 3",
            tried_uci="f3e5", best_uci="c2c3"
        )
        check("explain_blunder_attempt explains why tried move fails + why best works",
              ex_res.get("ok") is True and bool(ex_res.get("why_tried_wrong")) and bool(ex_res.get("why_best_right")),
              ex_res.get("why_tried_wrong", "")[:60])

        print("\n== 2. Full Guest Mode Zero-Write Audit (Brain + Tracker + Opening Academy) ==")
        brain.set_play_mode("guest")
        client = app.test_client()
        snap_before = (dump_tables(brain.BRAIN_DB), dump_tables(prog.TRACKER_DB), dump_tables(oa.DB_PATH))

        r1 = client.post("/api/openings/drill/result", json={"line_id": "beg_italian_main", "correct": True, "mistakes": 0}).get_json()
        r2 = client.post("/api/openings/sync_game", json={"eco": "C50", "opening_name": "Italian Game", "result": "win"}).get_json()
        r3 = client.post("/api/openings/review/flag_mistake", json={"line_id": "beg_italian_main", "is_eco": False}).get_json()
        r4 = client.post("/api/openings/exam/submit", json={"tier": "beginner", "total_questions": 10, "correct_count": 8}).get_json()
        with app.test_request_context("/classify_game", method="POST", json={}):
            r5 = ns["_post_game_review_to_algo"](real_moves, out_moves, {"player_color": "white"}, 1200, 1500, "0-1")

        snap_after = (dump_tables(brain.BRAIN_DB), dump_tables(prog.TRACKER_DB), dump_tables(oa.DB_PATH))
        check("Opening Academy 4 write routes return guest_mode=True", all(x.get("guest_mode") for x in (r1, r2, r3, r4)))
        check("Game Report hook skips in Guest Mode", r5.get("skipped") == "guest_mode")
        check("ALL 3 SQLite DBs (Brain, Tracker, Opening Academy) 100% untouched", snap_before == snap_after)
        brain.set_play_mode("serious")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    ok = all(RESULTS)
    print("\n%s (%d/%d checks passed)" % ("ALL PHASE 4 E2E TESTS PASSED" if ok else "PHASE 4 E2E FAILURES", sum(RESULTS), len(RESULTS)))
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(run())
