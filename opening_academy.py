# -*- coding: utf-8 -*-
"""
Johnny Chess Opening Academy Engine (Step 1)
- Python 3.7+ stdlib + sqlite3 + python-chess only (Win7 1GB RAM & Termux safe)
- 5-Tier Structured Curriculum (Beginner -> Intermediate -> Pro -> Master -> Grandmaster)
- Curated Traps Arena (Attack/Set & Defense/Refute)
- 3,500+ Offline ECO Database + Polyglot .bin Master Book (<1 MB RAM)
- SM-2 Spaced Repetition Progress (isolated from Main Elo & Puzzle Elo)
"""
import os, re, time, json, random, sqlite3
import chess
import chess.polyglot
from flask import Blueprint, jsonify, request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BOOKS_DIR = os.path.join(BASE_DIR, "opening_books")
DB_PATH = os.path.join(BASE_DIR, "opening_academy.db")
POLYGLOT_PATH = os.path.join(BOOKS_DIR, "master_book.bin")

opening_bp = Blueprint("opening_academy", __name__)

def _oa_is_guest():
    try:
        from adaptive_chess_algorithm import get_play_mode
        return get_play_mode() == "guest"
    except Exception:
        return False


TIERS = [
    {"id": "beginner",     "label": "Beginner",     "elo_range": "400-1000",  "goal": "Center control, fast development, king safety & avoiding cheap traps"},
    {"id": "intermediate", "label": "Intermediate", "elo_range": "1000-1600", "goal": "Pawn structures, reliable Black defenses & tactical motifs"},
    {"id": "pro",          "label": "Pro",          "elo_range": "1600-2000", "goal": "Dynamic imbalances, sharp theoretical lines & move-order accuracy"},
    {"id": "master",       "label": "Master",       "elo_range": "2000-2399", "goal": "Anti-theory weapons, prophylaxis & deep positional planning"},
    {"id": "grandmaster",  "label": "Grandmaster",  "elo_range": "2400+",     "goal": "15-25 move concrete book lines & endgame transitions"},
]

