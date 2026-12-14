import os, json, math, random, glob
from flask import request, jsonify

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUZZLES_DB_DIR = os.path.join(BASE_DIR, "puzzles_db")
PROFILE_PATH = os.path.join(BASE_DIR, "user_puzzle_profile.json")

TIERS = {
    "beginner":     {"label": "Beginner",     "min": 400,  "max": 1000},
    "intermediate": {"label": "Intermediate", "min": 1000, "max": 1500},
    "advanced":     {"label": "Advanced",     "min": 1500, "max": 1900},
    "master":       {"label": "Master",       "min": 1900, "max": 2300},
    "grandmaster":  {"label": "Grandmaster",  "min": 2300, "max": 3200},
}

THEMES = ["mate_in_1_2", "tactics_forks_pins", "endgames", "mixed"]

SAMPLE_PUZZLES = [
    {"id": "beg_001", "fen": "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4", "moves": ["h5f7"], "rating": 750, "theme": "mate_in_1_2"},
    {"id": "int_001", "fen": "r2qkb1r/pp2pppp/2n2n2/3p1b2/3P4/2N1PN2/PP3PPP/R1BQKB1R w KQkq - 2 6", "moves": ["f1b5", "a7a6", "b5c6"], "rating": 1250, "theme": "tactics_forks_pins"},
    {"id": "adv_001", "fen": "2rr3k/pp3pp1/1b2p2p/3nP3/3N1P2/P1R3P1/1P4BP/2R3K1 w - - 0 22", "moves": ["c3c8", "d8c8", "c1c8"], "rating": 1680, "theme": "tactics_forks_pins"},
    {"id": "mst_001", "fen": "r4rk1/1pp1qppp/p1np1n2/4p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10", "moves": ["c3d5", "f6d5", "g5e7"], "rating": 2080, "theme": "tactics_forks_pins"},
    {"id": "gm_001",  "fen": "3r2k1/p4ppp/1p2p3/4P3/2P2P2/1P2K1P1/P6P/3R4 w - - 0 25", "moves": ["d1d8"], "rating": 2450, "theme": "endgames"},
]

def ensure_hierarchy():
    for tier in TIERS:
        for theme in THEMES:
            os.makedirs(os.path.join(PUZZLES_DB_DIR, tier, theme), exist_ok=True)
    # Seed starter chunk if empty so UI always works out-of-the-box
    for p in SAMPLE_PUZZLES:
        t = rating_to_tier(p["rating"])
        cfile = os.path.join(PUZZLES_DB_DIR, t, p["theme"], "chunk_001.jsonl")
        if not os.path.exists(cfile):
            with open(cfile, "w", encoding="utf-8") as f:
                f.write(json.dumps(p) + "\n")

def rating_to_tier(rating):
    r = int(rating or 1200)
    if r < 1000: return "beginner"
    if r < 1500: return "intermediate"
    if r < 1900: return "advanced"
    if r < 2300: return "master"
    return "grandmaster"

def load_profile():
    if os.path.exists(PROFILE_PATH):
        try:
            with open(PROFILE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"elo": 1200, "solved": 0, "failed": 0, "streak": 0}

def save_profile(prof):
    try:
        with open(PROFILE_PATH, "w", encoding="utf-8") as f:
            json.dump(prof, f, indent=2)
    except Exception:
        pass

def calculate_puzzle_elo(user_elo, puzzle_elo, solved, k_factor=24):
    expected = 1.0 / (1.0 + (10.0 ** ((puzzle_elo - user_elo) / 400.0)))
    actual = 1.0 if solved else 0.0
    delta = round(k_factor * (actual - expected))
    if solved and delta < 1:
        delta = 1
    elif (not solved) and delta > -1:
        delta = -1
    new_elo = max(400, int(user_elo + delta))
    return new_elo, int(delta)

