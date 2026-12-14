import os, py_compile

ROOT = os.path.dirname(os.path.abspath(__file__))

# =========================================================================
# 1. UPGRADE chess_classifier.py
#    - Fix endgame/mate ACPL inflation (clamp cp to [-700, +700] before CPL)
#    - Fair 10-point Est. Rating with Accuracy + Winner/Loser comparison
# =========================================================================
cc_path = os.path.join(ROOT, "chess_classifier.py")
cc = open(cc_path, "r", encoding="utf-8").read()

old_cpl = """        cpl = max(0, (cp_b - cp_a) if is_w else (cp_a - cp_b))
        cpl = min(800, cpl)"""
new_cpl = """        # Clamp evals to [-700, +700] before CPL so already-won/mate endgames
        # never add fake CPL spikes when win probability stays 99%!
        _cb = max(-700.0, min(700.0, float(cp_b)))
        _ca = max(-700.0, min(700.0, float(cp_a)))
        cpl = max(0.0, (_cb - _ca) if is_w else (_ca - _cb))
        if (is_w and _cb >= 550.0 and _ca >= 500.0) or ((not is_w) and _cb <= -550.0 and _ca <= -500.0):
            cpl *= 0.20
        cpl = int(round(min(450.0, cpl)))"""

if "_cb = max(-700.0, min(700.0" not in cc and old_cpl in cc:
    cc = cc.replace(old_cpl, new_cpl, 1)

NEW_EST_FN = """def estimate_performance_elo(accuracy_pct, acpl, counts=None, base_elo=None, opponent_elo=None, result=None):
    # v5.8 Final — Chess.com / Chessis Pro Calibrated Performance Rating (10-point precision)
    acc = max(0.0, min(100.0, float(accuracy_pct or 0.0)))
    cpl = max(0.0, float(acpl or 0.0))

    anchors = [
        (25.0, 300.0), (45.0, 560.0), (55.0, 780.0), (65.0, 1050.0),
        (72.0, 1320.0), (78.0, 1600.0), (84.0, 1940.0), (88.0, 2240.0),
        (91.0, 2480.0), (94.0, 2700.0), (96.5, 2850.0), (98.5, 2940.0), (100.0, 3000.0),
    ]
    elo_acc = anchors[0][1]
    if acc >= 100.0:
        elo_acc = 3000.0
    else:
        for i in range(len(anchors) - 1):
            x0, y0 = anchors[i]
            x1, y1 = anchors[i + 1]
            if x0 <= acc <= x1:
                t = (acc - x0) / (x1 - x0)
                elo_acc = y0 + t * (y1 - y0)
                break

    eff_cpl = min(cpl, max(16.0, (100.0 - acc) * 4.5))
    elo_cpl = 3050.0 * math.exp(-eff_cpl / 95.0)
    raw_perf = 0.64 * elo_acc + 0.36 * elo_cpl

    if isinstance(counts, dict):
        bl = int(counts.get("blunder", counts.get("Blunder", 0)) or 0)
        ms = int(counts.get("miss", counts.get("Miss", 0)) or 0)
        mk = int(counts.get("mistake", counts.get("Mistake", 0)) or 0)
        inacc = int(counts.get("inaccuracy", counts.get("Inaccuracy", 0)) or 0)
        gr = int(counts.get("great", counts.get("Great", 0)) or 0)
        br = int(counts.get("brilliant", counts.get("Brilliant", 0)) or 0)
        raw_perf -= min(340.0, bl * 48.0 + ms * 22.0 + mk * 14.0 + inacc * 4.0)
        raw_perf += min(65.0, gr * 12.0 + br * 25.0)
        raw_perf = max(250.0, raw_perf)

    est = (0.80 * raw_perf + 0.20 * float(base_elo)) if base_elo is not None else raw_perf

    # Fair Winner / Loser comparison adjustment
    if result is not None:
        r_val = float(result)
        opp_gap = 0.0
        if opponent_elo is not None and base_elo is not None:
            opp_gap = max(-1200.0, min(1200.0, float(opponent_elo) - float(base_elo)))
        if r_val >= 0.99:
            est += 65.0 + max(-20.0, min(45.0, opp_gap * 0.05))
        elif r_val <= 0.01:
            loss_pen = 35.0 if acc >= 95.0 else 75.0
            est -= max(25.0, loss_pen - max(-20.0, min(30.0, opp_gap * 0.04)))
        else:
            est += max(-30.0, min(30.0, opp_gap * 0.03))

    return max(200, min(3000, int(round(est / 10.0) * 10)))

"""

