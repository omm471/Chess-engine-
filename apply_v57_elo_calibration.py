import os, py_compile

ROOT = os.path.dirname(os.path.abspath(__file__))

# =========================================================================
# 1. UPGRADE custom_personality_engine.py (v5.7 Target-Loss ELO Ladder)
# =========================================================================
cpe_path = os.path.join(ROOT, "custom_personality_engine.py")
cpe = open(cpe_path, "r", encoding="utf-8").read()

NEW_MULTIPV_BLOCK = """def get_calibrated_elo_profile(elo: int) -> Tuple[int, int, int, float, int, int, float, int, int, float]:
    # Calibrated Chess.com / Chessis Pro strength ladder for 1551..2850 ELO.
    # Returns: (depth, multipv, tight_cp, inacc_prob, inacc_min, inacc_max,
    #           mistake_prob, mistake_min, mistake_max, tight_sigma)
    table = [
        (1600,  7, 5, 38, 0.36, 40, 115, 0.14, 110, 210, 22.0),
        (1750,  8, 5, 32, 0.32, 35, 100, 0.11,  95, 185, 18.0),
        (1900,  9, 5, 26, 0.28, 30,  88, 0.09,  85, 160, 15.0),
        (2000,  9, 5, 24, 0.26, 28,  84, 0.08,  78, 155, 13.0),
        (2150, 10, 4, 20, 0.22, 24,  70, 0.06,  65, 130, 11.0),
        (2200, 11, 4, 18, 0.20, 22,  64, 0.05,  60, 120, 10.0),
        (2400, 13, 3, 13, 0.14, 18,  48, 0.025, 45,  90,  7.0),
        (2600, 15, 3,  8, 0.07, 14,  34, 0.008, 32,  60,  4.0),
        (2800, 17, 2,  4, 0.03,  8,  20, 0.000, 18,  35,  2.0),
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


def select_multipv_personality_move(
    board: chess.Board,
    sf_candidates: List[Tuple[str, int]],
    bot_cfg: Dict[str, Any],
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

    # GM/Master bots (>= 2400) tighten conversion when clearly winning (+300cp)
    if elo >= 2400 and best_cp >= 300:
        inacc_p *= 0.45
        mist_p *= 0.25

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

    # Target-loss roll: produces real ELO-calibrated inaccuracies & mistakes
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
print("[OK] 1/2 Upgraded custom_personality_engine.py (v5.7 Calibrated Target-Loss ELO Ladder)")

# =========================================================================
# 2. PATCH app.py: Route 1551..2850 through Calibrated Ladder; 3300 stays Pure SF NNUE
# =========================================================================
app_path = os.path.join(ROOT, "app.py")
ap = open(app_path, "r", encoding="utf-8").read()

s2b = ap.find("            # Stage 2B (Pillar 2 & 3):")
s2c = ap.find("            # Stage 2C (Pillar 2):")
assert s2b != -1 and s2c != -1, "Stage 2B/2C anchors missing in app.py"

NEW_STAGE_2B = """            # Stage 2B (Pillar 2 & 3): 1551-2850 ELO -> Calibrated Stockfish Multi-PV + Target-Loss Personality
            if (
                chosen_move is None
                and 1301 <= bot_elo_num <= 2850
                and not bool(bot_cfg.get("full_strength"))
                and custom_personality_engine is not None
                and hasattr(custom_personality_engine, "select_multipv_personality_move")
            ):
                if hasattr(custom_personality_engine, "get_calibrated_elo_profile"):
                    cal_d, mpv_n = custom_personality_engine.get_calibrated_elo_profile(bot_elo_num)[:2]
                else:
                    cal_d, mpv_n = 10, 4
                eff_d = min(cal_d, req_depth) if (req_depth and bot_elo_num < 2400) else cal_d
                eff_t = max(250, min(1600, slider_ms or 700))
                sf_cands = _query_chessis_sf_multipv(
                    eng,
                    fen=fen,
                    multipv=mpv_n,
                    depth=eff_d,
                    movetime_ms=eff_t,
                    full_strength=True,
                    skill_level=20,
                    limit_strength=False,
                )
                if sf_cands:
                    p_mv, p_cp, p_name = custom_personality_engine.select_multipv_personality_move(
                        board, sf_cands, bot_cfg
                    )
                    if p_mv is not None and p_mv in board.legal_moves:
                        chosen_move = p_mv
                        eval_cp = p_cp
                        search_engine_used = "stockfish_multipv_personality"
                        personality_used = p_name

"""

ap = ap[:s2b] + NEW_STAGE_2B + ap[s2c:]
ap = ap.replace(
    'is_gm_tier = bool(bot_cfg.get("full_strength")) or bot_elo_num >= 2200',
    'is_gm_tier = bool(bot_cfg.get("full_strength")) or bot_elo_num >= 2400',
    1,
)

open(app_path, "w", encoding="utf-8").write(ap)
py_compile.compile(app_path, doraise=True)
print("[OK] 2/2 Patched app.py (True 1600 -> 2000 -> 2200 -> 2600 -> 3300 separation)")
