# -*- coding: utf-8 -*-
"""
Johnny Chess — Master Move Classification, Smart Analysis & Full Coach Reasoning Engine (v5.1)
=================================================================
Chess.com Game Review + Chessis Brilliant/Genius + Lichess (lila) style classifier.

What is new in v4 (public API and return schema are unchanged from v3):
  1. Exact Static Exchange Evaluation (SEE) with x-ray / battery attackers, absolute-pin
     awareness, king-capture safety and promotion recaptures (pure-Python bitless geometry,
     no legal-move generation inside the exchange loop -> fast on a 1 GB / Pentium PC).
  2. Open-Brilly-Finder / Chess.com / Chessis brilliancy rules:
       - active N/B/R/Q sacrifices (net SEE loss >= 2)        e.g. Bxh7+, Rxf6, Qxh6
       - counter-attack / ignored-threat sacrifices            e.g. 18... Rf8!! ignoring cxd4
       - forced-mate sacrifices (even when already winning)    e.g. ...Qf3+!!, Qg8+!! (smothered)
       - false-positive guards: promotion recaptures, passive check-blocks, mop-up sacrifices,
         "sacrifice was not necessary" (several equally winning moves), rating generosity
       - Chessis horizon depth-jump (Genius): quiet / tactical move invisible at shallow depth
  3. Tactical motif detector with Coach-style `reason` strings: fork / royal fork, absolute &
     relative pin, skewer, discovered attack / check, double check, deflection / decoy / overload,
     trapped piece, back-rank threat / mate, passed-pawn push, Greek Gift, sacrifice for mate,
     missed mate / missed tactic.
  4. Refined Great (!), Miss (x), Book, plus exact lila volatility-weighted accuracy.

Constraints honoured: Python 3.7 syntax only, standard library + python-chess 1.9.4 only,
no search inside classify_move_chesscom() (all intelligence is SEE / geometry / MultiPV maths).

Engine score convention (unchanged): centipawns from WHITE's point of view; a forced mate is
reported by the caller as a very large score (|cp| >= MATE_CP below).
"""

import math
import chess

MODULE_VERSION = "5.2"

# |cp| >= MATE_CP (white POV) is treated as "forced mate" (same convention as v3).
MATE_CP = 8400.0

# When True, moves flagged as Genius are returned with key "genius" (BADGE_META["genius"]).
# Default False keeps the v3 behaviour: key stays "brilliant" and "is_genius" is True.
GENIUS_AS_SEPARATE_KEY = False

# When True, internal tactic-detector exceptions are re-raised (used by the self-test).
# In production they are swallowed so a detector bug can never break a game review.
DEBUG_RAISE = False

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}

PIECE_NAMES = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
}

PIECE_LETTERS = {
    chess.PAWN: "",
    chess.KNIGHT: "N",
    chess.BISHOP: "B",
    chess.ROOK: "R",
    chess.QUEEN: "Q",
    chess.KING: "K",
}

# Classification thresholds on Lichess win-probability drop (percentage points).
THRESH_BEST = 1.0
THRESH_EXCELLENT = 3.0
THRESH_GOOD = 6.5
THRESH_INACCURACY = 11.5
THRESH_MISTAKE = 20.0

# ---- v5.2 tunables ---------------------------------------------------------------------------
MATE_BASE = 10000.0              # app.py encodes mate as +/-(10000 - abs(m) * 100)
CPL_EXCELLENT = 45.0             # non-best move: <= this many cp lost -> may still be Excellent
CPL_GOOD = 120.0                 # non-best move: <  this many cp lost -> may still be Good
CPL_INACCURACY = 120.0           # non-best move losing >= this many cp is at least an Inaccuracy (-12 pawn)
CPL_MISTAKE = 260.0              # ... and >= this many cp is at least a Mistake
WINNER_RELAX = 2.0               # CPL thresholds are multiplied by this when the mover is far ahead AND stays far ahead
WINNER_SECURE_BEFORE = 600.0     # "far ahead" before the move (cp, mover POV)
WINNER_SECURE_AFTER = 350.0      # "still far ahead" after the move
DEEP_REASON_ENABLED = True       # set False to skip the deep_reason builder (saves a little time per move)
DEEP_LOOKAHEAD_PLIES = 8         # static look-ahead length when no engine PV is supplied
DEEP_MAX_PV_PLIES = 10           # max plies shown from an engine PV

BADGE_META = {
    "book": {
        "key": "book", "label": "Book", "symbol": "📖", "color": "#a88865", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="#fff" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M2 5.5A2.5 2.5 0 0 1 4.5 3H12v16H4.5A2.5 2.5 0 0 0 2 21V5.5z"/><path d="M22 5.5A2.5 2.5 0 0 0 19.5 3H12v16h7.5A2.5 2.5 0 0 1 22 21V5.5z"/></svg>'
    },
    "brilliant": {
        "key": "brilliant", "label": "Brilliant", "symbol": "!!", "color": "#1baca6", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14"><text x="12" y="17.5" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="16">!!</text></svg>'
    },
    "genius": {
        "key": "genius", "label": "Genius", "symbol": "!!", "color": "#00c2d1", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14"><text x="12" y="17.5" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="15">!!</text></svg>'
    },
    "great": {
        "key": "great", "label": "Great", "symbol": "!", "color": "#5c8bb0", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14"><text x="12" y="18" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="18">!</text></svg>'
    },
    "best": {
        "key": "best", "label": "Best", "symbol": "★", "color": "#96bc4b", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="#fff"><polygon points="12,2.5 14.9,8.7 21.7,9.5 16.6,14.2 18,20.9 12,17.5 6,20.9 7.4,14.2 2.3,9.5 9.1,8.7"/></svg>'
    },
    "excellent": {
        "key": "excellent", "label": "Excellent", "symbol": "👍", "color": "#81b64c", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="#fff"><path d="M2 20h4V10H2v10zm20-9c0-1.1-.9-2-2-2h-6.3l.95-4.57.03-.32c0-.41-.17-.79-.44-1.06L13.17 2 7.59 7.59C7.22 7.95 7 8.45 7 9v9c0 1.1.9 2 2 2h9c.83 0 1.54-.5 1.84-1.22l2.02-4.72c.09-.23.14-.47.14-.73v-2.33z"/></svg>'
    },
    "good": {
        "key": "good", "label": "Good", "symbol": "✓", "color": "#96af8b", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 13 9.5 18.5 20 6.5"/></svg>'
    },
    "forced": {
        "key": "forced", "label": "Forced", "symbol": "➡", "color": "#7b8a74", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><line x1="4" y1="12" x2="19" y2="12"/><polyline points="13 6 19 12 13 18"/></svg>'
    },
    "inaccuracy": {
        "key": "inaccuracy", "label": "Inaccuracy", "symbol": "?!", "color": "#f0c15c", "text": "#161512",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14"><text x="12" y="17.5" text-anchor="middle" fill="#161512" font-family="Arial,sans-serif" font-weight="900" font-size="14">?!</text></svg>'
    },
    "mistake": {
        "key": "mistake", "label": "Mistake", "symbol": "?", "color": "#e6912c", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14"><text x="12" y="18" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="17">?</text></svg>'
    },
    "miss": {
        "key": "miss", "label": "Miss", "symbol": "✕", "color": "#ee6b5b", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"><line x1="6" y1="6" x2="18" y2="18"/><line x1="18" y1="6" x2="6" y2="18"/></svg>'
    },
    "blunder": {
        "key": "blunder", "label": "Blunder", "symbol": "??", "color": "#ca3431", "text": "#ffffff",
        "svg": '<svg viewBox="0 0 24 24" width="14" height="14"><text x="12" y="17.5" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="15">??</text></svg>'
    },
}

