# -*- coding: utf-8 -*-
"""
Johnny Chess - THE BRAIN (v7 / Phase 1)
Pure Python 3.7+ (stdlib + sqlite3 + math). No numpy / pandas / scipy.

Contains:
  * Glicko-2 rating engine (Illinois convergence, idle-time RD expansion)
  * Hint-damped scoring (anti-inflation)
  * SM-2 / Woodpecker spaced repetition (review_queue) + slow-solve detection
  * Per-theme EWMA mastery profiling + game-weakness feedback
  * Tilt / Flow session-state detection
  * 4-bucket recommender: recommend_next_puzzle_plan()
  * Strict Serious / Guest isolation (Guest = zero data writes)

Puzzle rating here is NEVER written to any Main Game Elo store.
"""
import os, sqlite3, threading, time, math, json, random

try:
    from flask import request, jsonify
except ImportError:  # allows py_compile / unit tests without Flask installed
    request = None
    jsonify = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BRAIN_DB = os.path.join(BASE_DIR, "adaptive_player_brain.db")
_LOCK = threading.RLock()
_READY = {"path": None}

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------
GLICKO_DEFAULT_RATING = 400.0
RD_DEFAULT = 115.0
RD_MIN = 45.0
RD_MAX = 350.0
VOL_DEFAULT = 0.06
VOL_MIN = 0.01
VOL_MAX = 0.20
TAU_DEFAULT = 0.5
PUZZLE_RD = 75.0
GLICKO_SCALE = 173.7178
RATING_FLOOR = 400.0
RATING_CEIL = 3500.0
PROVISIONAL_RD = 95.0

HINT_SCORES = {0: 1.0, 1: 0.65, 2: 0.35}  # hint 3 => unrated

REVIEW_LADDER = [600, 86400, 259200, 604800, 1814400]  # 10m, 1d, 3d, 7d, 21d -> mastered
FIRST_INTERVAL = {"failed": 0, "hint3": 0, "hint2": 60, "slow_solve": 300}
SLOW_FACTOR = 1.8

SESSION_GAP_SEC = 7200
OFFSET_MIN = -220
OFFSET_MAX = 220
EWMA_ALPHA = 0.10  # ~ last 20 attempts dominate

MIX_PATTERN = ["weakness", "review", "weakness", "band_mastery", "weakness",
               "boss", "weakness", "review", "band_mastery", "weakness"]
MIX_WEIGHTS = {"review": 0.20, "weakness": 0.50, "band_mastery": 0.20, "boss": 0.10}

_TRACK_RANGES = [
    ("beginner", 400, 999), ("intermediate", 1000, 1599), ("advanced", 1600, 2199),
    ("master", 2200, 2399), ("grandmaster", 2400, 4000),
]

THEME_LABELS = {
    "mateIn1": "Mate in 1",
    "mateIn2": "Mate in 2",
    "mateIn3": "Mate in 3+",
    "mateIn4": "Mate in 4+",
    "mateIn5": "Mate in 5+",
    "backRankMate": "Back-Rank Mate",
    "smotheredMate": "Smothered Mate",
    "fork": "Fork Tactics",
    "pin": "Pin & Skewer",
    "skewer": "Skewer",
    "sacrifice": "Sacrifice",
    "endgame": "Endgame",
    "rookEndgame": "Rook Endgame",
    "pawnEndgame": "Pawn Endgame",
    "queenEndgame": "Queen Endgame",
    "bishopEndgame": "Bishop Endgame",
    "knightEndgame": "Knight Endgame",
    "discoveredAttack": "Discovered Attack",
    "deflection": "Deflection",
    "attraction": "Attraction",
    "hangingPiece": "Hanging Piece",
    "trappedPiece": "Trapped Piece",
    "xRayAttack": "X-Ray Attack",
    "zugzwang": "Zugzwang",
    "quietMove": "Quiet Move",
    "interference": "Interference",
    "clearance": "Clearance",
    "intermezzo": "Intermezzo",
    "exposedKing": "Exposed King",
    "kingsideAttack": "Kingside Attack",
    "queensideAttack": "Queenside Attack",
    "promotion": "Promotion",
    "defensiveMove": "Defensive Move",
    "crushing": "Crushing Attack",
    "advantage": "Positional Advantage",
    "equality": "Equality",
    "middlegame": "Middlegame Tactics",
    "opening": "Opening Traps",
    "general": "General Tactics",
}

# Length / source tags carry no tactical meaning -> never profiled
_META_THEMES = set(["short", "long", "veryLong", "oneMove", "master",
                    "masterVsMaster", "superGM"])
_META_LOWER = set(x.lower() for x in _META_THEMES)

PHASE_THEMES = {
    "opening": ["opening"],
    "middlegame": ["middlegame"],
    "endgame": ["endgame"],
}


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------


def _now():
    return int(time.time())


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def expected_solve_sec(puzzle_rating):
    """Band pattern-recognition benchmark in seconds."""
    try:
        r = float(puzzle_rating)
    except Exception:
        r = 1200.0
    return max(12.0, 10.0 + (r - 600.0) * 0.035)


def track_for_rating(rating):
    try:
        r = int(rating)
    except Exception:
        r = 1200
    for key, lo, hi in _TRACK_RANGES:
        if lo <= r <= hi:
            return key
    return "grandmaster" if r >= 2400 else "beginner"


