import os
import py_compile

APP_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")
code = open(APP_PATH, "r", encoding="utf-8").read()


def replace_between(text: str, start_m: str, end_m: str, repl: str, name: str) -> str:
    s = text.find(start_m)
    if s == -1:
        raise RuntimeError(f"[{name}] Start marker not found")
    e = text.find(end_m, s + len(start_m))
    if e == -1:
        raise RuntimeError(f"[{name}] End marker not found")
    return text[:s] + repl + text[e:]


NEW_HEALTH_BLOCK = r'''def _safe_close_chessis_sf(eng):
    """Close Chessis Stockfish subprocess quietly without writing to an already-dead stdin pipe."""
    if eng is None or eng.sf is None:
        return
    proc = eng.sf
    if proc.poll() is not None:
        for stream in (proc.stdout, proc.stderr, proc.stdin):
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass
        eng.sf = None
        return
    try:
        eng.close()
    except Exception:
        eng.sf = None


def _probe_chessis_sf_can_search(eng):
    """Real 1-ply UCI search probe ('position startpos' + 'go depth 1').
    Catches stripped lib_sf19.so / lib_sf18.so binaries that reply 'readyok'
    but crash immediately on 'go' because external .nnue weight files are absent.
    """
    if not _is_chessis_sf_alive(eng):
        return False
    try:
        eng.sf.stdin.write("position startpos\ngo depth 1\n")
        eng.sf.stdin.flush()
        while True:
            line = eng.sf.stdout.readline()
            if not line:
                return False
            if line.strip().startswith("bestmove"):
                return True
    except Exception:
        return False


def _ensure_chessis_engine_alive(eng, force_fallback=False, safe_threads=2, safe_hash=32):
    """Self-heal dead/BrokenPipeError Stockfish binaries and verify with a real 'go depth 1' probe.
    Priority:
      1. Installed full system/local Stockfish with embedded NNUE (e.g. Termux stockfish)
      2. Bundled classical-capable lib_sf13.so (Use NNUE = false, 100% offline verified)
      3. Bundled lib_sf19.so / lib_sf18.so only if .nnue weights are present and pass search probe
    """
    if eng is None:
        return False
    if not force_fallback and _probe_chessis_sf_can_search(eng):
        return True

    saved_bot_id = eng.bot_id
    if custom_personality_engine is not None and hasattr(custom_personality_engine, "clamp_safe_engine_resources"):
        safe_threads, safe_hash, _ = custom_personality_engine.clamp_safe_engine_resources(
            safe_threads, safe_hash, dual_engine=True
        )
    else:
        safe_threads = min(int(safe_threads or 2), 2)
        safe_hash = min(int(safe_hash or 32), 32)

    candidates = []
    local_sf = _scan_dir_for_engine(ENGINES_DIR) or find_default_engine()
    if local_sf:
        candidates.append((local_sf, True))
        candidates.append((local_sf, False))
    sys_sf = shutil.which("stockfish")
    if sys_sf and sys_sf != local_sf:
        candidates.append((sys_sf, True))
        candidates.append((sys_sf, False))

    candidates.extend([
        ("lib_sf13.so", False),
        ("lib_sf19.so", True),
        ("lib_sf18.so", True),
    ])

    seen = set()
    for cand_name, cand_nnue in candidates:
        key = (cand_name, cand_nnue)
        if key in seen:
            continue
        seen.add(key)
        try:
            _safe_close_chessis_sf(eng)
            eng.stockfish_path = None  # Force verbatim configure_engine() to spawn fresh process
            eng.configure_engine(
                engine_name=cand_name,
                use_nnue=cand_nnue,
                threads=safe_threads,
                hash_mb=safe_hash,
            )
            if _probe_chessis_sf_can_search(eng):
                if saved_bot_id and saved_bot_id in CHESSIS_BOTS:
                    eng.switch_bot(saved_bot_id)
                return True
        except Exception:
            _safe_close_chessis_sf(eng)
            continue
    return False


def _get_or_init_chessis_engine(bot_id=None, dual_engine=False):
    """Initialize or reuse the single managed verbatim ChessisBotEngine with Android/Termux RAM guard
    and real 'go depth 1' verification (prevents missing-.nnue SF19 BrokenPipeError).
    """
    global _chessis_bot_engine
    if ChessisBotEngine is None:
        raise RuntimeError("Chessis_Master_Bundle/chessis_engine.py could not be imported.")

    requested_id = bot_id if (bot_id and bot_id in CHESSIS_BOTS) else None

    if _chessis_bot_engine is None:
        initial_id = requested_id or (
            "bot_04_natural_mara"
            if "bot_04_natural_mara" in CHESSIS_BOTS
            else (CHESSIS_BOTS_LIST[0]["id"] if CHESSIS_BOTS_LIST else "bot_04_natural_mara")
        )
        try:
            _chessis_bot_engine = ChessisBotEngine(bot_id=initial_id, auto_hardware=True)
        except (OSError, BrokenPipeError, RuntimeError):
            fallback_sf = _scan_dir_for_engine(ENGINES_DIR) or find_default_engine() or ""
            _chessis_bot_engine = ChessisBotEngine(
                stockfish_path=fallback_sf,
                bot_id=initial_id,
                auto_hardware=False,
            )
        if custom_personality_engine is not None and hasattr(custom_personality_engine, "clamp_safe_engine_resources"):
            safe_t, safe_h, _ = custom_personality_engine.clamp_safe_engine_resources(
                getattr(_chessis_bot_engine, "threads", 2),
                getattr(_chessis_bot_engine, "hash_mb", 64),
                dual_engine=(dual_engine or engine is not None),
            )
            try:
                _chessis_bot_engine.configure_engine(threads=safe_t, hash_mb=safe_h)
            except (BrokenPipeError, OSError, EOFError, RuntimeError):
                pass
        # Verify the active binary actually completes 'go depth 1'; otherwise switch to working binary
        if not _probe_chessis_sf_can_search(_chessis_bot_engine):
            _ensure_chessis_engine_alive(_chessis_bot_engine, force_fallback=True, safe_threads=2, safe_hash=32)
    else:
        if not _is_chessis_sf_alive(_chessis_bot_engine):
            _ensure_chessis_engine_alive(_chessis_bot_engine, force_fallback=True, safe_threads=2, safe_hash=32)
        if requested_id is not None and _chessis_bot_engine.bot_id != requested_id:
            try:
                _chessis_bot_engine.switch_bot(requested_id)
            except (BrokenPipeError, OSError, EOFError):
                _ensure_chessis_engine_alive(_chessis_bot_engine, force_fallback=True, safe_threads=2, safe_hash=32)
                _chessis_bot_engine.switch_bot(requested_id)

    return _chessis_bot_engine


'''

code = replace_between(
    code,
    "def _ensure_chessis_engine_alive(",
    "def _get_manifest_bot(bot_id):",
    NEW_HEALTH_BLOCK,
    "health_block",
)

# Also use _probe_chessis_sf_can_search inside /api/engine-config so dead SF19 fails over immediately
old_cfg_check = "if not _is_chessis_sf_alive(eng):\n                    raise BrokenPipeError(\"Engine died after configure_engine (OOM)\")"
new_cfg_check = "if not _probe_chessis_sf_can_search(eng):\n                    raise BrokenPipeError(\"Engine failed search probe (missing .nnue or OOM)\")"
if old_cfg_check in code:
    code = code.replace(old_cfg_check, new_cfg_check, 1)

open(APP_PATH, "w", encoding="utf-8").write(code)
py_compile.compile(APP_PATH, doraise=True)
print("[PASS] app.py patched with real 'go depth 1' search probe & clean failover!")