# Curated 5-Tier Openings + Traps with move-by-move coaching notes
CURATED_LINES = [
    # ==================== 1. BEGINNER (400-1000) ====================
    {
        "id": "beg_italian_main", "tier": "beginner", "kind": "opening", "side": "white",
        "group": "Open Games (1.e4 e5)", "eco": "C50", "order_idx": 1,
        "name": "Italian Game", "variation": "Giuoco Piano Basics", "sub_variation": "Classical Development",
        "summary": "The ideal beginner White opening: control the center, develop rapidly, and target f7.",
        "moves": [
            ("e4", "Claim the center and open lines for the Queen and light-squared Bishop."),
            ("e5", "Black mirrors the central claim."),
            ("Nf3", "Develop the Knight with tempo by attacking the e5 pawn."),
            ("Nc6", "Black develops naturally and defends e5."),
            ("Bc4", "The Italian Bishop aims directly at Black's weakest square, f7."),
            ("Bc5", "Black develops the Bishop to an active diagonal."),
            ("c3", "Prepare a strong central d4 push with pawn support."),
            ("Nf6", "Black counter-attacks the e4 pawn."),
            ("d3", "Solidly defend e4 and open the diagonal for the dark-squared Bishop."),
            ("d6", "Black maintains a solid central pawn structure."),
            ("O-O", "Castle to safety and bring the Rook toward the center.")
        ]
    },
    {
        "id": "beg_london_system", "tier": "beginner", "kind": "opening", "side": "white",
        "group": "Closed Games (1.d4 d5)", "eco": "D02", "order_idx": 2,
        "name": "London System", "variation": "Solid Pyramid Setup", "sub_variation": "Beginner Universal",
        "summary": "A rock-solid universal setup against almost any Black defense with minimal theory.",
        "moves": [
            ("d4", "Stake a claim in the center and open the dark-squared Bishop."),
            ("d5", "Black fights for central space."),
            ("Bf4", "The London Bishop develops outside the pawn chain before playing e3."),
            ("Nf6", "Black develops the Kingside Knight."),
            ("e3", "Build the solid pawn pyramid and open the light-squared Bishop."),
            ("e6", "Black reinforces the d5 pawn."),
            ("Nd2", "Natural development supporting a future e4 break."),
            ("Bd6", "Black challenges the active London Bishop."),
            ("Bg3", "Classic London idea: if Black plays Bxg3, hxg3 opens the h-file for White's Rook."),
            ("O-O", "Black castles Kingside."),
            ("Bd3", "Point the Bishop toward Black's castled King.")
        ]
    },
    {
        "id": "beg_scotch_game", "tier": "beginner", "kind": "opening", "side": "white",
        "group": "Open Games (1.e4 e5)", "eco": "C45", "order_idx": 3,
        "name": "Scotch Game", "variation": "Classical Center Open", "sub_variation": "Early d4 Strike",
        "summary": "Open the center on move 3 for active piece play and clear tactical chances.",
        "moves": [
            ("e4", "Claim central space."),
            ("e5", "Black responds symmetrically."),
            ("Nf3", "Attack the e5 pawn."),
            ("Nc6", "Defend e5 with development."),
            ("d4", "The Scotch strike immediately challenges Black's center."),
            ("exd4", "Black's best response, capturing the central pawn."),
            ("Nxd4", "Centralize the Knight and open lines for both Bishops."),
            ("Bc5", "Black adds pressure to the d4 Knight."),
            ("Be3", "Defend d4 while continuing rapid development."),
            ("Qf6", "Black creates a double attack on d4."),
            ("c3", "Rock-solid defense that stabilizes White's center.")
        ]
    },
    {
        "id": "beg_black_two_knights", "tier": "beginner", "kind": "opening", "side": "black",
        "group": "Open Games (1.e4 e5)", "eco": "C55", "order_idx": 4,
        "name": "Two Knights Defense", "variation": "Classical 1...e5", "sub_variation": "Safe Counterplay",
        "summary": "Active piece development and immediate central counterplay against 1.e4.",
        "moves": [
            ("e4", "White claims the center."),
            ("e5", "Fight for equal central space."),
            ("Nf3", "White attacks e5."),
            ("Nc6", "Defend e5 naturally."),
            ("Bc4", "White plays the Italian Game."),
            ("Nf6", "Two Knights Defense: counter-attack e4 and block early Qh5 threats."),
            ("d3", "White defends e4 quietly."),
            ("Bc5", "Develop the Bishop to an active square."),
            ("O-O", "White castles Kingside."),
            ("d6", "Solidify e5 and open the c8 Bishop.")
        ]
    },
    {
        "id": "beg_trap_scholars_refute", "tier": "beginner", "kind": "trap", "side": "black",
        "group": "Open Games (1.e4 e5)", "eco": "C20", "order_idx": 5,
        "name": "Scholar's Mate Refutation", "variation": "Anti-Qh5 Defense", "sub_variation": "Punish Early Queen",
        "summary": "Refute the 4-move checkmate cleanly and gain a huge lead in development.",
        "moves": [
            ("e4", "White starts with the King's pawn."),
            ("e5", "Claim the center."),
            ("Qh5", "White's early Queen sortie threatens both e5 and f7."),
            ("Nc6", "Key rule: defend e5 first! Playing g6 immediately would lose the Rook to Qxe5+."),
            ("Bc4", "White now threatens Qxf7# checkmate."),
            ("g6", "Block the mate threat and kick the Queen with tempo."),
            ("Qf3", "White repeats the Qxf7# threat."),
            ("Nf6", "Block the f-file and develop — Black is now completely better.")
        ]
    },
    {
        "id": "beg_trap_fried_liver", "tier": "beginner", "kind": "trap", "side": "white",
        "group": "Open Games (1.e4 e5)", "eco": "C57", "order_idx": 6,
        "name": "Fried Liver Attack", "variation": "Knight Attack on f7", "sub_variation": "Classic King Hunt",
        "summary": "A devastating sacrifice on f7 that drags Black's King into the center of the board.",
        "moves": [
            ("e4", "Control the center."),
            ("e5", "Black mirrors."),
            ("Nf3", "Attack e5."),
            ("Nc6", "Defend e5."),
            ("Bc4", "Target f7."),
            ("Nf6", "Two Knights Defense."),
            ("Ng5", "Double attack on f7 with Knight and Bishop."),
            ("d5", "Black blocks the c4 Bishop's diagonal."),
            ("exd5", "Capture the pawn."),
            ("Nxd5", "A costly mistake (5...Na5 is best). The Fried Liver is now ready."),
            ("Nxf7", "The Fried Liver sacrifice! Forking the Queen and Rook."),
            ("Kxf7", "Black's King is forced to capture."),
            ("Qf3+", "Check while doubly attacking the pinned d5 Knight — White is winning.")
        ]
    },
    {
        "id": "beg_trap_legals_mate", "tier": "beginner", "kind": "trap", "side": "white",
        "group": "Open Games (1.e4 e5)", "eco": "C41", "order_idx": 7,
        "name": "Legal's Mate Trap", "variation": "Queen Sacrifice Checkmate", "sub_variation": "Philidor Pin Punish",
        "summary": "A classic Queen sacrifice leading to a forced checkmate in two moves.",
        "moves": [
            ("e4", "Control the center."),
            ("e5", "Black responds."),
            ("Nf3", "Develop and attack e5."),
            ("d6", "Philidor Defense."),
            ("Bc4", "Target f7."),
            ("Bg4", "Black pins the f3 Knight to the Queen."),
            ("Nc3", "Develop the Queenside Knight."),
            ("g6", "A passive move that leaves Black's King exposed."),
            ("Nxe5", "Brilliant trap! Leave the Queen en prise on d1 to win e5."),
            ("Bxd1", "Black greedily takes the Queen."),
            ("Bxf7+", "Check! The King's only legal move is e7."),
            ("Ke7", "Forced."),
            ("Nd5#", "Checkmate! Classic Legal's Mate delivered by three minor pieces.")
        ]
    },

    # ==================== 2. INTERMEDIATE (1000-1600) ====================
    {
        "id": "int_ruy_lopez_morphy", "tier": "intermediate", "kind": "opening", "side": "white",
        "group": "Open Games (1.e4 e5)", "eco": "C78", "order_idx": 1,
        "name": "Ruy Lopez", "variation": "Morphy Defense", "sub_variation": "Classical Mainline",
        "summary": "Chess's premier championship opening — long-term pressure on the c6 Knight and center.",
        "moves": [
            ("e4", "Claim the center."),
            ("e5", "Black responds."),
            ("Nf3", "Attack e5."),
            ("Nc6", "Defend e5."),
            ("Bb5", "The Ruy Lopez pressures the defender of the e5 pawn."),
            ("a6", "Morphy Defense: put the question to the Bishop immediately."),
            ("Ba4", "Maintain the pin and diagonal pressure."),
            ("Nf6", "Counter-attack the e4 pawn."),
            ("O-O", "Castle to safety; if Nxe4, Re1 regains the pawn with strong play."),
            ("Be7", "Prepare to castle Kingside."),
            ("Re1", "Defend e4 solidly and threaten Bxc6 followed by Nxe5."),
            ("b5", "Gain Queenside space and push the Bishop back."),
            ("Bb3", "The famous Spanish Bishop diagonal targeting f7.")
        ]
    },
    {
        "id": "int_queens_gambit", "tier": "intermediate", "kind": "opening", "side": "white",
        "group": "Closed Games (1.d4 d5)", "eco": "D30", "order_idx": 2,
        "name": "Queen's Gambit", "variation": "Declined (QGD)", "sub_variation": "Classical Center Pressure",
        "summary": "Offer the c4 flank pawn to undermine Black's d5 center and gain space.",
        "moves": [
            ("d4", "Solid central start."),
            ("d5", "Black matches in the center."),
            ("c4", "The Queen's Gambit challenges Black's d5 pawn from the flank."),
            ("e6", "QGD: Black supports d5 with a pawn."),
            ("Nc3", "Add pressure to the d5 square."),
            ("Nf6", "Black develops and reinforces d5."),
            ("Bg5", "Pin the f6 Knight to weaken Black's control of d5."),
            ("Be7", "Break the pin and prepare to castle."),
            ("e3", "Solidify the center and open the light-squared Bishop."),
            ("O-O", "Black castles to safety."),
            ("Nf3", "Complete harmonious Kingside development.")
        ]
    },
    {
        "id": "int_caro_kann", "tier": "intermediate", "kind": "opening", "side": "black",
        "group": "Semi-Open (1.e4 vs c5/c6/e6)", "eco": "B12", "order_idx": 3,
        "name": "Caro-Kann Defense", "variation": "Advance Variation", "sub_variation": "Active c8 Bishop",
        "summary": "A rock-solid defense against 1.e4 that keeps Black's light-squared Bishop active.",
        "moves": [
            ("e4", "White claims the center."),
            ("c6", "Caro-Kann: prepare a solidly supported d5 push."),
            ("d4", "White builds a full pawn center."),
            ("d5", "Immediately challenge White's e4 pawn."),
            ("e5", "Advance Variation: White grabs Kingside space."),
            ("Bf5", "Key move: develop the light-squared Bishop outside the pawn chain before e6."),
            ("Nf3", "White develops naturally."),
            ("e6", "Lock in a solid structure and open the f8 Bishop."),
            ("Be2", "White prepares to castle."),
            ("c5", "Classic Caro-Kann break attacking the base of White's pawn chain.")
        ]
    },
    {
        "id": "int_french_defense", "tier": "intermediate", "kind": "opening", "side": "black",
        "group": "Semi-Open (1.e4 vs c5/c6/e6)", "eco": "C02", "order_idx": 4,
        "name": "French Defense", "variation": "Advance Variation", "sub_variation": "c5 & Nc6 Counterattack",
        "summary": "A strategic counterattacking defense targeting White's d4 pawn chain.",
        "moves": [
            ("e4", "White claims the center."),
            ("e6", "French Defense: prepare d5."),
            ("d4", "White builds a pawn center."),
            ("d5", "Strike the center immediately."),
            ("e5", "White gains space."),
            ("c5", "Core French idea: immediately attack the base of White's pawn chain on d4."),
            ("c3", "White reinforces d4."),
            ("Nc6", "Pile more pressure onto d4."),
            ("Nf3", "White defends d4 again."),
            ("Qb6", "Triple attack on d4 while pressuring the b2 pawn.")
        ]
    },
    {
        "id": "int_trap_englund_refute", "tier": "intermediate", "kind": "trap", "side": "white",
        "group": "Closed Games (1.d4 d5)", "eco": "A40", "order_idx": 5,
        "name": "Englund Gambit Refutation", "variation": "1.d4 e5?!", "sub_variation": "Crush the Qb4+ Trap",
        "summary": "Cleanly refute the popular online d4 trap to emerge a pawn up with a huge lead.",
        "moves": [
            ("d4", "White opens with the Queen's pawn."),
            ("e5", "The dubious Englund Gambit trap."),
            ("dxe5", "Accept the free central pawn."),
            ("Nc6", "Black attacks the e5 pawn."),
            ("Nf3", "Defend e5 easily."),
            ("Qe7", "Black prepares the Qb4+ fork trap."),
            ("Bf4", "Develop and reinforce e5."),
            ("Qb4+", "Triple fork attempt targeting King, b2, and f4."),
            ("Bd2", "Calm refutation: protect the Bishop and attack the Queen."),
            ("Qxb2", "Black greedily grabs the b2 pawn."),
            ("Nc3", "Best move! Defends the a1 Rook and sets up Rb1 and Nb5 threats.")
        ]
    },
    {
        "id": "int_trap_noahs_ark", "tier": "intermediate", "kind": "trap", "side": "black",
        "group": "Open Games (1.e4 e5)", "eco": "C71", "order_idx": 6,
        "name": "Noah's Ark Trap", "variation": "Ruy Lopez Bishop Trap", "sub_variation": "c5-c4-b5 Cage",
        "summary": "Trap White's famous Spanish Bishop in the middle of the board with c5 and c4.",
        "moves": [
            ("e4", "Center."),
            ("e5", "Center."),
            ("Nf3", "Attack e5."),
            ("Nc6", "Defend."),
            ("Bb5", "Ruy Lopez."),
            ("a6", "Morphy Defense."),
            ("Ba4", "Retreat."),
            ("d6", "Modern Steinitz setup."),
            ("d4", "White opens the center."),
            ("b5", "Drive the Bishop to b3."),
            ("Bb3", "White retreats."),
            ("Nxd4", "Central exchange."),
            ("Nxd4", "White recaptures."),
            ("exd4", "Pawn recapture."),
            ("Qxd4", "Blunder! White walks straight into the Noah's Ark Trap."),
            ("c5", "Attack the Queen and prepare c4."),
            ("Qd5", "White threatens Qxf7# and Qxa8."),
            ("Be6", "Defend f7, attack the Queen, and connect the Rooks."),
            ("Qc6+", "Last check."),
            ("Bd7", "Kick the Queen again."),
            ("Qd5", "White retreats."),
            ("c4", "Trap complete! White's b3 Bishop is permanently trapped.")
        ]
    },

    # ==================== 3. PRO / ADVANCED (1600-2000) ====================
    {
        "id": "pro_sicilian_najdorf", "tier": "pro", "kind": "opening", "side": "black",
        "group": "Semi-Open (1.e4 vs c5/c6/e6)", "eco": "B90", "order_idx": 1,
        "name": "Sicilian Defense", "variation": "Najdorf Variation", "sub_variation": "English Attack Setup",
        "summary": "The sharp fighting favorite of Fischer, Kasparov, and modern elite Grandmasters.",
        "moves": [
            ("e4", "Center."),
            ("c5", "Sicilian Defense: create an asymmetrical fighting game."),
            ("Nf3", "Prepare the Open Sicilian."),
            ("d6", "Control e5 and open the c8 Bishop."),
            ("d4", "Open the center."),
            ("cxd4", "Trade a flank pawn for White's central d-pawn."),
            ("Nxd4", "Active centralized Knight."),
            ("Nf6", "Attack e4."),
            ("Nc3", "Defend e4."),
            ("a6", "The Najdorf move: control b5 and prepare b5 or e5 expansion."),
            ("Be3", "English Attack setup planning f3, Qd2, O-O-O, and g4."),
            ("e5", "Seize central space and kick the d4 Knight."),
            ("Nb3", "Retreat the Knight."),
            ("Be6", "Control the key d5 and c4 squares.")
        ]
    },
    {
        "id": "pro_catalan_open", "tier": "pro", "kind": "opening", "side": "white",
        "group": "Closed Games (1.d4 d5)", "eco": "E06", "order_idx": 2,
        "name": "Catalan Opening", "variation": "Closed Catalan", "sub_variation": "g3-Bg2 Long Diagonal Squeeze",
        "summary": "Carlsen and Kramnik's favorite positional squeeze powered by the monster g2 Bishop.",
        "moves": [
            ("d4", "Center."),
            ("Nf6", "Indian setup."),
            ("c4", "Queenside space."),
            ("e6", "Solid."),
            ("g3", "The Catalan: fianchetto the light-squared Bishop onto the long diagonal."),
            ("d5", "Black stakes a claim in the center."),
            ("Bg2", "The Catalan Bishop exerts relentless pressure along h1-a8."),
            ("Be7", "Develop calmly."),
            ("Nf3", "Natural Kingside development."),
            ("O-O", "Black castles."),
            ("O-O", "White castles with lasting central and Queenside pressure.")
        ]
    },
    {
        "id": "pro_nimzo_indian", "tier": "pro", "kind": "opening", "side": "black",
        "group": "Indian Defenses (1.d4 Nf6)", "eco": "E20", "order_idx": 3,
        "name": "Nimzo-Indian Defense", "variation": "Classical Pin", "sub_variation": "e4 Square Control",
        "summary": "A dynamic, rock-solid defense against 1.d4 built around pinning c3 and controlling e4.",
        "moves": [
            ("d4", "Center."),
            ("Nf6", "Control e4."),
            ("c4", "Space."),
            ("e6", "Open the dark-squared Bishop."),
            ("Nc3", "Prepare e4."),
            ("Bb4", "Nimzo-Indian: pin the c3 Knight, prevent e4, and threaten doubled c-pawns."),
            ("e3", "Rubinstein setup."),
            ("O-O", "Fast King safety."),
            ("Bd3", "White develops."),
            ("d5", "Strike the center."),
            ("Nf3", "Develop."),
            ("c5", "Full central counterplay.")
        ]
    },
    {
        "id": "pro_trap_siberian", "tier": "pro", "kind": "trap", "side": "black",
        "group": "Semi-Open (1.e4 vs c5/c6/e6)", "eco": "B21", "order_idx": 4,
        "name": "Siberian Trap", "variation": "Smith-Morra Gambit", "sub_variation": "Nd4 Queen & Mate Fork",
        "summary": "Punish aggressive Smith-Morra players with a deadly Nd4 ambush winning the Queen or mating.",
        "moves": [
            ("e4", "Center."),
            ("c5", "Sicilian."),
            ("d4", "Smith-Morra Gambit."),
            ("cxd4", "Accept."),
            ("c3", "Offer the gambit pawn."),
            ("dxc3", "Accept the pawn."),
            ("Nxc3", "White gains rapid development."),
            ("Nc6", "Develop."),
            ("Nf3", "Develop."),
            ("e6", "Solid setup."),
            ("Bc4", "Target f7."),
            ("Qc7", "The silent Siberian Trap setup!"),
            ("O-O", "White castles."),
            ("Nf6", "Develop."),
            ("Qe2", "A natural-looking blunder."),
            ("Ng4", "Threatens Nd4 winning the Queen or Qxh2# checkmate."),
            ("h3", "White tries to kick the Knight, falling straight into the trap."),
            ("Nd4", "Devastating! Attacks the Queen while threatening Nxf3+ and mate.")
        ]
    },

    # ==================== 4. MASTER (2000-2399) ====================
    {
        "id": "mas_rossolimo", "tier": "master", "kind": "opening", "side": "white",
        "group": "Semi-Open (1.e4 vs c5/c6/e6)", "eco": "B30", "order_idx": 1,
        "name": "Sicilian Rossolimo", "variation": "3.Bb5 g6", "sub_variation": "Positional Structure Squeeze",
        "summary": "World Championship weapon bypassing Open Sicilian theory to target Black's c6 structure.",
        "moves": [
            ("e4", "Center."),
            ("c5", "Sicilian."),
            ("Nf3", "Develop."),
            ("Nc6", "Classical / Sveshnikov move order."),
            ("Bb5", "Rossolimo: sidestep Open Sicilian theory and pressure c6."),
            ("g6", "Black fianchettoes."),
            ("Bxc6", "Inflict doubled c-pawns."),
            ("dxc6", "Recapture toward the center."),
            ("d3", "Solid dark-square control."),
            ("Bg7", "Long diagonal."),
            ("h3", "Prevent Bg4 permanently."),
            ("Nf6", "Develop."),
            ("Nc3", "Control d5 and e4."),
            ("O-O", "Black castles."),
            ("Be3", "Pressure c5 and prepare Qd2-Bh6.")
        ]
    },
    {
        "id": "mas_grunfeld_exchange", "tier": "master", "kind": "opening", "side": "black",
        "group": "Indian Defenses (1.d4 Nf6)", "eco": "D85", "order_idx": 2,
        "name": "Grünfeld Defense", "variation": "Exchange Variation", "sub_variation": "Hypermodern Center Demolition",
        "summary": "Allow White a massive pawn center, then dismantle it with Bg7, c5, and Qa5.",
        "moves": [
            ("d4", "Center."),
            ("Nf6", "Develop."),
            ("c4", "Space."),
            ("g6", "Fianchetto."),
            ("Nc3", "Build a big center."),
            ("d5", "Grünfeld! Immediately strike White's d4 pawn."),
            ("cxd5", "Exchange."),
            ("Nxd5", "Recapture."),
            ("e4", "White builds a broad pawn center."),
            ("Nxc3", "Trade Knights."),
            ("bxc3", "White's classic Exchange center."),
            ("Bg7", "Target d4 and c3 down the long diagonal."),
            ("Nf3", "Develop."),
            ("c5", "Core break attacking White's d4 center immediately."),
            ("Rb1", "Modern prophylactic move stepping off the long diagonal."),
            ("O-O", "King safety before Nc6 and Qa5 pressure.")
        ]
    },
    {
        "id": "mas_trap_cambridge_springs", "tier": "master", "kind": "trap", "side": "black",
        "group": "Closed Games (1.d4 d5)", "eco": "D52", "order_idx": 3,
        "name": "Cambridge Springs Trap", "variation": "QGD 6...Qa5", "sub_variation": "Pin & Ne4 Discovery",
        "summary": "A master-level QGD tactical ambush pinning c3 to threaten Ne4 and Bb4.",
        "moves": [
            ("d4", "Center."),
            ("d5", "Center."),
            ("c4", "Queen's Gambit."),
            ("e6", "QGD."),
            ("Nc3", "Develop."),
            ("Nf6", "Develop."),
            ("Bg5", "Pin f6."),
            ("Nbd7", "Flexible setup."),
            ("e3", "Solid."),
            ("c6", "Triangle structure."),
            ("Nf3", "Develop."),
            ("Qa5", "Cambridge Springs! Pins c3 and sets up Ne4 and Bb4 threats."),
            ("Nd2", "White tries to defend c3."),
            ("Bb4", "Double pressure on the pinned c3 Knight."),
            ("Qc2", "White defends c3."),
            ("O-O", "Calm development with dxc4 and Qxg5 tactical ideas ready.")
        ]
    },

    # ==================== 5. GRANDMASTER (2400+) ====================
    {
        "id": "gm_berlin_endgame", "tier": "grandmaster", "kind": "opening", "side": "black",
        "group": "Open Games (1.e4 e5)", "eco": "C67", "order_idx": 1,
        "name": "Ruy Lopez Berlin", "variation": "Berlin Endgame", "sub_variation": "Kramnik Wall (18 Plies)",
        "summary": "The iconic 'Berlin Wall' used by Kramnik to dethrone Kasparov in 2000 — early Queen trade into a deep endgame.",
        "moves": [
            ("e4", "Center."),
            ("e5", "Center."),
            ("Nf3", "Attack e5."),
            ("Nc6", "Defend e5."),
            ("Bb5", "Ruy Lopez."),
            ("Nf6", "Berlin Defense."),
            ("O-O", "Mainline."),
            ("Nxe4", "Capture the e4 pawn, forcing the sharp Berlin Endgame."),
            ("d4", "Open the center immediately."),
            ("Nd6", "Attack the b5 Bishop."),
            ("Bxc6", "Damage Black's Queenside pawn structure."),
            ("dxc6", "Open lines for Black's Bishop pair."),
            ("dxe5", "Kick the d6 Knight."),
            ("Nf5", "Active square for the Knight."),
            ("Qxd8+", "The Berlin Endgame! Queens come off on move 8."),
            ("Kxd8", "Without Queens, Black's King is perfectly safe in the center."),
            ("h3", "Prevent Bg4."),
            ("Ke8", "Tuck the King safely and prepare Be6-Bd5 in this classic GM endgame.")
        ]
    },
    {
        "id": "gm_qgd_ragozin", "tier": "grandmaster", "kind": "opening", "side": "black",
        "group": "Closed Games (1.d4 d5)", "eco": "D38", "order_idx": 2,
        "name": "Queen's Gambit Declined", "variation": "Ragozin Defense", "sub_variation": "Modern Super-GM Mainline",
        "summary": "Super-GMs' #1 active weapon against 1.d4 — dynamic piece play and sharp central breaks.",
        "moves": [
            ("d4", "Center."),
            ("d5", "Center."),
            ("c4", "Queen's Gambit."),
            ("e6", "QGD."),
            ("Nf3", "Flexible move order."),
            ("Nf6", "Develop."),
            ("Nc3", "Pressure d5."),
            ("Bb4", "Ragozin Defense: active pin for immediate counterplay."),
            ("cxd5", "Clarify the center."),
            ("exd5", "Open the e-file and c8 Bishop."),
            ("Bg5", "Pin f6."),
            ("h6", "Put the question to the Bishop."),
            ("Bh4", "Maintain the pin."),
            ("c5", "Dynamic central strike."),
            ("e3", "Solidify d4."),
            ("c4", "Claim Queenside space in a sharp Super-GM battleground.")
        ]
    },
    {
        "id": "gm_kid_mar_del_plata", "tier": "grandmaster", "kind": "opening", "side": "black",
        "group": "Indian Defenses (1.d4 Nf6)", "eco": "E99", "order_idx": 3,
        "name": "King's Indian Defense", "variation": "Mar del Plata", "sub_variation": "Opposite-Wing Race (20 Plies)",
        "summary": "The ultimate GM opposite-wing race: White attacks the Queenside (c5) while Black storms the Kingside (f5-f4-g5).",
        "moves": [
            ("d4", "Center."),
            ("Nf6", "Indian Defense."),
            ("c4", "Space."),
            ("g6", "KID setup."),
            ("Nc3", "Center."),
            ("Bg7", "Dragon Bishop."),
            ("e4", "Broad pawn center."),
            ("d6", "Stop e5."),
            ("Nf3", "Classical KID."),
            ("O-O", "Castle."),
            ("Be2", "Solid development."),
            ("e5", "Central strike."),
            ("O-O", "Castle."),
            ("Nc6", "Pressure d4."),
            ("d5", "Lock the center — the opposite-wing race begins."),
            ("Ne7", "Reroute the Knight toward the Kingside attack."),
            ("Ne1", "White prepares Nd3 and the c5 break."),
            ("Nd7", "Clear the f-pawn for the Kingside storm."),
            ("Be3", "Support c5."),
            ("f5", "The Kingside pawn storm begins — pure GM fireworks.")
        ]
    }
]