def band_for_rating(rating):
    try:
        r = int(rating)
    except Exception:
        r = 1200
    return max(400, min(2900, (r // 100) * 100))


# --------------------------------------------------------------------------
# GLICKO-2 (pure python)
# --------------------------------------------------------------------------
def _g(phi):
    return 1.0 / math.sqrt(1.0 + 3.0 * phi * phi / (math.pi ** 2))


def _E(mu, mu_j, phi_j):
    return 1.0 / (1.0 + math.exp(-_g(phi_j) * (mu - mu_j)))


def expand_rd(rd, vol, idle_days):
    """Time-based RD growth: phi* = sqrt(phi^2 + sigma^2 * periods), 1 period = 1 day."""
    rd = _clamp(float(rd), RD_MIN, RD_MAX)
    try:
        days = float(idle_days)
    except Exception:
        days = 0.0
    if days <= 0:
        return rd
    days = min(days, 365.0)
    phi = rd / GLICKO_SCALE
    phi = math.sqrt(phi * phi + float(vol) * float(vol) * days)
    return _clamp(phi * GLICKO_SCALE, RD_MIN, RD_MAX)


def glicko2_update(rating, rd, vol, results, tau=TAU_DEFAULT, eps=1e-6):
    """
    results: list of (opp_rating, opp_rd, score) with score in [0, 1].
    Returns (new_rating, new_rd, new_vol). Illinois-algorithm volatility solve.
    """
    mu = (rating - 1500.0) / GLICKO_SCALE
    phi = _clamp(rd, RD_MIN, RD_MAX) / GLICKO_SCALE
    vol = _clamp(vol, VOL_MIN, VOL_MAX)

    if not results:
        phi_star = math.sqrt(phi * phi + vol * vol)
        return rating, _clamp(phi_star * GLICKO_SCALE, RD_MIN, RD_MAX), vol

    v_inv = 0.0
    delta_sum = 0.0
    for (r_j, rd_j, s) in results:
        mu_j = (r_j - 1500.0) / GLICKO_SCALE
        phi_j = rd_j / GLICKO_SCALE
        gj = _g(phi_j)
        ej = _E(mu, mu_j, phi_j)
        v_inv += gj * gj * ej * (1.0 - ej)
        delta_sum += gj * (s - ej)
    v = 1.0 / v_inv
    delta = v * delta_sum

    a = math.log(vol * vol)
    phi2 = phi * phi
    tau2 = tau * tau

    def f(x):
        ex = math.exp(x)
        num = ex * (delta * delta - phi2 - v - ex)
        den = 2.0 * (phi2 + v + ex) ** 2
        return num / den - (x - a) / tau2

    A = a
    if delta * delta > phi2 + v:
        B = math.log(delta * delta - phi2 - v)
    else:
        k = 1
        while f(a - k * tau) < 0 and k < 100:
            k += 1
        B = a - k * tau
    fA = f(A)
    fB = f(B)
    it = 0
    while abs(B - A) > eps and it < 100:
        if fB == fA:
            break
        C = A + (A - B) * fA / (fB - fA)
        fC = f(C)
        if fC * fB <= 0:
            A = B
            fA = fB
        else:
            fA = fA / 2.0
        B = C
        fB = fC
        it += 1

    new_vol = _clamp(math.exp(A / 2.0), VOL_MIN, VOL_MAX)
    phi_star = math.sqrt(phi2 + new_vol * new_vol)
    phi_new = 1.0 / math.sqrt(1.0 / (phi_star * phi_star) + 1.0 / v)
    mu_new = mu + phi_new * phi_new * delta_sum
    return (GLICKO_SCALE * mu_new + 1500.0,
            _clamp(phi_new * GLICKO_SCALE, RD_MIN, RD_MAX),
            new_vol)


def hint_score(solved, hint_count):
    """Hint-damped Glicko score. None => unrated (Hint 3 full arrow reveal)."""
    if not solved:
        return 0.0
    h = max(0, int(hint_count or 0))
    if h >= 3:
        return None
    return HINT_SCORES.get(h, 0.35)


def rate_puzzle_attempt(rating, rd, vol, solved, hint_count, puzzle_rating,
                        tau=TAU_DEFAULT, last_rated_ts=0, now=None):
    """
    Pure function. Applies idle RD expansion, hint-damped scoring and Glicko-2.
    Returns dict: rating, rd, vol, delta, score, unrated, expected.
    """
    now = int(now if now is not None else _now())
    rating = float(rating)
    idle_days = 0.0
    if last_rated_ts and last_rated_ts > 0:
        idle_days = max(0.0, (now - int(last_rated_ts)) / 86400.0)
    rd_eff = expand_rd(rd, vol, idle_days)
    try:
        p_rating = float(puzzle_rating)
    except Exception:
        p_rating = 1200.0
    mu = (rating - 1500.0) / GLICKO_SCALE
    expected = _E(mu, (p_rating - 1500.0) / GLICKO_SCALE, PUZZLE_RD / GLICKO_SCALE)

    score = hint_score(solved, hint_count)
    if score is None:
        return {"rating": rating, "rd": float(rd), "vol": float(vol), "delta": 0,
                "score": None, "unrated": True, "expected": expected}

    new_r, new_rd, new_vol = glicko2_update(rating, rd_eff, vol,
                                            [(p_rating, PUZZLE_RD, score)], tau)
    h = int(hint_count or 0)
    if solved and new_r < rating:
        new_r = rating                      # never punish a solve
    if solved and h == 0 and new_r < rating + 1.0:
        new_r = rating + 1.0                # a clean solve always gains
    if (not solved) and new_r > rating - 1.0:
        new_r = rating - 1.0                # a real fail always costs
    max_step = 28.0 if rd_eff >= PROVISIONAL_RD else 18.0
    raw_diff = new_r - rating
    if raw_diff > max_step:
        new_r = rating + max_step
    elif raw_diff < -max_step:
        new_r = rating - max_step
    new_r = _clamp(new_r, RATING_FLOOR, RATING_CEIL)
    delta = int(round(new_r)) - int(round(rating))
    return {"rating": new_r, "rd": new_rd, "vol": new_vol, "delta": delta,
            "score": score, "unrated": False, "expected": expected}


# --------------------------------------------------------------------------
# SQLite schema + safe migrations
# --------------------------------------------------------------------------
_WAL_DONE = {}


def _connect():  # JC_P4_PHASE4: busy_timeout + WAL (once) + light cache
    conn = sqlite3.connect(BRAIN_DB, timeout=10.0)
    try:
        conn.execute("PRAGMA busy_timeout=8000")
        if BRAIN_DB not in _WAL_DONE:
            _r = conn.execute("PRAGMA journal_mode=WAL").fetchone()
            _WAL_DONE[BRAIN_DB] = bool(_r and str(_r[0]).lower() == "wal")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA cache_size=-1024")
    except Exception:
        pass
    return conn


def _has_col(cur, table, col):
    cur.execute("PRAGMA table_info(%s)" % table)
    return col in [c[1] for c in cur.fetchall()]


def _add_col(cur, table, col, decl):
    if _has_col(cur, table, col):
        return False
    cur.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, col, decl))
    return True


def _init_brain():
    if _READY["path"] == BRAIN_DB and os.path.isfile(BRAIN_DB):
        return
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS algo_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    play_mode TEXT NOT NULL DEFAULT 'serious',
                    win_streak INTEGER NOT NULL DEFAULT 0,
                    loss_streak INTEGER NOT NULL DEFAULT 0,
                    adaptive_offset INTEGER NOT NULL DEFAULT 0,
                    total_serious_games INTEGER NOT NULL DEFAULT 0,
                    updated_at INTEGER NOT NULL DEFAULT 0
                )
            """)
            cur.execute("INSERT OR IGNORE INTO algo_state (id, play_mode) VALUES (1, 'serious')")
            _add_col(cur, "algo_state", "fast_streak", "INTEGER NOT NULL DEFAULT 0")
            _add_col(cur, "algo_state", "tilt_state", "TEXT NOT NULL DEFAULT 'normal'")
            _add_col(cur, "algo_state", "last_event_ts", "INTEGER NOT NULL DEFAULT 0")
            _add_col(cur, "algo_state", "mix_counter", "INTEGER NOT NULL DEFAULT 0")
            _add_col(cur, "algo_state", "recent_json", "TEXT NOT NULL DEFAULT '[]'")

            cur.execute("""
                CREATE TABLE IF NOT EXISTS theme_mastery (
                    theme TEXT PRIMARY KEY,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    solved INTEGER NOT NULL DEFAULT 0,
                    failed INTEGER NOT NULL DEFAULT 0,
                    hints_1 INTEGER NOT NULL DEFAULT 0,
                    hints_2 INTEGER NOT NULL DEFAULT 0,
                    hints_3 INTEGER NOT NULL DEFAULT 0,
                    total_time_sec INTEGER NOT NULL DEFAULT 0,
                    mastery_score REAL NOT NULL DEFAULT 50.0,
                    last_seen INTEGER NOT NULL DEFAULT 0
                )
            """)
            added_ewma = _add_col(cur, "theme_mastery", "ewma_acc", "REAL NOT NULL DEFAULT 0.5")
            _add_col(cur, "theme_mastery", "ewma_hint", "REAL NOT NULL DEFAULT 0.0")
            _add_col(cur, "theme_mastery", "ewma_speed", "REAL NOT NULL DEFAULT 1.0")
            _add_col(cur, "theme_mastery", "confidence", "REAL NOT NULL DEFAULT 0.0")
            _add_col(cur, "theme_mastery", "game_weakness", "REAL NOT NULL DEFAULT 0.0")
            if added_ewma:
                # Seed new EWMA columns from legacy counters so old data is preserved
                cur.execute("""
                    UPDATE theme_mastery SET
                        ewma_acc = CASE WHEN attempts > 0 THEN (solved * 1.0) / attempts ELSE 0.5 END,
                        ewma_hint = CASE WHEN attempts > 0
                            THEN MIN(1.0, (hints_1 * 1.0 + hints_2 * 2.0 + hints_3 * 3.0) / 3.0 / attempts)
                            ELSE 0.0 END,
                        confidence = MIN(1.0, attempts / 15.0)
                """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS puzzle_telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    puzzle_id TEXT,
                    puzzle_rating INTEGER,
                    user_elo_before INTEGER,
                    user_elo_after INTEGER,
                    themes TEXT,
                    solved INTEGER,
                    hint_level INTEGER,
                    time_sec INTEGER,
                    created_at INTEGER
                )
            """)
            _add_col(cur, "puzzle_telemetry", "rated", "INTEGER NOT NULL DEFAULT 1")
            _add_col(cur, "puzzle_telemetry", "score", "REAL")
            _add_col(cur, "puzzle_telemetry", "review_event", "TEXT")

            cur.execute("""
                CREATE TABLE IF NOT EXISTS serious_games_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    result TEXT,
                    opponent_elo INTEGER,
                    moves_count INTEGER,
                    blunders INTEGER DEFAULT 0,
                    created_at INTEGER
                )
            """)
            _add_col(cur, "serious_games_log", "blunder_phase", "TEXT")
            _add_col(cur, "serious_games_log", "missed_motifs", "TEXT")

            cur.execute("""
                CREATE TABLE IF NOT EXISTS review_queue (
                    puzzle_id TEXT PRIMARY KEY,
                    track TEXT,
                    band INTEGER,
                    rating INTEGER,
                    themes TEXT,
                    ease_factor REAL NOT NULL DEFAULT 2.5,
                    interval_sec INTEGER NOT NULL DEFAULT 600,
                    repetitions INTEGER NOT NULL DEFAULT 0,
                    next_due_ts INTEGER NOT NULL DEFAULT 0,
                    reason TEXT,
                    created_at INTEGER NOT NULL DEFAULT 0,
                    last_review_ts INTEGER NOT NULL DEFAULT 0
                )
            """)
            cur.execute("CREATE INDEX IF NOT EXISTS idx_review_due ON review_queue(next_due_ts)")
            conn.commit()
        finally:
            conn.close()
        _READY["path"] = BRAIN_DB


