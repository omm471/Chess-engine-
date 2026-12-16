# -*- coding: utf-8 -*-
"""
win_tar_autofinder.py - Python 3.7+ / Windows 7 32-bit (1GB RAM) safe
Automatically locates JohnnyChess_59Lakh_Puzzles_Bundle.tar (from Setup origin,
Downloads, Desktop, Documents, or drive roots/subfolders up to depth 2) and
streams it out with <15 MB RAM usage without duplicating the archive.
"""
import os
import sys
import time
import shutil
import tarfile
import threading

_STATUS = {
    "state": "idle",
    "found_tar": "",
    "target_dir": "",
    "extracted_files": 0,
    "message": "Not started",
}
_STARTED = False
_LOCK = threading.Lock()

SKIP_DIRS = set([
    "windows", "program files", "program files (x86)", "programdata",
    "$recycle.bin", "system volume information", "appdata", "recovery",
    "msocache", "perflogs", "node_modules", ".git", "__pycache__",
])


def _get_base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _is_puzzle_tar(filename, full_path):
    low = filename.lower()
    if not low.endswith(".tar"):
        return False
    if "59lakh" in low or "puzzle" in low or "johnnychess" in low:
        try:
            return os.path.getsize(full_path) > 5 * 1024 * 1024
        except Exception:
            return False
    return False


def _scan_dir_limited(root_dir, max_depth=2):
    if not root_dir or not os.path.isdir(root_dir):
        return ""
    root_dir = os.path.abspath(root_dir)
    base_sep = root_dir.rstrip(os.sep).count(os.sep)
    try:
        for cur_root, dirs, files in os.walk(root_dir):
            depth = cur_root.rstrip(os.sep).count(os.sep) - base_sep
            dirs[:] = [
                d for d in dirs
                if not d.startswith(".") and d.lower() not in SKIP_DIRS
            ]
            if depth >= max_depth:
                dirs[:] = []
            for fn in files:
                fp = os.path.join(cur_root, fn)
                if _is_puzzle_tar(fn, fp):
                    return fp
    except Exception:
        pass
    return ""


def _count_existing_chunk_dbs(base_dir):
    count = 0
    for sub in ("", "puzzle_chunks", "puzzles_chunks", "chunks", "puzzles"):
        d = os.path.join(base_dir, sub) if sub else base_dir
        if not os.path.isdir(d):
            continue
        try:
            for fn in os.listdir(d):
                low = fn.lower()
                if low.endswith(".db") and low not in (
                    "starter_pack.db",
                    "adaptive_player_brain.db",
                    "puzzle_progress.db",
                    "opening_academy.db",
                ):
                    count += 1
        except Exception:
            pass
    return count


def _candidate_roots(base_dir):
    roots = [base_dir]
    origin_file = os.path.join(base_dir, "setup_origin.txt")
    if os.path.isfile(origin_file):
        try:
            orig = open(origin_file, "r", encoding="utf-8", errors="ignore").read().strip()
            if orig and os.path.isdir(orig):
                roots.append(orig)
        except Exception:
            pass
    home = os.path.expanduser("~")
    for sub in ("Downloads", "Desktop", "Documents"):
        p = os.path.join(home, sub)
        if os.path.isdir(p):
            roots.append(p)
    if os.name == "nt":
        for drv in ("D:\\", "E:\\", "F:\\", "C:\\"):
            if os.path.isdir(drv):
                roots.append(drv)
    seen = set()
    uniq = []
    for r in roots:
        nr = os.path.normcase(os.path.abspath(r))
        if nr not in seen:
            seen.add(nr)
            uniq.append(r)
    return uniq


def _detect_flat_target_dir(base_dir):
    for name in ("puzzle_chunks", "puzzles_chunks", "chunks"):
        cand = os.path.join(base_dir, name)
        if os.path.isdir(cand):
            return cand
    return os.path.join(base_dir, "puzzle_chunks")


