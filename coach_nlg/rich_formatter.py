# -*- coding: utf-8 -*-
"""Johnny Chess coach, Pass 5 (Module B): Rich visual formatter.

Turns plain English & Hinglish coaching text into clean, scannable, XSS-safe HTML:
  - Concept highlights (<mark class="jc-hl ...">) for key chess ideas
  - Mentor underlines (<span class="jc-ul ...">) for the critical warning or takeaway
  - Interactive clickable links for SAN moves (data-san, data-step-idx) & squares/files (data-sq, data-file)
  - Quick concept chips (badge_chips) per section so the UI never feels like a wall of text.
"""
import html
import re
import time

_HIGHLIGHT_PATTERNS = [
    ("danger", [
        r"forced checkmate", r"forced mate", r"checkmate", r"back-rank mate", r"back rank",
        r"smothered mate", r"blunder", r"double attack", r"royal fork", r"discovered check",
        r"discovered attack", r"hanging", r"weak square", r"doubled pawns", r"isolated pawn",
        r"mate allow", r"nuksaan",
    ]),
    ("good", [
        r"brilliant sacrifice", r"greek gift", r"passed pawn", r"knight outpost", r"outpost",
        r"seventh rank", r"saatvi rank", r"open file", r"king safety", r"prophylaxis",
        r"counterplay", r"simplification", r"opposition", r"square ka niyam", r"rule of the square",
        r"only legal move", r"majboori wala move",
    ]),
    ("concept", [
        r"fork", r"pin", r"skewer", r"sacrifice", r"qurbani", r"tempo", r"castling", r"castle",
        r"development", r"develop", r"center", r"centre", r"luft", r"endgame", r"tactic",
        r"recapture", r"initiative", r"battery", r"rook lift", r"blockade",
    ]),
]

_UNDERLINE_PHRASES = [
    ("warn", [
        r"only legal move", r"majboori wala move", r"cannot take[^.,;]*",
        r"maar nahi sakte", r"maar nahi sakta", r"no recapture", r"recapture ka koi option nahi",
        r"no escape", r"peeche king hai", r"king ke saath pin mein hai", r"pinned to the king",
        r"there is no way out", r"bachne ka koi raasta nahi",
    ]),
    ("tip", [
        r"checks,\s*captures,\s*threats", r"pehle king ki safety", r"pehle safety",
        r"trade pieces,\s*not pawns", r"pieces trade karo,\s*pawns nahi",
        r"keep pieces on", r"pieces board par rakho", r"castle before it opens",
        r"jaldi castle karo", r"develop,\s*then attack", r"pehle army,\s*phir attack",
    ]),
]

_SAN_RE = re.compile(
    r"(?<![A-Za-z0-9_])("
    r"O-O-O[+#]?|O-O[+#]?|"
    r"[KQRBN][a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?[+#]?|"
    r"[a-h]x[a-h][1-8](?:=[QRBN])?[+#]?|"
    r"[a-h][18]=[QRBN][+#]?|"
    r"[a-h][2-7][+#]"
    r")(?![A-Za-z0-9_])"
)
_FILE_RE = re.compile(r"(?<![A-Za-z0-9_])([a-h])-file(?![A-Za-z0-9_])", re.I)
_SQ_RE = re.compile(r"(?<![A-Za-z0-9_])([a-h][1-8])(?![A-Za-z0-9_])")

_CHIP_MAP = [
    ("Checkmate", r"checkmate|forced mate|\bmate\b"),
    ("Fork", r"\bfork\b|double attack"),
    ("Pin / Skewer", r"\bpin\b|\bskewer\b|pinned"),
    ("Discovered", r"discovered check|discovered attack"),
    ("Sacrifice", r"sacrifice|qurbani"),
    ("King Safety", r"king safety|castl|back rank|open file|c-file|luft|prophylaxis"),
    ("Development", r"develop|tempo|shuffling|baar chal"),
    ("Outpost", r"outpost"),
    ("Pawn Structure", r"passed pawn|passer|doubled pawn|isolated|weak square"),
    ("Endgame", r"endgame|opposition|square ka niyam|rule of the square|queening"),
    ("Counterplay", r"counterplay|trade pieces"),
]


def _protect(pattern, repl_fn, text, tokens):
    def _wrap(m):
        out = repl_fn(m)
        if out is None:
            return m.group(0)
        key = "\x00JC%d\x00" % len(tokens)
        tokens.append(out)
        return key
    return pattern.sub(_wrap, text)


def extract_concept_chips(text, limit=3):
    if not text:
        return []
    found, low = [], text.lower()
    for label, pat in _CHIP_MAP:
        if re.search(pat, low):
            found.append(label)
            if len(found) >= limit:
                break
    return found


