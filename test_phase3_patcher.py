# -*- coding: utf-8 -*-
"""Phase 3 patcher safety tests (temp folders only)."""
import os, sys, io, shutil, tempfile, subprocess

ROOT = os.getcwd()
FILES = ["static/mod_native_tactics.js", "static/mod_analysis.js", "templates/index.html"]
RES = []


def check(name, cond, info=""):
    RES.append(bool(cond))
    print("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, info))


def rd(p):
    with io.open(p, "r", encoding="utf-8", newline="") as f:
        return f.read()


def run(cwd):
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "apply_phase3_ui.py")], cwd=cwd,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    out = p.communicate()[0]
    return p.returncode, out


def tree_from_backups(tmp):
    for rel in FILES:
        bak = os.path.join(ROOT, rel + ".bak_phase2")
        dst = os.path.join(tmp, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(bak, dst)
    core = os.path.join(ROOT, "static", "mod_core.js")
    if os.path.isfile(core):
        shutil.copy(core, os.path.join(tmp, "static", "mod_core.js"))


def main():
    print("\n== Patcher safety ==")
    have_bak = all(os.path.isfile(os.path.join(ROOT, f + ".bak_phase2")) for f in FILES)
    check("*.bak_phase2 backups exist", have_bak)
    if not have_bak:
        return 1
    check("live files differ from backups (patched)", all(rd(os.path.join(ROOT, f)) != rd(os.path.join(ROOT, f + ".bak_phase2")) for f in FILES))
    check("live files carry the Phase 3 marker", all("JC_P3_PHASE3_UI" in rd(os.path.join(ROOT, f)) for f in FILES))
    rc, out = run(ROOT)
    check("re-running on patched files is a no-op", rc == 0 and "already applied" in out, out.strip()[:60])
    tmp = tempfile.mkdtemp(prefix="johnny_p3_")
    try:
        tree_from_backups(tmp)
        rc, out = run(tmp)
        check("patching the backups reproduces the live files byte-for-byte", rc == 0 and all(rd(os.path.join(tmp, f)) == rd(os.path.join(ROOT, f)) for f in FILES), out.strip().splitlines()[-1][:70] if out.strip() else "")
        tokens = ["opening_academy_ui.css", "opening_academy_ui.js", "opening_exam_ui.js", "JOHNNY_OPENING_ACADEMY_HOOK",
                  "JOHNNY_OFFLINE_PIECES_HOOK", "JOHNNY_BOT_REALISM_GUARD_HOOK", "__jcStrictSpar"]
        same = all(sum(rd(os.path.join(ROOT, f + ".bak_phase2")).count(t) for f in FILES) == sum(rd(os.path.join(ROOT, f)).count(t) for f in FILES) for t in tokens)
        check("Opening Academy tokens/hooks unchanged vs backups", same)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    tmp = tempfile.mkdtemp(prefix="johnny_p3_bad_")
    try:
        tree_from_backups(tmp)
        p = os.path.join(tmp, "templates/index.html")
        t = rd(p)
        bad = t.replace('fetch("/api/puzzles/record_result"', 'fetch("/api/puzzles/record_result_v2"')
        with io.open(p, "w", encoding="utf-8", newline="") as f:
            f.write(bad)
        rc, out = run(tmp)
        check("unknown file version -> ABORT with no partial writes", rc == 3 and "ABORTED" in out and rd(p) == bad and
              "JC_P3_PHASE3_UI" not in rd(os.path.join(tmp, "static/mod_native_tactics.js")), out.strip()[:80])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = all(RES)
    print("\n%s  (%d/%d checks passed)" % ("PATCHER TESTS PASSED" if ok else "PATCHER TESTS FAILED", sum(RES), len(RES)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