s_cc = cc.find("def estimate_performance_elo(")
assert s_cc != -1, "estimate_performance_elo not found in chess_classifier.py"
e_cc = cc.find("\ndef ", s_cc + 20)
assert e_cc != -1, "End of estimate_performance_elo not found"
cc = cc[:s_cc] + NEW_EST_FN + cc[e_cc + 1:]

open(cc_path, "w", encoding="utf-8").write(cc)
py_compile.compile(cc_path, doraise=True)
print("[OK] 1/4 Upgraded chess_classifier.py (Endgame ACPL clamp + Fair Win/Loss 10-pt Est. Rating)")

# =========================================================================
# 2. PATCH static/mod_analysis.js (Send Time Out & Resign winner to /classify_game)
# =========================================================================
ma_path = os.path.join(ROOT, "static", "mod_analysis.js")
ma = open(ma_path, "r", encoding="utf-8").read()

old_res = """                if (game.in_checkmate && game.in_checkmate()) {
                    var loser = game.turn();
                    resStr = (loser === 'b') ? '1-0' : '0-1';
                } else if (game.in_draw && game.in_draw()) {
                    resStr = '1/2-1/2';
                }"""

new_res = """                if (typeof gameEndEffect !== 'undefined' && gameEndEffect && gameEndEffect.winner) {
                    if (gameEndEffect.winner === 'w') resStr = '1-0';
                    else if (gameEndEffect.winner === 'b') resStr = '0-1';
                    else if (gameEndEffect.winner === 'draw') resStr = '1/2-1/2';
                }
                if (!resStr && game.in_checkmate && game.in_checkmate()) {
                    var loser = game.turn();
                    resStr = (loser === 'b') ? '1-0' : '0-1';
                } else if (!resStr && game.in_draw && game.in_draw()) {
                    resStr = '1/2-1/2';
                }"""

if "gameEndEffect.winner" not in ma:
    assert old_res in ma, "result anchor missing in mod_analysis.js"
    ma = ma.replace(old_res, new_res, 1)
    open(ma_path, "w", encoding="utf-8").write(ma)
print("[OK] 2/4 Patched static/mod_analysis.js (Time Out & Resign results synced)")

# =========================================================================
# 3. UPGRADE custom_personality_engine.py
#    - Phase-Aware & Tactical-Complexity-Aware Humanization (1600..2850 ELO)
#    - Solid Opening/Early Mid -> Fighting Late Mid/Endgame & Tactical Pressure
# =========================================================================
cpe_path = os.path.join(ROOT, "custom_personality_engine.py")
cpe = open(cpe_path, "r", encoding="utf-8").read()