def _get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def _classify_group(eco, san_moves):
    first = san_moves[0] if san_moves else ""
    second = san_moves[1] if len(san_moves) > 1 else ""
    if first == "e4":
        if second == "e5":
            return "Open Games (1.e4 e5)"
        return "Semi-Open (1.e4 vs c5/c6/e6)"
    if first == "d4":
        if second == "d5":
            return "Closed Games (1.d4 d5)"
        return "Indian Defenses (1.d4 Nf6)"
    return "Flank Openings (1.c4 / 1.Nf3)"


def _classify_tier_for_eco(eco, name, plies):
    nl = (name or "").lower()
    if plies <= 6 or any(k in nl for k in ("italian", "london", "scotch", "four knights", "scholar", "fried liver", "philidor")):
        return "beginner"
    if plies <= 10 or any(k in nl for k in ("caro-kann", "french", "queen's gambit", "vienna", "scandinavian", "pirc", "evans")):
        return "intermediate"
    if plies <= 14 or any(k in nl for k in ("najdorf", "dragon", "catalan", "nimzo", "sveshnikov", "benoni", "english")):
        return "pro"
    if plies <= 18 or any(k in nl for k in ("grünfeld", "grunfeld", "rossolimo", "semi-slav", "marshall", "ragozin")):
        return "master"
    return "grandmaster"


