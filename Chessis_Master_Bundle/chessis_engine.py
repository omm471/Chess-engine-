import bisect
import ctypes
import gzip
import hashlib
import json
import math
import os
import platform
import random
import shutil
import stat
import struct
import subprocess
from typing import Dict, List, Optional, Set, Tuple

try:
    import chess
except ImportError:
    chess = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
ENGINES_DIR = os.path.join(BASE_DIR, "engines")
EXPLAINER_DIR = os.path.join(BASE_DIR, "explainer")
VISION_DIR = os.path.join(BASE_DIR, "vision")


def country_to_flag(code: str) -> str:
    if not code or len(code) != 2:
        return ""
    return chr(0x1F1E6 + ord(code[0].upper()) - ord("A")) + chr(0x1F1E6 + ord(code[1].upper()) - ord("A"))


# ===========================================================================
# 1. EXACT 34-BOT ROSTER (Lm2/z;<clinit>() + Lm2/y;)
# ===========================================================================
CHESSIS_BOTS_LIST: List[Dict] = [
    {"index": 1,  "id": "bot_kanya",                 "name": "Kanya",   "country": "TH", "elo": 400,  "tier": "rookies",  "style": "aggressive", "svg": "bots/bot-kanya-th.svg",          "level": 1,  "ultra_rookie": True,  "casual_rate": 100, "full_strength": False},
    {"index": 2,  "id": "bot_minjun",                "name": "Min-jun", "country": "KR", "elo": 550,  "tier": "rookies",  "style": "defensive",  "svg": "bots/bot-minjun-kr.svg",         "level": 1,  "ultra_rookie": True,  "casual_rate": 70,  "full_strength": False},
    {"index": 3,  "id": "bot_ren",                   "name": "Ren",     "country": "JP", "elo": 650,  "tier": "rookies",  "style": "natural",    "svg": "bots/bot-ren-jp.svg",            "level": 1,  "ultra_rookie": True,  "casual_rate": 45,  "full_strength": False},
    {"index": 4,  "id": "bot_01_aggressive_rex",     "name": "Youssef", "country": "MA", "elo": 850,  "tier": "rookies",  "style": "aggressive", "svg": "bots/bot-01-agg-rex-us.svg",     "level": 1,  "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 5,  "id": "bot_01_defensive_bea",      "name": "Bea",     "country": "IE", "elo": 950,  "tier": "rookies",  "style": "defensive",  "svg": "bots/bot-01-def-bea-pt.svg",     "level": 2,  "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 6,  "id": "bot_01_natural_pip",        "name": "Pip",     "country": "PT", "elo": 1000, "tier": "rookies",  "style": "natural",    "svg": "bots/bot-01-pip.svg",            "level": 3,  "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 7,  "id": "bot_02_aggressive_pim",     "name": "Layla",   "country": "EG", "elo": 1050, "tier": "club",     "style": "aggressive", "svg": "bots/bot-02-agg-pim-th.svg",     "level": 4,  "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 8,  "id": "bot_02_defensive_nils",     "name": "Diego",   "country": "MX", "elo": 1100, "tier": "club",     "style": "defensive",  "svg": "bots/bot-02-def-nils-se.svg",    "level": 5,  "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 9,  "id": "bot_02_natural_luna",       "name": "Aino",    "country": "FI", "elo": 1250, "tier": "club",     "style": "natural",    "svg": "bots/bot-02-luna.svg",           "level": 6,  "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 10, "id": "bot_03_aggressive_ivy",     "name": "Leni",    "country": "AT", "elo": 1350, "tier": "club",     "style": "aggressive", "svg": "bots/bot-03-agg-ivy-ie.svg",     "level": 7,  "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 11, "id": "bot_03_defensive_omar",     "name": "Nikos",   "country": "GR", "elo": 1400, "tier": "club",     "style": "defensive",  "svg": "bots/bot-03-def-omar-eg.svg",    "level": 8,  "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 12, "id": "bot_03_natural_theo",       "name": "Teo",     "country": "IT", "elo": 1450, "tier": "club",     "style": "natural",    "svg": "bots/bot-03-theo.svg",           "level": 9,  "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 13, "id": "bot_04_aggressive_mateo",   "name": "Mikkel",  "country": "DK", "elo": 1500, "tier": "club",     "style": "aggressive", "svg": "bots/bot-04-agg-mateo-es.svg",   "level": 10, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 14, "id": "bot_04_defensive_priya",    "name": "Freja",   "country": "SE", "elo": 1550, "tier": "club",     "style": "defensive",  "svg": "bots/bot-04-def-priya-in.svg",   "level": 11, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 15, "id": "bot_04_natural_mara",       "name": "Mara",    "country": "AR", "elo": 1600, "tier": "club",     "style": "natural",    "svg": "bots/bot-04-mara.svg",           "level": 12, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 16, "id": "bot_05_aggressive_alma",    "name": "Ana",     "country": "RO", "elo": 1650, "tier": "advanced", "style": "aggressive", "svg": "bots/bot-05-agg-alma-ar.svg",    "level": 13, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 17, "id": "bot_05_defensive_sol",      "name": "Luka",    "country": "HR", "elo": 1700, "tier": "advanced", "style": "defensive",  "svg": "bots/bot-05-def-arman-am.svg",   "level": 14, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 18, "id": "bot_05_natural_idris",      "name": "Adam",    "country": "CZ", "elo": 1750, "tier": "advanced", "style": "natural",    "svg": "bots/bot-05-idris.svg",          "level": 15, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 19, "id": "bot_06_aggressive_nadia",   "name": "Aylin",   "country": "TR", "elo": 1800, "tier": "advanced", "style": "aggressive", "svg": "bots/bot-06-agg-nadia-ro.svg",   "level": 16, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 20, "id": "bot_06_defensive_bram",     "name": "Stefan",  "country": "RS", "elo": 1850, "tier": "advanced", "style": "defensive",  "svg": "bots/bot-06-def-bram-nl.svg",    "level": 17, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 21, "id": "bot_06_natural_yuki",       "name": "Edda",    "country": "IS", "elo": 1900, "tier": "advanced", "style": "natural",    "svg": "bots/bot-06-yuki.svg",           "level": 18, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 22, "id": "bot_07_aggressive_vera",    "name": "Vera",    "country": "ES", "elo": 1950, "tier": "experts",  "style": "aggressive", "svg": "bots/bot-07-agg-vera-cz.svg",    "level": 19, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 23, "id": "bot_07_defensive_elias",    "name": "Elias",   "country": "NL", "elo": 2000, "tier": "experts",  "style": "defensive",  "svg": "bots/bot-07-def-elias-fi.svg",   "level": 20, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 24, "id": "bot_07_natural_dane",       "name": "Kuba",    "country": "PL", "elo": 2050, "tier": "experts",  "style": "natural",    "svg": "bots/bot-07-dane.svg",           "level": 21, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 25, "id": "bot_08_aggressive_delia",   "name": "Delia",   "country": "GB", "elo": 2100, "tier": "experts",  "style": "aggressive", "svg": "bots/bot-08-agg-delia-mx.svg",   "level": 22, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 26, "id": "bot_08_defensive_hugo",     "name": "Hugo",    "country": "FR", "elo": 2150, "tier": "experts",  "style": "defensive",  "svg": "bots/bot-08-def-hugo-fr.svg",    "level": 23, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 27, "id": "bot_08_natural_zara",       "name": "Klara",   "country": "DE", "elo": 2200, "tier": "experts",  "style": "natural",    "svg": "bots/bot-08-zara.svg",           "level": 24, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 28, "id": "bot_09_aggressive_regina",  "name": "Oksana",  "country": "UA", "elo": 2300, "tier": "masters",  "style": "aggressive", "svg": "bots/bot-09-agg-regina-de.svg",  "level": 25, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 29, "id": "bot_09_defensive_magnus",   "name": "Aram",    "country": "AM", "elo": 2400, "tier": "masters",  "style": "defensive",  "svg": "bots/bot-09-def-magnus-no.svg",  "level": 26, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 30, "id": "bot_09_natural_anton",      "name": "Wei",     "country": "CN", "elo": 2500, "tier": "masters",  "style": "natural",    "svg": "bots/bot-09-anton.svg",          "level": 27, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 31, "id": "bot_10_defensive_viktor",   "name": "Arjun",   "country": "IN", "elo": 2600, "tier": "masters",  "style": "aggressive", "svg": "bots/bot-10-def-viktor-ua.svg",  "level": 28, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 32, "id": "bot_10_aggressive_ottilie", "name": "Eleanor", "country": "US", "elo": 2700, "tier": "masters",  "style": "defensive",  "svg": "bots/bot-10-agg-ottilie-at.svg", "level": 29, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 33, "id": "bot_10_natural_nikola",     "name": "Irina",   "country": "RU", "elo": 2800, "tier": "masters",  "style": "natural",    "svg": "bots/bot-10-nikola-rs.svg",      "level": 30, "ultra_rookie": False, "casual_rate": 0,   "full_strength": False},
    {"index": 34, "id": "bot_10_natural_kasimir",    "name": "Kasimir", "country": "NO", "elo": 3300, "tier": "masters",  "style": "natural",    "svg": "bots/bot-10-kasimir.svg",        "level": 31, "ultra_rookie": False, "casual_rate": 0,   "full_strength": True},
]

for _b in CHESSIS_BOTS_LIST:
    _b["flag"] = country_to_flag(_b["country"])

CHESSIS_BOTS: Dict[str, Dict] = {b["id"]: b for b in CHESSIS_BOTS_LIST}

# ===========================================================================
# 2. EXACT APK TABLES (Lg2/j;, Lg2/L;, Lg2/p;, LW3/e;)
# ===========================================================================
LG2L_Y = [100, 90, 80, 60, 55, 50, 45, 40, 30, 20, 10, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
LG2L_Z = [120, 100, 80, 100, 80, 65, 80, 65, 50, 60, 40, 25, 40, 30, 20, 30, 22, 15, 22, 16, 12, 16, 12, 9, 35, 25, 20, 25, 18, 12]

LG2J_G = [1400, 1500, 1600, 1700, 1800, 1900, 2000, 2100, 2200, 2300, 2400, 2500, 2600, 2700, 2800, 2900, 3000]
LG2J_H = [140, 140, 135, 120, 112, 105, 100, 65, 60, 55, 52, 50, 40, 32, 25, 18, 12]
LG2J_I = [80, 70, 60, 50, 40, 30, 20, 18, 15, 12, 10, 10, 8, 7, 5, 5, 3]
LG2J_J = [500, 450, 400, 350, 300, 250, 130, 125, 120, 115, 110, 100, 80, 60, 45, 30, 12]
LG2J_K = [500, 450, 400, 350, 300, 250, 180, 175, 170, 165, 160, 150, 120, 100, 0, 0, 0]
LG2J_L = [10000, 10000, 10000, 10000, 10000, 9000, 8000, 7000, 6000, 5000, 3000, 2500, 1800, 1200, 700, 300, 100]
LG2J_M = [10000, 9000, 8000, 7000, 5000, 3000, 1000, 800, 700, 600, 500, 400, 300, 200, 0, 0, 0]
LG2J_N = [1, 2, 2, 2, 2, 3, 3, 3, 4, 4, 5, 6, 8, 10, 12, 14, 16]

LG2J_O = [850, 950, 1000, 1050, 1100, 1250, 1350, 1400, 1450, 1500, 1550, 1600, 1700, 1800, 1900, 2000]
LG2J_P = [100, 90, 80, 60, 55, 50, 45, 40, 34, 28, 25, 22, 17, 12, 8, 0]

LG2P_UCI_ELO_CALIB = [
    (1130, 970), (1320, 1190), (1400, 1365), (1470, 1555),
    (1550, 1765), (1620, 1990), (1730, 2350), (1780, 2570),
]
LG2P_TOL_X = [0, 100, 200, 300, 400, 500, 600, 700, 800, 1000]
LG2P_TOL_Y = [65, 65, 65, 75, 85, 105, 125, 145, 160, 240]

FIRST_MOVE_WEIGHTS = {
    "defensive":  {"d4": 55, "Nf3": 30, "e3": 8, "g3": 7},
    "natural":    {"e4": 50, "d4": 30, "Nf3": 12, "c4": 8},
    "aggressive": {"e4": 75, "d4": 15, "c4": 10},
}

REPLY_WEIGHTS = {
    "e4": {
        "defensive":  {"c6": 40, "e6": 35, "e5": 15, "d6": 10},
        "natural":    {"e5": 40, "c5": 35, "e6": 15, "c6": 10},
        "aggressive": {"c5": 50, "e5": 30, "g6": 10, "Nf6": 10},
    },
    "d4": {
        "defensive":  {"d5": 45, "Nf6": 35, "e6": 20},
        "natural":    {"d5": 45, "Nf6": 40, "e6": 15},
        "aggressive": {"Nf6": 45, "f5": 35, "d5": 20},
    },
    "Nf3": {
        "defensive":  {"d5": 50, "Nf6": 35, "c5": 15},
        "natural":    {"d5": 45, "Nf6": 40, "c5": 15},
        "aggressive": {"c5": 45, "d5": 35, "Nf6": 20},
    },
}


# ===========================================================================
# 3. AUTO HARDWARE DETECTOR (32-bit / Low-RAM vs High-Spec 64-bit)
# ===========================================================================
def _get_total_ram_mb() -> int:
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) // 1024
    except Exception:
        pass
    try:
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        st = MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return int(st.ullTotalPhys // (1024 * 1024))
    except Exception:
        pass
    return 2048


def detect_device_profile() -> Dict:
    bits = struct.calcsize("P") * 8
    cores = os.cpu_count() or 1
    ram_mb = _get_total_ram_mb()
    arch = platform.machine().lower()

    if bits == 32 or ram_mb <= 2200 or cores <= 2:
        tier = "low"
        rec = {
            "engine_pref": "lib_sf13.so",
            "threads": 1,
            "hash_mb": 8 if ram_mb <= 1200 else 16,
            "use_nnue": False,
            "max_depth_cap": 10,
        }
    elif ram_mb >= 5500 and cores >= 6 and bits == 64:
        tier = "high"
        rec = {
            "engine_pref": "lib_sf19.so",
            "threads": min(4, max(2, cores // 2)),
            "hash_mb": 128 if ram_mb < 7500 else 256,
            "use_nnue": True,
            "max_depth_cap": 18,
        }
    else:
        tier = "mid"
        rec = {
            "engine_pref": "lib_sf18.so",
            "threads": min(2, cores),
            "hash_mb": 64,
            "use_nnue": True,
            "max_depth_cap": 14,
        }

    return {"tier": tier, "bits": bits, "arch": arch, "cores": cores, "ram_mb": ram_mb, "recommended": rec}


def compute_book_delay_ms(user_think_ms: Optional[int] = None) -> int:
    """Chessis Lg2/p;->A3() book delay: 800 + random(0..500) ms."""
    base = 800 + random.randint(0, 500)
    if user_think_ms is not None and user_think_ms > 0:
        return min(base, max(450, int(user_think_ms * 0.65)))
    return base


def interp_table(x: int, anchors: List[int], values: List[int]) -> int:
    if x <= anchors[0]:
        return values[0]
    if x >= anchors[-1]:
        return values[-1]
    for i in range(len(anchors) - 1):
        x0, x1 = anchors[i], anchors[i + 1]
        if x0 <= x <= x1:
            t = (x - x0) / float(x1 - x0)
            return int(round(values[i] + t * (values[i + 1] - values[i])))
    return values[-1]


def map_display_elo_to_uci_elo(display_elo: int) -> int:
    disp = [p[1] for p in LG2P_UCI_ELO_CALIB]
    sf_e = [p[0] for p in LG2P_UCI_ELO_CALIB]
    if display_elo <= disp[0]:
        return max(1320, sf_e[0])
    if display_elo >= disp[-1]:
        return min(2850, display_elo)
    return max(1320, interp_table(display_elo, disp, sf_e))


def compute_bot_engine_profile(bot: Dict) -> Dict:
    elo = bot["elo"]
    lvl_idx = max(0, min(29, bot["level"] - 1))

    if bot["full_strength"]:
        return {
            "skill_level": 20, "limit_strength": False, "uci_elo": 3300,
            "multipv": 1, "depth": 18, "movetime_ms": 1200,
            "base_cp_budget": 0, "tight_cp_cap": 0, "secondary_cp_cap": 0,
            "blunder_cp_cap": 0, "inaccuracy_bp": 0, "blunder_bp": 0,
            "rookie_noise": 0, "max_book_plies": 18, "z_param": 0,
        }

    if bot["ultra_rookie"]:
        return {
            "skill_level": 0, "limit_strength": True, "uci_elo": 1320,
            "multipv": 5, "depth": 2, "movetime_ms": 200,
            "base_cp_budget": 550, "tight_cp_cap": 180, "secondary_cp_cap": 550,
            "blunder_cp_cap": 600, "inaccuracy_bp": 10000, "blunder_bp": 10000,
            "rookie_noise": bot["casual_rate"], "max_book_plies": 4, "z_param": 120,
        }

    if elo < 1100:
        base_cp = 550
    elif elo < 1250:
        base_cp = 500
    elif elo < 1350:
        base_cp = 350
    elif elo < 1400:
        base_cp = int(round(350 - ((elo - 1350) / 50.0) * (350 - LG2J_H[0])))
    else:
        base_cp = interp_table(elo, LG2J_G, LG2J_H)

    tight_cp = interp_table(elo, LG2J_G, LG2J_I)
    sec_cp = interp_table(elo, LG2J_G, LG2J_J)
    blunder_cp = interp_table(elo, LG2J_G, LG2J_K)
    inacc_bp = interp_table(elo, LG2J_G, LG2J_L)
    blunder_bp = interp_table(elo, LG2J_G, LG2J_M)
    j_depth = interp_table(elo, LG2J_G, LG2J_N) if elo >= 1400 else max(1, (elo - 700) // 250)
    rookie_noise = interp_table(elo, LG2J_O, LG2J_P)

    if elo < 950:
        max_book = 4
    elif elo < 1250:
        max_book = 6
    elif elo < 1450:
        max_book = 8
    elif elo < 1600:
        max_book = 10
    elif elo < 1900:
        max_book = 12
    else:
        max_book = 16

    skill = max(0, min(20, round((elo - 700) * 20 / 2100)))
    uci_elo = map_display_elo_to_uci_elo(elo)
    multipv = 5 if elo < 1400 else (4 if elo < 1900 else (3 if elo < 2600 else 2))
    depth = max(3, min(16, j_depth + 3))
    movetime_ms = 280 if elo < 1400 else (480 if elo < 2000 else 750)

    return {
        "skill_level": skill, "limit_strength": elo < 2700, "uci_elo": uci_elo,
        "multipv": multipv, "depth": depth, "movetime_ms": movetime_ms,
        "base_cp_budget": base_cp, "tight_cp_cap": tight_cp, "secondary_cp_cap": sec_cp,
        "blunder_cp_cap": blunder_cp, "inaccuracy_bp": inacc_bp, "blunder_bp": blunder_bp,
        "rookie_noise": rookie_noise, "max_book_plies": max_book, "z_param": LG2L_Z[lvl_idx],
    }


# ===========================================================================
# 4. BINARY PARSERS & LOCALIZED EXPLAINER (CSCP v2, CSEV v1, explainer_data.gz)
# ===========================================================================
class OpeningScoreTrie:
    def __init__(self, path: str):
        self.san_to_id: Dict[str, int] = {}
        self.id_to_san: List[str] = []
        self.node_start: List[int] = []
        self.node_count_children: List[int] = []
        self.edge_tok: List[int] = []
        self.edge_score: List[int] = []
        self.max_ply: int = 0
        self.loaded: bool = False
        if os.path.isfile(path):
            self._load(path)

    def _read_varint(self, buf: bytes, pos: int) -> Tuple[int, int]:
        val = 0
        shift = 0
        while True:
            b = buf[pos]
            pos += 1
            val |= (b & 0x7F) << shift
            if not (b & 0x80):
                return val, pos
            shift += 7

    def _load(self, path: str) -> None:
        buf = open(path, "rb").read()
        if buf[:4] != b"CSCP" or buf[4] != 2:
            raise ValueError("Invalid CSCP v2 header")
        pos = 21
        self.max_ply, pos = self._read_varint(buf, pos)
        _, pos = self._read_varint(buf, pos)
        vocab_size, pos = self._read_varint(buf, pos)
        for i in range(vocab_size):
            slen, pos = self._read_varint(buf, pos)
            san = buf[pos : pos + slen].decode("utf-8")
            pos += slen
            self.id_to_san.append(san)
            self.san_to_id[san] = i
        node_count, pos = self._read_varint(buf, pos)
        edge_total = node_count - 1
        self.node_start = [0] * node_count
        self.node_count_children = [0] * node_count
        self.edge_tok = [0] * edge_total
        self.edge_score = [0] * edge_total
        ec = 0
        for i in range(node_count):
            cc, pos = self._read_varint(buf, pos)
            self.node_start[i] = ec
            self.node_count_children[i] = cc
            for _ in range(cc):
                tok_id, pos = self._read_varint(buf, pos)
                score, pos = self._read_varint(buf, pos)
                self.edge_tok[ec] = tok_id
                self.edge_score[ec] = score
                ec += 1
        self.loaded = (ec == edge_total and pos == len(buf))

    def get_candidate_moves(self, history_san: List[str]) -> List[Tuple[str, int]]:
        if not self.loaded:
            return []
        node = 0
        for san in history_san:
            tok = self.san_to_id.get(san)
            if tok is None:
                return []
            lo = self.node_start[node]
            hi = lo + self.node_count_children[node]
            idx = bisect.bisect_left(self.edge_tok, tok, lo, hi)
            if idx < hi and self.edge_tok[idx] == tok:
                node = idx + 1
            else:
                return []
        lo = self.node_start[node]
        hi = lo + self.node_count_children[node]
        return [(self.id_to_san[self.edge_tok[i]], self.edge_score[i]) for i in range(lo, hi)]


class OpeningEvalCache:
    def __init__(self, path: str):
        self.engine_name: str = ""
        self.depth: int = 0
        self.keys: List[int] = []
        self.evals: List[int] = []
        self.loaded: bool = False
        if os.path.isfile(path):
            self._load(path)

    def _load(self, path: str) -> None:
        buf = open(path, "rb").read()
        if buf[:4] != b"CSEV" or buf[4] != 1:
            raise ValueError("Invalid CSEV v1 header")
        pos = 21
        self.depth, name_len = struct.unpack_from(">HH", buf, pos)
        pos += 4
        self.engine_name = buf[pos : pos + name_len].decode("utf-8")
        pos += name_len
        (count,) = struct.unpack_from(">i", buf, pos)
        pos += 4
        for _ in range(count):
            k, cp = struct.unpack_from(">qi", buf, pos)
            self.keys.append(k)
            self.evals.append(cp)
            pos += 12
        self.loaded = True

    def lookup_cp(self, position_key: str) -> Optional[int]:
        if not self.loaded or not position_key:
            return None
        (kh,) = struct.unpack(">q", hashlib.sha256(position_key.encode("utf-8")).digest()[:8])
        idx = bisect.bisect_left(self.keys, kh)
        return self.evals[idx] if (idx < len(self.keys) and self.keys[idx] == kh) else None


class ChessisExplainer:
    """Loads localized explainer_data.gz and opening_names.tsv (English + Hindi)."""

    def __init__(self):
        self.data: Dict[str, object] = {}
        self.opening_names: Dict[str, Dict[str, str]] = {"en": {}, "hi": {}}
        for lang in ("en", "hi"):
            gz_path = os.path.join(EXPLAINER_DIR, lang, "explainer_data.gz")
            if os.path.isfile(gz_path):
                try:
                    raw = gzip.open(gz_path, "rt", encoding="utf-8", errors="replace").read()
                    s = raw.lstrip()
                    if s.startswith(("{", "[")):
                        self.data[lang] = json.loads(s)
                    else:
                        kv = {}
                        for line in raw.splitlines():
                            if "\t" in line:
                                k, v = line.split("\t", 1)
                                kv[k.strip()] = v.strip()
                            elif "|" in line:
                                k, v = line.split("|", 1)
                                kv[k.strip()] = v.strip()
                        self.data[lang] = kv
                except Exception:
                    self.data[lang] = {}

            tsv_path = os.path.join(EXPLAINER_DIR, lang, "opening_names.tsv")
            if os.path.isfile(tsv_path):
                with open(tsv_path, "r", encoding="utf-8", errors="replace") as f:
                    for line in f:
                        parts = line.rstrip("\r\n").split("\t")
                        if len(parts) >= 2:
                            self.opening_names[lang][parts[0].strip()] = parts[1].strip()

    def translate_opening(self, en_name: str, lang: str = "hi") -> str:
        if not en_name:
            return ""
        return self.opening_names.get(lang, {}).get(en_name, en_name)

    def summarize_reasoning(self, purposes: Set[str], penalties: Set[str], lang: str = "en") -> str:
        hi_map = {
            "CHECKMATE": "सीधा चेकमेट मिल रहा है",
            "CHECK": "विरोधी राजा को चेक देकर दबाव बनाया",
            "CAPTURE": "फ़ायदेमंद मोहरा मारा",
            "SAVE_OR_DEFEND": "ख़तरे में पड़े मोहरे को बचाया",
            "CASTLE": "कैसलिंग करके राजा को सुरक्षित किया",
            "DEVELOPMENT": "नया मोहरा सक्रिय किया",
            "CENTER_PLAY": "बोर्ड के केंद्र पर नियंत्रण बढ़ाया",
            "PASSED_PAWN_PROGRESS": "पास्ड प्यादे को आगे बढ़ाया",
            "ENDGAME_KING_ACTIVITY": "एंडगेम में राजा को सक्रिय किया",
        }
        en_map = {
            "CHECKMATE": "Delivers checkmate",
            "CHECK": "Gives check and seizes initiative",
            "CAPTURE": "Captures material",
            "SAVE_OR_DEFEND": "Defends or saves an attacked piece",
            "CASTLE": "Castles king to safety",
            "DEVELOPMENT": "Develops a piece into active play",
            "CENTER_PLAY": "Controls central squares",
            "PASSED_PAWN_PROGRESS": "Advances a passed pawn",
            "ENDGAME_KING_ACTIVITY": "Activates the king in the endgame",
        }
        table = hi_map if lang == "hi" else en_map
        reasons = [table[t] for t in purposes if t in table]
        if not reasons:
            return "संतुलित पोज़ीशनल चाल" if lang == "hi" else "Solid positional move"
        return ("; " if lang == "en" else " — ").join(reasons[:2])


# ===========================================================================
# 5. TACTICAL & PURPOSE TAG EVALUATOR (Lg2/t; 16 tags + Lg2/u; 13 filters)
# ===========================================================================
PIECE_VAL = {1: 100, 2: 320, 3: 330, 4: 500, 5: 900, 6: 20000} if chess else {}


def evaluate_move_tags(
    fen: str,
    uci_move: str,
    bot_elo: int,
    bot_style: str,
    prev_bot_uci: Optional[str] = None,
) -> Tuple[Set[str], Set[str], float]:
    purposes: Set[str] = set()
    penalties: Set[str] = set()
    if chess is None:
        return purposes, penalties, 0.0

    try:
        board = chess.Board(fen)
        mv = chess.Move.from_uci(uci_move)
        if mv not in board.legal_moves:
            return purposes, penalties, -999.0
    except Exception:
        return purposes, penalties, 0.0

    piece = board.piece_at(mv.from_square)
    if not piece:
        return purposes, penalties, 0.0

    color = board.turn
    opp = not color
    pt = piece.piece_type
    from_sq, to_sq = mv.from_square, mv.to_square
    to_file, to_rank = chess.square_file(to_sq), chess.square_rank(to_sq)
    from_rank = chess.square_rank(from_sq)
    home_rank = 0 if color == chess.WHITE else 7
    is_endgame = len(board.piece_map()) <= 12

    is_cap = board.is_capture(mv)
    if is_cap:
        purposes.add("CAPTURE")
    if board.is_castling(mv):
        purposes.add("CASTLE")
    if pt in (chess.KNIGHT, chess.BISHOP) and from_rank == home_rank and to_rank != home_rank:
        purposes.add("DEVELOPMENT")
    if to_file in (2, 3, 4, 5) and to_rank in (2, 3, 4, 5):
        purposes.add("CENTER_PLAY")
    if pt == chess.PAWN and ((color == chess.WHITE and to_rank >= 4) or (color == chess.BLACK and to_rank <= 3)):
        purposes.add("PASSED_PAWN_PROGRESS")
    if is_endgame and pt == chess.KING:
        purposes.add("ENDGAME_KING_ACTIVITY")
    if board.is_attacked_by(opp, from_sq) and not board.is_attacked_by(color, from_sq):
        purposes.add("SAVE_OR_DEFEND")

    board.push(mv)
    if board.is_checkmate():
        purposes.add("CHECKMATE")
    elif board.is_check():
        purposes.add("CHECK")

    attacked_after = board.is_attacked_by(opp, to_sq)
    defended_after = board.is_attacked_by(color, to_sq)
    if attacked_after and not defended_after and pt != chess.KING:
        if not is_cap or PIECE_VAL.get(pt, 0) > 150:
            penalties.add("DIRECT_OBVIOUS_PIECE_HANG")

    if prev_bot_uci and len(prev_bot_uci) >= 4:
        if prev_bot_uci[:2] == uci_move[2:4] and prev_bot_uci[2:4] == uci_move[:2]:
            penalties.add("IMMEDIATE_REVERSAL")

    if pt == chess.KNIGHT and to_file in (0, 7) and bot_elo >= 1200 and not is_cap and "CHECK" not in purposes:
        penalties.add("RIM_KNIGHT_ONLY_ABOVE_BEGINNER")

    if not is_endgame and pt in (chess.KING, chess.ROOK) and not purposes:
        penalties.add("MEANINGLESS_KING_OR_ROOK_STEP")

    if pt == chess.PAWN and to_file in (0, 7) and not is_cap and not is_endgame and bot_style != "aggressive":
        penalties.add("UNPURPOSEFUL_FLANK_PAWN_PUSH")

    if not purposes:
        penalties.add("NO_IDENTIFIABLE_PURPOSE")

    bonus = 0.0
    if "CHECKMATE" in purposes:
        bonus += 1000.0
    if "CAPTURE" in purposes:
        bonus += 28.0 if bot_style == "aggressive" else (12.0 if bot_style == "natural" else 5.0)
    if "CHECK" in purposes:
        bonus += 22.0 if bot_style == "aggressive" else 8.0
    if "CASTLE" in purposes:
        bonus += 30.0 if bot_style == "defensive" else 18.0
    if "SAVE_OR_DEFEND" in purposes:
        bonus += 32.0 if bot_style == "defensive" else 20.0
    if "DEVELOPMENT" in purposes or "CENTER_PLAY" in purposes:
        bonus += 15.0
    if "ENDGAME_KING_ACTIVITY" in purposes:
        bonus += 18.0

    elo_scale = max(0.25, min(1.5, (bot_elo - 600) / 1400.0))
    if "DIRECT_OBVIOUS_PIECE_HANG" in penalties:
        bonus -= 180.0 * elo_scale
    if "IMMEDIATE_REVERSAL" in penalties:
        bonus -= 90.0 * elo_scale
    if "RIM_KNIGHT_ONLY_ABOVE_BEGINNER" in penalties:
        bonus -= 45.0 * elo_scale
    if "MEANINGLESS_KING_OR_ROOK_STEP" in penalties:
        bonus -= 55.0 * elo_scale
    if "UNPURPOSEFUL_FLANK_PAWN_PUSH" in penalties:
        bonus -= 35.0 * elo_scale
    if "NO_IDENTIFIABLE_PURPOSE" in penalties:
        bonus -= 20.0 * elo_scale

    return purposes, penalties, bonus


# ===========================================================================
# 6. MAIN ENGINE RUNNER (Android noexec-safe + Auto Hardware + Live Sync)
# ===========================================================================
def _stage_executable(path: str) -> str:
    if path.startswith(("/storage/", "/sdcard/", "/mnt/")):
        cache_dir = os.path.join(os.path.expanduser("~"), ".chessis_engines")
        os.makedirs(cache_dir, exist_ok=True)
        staged = os.path.join(cache_dir, os.path.basename(path))
        if not os.path.exists(staged) or os.path.getsize(staged) != os.path.getsize(path):
            shutil.copy2(path, staged)
        os.chmod(staged, 0o755)
        return staged
    try:
        st = os.stat(path)
        if not (st.st_mode & stat.S_IXUSR):
            os.chmod(path, st.st_mode | 0o755)
    except Exception:
        pass
    return path


def find_stockfish_binary(preferred: Optional[str] = None) -> Optional[str]:
    candidates = []
    if preferred:
        candidates.append(preferred)
    candidates.extend([
        os.path.join(ENGINES_DIR, "lib_sf13.so"),
        os.path.join(ENGINES_DIR, "lib_sf19.so"),
        os.path.join(ENGINES_DIR, "lib_sf18.so"),
        "/data/data/com.termux/files/usr/bin/stockfish",
        "stockfish",
    ])
    for path in candidates:
        if os.path.isfile(path):
            return _stage_executable(path)
        found = shutil.which(path)
        if found:
            return found
    return None


class ChessisBotEngine:
    def __init__(
        self,
        stockfish_path: Optional[str] = None,
        bot_id: str = "bot_04_natural_mara",
        use_nnue: Optional[bool] = None,
        auto_hardware: bool = True,
    ):
        if bot_id not in CHESSIS_BOTS:
            raise ValueError(f"Unknown bot_id: {bot_id}")
        self.bot_id = bot_id
        self.bot = CHESSIS_BOTS[bot_id]
        self.profile = compute_bot_engine_profile(self.bot)
        self.hardware_profile = detect_device_profile()
        self.recent_opening_keys: List[str] = []
        self.prev_bot_uci: Optional[str] = None
        self.uci_options_supported: Set[str] = set()

        self.depth_override: Optional[int] = None
        self.movetime_override: Optional[int] = None
        self.threads: int = 1
        self.hash_mb: int = 16

        if auto_hardware:
            rec = self.hardware_profile["recommended"]
            if use_nnue is None:
                use_nnue = rec["use_nnue"]
            self.threads = rec["threads"]
            self.hash_mb = rec["hash_mb"]
            if stockfish_path is None:
                pref_path = os.path.join(ENGINES_DIR, rec["engine_pref"])
                if os.path.isfile(pref_path):
                    stockfish_path = pref_path
        if use_nnue is None:
            use_nnue = False
        self.use_nnue = use_nnue

        self.repertoire = self._load_repertoire()
        self.opening_names = self._load_opening_names()
        self.score_trie = OpeningScoreTrie(os.path.join(ASSETS_DIR, "bot_opening_move_scores.bin"))
        self.eval_cache = OpeningEvalCache(os.path.join(ASSETS_DIR, "opening_position_evals.bin"))
        self.explainer = ChessisExplainer()

        self.sf: Optional[subprocess.Popen] = None
        self.stockfish_path = find_stockfish_binary(stockfish_path) if stockfish_path != "NONE" else None
        if self.stockfish_path:
            self._start_engine()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def _start_engine(self) -> None:
        self.sf = subprocess.Popen(
            [self.stockfish_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        self._send("uci")
        self.uci_options_supported = set()
        while True:
            line = self.sf.stdout.readline()
            if not line:
                break
            s = line.strip()
            if s.startswith("option name "):
                opt_name = s.split(" type ")[0][len("option name "):].strip().lower()
                self.uci_options_supported.add(opt_name)
            elif s == "uciok":
                break

        if "use nnue" in self.uci_options_supported:
            self._send(f"setoption name Use NNUE value {'true' if self.use_nnue else 'false'}")
        if "hash" in self.uci_options_supported:
            self._send(f"setoption name Hash value {self.hash_mb}")
        if "threads" in self.uci_options_supported:
            self._send(f"setoption name Threads value {self.threads}")
        if "move overhead" in self.uci_options_supported:
            self._send("setoption name Move Overhead value 200")
        self._apply_bot_options()
        self.new_game()

    def _apply_bot_options(self) -> None:
        if not self.sf:
            return
        if "multipv" in self.uci_options_supported:
            self._send(f"setoption name MultiPV value {self.profile['multipv']}")
        if "skill level" in self.uci_options_supported:
            self._send(f"setoption name Skill Level value {self.profile['skill_level']}")
        if "uci_limitstrength" in self.uci_options_supported:
            self._send(f"setoption name UCI_LimitStrength value {'true' if self.profile['limit_strength'] else 'false'}")
        if self.profile["limit_strength"] and "uci_elo" in self.uci_options_supported:
            self._send(f"setoption name UCI_Elo value {self.profile['uci_elo']}")
        self._send("isready")
        self._wait_for("readyok")

    def configure_engine(
        self,
        engine_name: Optional[str] = None,
        threads: Optional[int] = None,
        hash_mb: Optional[int] = None,
        use_nnue: Optional[bool] = None,
        depth_override: Optional[int] = None,
        movetime_override: Optional[int] = None,
    ) -> Dict:
        restart_needed = False
        if engine_name:
            cand = os.path.join(ENGINES_DIR, engine_name) if not os.path.isabs(engine_name) else engine_name
            resolved = find_stockfish_binary(cand)
            if resolved and resolved != self.stockfish_path:
                self.stockfish_path = resolved
                restart_needed = True

        if threads is not None:
            self.threads = max(1, int(threads))
        if hash_mb is not None:
            self.hash_mb = max(1, int(hash_mb))
        if use_nnue is not None:
            self.use_nnue = bool(use_nnue)
        if depth_override is not None:
            self.depth_override = int(depth_override) if int(depth_override) > 0 else None
        if movetime_override is not None:
            self.movetime_override = int(movetime_override) if int(movetime_override) > 0 else None

        if restart_needed and self.stockfish_path:
            self.close()
            self._start_engine()

        if self.sf:
            if "threads" in self.uci_options_supported:
                self._send(f"setoption name Threads value {self.threads}")
            if "hash" in self.uci_options_supported:
                self._send(f"setoption name Hash value {self.hash_mb}")
            if "use nnue" in self.uci_options_supported:
                self._send(f"setoption name Use NNUE value {'true' if self.use_nnue else 'false'}")
            self._send("isready")
            self._wait_for("readyok")

        return {
            "engine_path": self.stockfish_path,
            "threads": self.threads,
            "hash_mb": self.hash_mb,
            "use_nnue": self.use_nnue,
            "depth_override": self.depth_override,
            "movetime_override": self.movetime_override,
            "hardware": self.hardware_profile,
        }

    def new_game(self) -> None:
        self.prev_bot_uci = None
        if not self.sf:
            return
        self._send("ucinewgame")
        self._send("isready")
        self._wait_for("readyok")

    def switch_bot(self, bot_id: str) -> None:
        if bot_id not in CHESSIS_BOTS:
            raise ValueError(f"Unknown bot_id: {bot_id}")
        self.bot_id = bot_id
        self.bot = CHESSIS_BOTS[bot_id]
        self.profile = compute_bot_engine_profile(self.bot)
        self.prev_bot_uci = None
        if self.sf:
            self._apply_bot_options()

    def _send(self, cmd: str) -> None:
        if self.sf and self.sf.stdin:
            self.sf.stdin.write(cmd + "\n")
            self.sf.stdin.flush()

    def _wait_for(self, token: str) -> None:
        if not self.sf or not self.sf.stdout:
            return
        while True:
            line = self.sf.stdout.readline()
            if not line or line.strip() == token:
                break

    def close(self) -> None:
        if self.sf is None:
            return
        try:
            self._send("stop")
            self._send("quit")
            self.sf.wait(timeout=2)
        except Exception:
            try:
                self.sf.terminate()
                self.sf.wait(timeout=1)
            except Exception:
                self.sf.kill()
        finally:
            self.sf = None

    def _load_repertoire(self) -> List[Dict]:
        entries = []
        path = os.path.join(ASSETS_DIR, "bot_opening_repertoire.txt")
        if not os.path.isfile(path):
            return entries
        with open(path, "r", encoding="utf-8") as f:
            for raw in f:
                raw = raw.strip()
                if not raw or raw.startswith("#"):
                    continue
                p = raw.split("|")
                if len(p) >= 8:
                    entries.append({
                        "moves": p[0].split(), "name": p[1], "side": p[2].upper(),
                        "defensive": int(p[3]), "natural": int(p[4]), "aggressive": int(p[5]),
                        "tags": p[6].split(","), "max_cp_loss": int(p[7]),
                    })
        return entries

    def _load_opening_names(self) -> Dict[str, str]:
        names: Dict[str, str] = {}
        path = os.path.join(ASSETS_DIR, "openings_with_fens.txt")
        if not os.path.isfile(path):
            return names
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for raw in f:
                parts = raw.strip().split("|")
                if len(parts) >= 2:
                    op_name = parts[0].strip()
                    op_moves = " ".join(parts[1].strip().split())
                    if op_moves and op_moves not in names:
                        names[op_moves] = op_name
        return names

    def lookup_opening_name(self, history_san: List[str]) -> Optional[str]:
        for end in range(len(history_san), 0, -1):
            key = " ".join(history_san[:end])
            if key in self.opening_names:
                return self.opening_names[key]
        return None

    def _pick_opening_once(self, history_san: List[str], bot_side: str) -> Tuple[Optional[str], Optional[str]]:
        ply = len(history_san)
        if ply >= self.profile["max_book_plies"]:
            return None, None
        style = self.bot["style"]
        side_upper = bot_side.upper()

        rep_cands, rep_weights = [], []
        for e in self.repertoire:
            if e["side"] == side_upper and len(e["moves"]) > ply and e["moves"][:ply] == history_san:
                w = e.get(style, 0)
                if w > 0:
                    rep_cands.append((e["moves"][ply], e["name"]))
                    rep_weights.append(w)
        if rep_cands and style != "natural":
            return random.choices(rep_cands, weights=rep_weights, k=1)[0]

        trie_cands = self.score_trie.get_candidate_moves(history_san)
        if not trie_cands:
            return None, None

        style_map: Dict[str, int] = {}
        if ply == 0:
            style_map = FIRST_MOVE_WEIGHTS.get(style, {})
        elif ply == 1 and history_san[0] in REPLY_WEIGHTS:
            style_map = REPLY_WEIGHTS[history_san[0]].get(style, {})

        moves, weights = [], []
        for san, score in trie_cands:
            if style_map:
                w = style_map.get(san, 0)
            else:
                w = max(1, score)
            if w > 0:
                moves.append(san)
                weights.append(w)

        if not moves:
            return None, None

        chosen = random.choices(moves, weights=weights, k=1)[0]
        op_name = self.lookup_opening_name(history_san + [chosen]) or "Chessis Opening Book"
        return chosen, op_name

    def get_opening_san(self, history_san: List[str], bot_side: str = "BLACK") -> Tuple[Optional[str], Optional[str]]:
        chosen, op_name = self._pick_opening_once(history_san, bot_side)
        if chosen and len(history_san) <= 2:
            key = " ".join(history_san + [chosen])
            if key in self.recent_opening_keys:
                for _ in range(3):
                    alt, alt_name = self._pick_opening_once(history_san, bot_side)
                    if alt and (" ".join(history_san + [alt])) not in self.recent_opening_keys:
                        chosen, op_name = alt, alt_name
                        key = " ".join(history_san + [chosen])
                        break
            self.recent_opening_keys.append(key)
            self.recent_opening_keys = self.recent_opening_keys[-6:]
        return chosen, op_name

    def get_stockfish_uci_move(self, fen: str) -> str:
        if not self.sf:
            raise RuntimeError("Stockfish binary not started.")

        cap = self.hardware_profile["recommended"]["max_depth_cap"]
        depth = min(self.depth_override or self.profile["depth"], cap)
        movetime = self.movetime_override or self.profile["movetime_ms"]

        self._send(f"position fen {fen}")
        self._send(f"go depth {depth} movetime {movetime}")

        pv_candidates: Dict[int, Tuple[str, int]] = {}
        fallback = "0000"
        while True:
            line = self.sf.stdout.readline()
            if not line:
                break
            line = line.strip()
            if line.startswith("info ") and " pv " in line:
                parts = line.split()
                pv_idx = int(parts[parts.index("multipv") + 1]) if "multipv" in parts else 1
                move = parts[parts.index("pv") + 1]
                cp = 0
                if "score" in parts:
                    si = parts.index("score")
                    if si + 2 < len(parts):
                        if parts[si + 1] == "cp":
                            cp = int(parts[si + 2])
                        elif parts[si + 1] == "mate":
                            m = int(parts[si + 2])
                            cp = 100000 - abs(m) * 100 if m > 0 else -100000 + abs(m) * 100
                pv_candidates[pv_idx] = (move, cp)
            elif line.startswith("bestmove"):
                toks = line.split()
                if len(toks) >= 2:
                    fallback = toks[1]
                break

        if not pv_candidates:
            self.prev_bot_uci = fallback
            return fallback

        ordered = [pv_candidates[k] for k in sorted(pv_candidates.keys())]
        if self.bot["full_strength"] or len(ordered) == 1:
            self.prev_bot_uci = ordered[0][0]
            return ordered[0][0]

        if self.bot["ultra_rookie"] and random.randint(1, 100) <= self.bot["casual_rate"]:
            chosen = random.choice(ordered)[0]
            self.prev_bot_uci = chosen
            return chosen

        best_cp = ordered[0][1]
        roll = random.randint(1, 10000)
        if roll <= self.profile["blunder_bp"] and self.profile["blunder_cp_cap"] > 0:
            cp_cap = self.profile["blunder_cp_cap"]
        elif roll <= self.profile["inaccuracy_bp"]:
            cp_cap = self.profile["base_cp_budget"]
        else:
            cp_cap = self.profile["tight_cp_cap"]

        pos_tol = interp_table(abs(best_cp), LG2P_TOL_X, LG2P_TOL_Y)
        effective_cap = max(cp_cap, pos_tol if self.bot["elo"] < 1800 else cp_cap)

        scored = []
        for mv_uci, cp in ordered:
            cp_loss = max(0, best_cp - cp)
            if cp_loss > effective_cap and len(scored) > 0:
                continue
            _, _, tag_bonus = evaluate_move_tags(
                fen, mv_uci, self.bot["elo"], self.bot["style"], self.prev_bot_uci
            )
            eff_score = (cp - best_cp) + tag_bonus
            scored.append((mv_uci, eff_score))

        if not scored:
            scored = [(ordered[0][0], 0.0)]

        max_s = max(s for _, s in scored)
        temp = max(15.0, float(max(20, cp_cap)) * 0.45)
        moves = [m for m, _ in scored]
        weights = [math.exp((s - max_s) / temp) for _, s in scored]
        chosen = random.choices(moves, weights=weights, k=1)[0]
        self.prev_bot_uci = chosen
        return chosen

# ===========================================================================
# 7. POLYGLOT (.BIN) OPENING BOOK INTEGRATION (CHESS.COM-LIKE BOOK DEPTH)
# ===========================================================================
BOOKS_DIR = os.path.join(ASSETS_DIR, "books")

def select_polyglot_book_for_bot(bot: Dict) -> Optional[str]:
    if not os.path.isdir(BOOKS_DIR):
        return None
    bins = [f for f in os.listdir(BOOKS_DIR) if f.lower().endswith(".bin")]
    if not bins:
        return None
    elo = bot["elo"]
    # Prefer Komodo / Variety / Elo-matched books if available
    for pref in (
        "komodo.bin" if elo >= 1900 else "KomodoVariety.bin",
        "KomodoVariety.bin",
        "komodo.bin",
        "Elo2400.bin",
        "varied.bin",
    ):
        if pref in bins:
            return os.path.join(BOOKS_DIR, pref)
    return os.path.join(BOOKS_DIR, bins[0])


def query_polyglot_book(fen: str, book_path: str, max_plies: int, current_ply: int) -> Optional[str]:
    if chess is None or not book_path or current_ply >= max_plies:
        return None
    try:
        from chess import polyglot as _polyglot
        board = chess.Board(fen)
        with _polyglot.open_reader(book_path) as reader:
            entry = reader.weighted_choice(board)
            return entry.move.uci()
    except Exception:
        return None