NEW_MULTIPV_BLOCK = """def get_calibrated_elo_profile(elo: int) -> Tuple[int, int, int, float, int, int, float, int, int, float]:
    # v5.8 Phase-Aware Humanized Strength Ladder (1551..2850 ELO)
    table = [
        (1600,  7, 6, 36, 0.34, 38, 110, 0.13, 105, 200, 20.0),
        (1750,  8, 6, 30, 0.30, 34,  96, 0.10,  90, 175, 17.0),
        (1900,  9, 6, 25, 0.27, 30,  86, 0.08,  80, 150, 14.0),
        (2000,  9, 6, 22, 0.25, 28,  80, 0.07,  75, 140, 12.5),
        (2150, 10, 6, 18, 0.22, 24,  68, 0.05,  62, 118, 10.5),
        (2200, 11, 6, 16, 0.20, 22,  62, 0.04,  58, 110,  9.5),
        (2400, 13, 5, 12, 0.14, 18,  48, 0.02,  45,  84,  6.5),
        (2600, 15, 4,  8, 0.09, 14,  36, 0.008, 32,  60,  4.0),
        (2800, 17, 3,  5, 0.045, 10, 24, 0.002, 22,  42,  2.5),
    ]
    if elo <= table[0][0]:
        return table[0][1:]
    if elo >= table[-1][0]:
        return table[-1][1:]
    for i in range(len(table) - 1):
        a, b = table[i], table[i + 1]
        if a[0] <= elo <= b[0]:
            t = (elo - a[0]) / float(b[0] - a[0])
            return (
                int(round(a[1] + t * (b[1] - a[1]))),
                int(round(a[2] + t * (b[2] - a[2]))),
                int(round(a[3] + t * (b[3] - a[3]))),
                a[4] + t * (b[4] - a[4]),
                int(round(a[5] + t * (b[5] - a[5]))),
                int(round(a[6] + t * (b[6] - a[6]))),
                a[7] + t * (b[7] - a[7]),
                int(round(a[8] + t * (b[8] - a[8]))),
                int(round(a[9] + t * (b[9] - a[9]))),
                a[10] + t * (b[10] - a[10]),
            )
    return table[-1][1:]


def _assess_human_pressure_multiplier(
    board: chess.Board,
    valid_cands: List[Tuple[chess.Move, int]],
    elo: int,
    ply: int,
) -> float:
    non_pawn = 0
    for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        non_pawn += (len(board.pieces(pt, chess.WHITE)) + len(board.pieces(pt, chess.BLACK))) * PIECE_VALUES[pt]
    is_endgame = non_pawn <= 2600
    is_late_mid = (ply >= 30) and not is_endgame
    is_early = (ply <= 18) and not is_endgame

    caps = 0
    checks = 0
    for mv in board.legal_moves:
        if board.is_capture(mv):
            caps += 1
        if board.gives_check(mv):
            checks += 1
    pv_cliff = (valid_cands[0][1] - valid_cands[1][1]) if len(valid_cands) >= 2 else 0
    is_sharp = (caps >= 5) or (checks >= 2) or (pv_cliff >= 75) or board.is_check()

    if is_early and not is_sharp:
        return 0.45 if elo >= 2000 else 0.65
    if is_sharp:
        return 1.48 if elo <= 2050 else (1.35 if elo <= 2300 else (1.22 if elo <= 2600 else 1.12))
    if is_endgame or is_late_mid:
        return 1.28 if elo <= 2200 else (1.18 if elo <= 2600 else 1.08)
    return 0.95


def select_multipv_personality_move(
    board: chess.Board,
    sf_candidates: List[Tuple[str, int]],
    bot_cfg: Dict[str, Any],
    ply: Optional[int] = None,
) -> Tuple[Optional[chess.Move], int, str]:
    elo = int(bot_cfg.get("elo", 1600) or 1600)
    personality = resolve_personality(bot_cfg)
    w = PERSONALITY_WEIGHTS[personality]
    if not sf_candidates:
        return None, 0, personality

    valid: List[Tuple[chess.Move, int]] = []
    for uci, cp in sf_candidates:
        try:
            mv = chess.Move.from_uci(uci)
            if mv in board.legal_moves:
                valid.append((mv, int(cp)))
        except Exception:
            continue
    if not valid:
        return None, 0, personality
    if len(valid) == 1:
        return valid[0][0], valid[0][1], personality

    best_mv, best_cp = valid[0]

    # Protect forced checkmates for >= 1850 ELO
    if elo >= 1850 and best_cp >= 8000:
        return best_mv, best_cp, personality

    (_, _, tight_cp, inacc_p, inacc_min, inacc_max,
     mist_p, mist_min, mist_max, tight_sigma) = get_calibrated_elo_profile(elo)

    eff_ply = int(ply) if ply is not None else max(0, (board.fullmove_number - 1) * 2 + (0 if board.turn == chess.WHITE else 1))
    pressure = _assess_human_pressure_multiplier(board, valid, elo, eff_ply)
    inacc_p = min(0.55, inacc_p * pressure)
    mist_p = min(0.25, mist_p * pressure)

    if elo >= 2400 and best_cp >= 300:
        inacc_p *= 0.45
        mist_p *= 0.20

    base_pers = evaluate_board_personality(board, personality, board.turn)
    max_b = 14.0 if elo >= 2400 else (22.0 if elo >= 2000 else 32.0)
    b_scale = 0.12 if elo >= 2400 else (0.18 if elo >= 2000 else 0.24)

    enriched: List[Tuple[chess.Move, int, int, float]] = []
    for mv, cp in valid:
        if elo >= 1750 and cp <= -8000 and best_cp > -8000:
            continue
        loss = max(0, best_cp - cp)
        b2 = board.copy(stack=True)
        b2.push(mv)
        pers_delta = evaluate_board_personality(b2, personality, board.turn) - base_pers
        bonus = max(-max_b, min(max_b, pers_delta * b_scale))
        if (b2.can_claim_threefold_repetition() or b2.is_repetition(2)) and cp >= -20:
            bonus -= w["contempt"] * 2.5
        if w["trap_bonus"] > 0 and personality in ("trappy", "aggressive") and elo <= 2300:
            bonus += compute_trappy_bonus(board, mv) * (w["trap_bonus"] / 55.0)
        if w["trade_ahead_bonus"] > 0 and best_cp >= 150 and board.is_capture(mv):
            bonus += w["trade_ahead_bonus"] * 0.7
        enriched.append((mv, cp, loss, bonus))

    if not enriched:
        return best_mv, best_cp, personality

    roll = random.random()
    if roll < mist_p:
        band = [x for x in enriched if mist_min <= x[2] <= mist_max]
        if not band:
            band = [x for x in enriched if inacc_min <= x[2] <= mist_max]
        if band:
            scored = [(x[0], float(x[1]) + x[3]) for x in band]
            chosen, est = _gaussian_softmax_pick(scored, sigma_cp=max(12.0, tight_sigma), temp=35.0)
            return chosen, int(round(est)), personality

    elif roll < (mist_p + inacc_p):
        band = [x for x in enriched if inacc_min <= x[2] <= inacc_max]
        if not band:
            band = [x for x in enriched if (tight_cp < x[2] <= inacc_max)]
        if band:
            scored = [(x[0], float(x[1]) + x[3]) for x in band]
            chosen, est = _gaussian_softmax_pick(scored, sigma_cp=max(10.0, tight_sigma), temp=28.0)
            return chosen, int(round(est)), personality

    tight_band = [x for x in enriched if x[2] <= tight_cp] or [enriched[0]]
    scored_tight = [(x[0], float(x[1]) + x[3]) for x in tight_band]
    chosen, est = _gaussian_softmax_pick(scored_tight, sigma_cp=tight_sigma, temp=max(12.0, tight_sigma * 0.8))
    return chosen, int(round(est)), personality


"""

