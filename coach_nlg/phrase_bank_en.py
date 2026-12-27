# -*- coding: utf-8 -*-
"""Johnny Chess coach, Pass 3: English phrase bank and essay composer.

compose(plan, fen) turns archetypes.build_plan() output into essay sections, a tip and a
narrated walkthrough. Board claims are computed here or taken from the plan.
"""
import re
import time
import zlib

import chess

from coach_nlg import archetypes as ar
from coach_nlg import board_evaluator as be

N, side = be.N, ar.side

GOOD = {"forced_mate_found", "brilliant_sacrifice", "critical_defensive_save", "opening_book_plan",
        "positional_upgrade", "endgame_technique", "solid_plan"}

HEADLINES = {
    "forced_mate_found": "Forced mate", "missed_checkmate": "Checkmate was there",
    "allowed_checkmate": "This allows mate", "hanging_piece_blunder": "Material left hanging",
    "tactical_blunder": "Walking into a tactic", "missed_tactic": "A tactic slipped by",
    "brilliant_sacrifice": "A real sacrifice", "prophylaxis_king_safety": "Safety first",
    "critical_defensive_save": "Great ! The only move", "opening_mistake": "Opening slip",
    "opening_book_plan": "A sound opening plan", "positional_upgrade": "A positional gain",
    "positional_mistake": "A positional slip", "endgame_technique": "Endgame technique",
    "endgame_blunder": "Endgame mistake", "solid_plan": "A solid move",
}