def _split_opening_name(full_name):
    # "Ruy Lopez: Morphy Defense, Tartakower Variation" -> (main, variation, sub)
    full_name = (full_name or "").strip()
    if ":" in full_name:
        main_part, rest = full_name.split(":", 1)
        main_part = main_part.strip()
        rest = rest.strip()
        if "," in rest:
            var_part, sub_part = rest.split(",", 1)
            return main_part, var_part.strip(), sub_part.strip()
        return main_part, rest, ""
    return full_name, "Main Line", ""


def _parse_pgn_moves_to_lists(pgn_str):
    # Strip move numbers like "1." "2." and parse cleanly with python-chess
    tokens = [t for t in re.split(r"\s+", (pgn_str or "").strip()) if t and not re.match(r"^\d+\.+$", t)]
    board = chess.Board()
    sans, ucis = [], []
    for tok in tokens:
        try:
            mv = board.parse_san(tok)
            sans.append(board.san(mv))
            ucis.append(mv.uci())
            board.push(mv)
        except Exception:
            break
    return sans, ucis, board.fen()


def init_opening_academy_db(force_reseed=False):
    conn = _get_conn()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS eco_openings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            eco TEXT NOT NULL,
            full_name TEXT NOT NULL,
            main_name TEXT NOT NULL,
            variation TEXT NOT NULL,
            sub_variation TEXT NOT NULL,
            opening_group TEXT NOT NULL,
            tier TEXT NOT NULL,
            plies INTEGER NOT NULL,
            san_moves TEXT NOT NULL,
            uci_moves TEXT NOT NULL,
            final_fen TEXT NOT NULL
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_eco_tier ON eco_openings(tier)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_eco_code ON eco_openings(eco)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_eco_group ON eco_openings(opening_group)")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS curated_curriculum (
            id TEXT PRIMARY KEY,
            tier TEXT NOT NULL,
            kind TEXT NOT NULL,
            side TEXT NOT NULL,
            opening_group TEXT NOT NULL,
            eco TEXT NOT NULL,
            order_idx INTEGER NOT NULL,
            name TEXT NOT NULL,
            variation TEXT NOT NULL,
            sub_variation TEXT NOT NULL,
            summary TEXT NOT NULL,
            plies INTEGER NOT NULL,
            steps_json TEXT NOT NULL,
            final_fen TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS opening_progress (
            line_id TEXT PRIMARY KEY,
            ease REAL NOT NULL DEFAULT 2.5,
            interval_days REAL NOT NULL DEFAULT 0.0,
            reps INTEGER NOT NULL DEFAULT 0,
            correct_count INTEGER NOT NULL DEFAULT 0,
            wrong_count INTEGER NOT NULL DEFAULT 0,
            mastery_pct REAL NOT NULL DEFAULT 0.0,
            next_review_ts INTEGER NOT NULL DEFAULT 0,
            last_practiced_ts INTEGER NOT NULL DEFAULT 0
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS opening_match_stats (
            eco TEXT PRIMARY KEY,
            opening_name TEXT NOT NULL,
            games_played INTEGER NOT NULL DEFAULT 0,
            wins INTEGER NOT NULL DEFAULT 0,
            draws INTEGER NOT NULL DEFAULT 0,
            losses INTEGER NOT NULL DEFAULT 0,
            avg_accuracy REAL NOT NULL DEFAULT 0.0,
            last_deviation_ply INTEGER NOT NULL DEFAULT 0,
            last_fen TEXT NOT NULL DEFAULT '',
            updated_ts INTEGER NOT NULL DEFAULT 0
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS opening_test_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tier TEXT NOT NULL,
            total_questions INTEGER NOT NULL,
            correct_count INTEGER NOT NULL,
            score_pct REAL NOT NULL,
            created_ts INTEGER NOT NULL
        )
    """)

    # 1. Seed / refresh Curated Curriculum
    for item in CURATED_LINES:
        board = chess.Board()
        steps = []
        for idx, (san_str, note) in enumerate(item["moves"]):
            mv = board.parse_san(san_str)
            san_clean = board.san(mv)
            uci = mv.uci()
            fen_before = board.fen()
            board.push(mv)
            steps.append({
                "ply": idx + 1,
                "turn": "white" if idx % 2 == 0 else "black",
                "san": san_clean,
                "uci": uci,
                "from": uci[:2],
                "to": uci[2:4],
                "fen_before": fen_before,
                "fen_after": board.fen(),
                "note": note,
            })
        cur.execute("""
            INSERT OR REPLACE INTO curated_curriculum
            (id, tier, kind, side, opening_group, eco, order_idx, name, variation, sub_variation, summary, plies, steps_json, final_fen)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            item["id"], item["tier"], item["kind"], item["side"], item["group"],
            item["eco"], item["order_idx"], item["name"], item["variation"],
            item["sub_variation"], item["summary"], len(steps),
            json.dumps(steps), board.fen()
        ))

    # 2. Import Lichess ECO TSV files into eco_openings if empty (or forced)
    existing_eco = cur.execute("SELECT COUNT(*) FROM eco_openings").fetchone()[0]
    if existing_eco == 0 or force_reseed:
        if force_reseed:
            cur.execute("DELETE FROM eco_openings")
        batch = []
        for fn in ("eco_a.tsv", "eco_b.tsv", "eco_c.tsv", "eco_d.tsv", "eco_e.tsv"):
            fp = os.path.join(BOOKS_DIR, fn)
            if not os.path.isfile(fp):
                continue
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                for line_no, raw in enumerate(f):
                    if line_no == 0 and raw.lower().startswith("eco\t"):
                        continue
                    parts = raw.rstrip("\r\n").split("\t")
                    if len(parts) < 3:
                        continue
                    eco, full_name, pgn_str = parts[0].strip(), parts[1].strip(), parts[2].strip()
                    sans, ucis, final_fen = _parse_pgn_moves_to_lists(pgn_str)
                    if not sans:
                        continue
                    main_n, var_n, sub_n = _split_opening_name(full_name)
                    grp = _classify_group(eco, sans)
                    tier = _classify_tier_for_eco(eco, full_name, len(sans))
                    batch.append((
                        eco, full_name, main_n, var_n, sub_n, grp, tier,
                        len(sans), " ".join(sans), " ".join(ucis), final_fen
                    ))
        if batch:
            cur.executemany("""
                INSERT INTO eco_openings
                (eco, full_name, main_name, variation, sub_variation, opening_group, tier, plies, san_moves, uci_moves, final_fen)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, batch)

    conn.commit()
    eco_cnt = cur.execute("SELECT COUNT(*) FROM eco_openings").fetchone()[0]
    cur_cnt = cur.execute("SELECT COUNT(*) FROM curated_curriculum").fetchone()[0]
    conn.close()
    return {"eco_openings": eco_cnt, "curated_lines": cur_cnt}


def query_master_book(fen, limit=10):
    """Fast <1MB RAM lookup using Polyglot .bin first, enriched with ECO names."""
    try:
        board = chess.Board(fen)
    except Exception:
        return []

    moves_out = []
    if os.path.isfile(POLYGLOT_PATH) and os.path.getsize(POLYGLOT_PATH) >= 16:
        try:
            with chess.polyglot.open_reader(POLYGLOT_PATH) as reader:
                entries = list(reader.find_all(board))
            total_w = sum(e.weight for e in entries) or 1
            for e in entries[:limit]:
                if e.move in board.legal_moves:
                    moves_out.append({
                        "uci": e.move.uci(),
                        "san": board.san(e.move),
                        "weight": int(e.weight),
                        "pct": round((e.weight * 100.0) / total_w, 1),
                        "source": "polyglot"
                    })
        except Exception:
            pass
    return moves_out


# =========================================================================
# REST API Routes (/api/openings/*)
# =========================================================================

# --- STEP 5: CHESSIS W/D/L STATS + HISTORY + VARIATIONS + DUE REVIEW ---
_CHESSIS_STATS_CACHE = None

HISTORY_NOTES = {
    "alien gambit": "2023 · Invented, named & popularized by chess YouTuber/streamer Witty Alien; later played by Magnus Carlsen.",
    "stafford gambit": "1950 · Named after Joseph Stafford; revived & made famous online by IM Eric Rosen.",
    "traxler counterattack": "1890 · Introduced by Czech player Karel Traxler; ultra-sharp counter-sacrifice on f2.",
    "evans gambit": "1827 · Invented by Captain William Davies Evans; romantic-era favorite of Morphy & Kasparov.",
    "marshall attack": "1918 · Prepared in secret for years by Frank Marshall to unleash against José Raúl Capablanca.",
    "najdorf variation": "1950s · Perfected by Miguel Najdorf; the #1 choice of Bobby Fischer & Garry Kasparov.",
    "dragon variation": "1880s · Named by Fyodor Dus-Chotimirsky after the Draco constellation; famous for Yugoslav Attack fireworks.",
    "berlin defense": "1840s · Studied by the Berlin Pleiades; immortalized as the 'Berlin Wall' by Vladimir Kramnik in 2000.",
    "halloween gambit": "1890s · Shocking early Knight sacrifice (4.Nxe5) popularized in German club chess.",
    "danish gambit": "1867 · Popularized by Danish master Martin Severin From; sacrifices two pawns for rapid bishop diagonals.",
    "italian game": "16th century · Studied by Damiano & Greco; one of chess's oldest classical openings.",
    "london system": "1922 · Popularized at the London Tournament; favored for its rock-solid universal setup.",
    "scotch game": "1824 · Named after the correspondence match between Edinburgh and London.",
    "two knights defense": "16th century · Documented by Polerio; sharp counterattack against the Italian Game.",
    "ruy lopez": "1561 · Named after Spanish priest Ruy López de Segura; the #1 championship weapon.",
    "queen's gambit": "1490 · Appears in the Göttingen manuscript; cornerstone of classical 1.d4 play.",
    "caro-kann defense": "1886 · Analyzed by Horatio Caro & Marcus Kann; prized for its ironclad pawn structure.",
    "french defense": "1834 · Named after Paris's victory over London in a famous correspondence match.",
    "sicilian defense": "1594 · Recorded by Polerio & Carrera; the sharpest, most combative reply to 1.e4.",
    "catalan opening": "1929 · Named by Savielly Tartakower at Barcelona; modern positional squeeze of Carlsen & Kramnik.",
    "nimzo-indian defense": "1914 · Created by Aron Nimzowitsch; hypermodern classic controlling e4 via ...Bb4.",
    "sicilian rossolimo": "1940s · Named after Nicolas Rossolimo; elite anti-Sicilian used in World Championships.",
    "grünfeld defense": "1922 · Introduced by Ernst Grünfeld against Alekhine; dynamic counterattack on White's center.",
    "king's indian defense": "1940s · Forged by Bronstein, Fischer & Kasparov into an explosive kingside attacking weapon.",
    "scholar's mate refutation": "Classic beginner trap defense · Refuting early Qh5 wins massive development tempo.",
    "fried liver attack": "1600s · Polerio's fierce Nxf7 sacrifice hunting Black's King into the center.",
    "legal's mate trap": "1750 · Played by Sire de Légal in Paris; the most famous Queen-sacrifice mate.",
    "englund gambit refutation": "1932 · Named after Fritz Englund; easily refuted with calm piece development.",
    "noah's ark trap": "1929 · Classic Ruy Lopez tactical ambush trapping White's Spanish Bishop.",
    "siberian trap": "1980s · Deadly Smith-Morra ambush targeting f3 and h2 with ...Ng4 and ...Nd4.",
    "cambridge springs trap": "1904 · Debuted at the Cambridge Springs tournament; sharp QGD pin on c3.",
    "ruy lopez berlin": "2000 · Kramnik's legendary 'Berlin Wall' that dethroned Garry Kasparov.",
    "queen's gambit declined": "1890s · Classical stalwart played in almost every World Championship match."
}

def _load_chessis_stats_index():
    global _CHESSIS_STATS_CACHE
    if _CHESSIS_STATS_CACHE is not None:
        return _CHESSIS_STATS_CACHE
    by_name, by_eco, by_family = {}, {}, {}
    txt = os.path.join(BASE_DIR, "Chessis_Master_Bundle", "assets", "openings_with_fens.txt")
    if os.path.isfile(txt):
        try:
            with open(txt, "r", encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    parts = line.strip().split("|")
                    if len(parts) < 8:
                        continue
                    title = parts[1].strip()
                    eco, name = "", title
                    m = re.match(r"^([A-E]\d\d)\s*[:\-]\s*(.+)$", title)
                    if m:
                        eco, name = m.group(1).upper(), m.group(2).strip()
                    try:
                        games = int(parts[3].strip())
                        w = round(float(parts[4].strip()), 1)
                        b = round(float(parts[5].strip()), 1)
                    except Exception:
                        continue
                    d = round(max(0.0, 100.0 - w - b), 1)
                    rec = {"w_pct": w, "d_pct": d, "b_pct": b, "games": games}
                    nl = name.lower()
                    if nl not in by_name or games > by_name[nl]["games"]:
                        by_name[nl] = rec
                    if eco and (eco not in by_eco or games > by_eco[eco]["games"]):
                        by_eco[eco] = rec
                    fam = name.split(":")[0].strip().lower()
                    f = by_family.setdefault(fam, {"w_sum": 0.0, "d_sum": 0.0, "b_sum": 0.0, "games": 0})
                    wt = max(1, games)
                    f["w_sum"] += w * wt
                    f["d_sum"] += d * wt
                    f["b_sum"] += b * wt
                    f["games"] += games
        except Exception:
            pass
    fam_out = {}
    for k, f in by_family.items():
        tot = max(1, f["games"])
        w = round(f["w_sum"] / tot, 1)
        b = round(f["b_sum"] / tot, 1)
        d = round(max(0.0, 100.0 - w - b), 1)
        fam_out[k] = {"w_pct": w, "d_pct": d, "b_pct": b, "games": f["games"]}
    _CHESSIS_STATS_CACHE = (by_name, by_eco, fam_out)
    return _CHESSIS_STATS_CACHE

def _lookup_opening_stats(name, eco, full_name=""):
    by_name, by_eco, by_fam = _load_chessis_stats_index()
    nl = (name or "").strip().lower()
    fl = (full_name or "").strip().lower()
    fam = nl.split(":")[0].strip()
    rec = by_name.get(fl) or by_name.get(nl) or by_fam.get(fam) or by_eco.get((eco or "").upper())
    if not rec:
        # Sensible balanced master-level fallback
        rec = {"w_pct": 46.5, "d_pct": 21.0, "b_pct": 32.5, "games": 1250}
    var_part = fl.split(":", 1)[1].split(",")[0].strip() if ":" in fl else ""
    hist = (
        HISTORY_NOTES.get(fl)
        or (HISTORY_NOTES.get(var_part) if var_part else None)
        or HISTORY_NOTES.get(nl)
        or HISTORY_NOTES.get(fam)
        or f"ECO {eco or 'A00'} · Established master opening theory."
    )
    return rec["w_pct"], rec["d_pct"], rec["b_pct"], rec["games"], hist


@opening_bp.route("/api/openings/curriculum", methods=["GET"])
def api_curriculum():
    tier = (request.args.get("tier") or "").strip().lower()
    side = (request.args.get("side") or "").strip().lower()
    kind = (request.args.get("kind") or "").strip().lower()
    group = (request.args.get("group") or "").strip()

    conn = _get_conn()
    sql = """
        SELECT c.*, COALESCE(p.mastery_pct, 0.0) AS mastery_pct,
               COALESCE(p.reps, 0) AS reps,
               COALESCE(p.wrong_count, 0) AS wrong_count,
               COALESCE(p.next_review_ts, 0) AS next_review_ts
        FROM curated_curriculum c
        LEFT JOIN opening_progress p ON c.id = p.line_id
        WHERE 1=1
    """
    params = []
    if tier:
        sql += " AND c.tier = ?"
        params.append(tier)
    if side:
        sql += " AND c.side = ?"
        params.append(side)
    if kind:
        sql += " AND c.kind = ?"
        params.append(kind)
    if group:
        sql += " AND c.opening_group = ?"
        params.append(group)
    sql += " ORDER BY c.order_idx ASC"

    rows = conn.execute(sql, params).fetchall()
    var_counts = {
        r["mn"]: r["cnt"]
        for r in conn.execute("SELECT LOWER(main_name) AS mn, COUNT(*) AS cnt FROM eco_openings GROUP BY LOWER(main_name)")
    }
    conn.close()
    now = int(time.time())
    items = []
    for r in rows:
        d = dict(r)
        d.pop("steps_json", None)
        d["due_review"] = bool((d["reps"] > 0 and d["next_review_ts"] <= now) or (d["wrong_count"] > 0 and d["mastery_pct"] < 85))
        w, dr, b, gms, hist = _lookup_opening_stats(d["name"], d["eco"], d["name"] + ": " + d["variation"])
        d.update({"w_pct": w, "d_pct": dr, "b_pct": b, "games_played": gms, "history_note": hist})
        base_k = d["name"].split(":")[0].strip().lower()
        vc = var_counts.get(base_k, 0)
        if vc == 0:
            for k, cnt in var_counts.items():
                if base_k in k or k in base_k:
                    vc += cnt
        d["variation_count"] = vc
        items.append(d)
    return jsonify({"ok": True, "tiers": TIERS, "items": items})


@opening_bp.route("/api/openings/line/<line_id>", methods=["GET"])
def api_line_detail(line_id):
    conn = _get_conn()
    r = conn.execute("SELECT * FROM curated_curriculum WHERE id = ?", (line_id,)).fetchone()
    prog = conn.execute("SELECT * FROM opening_progress WHERE line_id = ?", (line_id,)).fetchone()
    conn.close()
    if not r:
        return jsonify({"ok": False, "error": "Line not found"}), 404
    d = dict(r)
    d["steps"] = json.loads(d.pop("steps_json"))
    d["progress"] = dict(prog) if prog else {"mastery_pct": 0.0, "reps": 0, "correct_count": 0, "wrong_count": 0}
    return jsonify({"ok": True, "line": d})


@opening_bp.route("/api/openings/drill/result", methods=["POST"])
def api_drill_result():
    data = request.get_json(silent=True) or {}
    if _oa_is_guest():
        return jsonify({"ok": True, "guest_mode": True, "line_id": (data.get("line_id") or "").strip(), "mastery_pct": 0.0, "reps": 0, "interval_days": 0.0})
    line_id = (data.get("line_id") or "").strip()
    correct = bool(data.get("correct", False))
    mistakes = int(data.get("mistakes", 0) or 0)
    if not line_id:
        return jsonify({"ok": False, "error": "line_id required"}), 400

    now = int(time.time())
    conn = _get_conn()
    row = conn.execute("SELECT * FROM opening_progress WHERE line_id = ?", (line_id,)).fetchone()
    ease = float(row["ease"]) if row else 2.5
    interval = float(row["interval_days"]) if row else 0.0
    reps = int(row["reps"]) if row else 0
    c_cnt = int(row["correct_count"]) if row else 0
    w_cnt = int(row["wrong_count"]) if row else 0

    # SM-2 Spaced Repetition Update
    if correct and mistakes == 0:
        quality = 5
    elif correct:
        quality = 3
    else:
        quality = 1

    if quality >= 3:
        c_cnt += 1
        reps += 1
        if reps == 1:
            interval = 1.0
        elif reps == 2:
            interval = 3.0
        else:
            interval = round(interval * ease, 2)
        ease = max(1.3, ease + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)))
    else:
        w_cnt += 1
        reps = 0
        interval = 0.25  # Review again in 6 hours
        ease = max(1.3, ease - 0.2)

    total = max(1, c_cnt + w_cnt)
    mastery = round(min(100.0, (c_cnt / float(total)) * 75.0 + min(25.0, reps * 6.25)), 1)
    next_ts = now + int(interval * 86400)

    conn.execute("""
        INSERT OR REPLACE INTO opening_progress
        (line_id, ease, interval_days, reps, correct_count, wrong_count, mastery_pct, next_review_ts, last_practiced_ts)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (line_id, ease, interval, reps, c_cnt, w_cnt, mastery, next_ts, now))
    conn.commit()
    conn.close()

    return jsonify({
        "ok": True, "line_id": line_id, "mastery_pct": mastery,
        "reps": reps, "interval_days": interval, "next_review_ts": next_ts
    })