# --------------------------------------------------------------------------
# Mode
# --------------------------------------------------------------------------
def get_play_mode():
    _init_brain()
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT play_mode FROM algo_state WHERE id=1")
        row = cur.fetchone()
        return row[0] if row and row[0] in ("serious", "guest") else "serious"
    finally:
        conn.close()


def set_play_mode(mode):
    _init_brain()
    m = "guest" if str(mode).lower() in ("guest", "casual", "unrated") else "serious"
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("UPDATE algo_state SET play_mode=?, updated_at=? WHERE id=1", (m, _now()))
            conn.commit()
        finally:
            conn.close()
    return m


def _normalize_themes(raw_themes):
    if not raw_themes:
        return ["general"]
    if isinstance(raw_themes, (list, tuple)):
        parts = [str(x).strip() for x in raw_themes if str(x).strip()]
    else:
        parts = [p.strip() for p in str(raw_themes).replace(",", " ").split() if p.strip()]
    cleaned = []
    for p in parts:
        if p.lower() in _META_LOWER:
            continue
        matched = None
        for k in THEME_LABELS:
            if k.lower() == p.lower():
                matched = k
                break
        name = matched or p
        if name not in cleaned:
            cleaned.append(name)
    return cleaned[:4] if cleaned else ["general"]


def _read_state(cur):
    cur.execute("""SELECT play_mode, win_streak, loss_streak, adaptive_offset, total_serious_games,
                          fast_streak, tilt_state, last_event_ts, mix_counter, recent_json
                   FROM algo_state WHERE id=1""")
    r = cur.fetchone()
    try:
        recent = json.loads(r[9] or "[]")
        if not isinstance(recent, list):
            recent = []
    except Exception:
        recent = []
    return {"mode": r[0], "win_streak": r[1], "loss_streak": r[2], "offset": r[3],
            "serious_games": r[4], "fast_streak": r[5], "state": r[6] or "normal",
            "last_event_ts": r[7], "mix_counter": r[8], "recent": recent}


# --------------------------------------------------------------------------
# Spaced repetition (SM-2 + Woodpecker)
# --------------------------------------------------------------------------
def is_in_review_queue(puzzle_id):
    _init_brain()
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM review_queue WHERE puzzle_id=?", (str(puzzle_id or ""),))
        return cur.fetchone() is not None
    finally:
        conn.close()


def get_due_reviews_count(now=None):
    _init_brain()
    now = int(now if now is not None else _now())
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM review_queue WHERE next_due_ts <= ?", (now,))
        return int(cur.fetchone()[0])
    finally:
        conn.close()


def get_next_due_review(now=None):
    _init_brain()
    now = int(now if now is not None else _now())
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute("""SELECT puzzle_id, track, band, rating, themes, reason, repetitions
                       FROM review_queue WHERE next_due_ts <= ?
                       ORDER BY last_review_ts ASC, next_due_ts ASC LIMIT 1""", (now,))
        r = cur.fetchone()
    finally:
        conn.close()
    if not r:
        return None
    return {"puzzle_id": r[0], "track": r[1], "band": r[2], "rating": r[3],
            "themes": r[4], "reason": r[5], "repetitions": r[6]}