OPENERS = {
"forced_mate_found": """
The game is decided: {p} leads to checkmate by force.
Look at {opp}'s king after {p}. There is no way out any more.
{p}! Once you see the whole pattern, nothing else needs calculating.
This is what all the earlier pressure was for. {p} forces mate.
Can {opp} run, block or capture? After {p}, none of the three works in time.
With {p}, {mover} stops playing for an advantage and simply finishes.
Every defence fails in the end: {p} has the mating net closed.
Notice how little material matters now. {p} is about the king, and only the king.
A clean finish. {p} starts threats that cannot all be met.
Strong players slow down here, count the escape squares, and then play {p}.""",
"missed_checkmate": """
There was a forced mate on the board, and it began with {b}.
Stop the clock for a moment: {b} would have decided the game.
{p} was played, but {b} would have finished the job.
Did you look at every check? {b} was the move that leads to mate.
The king was ready to fall. {b} was the push it needed.
An advantage is nice; checkmate is final. {b} offered the second.
This choice cost something real: {b} forced mate, {p} does not.
Before {p}, the position was asking one question: is there a mate? Yes, with {b}.
A rare chance passed by. {b} was mating.
Replay this one slowly, because {b} starts a sequence {opp} could not have stopped.""",
"allowed_checkmate": """
{p} allows checkmate. Nothing else in the position matters now.
Danger: after {p}, {opp} has a forced path to your king.
Before {p} there was still a defence. After it, there is a mate.
{p} looks like a normal move, but it forgets the king completely.
Ask what {opp} can do with checks. After {p}, the answer ends the game.
The problem with {p} is not material. It is the king.
One move of neglect is enough: {p} lets the attack land.
{opp} does not need to be creative here. {p} hands over the mate.
Look at the escape squares around your king, then at {p}. Something vital was left undone.
This is the kind of mistake no advantage can repair: {p} permits mate.""",
"hanging_piece_blunder": """
{p} leaves something that can simply be taken.
Count before you move: after {p}, {opp} has a capture that wins material at once.
No deep tactic is needed to punish {p}. A plain capture does it.
The idea behind {p} may be fine, but a piece is left without enough cover.
Ask one question after {p}: what can {opp} take? The answer hurts.
{p} puts material where it cannot be held.
Something was overlooked: {p} allows a capture that costs real material.
One unit is now left to fend for itself after {p}.
This is the most common way games slip away, and {p} is an example.
{opp} gets an easy choice after {p}: take the material.""",
"tactical_blunder": """
{p} walks into a tactic.
The move looks natural, yet {p} gives {opp} a forcing reply.
Watch the geometry: {p} lines things up the way {opp} would like.
After {p}, the initiative belongs entirely to {opp}.
There is a trap in this position, and {p} steps into it.
Check {opp}'s forcing moves before playing {p}; one of them wins.
{p} opens a tactical door.
The trouble with {p} only shows one move later.
A single forcing sequence refutes {p}.
Here calculation beats intuition: {p} fails to a concrete reply.""",
"missed_tactic": """
You had a tactical chance, and it was {b}.
{p} was played, but {b} would have asked {opp} a much harder question.
The pieces were arranged for a strike. {b} was the strike.
Look again before moving: {b} wins something that {p} leaves alone.
Chances like {b} do not wait; after {p} the moment has passed.
Checks, captures, threats: running through that list would have found {b}.
The best way to punish {opp} here was {b}, not {p}.
{b} turns a playable position into a profitable one. {p} does not.
There was more in the position than {p} suggests.
Set this one up on the board again and find why {b} works.""",
"brilliant_sacrifice": """
{p} gives up material on purpose, and the engine approves.
Do not count the pieces yet. {p} is about what happens afterwards.
A bold decision: {p} trades material for something the engine values more.
Most players would reject {p} at first sight. That is what makes it worth studying.
{p}! The material goes, but {opp} has to deal with the consequences.
Here the value of a piece is measured by what it opens up.
With {p}, {mover} chooses compensation over material.
The offer is real: {opp} can take, and the line shows why that is fine for you.
{p} changes the question from who has more to who moves first.
This is attacking chess: {p} spends material and keeps {opp} reacting.""",
"prophylaxis_king_safety": """
{p} is quiet and very strong: it looks after safety first.
Before anything ambitious, {mover} tidies up with {p}.
{p} answers a threat that has not been made yet.
Not every good move attacks. {p} limits {opp}'s ideas before they start.
Think of {p} as insurance: a small cost for a lot of protection.
Experienced players love moves like {p}, which make everything else easier.
{p} asks nothing of {opp}, but it takes something away.
The attack can wait one turn. {p} gives it a safe base.
A calm move in a sharp position: {p} deals with safety while there is still time.
Look at what {opp} wanted to do, and then at what {p} does to that plan.""",
"prophylaxis_missed": """
The position asked for a safety move first, and that was {b}.
{p} is ambitious, but {b} had to come first.
Before starting your own play, look after the king: {b}.
{p} leaves {opp}'s ideas alive. {b} would have dealt with them.
Patience was worth more than speed here: {b}, and only then your plan.
The better order was to secure the king with {b} and attack afterwards.
{p} spends a turn on your plan while {opp}'s plan still works.
Ask what {opp} is preparing. {b} answers that; {p} does not.
A strong player would pause and play {b} before committing to anything.
The difference between {p} and {b} is not energy; it is safety.""",
"critical_defensive_save": """
Great move. {p} is the one that keeps what {mover} has.
Only one door was open, and {p} walks through it.
Under pressure, {mover} finds {p}. The alternatives are much worse.
{p} had to be found: there was no comfortable second choice.
Precision when it counts: {p} keeps everything that could have been lost.
Many moves look reasonable here, but only {p} survives calculation.
This is a moment to be proud of. {p} meets the demands of the position exactly.
The margin for error was tiny, and {p} stays inside it.
{opp} was hoping for anything else. {p} denies that.
Calm calculation pays: {p} is clearly ahead of every alternative.""",
"opening_mistake": """
{p} falls short of what the opening asks for.
In the first moves every turn should count, and {p} does not count enough.
The opening is a race to be ready, and {p} loses ground in it.
{p} is tempting, but sound development matters more.
Look at your sleeping pieces before choosing a move like {p}.
Nothing terrible needs to happen at once, yet {p} gives {opp} an easier game.
Set {p} beside {b}: one helps your whole position more than the other.
Early on, time is a resource, and {p} spends it poorly.
The centre, development and the king come first; {p} does too little for them.
{p} starts the adventure before the preparations are done.""",
"opening_book_plan": """
{p} is a healthy opening move with a clear purpose.
{mover} follows sound opening principles with {p}.
This is how a good game starts: {p} claims its share of the board.
{p} belongs to well-trodden paths, and for good reason.
Nothing fancy, just purposeful: {p} gets the position ready.
With {p} the plan is simple: bring pieces out and keep the king safe.
{p} is the kind of move you can play with confidence.
Opening moves like {p} are about future options, not instant gains.
{p} keeps the balance and gives your pieces room.
A principled choice: {p}, and the middlegame can wait until everyone is ready.""",
"positional_upgrade": """
{p} improves the position without any fireworks.
Good positions are built move by move, and {p} adds a solid brick.
With {p}, part of your army moves from watching to working.
{p} looks modest, but it changes what {mover}'s pieces can do.
When there is no tactic, improve something. {p} does exactly that.
{p} is a quiet gain that can keep paying for many moves.
Notice the long-term value of {p}.
The engine likes {p} because it makes the position easier to play.
{p} gives {opp} something new to think about.
This is positional chess at its clearest: {p} finds better work for your forces.""",
"positional_mistake": """
{p} gives away part of the position.
The damage from {p} is gradual, which makes it easy to miss.
The cost of {p} may not show at once, but it makes life harder.
A better square and a better plan were available than {p}.
Ask what {p} improves. The honest answer is: not enough.
{p} hands {opp} the more comfortable game.
Small concessions add up, and {p} is one of them.
Set {p} beside {b} and the difference in quality shows.
The position wanted a different kind of move from {p}.
{p} is legal and natural-looking, yet the evaluation drops.""",
"endgame_technique": """
{p} is good endgame technique.
With few pieces left every tempo counts, and {p} uses this one well.
{p} follows the right method for this kind of ending.
Endgames reward exactness, and {p} is exact.
Notice how {p} gets more out of the few pieces that are left.
The task is simple to state and hard to do. {p} does it.
{p} brings {mover} one step closer to the goal.
In the endgame activity is everything, and {p} respects that.
No rush, no waste: {p} is the efficient move.
Study {p}: patterns like this return in many endings.""",
"endgame_blunder": """
{p} spoils the endgame.
With so few pieces one slow move decides a lot, and {p} is such a move.
The method was available, but {p} steps off it.
Endgames forgive very little, and {p} is not forgiven.
Count the tempi: {p} falls behind.
{p} gives {opp} exactly the time that was needed.
The difference between {p} and {b} is the difference between control and hope.
A natural move and a costly one: {p} changes the outlook.
Before {p} the ending was in better shape. Afterwards it is much harder.
The position needed precise handling, and {p} misses it.""",
"solid_plan": """
{p} is a sound, sensible move.
{p} keeps everything in order and waits for a better moment to act.
Nothing dramatic here: {p} maintains the position.
A useful move. {p} gets on with the job.
{p} does its work without taking risks.
Good chess is often quiet, as {p} shows.
With {p}, {mover} stays flexible.
{p} keeps the balance of the position intact.
The engine is comfortable with {p}.
A reasonable step: {p}, and the plans can develop from here.""",
}

