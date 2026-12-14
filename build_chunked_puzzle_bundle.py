# -*- coding: utf-8 -*-
"""
build_chunked_puzzle_bundle.py (Python 3.7+ compatible)
Streams Lichess Open Puzzle DB (.csv or .csv.zst via zstdcat) into:
  - puzzles_bundle/beginner/band_400.db .. band_900.db
  - puzzles_bundle/intermediate/band_1000.db .. band_1500.db
  - puzzles_bundle/advanced/band_1600.db .. band_2100.db
  - puzzles_bundle/master/band_2200.db .. band_2900.db
  - puzzles_bundle/starter_pack.db (~2,000 top puzzles for built-in .exe bundle)
  - puzzles_bundle/manifest.json
"""

import argparse
import csv
import heapq
import json
import math
import os
import sqlite3
import sys

TRACK_FOR_BAND = {}
for _b in range(400, 1000, 100):
    TRACK_FOR_BAND[_b] = "beginner"
for _b in range(1000, 1600, 100):
    TRACK_FOR_BAND[_b] = "intermediate"
for _b in range(1600, 2200, 100):
    TRACK_FOR_BAND[_b] = "advanced"
for _b in range(2200, 2400, 100):
    TRACK_FOR_BAND[_b] = "master"
for _b in range(2400, 3000, 100):
    TRACK_FOR_BAND[_b] = "grandmaster"

ALL_BANDS = sorted(TRACK_FOR_BAND.keys())

CHUNK_SCHEMA = """
PRAGMA journal_mode = OFF;
PRAGMA synchronous = OFF;
PRAGMA temp_store = MEMORY;
PRAGMA page_size = 4096;

CREATE TABLE IF NOT EXISTS puzzles (
    puzzle_id TEXT PRIMARY KEY,
    fen TEXT NOT NULL,
    moves TEXT NOT NULL,
    rating INTEGER NOT NULL,
    popularity INTEGER NOT NULL,
    themes TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS puzzle_themes (
    theme TEXT NOT NULL,
    popularity INTEGER NOT NULL,
    puzzle_id TEXT NOT NULL,
    PRIMARY KEY (theme, popularity, puzzle_id)
) WITHOUT ROWID;

CREATE INDEX IF NOT EXISTS idx_chunk_pop ON puzzles(popularity DESC);
"""


def band_for_rating(rating):
    if rating < 400:
        return 400
    if rating >= 2900:
        return 2900
    return (rating // 100) * 100


def open_chunk_db(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(CHUNK_SCHEMA)
    return conn


def build_bundle(stream, out_dir, starter_out, max_total=0, min_pop=50, starter_per_band=80):
    os.makedirs(out_dir, exist_ok=True)
    conns = {}
    buffers_p = {}
    buffers_t = {}
    band_counts = {}
    starter_heaps = {}

    for b in ALL_BANDS:
        track = TRACK_FOR_BAND[b]
        db_path = os.path.join(out_dir, track, "band_%d.db" % b)
        conns[b] = open_chunk_db(db_path)
        buffers_p[b] = []
        buffers_t[b] = []
        band_counts[b] = 0
        starter_heaps[b] = []

    def flush_band(b):
        if not buffers_p[b]:
            return
        cur = conns[b].cursor()
        cur.executemany("INSERT OR IGNORE INTO puzzles VALUES (?,?,?,?,?,?)", buffers_p[b])
        cur.executemany("INSERT OR IGNORE INTO puzzle_themes VALUES (?,?,?)", buffers_t[b])
        conns[b].commit()
        buffers_p[b] = []
        buffers_t[b] = []

    reader = csv.reader(stream)
    scanned = 0
    kept = 0

    for row in reader:
        if len(row) < 8 or row[0] == "PuzzleId":
            continue
        scanned += 1
        try:
            pid = row[0].strip()
            fen = row[1].strip()
            moves = row[2].strip()
            rating = int(row[3])
            rd = int(row[4])
            pop = int(row[5])
            plays = int(row[6])
            themes = row[7].strip()
        except ValueError:
            continue

        if pop < min_pop or rd > 135 or len(moves.split()) < 2:
            continue

        b = band_for_rating(rating)
        buffers_p[b].append((pid, fen, moves, rating, pop, themes))
        for th in themes.split():
            buffers_t[b].append((th, pop, pid))

        band_counts[b] += 1
        kept += 1

        q_score = pop * 2.0 + min(40.0, math.log10(max(1, plays)) * 10.0) - rd * 0.3
        st_item = (q_score, pid, fen, moves, rating, pop, themes)
        h = starter_heaps[b]
        if len(h) < starter_per_band:
            heapq.heappush(h, st_item)
        elif q_score > h[0][0]:
            heapq.heapreplace(h, st_item)

        if len(buffers_p[b]) >= 4000:
            flush_band(b)

        if scanned % 500000 == 0:
            print("[CHUNK BUILDER] Scanned %d lakh | Saved %d puzzles..." % (scanned // 100000, kept))

        if max_total > 0 and kept >= max_total:
            break

    for b in ALL_BANDS:
        flush_band(b)
        conns[b].execute("CREATE INDEX IF NOT EXISTS idx_chunk_rating ON puzzles(rating);")
        conns[b].commit()
        conns[b].close()

    if starter_out:
        if os.path.exists(starter_out):
            os.remove(starter_out)
        sconn = open_chunk_db(starter_out)
        scur = sconn.cursor()
        s_p, s_t = [], []
        for b in ALL_BANDS:
            for _, pid, fen, moves, rating, pop, themes in starter_heaps[b]:
                s_p.append((pid, fen, moves, rating, pop, themes))
                for th in themes.split():
                    s_t.append((th, pop, pid))
        scur.executemany("INSERT OR IGNORE INTO puzzles VALUES (?,?,?,?,?,?)", s_p)
        scur.executemany("INSERT OR IGNORE INTO puzzle_themes VALUES (?,?,?)", s_t)
        sconn.execute("CREATE INDEX IF NOT EXISTS idx_chunk_rating ON puzzles(rating);")
        sconn.commit()
        sconn.close()

    manifest = {
        "version": "1.0",
        "total_puzzles": kept,
        "bands": dict((str(b), {"track": TRACK_FOR_BAND[b], "count": band_counts[b]}) for b in ALL_BANDS),
    }
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, indent=2)

    print("\n[DONE] Chunked bundle ready: %s" % out_dir)
    print("       Total puzzles: %d | Starter pack: %s" % (kept, starter_out))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="", help="Uncompressed CSV path (default: stdin)")
    ap.add_argument("--out", default="puzzles_bundle", help="Output bundle directory")
    ap.add_argument("--starter", default="starter_pack.db", help="Output built-in starter SQLite file")
    ap.add_argument("--max", type=int, default=0, help="0 = ALL 62 lakh puzzles, or set limit for fast test")
    ap.add_argument("--min-pop", type=int, default=50, help="Minimum popularity filter")
    args = ap.parse_args()

    if args.csv:
        with open(args.csv, "r", encoding="utf-8", newline="") as f:
            build_bundle(f, args.out, args.starter, args.max, args.min_pop)
    else:
        build_bundle(sys.stdin, args.out, args.starter, args.max, args.min_pop)