def _review_after_attempt(cur, pid, prat, track, band, themes, solved, hl, tsec, exp_sec, now):
    """Queue / advance / reset a review item. Returns an event string or None."""
    cur.execute("SELECT ease_factor, interval_sec, repetitions, next_due_ts FROM review_queue WHERE puzzle_id=?",
                (pid,))
    row = cur.fetchone()
    reason = None
    if not solved:
        reason = "failed"
    elif hl >= 3:
        reason = "hint3"
    elif hl == 2:
        reason = "hint2"
    elif hl == 0 and tsec > 0 and tsec > exp_sec * SLOW_FACTOR:
        reason = "slow_solve"      # "Calculated, Not Recognized"

    if reason:
        first = FIRST_INTERVAL[reason]
        if row:
            ease, _iv, reps, _due = row
            if reason in ("failed", "hint3"):
                ease = max(1.3, ease - 0.2)
                reps = 0
            elif reason == "hint2":
                ease = max(1.3, ease - 0.1)
                reps = 0
            else:
                ease = max(1.3, ease - 0.05)
                reps = max(0, reps - 1)
            cur.execute("""UPDATE review_queue SET ease_factor=?, interval_sec=?, repetitions=?,
                           next_due_ts=?, reason=?, last_review_ts=? WHERE puzzle_id=?""",
                        (ease, first, reps, now + first, reason, now, pid))
            return "requeued_" + reason
        cur.execute("""INSERT INTO review_queue (puzzle_id, track, band, rating, themes, ease_factor,
                       interval_sec, repetitions, next_due_ts, reason, created_at, last_review_ts)
                       VALUES (?, ?, ?, ?, ?, 2.5, ?, 0, ?, ?, ?, 0)""",
                    (pid, track, band, prat, ",".join(themes), first, now + first, reason, now))
        return "queued_" + reason

    if row and hl == 0:
        ease, _iv, reps, due = row
        if now < due:
            return "not_due"
        reps += 1
        ease = min(2.8, ease + 0.1)
        if reps >= len(REVIEW_LADDER):
            cur.execute("DELETE FROM review_queue WHERE puzzle_id=?", (pid,))
            return "mastered"
        nxt = int(REVIEW_LADDER[reps] * (ease / 2.5))
        cur.execute("""UPDATE review_queue SET ease_factor=?, interval_sec=?, repetitions=?,
                       next_due_ts=?, last_review_ts=? WHERE puzzle_id=?""",
                    (ease, nxt, reps, now + nxt, now, pid))
        return "advanced"
    return None


# --------------------------------------------------------------------------
# Theme mastery
# --------------------------------------------------------------------------
def _speed_score(speed_ratio):
    return _clamp((3.0 - speed_ratio) / 2.0, 0.0, 1.0)


def _update_theme(cur, th, solved, hl, tsec, ratio, now):
    cur.execute("""SELECT attempts, solved, failed, hints_1, hints_2, hints_3, total_time_sec,
                          ewma_acc, ewma_hint, ewma_speed, game_weakness
                   FROM theme_mastery WHERE theme=?""", (th,))
    row = cur.fetchone()
    is_new = row is None
    if row:
        att, sol, fai, h1, h2, h3, ttot, ea, eh, es, gw = row
    else:
        att, sol, fai, h1, h2, h3, ttot, ea, eh, es, gw = 0, 0, 0, 0, 0, 0, 0, 0.5, 0.0, 1.0, 0.0
    att += 1
    if solved:
        sol += 1
    else:
        fai += 1
    if hl == 1:
        h1 += 1
    elif hl == 2:
        h2 += 1
    elif hl >= 3:
        h3 += 1
    ttot += tsec
    alpha = max(EWMA_ALPHA, 1.0 / att)
    ea += alpha * ((1.0 if solved else 0.0) - ea)
    eh += alpha * ((hl / 3.0) - eh)
    if ratio is not None:
        es += alpha * (min(ratio, 5.0) - es)
    raw = 100.0 * (0.55 * ea + 0.25 * (1.0 - eh) + 0.20 * _speed_score(es))
    conf = min(1.0, att / 15.0)
    mastery = round(_clamp(50.0 + (raw - 50.0) * conf, 5.0, 100.0), 1)
    gw = gw * 0.75
    if gw < 1.0:
        gw = 0.0
    if is_new:
        cur.execute("""INSERT INTO theme_mastery (theme, attempts, solved, failed, hints_1, hints_2, hints_3,
                       total_time_sec, mastery_score, last_seen, ewma_acc, ewma_hint, ewma_speed,
                       confidence, game_weakness) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (th, att, sol, fai, h1, h2, h3, ttot, mastery, now, ea, eh, es, conf, gw))
    else:
        cur.execute("""UPDATE theme_mastery SET attempts=?, solved=?, failed=?, hints_1=?, hints_2=?,
                       hints_3=?, total_time_sec=?, mastery_score=?, last_seen=?, ewma_acc=?,
                       ewma_hint=?, ewma_speed=?, confidence=?, game_weakness=? WHERE theme=?""",
                    (att, sol, fai, h1, h2, h3, ttot, mastery, now, ea, eh, es, conf, gw, th))


def _bump_game_weakness(cur, th, amount, now):
    cur.execute("SELECT game_weakness FROM theme_mastery WHERE theme=?", (th,))
    row = cur.fetchone()
    if row:
        gw = min(40.0, row[0] + amount)
        cur.execute("UPDATE theme_mastery SET game_weakness=?, last_seen=? WHERE theme=?", (gw, now, th))
    else:
        cur.execute("""INSERT INTO theme_mastery (theme, mastery_score, last_seen, game_weakness)
                       VALUES (?, 50.0, ?, ?)""", (th, now, min(40.0, amount)))


# --------------------------------------------------------------------------
# Main recorder
# --------------------------------------------------------------------------
def record_adaptive_puzzle(puzzle_id, puzzle_rating, user_elo_before, user_elo_after, themes_raw,
                           solved, hint_level=0, time_sec=0, rated=True, manual=False,
                           track=None, band=None, score=None):
    """Serious mode only. Guest mode returns immediately with ZERO writes."""
    _init_brain()
    if get_play_mode() == "guest":
        return {"recorded": False, "mode": "guest"}

    themes = _normalize_themes(themes_raw)
    solved = bool(solved)
    hl = max(0, min(3, int(hint_level or 0)))
    try:
        prat = int(puzzle_rating)
    except Exception:
        prat = 1200
    try:
        tsec = int(time_sec or 0)
    except Exception:
        tsec = 0
    tsec = int(_clamp(tsec, 1, 600)) if tsec > 0 else 0   # 0 = unknown
    exp_sec = expected_solve_sec(prat)
    ratio = (tsec / exp_sec) if tsec > 0 else None
    now = _now()
    pid = str(puzzle_id or "")
    track = track or track_for_rating(prat)
    band = int(band) if band else band_for_rating(prat)

    with _LOCK:
        conn = _connect()
        try:
            cur = conn.cursor()
            st = _read_state(cur)
            w_str, l_str, f_str = st["win_streak"], st["loss_streak"], st["fast_streak"]
            offset, state, recent = st["offset"], st["state"], st["recent"]

            if not manual:
                if st["last_event_ts"] and (now - st["last_event_ts"]) > SESSION_GAP_SEC:
                    w_str = l_str = f_str = 0       # new session: clear streak/offset memory
                    offset, state, recent = 0, "normal", []

                recent.append([1 if solved else 0, round(ratio, 2) if ratio is not None else 0])
                recent = recent[-8:]

                if not solved:
                    w_str = 0
                    f_str = 0
                    l_str += 1
                    if l_str >= 3:
                        offset = min(offset, -min(150, 75 + 25 * (l_str - 3)))
                    elif l_str == 2:
                        offset -= 40
                    else:
                        offset -= 25
                elif hl == 0:
                    l_str = 0
                    w_str += 1
                    fast = (ratio is None) or (ratio <= 1.0)
                    if fast:
                        f_str += 1
                    else:
                        f_str = 0
                    if f_str >= 3:
                        offset = max(offset, min(200, 50 + 30 * (f_str - 3)))
                    else:
                        offset += 10
                else:
                    l_str = 0
                    f_str = 0
                    if hl == 2:
                        offset -= 10
                    elif hl >= 3:
                        offset -= 20

                # Fatigue: last 4 attempts slow AND mostly wrong
                if len(recent) >= 4:
                    last4 = recent[-4:]
                    slow_n = len([1 for r in last4 if r[1] and r[1] > 2.0])
                    acc_n = sum(r[0] for r in last4)
                    if slow_n >= 3 and acc_n <= 2:
                        offset = min(offset, -50)
                        l_str = max(l_str, 3)

                offset = int(_clamp(offset, OFFSET_MIN, OFFSET_MAX))
                if l_str >= 3:
                    state = "tilt"
                elif f_str >= 3:
                    state = "flow"
                else:
                    state = "normal"
                cur.execute("""UPDATE algo_state SET win_streak=?, loss_streak=?, fast_streak=?,
                               adaptive_offset=?, tilt_state=?, last_event_ts=?, recent_json=?,
                               mix_counter=mix_counter+1, updated_at=? WHERE id=1""",
                            (w_str, l_str, f_str, offset, state, now, json.dumps(recent), now))

            review_event = _review_after_attempt(cur, pid, prat, track, band, themes,
                                                 solved, hl, tsec, exp_sec, now)

            cur.execute("""INSERT INTO puzzle_telemetry
                (puzzle_id, puzzle_rating, user_elo_before, user_elo_after, themes, solved, hint_level,
                 time_sec, created_at, rated, score, review_event)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (pid, prat, int(user_elo_before or 1200), int(user_elo_after or 1200),
                         ",".join(themes), 1 if solved else 0, hl, tsec, now,
                         1 if rated else 0, score, review_event))
            if cur.lastrowid and cur.lastrowid % 500 == 0:
                cur.execute("DELETE FROM puzzle_telemetry WHERE id < ?", (cur.lastrowid - 50000,))

            for th in themes:
                _update_theme(cur, th, solved, hl, tsec, ratio, now)

            conn.commit()
        finally:
            conn.close()

    return {"recorded": True, "mode": "serious", "adaptive_offset": offset,
            "win_streak": w_str, "loss_streak": l_str, "fast_streak": f_str,
            "tilt_or_flow_state": state, "review_event": review_event,
            "slow_solve": bool(review_event and "slow_solve" in review_event),
            "themes": themes, "rated": bool(rated)}