def format_rich_html(text, step_map=None, tone="neutral"):
    if not text:
        return ""
    s = html.escape(str(text), quote=True)
    step_map = step_map or {}
    tokens = []

    def _move_repl(m):
        raw = m.group(1)
        clean = raw.rstrip("+#")
        info = step_map.get(raw) or step_map.get(clean)
        attrs = 'data-san="%s"' % raw
        if isinstance(info, dict):
            attrs += ' data-branch="%s" data-step-idx="%d"' % (info.get("branch", "best"), int(info.get("idx", 0)))
        elif isinstance(info, int):
            attrs += ' data-step-idx="%d"' % info
        return '<a href="javascript:void(0)" class="jc-link jc-move-link" %s>%s</a>' % (attrs, raw)

    s = _protect(_SAN_RE, _move_repl, s, tokens)

    def _file_repl(m):
        f = m.group(1).lower()
        return '<a href="javascript:void(0)" class="jc-link jc-file-link" data-file="%s">%s</a>' % (f, m.group(0))

    s = _protect(_FILE_RE, _file_repl, s, tokens)

    def _sq_repl(m):
        sq = m.group(1)
        if sq in step_map:
            info = step_map[sq]
            attrs = 'data-san="%s" data-sq="%s"' % (sq, sq)
            if isinstance(info, dict):
                attrs += ' data-branch="%s" data-step-idx="%d"' % (info.get("branch", "best"), int(info.get("idx", 0)))
            elif isinstance(info, int):
                attrs += ' data-step-idx="%d"' % info
            return '<a href="javascript:void(0)" class="jc-link jc-move-link" %s>%s</a>' % (attrs, sq)
        return '<a href="javascript:void(0)" class="jc-link jc-sq-link" data-sq="%s">%s</a>' % (sq, sq)

    s = _protect(_SQ_RE, _sq_repl, s, tokens)

    ul_count = [0]
    for kind, phrases in _UNDERLINE_PHRASES:
        pat = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(phrases) + r")(?![A-Za-z0-9_])", re.I)

        def _ul_repl(m, _k=kind):
            if ul_count[0] >= 2:
                return None
            ul_count[0] += 1
            return '<span class="jc-ul jc-ul-%s">%s</span>' % (_k, m.group(1))

        s = _protect(pat, _ul_repl, s, tokens)

    for kind, phrases in _HIGHLIGHT_PATTERNS:
        pat = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(phrases) + r")(?![A-Za-z0-9_])", re.I)

        def _hl_repl(m, _k=kind):
            return '<mark class="jc-hl jc-hl-%s">%s</mark>' % (_k, m.group(1))

        s = _protect(pat, _hl_repl, s, tokens)

    for idx in range(len(tokens) - 1, -1, -1):
        s = s.replace("\x00JC%d\x00" % idx, tokens[idx])
    return s


def _build_step_map(essay):
    smap = {}
    for branch, key in (("best", "best_steps"), ("played", "played_steps")):
        for idx, st in enumerate(essay.get(key) or []):
            san = st.get("san")
            if san:
                smap.setdefault(san, {"branch": branch, "idx": idx})
                smap.setdefault(san.rstrip("+#"), {"branch": branch, "idx": idx})
    return smap


def format_essay_rich(essay):
    if not isinstance(essay, dict):
        return essay
    out = dict(essay)
    smap = _build_step_map(essay)

    rich_sections, all_chips = [], []
    for sec in essay.get("sections") or []:
        s_copy = dict(sec)
        tone = sec.get("tone", "neutral")
        intro = sec.get("intro") or ""
        bullets = list(sec.get("bullets") or [])
        s_copy["intro_html"] = format_rich_html(intro, smap, tone)
        s_copy["bullets_html"] = [format_rich_html(b, smap, tone) for b in bullets]
        chips = extract_concept_chips(" ".join([intro] + bullets), limit=3)
        s_copy["badge_chips"] = chips
        for ch in chips:
            if ch not in all_chips:
                all_chips.append(ch)
        rich_sections.append(s_copy)
    out["sections"] = rich_sections
    out["concept_chips"] = all_chips[:4]
    out["key_takeaway_html"] = format_rich_html(essay["key_takeaway"], smap, "good") if essay.get("key_takeaway") else None

    for key in ("played_steps", "best_steps"):
        if key in essay and isinstance(essay[key], list):
            new_steps = []
            for st in essay[key]:
                st_c = dict(st)
                if st_c.get("en"):
                    st_c["en_html"] = format_rich_html(st_c["en"], smap, "neutral")
                if st_c.get("hinglish"):
                    st_c["hinglish_html"] = format_rich_html(st_c["hinglish"], smap, "neutral")
                new_steps.append(st_c)
            out[key] = new_steps
    return out


def _self_test():
    fails = []
    def check(name, ok):
        print("%s %s" % ("OK  " if ok else "FAIL", name))
        if not ok: fails.append(name)

    t0 = time.time()
    smap = {"Kb1": {"branch": "best", "idx": 0}, "Rxc3": {"branch": "played", "idx": 1}}
    h1 = format_rich_html("Playing g4 allows Rxc3 on the c-file, leaving f4 as a weak square. Play Kb1 for king safety!", smap)
    check("SAN moves linked", 'data-san="Rxc3" data-branch="played" data-step-idx="1"' in h1 and 'data-san="Kb1"' in h1)
    check("file & square links", 'data-file="c"' in h1 and 'data-sq="f4"' in h1)
    check("highlights added", 'jc-hl-danger">weak square</mark>' in h1 and 'jc-hl-good">king safety</mark>' in h1)
    h2 = format_rich_html("Yeh majboori wala move hai; king f2 ko maar nahi sakta.", {})
    check("Hinglish underlines", 'jc-ul-warn">majboori wala move</span>' in h2 and 'jc-ul-warn">maar nahi sakta</span>' in h2)
    xss = format_rich_html('<script>alert("x")</script> Qxf7# is checkmate!', {})
    check("XSS escaped", "<script>" not in xss and "&lt;script&gt;" in xss)
    print("rich_formatter: %.2f ms | %d failed" % ((time.time() - t0) * 1000.0, len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(_self_test())