REPLY = """{opp}'s answer is {r}.
Now comes the problem: {r}.
The reply to respect is {r}.
{opp} can punish this with {r}.
Watch what {r} does.
This is where {r} enters.
{r} is the move that tests your idea."""
BETTER = """{b} was the move to find.
Compare that with {b}.
The engine prefers {b}.
Now picture {b} instead.
The stronger choice was {b}.
Here is what {b} achieves."""
NEAR = """{b} is a shade more accurate, though your move is close.
The engine leans slightly to {b}; the gap is small.
{b} was also very good, and marginally preferred."""
CONTINUE = """This is how play can continue.
Here is the idea carried forward.
Follow the line to see the point.
The plan unfolds like this.
Watch the next few moves.
The engine expects the game to go like this."""
EVAL = """The engine score goes from {before} to {after}, counted from White's side.
From White's point of view the evaluation moves from {before} to {after}.
In numbers (White's view): {before} with the best move, {after} after {p}.
The verdict shifts from {before} to {after}, as White sees it.
White-side score: {before} was available, {after} is what remains."""
GOOD_EVAL = """The engine score is {after} from White's side.
From White's point of view the position is {after}.
The evaluation holds at {after} (White's view)."""

LESSON_TEXT = {
    "mate_pattern": "Know your mating patterns|When the enemy king has few squares, look for the check that takes the last one.",
    "checks_first": "Checks come first|Before any other idea, calculate every check. One of them may be mate.",
    "back_rank": "Mind the back rank|A king boxed in by its own pawns needs an escape square or a guard on the first rank.",
    "king_escape": "Give the king a way out|Count your king's free squares whenever heavy pieces are still on the board.",
    "count_defenders": "Count before you commit|Add up attackers and defenders on a square before moving there.",
    "loose_piece": "Loose pieces drop off|A piece with no defender is a target. Check for them after every move.",
    "fork_alert": "Watch for double attacks|Look for squares from which one enemy unit could hit two of yours.",
    "pin_alert": "Respect the pin|A piece that shields something bigger cannot move freely, so do not rely on it.",
    "skewer_alert": "Do not line them up|A king or queen on the same line as another piece invites a skewer.",
    "discovered_alert": "Look behind the piece|When an enemy piece moves, ask which line it has just opened.",
    "use_fork": "Hit two things at once|Look for one move that makes two threats; only one can be answered.",
    "use_pin": "Use the pin|A pinned piece is a poor defender: attack it again or attack what it guards.",
    "use_skewer": "Strike through the front piece|When two enemy pieces share a line, make the front one move.",
    "use_discovery": "Unleash the piece behind|Moving one piece can reveal another's attack and give two threats at once.",
    "win_material": "Take what is safely offered|Check every capture. Free material is often there for one move only.",
    "sacrifice_for_attack": "Activity can outweigh material|Give material only when the follow-up is concrete and calculated.",
    "only_move": "Slow down in critical moments|When one move is far better than the rest, calculate every candidate to find it.",
    "king_off_open_file": "Step off the open file|Before attacking, move your king out of the path of enemy rooks and queen.",
    "diagonal_safety": "Leave the danger diagonal|A bishop or queen aimed at your king matters even before the line opens.",
    "luft_prophylaxis": "Make luft in time|One small pawn move can remove back-rank worries later.",
    "stop_counterplay": "Stop their idea first|Ask what your opponent wants, and prevent it if that costs little.",
    "queen_not_early": "Keep the queen back for now|An early queen gets chased, and each chase hands your opponent a free move.",
    "one_piece_once": "New piece, not the same one|In the opening, bring out a fresh piece unless a tactic says otherwise.",
    "castle_early": "Castle before it opens|A king in the centre becomes a target once files open.",
    "develop_before_attack": "Develop, then attack|An attack with half your army usually runs out of steam.",
    "control_center": "Fight for the centre|Pieces and pawns in the centre control more of the board.",
    "outpost": "Find an outpost|A knight on a square no pawn can attack is worth more than usual.",
    "rook_seventh": "The seventh rank|A rook there attacks pawns and keeps the king confined.",
    "rook_open_file": "Rooks love open files|Put a rook where no pawn of yours blocks its path.",
    "bishop_pair": "Value two bishops|Together they cover both colours, so think before exchanging one.",
    "push_passer": "Passed pawns advance|A passed pawn ties down the enemy, more so with support behind it.",
    "pawn_weakness": "Pawns cannot go back|A pawn move or recapture can leave a weakness for the whole game.",
    "king_shelter": "Keep the shelter|The pawns in front of your king are its walls; move them only for a reason.",
    "square_rule": "The rule of the square|If the defending king cannot step into the pawn's square, the pawn queens.",
    "rook_behind_passer": "Rooks behind passers|Behind the pawn, a rook gains space with every step the pawn takes.",
    "king_active": "Wake up the king|With few pieces left the king is a fighting piece, so bring it forward.",
    "opposition": "Take the opposition|In king and pawn endings, making the other king give way wins ground.",
}