def record_serious_game_weaknesses(blunder_phase=None, missed_motifs=None, blunders=1):
    """Full-game feedback hook: blunders in real games boost matching puzzle themes."""
    _init_brain()
    if get_play_mode() == "guest":
        return {"recorded": False, "mode": "guest"}
    boosted = []
    phase = str(blunder_phase or "").strip().lower()
    for th in PHASE_THEMES.get(phase, []):
        boosted.append((th, 8.0))
    if missed_motifs:
        for th in _normalize_themes(missed_motifs):
            if th != "general":
                boosted.append((th, 12.0))
    if not boosted:
        return {"recorded": True, "mode": "serious", "boosted": []}
    now = _now()
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.cursor()
            for th, amt in boosted:
                _bump_game_weakness(cur, th, amt * max(1, min(3, int(blunders or 1))), now)
            conn.commit()
        finally:
            conn.close()
    return {"recorded": True, "mode": "serious", "boosted": [b[0] for b in boosted]}


# --------------------------------------------------------------------------
# Topics + 4-bucket planner
# --------------------------------------------------------------------------
def _load_topics(cur):
    cur.execute("""SELECT theme, attempts, solved, failed, hints_1, hints_2, hints_3, total_time_sec,
                          mastery_score, confidence, game_weakness, ewma_acc, ewma_hint, ewma_speed
                   FROM theme_mastery""")
    topics = []
    for (th, att, sol, fai, h1, h2, h3, ttot, ms, conf, gw, ea, eh, es) in cur.fetchall():
        topics.append({
            "key": th,
            "label": THEME_LABELS.get(th, th.replace("_", " ").title()),
            "attempts": att,
            "solved": sol,
            "failed": fai,
            "hints_total": h1 + h2 + h3,
            "hint_breakdown": {"text": h1, "piece": h2, "arrow": h3},
            "avg_sec": round(ttot / float(max(1, att)), 1),
            "mastery": ms,
            "effective_mastery": round(max(0.0, ms - gw), 1),
            "confidence": round(conf, 2),
            "recent_accuracy": round(ea * 100.0, 1),
            "hint_dependency": round(eh * 100.0, 1),
            "speed_ratio": round(es, 2),
            "game_weakness": round(gw, 1),
        })
    topics.sort(key=lambda t: (t["effective_mastery"], -t["attempts"]))
    return topics


def _split_topics(topics):
    weak = [t for t in topics if t["key"] != "general" and t["effective_mastery"] < 65.0
            and (t["attempts"] >= 3 or t["game_weakness"] > 0)][:3]
    strong = sorted([t for t in topics if t["mastery"] >= 75.0 and t["attempts"] >= 5],
                    key=lambda x: -x["mastery"])[:3]
    return weak, strong