# Every line is [ECO, name, "SAN moves"]. A position is "book" if it appears anywhere on any line
# (transposition-safe, keyed by the 4-field FEN). Lines that fail to parse are cut off safely.
CORE_BOOK_FALLBACK = [
    # --- flank & irregular openings
    ["A00", "Grob Opening", "g4"],
    ["A00", "Grob Opening: Spike", "g4 d5 Bg2 Bxg4 c4"],
    ["A00", "Polish Opening", "b4"],
    ["A00", "Polish Opening: Orangutan", "b4 e5 Bb2 Bxb4 Bxe5"],
    ["A00", "Van't Kruijs Opening", "e3"],
    ["A00", "Dunst Opening", "Nc3"],
    ["A01", "Nimzo-Larsen Attack", "b3"],
    ["A01", "Nimzo-Larsen Attack: Modern Variation", "b3 e5 Bb2 Nc6 e3"],
    ["A02", "Bird Opening", "f4"],
    ["A02", "Bird Opening: Dutch Variation", "f4 d5"],
    ["A03", "Bird Opening: From Gambit", "f4 e5 fxe5 d6 exd6 Bxd6"],
    ["A04", "Reti Opening", "Nf3"],
    ["A05", "Reti Opening: King's Indian Attack", "Nf3 Nf6 g3"],
    ["A06", "Reti Opening: Old Indian Attack", "Nf3 d5 b3"],
    ["A07", "King's Indian Attack", "Nf3 d5 g3"],
    ["A07", "King's Indian Attack: Keres Variation", "Nf3 d5 g3 Nf6 Bg2 c6 O-O Bg4"],
    ["A09", "Reti Opening: Advance Variation", "Nf3 d5 c4 d4"],
    ["A09", "Reti Gambit Accepted", "Nf3 d5 c4 dxc4"],
    # --- English
    ["A10", "English Opening", "c4"],
    ["A10", "English Opening: Anglo-Dutch", "c4 f5"],
    ["A15", "English Opening: Anglo-Indian Defense", "c4 Nf6 Nc3 g6"],
    ["A20", "English Opening: King's English Variation", "c4 e5"],
    ["A22", "English Opening: Carls-Bremen System", "c4 e5 Nc3 Nf6"],
    ["A25", "English Opening: Closed", "c4 e5 Nc3 Nc6"],
    ["A28", "English Opening: Four Knights", "c4 e5 Nc3 Nf6 Nf3 Nc6"],
    ["A30", "English Opening: Symmetrical Variation", "c4 c5"],
    ["A34", "English Opening: Symmetrical, Hedgehog", "c4 c5 Nf3 Nf6 Nc3 e6"],
    # --- queen's pawn miscellany
    ["A40", "Queen's Pawn Game", "d4"],
    ["A40", "Horwitz Defense", "d4 e6"],
    ["A40", "Queen's Pawn: Caro-Kann Transposition", "d4 c6 e4 d5"],
    ["A40", "Englund Gambit", "d4 e5 dxe5 Nc6 Nf3 Qe7"],
    ["A40", "Queen's Pawn: Modern Defense", "d4 g6"],
    ["A43", "Benoni Defense", "d4 c5"],
    ["A43", "Old Benoni Defense", "d4 c5 d5"],
    ["A45", "Indian Defense", "d4 Nf6"],
    ["A45", "Trompowsky Attack", "d4 Nf6 Bg5"],
    ["A46", "Queen's Pawn: Torre Attack", "d4 Nf6 Nf3 e6 Bg5"],
    ["A46", "Queen's Pawn: Colle System", "d4 Nf6 Nf3 e6 e3"],
    ["A51", "Budapest Gambit", "d4 Nf6 c4 e5 dxe5 Ng4"],
    ["A52", "Budapest Gambit: Adler Variation", "d4 Nf6 c4 e5 dxe5 Ng4 Bf4 Nc6 Nf3 Bb4 Nbd2 Qe7"],
    ["A56", "Czech Benoni", "d4 Nf6 c4 c5 d5 e5"],
    ["A57", "Benko Gambit", "d4 Nf6 c4 c5 d5 b5"],
    ["A57", "Benko Gambit Accepted", "d4 Nf6 c4 c5 d5 b5 cxb5 a6 bxa6 Bxa6"],
    ["A60", "Benoni Defense: Modern Variation", "d4 Nf6 c4 c5 d5 e6 Nc3 exd5 cxd5 d6"],
    ["A80", "Dutch Defense", "d4 f5"],
    ["A83", "Dutch Defense: Staunton Gambit", "d4 f5 e4 fxe4 Nc3 Nf6 Bg5"],
    ["A85", "Dutch Defense: Classical", "d4 f5 c4 Nf6 Nc3"],
    ["A90", "Dutch Defense: Classical Variation", "d4 f5 c4 Nf6 g3 e6 Bg2 Be7"],
    ["A96", "Dutch Defense: Classical, Stonewall", "d4 f5 c4 Nf6 g3 e6 Bg2 Be7 Nf3 O-O O-O d6"],
    # --- semi-open / flank replies to 1.e4
    ["B00", "King's Pawn Game", "e4"],
    ["B00", "Nimzowitsch Defense", "e4 Nc6"],
    ["B00", "Owen Defense", "e4 b6"],
    ["B00", "St. George Defense", "e4 a6"],
    ["B01", "Scandinavian Defense", "e4 d5"],
    ["B01", "Scandinavian Defense: Main Line", "e4 d5 exd5 Qxd5 Nc3 Qa5"],
    ["B01", "Scandinavian Defense: Modern Variation", "e4 d5 exd5 Nf6 d4 Nxd5"],
    ["B01", "Scandinavian Defense: Qd6 Variation", "e4 d5 exd5 Qxd5 Nc3 Qd6"],
    ["B02", "Alekhine Defense", "e4 Nf6"],
    ["B03", "Alekhine Defense: Modern Variation", "e4 Nf6 e5 Nd5 d4 d6 Nf3"],
    ["B03", "Alekhine Defense: Four Pawns Attack", "e4 Nf6 e5 Nd5 d4 d6 c4 Nb6 f4"],
    ["B06", "Modern Defense", "e4 g6"],
    ["B06", "Modern Defense: Standard", "e4 g6 d4 Bg7 Nc3 d6"],
    ["B07", "Pirc Defense", "e4 d6 d4 Nf6 Nc3"],
    ["B08", "Pirc Defense: Classical Variation", "e4 d6 d4 Nf6 Nc3 g6 Nf3 Bg7 Be2 O-O O-O"],
    ["B09", "Pirc Defense: Austrian Attack", "e4 d6 d4 Nf6 Nc3 g6 f4 Bg7 Nf3 O-O"],
    ["B10", "Caro-Kann Defense", "e4 c6"],
    ["B10", "Caro-Kann Defense: Two Knights", "e4 c6 Nc3 d5 Nf3 Bg4"],
    ["B10", "Caro-Kann Defense: Main Line", "e4 c6 d4 d5 Nc3 dxe4 Nxe4"],
    ["B12", "Caro-Kann: Advance Variation", "e4 c6 d4 d5 e5 Bf5"],
    ["B12", "Caro-Kann: Advance, Short Variation", "e4 c6 d4 d5 e5 Bf5 Nf3 e6 Be2 c5"],
    ["B13", "Caro-Kann: Exchange Variation", "e4 c6 d4 d5 exd5 cxd5"],
    ["B14", "Caro-Kann: Panov-Botvinnik Attack", "e4 c6 d4 d5 exd5 cxd5 c4 Nf6 Nc3 e6"],
    ["B18", "Caro-Kann: Classical Variation", "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5 Ng3 Bg6 h4 h6 Nf3 Nd7"],
    ["B19", "Caro-Kann: Classical, Spassky", "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5 Ng3 Bg6 h4 h6 Nf3 Nd7 h5 Bh7 Bd3 Bxd3 Qxd3 e6"],
    ["B17", "Caro-Kann: Karpov Variation", "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Nd7"],
    # --- Sicilian
    ["B20", "Sicilian Defense", "e4 c5"],
    ["B20", "Sicilian Defense: Bowdler Attack", "e4 c5 Bc4"],
    ["B20", "Sicilian Defense: Main", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3"],
    ["B21", "Sicilian: Smith-Morra Gambit", "e4 c5 d4 cxd4 c3 dxc3 Nxc3"],
    ["B21", "Sicilian: Smith-Morra Gambit, Main Line", "e4 c5 d4 cxd4 c3 dxc3 Nxc3 Nc6 Nf3 d6 Bc4 e6 O-O Nf6"],
    ["B21", "Sicilian: Grand Prix Attack", "e4 c5 f4"],
    ["B22", "Sicilian: Alapin Variation", "e4 c5 c3 Nf6 e5 Nd5 d4 cxd4 Nf3"],
    ["B23", "Sicilian: Closed", "e4 c5 Nc3 Nc6 g3 g6 Bg2 Bg7"],
    ["B27", "Sicilian: Hyper-Accelerated Dragon", "e4 c5 Nf3 g6"],
    ["B30", "Sicilian: Old Sicilian", "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4"],
    ["B31", "Sicilian: Rossolimo Attack", "e4 c5 Nf3 Nc6 Bb5 g6 Bxc6 dxc6 d3"],
    ["B33", "Sicilian: Sveshnikov Variation", "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 e5 Ndb5 d6 Bg5 a6 Na3"],
    ["B33", "Sicilian: Lasker-Pelikan Variation", "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 e5 Ndb5 d6"],
    ["B40", "Sicilian: French Variation", "e4 c5 Nf3 e6"],
    ["B41", "Sicilian: Kan Variation", "e4 c5 Nf3 e6 d4 cxd4 Nxd4 a6 c4 Nf6 Nc3 Bb4"],
    ["B45", "Sicilian: Taimanov Variation", "e4 c5 Nf3 e6 d4 cxd4 Nxd4 Nc6 Nc3 Qc7"],
    ["B50", "Sicilian: Modern Variations", "e4 c5 Nf3 d6"],
    ["B52", "Sicilian: Canal Attack", "e4 c5 Nf3 d6 Bb5 Bd7 Bxd7 Qxd7"],
    ["B56", "Sicilian: Classical Variation", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 Nc6"],
    ["B60", "Sicilian: Richter-Rauzer", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 Nc6 Bg5 e6 Qd2 a6 O-O-O"],
    ["B70", "Sicilian: Dragon Variation", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 g6"],
    ["B76", "Sicilian: Dragon, Yugoslav Attack", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 g6 Be3 Bg7 f3 O-O Qd2 Nc6"],
    ["B80", "Sicilian: Scheveningen Variation", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 e6 Be2 Be7 O-O O-O f4"],
    ["B90", "Sicilian: Najdorf Variation", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3 e5 Nb3 Be6"],
    ["B92", "Sicilian: Najdorf, Opocensky", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be2 e5 Nb3 Be7 O-O O-O"],
    ["B97", "Sicilian: Najdorf, Poisoned Pawn", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Bg5 e6 f4 Qb6 Qd2 Qxb2"],
    # --- 1.e4 e6 (French)
    ["C00", "French Defense", "e4 e6"],
    ["C00", "French Defense: Normal Variation", "e4 e6 d4 d5"],
    ["C01", "French Defense: Exchange Variation", "e4 e6 d4 d5 exd5 exd5 Nf3 Nf6 Bd3 Bd6"],
    ["C02", "French Defense: Advance Variation", "e4 e6 d4 d5 e5 c5 c3 Nc6 Nf3"],
    ["C02", "French Defense: Advance, Milner-Barry Gambit", "e4 e6 d4 d5 e5 c5 c3 Nc6 Nf3 Qb6 Bd3 cxd4 cxd4 Bd7 O-O Nxd4 Nxd4 Qxd4 Nc3"],
    ["C03", "French Defense: Tarrasch Variation", "e4 e6 d4 d5 Nd2 Nf6 e5 Nfd7 Bd3 c5 c3 Nc6 Ne2"],
    ["C10", "French Defense: Rubinstein Variation", "e4 e6 d4 d5 Nc3 dxe4 Nxe4 Nd7 Nf3 Ngf6 Nxf6 Nxf6"],
    ["C11", "French Defense: Classical Variation", "e4 e6 d4 d5 Nc3 Nf6 Bg5 Be7 e5 Nfd7 Bxe7 Qxe7"],
    ["C15", "French Defense: Winawer Variation", "e4 e6 d4 d5 Nc3 Bb4 e5 c5 a3 Bxc3 bxc3 Ne7"],
    ["C18", "French Defense: Winawer, Advance", "e4 e6 d4 d5 Nc3 Bb4 e5 c5 a3 Bxc3 bxc3 Ne7 Qg4 Qc7 Qxg7 Rg8 Qxh7 cxd4 Ne2 Nbc6"],
    # --- 1.e4 e5
    ["C20", "King's Pawn Game: Open Game", "e4 e5"],
    ["C20", "King's Pawn: Napoleon Attack", "e4 e5 Qf3"],
    ["C21", "Center Game", "e4 e5 d4 exd4 Qxd4 Nc6 Qe3"],
    ["C21", "Danish Gambit", "e4 e5 d4 exd4 c3 dxc3 Bc4 cxb2 Bxb2"],
    ["C23", "Bishop's Opening", "e4 e5 Bc4 Nf6 d3 c6"],
    ["C24", "Bishop's Opening: Berlin Defense", "e4 e5 Bc4 Nf6 d3 Nc6 Nf3"],
    ["C25", "Vienna Game", "e4 e5 Nc3 Nf6 g3"],
    ["C26", "Vienna Game: Falkbeer Variation", "e4 e5 Nc3 Nf6 Bc4 Nxe4 Qh5 Nd6 Bb3 Nc6 Nb5 g6 Qf3 f5 Qd5 Qe7"],
    ["C29", "Vienna Gambit", "e4 e5 Nc3 Nf6 f4 d5 fxe5 Nxe4 Nf3"],
    ["C30", "King's Gambit", "e4 e5 f4"],
    ["C30", "King's Gambit Declined: Classical", "e4 e5 f4 Bc5 Nf3 d6 c3 Nf6"],
    ["C31", "King's Gambit Declined: Falkbeer Countergambit", "e4 e5 f4 d5 exd5 e4 d3 Nf6 dxe4 Nxe4"],
    ["C33", "King's Gambit Accepted", "e4 e5 f4 exf4"],
    ["C33", "King's Gambit Accepted: Bishop's Gambit", "e4 e5 f4 exf4 Bc4 Nf6 Nc3"],
    ["C36", "King's Gambit Accepted: Modern Defense", "e4 e5 f4 exf4 Nf3 d5 exd5 Nf6 Bb5 c6"],
    ["C37", "King's Gambit Accepted: Quaade", "e4 e5 f4 exf4 Nf3 g5 Nc3 g4 Ne5 Nf6"],
    ["C38", "King's Gambit Accepted: Kieseritzky", "e4 e5 f4 exf4 Nf3 g5 h4 g4 Ne5 Nf6"],
    ["C40", "King's Knight Opening", "e4 e5 Nf3"],
    ["C40", "Latvian Gambit", "e4 e5 Nf3 f5 Nxe5 Qf6 d4 d6 Nc4 fxe4"],
    ["C40", "Elephant Gambit", "e4 e5 Nf3 d5 exd5 e4 Qe2 Qe7 Nd4"],
    ["C41", "Philidor Defense", "e4 e5 Nf3 d6 d4"],
    ["C41", "Philidor Defense: Hanham Variation", "e4 e5 Nf3 d6 d4 Nf6 Nc3 Nbd7 Bc4 Be7"],
    ["C42", "Petrov's Defense", "e4 e5 Nf3 Nf6 Nxe5 d6 Nf3 Nxe4"],
    ["C42", "Petrov's Defense: Classical Attack", "e4 e5 Nf3 Nf6 Nxe5 d6 Nf3 Nxe4 d4 d5 Bd3 Nc6 O-O Be7"],
    ["C43", "Petrov's Defense: Modern Attack", "e4 e5 Nf3 Nf6 d4 Nxe4 Bd3 d5 Nxe5 Nd7"],
    ["C44", "Scotch Game", "e4 e5 Nf3 Nc6 d4 exd4 Nxd4"],
    ["C44", "Scotch Gambit", "e4 e5 Nf3 Nc6 d4 exd4 Bc4 Nf6 O-O Nxe4 Re1 d5 Bxd5 Qxd5 Nc3"],
    ["C44", "Ponziani Opening", "e4 e5 Nf3 Nc6 c3 Nf6 d4 Nxe4 d5 Ne7 Nxe5 Ng6"],
    ["C44", "Ponziani: Jaenisch Counterattack", "e4 e5 Nf3 Nc6 c3 d5 Qa4 f6 exd5 Qxd5 d3"],
    ["C45", "Scotch Game: Classical Variation", "e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Bc5 Be3 Qf6 c3 Nge7 Bc4 Ne5"],
    ["C45", "Scotch Game: Mieses Variation", "e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Nf6 Nxc6 bxc6 e5 Qe7 Qe2 Nd5 c4 Ba6"],
    ["C46", "Four Knights Game", "e4 e5 Nf3 Nc6 Nc3 Nf6"],
    ["C47", "Four Knights: Scotch Variation", "e4 e5 Nf3 Nc6 Nc3 Nf6 d4 exd4 Nxd4 Bb4 Nxc6 bxc6 Bd3 d5"],
    ["C48", "Four Knights: Spanish Variation", "e4 e5 Nf3 Nc6 Nc3 Nf6 Bb5 Bb4 O-O O-O d3 Bxc3 bxc3 d6"],
    ["C46", "Halloween Gambit", "e4 e5 Nf3 Nc6 Nc3 Nf6 Nxe5 Nxe5 d4 Ng6 e5 Ng8 h4 Nxe5"],
    ["C50", "Italian Game", "e4 e5 Nf3 Nc6 Bc4 Bc5"],
    ["C50", "Italian Game: Hungarian Defense", "e4 e5 Nf3 Nc6 Bc4 Be7 d4 exd4 Nxd4 Nf6 Nc3 O-O"],
    ["C51", "Evans Gambit", "e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bxb4 c3 Ba5 d4 exd4 O-O"],
    ["C53", "Italian Game: Classical Variation", "e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d4 exd4 cxd4 Bb4 Nc3 Nxe4 O-O Bxc3 d5"],
    ["C54", "Italian Game: Giuoco Pianissimo", "e4 e5 Nf3 Nc6 Bc4 Bc5 d3 Nf6 c3 d6 O-O a6 Bb3"],
    ["C54", "Italian Game: Giuoco Pianissimo, Greco Attack", "e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d3 d6 b4 Bb6 a4 a6 Nbd2"],
    ["C55", "Two Knights Defense", "e4 e5 Nf3 Nc6 Bc4 Nf6"],
    ["C55", "Two Knights: Modern Bishop's Opening", "e4 e5 Nf3 Nc6 Bc4 Nf6 d3 Be7 O-O O-O Re1 d6"],
    ["C56", "Two Knights: Open Variation", "e4 e5 Nf3 Nc6 Bc4 Nf6 d4 exd4 O-O Nxe4 Re1 d5 Bxd5 Qxd5 Nc3 Qa5"],
    ["C57", "Two Knights: Fried Liver Attack", "e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5 exd5 Nxd5 Nxf7 Kxf7 Qf3 Ke6 Nc3 Nb4"],
    ["C57", "Two Knights: Traxler Counterattack", "e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 Bc5 Nxf7 Bxf2 Kxf2 Nxe4 Kg1 Qh4"],
    ["C58", "Two Knights: Polerio Defense", "e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5 exd5 Na5 Bb5 c6 dxc6 bxc6 Be2 h6 Nf3 e4 Ne5 Bd6"],
    # --- Ruy Lopez
    ["C60", "Ruy Lopez", "e4 e5 Nf3 Nc6 Bb5"],
    ["C60", "Ruy Lopez: Closed", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1"],
    ["C60", "Ruy Lopez: Birds Defense", "e4 e5 Nf3 Nc6 Bb5 Nd4 Nxd4 exd4 O-O c6 Bc4 Nf6"],
    ["C63", "Ruy Lopez: Schliemann Defense", "e4 e5 Nf3 Nc6 Bb5 f5 Nc3 fxe4 Nxe4 Nf6 Nxf6 Qxf6 O-O Bc5"],
    ["C64", "Ruy Lopez: Classical Defense", "e4 e5 Nf3 Nc6 Bb5 Bc5 c3 Nf6 O-O O-O d4 Bb6"],
    ["C65", "Ruy Lopez: Berlin Defense", "e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Nxe4 d4 Nd6 Bxc6 dxc6 dxe5 Nf5 Qxd8 Kxd8"],
    ["C68", "Ruy Lopez: Exchange Variation", "e4 e5 Nf3 Nc6 Bb5 a6 Bxc6 dxc6 O-O Bg4 h3 h5"],
    ["C78", "Ruy Lopez: Morphy Defense", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O b5 Bb3 Bc5 c3 d6 d4 Bb6"],
    ["C84", "Ruy Lopez: Closed, Main", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3"],
    ["C88", "Ruy Lopez: Closed, Anti-Marshall", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 O-O a4 b4 d3 d6 c3"],
    ["C89", "Ruy Lopez: Marshall Attack", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 O-O c3 d5 exd5 Nxd5 Nxe5 Nxe5 Rxe5 c6"],
    ["C92", "Ruy Lopez: Closed, Zaitsev", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3 Bb7 d4 Re8"],
    # --- 1.d4 d5 and queen's gambit family
    ["D00", "Queen's Pawn Game", "d4 d5"],
    ["D00", "Blackmar-Diemer Gambit", "d4 d5 e4 dxe4 Nc3 Nf6 f3 exf3 Nxf3 e6 Bd3"],
    ["D00", "Queen's Pawn: Chigorin Variation", "d4 d5 Nc3 Nf6 Bf4"],
    ["D00", "London System", "d4 d5 Bf4"],
    ["D01", "Richter-Veresov Attack", "d4 d5 Nc3 Nf6 Bg5 Bf5 Bxf6 exf6 e3 c6"],
    ["D02", "London System", "d4 d5 Bf4 Nf6 e3 c5 c3"],
    ["D02", "Queen's Pawn: Zukertort Variation", "d4 d5 Nf3 Nf6"],
    ["D02", "London System: Main Line", "d4 d5 Nf3 Nf6 Bf4 e6 e3 Bd6 Bg3 O-O Nbd2 c5 c3 Nc6"],
    ["D03", "Torre Attack", "d4 d5 Nf3 Nf6 Bg5 Ne4 Bf4 c5 e3 Qb6 Nbd2"],
    ["D04", "Queen's Pawn: Colle System", "d4 d5 Nf3 Nf6 e3 e6 Bd3 c5 c3 Nc6 Nbd2 Bd6 O-O O-O"],
    ["D06", "Queen's Gambit", "d4 d5 c4 e6 Nc3 Nf6"],
    ["D06", "Baltic Defense", "d4 d5 c4 Bf5 cxd5 Bxb1 Rxb1"],
    ["D07", "Chigorin Defense", "d4 d5 c4 Nc6 Nc3 dxc4 Nf3 Nf6 e4"],
    ["D08", "Albin Countergambit", "d4 d5 c4 e5 dxe5 d4 Nf3 Nc6 g3 Be6 Nbd2 Qd7"],
    ["D10", "Slav Defense", "d4 d5 c4 c6"],
    ["D11", "Slav Defense: Modern Line", "d4 d5 c4 c6 Nf3 Nf6 e3 Bf5 Nc3 e6 Nh4 Bg6"],
    ["D15", "Slav Defense: Chebanenko Variation", "d4 d5 c4 c6 Nf3 Nf6 Nc3 a6 c5 g6"],
    ["D17", "Slav Defense: Czech Variation", "d4 d5 c4 c6 Nf3 Nf6 Nc3 dxc4 a4 Bf5 e3 e6 Bxc4 Bb4"],
    ["D20", "Queen's Gambit Accepted", "d4 d5 c4 dxc4"],
    ["D20", "Queen's Gambit Accepted: Central Variation", "d4 d5 c4 dxc4 e4 Nf6 e5 Nd5 Bxc4 Nb6 Bb3 Nc6"],
    ["D24", "Queen's Gambit Accepted: Modern", "d4 d5 c4 dxc4 Nf3 Nf6 Nc3 a6 e4 b5 Be2 e6"],
    ["D30", "Queen's Gambit Declined", "d4 d5 c4 e6"],
    ["D35", "Queen's Gambit Declined: Exchange Variation", "d4 d5 c4 e6 Nc3 Nf6 cxd5 exd5 Bg5 Be7 e3 O-O Bd3 Nbd7"],
    ["D37", "Queen's Gambit Declined: Classical", "d4 d5 c4 e6 Nc3 Nf6 Nf3 Be7 Bf4 O-O e3 Nbd7"],
    ["D43", "Semi-Slav Defense", "d4 d5 c4 c6 Nf3 Nf6 Nc3 e6 e3 Nbd7 Bd3 dxc4 Bxc4 b5 Bd3 a6"],
    ["D43", "Semi-Slav: Moscow Variation", "d4 d5 c4 e6 Nc3 Nf6 Nf3 c6 Bg5 h6 Bh4 dxc4 e4 g5 Bg3 b5"],
    ["D45", "Semi-Slav: Meran", "d4 d5 c4 c6 Nf3 Nf6 Nc3 e6 e3 Nbd7 Bd3 dxc4 Bxc4 b5 Bd3 Bb7 O-O a6 e4 c5"],
    ["D50", "Queen's Gambit Declined: Modern", "d4 d5 c4 e6 Nc3 Nf6 Bg5 Nbd7 e3 c6 Nf3 Qa5"],
    ["D52", "Queen's Gambit Declined: Cambridge Springs", "d4 d5 c4 e6 Nc3 Nf6 Bg5 Nbd7 e3 c6 Nf3 Qa5 Nd2 Bb4 Qc2 O-O Bd3 dxc4 Bxf6 Nxf6"],
    ["D60", "Queen's Gambit Declined: Orthodox", "d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O Nf3 Nbd7 Rc1 c6 Bd3 dxc4 Bxc4 Nd5"],
    ["D70", "Neo-Grunfeld Defense", "d4 Nf6 c4 g6 f3 d5 cxd5 Nxd5 e4 Nb6"],
    ["D80", "Grunfeld Defense", "d4 Nf6 c4 g6 Nc3 d5"],
    ["D85", "Grunfeld Defense: Exchange Variation", "d4 Nf6 c4 g6 Nc3 d5 cxd5 Nxd5 e4 Nxc3 bxc3 Bg7 Nf3 c5 Be3 Qa5 Qd2 O-O Rc1"],
    ["D90", "Grunfeld Defense: Three Knights", "d4 Nf6 c4 g6 Nc3 d5 Nf3 Bg7 Qb3 dxc4 Qxc4 O-O e4 Bg4"],
    # --- Catalan / Indian systems
    ["E00", "Catalan Opening", "d4 Nf6 c4 e6 g3 d5 Bg2 Be7 Nf3 O-O O-O dxc4"],
    ["E04", "Catalan Opening: Open Defense", "d4 Nf6 c4 e6 g3 d5 Bg2 dxc4 Nf3 a6 O-O Nc6 Qc2"],
    ["E11", "Bogo-Indian Defense", "d4 Nf6 c4 e6 Nf3 Bb4 Bd2 Qe7 g3 Nc6 Nc3 Bxc3 Bxc3 Ne4"],
    ["E12", "Queen's Indian Defense", "d4 Nf6 c4 e6 Nf3 b6 g3 Bb7 Bg2 Be7 O-O O-O Nc3 Ne4"],
    ["E15", "Queen's Indian: Fianchetto", "d4 Nf6 c4 e6 Nf3 b6 g3 Ba6 b3 Bb4 Bd2 Be7 Bg2 c6"],
    ["E20", "Nimzo-Indian Defense", "d4 Nf6 c4 e6 Nc3 Bb4"],
    ["E32", "Nimzo-Indian: Classical Variation", "d4 Nf6 c4 e6 Nc3 Bb4 Qc2 O-O a3 Bxc3 Qxc3 b6 Bg5 Bb7"],
    ["E40", "Nimzo-Indian: Rubinstein System", "d4 Nf6 c4 e6 Nc3 Bb4 e3 O-O Bd3 d5 Nf3 c5 O-O Nc6 a3 Bxc3 bxc3 dxc4 Bxc4 Qc7"],
    ["E60", "King's Indian Defense", "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6"],
    ["E60", "King's Indian Defense: Fianchetto", "d4 Nf6 c4 g6 g3 Bg7 Bg2 O-O Nc3 d6 Nf3 Nbd7 O-O e5"],
    ["E70", "King's Indian Defense: Normal Variation", "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O Be2 e5 O-O Nc6 d5 Ne7"],
    ["E73", "King's Indian Defense: Averbakh", "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Be2 O-O Bg5 c5 d5 e6"],
    ["E80", "King's Indian Defense: Samisch Variation", "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 f3 O-O Be3 Nc6 Nge2 a6 Qd2 Rb8"],
    ["E90", "King's Indian Defense: Classical", "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O Be2 e5 O-O Na6 Re1 c6 Bf1 Bg4"],
    ["E97", "King's Indian Defense: Mar del Plata", "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O Be2 e5 O-O Nc6 d5 Ne7 Ne1 Nd7 Be3 f5 f3 f4 Bf2 g5"],
]


# ============================================================================
# LICHESS (lila) MATHS — Expected Points, per-move accuracy, volatility weighting
# ============================================================================
def cp_to_win_prob(cp_white):
    """lila winning chances: 50 + 50 * (2 / (1 + exp(-0.00368208 * cp)) - 1)  (white POV, 0..100)."""
    if cp_white is None:
        return 50.0
    cp_clamped = max(-10000.0, min(10000.0, float(cp_white)))
    return 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * cp_clamped)) - 1.0)


def pov_win_prob(cp_white, mover_is_white):
    w_prob = cp_to_win_prob(cp_white)
    return w_prob if mover_is_white else (100.0 - w_prob)


def pov_cp(cp_white, mover_is_white):
    v = float(cp_white) if cp_white is not None else 0.0
    return v if mover_is_white else -v


def lichess_move_accuracy(win_before, win_after):
    """lila AccuracyPercent.fromWinPercents (incl. the +1 uncertainty bonus), mover POV."""
    diff = max(0.0, float(win_before) - float(win_after))
    raw = 103.1668100711649 * math.exp(-0.04354415386753951 * diff) - 3.166924740191411 + 1.0
    return round(max(0.0, min(100.0, raw)), 1)


def _std_dev(values):
    if not values:
        return 0.0
    mean = sum(values) / float(len(values))
    var = sum((x - mean) ** 2 for x in values) / float(len(values))
    return math.sqrt(var)


def volatility_weights(win_series, n_moves):
    """
    lila volatility weights. `win_series` = win% (any single POV) of the position BEFORE move 1
    followed by the win% after every move (length n_moves + 1). Window = clamp(n/10, 2, 8),
    padded at the start with (window - 2) copies of the first value; weight = clamp(stddev, 0.5, 12).
    Returns one weight per move.
    """
    n_moves = int(n_moves)
    if n_moves <= 0:
        return []
    series = list(win_series) if win_series else [50.0] * (n_moves + 1)
    while len(series) < n_moves + 1:
        series.append(series[-1])
    win_sz = max(2, min(8, n_moves // 10))
    seq = [series[0]] * (win_sz - 2) + series
    weights = []
    for i in range(n_moves):
        window = seq[i:i + win_sz]
        weights.append(max(0.5, min(12.0, _std_dev(window))))
    return weights


def weighted_game_accuracy(move_accuracies, weights=None):
    """lila game accuracy: mean of (volatility-weighted arithmetic mean, harmonic mean)."""
    if not move_accuracies:
        return 0.0
    vals = [max(0.1, min(100.0, float(a))) for a in move_accuracies]
    if weights is None or len(weights) != len(vals):
        weights = [1.0] * len(vals)
    w_sum = sum(weights)
    w_mean = sum(v * w for v, w in zip(vals, weights)) / float(w_sum)
    h_mean = float(len(vals)) / sum(1.0 / v for v in vals)
    return round(max(0.0, min(100.0, 0.5 * (w_mean + h_mean))), 1)


def lichess_game_accuracy(move_accuracies, win_probs_series=None):
    """
    Backwards-compatible v3 entry point. `win_probs_series` (optional) may be the win% series of
    the same side after each of its own moves; volatility weights are derived from it lila-style.
    """
    if not move_accuracies:
        return 0.0
    vals = [max(0.1, min(100.0, float(a))) for a in move_accuracies]
    if len(vals) < 4:
        return round(sum(vals) / float(len(vals)), 1)
    weights = None
    if win_probs_series and len(win_probs_series) >= len(vals):
        weights = volatility_weights([win_probs_series[0]] + list(win_probs_series[:len(vals)]), len(vals))
    return weighted_game_accuracy(vals, weights)


def mate_in_from_cp(cp):
    """Decode app.py's mate encoding  score = +/-(10000 - abs(m) * 100).  Returns m (>= 1) or None if not a mate score."""
    try:
        a = abs(float(cp))
    except Exception:
        return None
    if a < MATE_CP:
        return None
    return max(1, int(round((MATE_BASE - a) / 100.0)))


def _effective_drop(win_drop, cpl_loss, cp_before_pov, cp_after_pov, is_exact_best):
    """
    Win%-drop corrected for lopsided positions, where the Lichess sigmoid is almost flat (a 150 cp slip at -9.0
    only moves Win% by ~0.5%).  Used for per-move accuracy only:  max(win_drop, damped centipawn-loss equivalent).
    100 cp ~= 9.2 Win% near equality; the equivalent is damped as the position becomes decided, and damped further
    when the mover is far ahead and stays far ahead (staying +7 after being +9 is not a real error).
    """
    if is_exact_best:
        return win_drop
    if abs(cp_before_pov) >= MATE_CP or abs(cp_after_pov) >= MATE_CP:
        return win_drop
    a = abs(cp_before_pov)
    damp = 1.0 if a <= 300.0 else max(0.55, 1.0 - 0.45 * (a - 300.0) / 900.0)
    if cp_before_pov >= WINNER_SECURE_BEFORE and cp_after_pov >= WINNER_SECURE_AFTER:
        damp *= 0.6
    return max(win_drop, cpl_loss * 0.092 * damp)


def estimate_performance_elo(accuracy_pct, acpl, counts=None, base_elo=None, opponent_elo=None, result=None):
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

def phase_grade(acpl):
    if acpl is None:
        return "--"
    if acpl <= 18:
        return "A+"
    if acpl <= 38:
        return "A"
    if acpl <= 68:
        return "B"
    if acpl <= 115:
        return "C"
    return "D"


# ============================================================================
# OPENING BOOK INDEX (transposition-safe 4-field FEN keys)
# ============================================================================
def _board_fen_key(board):
    parts = board.fen().split(" ")
    return " ".join(parts[:4])


def _iter_opening_items(openings_list):
    """Accepts [eco, name, moves] lists/tuples and dicts with eco/name/(moves|pgn)."""
    for item in (openings_list or []):
        if isinstance(item, dict):
            eco = item.get("eco") or item.get("ECO") or ""
            name = item.get("name") or item.get("Name") or ""
            mv = item.get("moves") or item.get("pgn") or item.get("Moves") or ""
            yield str(eco), str(name), str(mv)
        elif isinstance(item, (list, tuple)) and len(item) >= 3:
            yield str(item[0]), str(item[1]), str(item[2])


def _opening_tokens(moves_str):
    toks = []
    for raw in str(moves_str).replace("\n", " ").split():
        t = raw.strip()
        if not t:
            continue
        if "." in t:                      # "1.e4" -> "e4", "12..." -> ""
            t = t.split(".")[-1]
        if not t or t[0].isdigit() or t in ("*", "1-0", "0-1", "1/2-1/2"):
            continue
        toks.append(t)
    return toks


def build_opening_fen_index(openings_list):
    """
    Returns {4-field FEN key: (eco, name)}.
    The line that ENDS on a position names it (longest name wins between two such lines);
    positions that are only passed through by a line fall back to the first line seen.
    """
    prefix_map = {}
    exact_map = {}
    combined = [list(x) for x in CORE_BOOK_FALLBACK]
    for eco, name, mv in _iter_opening_items(openings_list):
        combined.append([eco, name, mv])

    for item in combined:
        eco, name, moves_str = str(item[0]), str(item[1]), str(item[2]).strip()
        if not moves_str:
            continue
        b = chess.Board()
        last_key = None
        parsed_ok = True
        for tok in _opening_tokens(moves_str):
            try:
                b.push(b.parse_san(tok))
            except Exception:
                parsed_ok = False
                break
            last_key = _board_fen_key(b)
            if last_key not in prefix_map:
                prefix_map[last_key] = (eco, name)
        if last_key is not None and parsed_ok:
            cur = exact_map.get(last_key)
            if cur is None or len(name) > len(cur[1]):
                exact_map[last_key] = (eco, name)

    fen_map = dict(prefix_map)
    fen_map.update(exact_map)
    return fen_map



# ============================================================================
# LIGHTWEIGHT BOARD GEOMETRY  (occ = {square: (color, piece_type)})
# Pure-Python, no legal-move generation -> a full SEE costs a few dozen microseconds.
# Squares follow python-chess: a1 = 0, h1 = 7, a8 = 56, h8 = 63.
# ============================================================================
_KNIGHT_OFFS = ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2))
_KING_OFFS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))
_ORTHO = ((1, 0), (-1, 0), (0, 1), (0, -1))
_DIAG = ((1, 1), (1, -1), (-1, 1), (-1, -1))
_ALL_DIRS = _ORTHO + _DIAG
_SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)


def _sq_name(sq):
    return "abcdefgh"[sq & 7] + str((sq >> 3) + 1)


def _occ_of(board):
    occ = {}
    for sq, p in board.piece_map().items():
        occ[sq] = (p.color, p.piece_type)
    return occ


def _king_squares(occ):
    ks = {}
    for sq, v in occ.items():
        if v[1] == chess.KING:
            ks[v[0]] = sq
    return ks


def _material(occ, color):
    total = 0
    for v in occ.values():
        if v[0] == color and v[1] != chess.KING:
            total += PIECE_VALUES[v[1]]
    return total


def _attackers(occ, sq, color):
    """Squares of `color` pieces that attack `sq` under the given occupancy (x-rays appear as pieces are removed)."""
    res = []
    f0 = sq & 7
    r0 = sq >> 3
    pr = r0 - 1 if color == chess.WHITE else r0 + 1
    if 0 <= pr <= 7:
        for df in (-1, 1):
            pf = f0 + df
            if 0 <= pf <= 7:
                s = pr * 8 + pf
                v = occ.get(s)
                if v is not None and v[0] == color and v[1] == chess.PAWN:
                    res.append(s)
    for df, dr in _KNIGHT_OFFS:
        f = f0 + df
        r = r0 + dr
        if 0 <= f <= 7 and 0 <= r <= 7:
            s = r * 8 + f
            v = occ.get(s)
            if v is not None and v[0] == color and v[1] == chess.KNIGHT:
                res.append(s)
    for df, dr in _KING_OFFS:
        f = f0 + df
        r = r0 + dr
        if 0 <= f <= 7 and 0 <= r <= 7:
            s = r * 8 + f
            v = occ.get(s)
            if v is not None and v[0] == color and v[1] == chess.KING:
                res.append(s)
    for df, dr in _ALL_DIRS:
        diag_dir = (df != 0 and dr != 0)
        f = f0 + df
        r = r0 + dr
        while 0 <= f <= 7 and 0 <= r <= 7:
            s = r * 8 + f
            v = occ.get(s)
            if v is not None:
                if v[0] == color and (v[1] == chess.QUEEN or v[1] == (chess.BISHOP if diag_dir else chess.ROOK)):
                    res.append(s)
                break
            f += df
            r += dr
    return res


def _piece_attacks(occ, sq):
    """Squares attacked by the piece on `sq` (a blocker square is included; own pieces too)."""
    color, pt = occ[sq]
    f0 = sq & 7
    r0 = sq >> 3
    out = []
    if pt == chess.PAWN:
        r = r0 + (1 if color == chess.WHITE else -1)
        if 0 <= r <= 7:
            for df in (-1, 1):
                f = f0 + df
                if 0 <= f <= 7:
                    out.append(r * 8 + f)
    elif pt == chess.KNIGHT or pt == chess.KING:
        for df, dr in (_KNIGHT_OFFS if pt == chess.KNIGHT else _KING_OFFS):
            f = f0 + df
            r = r0 + dr
            if 0 <= f <= 7 and 0 <= r <= 7:
                out.append(r * 8 + f)
    else:
        dirs = _DIAG if pt == chess.BISHOP else (_ORTHO if pt == chess.ROOK else _ALL_DIRS)
        for df, dr in dirs:
            f = f0 + df
            r = r0 + dr
            while 0 <= f <= 7 and 0 <= r <= 7:
                s = r * 8 + f
                out.append(s)
                if s in occ:
                    break
                f += df
                r += dr
    return out


def _is_pinned_off_line(occ, a_sq, target, color, king_sq):
    """
    True when the `color` piece on a_sq is ABSOLUTELY pinned to its king (under the current occupancy)
    and a capture on `target` would take it off the pin line (so the capture is illegal).
    """
    if king_sq is None or a_sq == king_sq:
        return False
    kf = king_sq & 7
    kr = king_sq >> 3
    dfx = (a_sq & 7) - kf
    dry = (a_sq >> 3) - kr
    if not (dfx == 0 or dry == 0 or abs(dfx) == abs(dry)):
        return False
    sdf = (dfx > 0) - (dfx < 0)
    sdr = (dry > 0) - (dry < 0)
    f = kf + sdf
    r = kr + sdr
    while (f, r) != (a_sq & 7, a_sq >> 3):          # squares between king and piece must be empty
        if (r * 8 + f) in occ:
            return False
        f += sdf
        r += sdr
    f = (a_sq & 7) + sdf
    r = (a_sq >> 3) + sdr
    while 0 <= f <= 7 and 0 <= r <= 7:
        v = occ.get(r * 8 + f)
        if v is not None:
            if v[0] != color:
                diag_dir = (sdf != 0 and sdr != 0)
                if v[1] == chess.QUEEN or (diag_dir and v[1] == chess.BISHOP) or ((not diag_dir) and v[1] == chess.ROOK):
                    tf = (target & 7) - kf
                    tr = (target >> 3) - kr
                    return (tf * sdr - tr * sdf) != 0       # target not on the pin line -> illegal
            return False
        f += sdf
        r += sdr
    return False


def _lva(occ, target, side, ksqs, only_from=None):
    """Least valuable *legal-ish* attacker of `target` for `side` (pin-aware, king only if target undefended)."""
    cands = []
    for a in _attackers(occ, target, side):
        if only_from is not None and a not in only_from:
            continue
        pt = occ[a][1]
        cands.append((PIECE_VALUES[pt], a, pt))
    cands.sort()
    for _val, a, pt in cands:
        if pt == chess.KING:
            tmp = dict(occ)
            del tmp[a]
            if _attackers(tmp, target, not side):
                continue
            return a, pt
        if _is_pinned_off_line(occ, a, target, side, ksqs.get(side)):
            continue
        return a, pt
    return None


def _swap_from(occ, ksqs, from_sq, target):
    """
    Exact swap-list SEE for the capture `from_sq x target`. Handles x-ray / battery attackers revealed as
    pieces leave, absolute pins, king-capture safety, and promotion recaptures (+8 for a pawn that promotes).
    Returns the net material gain (can be negative) for the side that makes the first capture.
    """
    first = occ[from_sq]
    side = first[0]
    victim = occ.get(target)
    cur = dict(occ)
    gain = [PIECE_VALUES[victim[1]] if victim else 0]
    last_rank = (target >> 3) in (0, 7)
    placed_pt = first[1]
    on_val = PIECE_VALUES[first[1]]
    if first[1] == chess.PAWN and last_rank:
        gain[0] += 8
        placed_pt = chess.QUEEN
        on_val = 9
    del cur[from_sq]
    cur[target] = (side, placed_pt)

    while len(gain) < 34:
        side = not side
        nxt = _lva(cur, target, side, ksqs)
        if nxt is None:
            break
        a_sq, a_pt = nxt
        bonus = 0
        new_pt = a_pt
        new_val = PIECE_VALUES[a_pt]
        if a_pt == chess.PAWN and last_rank:
            bonus = 8
            new_pt = chess.QUEEN
            new_val = 9
        gain.append(on_val + bonus - gain[-1])
        del cur[a_sq]
        cur[target] = (side, new_pt)
        on_val = new_val

    d = len(gain) - 1
    while d > 0:
        gain[d - 1] = -max(-gain[d - 1], gain[d])
        d -= 1
    return gain[0]


def _first_capturers(occ, target, side, ksqs, only_from=None):
    """Every pin-aware, king-safe first capturer of `target` for `side`."""
    out = []
    for a in _attackers(occ, target, side):
        if only_from is not None and a not in only_from:
            continue
        pt = occ[a][1]
        if pt == chess.KING:
            tmp = dict(occ)
            del tmp[a]
            if _attackers(tmp, target, not side):
                continue
        elif _is_pinned_off_line(occ, a, target, side, ksqs.get(side)):
            continue
        out.append(a)
    return out


def see_on_square(occ, target, side, ksqs, legal_from=None):
    """
    Net material `side` wins by capturing the enemy piece on `target` with best play on both sides
    (>= 0: `side` may always decline the capture). Every valid first capturer is tried (recaptures use
    the usual least-valuable-attacker order); `legal_from` optionally restricts the FIRST capturer to a
    set of squares (used when real legal moves are known, e.g. when the capturer is in check).
    """
    victim = occ.get(target)
    if victim is None or victim[0] == side:
        return 0
    best = 0
    for a in _first_capturers(occ, target, side, ksqs, legal_from):
        g = _swap_from(occ, ksqs, a, target)
        if g > best:
            best = g
    return best


def static_exchange_eval(board_after_move, target_square):
    """
    v3-compatible public helper: material the side TO MOVE wins by capturing the piece on `target_square`.
    (Now x-ray, pin and promotion aware; first capturer restricted to genuinely legal captures.)
    """
    occ = _occ_of(board_after_move)
    ksqs = _king_squares(occ)
    tv = occ.get(target_square)
    if tv is None or tv[0] == board_after_move.turn:
        return 0
    legal_from = set()
    for mv in board_after_move.legal_moves:
        if mv.to_square == target_square:
            legal_from.add(mv.from_square)
    if not legal_from:
        return 0
    return see_on_square(occ, target_square, board_after_move.turn, ksqs, legal_from)


def find_overloaded_defenders(occ, defender_color, ksqs):
    """
    Pieces of `defender_color` that are the SOLE thing keeping >= 2 attacked pieces safe
    (remove the defender and each of them would lose material).
    Returns {defender_square: [protected_square, ...]} for defenders protecting two or more.
    """
    atk = not defender_color
    needs = {}
    for sq, v in occ.items():
        if v[0] != defender_color or v[1] == chess.KING:
            continue
        if not _attackers(occ, sq, atk):
            continue
        if see_on_square(occ, sq, atk, ksqs) > 0:
            continue                                   # already hanging, not a "defended" piece
        for d in _attackers(occ, sq, defender_color):
            if occ[d][1] == chess.KING:
                continue
            tmp = dict(occ)
            del tmp[d]
            if see_on_square(tmp, sq, atk, ksqs) > 0:
                needs.setdefault(d, []).append(sq)
    return dict((d, lst) for d, lst in needs.items() if len(lst) >= 2)




# ============================================================================
# SMART ANALYSIS: ADAPTIVE POSITION COMPLEXITY SCORER
# Decides whether a position is Book, Forced, Simple, Standard, or Sharp
# so Stockfish spends extra depth (+2..+4) on tactical/critical moments and
# breezes through trivial/book moves on 1GB RAM / Pentium PCs.
# ============================================================================
_MATE1_CACHE = {}


def _mate_plausible(occ, ks, attacker):
    """Cheap pre-filter: a mate-in-1 needs a boxed-in defending king (<= 3 flight squares)."""
    defender = not attacker
    k = ks.get(defender)
    if k is None:
        return False
    kf = k & 7
    kr = k >> 3
    flights = 0
    for df, dr in _KING_OFFS:
        f = kf + df
        r = kr + dr
        if not (0 <= f <= 7 and 0 <= r <= 7):
            continue
        s = r * 8 + f
        v = occ.get(s)
        if v is not None and v[0] == defender:
            continue
        if _attackers(occ, s, attacker):
            continue
        flights += 1
        if flights > 3:
            return False
    return True


def _has_mate_in_one(board, attacker_color):
    """
    Whether `attacker_color` has a checkmate-in-1 right now (returns SAN or None).
    v5.2: cheap king-flight pre-filter + per-position cache + moves collected before push/pop
    (the mate scan used to run for every classified move).
    """
    sim = board.copy(stack=False)
    if sim.turn != attacker_color:
        sim.turn = attacker_color
        sim.ep_square = None
        if sim.is_check():
            return None
    occ = _occ_of(sim)
    if not _mate_plausible(occ, _king_squares(occ), attacker_color):
        return None
    key = (sim.fen(), attacker_color)
    if key in _MATE1_CACHE:
        return _MATE1_CACHE[key]
    result = None
    for mv in list(sim.legal_moves):
        if not sim.gives_check(mv):
            continue
        sim.push(mv)
        is_m = sim.is_checkmate()
        sim.pop()
        if is_m:
            result = _move_label(sim, mv)
            break
    if len(_MATE1_CACHE) > 4000:
        _MATE1_CACHE.clear()
    _MATE1_CACHE[key] = result
    return result


def assess_position_complexity(board, opening_fen_index=None, ply_number=0, prev_cp_white=None, curr_cp_hint=None):
    """
    Classify position complexity for Smart Analysis adaptive depth.
    Returns dict: {"tier": "forced"|"book"|"simple"|"standard"|"sharp", "depth_delta": int, "reason": str}
    """
    if board.is_game_over():
        return {"tier": "forced", "depth_delta": -4, "reason": "Game over"}

    legal_cnt = board.legal_moves.count()
    if legal_cnt <= 1:
        return {"tier": "forced", "depth_delta": -4, "reason": "Only legal move"}

    if opening_fen_index and ply_number <= 18:
        if _board_fen_key(board) in opening_fen_index:
            return {"tier": "book", "depth_delta": -3, "reason": "Opening theory"}

    occ = _occ_of(board)
    ks = _king_squares(occ)
    w_mat = _material(occ, chess.WHITE)
    b_mat = _material(occ, chess.BLACK)
    mat_diff = abs(w_mat - b_mat)
    non_pawn_cnt = sum(1 for v in occ.values() if v[1] not in (chess.PAWN, chess.KING))

    # Sharpness signals
    sharp_score = 0
    reasons = []

    if board.is_check():
        sharp_score += 3
        reasons.append("king in check")

    # Count attacked non-pawn pieces & winning captures (tactical tension)
    tension_pieces = 0
    hanging_pieces = 0
    turn = board.turn
    opp = not turn
    for sq, v in occ.items():
        if v[1] in (chess.PAWN, chess.KING):
            continue
        other = not v[0]
        if _attackers(occ, sq, other):
            tension_pieces += 1
            if v[0] == opp and see_on_square(occ, sq, turn, ks) >= 2:
                hanging_pieces += 1
            elif v[0] == turn and see_on_square(occ, sq, opp, ks) >= 2:
                hanging_pieces += 1

    if hanging_pieces >= 1:
        sharp_score += 2
        reasons.append("hanging/sacrifice tension")
    if tension_pieces >= 3:
        sharp_score += 2
        reasons.append("high piece tension")

    # King-zone attack pressure: heavy pieces (Queen/Rook/Bishop/Knight) attacking near enemy King
    for def_side in (chess.WHITE, chess.BLACK):
        atk_side = not def_side
        ksq = ks.get(def_side)
        if ksq is None:
            continue
        kf, kr = ksq & 7, ksq >> 3
        zone = [ksq]
        for df, dr in _KING_OFFS:
            nf, nr = kf + df, kr + dr
            if 0 <= nf <= 7 and 0 <= nr <= 7:
                zone.append(nr * 8 + nf)
        heavy_attackers = set()
        for zsq in zone:
            for a in _attackers(occ, zsq, atk_side):
                if occ[a][1] in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
                    heavy_attackers.add(a)
        has_queen_near = any(occ[a][1] == chess.QUEEN for a in heavy_attackers)
        if len(heavy_attackers) >= 3 or (has_queen_near and len(heavy_attackers) >= 2):
            sharp_score += 2
            reasons.append("king-zone attack")
            break

    # Check if previous ply had a sharp eval swing or was near a critical balance
    if prev_cp_white is not None and curr_cp_hint is not None:
        if abs(float(prev_cp_white) - float(curr_cp_hint)) >= 120.0:
            sharp_score += 2
            reasons.append("eval swing")

    # Late pawn/king endgame races need slightly deeper horizon for promotion accuracy
    if non_pawn_cnt <= 2 and mat_diff <= 2 and len(occ) >= 4:
        sharp_score += 2
        reasons.append("endgame promotion race")

    # Trivial mop-up check (up >= 10 material, no check, no hanging queen/rook)
    if mat_diff >= 10 and not board.is_check() and hanging_pieces == 0 and non_pawn_cnt >= 2:
        return {"tier": "simple", "depth_delta": -2, "reason": "Decided material advantage"}

    if sharp_score >= 4:
        return {"tier": "sharp", "depth_delta": 3, "reason": ", ".join(reasons[:2]) or "critical tactical position"}
    if sharp_score >= 2:
        return {"tier": "sharp", "depth_delta": 2, "reason": ", ".join(reasons[:2]) or "tactical tension"}
    if tension_pieces == 0 and legal_cnt <= 22:
        return {"tier": "simple", "depth_delta": -1, "reason": "Quiet position"}
    return {"tier": "standard", "depth_delta": 0, "reason": "Balanced position"}


# ============================================================================
# SACRIFICE DETECTOR (Mute exchange + Active piece offer + Counter-attack sacrifice)
# ============================================================================
def _new_threats(occ_before, occ_after, mover, ksqs_before, ksqs_after):
    """
    Enemy pieces the mover newly threatens to win (SEE-based) after the move.
    Returns {enemy_square: net_gain}. A check is reported separately by the caller.
    """
    opp = not mover
    before = {}
    for sq, v in occ_before.items():
        if v[0] == opp and v[1] != chess.KING and _attackers(occ_before, sq, mover):
            before[sq] = see_on_square(occ_before, sq, mover, ksqs_before)
    after = {}
    for sq, v in occ_after.items():
        if v[0] == opp and v[1] != chess.KING and _attackers(occ_after, sq, mover):
            g = see_on_square(occ_after, sq, mover, ksqs_after)
            if g >= 1 and g > before.get(sq, 0):
                after[sq] = g
    return after


def _empty_sac(creates_threat=False, was_in_check=False, gives_check=False):
    return {
        "is_sacrifice": False, "sac_type": "none", "is_active": False,
        "net_offer": 0, "sac_piece": "", "creates_threat": creates_threat,
        "was_in_check": was_in_check, "gives_check": gives_check,
        "sac_square": None, "sac_value": 0, "threat_value": 0,
        "is_check_block": False, "only_king_captures": False,
        "refutation": None,
    }




def _refute_capture(board_after, cap_mv, mover_color, opp, opp_name):
    """Our best immediate tactical answer to ONE specific capture (mate / check-fork / wins queen / wins rook)."""
    cap_san = _move_label(board_after, cap_mv)
    b_taken = board_after.copy(stack=False)
    b_taken.push(cap_mv)
    best_ref = None
    for reply in list(b_taken.legal_moves):
        cap_target = b_taken.piece_at(reply.to_square)
        cap_val = PIECE_VALUES.get(cap_target.piece_type, 0) if cap_target else 0
        gives = b_taken.gives_check(reply)
        if not gives and cap_val < 5:
            continue                                   # only checks and big captures can refute (speed gate)
        b_rep = b_taken.copy(stack=False)
        b_rep.push(reply)
        reply_san = _move_label(b_taken, reply, b_rep)
        meta = {"cap_uci": cap_mv.uci(), "reply_uci": reply.uci(), "cap_label": cap_san, "reply_label": reply_san}

        # 1. Immediate checkmate (e.g. gxf3 Rxh2#)
        if b_rep.is_checkmate():
            out = {"kind": "mate", "priority": 100,
                   "text": "If %s takes with %s, %s is checkmate." % (opp_name, cap_san, reply_san)}
            out.update(meta)
            return out

        # 2. Winning check + fork of the king and a rook/queen (e.g. fxg3 Qxg3+ forks king and rook)
        if b_rep.is_check():
            occ_r = _occ_of(b_rep)
            ks_r = _king_squares(occ_r)
            f_sq = reply.to_square
            fv = occ_r.get(f_sq)
            if fv is not None and fv[1] != chess.KING:
                f_targets = []
                for t in _piece_attacks(occ_r, f_sq):
                    tv = occ_r.get(t)
                    if tv is None or tv[0] != opp:
                        continue
                    if tv[1] == chess.KING:
                        f_targets.append((100, _pn(tv[1]), _sq_name(t)))
                    elif tv[1] != chess.PAWN:
                        if PIECE_VALUES[tv[1]] > PIECE_VALUES[fv[1]] or not _attackers(occ_r, t, opp):
                            f_targets.append((PIECE_VALUES[tv[1]], _pn(tv[1]), _sq_name(t)))
                        elif tv[1] in (chess.QUEEN, chess.ROOK) and _swap_from(occ_r, ks_r, f_sq, t) >= 2:
                            f_targets.append((PIECE_VALUES[tv[1]], _pn(tv[1]), _sq_name(t)))
                if len(f_targets) >= 2:
                    legal_cap_r = set(m.from_square for m in b_rep.legal_moves if m.to_square == f_sq)
                    see_loss = see_on_square(occ_r, f_sq, opp, ks_r, legal_cap_r) if legal_cap_r else 0
                    if see_loss < PIECE_VALUES[fv[1]]:
                        f_targets.sort(key=lambda x: -x[0])
                        mover_name = "White" if mover_color == chess.WHITE else "Black"
                        loot = [t for t in f_targets if t[1] != "king"]
                        cand = {"kind": "fork", "priority": 90,
                                "text": "If %s takes with %s, %s forks the %s and %s." % (
                                    opp_name, cap_san, reply_san, f_targets[0][1], f_targets[1][1]),
                                "payoff": ("%s must answer the check first, and then %s wins the %s on %s." % (
                                    opp_name, mover_name, loot[0][1], loot[0][2])) if loot else ""}
                        cand.update(meta)
                        if best_ref is None or cand["priority"] > best_ref["priority"]:
                            best_ref = cand

        # 3 / 4. Cleanly wins the enemy queen / rook (e.g. 19. cxd4 Rxf7)
        if cap_val >= 5:
            occ_r = _occ_of(b_rep)
            ks_r = _king_squares(occ_r)
            legal_cap_r = set(m.from_square for m in b_rep.legal_moves if m.to_square == reply.to_square)
            see_loss = see_on_square(occ_r, reply.to_square, opp, ks_r, legal_cap_r) if legal_cap_r else 0
            if cap_val >= 9 and cap_val - see_loss >= 4:
                cand = {"kind": "win_queen", "priority": 95,
                        "text": "If %s takes with %s, %s wins the queen." % (opp_name, cap_san, reply_san)}
                cand.update(meta)
                if best_ref is None or cand["priority"] > best_ref["priority"]:
                    best_ref = cand
            elif cap_val < 9 and cap_val - see_loss >= 3:
                cand = {"kind": "win_rook", "priority": 70,
                        "text": "If %s takes with %s, %s wins the rook." % (opp_name, cap_san, reply_san)}
                cand.update(meta)
                if best_ref is None or cand["priority"] > best_ref["priority"]:
                    best_ref = cand
    return best_ref


def simulate_sacrifice_refutation(board_after, sac_square, mover_color):
    """
    Simulate the opponent's legal captures on `sac_square` (cheapest first, at most 4) and look for our
    immediate tactical answer (mate / check-fork / wins queen / wins rook).
    Returns None when the CHEAPEST capture is not refuted; otherwise the refutation of the cheapest capture with
      "complete": True only if EVERY examined capture is refuted too  (so the sacrifice is concretely proven),
      "captures": number of legal captures,  plus "cap_uci"/"reply_uci"/"cap_label"/"reply_label".
    """
    opp = not mover_color
    opp_name = "White" if opp == chess.WHITE else "Black"
    caps = []
    for mv in board_after.legal_moves:
        if mv.to_square != sac_square:
            continue
        p = board_after.piece_at(mv.from_square)
        if p and p.color == opp:
            caps.append((PIECE_VALUES.get(p.piece_type, 99), mv))
    if not caps:
        return None
    caps.sort(key=lambda x: x[0])
    refs = [_refute_capture(board_after, mv, mover_color, opp, opp_name) for _v, mv in caps[:4]]
    if refs[0] is None:
        return None
    out = dict(refs[0])
    out["complete"] = bool(all(r is not None for r in refs) and len(caps) <= 4)
    out["captures"] = len(caps)
    return out


def detect_piece_sacrifice(board_before, move):
    """
    Full Mute-Exchange + Counter-Attack sacrifice detector (v4, x-ray / pin aware; v5.2: lazy / fast path).

      1. ACTIVE sacrifice: a N/B/R/Q moves onto a square where the opponent nets >= 2 more material than
         the mover captured on that square (SEE - captured >= 2).  e.g. Bxh7+, Rxf6, Qxh6, Qg8+.
         Pawn moves / promotions are never sacrifices (c8=Q that is recaptured is NOT a queen sacrifice).
      2. COUNTER-ATTACK / IGNORED-THREAT sacrifice: another N/B/R/Q of the mover is left en prise
         (SEE >= 2) - including when it was already attacked before the move (18... Rf8!! ignoring cxd4).
      3. Returns check-block information so passive "interpose a rook on a guarded square" moves can be
         rejected by the brilliancy rules.
    v5.2: legal replies and threat scans are only computed when a sacrifice is actually possible; for ordinary
    moves `creates_threat` / `threat_value` stay False / 0 (they are only consumed by the sacrifice rules).
    """
    mover = board_before.turn
    opp = not mover
    orig_piece = board_before.piece_at(move.from_square)
    if orig_piece is None:
        return _empty_sac()

    occ_b = _occ_of(board_before)
    ks_b = _king_squares(occ_b)
    captured_piece = board_before.piece_at(move.to_square)
    captured_val = PIECE_VALUES.get(captured_piece.piece_type, 0) if captured_piece else 0
    if board_before.is_en_passant(move):
        captured_val = 1

    was_in_check = board_before.is_check()
    board_after = board_before.copy(stack=False)
    board_after.push(move)
    gives_check = board_after.is_check()
    occ_a = _occ_of(board_after)
    ks_a = _king_squares(occ_a)

    # --- is this a passive check-block (interposition) rather than a king move / capture of the checker?
    is_check_block = False
    if was_in_check and orig_piece.piece_type != chess.KING and ks_b.get(mover) is not None:
        checkers = _attackers(occ_b, ks_b[mover], opp)
        captured_sq = move.to_square
        if board_before.is_en_passant(move):
            captured_sq = move.to_square + (-8 if mover == chess.WHITE else 8)
        is_check_block = captured_sq not in checkers

    base = _empty_sac(False, was_in_check, gives_check)
    base["is_check_block"] = is_check_block

    def _with_threats(res):
        """creates_threat / threat_value are only needed once a sacrifice has been found (lazy)."""
        new_thr = _new_threats(occ_b, occ_a, mover, ks_b, ks_a)
        threat_value = 0
        for sq, _g in new_thr.items():
            threat_value = max(threat_value, PIECE_VALUES[occ_a[sq][1]])
        if gives_check:
            threat_value = max(threat_value, 9)
        res["threat_value"] = threat_value
        res["creates_threat"] = gives_check or any(
            (PIECE_VALUES[occ_a[sq][1]] >= 5 or g >= 3) for sq, g in new_thr.items())
        return res

    if move.promotion:
        return _with_threats(base)                      # promotion guard: never a "sacrifice"

    minor_major = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
    dest = move.to_square
    moved_is_piece = orig_piece.piece_type in minor_major
    # fast path: nothing of ours (that could be a sacrifice) can be captured -> no sacrifice
    candidates = []
    if moved_is_piece and _attackers(occ_a, dest, opp):
        candidates.append(dest)
    for sq, v in occ_a.items():
        if v[0] == mover and v[1] in minor_major and sq != dest and _attackers(occ_a, sq, opp):
            candidates.append(sq)
    if not candidates:
        return base

    # real legal replies of the opponent, grouped by destination (so pinned / check-bound pieces are respected)
    legal_to = {}
    for mv in board_after.legal_moves:
        legal_to.setdefault(mv.to_square, set()).add(mv.from_square)

    # 1. ACTIVE SACRIFICE
    if moved_is_piece:
        see_dest = see_on_square(occ_a, dest, opp, ks_a, legal_to.get(dest, set()))
        net_sac = see_dest - captured_val
        if net_sac >= 2:
            capturers = legal_to.get(dest, set())
            only_king = bool(capturers) and all(occ_a[c][1] == chess.KING for c in capturers)
            res = _with_threats(dict(base))
            res.update({
                "is_sacrifice": True, "sac_type": "active", "is_active": True,
                "net_offer": net_sac, "sac_piece": orig_piece.symbol().upper(),
                "sac_square": dest, "sac_value": PIECE_VALUES[orig_piece.piece_type],
                "only_king_captures": only_king,
                "refutation": simulate_sacrifice_refutation(board_after, dest, mover),
            })
            return res

    # 2. COUNTER-ATTACK / NEWLY EXPOSED (another N/B/R/Q left en prise)
    best_leave = None
    for sq in candidates:
        if sq == dest:
            continue
        v = occ_a[sq]
        see_after = see_on_square(occ_a, sq, opp, ks_a, legal_to.get(sq, set()))
        if see_after < 2:
            continue
        net_offer = see_after - captured_val
        if net_offer < 2:
            continue
        see_before = 0
        if not was_in_check and sq in occ_b:
            see_before = see_on_square(occ_b, sq, opp, ks_b)
        sac_type = "newly_exposed" if see_before < 2 else "counter_attack"
        cand = dict(base)
        cand.update({
            "is_sacrifice": True, "sac_type": sac_type, "is_active": False,
            "net_offer": net_offer, "sac_piece": chess.piece_symbol(v[1]).upper(),
            "sac_square": sq, "sac_value": PIECE_VALUES[v[1]],
        })
        if best_leave is None or cand["net_offer"] > best_leave["net_offer"]:
            best_leave = cand
    if best_leave is not None:
        best_leave = _with_threats(best_leave)
        best_leave["refutation"] = simulate_sacrifice_refutation(board_after, best_leave["sac_square"], mover)
        return best_leave

    return base


# ============================================================================
# TACTICAL MOTIF DETECTOR (Coach-style explanations)
# ============================================================================
def _move_label(board_before, move, board_after=None):
    """Standard FIDE SAN label (Nbd2, Rfe8, Bxh7+, O-O, c8=Q#) with fast manual fallback."""
    try:
        return board_before.san(move)
    except Exception:
        pass
    try:
        p = board_before.piece_at(move.from_square)
        if p is None:
            return move.uci()
        if p.piece_type == chess.KING and abs((move.from_square & 7) - (move.to_square & 7)) == 2:
            s = "O-O" if (move.to_square & 7) > 4 else "O-O-O"
        else:
            cap = board_before.is_capture(move)
            dest = _sq_name(move.to_square)
            if p.piece_type == chess.PAWN:
                s = (_sq_name(move.from_square)[0] + "x" if cap else "") + dest
            else:
                s = PIECE_LETTERS[p.piece_type] + ("x" if cap else "") + dest
            if move.promotion:
                s += "=" + PIECE_LETTERS[move.promotion]
        if board_after is None:
            board_after = board_before.copy(stack=False)
            board_after.push(move)
        if board_after.is_checkmate():
            s += "#"
        elif board_after.is_check():
            s += "+"
        return s
    except Exception:
        return move.uci()


def _mk(mid, pri, text, squares=None):
    return {"id": mid, "pri": pri, "text": text, "squares": list(squares or [])}


def _pn(pt):
    return PIECE_NAMES.get(pt, "piece")


def _a_an(word):
    return ("an " if word[0] in "aeiou" else "a ") + word


def _build_ctx(board_before, move, board_after=None):
    if board_after is None:
        board_after = board_before.copy(stack=False)
        board_after.push(move)
    occ_b = _occ_of(board_before)
    occ_a = _occ_of(board_after)
    legal_to = {}
    for mv in board_after.legal_moves:
        legal_to.setdefault(mv.to_square, set()).add(mv.from_square)
    return {
        "bb": board_before, "ba": board_after, "occ_b": occ_b, "occ_a": occ_a,
        "ks_b": _king_squares(occ_b), "ks_a": _king_squares(occ_a),
        "mover": board_before.turn, "opp": not board_before.turn,
        "move": move, "legal_to": legal_to, "sac": None,
    }


def _motif_mate(c):
    ba = c["ba"]
    if not ba.is_checkmate():
        return []
    occ_a, ks_a, opp = c["occ_a"], c["ks_a"], c["opp"]
    k = ks_a.get(opp)
    pt = occ_a[c["move"].to_square][1]
    if k is not None and pt == chess.KNIGHT:
        smothered = True
        for df, dr in _KING_OFFS:
            f = (k & 7) + df
            r = (k >> 3) + dr
            if 0 <= f <= 7 and 0 <= r <= 7:
                v = occ_a.get(r * 8 + f)
                if v is None or v[0] != opp:
                    smothered = False
                    break
        if smothered:
            return [_mk("mate", 0, "Smothered mate! The king is boxed in by its own pieces and the knight delivers checkmate.", [k])]
    back = 7 if opp == chess.BLACK else 0
    if k is not None and (k >> 3) == back and pt in (chess.ROOK, chess.QUEEN) and (c["move"].to_square >> 3) == back:
        return [_mk("mate", 0, "Back-rank checkmate! The king has no escape squares behind its own pawns.", [k])]
    return [_mk("mate", 0, "Checkmate!", [k] if k is not None else [])]


def _motif_double_check(c):
    k = c["ks_a"].get(c["opp"])
    if k is None:
        return []
    chk = _attackers(c["occ_a"], k, c["mover"])
    if len(chk) >= 2 and not c["ba"].is_checkmate():
        return [_mk("double_check", 2, "Double check! The king is attacked twice and can only move.", [k])]
    return []


def _motif_fork(c):
    occ_a, ks_a, mover, opp = c["occ_a"], c["ks_a"], c["mover"], c["opp"]
    f_sq = c["move"].to_square
    v = occ_a.get(f_sq)
    if v is None or v[1] == chess.KING:
        return []
    targets = []
    for t in _piece_attacks(occ_a, f_sq):
        tv = occ_a.get(t)
        if tv is None or tv[0] != opp:
            continue
        if tv[1] == chess.KING:
            targets.append((t, tv[1]))
        elif _swap_from(occ_a, ks_a, f_sq, t) >= 2:
            targets.append((t, tv[1]))
    if len(targets) < 2:
        return []
    if see_on_square(occ_a, f_sq, opp, ks_a, c["legal_to"].get(f_sq, set())) > 0:
        return []                                       # forker can simply be captured -> not a real fork
    kinds = [pt for _t, pt in targets]
    names = " and ".join("the " + _pn(pt) for pt in sorted(kinds, key=lambda x: -PIECE_VALUES[x])[:3])
    sqs = [t for t, _pt in targets]
    if chess.KING in kinds and chess.QUEEN in kinds:
        return [_mk("royal_fork", 1, "Royal fork! The %s on %s attacks the king and the queen at the same time." % (_pn(v[1]), _sq_name(f_sq)), sqs)]
    return [_mk("fork", 3, "Fork! The %s on %s attacks %s at the same time." % (_pn(v[1]), _sq_name(f_sq), names), sqs)]


def _pin_skewer_map(occ, mover):
    """{(slider, front, back): kind} for every pin / skewer the mover's sliders currently exert."""
    opp = not mover
    out = {}
    for s, v in occ.items():
        if v[0] != mover or v[1] not in _SLIDERS:
            continue
        dirs = _DIAG if v[1] == chess.BISHOP else (_ORTHO if v[1] == chess.ROOK else _ALL_DIRS)
        for df, dr in dirs:
            front = None
            f = (s & 7) + df
            r = (s >> 3) + dr
            while 0 <= f <= 7 and 0 <= r <= 7:
                q = r * 8 + f
                w = occ.get(q)
                if w is not None:
                    if front is None:
                        if w[0] != opp:
                            break
                        front = (q, w[1])
                    else:
                        if w[0] == opp:
                            fv = PIECE_VALUES[front[1]]
                            bv = PIECE_VALUES[w[1]]
                            kind = None
                            if front[1] == chess.KING:
                                if bv >= 3:
                                    kind = "skewer_king"
                            elif front[1] == chess.PAWN:
                                kind = None
                            elif w[1] == chess.KING:
                                kind = "pin_abs"
                            elif bv > fv:
                                kind = "pin_rel"
                            elif fv > bv and bv >= 3 and fv >= 5:
                                kind = "skewer"
                            if kind:
                                out[(s, front[0], q)] = kind
                        break
                f += df
                r += dr
    return out


def _motif_pin_skewer(c):
    occ_a, occ_b, ks_a, mover, opp = c["occ_a"], c["occ_b"], c["ks_a"], c["mover"], c["opp"]
    before = _pin_skewer_map(occ_b, mover)
    after = _pin_skewer_map(occ_a, mover)
    res = []
    best = {}
    for key, kind in after.items():
        if key in before:
            continue
        s, front, back = key
        if see_on_square(occ_a, s, opp, ks_a, c["legal_to"].get(s, set())) > 0:
            continue                                    # slider hangs -> fleeting
        rank_key = PIECE_VALUES[occ_a[front][1]] + (50 if kind.startswith("pin") else 0)
        if kind not in best or rank_key > best[kind][0]:
            best[kind] = (rank_key, key)
    for kind, (_rk, key) in best.items():
        s, front, back = key
        fp, bp = _pn(occ_a[front][1]), _pn(occ_a[back][1])
        if kind == "pin_abs":
            res.append(_mk("pin", 7, "Pin! The %s on %s is pinned to the king by the %s on %s and cannot move." % (
                fp, _sq_name(front), _pn(occ_a[s][1]), _sq_name(s)), [front, s]))
        elif kind == "pin_rel":
            res.append(_mk("pin", 7, "Pin! The %s on %s is pinned against the more valuable %s on %s." % (
                fp, _sq_name(front), bp, _sq_name(back)), [front, back]))
        elif kind in ("skewer", "skewer_king"):
            res.append(_mk("skewer", 7, "Skewer! The %s on %s must move and the %s behind it on %s falls." % (
                fp, _sq_name(front), bp, _sq_name(back)), [front, back]))
    return res


def _motif_discovered(c):
    occ_a, occ_b, ks_a, mover, opp = c["occ_a"], c["occ_b"], c["ks_a"], c["mover"], c["opp"]
    moved_to = c["move"].to_square
    res = []
    for s, v in occ_a.items():
        if v[0] != mover or v[1] not in _SLIDERS or s == moved_to:
            continue
        if occ_b.get(s) != v:
            continue
        after = set(t for t in _piece_attacks(occ_a, s) if occ_a.get(t, (None, 0))[0] == opp)
        before = set(t for t in _piece_attacks(occ_b, s) if occ_b.get(t, (None, 0))[0] == opp)
        for t in after - before:
            tv = occ_a[t]
            if tv[1] == chess.KING:
                res.append(_mk("discovered_check", 4, "Discovered check! Moving the %s uncovers the %s's attack on the king." % (
                    _pn(occ_b[c["move"].from_square][1]), _pn(v[1])), [s, t]))
            elif tv[1] != chess.PAWN and (PIECE_VALUES[tv[1]] >= 5 or see_on_square(occ_a, t, mover, ks_a) >= 2):
                res.append(_mk("discovered_attack", 6, "Discovered attack! Moving the %s uncovers the %s's attack on the %s on %s." % (
                    _pn(occ_b[c["move"].from_square][1]), _pn(v[1]), _pn(tv[1]), _sq_name(t)), [s, t]))
    return res


def _motif_greek_gift(c):
    mover = c["mover"]
    occ_b, occ_a, move = c["occ_b"], c["occ_a"], c["move"]
    v = occ_b.get(move.from_square)
    if v is None or v[1] != chess.BISHOP:
        return []
    h_sq = 55 if mover == chess.WHITE else 15                 # h7 / h2
    g_king = 62 if mover == chess.WHITE else 6                # g8 / g1
    g_jump = 38 if mover == chess.WHITE else 30               # g5 / g4
    if move.to_square != h_sq or occ_b.get(h_sq, (None, 0))[1] != chess.PAWN:
        return []
    if c["ks_a"].get(c["opp"]) != g_king or not c["ba"].is_check():
        return []
    for s, w in occ_a.items():
        if w == (mover, chess.KNIGHT) and g_jump in _piece_attacks(occ_a, s):
            return [_mk("greek_gift", 4, "Greek Gift sacrifice! The bishop takes %s with check; after Kx%s the knight jumps to %s with a decisive attack." % (
                _sq_name(h_sq), _sq_name(h_sq), _sq_name(g_jump)), [h_sq, g_jump])]
    return []


def _motif_deflection_decoy(c, sac=None):
    occ_a, mover, opp, move = c["occ_a"], c["mover"], c["opp"], c["move"]
    to = move.to_square
    caps = list(c["legal_to"].get(to, ()))
    if not caps or len(caps) > 3 or occ_a.get(to, (None, 0))[0] != mover:
        return []
    res = []
    if sac and sac.get("is_active") and sac.get("only_king_captures"):
        res.append(_mk("decoy", 5, "Decoy! The sacrifice on %s drags the enemy king out of its shelter." % _sq_name(to), [to]))
    ks_a = c["ks_a"]
    for d in caps:
        dv = occ_a[d]
        if dv[1] == chess.KING:
            continue
        occ2 = dict(occ_a)
        del occ2[d]
        occ2[to] = dv
        ks2 = _king_squares(occ2)
        for t, tv in occ_a.items():
            if tv[0] != opp or tv[1] == chess.KING or t == d:
                continue
            g1 = see_on_square(occ_a, t, mover, ks_a)
            g2 = see_on_square(occ2, t, mover, ks2)
            if g2 >= 2 and g2 >= g1 + 2:
                res.append(_mk("deflection", 5, "Deflection! Capturing on %s pulls the %s away, so the %s on %s is left unprotected." % (
                    _sq_name(to), _pn(dv[1]), _pn(tv[1]), _sq_name(t)), [d, t]))
                return res
    return res


def _motif_overload(c):
    occ_a, occ_b, ks_a, ks_b, opp = c["occ_a"], c["occ_b"], c["ks_a"], c["ks_b"], c["opp"]
    ol_a = find_overloaded_defenders(occ_a, opp, ks_a)
    if not ol_a:
        return []
    ol_b = find_overloaded_defenders(occ_b, opp, ks_b)
    for d, lst in ol_a.items():
        if d not in ol_b:
            return [_mk("overload", 8, "Overloaded defender! The %s on %s cannot guard the %s on %s and the %s on %s at once." % (
                _pn(occ_a[d][1]), _sq_name(d), _pn(occ_a[lst[0]][1]), _sq_name(lst[0]),
                _pn(occ_a[lst[1]][1]), _sq_name(lst[1])), [d] + lst[:2])]
    return []


def _motif_trapped(c):
    occ_a, occ_b, ks_a, ks_b, mover, opp = c["occ_a"], c["occ_b"], c["ks_a"], c["ks_b"], c["mover"], c["opp"]
    ba = c["ba"]
    flights = None
    for t, tv in occ_a.items():
        if tv[0] != opp or tv[1] not in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
            continue
        if not _attackers(occ_a, t, mover):
            continue
        g_after = see_on_square(occ_a, t, mover, ks_a)
        if g_after < 2:
            continue
        if t in occ_b and see_on_square(occ_b, t, mover, ks_b) >= 2:
            continue                                    # already attacked before -> not created by this move
        if flights is None:
            flights = {}
            for mv in ba.legal_moves:
                flights.setdefault(mv.from_square, []).append(mv)
        escapes = False
        for mv in flights.get(t, []):
            occ2 = dict(occ_a)
            del occ2[t]
            cap = occ2.get(mv.to_square)
            cap_val = PIECE_VALUES[cap[1]] if (cap and cap[1] != chess.KING) else 0
            occ2[mv.to_square] = tv
            loss = see_on_square(occ2, mv.to_square, mover, ks_a)
            if loss - cap_val <= 0:
                escapes = True
                break
        if not escapes:
            return [_mk("trapped_piece", 8, "Trapped piece! The %s on %s is attacked and has no safe square to escape to." % (
                _pn(tv[1]), _sq_name(t)), [t])]
    return []


def _back_rank_squares(occ, ks, mover):
    """Back-rank squares the mover's R/Q could check from with the enemy king boxed in by its own pieces."""
    opp = not mover
    k = ks.get(opp)
    back = 7 if opp == chess.BLACK else 0
    if k is None or (k >> 3) != back:
        return set(), False
    step = -1 if opp == chess.BLACK else 1
    kf = k & 7
    for df in (-1, 0, 1):
        f = kf + df
        if f < 0 or f > 7:
            continue
        sq = (back + step) * 8 + f
        v = occ.get(sq)
        if v is not None and v[0] == opp:
            continue
        if v is None and _attackers(occ, sq, mover):
            continue
        return set(), False                              # a real flight square exists
    res = set()
    for s, v in occ.items():
        if v[0] != mover or v[1] not in (chess.ROOK, chess.QUEEN):
            continue
        for t in _piece_attacks(occ, s):
            if (t >> 3) != back or t in occ:
                continue
            lo, hi = sorted((t & 7, kf))
            if all((back * 8 + ff) not in occ for ff in range(lo + 1, hi)) and not _attackers(occ, t, opp):
                res.add(t)
    return res, True


def _motif_back_rank(c):
    occ_a, occ_b, ks_a, ks_b, mover = c["occ_a"], c["occ_b"], c["ks_a"], c["ks_b"], c["mover"]
    sq_a, boxed = _back_rank_squares(occ_a, ks_a, mover)
    if not boxed:
        return []
    k = ks_a.get(c["opp"])
    if c["ba"].is_check() and (c["move"].to_square >> 3) == (k >> 3) and \
            occ_a[c["move"].to_square][1] in (chess.ROOK, chess.QUEEN):
        return [_mk("back_rank", 9, "Back-rank check! The king is boxed in by its own pawns, so any missing defender means mate.", [k])]
    sq_b, _boxed_b = _back_rank_squares(occ_b, c["ks_b"], mover)
    new = sorted(sq_a - sq_b)
    if new:
        return [_mk("back_rank", 9, "Back-rank threat! %s on %s would be checkmate because the king has no escape squares." % (
            "Rook or queen" if len(new) > 1 else "A rook or queen", _sq_name(new[0])), new[:2])]
    return []


def _motif_passed_pawn(c):
    occ_a, mover, move = c["occ_a"], c["mover"], c["move"]
    v = occ_a.get(move.to_square)
    if v is None or v[1] != chess.PAWN or move.promotion:
        return []
    f = move.to_square & 7
    r = move.to_square >> 3
    rel = r if mover == chess.WHITE else 7 - r
    if rel < 4:
        return []
    for sq, w in occ_a.items():
        if w[0] != mover and w[1] == chess.PAWN and abs((sq & 7) - f) <= 1:
            sr = sq >> 3
            if (mover == chess.WHITE and sr > r) or (mover == chess.BLACK and sr < r):
                return []
    steps = 7 - rel
    if steps == 1:
        txt = "Passed pawn push! The pawn on %s is one step from promotion." % _sq_name(move.to_square)
    else:
        txt = "Passed pawn push! The pawn on %s has no enemy pawns in front and is %d steps from promotion." % (
            _sq_name(move.to_square), steps)
    return [_mk("passed_pawn", 11, txt, [move.to_square])]


def _motif_wins_material(c):
    move = c["move"]
    occ_b = c["occ_b"]
    victim = occ_b.get(move.to_square)
    is_ep = c["bb"].is_en_passant(move)
    if victim is None and not is_ep:
        return []
    if victim is not None and (victim[0] == c["mover"] or victim[1] == chess.KING):
        return []
    v_pt = chess.PAWN if is_ep else victim[1]
    v_val = PIECE_VALUES[v_pt]
    if is_ep:
        occ_a = c["occ_a"]
        see_loss = see_on_square(occ_a, move.to_square, c["opp"], c["ks_a"], c["legal_to"].get(move.to_square, set()))
        g = 1 - see_loss
    else:
        g = _swap_from(occ_b, c["ks_b"], move.from_square, move.to_square)
    if g <= 0:
        return []
    if g >= v_val:
        if v_pt == chess.PAWN:
            return [_mk("wins_material", 10, "Wins a free pawn on %s." % _sq_name(move.to_square), [move.to_square])]
        return [_mk("wins_material", 10, "Wins a free %s on %s." % (_pn(v_pt), _sq_name(move.to_square)), [move.to_square])]
    if g >= 2:
        return [_mk("wins_material", 10, "Wins material (+%d) with a favourable exchange on %s." % (g, _sq_name(move.to_square)), [move.to_square])]
    return []


def _moved_piece_unsafe(c):
    """True when the opponent can win material by capturing the piece that just moved and the move is not a
    concretely refuted sacrifice (so 'gaining a tempo' / 'threatens' claims made by that piece would be illusory)."""
    sac = c.get("sac")
    if sac and sac.get("refutation"):
        return False
    to = c["move"].to_square
    loss = see_on_square(c["occ_a"], to, c["opp"], c["ks_a"], c["legal_to"].get(to, set()))
    return loss > 0


def _motif_tempo_attack(c):
    """Direct tempo attack on an enemy Queen/Rook (Rf8 hitting Qf7, Bg3 hitting Rf4) - only if the tempo is REAL:
    the attacker must not simply be capturable for a gain (unless the sacrifice is concretely refuted)."""
    occ_a, mover, opp, move = c["occ_a"], c["mover"], c["opp"], c["move"]
    moved = occ_a.get(move.to_square)
    if moved is None or moved[0] != mover:
        return []
    my_val = PIECE_VALUES[moved[1]]
    best_t = None
    for t_sq in _piece_attacks(occ_a, move.to_square):
        tv = occ_a.get(t_sq)
        if tv is None or tv[0] != opp:
            continue
        if tv[1] in (chess.QUEEN, chess.ROOK):
            t_val = PIECE_VALUES[tv[1]]
            if t_val > my_val or not _attackers(occ_a, t_sq, opp):
                if best_t is None or t_val > best_t[0]:
                    best_t = (t_val, _pn(tv[1]), _sq_name(t_sq), t_sq)
    if best_t is None or _moved_piece_unsafe(c):
        return []
    return [_mk("tempo", 6, "Attacks the %s on %s, gaining a tempo." % (best_t[1], best_t[2]), [best_t[3]])]


def _motif_castling_and_block(c):
    """Detect castling for king safety and check-blocking interpositions."""
    out = []
    bb, move = c["bb"], c["move"]
    if bb.is_castling(move):
        out.append(_mk("king_safety", 10, "Castles for king safety.", [move.to_square]))
    if bb.is_check():
        orig = c["occ_b"].get(move.from_square)
        cap = c["occ_b"].get(move.to_square)
        if orig is not None and orig[1] != chess.KING and cap is None:
            out.append(_mk("check_block", 9, "Blocks the check with the %s." % _pn(orig[1]), [move.to_square]))
    return out




def _motif_promotion(c):
    """Detect pawn promotion (e.g. a1=Q)."""
    mv = c["move"]
    if not mv.promotion:
        return []
    return [_mk("promotion", 1, "Promotes the pawn to %s on %s!" % (_a_an(_pn(mv.promotion)), _sq_name(mv.to_square)), [mv.to_square])]


def _motif_defense_and_rescue(c):
    """
    Detect real defensive concepts:
      1. Stops opponent's checkmate-in-1 threat (`Avoids checkmate! Stops ...`).
      2. Saves the moved piece from being captured for free/loss (`Saves the knight from capture on d4.`).
      3. Defends another friendly attacked piece (`Defends the attacked rook on f4.`).
    """
    bb, ba = c["bb"], c["ba"]
    occ_b, occ_a = c["occ_b"], c["occ_a"]
    ks_b, ks_a = c["ks_b"], c["ks_a"]
    mover, opp, mv = c["mover"], c["opp"], c["move"]
    out = []

    # 1. Stopped a direct mate-in-1 threat?
    if not bb.is_check():
        opp_mate_before = _has_mate_in_one(bb, opp)
        if opp_mate_before is not None:
            opp_mate_after = _has_mate_in_one(ba, opp)
            if opp_mate_after is None:
                out.append(_mk("stops_mate", 2, "Avoids checkmate! Stops the opponent's mate threat (%s)." % opp_mate_before, [mv.to_square]))

    # 2. Moved piece escaped a losing capture?
    orig = occ_b.get(mv.from_square)
    if orig is not None and orig[1] in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        if _attackers(occ_b, mv.from_square, opp):
            loss_before = see_on_square(occ_b, mv.from_square, opp, ks_b)
            if loss_before >= 2:
                loss_after = see_on_square(occ_a, mv.to_square, opp, ks_a, c["legal_to"].get(mv.to_square, set()))
                if loss_after == 0:
                    out.append(_mk("saves_piece", 10, "Saves the %s from capture on %s." % (_pn(orig[1]), _sq_name(mv.from_square)), [mv.to_square]))

    # 3. Defended another friendly attacked piece that was hanging?
    best_def = None
    for sq, v in occ_a.items():
        if v[0] != mover or v[1] not in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
            continue
        if sq == mv.to_square or sq not in occ_b:
            continue
        if not _attackers(occ_b, sq, opp):
            continue
        loss_b = see_on_square(occ_b, sq, opp, ks_b)
        if loss_b >= 2:
            loss_a = see_on_square(occ_a, sq, opp, ks_a, c["legal_to"].get(sq, set()))
            if loss_a == 0:
                if best_def is None or PIECE_VALUES[v[1]] > best_def[0]:
                    best_def = (PIECE_VALUES[v[1]], _pn(v[1]), _sq_name(sq), sq)
    if best_def is not None:
        out.append(_mk("defends_piece", 9, "Defends the attacked %s on %s." % (best_def[1], best_def[2]), [best_def[3]]))

    return out


def _motif_threats(c):
    """
    Active threats created by our move:
      1. Threatens checkmate on the next turn (1-ply null-move mate threat, cached + pre-filtered).
      2. Threatens to win an enemy minor/major piece (net SEE >= 2) - ignored when the moving piece itself
         hangs (unless the sacrifice is concretely refuted).
    """
    ba = c["ba"]
    occ_b, occ_a = c["occ_b"], c["occ_a"]
    ks_b, ks_a = c["ks_b"], c["ks_a"]
    mover, opp = c["mover"], c["opp"]
    out = []

    if not ba.is_check() and not ba.is_game_over():
        m1 = _has_mate_in_one(ba, mover)
        if m1 is not None:
            out.append(_mk("mate_threat", 3, "Threatens checkmate with %s!" % m1, [c["move"].to_square]))

    new_t = _new_threats(occ_b, occ_a, mover, ks_b, ks_a)
    unsafe = bool(new_t) and _moved_piece_unsafe(c)
    best_t = None
    for sq, gain in new_t.items():
        tv = occ_a.get(sq)
        if tv is None or tv[1] == chess.PAWN:
            continue
        if unsafe and c["move"].to_square in _attackers(occ_a, sq, mover):
            continue                                    # the attacker itself can be captured -> not a real threat
        if gain >= 2:
            if best_t is None or (PIECE_VALUES[tv[1]], gain) > (best_t[0], best_t[1]):
                best_t = (PIECE_VALUES[tv[1]], gain, _pn(tv[1]), _sq_name(sq), sq)
    if best_t is not None:
        out.append(_mk("material_threat", 9, "Threatens to win the %s on %s." % (best_t[2], best_t[3]), [best_t[4]]))
    return out


def _motif_positional(c):
    """
    Detect clean positional & strategic concepts when no louder tactical motif fires:
      - Rook invading 7th/2nd rank
      - Rook seizing an open file
      - Strong Knight outpost in enemy territory
      - Clean equal piece trade / simplification
    """
    occ_b, occ_a = c["occ_b"], c["occ_a"]
    mover, opp, mv = c["mover"], c["opp"], c["move"]
    moved = occ_a.get(mv.to_square)
    if moved is None:
        return []
    pt = moved[1]
    to_f = mv.to_square & 7
    to_r = mv.to_square >> 3
    from_f = mv.from_square & 7
    from_r = mv.from_square >> 3
    out = []

    # 1. Rook invades 7th rank (rank 6 for White, rank 1 for Black)
    target_7th = 6 if mover == chess.WHITE else 1
    if pt == chess.ROOK and to_r == target_7th and from_r != target_7th:
        opp_k = c["ks_a"].get(opp)
        back_r = 7 if mover == chess.WHITE else 0
        has_7th_pawns = any(v == (opp, chess.PAWN) and (s >> 3) == target_7th for s, v in occ_a.items())
        if has_7th_pawns or (opp_k is not None and (opp_k >> 3) == back_r):
            out.append(_mk("seventh_rank", 11, "Invades the 7th rank with the rook, creating strong pressure.", [mv.to_square]))

    # 2. Rook seizes completely open file
    if pt == chess.ROOK and to_f != from_f:
        file_has_pawn = any(v[1] == chess.PAWN and (s & 7) == to_f for s, v in occ_a.items())
        if not file_has_pawn:
            out.append(_mk("open_file", 12, "Controls the open %s-file with the rook." % "abcdefgh"[to_f], [mv.to_square]))

    # 3. Knight lands on protected outpost in enemy half (ranks 5-6 for White, 4-3 for Black)
    if pt == chess.KNIGHT and ((mover == chess.WHITE and to_r in (4, 5)) or (mover == chess.BLACK and to_r in (2, 3))):
        pawn_r = to_r - 1 if mover == chess.WHITE else to_r + 1
        supported_by_pawn = False
        for df in (-1, 1):
            pf = to_f + df
            if 0 <= pf <= 7 and 0 <= pawn_r <= 7:
                if occ_a.get(pawn_r * 8 + pf) == (mover, chess.PAWN):
                    supported_by_pawn = True
                    break
        if supported_by_pawn:
            # No enemy pawn on adjacent files ahead that could chase it away
            can_be_chased = False
            for s, v in occ_a.items():
                if v == (opp, chess.PAWN) and abs((s & 7) - to_f) == 1:
                    sr = s >> 3
                    if (mover == chess.WHITE and sr > to_r) or (mover == chess.BLACK and sr < to_r):
                        can_be_chased = True
                        break
            if not can_be_chased:
                out.append(_mk("outpost", 12, "Establishes a strong knight outpost on %s." % _sq_name(mv.to_square), [mv.to_square]))

    # 4. Equal trade / simplification (e.g. Bxd4 trading bishop for knight)
    victim = occ_b.get(mv.to_square)
    orig = occ_b.get(mv.from_square)
    if victim is not None and orig is not None and victim[0] == opp and victim[1] != chess.PAWN and orig[1] != chess.PAWN:
        if PIECE_VALUES[victim[1]] == PIECE_VALUES[orig[1]]:
            out.append(_mk("trade", 13, "Trades the %s for the %s on %s." % (_pn(orig[1]), _pn(victim[1]), _sq_name(mv.to_square)), [mv.to_square]))

    return out


def detect_tactical_motifs(board_before, move, board_after=None, sac_info=None):
    """
    Detect tactical motifs created by `move` (played by board_before.turn).
    Returns a list of {"id", "pri", "text", "squares"} dicts sorted by importance (lowest pri first).
    Never raises in production (see DEBUG_RAISE).
    """
    try:
        c = _build_ctx(board_before, move, board_after)
        c["sac"] = sac_info
        found = []
        found.extend(_motif_mate(c))
        found.extend(_motif_promotion(c))
        found.extend(_motif_double_check(c))
        found.extend(_motif_defense_and_rescue(c))
        found.extend(_motif_fork(c))
        found.extend(_motif_greek_gift(c))
        found.extend(_motif_discovered(c))
        found.extend(_motif_pin_skewer(c))
        gives_check = c["ba"].is_check()
        is_capture = c["occ_b"].get(move.to_square) is not None
        if gives_check or is_capture or found or sac_info:
            found.extend(_motif_deflection_decoy(c, sac_info))
            found.extend(_motif_trapped(c))
            found.extend(_motif_overload(c))
        found.extend(_motif_back_rank(c))
        found.extend(_motif_tempo_attack(c))
        found.extend(_motif_castling_and_block(c))
        found.extend(_motif_threats(c))
        found.extend(_motif_wins_material(c))
        found.extend(_motif_passed_pawn(c))
        found.extend(_motif_positional(c))
        if gives_check and not any(m["id"] in ("mate", "double_check", "discovered_check", "greek_gift", "back_rank", "fork", "royal_fork") for m in found):
            found.append(_mk("check", 12, "Gives check.", []))
        seen = set()
        covered_squares = set()
        uniq = []
        for m in sorted(found, key=lambda m: m["pri"]):
            if m["id"] in seen:
                continue
            if m["id"] == "material_threat" and m.get("squares") and all(sq in covered_squares for sq in m["squares"]):
                continue
            seen.add(m["id"])
            if m["id"] in ("tempo", "fork", "royal_fork", "pin", "skewer", "discovered_attack", "trapped_piece"):
                for sq in m.get("squares") or []:
                    covered_squares.add(sq)
            uniq.append(m)
        return uniq
    except Exception:
        if DEBUG_RAISE:
            raise
        return []



# ============================================================================
# CLASSIFIER HELPERS
# ============================================================================
def _generosity(player_elo):
    """1.0 for <= 1000 ELO (slightly generous), 0.0 for >= 1800 ELO (strict), linear in between."""
    try:
        elo = float(player_elo or 1200)
    except Exception:
        elo = 1200.0
    return max(0.0, min(1.0, (1800.0 - elo) / 800.0))


def _best_label(board_before, best_uci):
    if not best_uci:
        return ""
    try:
        mv = chess.Move.from_uci(best_uci)
        if mv in board_before.legal_moves:
            return _move_label(board_before, mv)
    except Exception:
        pass
    return ""


def _is_obvious_capture(occ_b, move, ks_b=None):
    """
    Obvious capture -> never Great / Genius material: the capture of an equal-or-more-valuable piece
    (recapture / trade) or one that simply wins the piece for free (SEE nets the full victim value).
    """
    victim = occ_b.get(move.to_square)
    mover_piece = occ_b.get(move.from_square)
    if victim is None or mover_piece is None or victim[1] == chess.KING:
        return False
    v_val = PIECE_VALUES[victim[1]]
    if v_val >= PIECE_VALUES[mover_piece[1]]:
        return True
    if ks_b is None:
        ks_b = _king_squares(occ_b)
    return _swap_from(occ_b, ks_b, move.from_square, move.to_square) >= v_val


def _horizon_jump(move, mover_is_white, wp_after, shallow_cp_white, shallow_best_uci, is_exact_best, generosity):
    """Chessis Horizon Depth-Jump: weak at shallow depth, best (and good) at deep depth."""
    if shallow_cp_white is None or not is_exact_best:
        return False
    if wp_after < 52.0 - 3.0 * generosity:
        return False
    wp_shallow = pov_win_prob(shallow_cp_white, mover_is_white)
    if (wp_after - wp_shallow) >= (14.0 - 3.0 * generosity) and (not shallow_best_uci or shallow_best_uci != move.uci()):
        return True
    return False


_USEFUL_MISS_MOTIFS = ("mate", "royal_fork", "double_check", "fork", "discovered_check", "greek_gift", "deflection",
                       "decoy", "discovered_attack", "pin", "skewer", "trapped_piece", "overload", "back_rank",
                       "wins_material")


def _best_move_tactic(board_before, best_uci):
    """Tactic hidden in the engine's best move (used for Miss / Missed Mate explanations)."""
    if not best_uci:
        return None
    try:
        mv = chess.Move.from_uci(best_uci)
        if mv not in board_before.legal_moves:
            return None
        ba = board_before.copy(stack=False)
        ba.push(mv)
        motifs = [m for m in detect_tactical_motifs(board_before, mv, ba) if m["id"] in _USEFUL_MISS_MOTIFS]
        if not motifs:
            return None
        return {"label": _move_label(board_before, mv, ba), "motifs": motifs, "is_mate": ba.is_checkmate()}
    except Exception:
        if DEBUG_RAISE:
            raise
        return None


_ALLOWED_TACTIC_IDS = ("mate", "royal_fork", "double_check", "fork", "skewer", "discovered_attack",
                       "trapped_piece", "deflection", "wins_material")


def _forcing_motifs(c):
    """Only the detectors that prove a concrete material/mate gain (used to explain what a mistake allowed)."""
    out = []
    out.extend(_motif_mate(c))
    out.extend(_motif_double_check(c))
    out.extend(_motif_fork(c))
    out.extend(_motif_discovered(c))
    out.extend(_motif_pin_skewer(c))
    out.extend(_motif_trapped(c))
    out.extend(_motif_deflection_decoy(c, None))
    out.extend(_motif_wins_material(c))
    return [m for m in out if m["id"] in _ALLOWED_TACTIC_IDS]


def _find_allowed_tactic(board_before, board_after, replies):
    """
    The opponent's most damaging forcing reply (captures / checks, max 8 examined) in board_after.
    Returns {"label", "id", "text", "uci", "existed_before"} or None.  `existed_before` tells whether the same
    tactic was already available before our move (-> we IGNORED a threat instead of ALLOWING a new one).
    """
    cands = []
    for mv in replies:
        victim = board_after.piece_at(mv.to_square)
        is_cap = victim is not None or board_after.is_en_passant(mv)
        chk = board_after.gives_check(mv)
        if not (is_cap or chk):
            continue
        score = (PIECE_VALUES.get(victim.piece_type, 1) if victim else 1) + (3 if chk else 0)
        cands.append((score, mv))
    cands.sort(key=lambda x: -x[0])
    best = None
    for _s, mv in cands[:8]:
        try:
            c = _build_ctx(board_after, mv)
        except Exception:
            continue
        ms = _forcing_motifs(c)
        if not ms:
            continue
        top = sorted(ms, key=lambda m: m["pri"])[0]
        if best is None or top["pri"] < best[0]["pri"]:
            best = (top, mv)
    if best is None:
        return None
    top, mv = best
    existed = False
    try:
        if not board_before.is_check():
            flip = board_before.copy(stack=False)
            flip.turn = not board_before.turn
            flip.ep_square = None
            if mv in flip.legal_moves:
                existed = any(m["id"] == top["id"] for m in _forcing_motifs(_build_ctx(flip, mv)))
    except Exception:
        existed = False
    return {"label": _move_label(board_after, mv), "id": top["id"], "text": top["text"], "uci": mv.uci(),
            "existed_before": existed}


def _analyze_error(board_before, board_after, move, cp_before_pov, cp_after_pov, scan_tactic=False):
    """
    Structured explanation of why a move failed (explicit FLAGS, never parsed from English text):
      allows_mate / mate_in_one          opponent mates (cp score <= -MATE_CP) / mates in one (SAN)
      hanging                            None or {piece, sq, sq_name, gain, free, ignored, moved}
      allowed_tactic                     None or {label, id, text, uci, existed_before}   (scan_tactic=True only)
      self_blundered                     allows mate OR leaves a piece capturable for free
      sentences / text                   ready-to-show coach sentences (best first)
    """
    res = {"allows_mate": False, "mate_in_one": None, "hanging": None, "allowed_tactic": None,
           "self_blundered": False, "sentences": [], "text": ""}
    try:
        mover = board_before.turn
        opp = not mover
        occ_b = _occ_of(board_before)
        ks_b = _king_squares(occ_b)
        occ_a = _occ_of(board_after)
        ks_a = _king_squares(occ_a)
        replies = list(board_after.legal_moves)
        legal_to = {}
        for mv in replies:
            legal_to.setdefault(mv.to_square, set()).add(mv.from_square)

        worst = None
        for sq, v in occ_a.items():
            if v[0] != mover or v[1] in (chess.KING, chess.PAWN):
                continue
            if not _attackers(occ_a, sq, opp):
                continue
            g = see_on_square(occ_a, sq, opp, ks_a, legal_to.get(sq, set()))
            if g >= 2 and (worst is None or g > worst[0]):
                worst = (g, sq, v[1])
        if worst is not None:
            g, sq, pt = worst
            ignored = False
            if sq != move.to_square and occ_b.get(sq) == occ_a.get(sq) and not board_before.is_check():
                ignored = see_on_square(occ_b, sq, opp, ks_b) >= 2
            res["hanging"] = {"piece": _pn(pt), "sq": sq, "sq_name": _sq_name(sq), "gain": g,
                              "free": g >= PIECE_VALUES[pt], "ignored": ignored, "moved": sq == move.to_square}

        res["allows_mate"] = cp_after_pov <= -MATE_CP
        if res["allows_mate"]:
            for mv in replies:
                if not board_after.gives_check(mv):
                    continue
                b2 = board_after.copy(stack=False)
                b2.push(mv)
                if b2.is_checkmate():
                    res["mate_in_one"] = _move_label(board_after, mv, b2)
                    break

        res["self_blundered"] = bool(res["allows_mate"] or (res["hanging"] and res["hanging"]["free"]))

        sentences = []
        if res["mate_in_one"]:
            sentences.append("This allows checkmate in one (%s)." % res["mate_in_one"])
        elif res["allows_mate"]:
            n = mate_in_from_cp(-cp_after_pov)
            sentences.append("This allows a forced checkmate%s." % ((" (mate in %d)" % n) if n else ""))
        h = res["hanging"]
        if h is not None:
            if h["free"]:
                if h["ignored"]:
                    sentences.append("Ignores the threat to the %s on %s, which can now be taken for free." % (h["piece"], h["sq_name"]))
                else:
                    sentences.append("The %s on %s is left hanging and can be taken for free." % (h["piece"], h["sq_name"]))
            else:
                sentences.append("The %s on %s can be captured with a winning exchange (-%d)." % (h["piece"], h["sq_name"], h["gain"]))

        res["sentences"] = sentences
        res["text"] = sentences[0] if sentences else ""
        if scan_tactic:
            _attach_allowed_tactic(res, board_before, board_after)
    except Exception:
        if DEBUG_RAISE:
            raise
    return res


def _blunder_detail(board_before, board_after, move, cp_after_pov):
    """v5.1-compatible wrapper: coach sentence(s) explaining what went wrong (now built from structured flags)."""
    err = _analyze_error(board_before, board_after, move, 0.0, cp_after_pov, scan_tactic=False)
    return " ".join(err["sentences"])


def _attach_allowed_tactic(err, board_before, board_after):
    """Run the (comparatively expensive) allowed-tactic scan on an existing _analyze_error() result, in place."""
    if err.get("mate_in_one") or (err.get("hanging") and err["hanging"]["free"]) or err.get("allowed_tactic"):
        return err
    try:
        t = _find_allowed_tactic(board_before, board_after, list(board_after.legal_moves))
    except Exception:
        if DEBUG_RAISE:
            raise
        t = None
    err["allowed_tactic"] = t
    if t is not None:
        if t["existed_before"]:
            err["sentences"].append("Ignores the threat of %s: %s" % (t["label"], t["text"]))
        else:
            err["sentences"].append("Allows %s: %s" % (t["label"], t["text"]))
        err["text"] = err["sentences"][0]
    return err


def _fallback_classification(cp_b, cp_a, is_white, err):
    wp_b = pov_win_prob(cp_b, is_white)
    wp_a = pov_win_prob(cp_a, is_white)
    drop = max(0.0, wp_b - wp_a)
    if drop <= THRESH_BEST:
        key = "best"
    elif drop <= THRESH_EXCELLENT:
        key = "excellent"
    elif drop <= THRESH_GOOD:
        key = "good"
    elif drop <= THRESH_INACCURACY:
        key = "inaccuracy"
    elif drop <= THRESH_MISTAKE:
        key = "mistake"
    else:
        key = "blunder"
    res = dict(BADGE_META[key])
    res.update({"win_drop": round(drop, 1), "move_acc": lichess_move_accuracy(wp_b, wp_a), "reason": "Evaluation-based rating",
                "in_book": False, "is_genius": False, "motifs": [], "motif_details": [], "error": str(err),
                "deep_reason": "", "error_flags": None})
    return res


# ============================================================================
# BRILLIANT / GENIUS DECISION  (Chess.com + Open-Brilly-Finder + Chessis)
# ============================================================================
def _brilliant_verdict(board_before, board_after, move, k):
    """
    Returns None or {"kind", "genius", "sac", "score", "text"}.  `k` carries the numeric context.
    Rules (all must hold for a sacrifice brilliancy):
      * top engine move (exact best, or within a rating-scaled win% tolerance)
      * not losing afterwards; not already crushing (several moves win)         [mate sacrifices exempt]
      * real sacrifice by SEE (net >= 2) - never a pawn move / promotion
      * NOT a passive check-block, NOT a mop-up sacrifice when far ahead, NOT an unnecessary sacrifice
        when another move wins just as well
    """
    if k["ply"] < 4 or move.promotion:
        return None
    g = k["g"]
    drop = k["drop"]
    exact = k["exact"]
    wp_before, wp_after, wp_second, gap = k["wp_before"], k["wp_after"], k["wp_second"], k["gap"]
    max_drop = 0.8 + 1.5 * g
    is_top = exact or drop <= max_drop
    if not is_top:
        return None
    not_losing = wp_after >= 45.0 - 5.0 * g
    crush_thr = 82.0 + 5.0 * g
    if wp_second is not None:
        crushing = wp_second >= crush_thr
    else:
        crushing = wp_before >= 93.0
    mate_after = k["mate_after"]
    depth_jump = _horizon_jump(move, k["mover_white"], wp_after, k["shallow_cp"], k["shallow_best"], exact, g)
    sac = detect_piece_sacrifice(board_before, move)

    ref = sac.get("refutation")
    has_concrete_ref = bool(ref and ref.get("kind") in ("mate", "fork", "win_queen") and ref.get("complete", True))
    ref_suffix = (" " + ref["text"]) if ref else ""

    # Strict passive check-block guard: interposing a Rook/piece against a check (e.g. 27... Rf6)
    # without giving check and without a mate/queen-win refutation is NEVER a Brilliant move.
    passive_check_block = (
        sac["is_check_block"]
        and not sac["gives_check"]
        and sac["net_offer"] <= 2
        and not (ref and ref.get("kind") in ("mate", "win_queen"))
    )

    # CASE A: forced-mate sacrifice (Qf3+!!, Qg8+!! smothered mate) - brilliant even when already winning
    if sac["is_active"] and mate_after and (exact or drop <= 0.5) and not passive_check_block:
        if (sac["gives_check"] or sac["net_offer"] >= 3 or has_concrete_ref) and not (sac["was_in_check"] and not sac["gives_check"]):
            mate_in = mate_in_from_cp(k["cp_after_pov"]) or 1
            txt = "Brilliant! Forced mate in %d via %s sacrifice (-%d)." % (mate_in, _pn_letter(sac["sac_piece"]), sac["net_offer"])
            txt += ref_suffix
            return {"kind": "mate_sac", "genius": True, "sac": sac, "score": min(100, 70 + 4 * sac["net_offer"]),
                    "text": txt}

    # CASE A2: concrete tactical refutation sacrifice (e.g. 22... Bg3!! -> fxg3 Qxg3+ forks K+R)
    # Brilliant even in already-winning positions (e.g. -9.4) unless trivially up >= 10 points of material.
    if sac["is_active"] and has_concrete_ref and not_losing and not passive_check_block and k["mat_ahead"] < 10:
        txt = "Brilliant! %s sacrifice on %s (-%d)." % (_pn_letter(sac["sac_piece"]), _sq_name(sac["sac_square"]), sac["net_offer"])
        txt += ref_suffix
        return {"kind": "refutation_sac", "genius": True, "sac": sac,
                "score": min(100, 55 + 6 * sac["net_offer"] + int(gap * 0.5)),
                "text": txt}

    # CASE B/C/D: sacrifices that keep the position healthy and are not trivial
    if sac["is_sacrifice"] and not_losing and not passive_check_block:
        weak_block = (sac["is_check_block"] and not sac["gives_check"] and sac["net_offer"] <= 3 and
                      (wp_second is None or wp_second >= 72.0 or gap < 18.0))
        second_winning = (wp_second >= 80.0) if wp_second is not None else (wp_before >= 88.0)
        mopup = k["mat_ahead"] >= 8 and second_winning
        unnecessary = (wp_second is not None and wp_after >= 75.0 and (wp_after - wp_second) < (3.0 - 1.5 * g))
        if not weak_block and not mopup:
            if sac["sac_type"] == "active" and not crushing and not unnecessary:
                genius = depth_jump or (gap >= 25.0 and (wp_second is None or wp_second < 50.0))
                return {"kind": "active", "genius": genius, "sac": sac,
                        "score": min(100, 40 + 6 * sac["net_offer"] + int(gap * 0.8)),
                        "text": ("Brilliant! %s sacrifice on %s (-%d points of material) while keeping a strong position." % (
                            _pn_letter(sac["sac_piece"]), _sq_name(sac["sac_square"]), sac["net_offer"])) + ref_suffix}
            if sac["sac_type"] == "newly_exposed" and not crushing and not unnecessary:
                if (gap >= 10.0 - 3.0 * g or has_concrete_ref or (g >= 0.6 and sac["net_offer"] >= 3)) and (sac["creates_threat"] or sac["gives_check"]):
                    return {"kind": "exposed", "genius": depth_jump, "sac": sac,
                            "score": min(100, 35 + 5 * sac["net_offer"] + int(gap * 0.8)),
                            "text": ("Brilliant! The %s on %s is left en prise to create a stronger threat." % (
                                _pn_letter(sac["sac_piece"]), _sq_name(sac["sac_square"]))) + ref_suffix}
            if sac["sac_type"] == "counter_attack":
                # Works BOTH with MultiPV-2 gap AND when concrete refutation proves taking loses the Queen (e.g. 18... Rf8!! -> cxd4 Rxf7)!
                if (exact or drop <= 1.2) and sac["creates_threat"] and sac["threat_value"] >= sac["sac_value"]:
                    if ((gap >= 8.5 or depth_jump) and not crushing and not unnecessary) or has_concrete_ref:
                        return {"kind": "counter", "genius": True, "sac": sac,
                                "score": min(100, 45 + 5 * sac["net_offer"] + int(gap * 0.8)),
                                "text": ("Brilliant counter-attack! The attacked %s on %s is ignored in favour of a stronger threat." % (
                                    _pn_letter(sac["sac_piece"]), _sq_name(sac["sac_square"]))) + ref_suffix}

    # CASE E: Chessis Horizon Depth-Jump (quiet or tactical move that only deep search finds)
    if (not_losing and not crushing and depth_jump and gap >= 14.0 and k["ply"] >= 6 and not k["obvious"]):
        return {"kind": "horizon", "genius": True, "sac": sac, "score": min(100, 50 + int(gap)),
                "text": "Genius! A deep move that looks weak at shallow depth but is the only winning continuation."}
    return None


def _pn_letter(symbol):
    names = {"N": "Knight", "B": "Bishop", "R": "Rook", "Q": "Queen"}
    return names.get(symbol, "Piece")


# ============================================================================
# TWO-TIER COACH REASONING  (reason = 1-2 crisp sentences, deep_reason = full breakdown)
# ============================================================================
_DEEP_KEYS = ("brilliant", "great", "best", "inaccuracy", "mistake", "blunder", "miss")
_KING_IDS = ("stops_mate", "mate", "mate_threat", "back_rank", "double_check", "greek_gift", "king_safety", "check_block")
_TEMPO_IDS = ("tempo", "material_threat", "saves_piece", "defends_piece")
_STRUCT_IDS = ("passed_pawn", "promotion", "outpost", "open_file", "seventh_rank", "trade")


def _join_reason(items, limit=2):
    """items = [(topic, sentence)]: de-duplicated by topic and by text, capped at `limit` sentences."""
    seen_topics = set()
    seen_txt = set()
    out = []
    for topic, text in items:
        text = (text or "").strip()
        if not text:
            continue
        tk = "".join(ch for ch in text.lower() if ch.isalnum())
        if (topic and topic in seen_topics) or tk in seen_txt:
            continue
        if topic:
            seen_topics.add(topic)
        seen_txt.add(tk)
        if text[-1] not in ".!?#":
            text += "."
        out.append(text)
        if len(out) >= limit:
            break
    return " ".join(out)


def _motif_items(mt, skip=()):
    return [(m["id"], m["text"]) for m in (mt or []) if m["id"] != "check" and m["id"] not in skip]


def _motif_text(mt, ids):
    for m in (mt or []):
        if m["id"] in ids:
            return m["text"]
    return ""


def _sac_piece_name(sac):
    return _pn_letter(sac.get("sac_piece", "")).lower() if sac.get("sac_piece") else "piece"


def _brilliant_reason(bril, mt, k):
    """<= 2 sentences, in the order a coach says them: the tempo/threat first, then 'if they take, ...'."""
    sac = bril["sac"]
    ref = sac.get("refutation")
    kind = bril["kind"]
    piece = _sac_piece_name(sac)
    sq = _sq_name(sac["sac_square"]) if sac.get("sac_square") is not None else ""
    items = []
    if kind == "horizon":
        items.append(("headline", "A deep move that looks weak at shallow depth but is the only winning continuation."))
        items.extend(_motif_items(mt))
    elif kind == "mate_sac":
        n = mate_in_from_cp(k.get("cp_after_pov"))
        items.append(("headline", ("Forced mate in %d: the %s sacrifice on %s." % (n, piece, sq)) if n
                      else ("Forced mate: the %s sacrifice on %s." % (piece, sq))))
        if ref:
            items.append(("ref", ref["text"]))
        else:
            items.append(("ref", "The opponent has no defence against the mating attack."))
    else:
        tempo = _motif_text(mt, ("tempo",))
        if tempo:
            items.append(("tempo", tempo))
        elif kind in ("counter", "exposed"):
            items.append(("headline", "Leaves the %s on %s en prise for a bigger threat." % (piece, sq)))
        else:
            items.append(("headline", "%s sacrifice on %s." % (piece.capitalize(), sq)))
        if ref:
            items.append(("ref", ref["text"]))
        else:
            items.extend(_motif_items(mt, skip=("tempo",)))
    return _join_reason(items, 2)


def _great_verdict(k):
    """
    Great (!): the only move that saves / keeps the game. Never a trivial capture / recapture.
    Returns None or (topic, one-sentence reason, gap_text).
    """
    if k["obvious"]:
        return None
    if not (k["exact"] or (k["drop"] <= 0.4 and k.get("cpl_loss", 0.0) <= 15.0)):
        return None
    ws = k["wp_second"]
    if ws is None:
        return None
    g = k["g"]
    gap_req = 16.0 - 5.0 * g - (4.0 if k["prev_mistake"] else 0.0)
    if not (k["gap"] >= gap_req and k["wp_after"] >= 35.0 and ws < 86.0):
        return None
    gap_txt = "%.1f%%" % k["gap"]
    if k.get("cp_second_pov") is not None and k["cp_second_pov"] <= -MATE_CP and k.get("cp_after_pov", 0.0) > -500.0:
        return ("stops_mate", "Avoids checkmate - the only saving move.", gap_txt)
    if k["mate_before"] and not k["mate_second"]:
        return ("mate", "The only move that keeps the forced checkmate.", gap_txt)
    if ws <= 30.0 and k["wp_after"] >= 38.0:
        return ("hold", "The only move that holds the game - every alternative leaves you clearly worse.", gap_txt)
    if k["wp_after"] >= 60.0 and ws <= 48.0:
        return ("win", "The only move that keeps your winning advantage.", gap_txt)
    if k["prev_mistake"]:
        return ("punish", "The only accurate way to punish your opponent's mistake.", gap_txt)
    return ("critical", "Critical only-move: every other move gives up a lot.", gap_txt)


# ---------------------------------------------------------------- lines / walkthrough
def _parse_pv(pv):
    """Accepts None, a list/tuple of UCI strings or a space separated string -> list of UCI strings."""
    if not pv:
        return []
    if isinstance(pv, str):
        pv = pv.replace(",", " ").split()
    return [str(u).strip() for u in pv if str(u).strip()]


def _describe_step(b, mv, tag=""):
    side = "White" if b.turn == chess.WHITE else "Black"
    san = _move_label(b, mv)
    victim = b.piece_at(mv.to_square)
    txt = "%s plays %s" % (side, san)
    if victim is not None:
        txt += ", capturing the %s" % _pn(victim.piece_type)
    elif b.is_en_passant(mv):
        txt += ", capturing a pawn en passant"
    if san.endswith("#"):
        txt += ", checkmate"
    elif san.endswith("+"):
        txt += ", giving check"
    if tag:
        txt += " (%s)" % tag
    return {"side": side, "san": san, "text": txt, "uci": mv.uci()}


def _pv_steps(board, ucis, max_plies):
    """Replay an engine line; stops silently at the first illegal / malformed move."""
    steps = []
    b = board.copy(stack=False)
    for u in list(ucis)[:max_plies]:
        try:
            mv = chess.Move.from_uci(u)
        except Exception:
            break
        if mv not in b.legal_moves:
            break
        steps.append(_describe_step(b, mv))
        b.push(mv)
    return steps


def _find_mate_move(board, legal=None, occ=None):
    """Mate-in-1 for the side to move (pre-filtered, checks only)."""
    if occ is None:
        occ = _occ_of(board)
    if not _mate_plausible(occ, _king_squares(occ), board.turn):
        return None
    for mv in (legal if legal is not None else list(board.legal_moves)):
        if not board.gives_check(mv):
            continue
        b2 = board.copy(stack=False)
        b2.push(mv)
        if b2.is_checkmate():
            return mv
    return None


def _static_line(board, max_plies, seed=None):
    """
    Static look-ahead that follows FORCED moves only (no search): the seed moves (e.g. the refutation line),
    a single legal reply, a mate-in-1, or the capture that wins >= 2 points by SEE.  It stops as soon as the
    position stops being forcing, so it never invents a plan.
    """
    steps = []
    b = board.copy(stack=False)
    seed = list(seed or [])
    for _i in range(max_plies):
        mv = None
        tag = ""
        if seed:
            try:
                cand = chess.Move.from_uci(seed.pop(0))
            except Exception:
                cand = None
            if cand is not None and cand in b.legal_moves:
                mv = cand
            else:
                seed = []
        if mv is None:
            legal = list(b.legal_moves)
            if not legal:
                break
            if len(legal) == 1:
                mv = legal[0]
                tag = "the only legal move"
            else:
                occ = _occ_of(b)
                mv = _find_mate_move(b, legal, occ)
                if mv is None:
                    ks = _king_squares(occ)
                    best = None
                    for m in legal:
                        if occ.get(m.to_square) is None:
                            continue
                        g = _swap_from(occ, ks, m.from_square, m.to_square)
                        if g >= 2 and (best is None or g > best[0]):
                            best = (g, m)
                    if best is not None:
                        mv = best[1]
                        tag = "wins material"
        if mv is None:
            break
        steps.append(_describe_step(b, mv, tag))
        b.push(mv)
    return steps


def _steps_text(steps):
    return "; ".join("%d) %s" % (i + 1, s["text"]) for i, s in enumerate(steps))


def _fmt_eval(cp_pov):
    m = mate_in_from_cp(cp_pov)
    if m is not None:
        return ("a forced mate in %d for you" if cp_pov > 0 else "a forced mate in %d against you") % m
    return "%+.1f" % (cp_pov / 100.0)


# ---------------------------------------------------------------- deep_reason sections
def _gain_text(d):
    key = d["key"]
    sac = d.get("sac") or {}
    err = d.get("err") or {}
    # motifs describe the PLAYED move only for good moves; for errors they belong to the better move
    mt = (d.get("motifs") or []) if key in ("brilliant", "great", "best") else []
    parts = []
    cb, ca = d["cp_before_pov"], d["cp_after_pov"]
    if mate_in_from_cp(cb) is None and mate_in_from_cp(ca) is None and abs(ca - cb) < 15.0:
        parts.append("Your evaluation holds at %s (win chance %.0f%%)." % (_fmt_eval(ca), d["wp_after"]))
    else:
        parts.append("Evaluation (your side): %s -> %s, win chance %.0f%% -> %.0f%%." % (
            _fmt_eval(cb), _fmt_eval(ca), d["wp_before"], d["wp_after"]))

    if key == "brilliant" and sac.get("is_sacrifice"):
        ref = sac.get("refutation")
        comp = {"mate": "a forced checkmate", "fork": "a fork that wins the material back",
                "win_queen": "the enemy queen", "win_rook": "the enemy rook"}.get(ref["kind"]) if ref else "a lasting initiative"
        parts.append("Material: you invest %d points (the %s on %s) in exchange for %s." % (
            sac.get("net_offer", 0), _sac_piece_name(sac), _sq_name(sac["sac_square"]), comp))
    elif err.get("hanging"):
        h = err["hanging"]
        parts.append("Material: you can lose about %d points (the %s on %s)." % (h["gain"], h["piece"], h["sq_name"]))
    else:
        wm = _motif_text(mt, ("wins_material",))
        if wm:
            parts.append("Material: " + wm)

    for label, ids in (("King safety", _KING_IDS), ("Tempo", _TEMPO_IDS), ("Structure", _STRUCT_IDS)):
        t = _motif_text(mt, ids)
        if t:
            parts.append("%s: %s" % (label, t))
    if key in ("inaccuracy", "mistake", "blunder", "miss") and err.get("allows_mate"):
        parts.append("King safety: the king ends up in a forced mating net.")
    return " ".join(parts)


def _next_text(d):
    bb, ba, move, key = d["bb"], d["ba"], d["move"], d["key"]
    steps = []
    source = ""
    pv_after = d.get("pv_after")
    if pv_after:
        steps = _pv_steps(ba, pv_after, DEEP_MAX_PV_PLIES)
        source = "engine line"
    if not steps and not d.get("lite"):
        steps = _static_line(ba, DEEP_LOOKAHEAD_PLIES, d.get("seed"))
        source = "static look-ahead, forcing moves only - no engine line was supplied"
    elif not steps:
        source = "no engine line supplied"
    parts = []
    if len(steps) >= 2 or (steps and source == "engine line"):
        parts.append("Likely continuation (%s): %s." % (source, _steps_text(steps)))
    elif len(steps) == 1:
        parts.append("The only forcing follow-up is: %s (%s)." % (steps[0]["text"], source.split(",")[0]))
    else:
        parts.append("No forcing sequence is visible from here and no engine line was supplied, so the continuation is quiet "
                     "or unclear; pass an engine line (pv_uci) to see the exact moves.")
    ref = (d.get("sac") or {}).get("refutation") if key == "brilliant" else None
    if ref and ref.get("payoff") and source != "engine line":
        parts.append(ref["payoff"])

    if key in ("inaccuracy", "mistake", "blunder", "miss") and d.get("best_uci"):
        bsteps = []
        best_pv = d.get("best_pv")
        if best_pv:
            bsteps = _pv_steps(bb, best_pv, DEEP_MAX_PV_PLIES)
            bsrc = "engine line"
        if not bsteps:
            bsteps = _static_line(bb, 5, [d["best_uci"]])
            bsrc = "static look-ahead"
        if bsteps:
            parts.append("Better was: %s (%s)." % (_steps_text(bsteps), bsrc))
    return " ".join(parts)


def _build_deep_reason(d):
    why = " ".join(s.strip() for s in d.get("why", []) if s and s.strip())
    if not why:
        why = "The engine rates this move as %s." % d["key"]
    return "Why & how: %s\n\nWhat you gain / lose: %s\n\nWhat happens next: %s" % (why, _gain_text(d), _next_text(d))


def _why_brilliant(bril, mt, k):
    sac = bril["sac"]
    ref = sac.get("refutation")
    piece = _sac_piece_name(sac)
    sq = _sq_name(sac["sac_square"]) if sac.get("sac_square") is not None else ""
    kind = bril["kind"]
    out = []
    if kind == "horizon":
        out.append("At shallow depth this move looks weak, but deeper search shows it is the only continuation that keeps the advantage.")
    elif kind == "mate_sac":
        out.append("The %s is offered on %s although it can be captured, because every capture runs into a forced mate." % (piece, sq))
    elif kind in ("counter", "exposed"):
        out.append("The %s on %s is left attacked on purpose: the move creates a bigger threat first, so taking it costs the opponent more than it wins." % (piece, sq))
    else:
        out.append("The %s goes to %s, where the opponent can win it (net %d points of material)." % (piece, sq, sac.get("net_offer", 0)))
    if ref:
        out.append(ref["text"])
        if not ref.get("complete", True):
            out.append("(Other captures exist, so the engine evaluation - not this line alone - confirms the sacrifice.)")
    for m in mt:
        if m["id"] not in ("check", "tempo", "material_threat") and (not ref or m["id"] not in ("fork", "royal_fork", "mate")):
            out.append(m["text"])
            break
    out.append("The engine confirms it is the top move and your evaluation stays at %s." % _fmt_eval(k.get("cp_after_pov", 0.0)))
    return out


def _why_great(great, mt, k):
    out = ["%s" % great[1]]
    out.append("The next best move would lower your win chance by about %s." % great[2])
    for m in mt:
        if m["id"] != "check":
            out.append(m["text"])
            break
    return out


def _why_best(mt, k):
    out = [m["text"] for m in mt if m["id"] != "check"][:2]
    if not out:
        out.append("It is the engine's first choice: it keeps the evaluation at %s without creating any weakness." % _fmt_eval(k.get("cp_after_pov", 0.0)))
    return out


def _why_error(err, best_lbl, tactic, extra=None, cpl=None, decided=False):
    out = list(extra or [])
    out.extend(err.get("sentences", []))
    if not out:
        out.append("No single tactic refutes the move; the engine simply finds a stronger plan.")
    if cpl is not None and cpl >= 30.0:
        out.append("It costs about %d centipawns (%.1f pawns of evaluation)%s." % (
            int(round(cpl)), cpl / 100.0,
            " - the position was already lopsided, so the win-chance percentage hides most of the damage" if decided else ""))
    if best_lbl:
        if tactic is not None:
            out.append("The better move was %s: %s" % (best_lbl, tactic["motifs"][0]["text"]))
        else:
            out.append("The better move was %s." % best_lbl)
    return out


# ============================================================================
# MASTER MULTI-ALGORITHM CLASSIFIER (CHESS.COM + CHESSIS + LICHESS v4)
# ============================================================================
def classify_move_chesscom(
    board_before,
    move,
    cp_before_white,
    cp_after_white,
    best_move_uci,
    second_best_cp_white=None,
    prev_move_was_mistake=False,
    opening_fen_index=None,
    in_book_so_far=True,
    player_elo=1200,
    ply_number=1,
    shallow_cp_white=None,
    shallow_best_uci=None,
    pv_uci=None,
    best_pv_uci=None,
):
    """
    pv_uci       optional engine line AFTER the played move (opponent's reply first); a line that starts with the
                 played move itself is accepted too.  list of UCI strings or a space separated string.
    best_pv_uci  optional engine line from board_before starting with the engine's best move.
    Both only feed `deep_reason` ("What happens next"); without them a static forced look-ahead is used.
    """
    mover_is_white = (board_before.turn == chess.WHITE)
    board_after = board_before.copy(stack=False)
    board_after.push(move)

    wp_before = pov_win_prob(cp_before_white, mover_is_white)
    wp_after = pov_win_prob(cp_after_white, mover_is_white)
    cp_before_pov = pov_cp(cp_before_white, mover_is_white)
    cp_after_pov = pov_cp(cp_after_white, mover_is_white)
    win_drop = max(0.0, wp_before - wp_after)
    cpl_loss = max(0.0, cp_before_pov - cp_after_pov)
    is_exact_best = bool(best_move_uci and move.uci() == best_move_uci)
    eff_drop = _effective_drop(win_drop, cpl_loss, cp_before_pov, cp_after_pov, is_exact_best)
    move_acc = lichess_move_accuracy(wp_before, wp_before - eff_drop)
    move_label = _move_label(board_before, move, board_after)
    cache = {}

    pv_list = _parse_pv(pv_uci)
    best_pv_list = _parse_pv(best_pv_uci)
    if pv_list and pv_list[0] == move.uci():
        pv_list = pv_list[1:]
    elif not pv_list and best_pv_list and best_pv_list[0] == move.uci():
        pv_list = best_pv_list[1:]

    def _motifs(sac=None):
        if "m" not in cache:
            cache["m"] = detect_tactical_motifs(board_before, move, board_after, sac)
        return cache["m"]

    def _pack(key, reason, extra=None, motifs=None, deep=None):
        if key == "brilliant" and GENIUS_AS_SEPARATE_KEY and extra and extra.get("is_genius"):
            key_out = "genius"
        else:
            key_out = key
        res = dict(BADGE_META[key_out])
        res["win_drop"] = round(win_drop, 1)
        res["eff_drop"] = round(eff_drop, 1)
        res["move_acc"] = move_acc
        res["reason"] = reason
        res["deep_reason"] = ""
        res["in_book"] = False
        res["is_genius"] = False
        res["motifs"] = [m["id"] for m in (motifs or [])]
        res["motif_details"] = [m["text"] for m in (motifs or [])]
        res["move_label"] = move_label
        res["error_flags"] = None
        if extra:
            res.update(extra)
        if deep is not None and DEEP_REASON_ENABLED and key in _DEEP_KEYS:
            d = {"key": key, "bb": board_before, "ba": board_after, "move": move,
                 "cp_before_pov": cp_before_pov, "cp_after_pov": cp_after_pov,
                 "wp_before": wp_before, "wp_after": wp_after,
                 "pv_after": pv_list, "best_pv": best_pv_list or None, "best_uci": best_move_uci,
                 "motifs": motifs or []}
            d.update(deep)
            try:
                res["deep_reason"] = _build_deep_reason(d)
            except Exception:
                if DEBUG_RAISE:
                    raise
        return res

    # 1. BOOK CHECK FIRST (transposition-safe FEN lookup, re-entry allowed within the first 12 plies)
    if (in_book_so_far or ply_number <= 12) and ply_number <= 24 and opening_fen_index:
        after_key = _board_fen_key(board_after)
        if after_key in opening_fen_index:
            eco, op_name = opening_fen_index[after_key]
            return _pack("book", "Opening theory: %s" % op_name, {
                "opening": "%s: %s" % (eco, op_name), "in_book": True, "move_acc": 100.0, "win_drop": 0.0,
            })

    # 2. FORCED MOVE (only 1 legal move)
    if board_before.legal_moves.count() == 1:
        return _pack("forced", "Only legal move in the position.", {"move_acc": 100.0})

    # 3. CHECKMATE DELIVERED
    if board_after.is_checkmate():
        mt = _motifs()
        txt = mt[0]["text"] if (mt and mt[0]["id"] == "mate") else "Checkmate!"
        return _pack("best", txt, {"move_acc": 100.0, "win_drop": 0.0}, mt,
                     {"why": [txt, "Checkmate ends the game: no evaluation can beat it."]})

    wp_second = pov_win_prob(second_best_cp_white, mover_is_white) if second_best_cp_white is not None else None
    cp_second_pov = pov_cp(second_best_cp_white, mover_is_white) if second_best_cp_white is not None else None
    mpv_gap = (wp_before - wp_second) if wp_second is not None else 0.0
    generosity = _generosity(player_elo)

    occ_b = _occ_of(board_before)
    mat_ahead = _material(occ_b, board_before.turn) - _material(occ_b, not board_before.turn)
    mate_before = cp_before_pov >= MATE_CP
    mate_after = cp_after_pov >= MATE_CP
    mate_second = cp_second_pov is not None and cp_second_pov >= MATE_CP
    obvious = _is_obvious_capture(occ_b, move, _king_squares(occ_b))

    k = {
        "ply": ply_number, "g": generosity, "drop": win_drop, "cpl_loss": cpl_loss,
        "exact": is_exact_best, "cp_before_pov": cp_before_pov, "cp_after_pov": cp_after_pov,
        "cp_second_pov": cp_second_pov,
        "wp_before": wp_before, "wp_after": wp_after, "wp_second": wp_second, "gap": mpv_gap,
        "mate_before": mate_before, "mate_after": mate_after, "mate_second": mate_second,
        "mat_ahead": mat_ahead, "obvious": obvious, "mover_white": mover_is_white,
        "shallow_cp": shallow_cp_white, "shallow_best": shallow_best_uci,
        "prev_mistake": bool(prev_move_was_mistake),
    }

    # 4. BRILLIANT / GENIUS (!!)
    bril = _brilliant_verdict(board_before, board_after, move, k)
    if bril is not None:
        mt = _motifs(bril["sac"])
        ref = bril["sac"].get("refutation")
        seed = [ref["cap_uci"], ref["reply_uci"]] if ref else None
        return _pack("brilliant", _brilliant_reason(bril, mt, k),
                     {"is_genius": bool(bril["genius"]), "sac_piece": bril["sac"]["sac_piece"],
                      "brilliancy_score": bril["score"], "brilliancy_kind": bril["kind"]}, mt,
                     {"why": _why_brilliant(bril, mt, k), "sac": bril["sac"], "seed": seed})

    # 5. GREAT (!)
    great = _great_verdict(k)
    if great is not None:
        mt = _motifs()
        return _pack("great", _join_reason([(great[0], great[1])] + _motif_items(mt), 2), None, mt,
                     {"why": _why_great(great, mt, k)})

    # 6. BEST / EXCELLENT / GOOD (strict non-best & lopsided CPL guards; thresholds relaxed for a secure winner)
    secure_winner = (cp_before_pov >= WINNER_SECURE_BEFORE and cp_after_pov >= WINNER_SECURE_AFTER)
    relax = WINNER_RELAX if secure_winner else 1.0
    lopsided_eval = (not is_exact_best) and (not mate_before) and (abs(cp_before_pov) < 1200.0)
    lopsided_inaccuracy = lopsided_eval and (cpl_loss >= CPL_INACCURACY * relax)
    lopsided_mistake = lopsided_eval and (cpl_loss >= CPL_MISTAKE * relax)

    if not lopsided_inaccuracy:
        if is_exact_best or (win_drop <= 0.4 and cpl_loss <= 15.0):
            mt = _motifs()
            txt = _join_reason(_motif_items(mt), 2) or "Best engine move."
            tactical = any(m["id"] in _ALLOWED_TACTIC_IDS or m["id"] in ("mate_threat", "material_threat", "tempo", "check")
                           for m in mt) or board_before.is_capture(move)
            return _pack("best", txt, None, mt, {"why": _why_best(mt, k), "lite": not tactical})
        if win_drop <= THRESH_EXCELLENT and cpl_loss <= CPL_EXCELLENT * relax:
            mt = _motifs()
            return _pack("excellent", _join_reason([("h", "Excellent move.")] + _motif_items(mt), 2), None, mt)
        if win_drop <= THRESH_GOOD and cpl_loss < CPL_GOOD * relax:
            mt = _motifs()
            return _pack("good", _join_reason([("h", "Solid move.")] + _motif_items(mt), 2), None, mt)

    best_lbl = _best_label(board_before, best_move_uci)
    best_txt = (" Best was %s." % best_lbl) if best_lbl else ""

    # Structured error flags (v5.2): never parse English text to decide Miss vs Blunder
    err = _analyze_error(board_before, board_after, move, cp_before_pov, cp_after_pov, scan_tactic=False)
    self_blundered = err["self_blundered"]

    def _flags(mate_lost=False):
        return {"allows_mate": bool(err["allows_mate"]), "mate_in_one": bool(err["mate_in_one"]),
                "hanging": bool(err["hanging"]), "hanging_free": bool(err["hanging"] and err["hanging"]["free"]),
                "allowed_tactic": bool(err.get("allowed_tactic")), "self_blundered": bool(self_blundered),
                "mate_lost": bool(mate_lost)}

    # 7. MISS (x): failed to punish a mistake / missed forced mate / missed a winning tactic
    # Requires: position still playable after the move (wp_after >= 42), no self-inflicted blunder, a clear chance before.
    if win_drop >= 11.5 and wp_after >= 42.0 and not self_blundered:
        mate_lost = mate_before and not mate_after
        opp_mistake_miss = bool(prev_move_was_mistake) and wp_before >= 68.0 and win_drop >= 12.0
        tactic = None
        if not mate_lost and not opp_mistake_miss and wp_before >= 68.0 and win_drop >= 14.0:
            tactic = _best_move_tactic(board_before, best_move_uci)
        elif (mate_lost or opp_mistake_miss) and best_lbl:
            tactic = _best_move_tactic(board_before, best_move_uci)
        if mate_lost or opp_mistake_miss or tactic is not None:
            why = []
            if mate_lost:
                txt = "Missed forced checkmate!" + best_txt
                why.append("You had a forced checkmate before this move, and after it the mate is gone.")
            elif tactic is not None:
                txt = "Missed tactic: %s was winning. %s" % (tactic["label"], tactic["motifs"][0]["text"])
                why.append("The best move %s was winning: %s" % (tactic["label"], tactic["motifs"][0]["text"]))
            else:
                txt = "Missed the chance to punish your opponent's mistake." + best_txt
                why.append("Your opponent's last move was a mistake and this move does not take advantage of it.")
            if best_lbl and tactic is None:
                why.append("The move that kept the advantage was %s." % best_lbl)
            return _pack("miss", txt, {"missed_mate": bool(mate_lost), "error_flags": _flags(mate_lost)},
                         tactic["motifs"] if tactic else None, {"why": why, "err": err, "best_lbl": best_lbl})

    # 8. INACCURACY / MISTAKE / BLUNDER
    if win_drop <= THRESH_INACCURACY and not lopsided_mistake:
        return _pack("inaccuracy", "Small inaccuracy." + best_txt, {"error_flags": _flags()}, None,
                     {"why": _why_error(err, best_lbl, None, None, cpl_loss, abs(cp_before_pov) >= 300.0),
                      "err": err, "best_lbl": best_lbl})
    _attach_allowed_tactic(err, board_before, board_after)
    mate_lost = mate_before and not mate_after
    if win_drop <= THRESH_MISTAKE:
        head, generic, key = "Mistake", "this gives away a clear advantage.", "mistake"
    else:
        head, generic, key = "Blunder", "this loses a major part of the advantage.", "blunder"
    if mate_lost:
        body = "Missed a forced checkmate."
    else:
        body = err["text"] or generic
    tactic = _best_move_tactic(board_before, best_move_uci) if best_lbl else None
    extra_why = ["You had a forced checkmate before this move; now it is gone."] if mate_lost else None
    return _pack(key, ("%s: %s%s" % (head, body, best_txt)).strip(), {"error_flags": _flags(mate_lost)},
                 tactic["motifs"] if tactic else None,
                 {"why": _why_error(err, best_lbl, tactic, extra_why, cpl_loss, abs(cp_before_pov) >= 300.0),
                  "err": err, "best_lbl": best_lbl, "best_tactic": tactic,
                  "seed": [err["allowed_tactic"]["uci"]] if err.get("allowed_tactic") else None})


# ============================================================================
# FULL GAME CLASSIFICATION
# ============================================================================
def _pick_line(source, idx, rec_value):
    """Engine line for record `idx`: per-record value first, else dict keyed by 1-based ply, else list aligned with records."""
    if rec_value:
        return rec_value
    if isinstance(source, dict):
        return source.get(idx + 1)
    if isinstance(source, (list, tuple)) and idx < len(source):
        return source[idx]
    return None


def classify_full_game(moves_records, opening_fen_index=None, player_elo=1200, pv_uci=None, best_pv_uci=None, white_elo=None, black_elo=None, result=None):
    """
    Optional engine lines for the deep_reason walkthrough (all default None, nothing breaks without them):
      per-record keys "pv_uci" / "best_pv_uci" (win), or the arguments pv_uci / best_pv_uci given as a dict keyed by
      1-based ply or a list aligned with moves_records.
    """
    results = []
    in_book = True
    prev_mistake = False

    accs = []
    sides = []
    cpls = {"w": [], "b": []}
    win_series = []
    phases = {"wO": [], "bO": [], "wM": [], "bM": [], "wE": [], "bE": []}

    keys_order = ["book", "brilliant", "great", "best", "excellent", "good", "forced", "inaccuracy", "mistake", "miss", "blunder"]
    if GENIUS_AS_SEPARATE_KEY:
        keys_order.insert(2, "genius")
    counts = {"w": dict((k, 0) for k in keys_order), "b": dict((k, 0) for k in keys_order)}

    for idx, rec in enumerate(moves_records):
        ply = idx + 1
        b = chess.Board(rec["fen_before"])
        mv = chess.Move.from_uci(rec["move_uci"])
        is_w = (b.turn == chess.WHITE)
        side = "w" if is_w else "b"

        cp_b = rec.get("cp_before", 0)
        cp_a = rec.get("cp_after", cp_b)
        best_u = rec.get("best_uci", "")
        sec_cp = rec.get("second_cp", None)

        try:
            cls = classify_move_chesscom(
                board_before=b, move=mv, cp_before_white=cp_b, cp_after_white=cp_a, best_move_uci=best_u,
                second_best_cp_white=sec_cp, prev_move_was_mistake=prev_mistake,
                opening_fen_index=opening_fen_index, in_book_so_far=in_book, player_elo=player_elo,
                ply_number=ply, shallow_cp_white=rec.get("shallow_cp"),
                shallow_best_uci=rec.get("shallow_best_uci"),
                pv_uci=_pick_line(pv_uci, idx, rec.get("pv_uci")),
                best_pv_uci=_pick_line(best_pv_uci, idx, rec.get("best_pv_uci")),
            )
        except Exception as err:                         # a detector bug must never kill a whole review
            if DEBUG_RAISE:
                raise
            cls = _fallback_classification(cp_b, cp_a, is_w, err)
        results.append(cls)

        in_book = bool(cls.get("in_book", False))
        prev_mistake = cls["key"] in ("mistake", "blunder", "miss")
        if cls["key"] in counts[side]:
            counts[side][cls["key"]] += 1

        # Clamp evals to [-700, +700] before CPL so already-won/mate endgames
        # never add fake CPL spikes when win probability stays 99%!
        _cb = max(-700.0, min(700.0, float(cp_b)))
        _ca = max(-700.0, min(700.0, float(cp_a)))
        cpl = max(0.0, (_cb - _ca) if is_w else (_ca - _cb))
        if (is_w and _cb >= 550.0 and _ca >= 500.0) or ((not is_w) and _cb <= -550.0 and _ca <= -500.0):
            cpl *= 0.20
        cpl = int(round(min(450.0, cpl)))
        if idx == 0:
            win_series.append(cp_to_win_prob(cp_b))
        win_series.append(cp_to_win_prob(cp_a))
        accs.append(cls["move_acc"])
        sides.append(is_w)
        cpls[side].append(cpl)

        npm = sum(PIECE_VALUES[v[1]] for v in _occ_of(b).values() if v[1] not in (chess.PAWN, chess.KING))
        if npm <= 26:
            phases[side + "E"].append(cpl)
        elif ply <= 20:
            phases[side + "O"].append(cpl)
        else:
            phases[side + "M"].append(cpl)

    weights = volatility_weights(win_series, len(results))
    w_acc = weighted_game_accuracy([a for a, s in zip(accs, sides) if s], [x for x, s in zip(weights, sides) if s])
    b_acc = weighted_game_accuracy([a for a, s in zip(accs, sides) if not s], [x for x, s in zip(weights, sides) if not s])
    w_acpl = int(round(sum(cpls["w"]) / float(len(cpls["w"])))) if cpls["w"] else 0
    b_acpl = int(round(sum(cpls["b"]) / float(len(cpls["b"])))) if cpls["b"] else 0

    def _pg(arr):
        return phase_grade(sum(arr) / float(len(arr))) if arr else "--"

    return {
        "moves": results,
        "summary": {
            "white": {
                "accuracy": w_acc, "acpl": w_acpl,
                "est_elo": estimate_performance_elo(w_acc, w_acpl, counts=counts["w"], base_elo=white_elo, opponent_elo=black_elo, result=(1.0 if result=="1-0" else (0.0 if result=="0-1" else (0.5 if result=="1/2-1/2" else None)))),
                "opening_grade": _pg(phases["wO"]),
                "middle_grade": _pg(phases["wM"]),
                "endgame_grade": _pg(phases["wE"]),
                "counts": counts["w"],
            },
            "black": {
                "accuracy": b_acc, "acpl": b_acpl,
                "est_elo": estimate_performance_elo(b_acc, b_acpl, counts=counts["b"], base_elo=black_elo, opponent_elo=white_elo, result=(0.0 if result=="1-0" else (1.0 if result=="0-1" else (0.5 if result=="1/2-1/2" else None)))),
                "opening_grade": _pg(phases["bO"]),
                "middle_grade": _pg(phases["bM"]),
                "endgame_grade": _pg(phases["bE"]),
                "counts": counts["b"],
            },
        },
    }


# ============================================================================
# SELF-TEST  (python chess_classifier.py)
# Engine numbers below are SYNTHETIC (centipawns, white POV) chosen to mimic what Stockfish would report;
# the test verifies the rule engine (SEE, sacrifice detection, guards, motifs, book), not Stockfish.
# ============================================================================
def _run_self_test():
    import time
    global DEBUG_RAISE
    DEBUG_RAISE = True
    results = []

    def check(name, cond, detail=""):
        results.append((name, bool(cond), detail))

    timings = []

    def timed(fn, *a, **kw):
        t0 = time.time()
        r = fn(*a, **kw)
        timings.append((time.time() - t0) * 1000.0)
        return r

    idx = build_opening_fen_index(None)

    # --- SEE: x-ray battery and absolute-pin awareness
    occ = _occ_of(chess.Board("4r2k/8/8/4n3/8/8/4R3/4R1K1 w - - 0 1"))
    ks = _king_squares(occ)
    see_val = _swap_from(occ, ks, 12, 36)                          # Re2 x e5 with Re1 x-ray behind
    check("SEE x-ray battery (Rxe5 wins knight)", see_val == 3, "got %s" % see_val)
    occ = _occ_of(chess.Board("4k3/3n4/8/4p3/B7/8/8/4R1K1 w - - 0 1"))
    ks = _king_squares(occ)
    see_val = _swap_from(occ, ks, 4, 36)                           # Re1 x e5, Nd7 is pinned by Ba4
    check("SEE absolute pin (pinned knight cannot recapture)", see_val == 1, "got %s" % see_val)

    # --- 1. Greek Gift Bxh7+
    b = chess.Board("r4rk1/pbqn1ppp/1p2p3/3p4/3P4/2PB1N2/PP3PPP/R2Q1RK1 w - - 0 12")
    mv = chess.Move.from_uci("d3h7")
    r = timed(classify_move_chesscom, b, mv, 30, 120, "d3h7", second_best_cp_white=10, ply_number=23, player_elo=1500)
    check("Greek Gift Bxh7+ -> Brilliant", r["key"] == "brilliant" and r.get("sac_piece") == "B", "%s | %s" % (r["key"], r["reason"]))
    check("Greek Gift motif text", "greek_gift" in r["motifs"], str(r["motifs"]))

    # --- 2. Counter-attack sacrifice Rf8!! (ignores cxd4, hits the queen on f7)
    b = chess.Board("r3r2k/pp3Qpp/8/8/3n4/2P5/PP3PPP/R5K1 b - - 0 18")
    mv = chess.Move.from_uci("e8f8")
    r = timed(classify_move_chesscom, b, mv, -20, -25, "e8f8", second_best_cp_white=350, ply_number=36, player_elo=1500)
    check("Counter-attack Rf8!! -> Brilliant (counter)", r["key"] == "brilliant" and r.get("brilliancy_kind") == "counter",
          "%s | %s" % (r["key"], r["reason"]))

    # --- 3. Forced-mate queen sacrifice (smothered mate Qg8+!!, same code path as ...Qf3+!!)
    b = chess.Board("5r1k/pp4pp/8/3QN3/2B5/8/PP3PPP/6K1 w - - 0 25")
    mv = chess.Move.from_uci("d5g8")
    r = timed(classify_move_chesscom, b, mv, 9400, 9500, "d5g8", second_best_cp_white=300, ply_number=49, player_elo=2000)
    check("Forced-mate Queen sac Qg8+ -> Brilliant+Genius", r["key"] == "brilliant" and r["is_genius"] and r.get("brilliancy_kind") == "mate_sac",
          "%s | %s" % (r["key"], r["reason"]))

    # --- 4. Check-block guard: Rf6 interposing on a guarded square (-2 SEE) must NOT be brilliant
    b = chess.Board("5r1k/p2np2p/8/8/6N1/8/PQ3PPP/6K1 b - - 0 27")
    mv = chess.Move.from_uci("f8f6")
    sac = detect_piece_sacrifice(b, mv)
    r = timed(classify_move_chesscom, b, mv, 60, 60, "f8f6", second_best_cp_white=75, ply_number=54, player_elo=1500)
    check("Check-block guard Rf6 (sees exchange sac, not Brilliant)",
          sac["is_check_block"] and sac["net_offer"] == 2 and r["key"] != "brilliant", "%s | net=%s block=%s" % (r["key"], sac["net_offer"], sac["is_check_block"]))

    # --- 5. Promotion guard: c8=Q that is simply recaptured is not a queen sacrifice
    b = chess.Board("r5k1/2P3pp/8/8/8/8/6PP/6K1 w - - 0 40")
    mv = chess.Move.from_uci("c7c8q")
    sac = detect_piece_sacrifice(b, mv)
    r = timed(classify_move_chesscom, b, mv, 50, 50, "c7c8q", second_best_cp_white=40, ply_number=79, player_elo=1000)
    check("Promotion guard c8=Q (not a sacrifice, not Brilliant)", (not sac["is_sacrifice"]) and r["key"] != "brilliant", "%s | %s" % (r["key"], sac["is_sacrifice"]))

    # --- 6. Fork / Royal fork
    b = chess.Board("q3k3/8/8/3N4/8/8/8/4K3 w - - 0 1")
    ids = [m["id"] for m in detect_tactical_motifs(b, chess.Move.from_uci("d5c7"))]
    check("Royal fork Nc7+ (king + queen)", "royal_fork" in ids, str(ids))

    # --- 7. Absolute pin
    b = chess.Board("4k3/8/8/4n3/8/8/7K/6R1 w - - 0 1")
    ids = [m["id"] for m in detect_tactical_motifs(b, chess.Move.from_uci("g1e1"))]
    check("Absolute pin Re1 (knight pinned to king)", "pin" in ids, str(ids))

    # --- 8. Back-rank mate motif
    b = chess.Board("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1")
    r = timed(classify_move_chesscom, b, chess.Move.from_uci("a1a8"), 9990, 9999, "a1a8", ply_number=61)
    check("Back-rank mate Ra8#", r["key"] == "best" and "Back-rank" in r["reason"], r["reason"])

    # --- 9. Book transposition: 1.Nf3 d5 2.d4 Nf6 == 1.d4 d5 2.Nf3 Nf6
    b = chess.Board()
    for san in ("Nf3", "d5", "d4"):
        b.push(b.parse_san(san))
    r = timed(classify_move_chesscom, b, b.parse_san("Nf6"), 20, 20, "g8f6", opening_fen_index=idx, in_book_so_far=False, ply_number=4)
    check("Book transposition re-entry (ply 4)", r["key"] == "book" and r["in_book"], "%s | %s" % (r["key"], r["reason"]))
    r2 = timed(classify_move_chesscom, b, b.parse_san("Nf6"), 20, 20, "g8f6", opening_fen_index=idx, in_book_so_far=False, ply_number=14)
    check("No book re-entry after ply 12", r2["key"] != "book", r2["key"])

    # --- 10. Full-game schema
    recs = []
    bb = chess.Board()
    for san in ("e4", "e5", "Nf3", "Nc6"):
        m = bb.parse_san(san)
        recs.append({"fen_before": bb.fen(), "move_uci": m.uci(), "cp_before": 20, "cp_after": 20, "best_uci": m.uci()})
        bb.push(m)
    g = classify_full_game(recs, idx, 1200)
    sw = g["summary"]["white"]
    need = ("accuracy", "acpl", "est_elo", "opening_grade", "middle_grade", "endgame_grade", "counts")
    check("classify_full_game summary schema", all(x in sw for x in need) and len(g["moves"]) == 4 and g["moves"][0]["key"] == "book", str(sorted(sw.keys())))
    check("BADGE_META has all 12 keys", len(BADGE_META) == 12 and all(
        set(v.keys()) >= set(["key", "label", "symbol", "color", "text", "svg"]) for v in BADGE_META.values()), str(len(BADGE_META)))

    # --- 11. Real game regressions (v4.1): 22...Bg3!! at -9.4, 18...Rf8!! with sec=None, 27...Rf6 block, 23.c4 lopsided, Nbd2 SAN
    b_bg3 = chess.Board("4rrk1/pp3ppp/8/2p1P3/3P1R1b/2P2P1q/PP3P2/R2Q2K1 b - - 0 22")
    mv_bg3 = b_bg3.parse_san("Bg3")
    r_bg3 = timed(classify_move_chesscom, b_bg3, mv_bg3, -940, -940, mv_bg3.uci(), second_best_cp_white=-700, ply_number=44, player_elo=1200)
    r_bg3_n = timed(classify_move_chesscom, b_bg3, mv_bg3, -940, -940, mv_bg3.uci(), second_best_cp_white=None, ply_number=44, player_elo=1200)
    check("Real 22...Bg3!! (-9.4, sec=-700) -> Brilliant + fork refutation",
          r_bg3["key"] == "brilliant" and "forks" in r_bg3["reason"].lower(), "%s | %s" % (r_bg3["key"], r_bg3["reason"]))
    check("Real 22...Bg3!! (-9.4, sec=None) -> Brilliant",
          r_bg3_n["key"] == "brilliant", "%s | %s" % (r_bg3_n["key"], r_bg3_n["reason"]))

    b_rf8 = chess.Board("2bq3r/2NkbQ1p/3p4/3Npp2/3n4/2P2P2/PP2r1PP/R4RK1 b - - 0 18")
    mv_rf8 = b_rf8.parse_san("Rf8")
    r_rf8_n = timed(classify_move_chesscom, b_rf8, mv_rf8, -209, -209, mv_rf8.uci(), second_best_cp_white=None, ply_number=36, player_elo=1200)
    check("Real 18...Rf8!! (sec=None) -> Brilliant + queen refutation",
          r_rf8_n["key"] == "brilliant" and "rxf7" in r_rf8_n["reason"].lower(), "%s | %s" % (r_rf8_n["key"], r_rf8_n["reason"]))

    b_rf6 = chess.Board("3q1r2/1r2b3/4k1Q1/2pNpp2/5P2/8/P5PP/3R1K2 b - - 0 27")
    mv_rf6 = b_rf6.parse_san("Rf6")
    r_rf6 = timed(classify_move_chesscom, b_rf6, mv_rf6, -643, -643, mv_rf6.uci(), second_best_cp_white=-200, ply_number=54, player_elo=1200)
    check("Real 27...Rf6 check-block (sec=-200) -> NOT Brilliant",
          r_rf6["key"] != "brilliant", "%s | %s" % (r_rf6["key"], r_rf6["reason"]))

    b_c4 = chess.Board("3q1r2/1bNkb2Q/3p4/3Npp2/5P2/8/PrP3PP/R4K2 w - - 0 23")
    r_c4 = timed(classify_move_chesscom, b_c4, b_c4.parse_san("c4"), -450, -600, b_c4.parse_san("fxe5").uci(), second_best_cp_white=-520, ply_number=45, player_elo=1200)
    check("Real 23.c4 lopsided (-4.5 -> -6.0) -> Inaccuracy (not Good/Best)",
          r_c4["key"] == "inaccuracy", "%s | %s" % (r_c4["key"], r_c4["reason"]))

    b_qf3 = chess.Board("8/8/4kbQ1/2p1pp1K/5P2/3q4/Pr4PP/8 b - - 0 32")
    mv_qf3 = b_qf3.parse_san("Qf3+")
    r_qf3 = timed(classify_move_chesscom, b_qf3, mv_qf3, -9400, -9400, mv_qf3.uci(), second_best_cp_white=-9100, ply_number=64, player_elo=1200)
    check("Real 32...Qf3+!! -> Brilliant + Rxh2# refutation",
          r_qf3["key"] == "brilliant" and "rxh2#" in r_qf3["reason"].lower(), "%s | %s" % (r_qf3["key"], r_qf3["reason"]))

    b_dis = chess.Board("4k3/8/8/8/8/5N2/8/1N2K3 w - - 0 1")
    check("SAN disambiguation Nbd2", _move_label(b_dis, b_dis.parse_san("Nbd2")) == "Nbd2", _move_label(b_dis, b_dis.parse_san("Nbd2")))

    # --- 12. v5.0 Master Concepts: Smart Complexity, Mate Threat, Stops Mate, Saves Piece, Promotion, 7th Rank, Trade
    b_sharp = chess.Board("4rrk1/pp3ppp/8/2p1P3/3P1R1b/2P2P1q/PP3P2/R2Q2K1 b - - 0 22")
    comp_sharp = assess_position_complexity(b_sharp, idx, ply_number=44)
    check("Smart Complexity: sharp tactical position boosts depth", comp_sharp["tier"] == "sharp" and comp_sharp["depth_delta"] >= 2, str(comp_sharp))

    b_open = chess.Board("rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2")
    comp_book = assess_position_complexity(b_open, idx, ply_number=3)
    check("Smart Complexity: book position fast-tracks", comp_book["tier"] == "book" and comp_book["depth_delta"] < 0, str(comp_book))

    # Stops mate-in-1 (Black threatens Qxf2#, White plays Nh3 or Qf3)
    b_stop = chess.Board("r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/8/PPPP1PPP/RNBQK1NR w KQkq - 4 4")
    # Put Black Queen on f6 threatening Qxf2#? Wait on f6 with Bc5, Qxf2# is checkmate!
    b_stop = chess.Board("r1b1k1nr/pppp1ppp/2n2q2/2b1p3/2B1P3/8/PPPP1PPP/RNBQK1NR w KQkq - 4 4")
    r_stop = timed(classify_move_chesscom, b_stop, b_stop.parse_san("Nf3"), 0, 0, "g1f3", second_best_cp_white=-9900, ply_number=7)
    check("Defense: stops mate-in-1 threat detected", "stops_mate" in r_stop["motifs"], "%s | %s" % (r_stop["motifs"], r_stop["reason"]))

    # Threatens mate-in-1 (White plays Qh5 threatening Qxf7#)
    b_mthr = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/8/PPPP1PPP/RNBQK1NR w KQkq - 2 3")
    r_mthr = timed(classify_move_chesscom, b_mthr, b_mthr.parse_san("Qh5"), 20, 20, "d1h5", ply_number=5)
    check("Threat: threatens checkmate in 1 detected", "mate_threat" in r_mthr["motifs"], "%s | %s" % (r_mthr["motifs"], r_mthr["reason"]))

    # Trade motif on 8...Bxd4
    b_tr = chess.Board("r1b1k1nr/pp1p1ppp/2n1p3/q1b5/N2NP3/2P1B3/PP3PPP/R2QKB1R b KQkq - 0 8")
    r_tr = timed(classify_move_chesscom, b_tr, b_tr.parse_san("Bxd4"), 10, 10, "c5d4", ply_number=16)
    check("Positional: clean trade detected on 8...Bxd4", "trade" in r_tr["motifs"], "%s | %s" % (r_tr["motifs"], r_tr["reason"]))

    # --- 13. v5.1 Miss vs Blunder strict distinction
    # Case A: Dropping from +3.0 (wp=75%) into a clearly losing -2.5 (wp=28.5%) after opp mistake -> BLUNDER (not Miss!)
    b_mb1 = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 2 3")
    r_mb1 = timed(classify_move_chesscom, b_mb1, b_mb1.parse_san("a3"), 300, -250, "f3g5", prev_move_was_mistake=True, ply_number=15)
    check("Miss vs Blunder: dropping to losing (-2.5, wp~28%) is Blunder, not Miss",
          r_mb1["key"] == "blunder", "%s | %s" % (r_mb1["key"], r_mb1["reason"]))

    # Case B: Missing a winning punishment (+3.0 -> +0.2, wp 75% -> 52%, still equal/playable) -> MISS!
    r_mb2 = timed(classify_move_chesscom, b_mb1, b_mb1.parse_san("a3"), 300, 20, "f3g5", prev_move_was_mistake=True, ply_number=15)
    check("Miss vs Blunder: missing win while staying equal (+3.0 -> +0.2) is Miss",
          r_mb2["key"] == "miss", "%s | %s" % (r_mb2["key"], r_mb2["reason"]))

    # Case C: Hanging our own knight cleanly after opp mistake (even if wp_after stays ~44%) -> BLUNDER, not Miss!
    b_mb3 = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3")
    r_mb3 = timed(classify_move_chesscom, b_mb3, b_mb3.parse_san("Nxe5"), 350, -50, "f1b5", prev_move_was_mistake=True, ply_number=15)
    check("Miss vs Blunder: hanging own piece cleanly is Blunder, not Miss",
          r_mb3["key"] == "blunder", "%s | %s" % (r_mb3["key"], r_mb3["reason"]))

    # --- 14. v5.2: accuracy / Elo realism, winner-side CPL relax, structured flags, honest coach text, deep_reason
    import inspect
    check("Elo realism: ACPL 91 @ 88.2% is no longer 2350", estimate_performance_elo(88.2, 91) <= 2150,
          "got %s" % estimate_performance_elo(88.2, 91))
    check("Elo sanity: ACPL 40 @ 98.4% stays strong but sane", 1800 <= estimate_performance_elo(98.4, 40) <= 2850,
          "got %s" % estimate_performance_elo(98.4, 40))
    r_lop = timed(classify_move_chesscom, b_c4, b_c4.parse_san("c4"), -900, -990, b_c4.parse_san("fxe5").uci(), ply_number=45)
    check("Lopsided -9.0 -> -9.9 (90 cp lost): not Best, accuracy no longer ~97%",
          r_lop["key"] in ("good", "excellent") and r_lop["move_acc"] < 90.0, "%s acc=%s" % (r_lop["key"], r_lop["move_acc"]))
    mates = (mate_in_from_cp(9400), mate_in_from_cp(9900), mate_in_from_cp(-9700), mate_in_from_cp(5000))
    check("Mate decode 10000-100m: 9400->6, 9900->1, -9700->3, 5000->None", mates == (6, 1, 3, None), str(mates))

    # winner-side CPL relax: Black +9.0 staying totally winning is not an Inaccuracy/Mistake
    r_w1 = timed(classify_move_chesscom, b_bg3, b_bg3.parse_san("a6"), -900, -740, "h4g3", ply_number=44)
    r_w2 = timed(classify_move_chesscom, b_bg3, b_bg3.parse_san("a6"), -900, -640, "h4g3", ply_number=44)
    r_w3 = timed(classify_move_chesscom, b_c4, b_c4.parse_san("c4"), -450, -600, "f4e5", ply_number=45)
    check("Winner relax: +9.0 -> +7.4 is Good/Excellent (not Inaccuracy)", r_w1["key"] in ("good", "excellent"), r_w1["key"])
    check("Winner relax: +9.0 -> +6.4 is at most an Inaccuracy (not Mistake)", r_w2["key"] in ("inaccuracy", "good"), r_w2["key"])
    check("Loser keeps strict CPL guard: -4.5 -> -6.0 still Inaccuracy", r_w3["key"] == "inaccuracy", r_w3["key"])

    # structured flags instead of English substring matching
    src_cls = inspect.getsource(classify_move_chesscom)
    check("Miss/Blunder uses explicit flags (no text matching)", '" in detail' not in src_cls and "is left hanging" not in src_cls,
          "substring matching still present")
    check("error_flags: hanging own knight -> hanging_free + self_blundered",
          r_mb3["error_flags"] and r_mb3["error_flags"]["hanging_free"] and r_mb3["error_flags"]["self_blundered"], str(r_mb3["error_flags"]))
    check("error_flags: Miss is not a self-blunder", r_mb2["error_flags"] and not r_mb2["error_flags"]["self_blundered"], str(r_mb2["error_flags"]))

    # allowed-tactic explanation (no hanging piece, no mate-in-1): ...a6?? ignores Nc7+ royal fork
    b_ft = chess.Board("q3k3/p7/8/3N4/8/8/8/4K3 b - - 0 1")
    r_ft = timed(classify_move_chesscom, b_ft, b_ft.parse_san("a6"), -300, 800, "a8d5", ply_number=40)
    check("Mistake text names the allowed tactic (Nc7+ royal fork)",
          r_ft["key"] == "blunder" and "nc7+" in r_ft["reason"].lower() and "fork" in r_ft["reason"].lower()
          and r_ft["error_flags"]["allowed_tactic"], "%s | %s" % (r_ft["key"], r_ft["reason"]))

    # honest coach text: tempo only if real, ordered tempo -> refutation, de-duplicated
    check("No fake tempo: 27...Rf6 (rook can be captured) has no 'gaining a tempo'",
          "gaining a tempo" not in r_rf6["reason"] and "Blocks the check" in r_rf6["reason"], r_rf6["reason"])
    check("Order: tempo sentence comes before 'If White takes ...' (Bg3)",
          0 <= r_bg3["reason"].find("gaining a tempo") < r_bg3["reason"].find("If White takes"), r_bg3["reason"])
    check("Dedupe: 'Avoids checkmate' appears once", r_stop["reason"].lower().count("avoids checkmate") == 1, r_stop["reason"])
    check("Reason is concise (<= 2 sentences) for Bg3 / Rf8 / Qf3+",
          all(len([s for s in x["reason"].replace("!", ".").replace("#", "#.").split(". ") if s.strip()]) <= 3 for x in (r_bg3, r_rf8_n, r_qf3)),
          "%s || %s || %s" % (r_bg3["reason"], r_rf8_n["reason"], r_qf3["reason"]))

    # refutation: every capture is examined; a safe recapture means no concrete claim
    sac_bg3 = detect_piece_sacrifice(b_bg3, mv_bg3)
    check("Refutation 'complete' for 22...Bg3 (only fxg3 is possible)",
          sac_bg3["refutation"] is not None and sac_bg3["refutation"]["complete"] and sac_bg3["refutation"]["captures"] == 1, str(sac_bg3["refutation"]))
    b_ne2 = chess.Board("4rrk1/pp3ppp/8/2p1P3/3P1R1b/2P2P1q/PP2NP2/R2Q2K1 b - - 0 22")      # Ne2 also guards g3
    sac_ne2 = detect_piece_sacrifice(b_ne2, b_ne2.parse_san("Bg3"))
    r_ne2 = timed(classify_move_chesscom, b_ne2, b_ne2.parse_san("Bg3"), -940, -940, "h4g3", second_best_cp_white=None, ply_number=44)
    check("Safe recapture exists (Nxg3): no refutation claimed, not Brilliant",
          sac_ne2["refutation"] is None and r_ne2["key"] != "brilliant", "%s | %s" % (r_ne2["key"], sac_ne2["refutation"]))

    # two-tier reasoning: deep_reason
    parts = ("Why & how:", "What you gain / lose:", "What happens next:")
    check("deep_reason (Brilliant Bg3): 3 sections + refutation + static look-ahead fallback",
          all(p in r_bg3["deep_reason"] for p in parts) and "fxg3" in r_bg3["deep_reason"] and "static look-ahead" in r_bg3["deep_reason"],
          r_bg3["deep_reason"])
    r_pv = timed(classify_move_chesscom, b_bg3, mv_bg3, -940, -940, mv_bg3.uci(), second_best_cp_white=-700, ply_number=44,
                 pv_uci=["f2g3", "h3g3", "g1f1", "g3f4"])
    check("deep_reason uses a supplied engine PV (pv_uci)",
          "engine line" in r_pv["deep_reason"] and "Kf1" in r_pv["deep_reason"] and "Qxf4" in r_pv["deep_reason"], r_pv["deep_reason"])
    r_pv2 = timed(classify_move_chesscom, b_bg3, mv_bg3, -940, -940, mv_bg3.uci(), second_best_cp_white=-700, ply_number=44,
                  best_pv_uci="h4g3 f2g3 h3g3")
    check("deep_reason accepts best_pv_uci as a string starting with the played move", "engine line" in r_pv2["deep_reason"] and "Qxg3+" in r_pv2["deep_reason"], r_pv2["deep_reason"])
    r_bad = timed(classify_move_chesscom, b_bg3, mv_bg3, -940, -940, mv_bg3.uci(), second_best_cp_white=-700, ply_number=44,
                  pv_uci=["a1a1", "zzzz"])
    check("Garbage pv_uci never crashes (falls back to static look-ahead)", "static look-ahead" in r_bad["deep_reason"], r_bad["deep_reason"][-160:])
    b_mate = chess.Board("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1")
    r_best = timed(classify_move_chesscom, b_mate, chess.Move.from_uci("a1a8"), 9990, 9999, "a1a8", ply_number=61)
    r_book = classify_move_chesscom(chess.Board(), chess.Move.from_uci("e2e4"), 20, 20, "e2e4", opening_fen_index=idx, ply_number=1)
    deep_ok = all(x["deep_reason"] and all(p in x["deep_reason"] for p in parts) for x in
                  (r_bg3, r_rf6, r_best, r_c4, r_mb1, r_mb2, r_mb3, r_ft))
    check("deep_reason present for Brilliant/Great/Best/Inaccuracy/Blunder/Miss", deep_ok,
          str([(x["key"], bool(x["deep_reason"])) for x in (r_bg3, r_rf6, r_best, r_c4, r_mb1, r_mb2, r_mb3, r_ft)]))
    check("deep_reason is empty for Book / Forced", r_book["key"] == "book" and r_book["deep_reason"] == "", str(r_book["deep_reason"]))
    check("deep_reason (mistake) explains the allowed tactic and the better line",
          "fork" in r_ft["deep_reason"].lower() and "Better was" in r_ft["deep_reason"], r_ft["deep_reason"])
    g2 = classify_full_game(recs, idx, 1200, pv_uci={1: ["e7e5"]}, best_pv_uci=[["e2e4"], None, None, None])
    g3 = classify_full_game(recs, idx, 1200)
    check("classify_full_game accepts pv_uci / best_pv_uci (dict or list) and stays backward compatible",
          len(g2["moves"]) == 4 and len(g3["moves"]) == 4 and "deep_reason" in g2["moves"][0], "ok")

    ok = True
    print("Johnny Chess chess_classifier v%s self-test" % MODULE_VERSION)
    print("-" * 72)
    for name, passed, detail in results:
        print("[%s] %s" % ("PASS" if passed else "FAIL", name))
        if not passed or detail:
            print("       -> %s" % detail)
        ok = ok and passed
    if timings:
        print("-" * 72)
        print("classify_move_chesscom: avg %.2f ms, max %.2f ms over %d moves" % (sum(timings) / len(timings), max(timings), len(timings)))
    print("RESULT: %s (%d/%d passed)" % ("ALL PASSED" if ok else "FAILURES", sum(1 for r in results if r[1]), len(results)))
    DEBUG_RAISE = False
    return ok


if __name__ == "__main__":
    import sys
    sys.exit(0 if _run_self_test() else 1)