def _extract_tar_streaming(tar_path, base_dir):
    marker_path = os.path.join(base_dir, ".tar_extracted_ok")
    sig = "%s|%d" % (os.path.basename(tar_path), os.path.getsize(tar_path))
    if os.path.isfile(marker_path):
        try:
            if open(marker_path, "r", encoding="utf-8").read().strip() == sig:
                _STATUS["state"] = "ready"
                _STATUS["message"] = "59L puzzle bundle already extracted."
                return
        except Exception:
            pass

    _STATUS["state"] = "extracting"
    _STATUS["found_tar"] = tar_path
    _STATUS["message"] = "Extracting puzzle bundle from " + tar_path

    extracted = 0
    with tarfile.open(tar_path, "r:*") as tf:
        members = tf.getmembers()
        has_subdirs = any(("/" in m.name.strip("/") or "\\" in m.name.strip("\\")) for m in members if m.isfile())
        dest_root = base_dir if has_subdirs else _detect_flat_target_dir(base_dir)
        os.makedirs(dest_root, exist_ok=True)
        _STATUS["target_dir"] = dest_root
        abs_dest = os.path.abspath(dest_root)

        for m in members:
            if not m.isfile():
                continue
            rel = m.name.replace("\\", "/").lstrip("/")
            if not rel or ".." in rel.split("/"):
                continue
            out_path = os.path.abspath(os.path.join(abs_dest, rel))
            if not out_path.startswith(abs_dest):
                continue
            if os.path.isfile(out_path) and os.path.getsize(out_path) == m.size:
                extracted += 1
                continue
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            src_f = tf.extractfile(m)
            if src_f is None:
                continue
            tmp_path = out_path + ".part"
            try:
                with src_f, open(tmp_path, "wb") as dst_f:
                    shutil.copyfileobj(src_f, dst_f, length=65536)
                if os.path.exists(out_path):
                    os.remove(out_path)
                os.rename(tmp_path, out_path)
                extracted += 1
                _STATUS["extracted_files"] = extracted
            except Exception:
                if os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except Exception:
                        pass

    try:
        with open(marker_path, "w", encoding="utf-8") as mf:
            mf.write(sig)
    except Exception:
        pass

    _STATUS["state"] = "ready"
    _STATUS["extracted_files"] = extracted
    _STATUS["message"] = "Extracted %d puzzle files successfully." % extracted

    # Ask chunk manager / engine to refresh if loaded
    for mod_name in ("puzzle_chunk_manager", "chunked_puzzle_engine"):
        try:
            mod = sys.modules.get(mod_name)
            if mod is not None:
                for fn_name in ("refresh_chunks", "reload_chunks", "scan_chunks", "init_chunks"):
                    fn = getattr(mod, fn_name, None)
                    if callable(fn):
                        fn()
                        break
        except Exception:
            pass


def _worker():
    try:
        base_dir = _get_base_dir()
        _STATUS["target_dir"] = base_dir
        if _count_existing_chunk_dbs(base_dir) >= 5:
            _STATUS["state"] = "ready"
            _STATUS["message"] = "Full puzzle chunks already present."
            return
        _STATUS["state"] = "scanning"
        _STATUS["message"] = "Searching for 59L puzzle .tar bundle..."
        for r in _candidate_roots(base_dir):
            found = _scan_dir_limited(r, max_depth=2)
            if found:
                _extract_tar_streaming(found, base_dir)
                return
        _STATUS["state"] = "not_found"
        _STATUS["message"] = "No external .tar bundle found; using built-in starter_pack.db."
    except Exception as exc:
        _STATUS["state"] = "error"
        _STATUS["message"] = "Auto-finder error: " + str(exc)


def start_background_autofind():
    global _STARTED
    with _LOCK:
        if _STARTED:
            return
        _STARTED = True
    t = threading.Thread(target=_worker, name="WinTarAutoFinder", daemon=True)
    t.start()


def get_autofind_status():
    return dict(_STATUS)