LEADS = ("{who} plays {san}.", "{who} answers with {san}.", "{who} continues with {san}.",
         "Then comes {san} from {who}.", "{who} follows up with {san}.", "Now {who} chooses {san}.")


# ----------------------------------------------------------- move narration
def _name(board, square):
    return "%s on %s" % (chess.piece_name(board.piece_type_at(square)), N(square))


def _evasion(board, move):
    c = board.turn
    king = board.king(c)
    checkers = list(board.attackers(not c, king))
    if move.from_square == king:
        how = "gets the king out of check"
    else:
        how = "removes the checking piece" if move.to_square in checkers else "blocks the check"
    if len(list(board.legal_moves)) == 1:
        text = "This is forced: it is the only legal move, and it %s." % how
    else:
        text = "%s is in check and must respond; this %s." % (side(c), how)
    first = checkers[0]
    if move.from_square == king and move.to_square != first and chess.square_distance(king, first) == 1:
        guards = list(board.attackers(not c, first))
        if guards:
            text += " The king cannot take the %s, because the %s protects it." % (
                _name(board, first), _name(board, guards[0]))
    return text


def _structure(board, after, mover):
    notes = []
    for color in (not mover, mover):
        s0, s1 = be.pawn_structure(board, color), be.pawn_structure(after, color)
        who = side(color)
        fresh = {k: sorted(set(s1[k]) - set(s0[k])) for k in ("passed", "doubled", "isolated")}
        grew = {k: len(s1[k]) > len(s0[k]) and fresh[k] for k in fresh}
        if grew["passed"]:
            square = fresh["passed"][0]
            left = 7 - be.rel(chess.SQUARE_NAMES.index(square), color)
            notes.append("%s now has a passed pawn on %s, %d step%s from queening."
                         % (who, square, left, "" if left == 1 else "s"))
        if grew["doubled"]:
            notes.append("%s is left with doubled pawns on the %s-file." % (who, fresh["doubled"][0][0]))
        if grew["isolated"]:
            notes.append("The %s pawn on %s becomes isolated, with no neighbouring pawn to support it."
                         % (who, fresh["isolated"][0]))
        if be.pcs(after, not color, chess.ROOK, chess.QUEEN):
            for f in be.files_around(after.king(color)):
                if be.file_state(board, f, color) == "closed" and be.file_state(after, f, color) != "closed":
                    notes.append("The %s king loses its pawn cover on the %s-file." % (who, "abcdefgh"[f]))
    return notes


def _weak(b, c):
    """Central squares in c's own half that no pawn of c can ever guard again."""
    squares = ((r if c else 7 - r) * 8 + f for r in (2, 3) for f in range(2, 6))
    return [q for q in squares if b.piece_type_at(q) != chess.PAWN and not be.pawn_can_hit(b, q, c)]


def _blocked(b, square, c):
    pawns = list(b.pieces(chess.PAWN, c))
    same = sum(be.shade(x) == be.shade(square) for x in pawns)
    return same >= 4 and 2 * same > len(pawns)