def pick_puzzle_from_chunks(tier=None, target_elo=None):
    ensure_hierarchy()
    chosen_tier = tier if tier in TIERS else rating_to_tier(target_elo or 1200)
    pattern = os.path.join(PUZZLES_DB_DIR, chosen_tier, "*", "chunk_*.jsonl")
    files = glob.glob(pattern)
    if not files:
        files = glob.glob(os.path.join(PUZZLES_DB_DIR, "*", "*", "chunk_*.jsonl"))
    if not files:
        return random.choice(SAMPLE_PUZZLES)
    chosen_file = random.choice(files)
    candidates = []
    with open(chosen_file, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                candidates.append(obj)
            except Exception:
                continue
    if not candidates:
        return random.choice(SAMPLE_PUZZLES)
    if target_elo and tier is None:
        near = [c for c in candidates if abs(int(c.get("rating", target_elo)) - target_elo) <= 150]
        if near:
            return random.choice(near)
    return random.choice(candidates)

def split_bundle_into_chunks(source_path, chunk_size=500):
    """Stream-splits huge puzzle JSONL/CSV bundles into hierarchical tier/theme subfolders using <5MB RAM."""
    ensure_hierarchy()
    buffers = {}
    counts = {}
    total = 0
    with open(source_path, "r", encoding="utf-8", errors="ignore") as src:
        for raw in src:
            raw = raw.strip()
            if not raw or raw.startswith("PuzzleId"):
                continue
            try:
                if raw.startswith("{"):
                    item = json.loads(raw)
                else:
                    parts = raw.split(",")
                    if len(parts) < 4:
                        continue
                    item = {
                        "id": parts[0],
                        "fen": parts[1],
                        "moves": parts[2].split(),
                        "rating": int(parts[3]),
                        "theme": parts[7].split()[0] if len(parts) > 7 and parts[7] else "mixed"
                    }
                r = int(item.get("rating", 1200))
                tier = rating_to_tier(r)
                raw_theme = str(item.get("theme", "mixed")).lower()
                if "mate" in raw_theme:
                    theme = "mate_in_1_2"
                elif any(k in raw_theme for k in ("fork", "pin", "skewer", "discovered")):
                    theme = "tactics_forks_pins"
                elif "endgame" in raw_theme:
                    theme = "endgames"
                else:
                    theme = "mixed"
                key = (tier, theme)
                buffers.setdefault(key, []).append(json.dumps(item))
                total += 1
                if len(buffers[key]) >= chunk_size:
                    counts[key] = counts.get(key, 0) + 1
                    out_p = os.path.join(PUZZLES_DB_DIR, tier, theme, f"chunk_{counts[key]:04d}.jsonl")
                    with open(out_p, "w", encoding="utf-8") as out_f:
                        out_f.write("\n".join(buffers[key]) + "\n")
                    buffers[key] = []
            except Exception:
                continue
    for key, lines in buffers.items():
        if lines:
            counts[key] = counts.get(key, 0) + 1
            tier, theme = key
            out_p = os.path.join(PUZZLES_DB_DIR, tier, theme, f"chunk_{counts[key]:04d}.jsonl")
            with open(out_p, "w", encoding="utf-8") as out_f:
                out_f.write("\n".join(lines) + "\n")
    return total

def register_hierarchical_puzzle_routes(app):
    ensure_hierarchy()

    @app.route("/api/puzzles/smart_next", methods=["GET"])
    def api_puzzles_smart_next():
        mode = request.args.get("mode", "auto").lower()
        tier = request.args.get("tier", "intermediate").lower()
        prof = load_profile()
        if mode == "manual":
            p = pick_puzzle_from_chunks(tier=tier, target_elo=None)
        else:
            p = pick_puzzle_from_chunks(tier=None, target_elo=prof.get("elo", 1200))
        return jsonify({
            "ok": True,
            "mode": mode,
            "tier": tier if mode == "manual" else rating_to_tier(prof.get("elo", 1200)),
            "profile": prof,
            "puzzle": p
        })

    @app.route("/api/puzzles/calculate_elo", methods=["POST"])
    def api_puzzles_calculate_elo():
        data = request.get_json(silent=True) or {}
        solved = bool(data.get("solved", False))
        puzzle_elo = int(data.get("puzzle_rating", 1200))
        mode = str(data.get("mode", "auto")).lower()
        prof = load_profile()
        if mode == "manual":
            return jsonify({"ok": True, "rated": False, "delta": 0, "profile": prof})
        old_elo = int(prof.get("elo", 1200))
        new_elo, delta = calculate_puzzle_elo(old_elo, puzzle_elo, solved)
        prof["elo"] = new_elo
        if solved:
            prof["solved"] = prof.get("solved", 0) + 1
            prof["streak"] = prof.get("streak", 0) + 1
        else:
            prof["failed"] = prof.get("failed", 0) + 1
            prof["streak"] = 0
        save_profile(prof)
        return jsonify({
            "ok": True,
            "rated": True,
            "old_elo": old_elo,
            "new_elo": new_elo,
            "delta": delta,
            "tier": rating_to_tier(new_elo),
            "profile": prof
        })

if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 3 and sys.argv[1] == "--split":
        n = split_bundle_into_chunks(sys.argv[2])
        print(f"Split {n} puzzles into hierarchical chunks inside {PUZZLES_DB_DIR}")
    else:
        ensure_hierarchy()
        print("Hierarchical puzzle folders initialized:", PUZZLES_DB_DIR)