s_idx = cpe.find("def get_calibrated_elo_profile(")
if s_idx == -1:
    s_idx = cpe.find("def select_multipv_personality_move(")
e_idx = cpe.find("# =============================================================================\n# PILLAR 4")
assert s_idx != -1 and e_idx != -1, "Anchors missing in custom_personality_engine.py"
cpe = cpe[:s_idx] + NEW_MULTIPV_BLOCK + cpe[e_idx:]
open(cpe_path, "w", encoding="utf-8").write(cpe)
py_compile.compile(cpe_path, doraise=True)
print("[OK] 3/4 Upgraded custom_personality_engine.py (Phase + Tactical-Complexity Humanization)")

# =========================================================================
# 4. PATCH app.py: Pass current_ply to select_multipv_personality_move
# =========================================================================
app_path = os.path.join(ROOT, "app.py")
ap = open(app_path, "r", encoding="utf-8").read()
old_call = """                    p_mv, p_cp, p_name = custom_personality_engine.select_multipv_personality_move(
                        board, sf_cands, bot_cfg
                    )"""
new_call = """                    p_mv, p_cp, p_name = custom_personality_engine.select_multipv_personality_move(
                        board, sf_cands, bot_cfg, ply=current_ply
                    )"""
if old_call in ap:
    ap = ap.replace(old_call, new_call, 1)
    open(app_path, "w", encoding="utf-8").write(ap)
py_compile.compile(app_path, doraise=True)
print("[OK] 4/4 Updated app.py (phase ply sync active)")
