# -*- coding: utf-8 -*-
"""Johnny Chess coach, Pass 5B: scannable, XSS-safe rich text for coach essays.

Text is HTML-escaped first; only our own tags are added afterwards.
"""
import html
import re
import time

CONCEPTS = [  # (pattern, css class, chip label)
    (r"forced mate|checkmate|\bmate\b", "danger", "checkmate"), (r"blunder", "danger", "blunder"),
    (r"double attack|\bforks?\b", "concept", "fork"), (r"\bpinned\b|\bpins?\b", "concept", "pin"),
    (r"skewers?", "concept", "skewer"), (r"discovered (?:check|attack|one)", "concept", "discovered attack"),
    (r"outposts?", "good", "outpost"), (r"passed pawns?|\bpassers?\b", "good", "passed pawn"),
    (r"sacrific\w*|qurbani", "good", "sacrifice"), (r"\btempo\b", "concept", "tempo"),
    (r"\bcastl\w*", "concept", "castling"), (r"back[ -]rank", "danger", "back rank"),
    (r"(?:seventh|7th|saatvi) rank", "good", "7th rank"), (r"open files?", "concept", "open file"),
    (r"weak squares?", "danger", "weak square"), (r"counterplay", "concept", "counterplay"),
    (r"simplif\w+", "concept", "simplification"), (r"\bluft\b|escape square", "good", "luft"),
    (r"\bopposition\b", "concept", "opposition"),
]
KEY_PHRASES = (  # most important first; one underline per string at most
    "only legal move", "majboori wala move", "which is checkmate", "jo checkmate hai", "cannot take", "can't take",
    "maar nahi sakte", "maar nahi sakta", "no recapture", "recapture ka koi option nahi", "recapture bhi nahi",
    "had to come first", "pehle safety chahiye", "safety first", "pehle king ki safety", "calculate every check",
    "har check calculate",
)
TOKEN = re.compile(
    r"(?<![A-Za-z0-9])(?P<num>\d{1,3}\.(?:\.\.)?\s?)?"
    r"(?P<san>O-O(?:-O)?|[KQRBN][a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?|[a-h]x[a-h][1-8](?:=[QRBN])?"
    r"|[a-h][1-8](?:=[QRBN])?)(?P<mark>[+#]?)(?![A-Za-z0-9])")
FILE = re.compile(r"(?<![A-Za-z0-9])([a-h])-file\b")
SQUARE_BEFORE = re.compile(r"\b(?:on|from|to|square|the|toward|covers?|of)\s$")
SQUARE_AFTER = re.compile(r"(?:\s(?:par|wala|wale|wali|square|pawn|ko|tak|se|diagonal)\b|-)")


def _move_link(match, safe, step_map):
    """(opening tag) for a move or a square mention."""
    san, mark = match.group("san"), match.group("mark")
    full = san + mark
    step = step_map.get(full, step_map.get(san))
    bare = re.match(r"[a-h][1-8]$", san) and not mark and not match.group("num")
    if bare and "Line:" not in safe[:match.start()]:
        if (SQUARE_BEFORE.search(safe[:match.start()]) or SQUARE_AFTER.match(safe[match.end():])
                or step is None):
            return '<a class="jc-link jc-sq-link" data-sq="%s">' % san
    extra = ""
    if isinstance(step, dict):
        extra = ' data-branch="%s" data-step-idx="%d"' % (html.escape(str(step["branch"])), int(step["idx"]))
    elif step is not None:
        extra = ' data-step-idx="%d"' % int(step)
    return '<a class="jc-link jc-move-link" data-san="%s"%s>' % (full, extra)


def format_rich_html(text, step_map=None, tone="neutral"):
    safe, spans = html.escape(text or "", quote=True), []

    def add(start, end, opening, closing):
        if all(end <= s or start >= e for s, e, _, _ in spans):
            spans.append((start, end, opening, closing))
            return True
        return False

    for m in TOKEN.finditer(safe):
        add(m.start(), m.end(), _move_link(m, safe, step_map or {}), "</a>")
    for m in FILE.finditer(safe):
        add(m.start(), m.end(), '<a class="jc-link jc-sq-link" data-file="%s">' % m.group(1), "</a>")
    weight = "warn" if tone in ("bad", "warning") else "tip"
    for phrase in KEY_PHRASES:
        m = re.search(re.escape(html.escape(phrase)), safe, re.I)
        if m and add(m.start(), m.end(), '<span class="jc-ul jc-ul-%s">' % weight, "</span>"):
            break
    marked = 0
    for pattern, css, _ in CONCEPTS:
        m = re.search(pattern, safe, re.I)
        if m and marked < 3 and add(m.start(), m.end(), '<mark class="jc-hl jc-hl-%s">' % css, "</mark>"):
            marked += 1
    out, last = [], 0
    for start, end, opening, closing in sorted(spans):
        out += [safe[last:start], opening, safe[start:end], closing]
        last = end
    return "".join(out + [safe[last:]])