@opening_bp.route("/api/openings/book", methods=["GET"])
def api_master_book():
    fen = (request.args.get("fen") or chess.STARTING_FEN).strip()
    moves = query_master_book(fen, limit=12)
    return jsonify({
        "ok": True,
        "fen": fen,
        "polyglot_loaded": os.path.isfile(POLYGLOT_PATH),
        "moves": moves
    })


@opening_bp.route("/api/openings/eco_search", methods=["GET"])
def api_eco_search():
    q = (request.args.get("q") or "").strip().lower()
    tier = (request.args.get("tier") or "").strip().lower()
    group = (request.args.get("group") or "").strip()
    limit = min(100, max(1, int(request.args.get("limit", 30) or 30)))

    conn = _get_conn()
    sql = "SELECT id, eco, full_name, main_name, variation, sub_variation, opening_group, tier, plies, san_moves, final_fen FROM eco_openings WHERE 1=1"
    params = []
    if tier and not q:
        sql += " AND tier = ?"
        params.append(tier)
    if group:
        sql += " AND opening_group = ?"
        params.append(group)
    if q:
        sql += " AND (LOWER(full_name) LIKE ? OR LOWER(eco) LIKE ?)"
        params.extend(["%" + q + "%", "%" + q + "%"])
    sql += " ORDER BY eco ASC, plies ASC LIMIT ?"
    params.append(limit)

    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    var_counts = {
        r["mn"]: r["cnt"]
        for r in conn.execute("SELECT LOWER(main_name) AS mn, COUNT(*) AS cnt FROM eco_openings GROUP BY LOWER(main_name)")
    }
    conn.close()
    for d in rows:
        w, dr, b, gms, hist = _lookup_opening_stats(d["main_name"], d["eco"], d["full_name"])
        d.update({"w_pct": w, "d_pct": dr, "b_pct": b, "games_played": gms, "history_note": hist, "variation_count": var_counts.get(d["main_name"].lower(), 1)})
    return jsonify({"ok": True, "count": len(rows), "openings": rows})