def recommend_next_puzzle_plan(current_rating=1200, rd=None, manual=None, now=None, slot=None):
    """
    Returns an exact selection plan for chunked_puzzle_engine.py.
    Read-only: never writes (safe in Guest mode). The 10-slot cycle counter
    advances in record_adaptive_puzzle() (serious auto mode only).
    manual = {"track":..., "band":..., "theme":..., "rated": bool} -> strict manual plan.
    """
    _init_brain()
    now = int(now if now is not None else _now())
    try:
        rating = int(round(float(current_rating)))
    except Exception:
        rating = 1200

    conn = _connect()
    try:
        cur = conn.cursor()
        st = _read_state(cur)
        topics = _load_topics(cur)
        cur.execute("SELECT COUNT(*) FROM review_queue WHERE next_due_ts <= ?", (now,))
        due_cnt = int(cur.fetchone()[0])
    finally:
        conn.close()

    weak, _strong = _split_topics(topics)
    offset = st["offset"]
    target = int(_clamp(rating + offset, 400, 3000))
    base = {
        "bucket": None, "why_picked": "", "mode": st["mode"], "manual": False, "rated": True,
        "target_elo": target, "elo_min": target - 75, "elo_max": target + 75,
        "band": band_for_rating(rating), "track": track_for_rating(rating),
        "themes": [], "theme_candidates": [], "review": None,
        "sequential": False, "exclude_solved": True, "slot": None,
        "mix": dict(MIX_WEIGHTS), "state": st["state"], "due_reviews": due_cnt,
        "rating": rating, "rd": rd,
    }

    # ---- Manual: serve strictly from the user's selection --------------------
    if manual:
        m_track = manual.get("track")
        m_band = manual.get("band")
        m_theme = manual.get("theme")
        try:
            m_band = band_for_rating(int(m_band)) if m_band not in (None, "", 0) else None
        except Exception:
            m_band = None
        rated_flag = bool(manual.get("rated", False))
        base.update({"bucket": "manual", "manual": True, "rated": rated_flag,
                     "track": m_track or (track_for_rating(m_band) if m_band else None),
                     "band": m_band, "themes": [m_theme] if m_theme else [],
                     "sequential": bool(m_band and not m_theme),
                     "exclude_solved": True})
        if m_band:
            base["elo_min"], base["elo_max"] = m_band, m_band + 99
        else:
            for key, lo, hi in _TRACK_RANGES:
                if key == m_track:
                    base["elo_min"], base["elo_max"] = lo, hi
        bits = []
        if m_track:
            bits.append("tier %s" % m_track)
        if m_band:
            bits.append("band %d" % m_band)
        if m_theme:
            bits.append("theme %s" % THEME_LABELS.get(m_theme, m_theme))
        base["why_picked"] = "Manual selection (%s). Solved counters still update; your rating is %s." % (
            ", ".join(bits) or "any", "affected (rated practice)" if rated_flag else "untouched (unrated practice)")
        return base

    # ---- Guest: casual, nothing recorded -------------------------------------
    if st["mode"] == "guest":
        base.update({"bucket": "casual", "rated": False, "target_elo": rating,
                     "elo_min": rating - 100, "elo_max": rating + 100,
                     "why_picked": "Guest mode: casual puzzles near your rating. Nothing is recorded."})
        return base

    # ---- Serious: 10-slot cycle => 20/50/20/10 --------------------------------
    if slot is None:
        slot = st["mix_counter"] % len(MIX_PATTERN)
    slot = int(slot) % len(MIX_PATTERN)
    wanted = MIX_PATTERN[slot]
    base["slot"] = slot
    review_item = get_next_due_review(now) if due_cnt > 0 else None
    boss_ok = st["win_streak"] >= 3 or st["state"] == "flow"
    chain = {"review": ["review", "weakness", "band_mastery"],
             "weakness": ["weakness", "band_mastery"],
             "band_mastery": ["band_mastery"],
             "boss": ["boss", "weakness", "band_mastery"]}[wanted]

    for bucket in chain:
        if bucket == "review" and review_item:
            base.update({"bucket": "review", "review": review_item, "band": review_item["band"],
                         "track": review_item["track"], "exclude_solved": False,
                         "why_picked": "Spaced review: you %s this earlier (%d reviews done, %d due)." % (
                             {"failed": "missed", "hint2": "needed a piece hint on",
                              "hint3": "needed the full answer on",
                              "slow_solve": "solved slowly (calculated, not recognized)"}.get(
                                 review_item["reason"], "struggled with"),
                             review_item["repetitions"], due_cnt)})
            return base
        if bucket == "weakness" and weak:
            pick = weak[(st["mix_counter"] // len(MIX_PATTERN)) % len(weak)]
            base.update({"bucket": "weakness", "themes": [pick["key"]],
                         "theme_candidates": [w["key"] for w in weak],
                         "why_picked": "Weakness target: %s (%d%% mastery) at %d-%d Elo." % (
                             pick["label"], int(pick["effective_mastery"]),
                             base["elo_min"], base["elo_max"])})
            return base
        if bucket == "boss" and boss_ok:
            lo, hi = target + 120, target + 220
            base.update({"bucket": "boss", "elo_min": lo, "elo_max": hi,
                         "themes": ["quietMove", "long", "veryLong"],
                         "band": band_for_rating((lo + hi) // 2),
                         "track": track_for_rating((lo + hi) // 2),
                         "why_picked": "Boss stretch: you are on a clean streak, so here is a quiet/long tactic "
                                       "at %d-%d Elo to test your ceiling." % (lo, hi)})
            return base
        if bucket == "band_mastery":
            base.update({"bucket": "band_mastery", "sequential": True,
                         "elo_min": base["band"], "elo_max": base["band"] + 99,
                         "why_picked": "Band mastery: next unseen puzzle in your %d Elo band." % base["band"]})
            return base
    return base


def get_adaptive_summary(current_puzzle_elo=1200, rd=None):
    _init_brain()
    now = _now()
    conn = _connect()
    try:
        cur = conn.cursor()
        st = _read_state(cur)
        topics = _load_topics(cur)
        cur.execute("SELECT COUNT(*) FROM review_queue WHERE next_due_ts <= ?", (now,))
        due_cnt = int(cur.fetchone()[0])
        cur.execute("SELECT COUNT(*) FROM review_queue")
        queue_total = int(cur.fetchone()[0])
    finally:
        conn.close()

    mode, w_str, l_str, offset = st["mode"], st["win_streak"], st["loss_streak"], st["offset"]
    weak_topics, strong_topics = _split_topics(topics)
    target_elo = int(_clamp(int(current_puzzle_elo) + int(offset), 400, 3000))
    plan = recommend_next_puzzle_plan(current_puzzle_elo, rd=rd)

    if mode == "guest":
        advice = "Guest / Casual Mode active - algorithm is paused. Your history, weaknesses, and rating are completely untouched."
    elif st["state"] == "flow":
        advice = "Flow state (%d clean fast solves)! Stepping difficulty up toward %d Elo." % (st["fast_streak"], target_elo)
    elif st["state"] == "tilt":
        advice = "Tilt/fatigue detected. Easing target to %d Elo to rebuild confidence." % target_elo
    elif due_cnt > 0:
        advice = "%d spaced-review puzzle(s) due. Reviews lock in patterns." % due_cnt
    elif weak_topics:
        advice = "Focus area: %s (%d%% mastery). Algorithm will prioritize similar tactics." % (
            weak_topics[0]["label"], int(weak_topics[0]["effective_mastery"]))
    else:
        advice = "Learning your style - solve a few rated puzzles to calibrate weak topics & target Elo."

    return {
        "mode": mode,
        "win_streak": w_str,
        "loss_streak": l_str,
        "fast_streak": st["fast_streak"],
        "adaptive_offset": offset,
        "session_offset": offset,
        "tilt_or_flow_state": st["state"],
        "target_next_elo": target_elo,
        "serious_games_logged": st["serious_games"],
        "due_reviews_count": due_cnt,
        "review_queue_total": queue_total,
        "advice": advice,
        "next_recommendation_reason": plan.get("why_picked", ""),
        "next_plan": plan,
        "weak_topics": weak_topics,
        "strong_topics": strong_topics,
        "all_topics": topics,
    }


# --------------------------------------------------------------------------
# Flask routes
# --------------------------------------------------------------------------
def _as_list(v):
    if isinstance(v, (list, tuple)):
        return list(v)
    if isinstance(v, str) and v.strip():
        return v.replace(",", " ").split()
    return []


def register_adaptive_algorithm_routes(app):
    _register_game_blunder_routes(app)
    _init_brain()

    @app.route("/api/algo/mode", methods=["GET", "POST"])
    def api_algo_mode():
        if request.method == "POST":
            data = request.get_json(silent=True) or {}
            new_m = set_play_mode(data.get("mode", "serious"))
            return jsonify({"ok": True, "mode": new_m})
        return jsonify({"ok": True, "mode": get_play_mode()})

    @app.route("/api/algo/log_game", methods=["POST"])
    def api_algo_log_game():
        if get_play_mode() == "guest":
            return jsonify({"ok": True, "recorded": False, "mode": "guest"})
        data = request.get_json(silent=True) or {}
        phase = str(data.get("blunder_phase", "") or "")
        motifs = _as_list(data.get("missed_motifs"))
        try:
            opp = int(data.get("opponent_elo", 1200))
        except Exception:
            opp = 1200
        try:
            moves = int(data.get("moves", 0))
        except Exception:
            moves = 0
        try:
            blunders = int(data.get("blunders", 0))
        except Exception:
            blunders = 0
        with _LOCK:
            conn = _connect()
            try:
                conn.execute(
                    "INSERT INTO serious_games_log (result, opponent_elo, moves_count, blunders, created_at, blunder_phase, missed_motifs) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (str(data.get("result", "played")), opp, moves, blunders, _now(), phase, ",".join(motifs)))
                conn.execute("UPDATE algo_state SET total_serious_games = total_serious_games + 1, updated_at=? WHERE id=1", (_now(),))
                conn.commit()
            finally:
                conn.close()
        fb = {}
        if phase or motifs:
            fb = record_serious_game_weaknesses(phase, motifs, blunders=max(1, min(3, blunders)))
        return jsonify({"ok": True, "recorded": True, "mode": "serious", "feedback": fb})


# ============================================================================
# PER-GAME BLUNDER FOLDERS (Isolated from Adaptive Brain Lichess mastery)
# ============================================================================
def _ensure_game_blunders_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS game_blunder_puzzles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_sig TEXT NOT NULL,
            opponent_name TEXT NOT NULL DEFAULT 'Bot',
            opponent_elo INTEGER NOT NULL DEFAULT 1200,
            player_color TEXT NOT NULL DEFAULT 'white',
            opening_name TEXT NOT NULL DEFAULT '',
            game_result TEXT NOT NULL DEFAULT '*',
            played_at TEXT NOT NULL DEFAULT '',
            played_ts INTEGER NOT NULL DEFAULT 0,
            move_number INTEGER NOT NULL DEFAULT 1,
            ply INTEGER NOT NULL DEFAULT 1,
            fen_before TEXT NOT NULL,
            played_uci TEXT NOT NULL DEFAULT '',
            played_san TEXT NOT NULL DEFAULT '',
            best_uci TEXT NOT NULL,
            best_san TEXT NOT NULL DEFAULT '',
            severity TEXT NOT NULL DEFAULT 'blunder',
            concept TEXT NOT NULL DEFAULT 'Missed Best Move',
            reason TEXT NOT NULL DEFAULT '',
            solved INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_gb_sig ON game_blunder_puzzles(game_sig)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_gb_ts ON game_blunder_puzzles(played_ts DESC)")


def save_game_blunder_puzzles(game_sig, meta, items):
    """Save a Serious game's real blunder/mistake/miss positions under its own Game Folder."""
    if get_play_mode() != "serious":
        return {"ok": True, "skipped": "guest_mode", "saved": 0}
    if not game_sig or not items:
        return {"ok": True, "saved": 0}
    _init_brain()
    import time as _t
    now_ts = int(_t.time())
    opp_name = str((meta or {}).get("opponent_name") or "Bot")[:80]
    opp_elo = int((meta or {}).get("opponent_elo") or 1200)
    p_col = "black" if str((meta or {}).get("player_color") or "white").lower().startswith("b") else "white"
    opening = str((meta or {}).get("opening_name") or "")[:120]
    g_res = str((meta or {}).get("game_result") or "*")[:20]
    played_at = str((meta or {}).get("played_at") or "")[:40]

    conn = _connect()
    saved = 0
    try:
        _ensure_game_blunders_table(conn)
        cur = conn.cursor()
        exists = cur.execute("SELECT COUNT(*) FROM game_blunder_puzzles WHERE game_sig=?", (str(game_sig),)).fetchone()[0]
        if exists > 0:
            return {"ok": True, "skipped": "already_saved", "saved": 0}
        for it in items:
            fen_b = str(it.get("fen_before") or "").strip()
            best_u = str(it.get("best_uci") or "").strip()
            if not fen_b or len(best_u) < 4:
                continue
            cur.execute("""
                INSERT INTO game_blunder_puzzles (
                    game_sig, opponent_name, opponent_elo, player_color, opening_name,
                    game_result, played_at, played_ts, move_number, ply,
                    fen_before, played_uci, played_san, best_uci, best_san,
                    severity, concept, reason, solved
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """, (
                str(game_sig), opp_name, opp_elo, p_col, opening,
                g_res, played_at, now_ts,
                int(it.get("move_number") or 1), int(it.get("ply") or 1),
                fen_b, str(it.get("played_uci") or ""), str(it.get("played_san") or ""),
                best_u, str(it.get("best_san") or best_u),
                str(it.get("severity") or "blunder"),
                str(it.get("concept") or "Missed Best Move")[:60],
                str(it.get("reason") or "")[:240],
            ))
            saved += 1
        conn.commit()
    finally:
        conn.close()
    return {"ok": True, "saved": saved}


def get_game_blunder_folders(limit_games=25):
    _init_brain()
    conn = _connect()
    conn.row_factory = sqlite3.Row
    try:
        _ensure_game_blunders_table(conn)
        rows = conn.execute(
            "SELECT * FROM game_blunder_puzzles ORDER BY played_ts DESC, ply ASC LIMIT 400"
        ).fetchall()
    finally:
        conn.close()

    folders = []
    by_sig = {}
    for r in rows:
        d = dict(r)
        sig = d["game_sig"]
        if sig not in by_sig:
            if len(folders) >= int(limit_games):
                continue
            fobj = {
                "game_sig": sig,
                "opponent_name": d["opponent_name"],
                "opponent_elo": d["opponent_elo"],
                "player_color": d["player_color"],
                "opening_name": d["opening_name"],
                "game_result": d["game_result"],
                "played_at": d["played_at"],
                "played_ts": d["played_ts"],
                "total": 0,
                "solved": 0,
                "items": [],
            }
            by_sig[sig] = fobj
            folders.append(fobj)
        fobj = by_sig[sig]
        fobj["total"] += 1
        if int(d.get("solved") or 0) == 1:
            fobj["solved"] += 1
        fobj["items"].append({
            "id": d["id"],
            "move_number": d["move_number"],
            "ply": d["ply"],
            "fen_before": d["fen_before"],
            "played_uci": d["played_uci"],
            "played_san": d["played_san"],
            "best_uci": d["best_uci"],
            "best_san": d["best_san"],
            "severity": d["severity"],
            "concept": d["concept"],
            "reason": d["reason"],
            "solved": bool(d["solved"]),
            "player_color": d["player_color"],
            "opponent_name": d["opponent_name"],
            "played_at": d["played_at"],
            "opening_name": d["opening_name"],
        })
    return folders


def mark_game_blunder_solved(blunder_id):
    if get_play_mode() == "guest":
        return {"ok": True, "guest_mode": True}
    _init_brain()
    conn = _connect()
    try:
        _ensure_game_blunders_table(conn)
        conn.execute("UPDATE game_blunder_puzzles SET solved = 1 WHERE id = ?", (int(blunder_id),))
        conn.commit()
    finally:
        conn.close()
    return {"ok": True, "id": int(blunder_id), "solved": True}


def _register_game_blunder_routes(app):
    @app.route("/api/algo/game_blunders", methods=["GET"])
    def api_algo_game_blunders():
        folders = get_game_blunder_folders(limit_games=25)
        total_items = sum(f["total"] for f in folders)
        total_solved = sum(f["solved"] for f in folders)
        return jsonify({
            "ok": True,
            "mode": get_play_mode(),
            "games_count": len(folders),
            "total_blunders": total_items,
            "total_solved": total_solved,
            "folders": folders,
        })

    @app.route("/api/algo/game_blunders/solve", methods=["POST"])
    def api_algo_game_blunders_solve():
        d = request.get_json(silent=True) or {}
        bid = d.get("id")
        if not bid:
            return jsonify({"ok": False, "error": "Missing id"}), 400
        return jsonify(mark_game_blunder_solved(int(bid)))


# === JC_V46_REVIEW_LOCK_HOOK ===
def _jc_v46_ensure_fail_lock_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS review_fail_lock (
            puzzle_id TEXT PRIMARY KEY,
            failed_at INTEGER NOT NULL DEFAULT 0
        )
    """)


def _jc_v46_clear_fail_lock(pid):
    if not pid:
        return
    try:
        _init_brain()
        with _LOCK:
            c = _connect()
            try:
                _jc_v46_ensure_fail_lock_table(c)
                c.execute("DELETE FROM review_fail_lock WHERE puzzle_id=?", (str(pid),))
                c.commit()
            finally:
                c.close()
    except Exception:
        pass


def _jc_v46_mark_failed_and_due(pid, rating=1200, themes=""):
    if not pid:
        return None
    now_ts = _now()
    _init_brain()
    with _LOCK:
        c = _connect()
        try:
            _jc_v46_ensure_fail_lock_table(c)
            cur = c.cursor()
            cur.execute(
                "INSERT OR REPLACE INTO review_fail_lock (puzzle_id, failed_at) VALUES (?, ?)",
                (str(pid), now_ts),
            )
            row = cur.execute("SELECT puzzle_id FROM review_queue WHERE puzzle_id=?", (str(pid),)).fetchone()
            if row:
                cur.execute(
                    "UPDATE review_queue SET next_due_ts=?, interval_sec=0, repetitions=0, reason='failed', last_review_ts=? WHERE puzzle_id=?",
                    (now_ts, now_ts, str(pid)),
                )
            else:
                r_int = int(rating or 1200)
                th_str = ",".join(themes) if isinstance(themes, (list, tuple)) else str(themes or "")
                cur.execute(
                    "INSERT OR REPLACE INTO review_queue (puzzle_id, track, band, rating, themes, ease_factor, interval_sec, repetitions, next_due_ts, reason, created_at, last_review_ts) VALUES (?, ?, ?, ?, ?, 2.5, 0, 0, ?, 'failed', ?, ?)",
                    (str(pid), track_for_rating(r_int), band_for_rating(r_int), r_int, th_str, now_ts, now_ts, now_ts),
                )
            c.commit()
            return int(cur.execute("SELECT COUNT(*) FROM review_queue WHERE next_due_ts <= ?", (now_ts,)).fetchone()[0])
        finally:
            c.close()


def _jc_v46_is_fail_locked(pid):
    if not pid:
        return False
    try:
        _init_brain()
        c = _connect()
        try:
            _jc_v46_ensure_fail_lock_table(c)
            row = c.execute("SELECT failed_at FROM review_fail_lock WHERE puzzle_id=?", (str(pid),)).fetchone()
            if row and row[0]:
                return (_now() - int(row[0])) <= 1800
        finally:
            c.close()
    except Exception:
        pass
    return False


def _jc_v46_due_count():
    try:
        _init_brain()
        c = _connect()
        try:
            return int(c.execute("SELECT COUNT(*) FROM review_queue WHERE next_due_ts <= ?", (_now(),)).fetchone()[0])
        finally:
            c.close()
    except Exception:
        return None


def _jc_v46_install_flask_hooks(app):
    if getattr(app, "_jc_v46_review_hooks", False):
        return
    app._jc_v46_review_hooks = True

    @app.after_request
    def _jc_v46_puzzle_review_guard(response):
        try:
            if request is None or not response.is_json or response.status_code != 200:
                return response
            path = str(request.path or "")
            if path not in ("/api/puzzles/next", "/api/puzzles/validate"):
                return response
            if get_play_mode() == "guest":
                return response

            payload = response.get_json(silent=True)
            if not isinstance(payload, dict):
                return response

            if path == "/api/puzzles/next":
                pz_obj = payload.get("puzzle") if isinstance(payload.get("puzzle"), dict) else payload
                served_id = str(pz_obj.get("id") or pz_obj.get("puzzle_id") or "").strip()
                if served_id:
                    _jc_v46_clear_fail_lock(served_id)
                return response

            req_j = request.get_json(silent=True) or {}
            pid = str(req_j.get("puzzle_id") or req_j.get("id") or payload.get("puzzle_id") or "").strip()
            if not pid:
                return response

            hint_lvl = 0
            for hk in ("hint_level", "hints_used", "hint_count", "hints"):
                if req_j.get(hk) is not None:
                    try:
                        hint_lvl = max(hint_lvl, int(req_j.get(hk) or 0))
                    except Exception:
                        pass
            had_mistake_req = bool(req_j.get("had_mistake") or int(req_j.get("wrong_moves") or 0) > 0)
            p_rating = req_j.get("puzzle_rating") or req_j.get("rating") or payload.get("rating") or 1200
            p_themes = req_j.get("themes") or req_j.get("theme") or payload.get("themes") or ""

            tel = payload.get("telemetry") if isinstance(payload.get("telemetry"), dict) else None
            t_dict = tel if tel is not None else payload

            is_wrong = (
                (payload.get("correct") is False) or
                (payload.get("valid") is False) or
                (payload.get("move_correct") is False) or
                (payload.get("is_correct") is False) or
                (str(payload.get("status") or "").lower() in ("wrong", "incorrect", "failed")) or
                (t_dict.get("solved") is False)
            )
            is_completed = bool(
                payload.get("solved") or
                payload.get("completed") or
                payload.get("puzzle_solved") or
                payload.get("is_complete") or
                payload.get("done") or
                (str(payload.get("status") or "").lower() in ("solved", "completed")) or
                (t_dict.get("solved") is True)
            )

            modified = False
            if is_wrong:
                due_now = _jc_v46_mark_failed_and_due(pid, rating=p_rating, themes=p_themes)
                if due_now is not None:
                    payload["due_reviews_count"] = due_now
                    if tel is not None:
                        tel["due_reviews_count"] = due_now
                    modified = True
            elif is_completed:
                dirty_solve = had_mistake_req or (hint_lvl >= 3) or _jc_v46_is_fail_locked(pid)
                if dirty_solve:
                    due_now = _jc_v46_mark_failed_and_due(pid, rating=p_rating, themes=p_themes)
                    if due_now is not None:
                        payload["due_reviews_count"] = due_now
                        payload["stays_in_review"] = True
                        if tel is not None:
                            tel["due_reviews_count"] = due_now
                            tel["review_event"] = "requeued"
                            tel["stays_in_review"] = True
                        else:
                            payload["review_event"] = "requeued"
                        modified = True
                else:
                    due_now = _jc_v46_due_count()
                    if due_now is not None:
                        payload["due_reviews_count"] = due_now
                        if tel is not None:
                            tel["due_reviews_count"] = due_now
                        modified = True

            if modified:
                new_resp = jsonify(payload)
                new_resp.status_code = response.status_code
                return new_resp
        except Exception:
            pass
        return response
# === END_JC_V46_REVIEW_LOCK_HOOK ===

