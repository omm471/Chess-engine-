# -*- coding: utf-8 -*-
import os
import sys
from flask import Blueprint, jsonify, request, render_template
from chunked_puzzle_engine import ChunkedPuzzleEngine, STORE_CATALOG, TRACKS

def _app_base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.abspath(os.path.dirname(__file__))

puzzle_bp = Blueprint("puzzles", __name__)
engine = ChunkedPuzzleEngine(app_root=_app_base_dir())


@puzzle_bp.route("/puzzles")
def puzzles_page():
    return render_template("puzzles.html")


@puzzle_bp.route("/api/puzzles/dashboard")
def api_dashboard():
    return jsonify({
        "profile": engine.get_profile(),
        "source": engine.resolve_puzzle_source(),
        "tracks": TRACKS,
        "store": STORE_CATALOG,
        "leaderboard": engine.get_leaderboard("global", "puzzle_elo"),
    })


@puzzle_bp.route("/api/puzzles/config", methods=["POST"])
def api_config():
    d = request.get_json(force=True)
    if "rating" in d:
        prof = engine.set_target_rating(int(d["rating"]))
        return jsonify({"ok": True, "profile": prof})
    if "bundle_path" in d:
        return jsonify(engine.set_bundle_path(d["bundle_path"]))
    return jsonify({"ok": False, "error": "Invalid config"})


@puzzle_bp.route("/api/puzzles/next")
def api_next():
    mode = request.args.get("mode", "rated")
    track = request.args.get("track") or None
    theme = request.args.get("theme") or None
    rush_step = int(request.args.get("rush_step", 0))
    p = engine.get_next_puzzle(mode=mode, track=track, theme=theme, rush_step=rush_step)
    return jsonify({"ok": bool(p), "puzzle": p, "profile": engine.get_profile()})


@puzzle_bp.route("/api/puzzles/validate", methods=["POST"])
def api_validate():
    d = request.get_json(force=True)
    res = engine.validate_move(
        puzzle_id=d["puzzle_id"],
        step_index=int(d["step_index"]),
        move_uci=d["move_uci"],
        mode=d.get("mode", "rated"),
        used_hint=bool(d.get("used_hint", False)),
        first_attempt=bool(d.get("first_attempt", True)),
    )
    return jsonify(res)


@puzzle_bp.route("/api/puzzles/hint", methods=["POST"])
def api_hint():
    d = request.get_json(force=True)
    return jsonify(engine.get_hint(d["puzzle_id"], int(d["step_index"]), int(d.get("level", 1))))


@puzzle_bp.route("/api/puzzles/skip", methods=["POST"])
def api_skip():
    d = request.get_json(force=True)
    return jsonify(engine.skip_puzzle(d["puzzle_id"]))


@puzzle_bp.route("/api/puzzles/rush/finish", methods=["POST"])
def api_rush_finish():
    d = request.get_json(force=True)
    prof = engine.record_rush_score(d.get("mode", "rush_3m"), int(d.get("score", 0)))
    return jsonify({"ok": True, "profile": prof})


@puzzle_bp.route("/api/puzzles/store/buy", methods=["POST"])
def api_store_buy():
    d = request.get_json(force=True)
    return jsonify(engine.buy_or_equip_item(d["item_id"]))


@puzzle_bp.route("/api/puzzles/leaderboard")
def api_leaderboard():
    scope = request.args.get("scope", "global")
    sort_by = request.args.get("sort_by", "puzzle_elo")
    return jsonify({"entries": engine.get_leaderboard(scope, sort_by)})