def why(board, move, fallback=True):
    """Reasons a move matters, most important first."""
    c, frm, to = board.turn, move.from_square, move.to_square
    after = be.after_move(board, move)
    piece = board.piece_type_at(frm)
    pname = chess.piece_name(piece)
    if after.is_checkmate():
        return ["That is checkmate: the king on %s is attacked and has no escape, block or capture."
                % N(after.king(not c))]
    out = [_evasion(board, move)] if board.is_check() else []
    victim = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(to)
    if victim:
        back = any(m.to_square == to for m in after.legal_moves)
        out.append("It takes the %s on %s, %s." % (chess.piece_name(victim), N(to),
                   "and %s can recapture" % side(not c) if back else "and there is no recapture"))
    if board.is_castling(move):
        out.append("Castling tucks the king away and brings a rook into play.")
    if move.promotion:
        out.append("The pawn becomes a %s." % chess.piece_name(move.promotion))
    g = ar.geometry(board, move)
    direct = [a for a in g["attacks"] if a["from"] == N(to)]
    if piece == chess.KING:  # a king cannot "attack" a defended piece
        direct = [a for a in direct if not after.is_attacked_by(not c, chess.SQUARE_NAMES.index(a["square"]))]
    if after.is_check():
        n = len(list(after.legal_moves))
        out.append("It is check, and %s has %s." % (side(not c), "only one legal reply" if n == 1
                                                    else "%d legal replies" % n))
        if to not in after.attackers(c, after.king(not c)):
            out.append("The check is a discovered one, from the piece behind.")
    if "fork" in g["tags"]:
        names = ["%s on %s" % (a["target"], a["square"]) for a in direct]
        out.append("It is a double attack, hitting the %s at the same time." % " and the ".join(names[:2]))
    else:
        for a in [x for x in direct if x["target"] != "king"][:1]:
            out.append("It attacks the %s on %s." % (a["target"], a["square"]))
    for arrow in g["arrows"]:
        if arrow["kind"] in ("pin", "skewer"):
            out.append("It creates a %s along the line to %s." % (arrow["kind"], arrow["to"]))
    for a in [x for x in g["attacks"] if x["from"] != N(to)][:1]:
        out.append("It uncovers the %s on %s, which now hits the %s on %s."
                   % (a["piece"], a["from"], a["target"], a["square"]))
    if not after.is_check():
        passed_turn = be.after_move(after, chess.Move.null())
        mates = [x for x in be.immediate_threats(passed_turn) if x.endswith("#")]
        if mates:
            out.append("It threatens %s, which would be checkmate." % mates[0])
    out += _structure(board, after, c)
    if piece == chess.PAWN and be.non_pawn_material(board) > 13:
        had = _weak(board, c)
        holes = [q for q in _weak(after, c) if q not in had]
        if holes:
            out.append("%s becomes a weak square: no %s pawn can guard it again." % (N(holes[0]), side(c)))
    if piece == chess.PAWN:
        for x in after.pieces(chess.BISHOP, c):
            if abs((x & 7) - (to & 7)) <= 2 and _blocked(after, x, c) and not _blocked(board, x, c):
                out.append("The %s bishop on %s is now hemmed in by its own pawns." % (side(c), N(x)))
    if (piece == chess.PAWN and not victim and N(to) in be.pawn_structure(after, c)["passed"]
            and not any("queening" in x for x in out)):
        left = 7 - be.rel(to, c)
        out.append("This is a passed pawn, now %d step%s from queening." % (left, "" if left == 1 else "s"))
    if piece == chess.KING:
        for name in be.pawn_structure(after, not c)["passed"]:
            pawn = chess.SQUARE_NAMES.index(name)
            if be.rel(pawn, not c) >= 4 and to in be.ray(pawn, 0, -1 if c else 1):
                out.append("It puts the king in the path of the pawn on %s." % name)
        heavy = be.file_pressure(board, c)
        if heavy is not None and be.file_pressure(after, c) is None:
            out.append("It steps off the %s-file, away from the %s." % (N(frm)[0], _name(board, heavy)))
        elif not board.is_check() and be.non_pawn_material(board) <= 13 and be.center_distance(to) < be.center_distance(frm):
            out.append("The king walks toward the centre, where it belongs in an endgame.")
    elif piece != chess.PAWN and not victim and board.is_attacked_by(not c, frm):
        out.append("It moves the attacked %s out of danger." % pname)
    target = board.king(not c)
    if (piece == chess.PAWN and be.non_pawn_material(board) > 13 and (target & 7) not in (3, 4)
            and abs((to & 7) - (target & 7)) <= 1 and be.rel(to, c) >= 3):
        out.append("It drives a pawn at the %s king on %s." % (side(not c), N(target)))
    old = board.attacks(frm)
    for t in sorted(after.attacks(to)):
        if (after.color_at(t) == c and t not in old and after.piece_type_at(t) != chess.KING
                and after.is_attacked_by(not c, t)):
            out.append("It adds protection to the %s, which is under attack." % _name(after, t))
            break
    if piece in (chess.KNIGHT, chess.BISHOP) and be.rel(frm, c) == 0:
        out.append("It develops the %s into the game." % pname)
    if piece == chess.KNIGHT and be.is_outpost(after, to, c):
        out.append("On %s the knight has an outpost that no pawn can attack." % N(to))
    if piece == chess.ROOK and (frm & 7) != (to & 7) and be.file_state(after, to & 7, c) != "closed":
        out.append("The rook takes over the %s-file." % N(to)[0])
    if piece == chess.ROOK and be.rel(to, c) == 6:
        out.append("On the seventh rank the rook attacks pawns from the side.")
    if piece == chess.PAWN and (to & 7) in (0, 1, 6, 7) and ((board.king(c) & 7) in (0, 1, 6, 7)) and not be.king_safety(board, c)["luft"] and be.king_safety(after, c)["luft"]:
        out.append("It gives the king an escape square.")
    if piece == chess.PAWN and to in be.CORE:
        out.append("It stakes a claim in the centre.")
    if not out and fallback:
        if piece == chess.PAWN:
            held = [N(x) for x in sorted(after.attacks(to)) if after.color_at(x) != c]
            out.append("It takes %s away from %s's pieces." % (" and ".join(held), side(not c)) if held
                       else "It advances the pawn to %s." % N(to))
        else:
            helps = [x for x in sorted(after.attacks(to)) if after.color_at(x) == c and x not in old]
            seen = [N(x) for x in sorted(after.attacks(to)) if after.color_at(x) != c][:3]
            if helps:
                out.append("The %s now supports the %s." % (pname, _name(after, helps[0])))
            else:
                out.append("From %s the %s covers %s." % (N(to), pname, ", ".join(seen)) if seen
                           else "The %s regroups on %s." % (pname, N(to)))
    return out


