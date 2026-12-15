# -*- coding: utf-8 -*-
"""
Offline Piece & Board Resolver for Johnny Chess (Termux & Win7 Python 3.7+ safe).
Supports real Chess.com PNG sets + distinct offline SVG sets with zero 404s.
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
    "chessis": "chessis",
    "cburnett": "cburnett",
    "merida": "merida",
    "3d_staunton": "3d_staunton",
    "3dstaunton": "3d_staunton",
    "alfonso": "alfonso",
    "alpha": "alpha",
    "chesscases": "chesscases",
    "chessnut": "chessnut",
    "companion": "companion",
    "cute": "cute",
    "fantasy": "fantasy",
    "kosal": "kosal",
    "leipzig": "leipzig",
    "pirat": "pirat",
    "regular": "regular",
}

def _norm_style(raw):
    s = unquote(raw or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return STYLE_MAP.get(s, s)

def _find_in_bundle(raw_style, code):
    if not os.path.isdir(BUNDLE_ROOT):
        return None
    want = unquote(raw_style or "").strip().lower()
    for root, _dirs, _files in os.walk(BUNDLE_ROOT):
        fl = os.path.basename(root).lower()
        if want and (fl == want or fl.replace(" ", "_") == want.replace(" ", "_")):
            for fn in (code + ".png", code + ".svg", code.lower() + ".png", code.lower() + ".svg"):
                p = os.path.join(root, fn)
                if os.path.isfile(p) and os.path.getsize(p) > 100:
                    return p
    return None

def register_offline_pieces_resolver(app):
    @app.before_request
    def _resolve_offline_chess_pieces():
        path = unquote(request.path or "")
        pl = path.lower()
        if "blindfold" in pl:
            return None

        parts = [p for p in path.split("/") if p]
        if len(parts) < 2:
            return None

        m = PIECE_FILE_RE.match(parts[-1])
        if not m:
            return None

        if not any(k in pl for k in ("piece", "chessis", "chesscom", "static/img", "classic_neo", "merida", "cburnett", "staunton", "alpha", "chessnut", "companion", "alfonso", "chesscases", "cute", "fantasy", "kosal", "leipzig", "pirat", "regular")):
            return None

        if parts[0] == "static":
            exact_disk = os.path.join(BASE_DIR, *parts)
            if os.path.isfile(exact_disk) and os.path.getsize(exact_disk) > 100:
                return None

        code = m.group(1).lower() + m.group(2).upper()
        raw_style = parts[-2]
        norm = _norm_style(raw_style)

        in_bundle = _find_in_bundle(raw_style, code)
        if in_bundle:
            mime = "image/svg+xml" if in_bundle.lower().endswith(".svg") else "image/png"
            resp = send_file(in_bundle, mimetype=mime)
            resp.headers["Cache-Control"] = "public, max-age=86400"
            return resp

        for folder in (norm, "chesscom_neo", "classic_neo"):
            for ext, mime in ((".png", "image/png"), (".svg", "image/svg+xml")):
                cand = os.path.join(PIECES_ROOT, folder, code + ext)
                if os.path.isfile(cand) and os.path.getsize(cand) > 200:
                    resp = send_file(cand, mimetype=mime)
                    resp.headers["Cache-Control"] = "public, max-age=86400"
                    return resp
        return None