def concept_chips(texts, limit=3):
    joined, found = " ".join(texts), []
    for pattern, css, chip in CONCEPTS:
        m = re.search(pattern, joined, re.I)
        if m:
            found.append((m.start(), chip, css))
    return [{"tag": chip, "class": css} for _, chip, css in sorted(found)[:limit]]


def format_essay_rich(essay):
    """Add intro_html, bullets_html, badge_chips and key_takeaway_html; plain fields stay as they are."""
    told = {}
    for branch in ("played", "best"):
        for step in essay.get(branch + "_steps") or []:
            for key in ("en", "hinglish"):
                if step.get(key):
                    told.setdefault(step[key], branch)

    def step_map(branch):
        found = {}
        for name in ("best" if branch == "played" else "played", branch):  # own branch wins
            for i, step in enumerate(essay.get(name + "_steps") or []):
                found[step["san"]] = {"branch": name, "idx": i}
        return found

    sections = []
    for section in essay.get("sections") or []:
        sec = dict(section)
        seen = [told[b] for b in sec["bullets"] if b in told]
        branch = sec.get("branch") or ("best" if seen.count("best") > seen.count("played") else "played")
        sec["intro_html"] = format_rich_html(sec["intro"], step_map(branch), sec["tone"])
        sec["bullets_html"] = [format_rich_html(b, step_map(told.get(b, branch)), sec["tone"])
                               for b in sec["bullets"]]
        sec["badge_chips"] = concept_chips([sec["intro"]] + sec["bullets"])
        sections.append(sec)
    out = dict(essay, sections=sections)
    take = essay.get("key_takeaway")
    out["key_takeaway_html"] = format_rich_html(take, step_map("played"), "good") if take else ""
    return out


def _self_test():
    fails = []

    def check(name, ok):
        print("%s %s" % ("OK  " if ok else "FAIL", name))
        if not ok:
            fails.append(name)

    start = time.time()
    evil = format_rich_html('<img src=x onerror=alert(1)> Rxc3 & "q"')
    check("XSS: tags and quotes are escaped", "<img" not in evil and "&lt;img" in evil and '"q"' not in evil)
    text = "Black answers with 12...Rxc3. The c-file opens and f4 becomes a weak square."
    out = format_rich_html(text, {"Rxc3": {"branch": "played", "idx": 1}}, "bad")
    check("move link with branch and step", 'data-san="Rxc3" data-branch="played" data-step-idx="1"' in out)
    check("file and square links", 'data-file="c"' in out and 'data-sq="f4"' in out)
    check("concept highlight", 'jc-hl-danger">weak square</mark>' in out)
    out = format_rich_html("This is forced: it is the only legal move. The king cannot take the pawn on f2.")
    check("one underline only", out.count("jc-ul ") == 1 and ">only legal move</span>" in out)
    out = format_rich_html("White plays e4. The pawn on e4 stays.", {"e4": 0})
    check("bare token: move vs square", 'data-san="e4" data-step-idx="0"' in out and 'data-sq="e4"' in out)
    essay = {"played_steps": [{"san": "g4", "en": "White plays g4."}], "best_steps": [{"san": "Kb1", "en": "White plays Kb1."}],
             "key_takeaway": "Safety first.", "sections": [
                 {"title": "Better", "intro": "Look at Kb1.", "bullets": ["White plays Kb1."], "tone": "good"}]}
    rich = format_essay_rich(essay)
    sec = rich["sections"][0]
    check("essay: best branch linked, plain fields intact",
          'data-branch="best"' in sec["intro_html"] and sec["intro"] == "Look at Kb1."
          and sec["bullets"] == ["White plays Kb1."] and "jc-ul" in rich["key_takeaway_html"])
    print("%.1f ms, %d failed" % ((time.time() - start) * 1000, len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(_self_test())