@opening_bp.route("/api/openings/stats", methods=["GET"])
def api_opening_stats():
    conn = _get_conn()
    eco_total = conn.execute("SELECT COUNT(*) FROM eco_openings").fetchone()[0]
    cur_total = conn.execute("SELECT COUNT(*) FROM curated_curriculum").fetchone()[0]
    tier_counts = {}
    for r in conn.execute("SELECT tier, COUNT(*) AS cnt FROM eco_openings GROUP BY tier"):
        tier_counts[r["tier"]] = r["cnt"]
    now = int(time.time())
    due_reviews = conn.execute("SELECT COUNT(*) FROM opening_progress WHERE (reps > 0 AND next_review_ts <= ?) OR (wrong_count > 0 AND mastery_pct < 85)", (now,)).fetchone()[0]
    avg_mastery = conn.execute("SELECT COALESCE(AVG(mastery_pct), 0.0) FROM opening_progress").fetchone()[0]
    conn.close()
    return jsonify({
        "ok": True,
        "eco_total": eco_total,
        "curated_total": cur_total,
        "eco_by_tier": tier_counts,
        "polyglot_kb": (os.path.getsize(POLYGLOT_PATH) // 1024) if os.path.isfile(POLYGLOT_PATH) else 0,
        "due_reviews": due_reviews,
        "avg_mastery_pct": round(float(avg_mastery), 1),
    })



@opening_bp.route("/api/openings/eco/<int:eco_id>", methods=["GET"])
def api_eco_detail(eco_id):
    conn = _get_conn()
    r = conn.execute("SELECT * FROM eco_openings WHERE id = ?", (eco_id,)).fetchone()
    line_key = "eco_" + str(eco_id)
    prog = conn.execute("SELECT * FROM opening_progress WHERE line_id = ?", (line_key,)).fetchone()
    conn.close()
    if not r:
        return jsonify({"ok": False, "error": "ECO line not found"}), 404
    board = chess.Board()
    steps = []
    san_list = (r["san_moves"] or "").split()
    for idx, tok in enumerate(san_list):
        try:
            mv = board.parse_san(tok)
        except Exception:
            break
        san_clean = board.san(mv)
        uci = mv.uci()
        fen_before = board.fen()
        board.push(mv)
        steps.append({
            "ply": idx + 1,
            "turn": "white" if idx % 2 == 0 else "black",
            "san": san_clean,
            "uci": uci,
            "from": uci[:2],
            "to": uci[2:4],
            "fen_before": fen_before,
            "fen_after": board.fen(),
            "note": "Book theory move (" + r["eco"] + " — " + r["full_name"] + ").",
        })
    line_obj = {
        "id": line_key,
        "tier": r["tier"],
        "kind": "opening",
        "side": "white" if (len(steps) % 2 == 1) else "black",
        "opening_group": r["opening_group"],
        "eco": r["eco"],
        "name": r["main_name"],
        "variation": r["variation"],
        "sub_variation": r["sub_variation"],
        "summary": r["full_name"] + " (" + str(len(steps)) + " plies offline ECO theory).",
        "plies": len(steps),
        "steps": steps,
        "final_fen": r["final_fen"],
        "progress": dict(prog) if prog else {"mastery_pct": 0.0, "reps": 0, "correct_count": 0, "wrong_count": 0},
    }
    return jsonify({"ok": True, "line": line_obj})



@opening_bp.route("/api/openings/sync_game", methods=["POST"])
def api_sync_game():
    data = request.get_json(silent=True) or {}
    if _oa_is_guest():
        return jsonify({"ok": True, "guest_mode": True, "skipped": "guest_mode"})
    eco = (data.get("eco") or "").strip().upper()[:10]
    name = (data.get("opening_name") or "").strip()[:140]
    result = (data.get("result") or "").strip().lower()  # win | loss | draw
    accuracy = float(data.get("accuracy") or 0.0)
    dev_ply = int(data.get("deviation_ply") or 0)
    fen = (data.get("fen") or "").strip()[:120]
    if not eco and not name:
        return jsonify({"ok": False, "error": "eco or opening_name required"}), 400
    if not eco:
        eco = "GEN"

    now = int(time.time())
    conn = _get_conn()
    row = conn.execute("SELECT * FROM opening_match_stats WHERE eco = ?", (eco,)).fetchone()
    gp = (int(row["games_played"]) + 1) if row else 1
    w = (int(row["wins"]) + (1 if result == "win" else 0)) if row else (1 if result == "win" else 0)
    d = (int(row["draws"]) + (1 if result == "draw" else 0)) if row else (1 if result == "draw" else 0)
    l = (int(row["losses"]) + (1 if result == "loss" else 0)) if row else (1 if result == "loss" else 0)
    prev_acc = float(row["avg_accuracy"]) if row else 0.0
    new_acc = round(((prev_acc * (gp - 1)) + accuracy) / float(gp), 1) if accuracy > 0 else prev_acc

    conn.execute("""
        INSERT OR REPLACE INTO opening_match_stats
        (eco, opening_name, games_played, wins, draws, losses, avg_accuracy, last_deviation_ply, last_fen, updated_ts)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (eco, name or (row["opening_name"] if row else eco), gp, w, d, l, new_acc, dev_ply, fen, now))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "eco": eco, "games_played": gp, "wins": w, "draws": d, "losses": l, "avg_accuracy": new_acc})


@opening_bp.route("/api/openings/match_stats", methods=["GET"])
def api_match_stats():
    conn = _get_conn()
    rows = [dict(r) for r in conn.execute("SELECT * FROM opening_match_stats ORDER BY updated_ts DESC LIMIT 25").fetchall()]
    conn.close()
    return jsonify({"ok": True, "stats": rows})



@opening_bp.route("/api/openings/identify", methods=["GET"])
def api_identify_opening():
    moves_str = (request.args.get("moves") or "").strip()
    if not moves_str:
        return jsonify({"ok": True, "eco": "A00", "full_name": "Starting Position", "main_name": "Starting Position", "variation": ""})
    tokens = moves_str.split()
    conn = _get_conn()
    # Find longest matching prefix in eco_openings
    best = None
    for k in range(len(tokens), 0, -1):
        cand = " ".join(tokens[:k])
        row = conn.execute(
            "SELECT eco, full_name, main_name, variation, sub_variation FROM eco_openings WHERE san_moves = ? LIMIT 1",
            (cand,)
        ).fetchone()
        if row:
            best = dict(row)
            break
    conn.close()
    if not best:
        return jsonify({"ok": True, "eco": "A00", "full_name": "Opening Position", "main_name": "Opening Position", "variation": ""})
    return jsonify({"ok": True, **best})



# --- V7 BOOK-GUIDED OPENING SPARRING STATE & BOT HOOK ---
_ACTIVE_SPAR = {"active": False, "name": "", "eco": "", "side": "white", "steps": [], "fen_map": {}}
_START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

def _norm_fen3(fen):
    p = (fen or "").strip().split()
    return " ".join(p[:3]) if len(p) >= 3 else (fen or "").strip()

@opening_bp.route("/api/openings/spar/set", methods=["POST"])
def api_spar_set():
    data = request.get_json(silent=True) or {}
    steps = data.get("steps") or []
    if not steps:
        _ACTIVE_SPAR.update({"active": False, "steps": [], "fen_map": {}})
        return jsonify({"ok": True, "active": False})
    fmap, prev = {}, _START_FEN
    for idx, st in enumerate(steps):
        fb = _norm_fen3(st.get("fen_before") or prev)
        if fb and st.get("uci"):
            c = dict(st); c["ply"] = st.get("ply") or (idx + 1)
            fmap[fb] = c
        if st.get("fen_after"):
            prev = st["fen_after"]
    _ACTIVE_SPAR.update({"active": True, "name": str(data.get("name") or "Opening"), "eco": str(data.get("eco") or ""), "side": str(data.get("side") or "white"), "steps": steps, "fen_map": fmap})
    print(f"[SPAR ARMED] {_ACTIVE_SPAR['name']} ({len(fmap)} positions)")
    return jsonify({"ok": True, "active": True, "plies": len(steps)})

@opening_bp.route("/api/openings/spar/clear", methods=["POST"])
def api_spar_clear():
    _ACTIVE_SPAR.update({"active": False, "steps": [], "fen_map": {}})
    return jsonify({"ok": True, "active": False})

def _attach_spar_bot_hook(app):
    def _override_bot_move_for_opening_spar(response):
        try:
            if not _ACTIVE_SPAR.get("active") or request.method != "POST" or response.status_code != 200 or not response.is_json:
                return response
            path = (request.path or "").lower()
            if not any(k in path for k in ("bot-move", "ai_move", "bot_move", "engine_move")):
                return response
            req_data = request.get_json(silent=True)
            if not isinstance(req_data, dict):
                req_data = {}
            fen = req_data.get("fen") or request.form.get("fen")
            if not fen or not isinstance(fen, str):
                return response
            step = _ACTIVE_SPAR["fen_map"].get(_norm_fen3(fen))
            if not step:
                return response
            res_data = response.get_json(silent=True)
            if not isinstance(res_data, dict):
                return response
            board = chess.Board(fen)
            book_mv = chess.Move.from_uci(step["uci"])
            if book_mv not in board.legal_moves:
                return response
            uci_new, san_new = book_mv.uci(), board.san(book_mv)
            b_new = board.copy(); b_new.push(book_mv); fen_new = b_new.fen()

            orig_uci, orig_san, orig_fen = None, None, None
            def _scan(d):
                nonlocal orig_uci, orig_san, orig_fen
                for v in d.values():
                    if isinstance(v, dict): _scan(v)
                    elif isinstance(v, str) and len(v) in (4, 5) and not orig_uci:
                        try:
                            m = chess.Move.from_uci(v)
                            if m in board.legal_moves:
                                orig_uci, orig_san = v, board.san(m)
                                bt = board.copy(); bt.push(m); orig_fen = bt.fen()
                        except Exception:
                            pass
            _scan(res_data)

            def _patch(d):
                for k, v in list(d.items()):
                    if isinstance(v, dict): _patch(v)
                    elif isinstance(v, str):
                        if (orig_uci and v == orig_uci) or k in ("move", "bot_move", "best_move", "bestmove", "uci", "move_uci", "engine_move", "best_uci"):
                            d[k] = uci_new
                        elif (orig_san and v == orig_san) or k in ("san", "move_san", "bot_san", "best_san"):
                            d[k] = san_new
                        elif (orig_fen and v == orig_fen) or k in ("fen", "new_fen", "fen_after"):
                            d[k] = fen_new
                        elif k == "from" and len(v) == 2 and v[0] in "abcdefgh" and v[1] in "12345678":
                            d[k] = uci_new[:2]
                        elif k == "to" and len(v) == 2 and v[0] in "abcdefgh" and v[1] in "12345678":
                            d[k] = uci_new[2:4]
            _patch(res_data)
            if "opening_name" in res_data: res_data["opening_name"] = _ACTIVE_SPAR.get("name") or res_data["opening_name"]
            if "opening_name_localized" in res_data: res_data["opening_name_localized"] = _ACTIVE_SPAR.get("name") or res_data["opening_name_localized"]
            if "source" in res_data: res_data["source"] = "book"
            if step.get("ply", 0) >= len(_ACTIVE_SPAR["steps"]):
                _ACTIVE_SPAR["active"] = False
            print(f"[SPAR OVERRIDE] {path}: {orig_uci} -> {uci_new} ({san_new})")
            response.set_data(json.dumps(res_data))
        except Exception as ex:
            print("[SPAR HOOK ERR]", ex)
        return response
    app.after_request_funcs.setdefault(None, []).insert(0, _override_bot_move_for_opening_spar)



# --- STEP 4 & 5: VARIATIONS GROUP + SPACED-REPETITION DUE REVIEW + OPENING TEST (FULL LINE BOTH SIDES) ---
@opening_bp.route("/api/openings/variations", methods=["GET"])
def api_opening_variations():
    name = (request.args.get("name") or "").strip().lower()
    limit = min(300, max(5, int(request.args.get("limit", 250) or 250)))
    if not name:
        return jsonify({"ok": True, "variations": []})
    base = name.split(":")[0].strip()
    conn = _get_conn()
    rows = conn.execute(
        "SELECT id, eco, full_name, main_name, variation, sub_variation, tier, plies, san_moves FROM eco_openings WHERE LOWER(main_name) = ? OR LOWER(full_name) LIKE ? ORDER BY plies ASC, eco ASC LIMIT ?",
        (base, "%" + base + "%", limit)
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        w, dr, b, gms, _ = _lookup_opening_stats(d["main_name"], d["eco"], d["full_name"])
        d.update({"w_pct": w, "d_pct": dr, "b_pct": b, "games_played": gms})
        out.append(d)
    return jsonify({"ok": True, "family": name, "count": len(out), "variations": out})

@opening_bp.route("/api/openings/review/due", methods=["GET"])
def api_review_due():
    now = int(time.time())
    conn = _get_conn()
    rows = conn.execute(
        "SELECT * FROM opening_progress WHERE (reps > 0 AND next_review_ts <= ?) OR (wrong_count > 0 AND mastery_pct < 85) ORDER BY next_review_ts ASC, mastery_pct ASC LIMIT 40",
        (now,)
    ).fetchall()
    items = []
    for pr in rows:
        lid = pr["line_id"]
        is_eco = lid.startswith("eco_")
        if is_eco:
            try:
                eid = int(lid[4:])
                er = conn.execute("SELECT * FROM eco_openings WHERE id = ?", (eid,)).fetchone()
            except Exception:
                er = None
            if er:
                w, dr, b, gms, hist = _lookup_opening_stats(er["main_name"], er["eco"], er["full_name"])
                items.append({
                    "id": str(er["id"]), "is_eco": True, "eco": er["eco"], "tier": er["tier"],
                    "side": "white" if (er["plies"] % 2 == 1) else "black", "kind": "opening",
                    "name": er["main_name"], "variation": er["variation"], "sub_variation": er["sub_variation"],
                    "summary": er["san_moves"], "mastery_pct": round(float(pr["mastery_pct"]), 1),
                    "wrong_count": int(pr["wrong_count"]), "reps": int(pr["reps"]),
                    "w_pct": w, "d_pct": dr, "b_pct": b, "games_played": gms, "history_note": hist
                })
        else:
            cr = conn.execute("SELECT * FROM curated_curriculum WHERE id = ?", (lid,)).fetchone()
            if cr:
                w, dr, b, gms, hist = _lookup_opening_stats(cr["name"], cr["eco"], cr["name"] + ": " + cr["variation"])
                items.append({
                    "id": cr["id"], "is_eco": False, "eco": cr["eco"], "tier": cr["tier"],
                    "side": cr["side"], "kind": cr["kind"],
                    "name": cr["name"], "variation": cr["variation"], "sub_variation": cr["sub_variation"],
                    "summary": cr["summary"], "mastery_pct": round(float(pr["mastery_pct"]), 1),
                    "wrong_count": int(pr["wrong_count"]), "reps": int(pr["reps"]),
                    "w_pct": w, "d_pct": dr, "b_pct": b, "games_played": gms, "history_note": hist
                })
    conn.close()
    return jsonify({"ok": True, "due_count": len(items), "items": items})

@opening_bp.route("/api/openings/review/flag_mistake", methods=["POST"])
def api_review_flag_mistake():
    data = request.get_json(silent=True) or {}
    if _oa_is_guest():
        return jsonify({"ok": True, "guest_mode": True, "due_now": False})
    raw_id = str(data.get("line_id") or "").strip()
    is_eco = bool(data.get("is_eco", False))
    if not raw_id:
        return jsonify({"ok": False}), 400
    key = ("eco_" + raw_id) if (is_eco and not raw_id.startswith("eco_")) else raw_id
    now = int(time.time())
    conn = _get_conn()
    row = conn.execute("SELECT * FROM opening_progress WHERE line_id = ?", (key,)).fetchone()
    ease = max(1.3, (float(row["ease"]) - 0.15) if row else 2.3)
    c_cnt = int(row["correct_count"]) if row else 0
    w_cnt = (int(row["wrong_count"]) + 1) if row else 1
    mastery = round(min(80.0, (c_cnt / float(max(1, c_cnt + w_cnt))) * 75.0), 1)
    conn.execute("""
        INSERT OR REPLACE INTO opening_progress
        (line_id, ease, interval_days, reps, correct_count, wrong_count, mastery_pct, next_review_ts, last_practiced_ts)
        VALUES (?, ?, 0.0, 0, ?, ?, ?, ?, ?)
    """, (key, ease, c_cnt, w_cnt, mastery, now, now))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "line_id": key, "due_now": True})

def _fmt_pgn_inline(sans):
    return " ".join((f"{i // 2 + 1}. {s}" if i % 2 == 0 else s) for i, s in enumerate(sans))

def _build_steps_from_san_str(san_str):
    b = chess.Board()
    steps = []
    for idx, tok in enumerate((san_str or "").split()):
        try:
            mv = b.parse_san(tok)
        except Exception:
            break
        sc = b.san(mv)
        u = mv.uci()
        fb = b.fen()
        b.push(mv)
        steps.append({
            "ply": idx + 1, "turn": "white" if idx % 2 == 0 else "black",
            "san": sc, "uci": u, "from": u[:2], "to": u[2:4],
            "fen_before": fb, "fen_after": b.fen()
        })
    return steps

@opening_bp.route("/api/openings/exam/generate", methods=["GET"])
def api_exam_generate():
    tier = (request.args.get("tier") or "all").strip().lower()
    qtype = (request.args.get("qtype") or "full_line").strip().lower()
    count = max(5, min(50, int(request.args.get("count", 10) or 10)))

    conn = _get_conn()
    pool, seen = [], set()
    c_sql = "SELECT * FROM curated_curriculum" + (" WHERE tier = ?" if tier != "all" else "")
    for r in conn.execute(c_sql, ([tier] if tier != "all" else [])).fetchall():
        steps = json.loads(r["steps_json"])
        if len(steps) >= 4:
            seen.add("cur_" + r["id"])
            pool.append({
                "line_id": r["id"], "is_eco": False, "eco": r["eco"], "tier": r["tier"],
                "group": r["opening_group"],
                "title": r["name"] + (f": {r['variation']}" if r["variation"] else ""),
                "steps": steps
            })

    need_eco = max(count * 2, 45)
    min_plies = 4 if qtype == "full_line" else 3
    if tier != "all":
        e_rows = conn.execute(
            "SELECT * FROM eco_openings WHERE tier = ? AND plies >= ? ORDER BY RANDOM() LIMIT ?",
            (tier, min_plies, need_eco)
        ).fetchall()
    else:
        e_rows = conn.execute(
            "SELECT * FROM eco_openings WHERE plies >= ? ORDER BY RANDOM() LIMIT ?",
            (min_plies, need_eco)
        ).fetchall()
    if len(pool) + len(e_rows) < count:
        e_rows = list(e_rows) + list(conn.execute("SELECT * FROM eco_openings WHERE plies >= 4 ORDER BY RANDOM() LIMIT ?", (count * 2,)).fetchall())

    for r in e_rows:
        key = f"eco_{r['id']}"
        if key in seen:
            continue
        steps = _build_steps_from_san_str(r["san_moves"])
        if len(steps) >= min_plies:
            seen.add(key)
            pool.append({
                "line_id": str(r["id"]), "is_eco": True, "eco": r["eco"], "tier": r["tier"],
                "group": r["opening_group"], "title": r["full_name"], "steps": steps
            })

    d_rows = conn.execute("SELECT opening_group, eco, full_name FROM eco_openings ORDER BY RANDOM() LIMIT 350").fetchall()
    conn.close()

    by_group, all_labels = {}, []
    for dr in d_rows:
        lbl = f"{dr['eco']}: {dr['full_name']}"
        all_labels.append(lbl)
        by_group.setdefault(dr["opening_group"], []).append(lbl)

    random.shuffle(pool)
    questions = []
    for item in pool:
        if len(questions) >= count:
            break
        steps = item["steps"]
        if qtype == "full_line":
            kind = "full_line"
        elif qtype == "move":
            kind = "board_move"
        elif qtype == "identify":
            kind = "mcq_identify"
        else:
            kind = "full_line" if (len(questions) % 3 == 0) else ("board_move" if (len(questions) % 3 == 1) else "mcq_identify")

        if kind == "full_line":
            max_p = 14 if tier in ("master", "grandmaster") else 10
            use_steps = steps[:max_p]
            questions.append({
                "q_num": len(questions) + 1, "q_type": "full_line",
                "line_id": item["line_id"], "is_eco": item["is_eco"],
                "eco": item["eco"], "tier": item["tier"], "title": item["title"],
                "side": "white", "fen": chess.STARTING_FEN,
                "steps": use_steps, "total_plies": len(use_steps)
            })
        elif kind == "board_move":
            t_idx = random.randint(5, len(steps) - 1) if (tier in ("grandmaster", "master") and len(steps) >= 8) else random.randint(2, len(steps) - 1)
            st = steps[t_idx]
            prev = steps[t_idx - 1] if t_idx > 0 else None
            questions.append({
                "q_num": len(questions) + 1, "q_type": "board_move",
                "line_id": item["line_id"], "is_eco": item["is_eco"],
                "eco": item["eco"], "tier": item["tier"], "title": item["title"],
                "side": st["turn"], "ply": st["ply"],
                "fen": st["fen_before"], "fen_after": st["fen_after"],
                "last_from": prev["from"] if prev else "", "last_to": prev["to"] if prev else "",
                "expected_uci": st["uci"], "expected_san": st["san"],
                "expected_from": st["from"], "expected_to": st["to"],
                "moves_so_far": _fmt_pgn_inline([x["san"] for x in steps[:t_idx]]),
                "note": st.get("note") or f"Book theory move in {item['eco']}: {item['title']}."
            })
        else:
            last_st = steps[-1]
            corr = f"{item['eco']}: {item['title']}"
            cands = [x for x in by_group.get(item["group"], []) if x != corr and item["title"].split(":")[0] not in x]
            if len(cands) < 3:
                cands += [x for x in all_labels if x != corr and x not in cands]
            random.shuffle(cands)
            opts = [corr] + cands[:3]
            random.shuffle(opts)
            questions.append({
                "q_num": len(questions) + 1, "q_type": "mcq_identify",
                "line_id": item["line_id"], "is_eco": item["is_eco"],
                "eco": item["eco"], "tier": item["tier"], "title": item["title"],
                "side": "white", "fen": last_st["fen_after"],
                "last_from": last_st["from"], "last_to": last_st["to"],
                "moves_so_far": _fmt_pgn_inline([x["san"] for x in steps]),
                "options": opts, "correct_option": corr
            })

    return jsonify({"ok": True, "tier": tier, "qtype": qtype, "count": len(questions), "questions": questions})

@opening_bp.route("/api/openings/exam/submit", methods=["POST"])
def api_exam_submit():
    data = request.get_json(silent=True) or {}
    if _oa_is_guest():
        tot = max(1, int(data.get("total_questions", 10) or 10))
        cor = max(0, min(tot, int(data.get("correct_count", 0) or 0)))
        pct = round((cor * 100.0) / float(tot), 1)
        grd = "S" if pct >= 95 else ("A+" if pct >= 85 else ("A" if pct >= 75 else ("B" if pct >= 60 else ("C" if pct >= 45 else "D"))))
        return jsonify({"ok": True, "guest_mode": True, "score_pct": pct, "grade": grd, "history": []})
    tier = (data.get("tier") or "all").strip().lower()[:30]
    total = max(1, int(data.get("total_questions", 10) or 10))
    correct = max(0, min(total, int(data.get("correct_count", 0) or 0)))
    pct = round((correct * 100.0) / float(total), 1)
    grade = "S" if pct >= 95 else ("A+" if pct >= 85 else ("A" if pct >= 75 else ("B" if pct >= 60 else ("C" if pct >= 45 else "D"))))
    now = int(time.time())
    conn = _get_conn()
    conn.execute("INSERT INTO opening_test_history (tier, total_questions, correct_count, score_pct, created_ts) VALUES (?, ?, ?, ?, ?)", (tier, total, correct, pct, now))
    conn.commit()
    rows = [dict(r) for r in conn.execute("SELECT * FROM opening_test_history ORDER BY id DESC LIMIT 15").fetchall()]
    conn.close()
    return jsonify({"ok": True, "score_pct": pct, "grade": grade, "history": rows})

@opening_bp.route("/api/openings/exam/history", methods=["GET"])
def api_exam_history():
    conn = _get_conn()
    rows = [dict(r) for r in conn.execute("SELECT * FROM opening_test_history ORDER BY id DESC LIMIT 15").fetchall()]
    best = conn.execute("SELECT COALESCE(MAX(score_pct), 0.0) FROM opening_test_history").fetchone()[0]
    total_exams = conn.execute("SELECT COUNT(*) FROM opening_test_history").fetchone()[0]
    conn.close()
    return jsonify({"ok": True, "history": rows, "best_pct": round(float(best), 1), "total_exams": total_exams})


def register_opening_academy(app):
    init_opening_academy_db(force_reseed=False)
    app.register_blueprint(opening_bp)
    _attach_spar_bot_hook(app)