def narrate(board, move, index):
    lead = LEADS[index % len(LEADS)].format(who=side(board.turn), san=board.san(move))
    return " ".join([lead] + why(board, move)[:3])


# ----------------------------------------------------------------- composer
def _verdict(v):
    if v.endswith("_mates"):
        return "%s has a forced mate." % v.split("_")[0].title()
    if v == "equal":
        return "The position is about equal."
    who, rest = v.split("_", 1)
    return "%s is %s." % (who.title(), rest.replace("_", " "))


def _context(s, good):
    if s["hung"] and not good:
        return "Here the %s on %s is the loose one." % (s["hung"][0]["piece"], s["hung"][0]["square"])
    if s["left_files"]:
        return "Here the danger ran down the %s-file from %s." % tuple(s["left_files"][0])
    att = s["played_attacks"] if good else s["reply_attacks"]
    if len(att) < 2 and not good:
        att = s["best_attacks"]
    if len(att) >= 2:
        return "Here one move hits the %s on %s and the %s on %s." % (
            att[0]["target"], att[0]["square"], att[1]["target"], att[1]["square"])
    if s["tempo_on_queen"]:
        return "Here %s would hit the queen and gain time." % s["tempo_on_queen"][0]
    return ""


def compose(plan, fen):
    """Essay sections, tip and narrated steps for one decision plan."""
    board = chess.Board(fen)
    s, es, ms = plan["primary_fact_slots"], plan["eval_summary"], plan["material_summary"]
    arch = plan["archetype"]
    good = arch in GOOD or (arch == "prophylaxis_king_safety" and plan["tone"] == "praise")
    p, b, opp, mover = s["played_san"], s["best_san"], s["opponent"], s["mover"]
    words = {"p": p, "b": b, "r": s["reply_san"] or "", "mover": mover, "opp": opp,
             "before": es["before"], "after": es["after"]}

    def pick(bank, salt):
        lines = bank.strip().split("\n")
        return lines[(board.ply() + zlib.crc32(salt.encode("utf-8"))) % len(lines)].format(**words)

    def walk(steps):
        now, out = board.copy(stack=False), []
        for i, step in enumerate(steps):
            move = chess.Move.from_uci(step["uci"])
            out.append(dict(step, en=narrate(now, move, i)))
            now.push(move)
        return out

    raw = plan["step_visuals"]
    played = walk(raw["played_steps"])
    same_line = [x["uci"] for x in raw["played_steps"]] == [x["uci"] for x in raw["best_steps"]]
    best = [dict(x) for x in played] if same_line else walk(raw["best_steps"])
    move = chess.Move.from_uci(played[0]["uci"])

    reply = chess.Move.from_uci(played[1]["uci"]) if len(played) > 1 else None
    extra = []
    if not good and reply and p != b:
        ideal = chess.Move.from_uci(best[0]["uci"])
        after_p, after_b, sq = be.after_move(board, move), be.after_move(board, ideal), reply.to_square
        if not after_p.is_capture(reply) and len(after_b.attackers(board.turn, sq)) > len(after_p.attackers(board.turn, sq)):
            extra.append("%s covers %s, the square %s wants." % (b, N(sq), s["reply_san"]))
    for file_, square in s["left_files"]:
        extra.append("%s takes the king off the %s-file, where the %s was aiming."
                     % (b, file_, _name(board, chess.SQUARE_NAMES.index(square))))
    for square, diagonal in s["left_diagonals"]:
        extra.append("%s also leaves the %s diagonal watched from %s." % (b, diagonal, square))
    safety = arch in ("prophylaxis_king_safety", "critical_defensive_save")
    if safety and s["new_defenders"]:
        extra.append("%s adds a defender to %s." % (b, ", ".join(s["new_defenders"])))
    if safety and s["denied_squares"]:
        extra.append("%s guards against %s." % (b, ", ".join(s["denied_squares"][:3])))

    sections = []

    def section(title, intro, bullets, tone):
        sections.append({"title": title, "intro": intro, "bullets": bullets, "tone": tone})

    if good:
        mine = why(board, move)[:3]
    else:
        mine, me = [], board.turn
        after = be.after_move(board, move)
        if reply:
            then = be.after_move(after, reply)
            hits = ["%s on %s" % (x["target"], x["square"]) for x in s["reply_attacks"]]
            if then.is_checkmate():
                mine.append("It allows %s, which is checkmate." % s["reply_san"])
            elif after.is_capture(reply) and after.piece_type_at(reply.to_square):
                back = any(m.to_square == reply.to_square for m in then.legal_moves)
                mine.append("It allows %s, which takes the %s%s." % (s["reply_san"], _name(after, reply.to_square),
                            "" if back else ", and there is no recapture"))
            elif hits:
                mine.append("It allows %s, which hits the %s." % (s["reply_san"], " and the ".join(hits[:2])))
        heavy = be.file_pressure(after, me)
        if heavy is not None:
            mine.append("The %s king on %s is still on the %s-file, where the %s is aiming."
                        % (mover, N(after.king(me)), N(after.king(me))[0], _name(after, heavy)))
        if arch != "hanging_piece_blunder":  # side benefits are noise when material drops
            mine += why(board, move, fallback=False)[:2]
    if arch == "opening_mistake" and s["tempo_on_queen"]:
        mine.append("The queen can now be attacked with gain of time by %s." % " or ".join(s["tempo_on_queen"][:3]))
    key = "prophylaxis_missed" if arch == "prophylaxis_king_safety" and not good else arch
    section("The move: %s" % p, pick(OPENERS[key], key), mine + (extra if good and p == b else []),
            "good" if good else "bad")
    if not good:
        if len(played) > 1:
            section("%s's reply" % opp, pick(REPLY, "reply"), [x["en"] for x in played[1:4]], "warning")
        if p != b:
            section("Better: %s" % b, pick(BETTER, "better"), extra + [x["en"] for x in best[:3]], "good")
    elif p != b:
        section("The engine's choice: %s" % b, pick(NEAR, "near"), extra + [x["en"] for x in best[:2]], "neutral")
    elif len(best) > 1:
        section("Where it leads", pick(CONTINUE, "continue"), [x["en"] for x in best[1:5]], "neutral")

    mate = "#" in es["after"] or "#" in es["before"]
    if mate:
        intro = "The engine sees a forced mate (%s, White's view)." % (es["after"] if "#" in es["after"] else es["before"])
    else:
        intro = pick(GOOD_EVAL if good else EVAL, "eval")
    notes = [_verdict(es["verdict_after"])]
    if not good and not mate and es["loss_pawns"] >= 0.6:
        notes.append("The swing is worth about %.1f pawns." % es["loss_pawns"])
    down, up = ms["played_line_change"], ms["best_line_change"]
    if good and down < 0:
        notes.append("In this line %s is %d point%s of material down for now." % (mover, -down, "" if down == -1 else "s"))
    elif down < 0:
        notes.append("%s comes out %d point%s of material ahead after %s." % (opp, -down, "" if down == -1 else "s", p))
    elif up > 0:
        notes.append("The line with %s leaves %s %d point%s of material up." % (b, mover, up, "" if up == 1 else "s"))
    elif not good and not mate:
        notes.append("No material is lost in these lines; the price is in the position.")
    if good and es["only_move"] and es["second_best"]:
        notes.append("Nothing else was close: the second-best move scores %s." % es["second_best"])
    if s["sacrificed_points"] and down >= 0:
        notes.append("The investment is about %d points of material." % s["sacrificed_points"])
    section("The bottom line", intro, notes, "neutral")

    lesson = plan["lesson_key"]
    title = take = None
    if lesson:
        title, take = LESSON_TEXT[lesson].split("|")
        take = " ".join(filter(None, (take, _context(s, good))))
    return {"headline": HEADLINES[arch], "tip_title": title, "key_takeaway": take,
            "sections": sections, "played_steps": played, "best_steps": best}


