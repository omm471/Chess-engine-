# -*- coding: utf-8 -*-
"""
Standalone Offline Piece Resolver for Johnny Chess (Termux & Win7 Python 3.7+ safe).
Ensures Neo Classic, Chessis, Merida, Cburnett, 3d Staunton, Alpha, etc. ALWAYS load offline
on BOTH the Main Board and Opening Explorer without 404s.
"""
import os, re
from urllib.parse import unquote
from flask import request, send_file

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PIECES_ROOT = os.path.join(BASE_DIR, "static", "pieces")
BUNDLE_ROOT = os.path.join(BASE_DIR, "Chessis_Master_Bundle")

PIECE_FILE_RE = re.compile(r"^([wb])([kqrbnp])(?:\.(?:png|svg|webp|gif))?$", re.I)

STYLE_MAP = {
    "classic_neo": "classic_neo",
    "neo_classic": "classic_neo",
    "neo": "classic_neo",
    "fresca": "classic_neo",
    "chessis": "chessis",
    "maestro": "chessis",
    "cburnett": "cburnett",
    "merida": "merida",
    "3d_staunton": "3d_staunton",
    "3dstaunton": "3d_staunton",
    "staunton": "3d_staunton",
    "staunty": "3d_staunton",
    "alpha": "alpha",
    "chessnut": "chessnut",
    "companion": "companion",
    "alfonso": "cardinal",
    "chesscases": "cardinal",
    "cute": "cardinal",
    "cardinal": "cardinal",
}

def _norm_style(raw):
    s = unquote(raw or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return STYLE_MAP.get(s, s)

def _find_in_bundle(raw_style, code):
    if not os.path.isdir(BUNDLE_ROOT):
        return None
    want_style = unquote(raw_style or "").strip().lower()
    for root, _dirs, files in os.walk(BUNDLE_ROOT):
        folder_l = os.path.basename(root).lower()
        if want_style and (folder_l == want_style or folder_l.replace(" ", "_") == want_style.replace(" ", "_")):
            for fn in (code + ".svg", code + ".png", code.lower() + ".png", code.lower() + ".svg"):
                p = os.path.join(root, fn)
                if os.path.isfile(p) and os.path.getsize(p) > 100:
                    return p
    return None

def register_offline_pieces_resolver(app):
    @app.before_request
    def _resolve_offline_chess_pieces():
        path = unquote(request.path or "")
        pl = path.lower()
        # Never touch blindfold mode
        if "blindfold" in pl:
            return None

        parts = [p for p in path.split("/") if p]
        if len(parts) < 2:
            return None

        fname = parts[-1]
        m = PIECE_FILE_RE.match(fname)
        if not m:
            return None

        # Only handle chess piece asset URLs
        if not any(k in pl for k in ("piece", "chessis", "static/img", "classic_neo", "merida", "cburnett", "staunton", "alpha", "chessnut", "companion", "alfonso")):
            return None

        # If exact file already exists inside static/, let Flask serve it normally
        if parts[0] == "static":
            exact_disk = os.path.join(BASE_DIR, *parts)
            if os.path.isfile(exact_disk) and os.path.getsize(exact_disk) > 100:
                return None

        code = m.group(1).lower() + m.group(2).upper()  # e.g. wK, bP
        raw_style = parts[-2]
        norm = _norm_style(raw_style)

        # 1. Try real Chessis_Master_Bundle first if restored
        in_bundle = _find_in_bundle(raw_style, code)
        if in_bundle:
            mime = "image/svg+xml" if in_bundle.lower().endswith(".svg") else "image/png"
            resp = send_file(in_bundle, mimetype=mime)
            resp.headers["Cache-Control"] = "public, max-age=86400"
            return resp

        # 2. Serve from static/pieces/<norm>/<code.svg|png>
        for folder in (norm, "classic_neo", "merida"):
            for ext, mime in ((".svg", "image/svg+xml"), (".png", "image/png")):
                cand = os.path.join(PIECES_ROOT, folder, code + ext)
                if os.path.isfile(cand) and os.path.getsize(cand) > 200:
                    resp = send_file(cand, mimetype=mime)
                    resp.headers["Cache-Control"] = "public, max-age=86400"
                    return resp
        return None