# ---------------------------------------------------------------- self-test
def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            if k != "fen_after":
                yield from _strings(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _strings(v)


def _show(title, out):
    print("\n=== %s ===\n%s" % (title, out["headline"]))
    for sec in out["sections"]:
        print("\n[%s] %s" % (sec["title"], sec["intro"]))
        for line in sec["bullets"]:
            print("  - " + line)
    if out["tip_title"]:
        print("\nTIP - %s: %s" % (out["tip_title"], out["key_takeaway"]))


def _self_test():
    import contextlib
    import io
    plans, real = [], ar.build_plan

    def record(fen, *args, **kw):
        plan = real(fen, *args, **kw)
        plans.append((fen, plan))
        return plan

    ar.build_plan = record  # reuse the 16 positions of the Pass 2 test
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            ar._self_test()
    finally:
        ar.build_plan = real
    queen = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"
    forced = "5rk1/6pp/8/8/8/5p2/6PP/6KR b - - 0 40"
    plans.append((queen, real(queen, "d8g5", ["b8c6", "f1b5"], ["f3g5"], cp_best=-20, cp_played=-800)))
    plans.append((forced, real(forced, "f3f2", ["f3f2", "g1f1", "f8e8"], cp_best=600)))

    fails, times, essays = [], [], {}

    def check(name, ok):
        print("%s %s" % ("OK  " if ok else "FAIL", name))
        if not ok:
            fails.append(name)

    for i, (fen, plan) in enumerate(plans):
        start = time.time()
        out = compose(plan, fen)
        times.append((time.time() - start) * 1000)
        essays[i] = out
        bad = [x for x in _strings(out) if re.search(r"\{\w*\}|%[sd]|better square", x)]
        if bad or not all(st["en"] for st in out["played_steps"] + out["best_steps"]):
            check("essay %s %s" % (plan["archetype"], bad[:1]), False)
    check("%d essays composed, no broken placeholders" % len(essays), not fails and len(essays) == len(plans))
    check("16 archetypes, each with 10+ different openers",
          {pl["archetype"] for _, pl in plans} == set(ar.TONES) and set(ar.TONES) <= set(OPENERS)
          and all(len(set(v.strip().split("\n"))) >= 10 for v in OPENERS.values()))
    fen0, plan0 = plans[0]
    ok = set(LESSON_TEXT) == set(ar.LESSONS)
    for key in ar.LESSONS:
        out = compose(dict(plan0, lesson_key=key), fen0)
        ok = ok and bool(out["tip_title"] and out["key_takeaway"]) and not any(
            re.search(r"\{\w*\}", x) for x in _strings(out))
    check("all %d lesson keys have a tip and takeaway" % len(ar.LESSONS), ok)
    check("no lesson means no filler", compose(dict(plan0, lesson_key=None), fen0)["key_takeaway"] is None)
    later = " ".join(fen0.split()[:5] + [str(int(fen0.split()[5]) + 1)])
    check("next move gets a different opener",
          compose(plan0, fen0)["sections"][0]["intro"] != compose(plan0, later)["sections"][0]["intro"])

    def index(arch):
        return next(i for i, (_, pl) in enumerate(plans) if pl["archetype"] == arch)

    kb1, hang, last = index("prophylaxis_king_safety"), len(plans) - 2, len(plans) - 1
    every = [x for out in essays.values() for x in _strings(out)]
    check("no shallow filler lines", not any(re.search(r"keeps watch|position intact|to a better", x) for x in every))
    check("Kb1 essay says g4 allows Rxc3", any("allows Rxc3" in x for x in _strings(essays[kb1])))
    check("fork essay says why Qd2 is better", any("Qd2 covers c2" in x for x in _strings(essays[index("tactical_blunder")])))
    check("Kf1 is explained as blocking the pawn", "path of the pawn on f2" in essays[last]["best_steps"][1]["en"])
    check("Kb1 essay names the weak square g4 leaves", any("f4 becomes a weak square" in x for x in _strings(essays[kb1])))
    check("Kb1 essay explains the c-file", any("c-file" in x for x in _strings(essays[kb1])))
    check("hanging queen essay names the queen",
          plans[hang][1]["archetype"] == "hanging_piece_blunder" and any("queen on g5" in x for x in _strings(essays[hang])))
    reply = essays[last]["best_steps"][1]["en"]
    check("Kf1 is explained as forced", "only legal move" in reply and "cannot take the pawn on f2" in reply)

    for title, i in (("Kb1 vs g4", kb1), ("Hanging queen", hang), ("f2+ Kf1", last),
                     ("Knight fork", index("tactical_blunder")), ("Greek gift", index("brilliant_sacrifice"))):
        _show(title, essays[i])
    print("\ncompose(): max %.1f ms, average %.1f ms" % (max(times), sum(times) / len(times)))
    print("%d failed" % len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(_self_test())
