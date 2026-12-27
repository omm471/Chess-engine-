# -*- coding: utf-8 -*-
"""Johnny Chess coach, Pass 4: warm conversational Hinglish (Roman script).

Same contract as phrase_bank_en.compose(plan, fen). Optional extras:
  alternatives: MultiPV lines, [{"pv": [uci, ...], "cp": mover-POV centipawns, "mate": int or None}]
  history: UCI moves from the start position (or start_fen) up to fen
  address_mover: True says "aap" to the side that moved, False uses White/Black
Steps carry their text in step["hinglish"].
"""
import re
import time
import zlib

import chess

from coach_nlg import archetypes as ar
from coach_nlg import board_evaluator as be
from coach_nlg import phrase_bank_en as en

N, side = be.N, ar.side

HEADLINES = {
    "forced_mate_found": "Forced mate!", "missed_checkmate": "Mate chhoot gaya",
    "allowed_checkmate": "Yahan mate allow ho gaya", "hanging_piece_blunder": "Material latka reh gaya",
    "tactical_blunder": "Tactic ke jaal mein", "missed_tactic": "Ek tactic nikal gayi",
    "brilliant_sacrifice": "Kamaal ka sacrifice!", "prophylaxis_king_safety": "Pehle king ki safety",
    "critical_defensive_save": "Great ! Ek hi raasta tha", "opening_mistake": "Opening mein chhoti chook",
    "opening_book_plan": "Badhiya opening plan", "positional_upgrade": "Positional fayda",
    "positional_mistake": "Positional chook", "endgame_technique": "Endgame technique",
    "endgame_blunder": "Endgame mein galti", "solid_plan": "Solid move",
}

OPENERS = {
"forced_mate_found": """
Waah! {p} se kahani khatam, mate forced hai.
Kya finishing touch hai: {p} ke baad bachne ka koi raasta nahi.
Shabaash! {p} se mate ka jaal poora band ho gaya.
Dekho kitna saaf hai: {p}, aur king ko bachane wala koi nahi.
Yahi toh chess ka mazaa hai, {p} se seedha mate.
{p}! Poora pattern dikh gaya, bahut badhiya.
Bilkul sahi waqt, sahi move: {p} forced mate hai.
Is move pe toh taali banti hai. {p} aur game done.
Shaant dimaag, saaf calculation: {p} se mate pakka.
Itna sundar finish! {p} ke baad sirf mate bachta hai.""",
"missed_checkmate": """
Par yahan mate chhupa tha, {b} se game khatam ho jaata.
Bas ek cheez reh gayi: {b} forced mate tha.
Lekin ruko, {b} dekho, yeh seedha mate tak le jaata.
Dikkat sirf itni hai ki {b} se mate mil raha tha aur {p} se mauka nikal gaya.
Par {b} ek baar calculate karte toh king gir jaata.
Lekin is position mein checkmate tha, shuruaat {b} se.
Par sabse pehle saare checks dekhne the, {b} jeet dilata.
Bas {b} chhoot gaya, jo mate tak pahunchata.
Lekin {p} se badi cheez maujood thi: {b}, aur mate.
Par yeh woh moment tha jahan {b} turant faisla kar deta.""",
"allowed_checkmate": """
Par yahan badi khatre ki ghanti hai, {p} ke baad mate lag sakta hai.
Lekin {p} se saamne wale ko seedha mate mil jaata hai.
Bas king ka khayal reh gaya, {p} ke baad mate nahi rukta.
Dikkat yeh hai ki {p} se darwaza khul gaya aur mate aa jaata hai.
Par saamne ke checks dekhna zaroori tha, {p} ke baad mate hai.
Lekin yahan material ka sawaal hi nahi, {p} se king pakda jaata hai.
Par {p} chalte hi bachav khatam ho jaata hai.
Lekin ek second: {p} ke baad mate forced hai.
Bas ek defensive move chahiye tha, {p} se mate allow ho gaya.
Par sabse zaroori baat: {p} se {ka} king mate ho sakta hai.""",
"hanging_piece_blunder": """
Par yahan catch hai: {p} ke baad material seedha uth jaata hai.
Lekin {p} se ek cheez bina poore sahare ke reh jaati hai.
Bas ek check karna tha: {p} ke baad saamne wala kya maar sakta hai.
Dikkat yeh hai ki {p} se ek simple capture mil jaata hai.
Par ginti karte toh dikhta ki {p} ke baad defence kam pad jaata hai.
Lekin {p} ke baad koi gehri tactic bhi nahi chahiye, seedha material jaata hai.
Par yeh move thoda jaldi mein chala gaya, {p} se nuksaan hota hai.
Lekin {p} ke baad ek unit akela pad jaata hai.
Bas yahin chook hui, {p} se material sasta mil jaata hai.
Par {p} ka asli problem yeh hai ki material latak jaata hai.""",
"tactical_blunder": """
Par yahan ek tactic chhupi hai aur {p} usmein chala jaata hai.
Lekin {p} ke baad saamne wale ke paas zabardast jawab hai.
Bas ek move aage dekhna tha, {p} se jaal khul jaata hai.
Dikkat {p} mein nahi dikhti, uske agle move mein dikhti hai.
Par forcing moves dekhne zaroori the, {p} unhe mauka deta hai.
Lekin {p} se pieces unki marzi wali jagah par aa jaate hain.
Par yeh natural lagne wala {p} ek forcing line allow karta hai.
Lekin yahan calculation jeet-ti hai: {p} ka seedha jawab maujood hai.
Bas ek check ya attack nazar se nikal gaya aur {p} mehenga pad gaya.
Par {p} ke baad initiative saamne wale ke haath mein hai.""",
"missed_tactic": """
Par yahan ek badhiya tactic thi: {b}.
Lekin {b} chalte toh saamne wala sach mein pareshaan hota.
Bas ek mauka nikal gaya, {b} se fayda milta.
Dikkat badi nahi lagti, par {b} usse kahin zyada tagda tha.
Par pieces tactic ke liye tayyar the, {b} se strike karna tha.
Lekin checks, captures, threats wali list chalate toh {b} dikh jaata.
Par {p} ke bajaye {b} se kaafi zyada milta.
Lekin yahan {b} woh move tha jo sach mein chubhta.
Bas thoda aur dekhte, {b} ka idea bahut sundar hai.
Par {b} ko board par set karke dekho, samajh aayega kya miss hua.""",
"brilliant_sacrifice": """
Waah, kya himmat hai! {p} material deta hai aur engine bhi khush hai.
Shabaash, {p} jaisa sacrifice sochne ke liye jigar chahiye.
{p}! Abhi points mat gino, aage dekho kya milta hai.
Mazaa aa gaya: {p} se material ke badle kuch bada mil raha hai.
Aggressive aur sahi soch hai, {p} saamne wale ko jawab dene par majboor karta hai.
Bahut sundar! {p} ka offer aasaan nahi hai jhelna.
Aisa move aksar dimaag turant reject kar deta hai, par {p} sach mein sahi hai.
Dil se badhai, {p} soch samajh wali qurbani hai.
{p} se sawaal badal gaya: zyada maal kiske paas hai nahi, chaal kiski bhaari hai.
Kya move hai! {p} material dekar kuch behtar kharidta hai.""",
"prophylaxis_king_safety": """
Waah! {p} shaant hai par bahut samajhdaari wala.
Bahut khoob, attack se pehle {p} se ghar safe kar liya.
{p} dikhne mein chhota hai, par saamne wale ke ideas par taala lagata hai.
Yeh woh quiet move hai jo aasani se nazar se nikal jaata hai: {p}. Shabaash!
Sahi soch! {p} pehle khatra hatata hai, phir aage ki baat.
Experienced players wali aadat hai, {p} se safety pakki.
Mujhe yeh bahut pasand aaya: {p} se insurance le liya.
Sabr ka kamaal, {p} ne jaldbaazi rok di.
{p} se {ne} saamne wale ka mauka pehle hi chheen liya.
Kitna mature move hai! {p} se aage ka attack bhi mazboot banega.""",
"prophylaxis_missed": """
Par yahan pehle safety chahiye thi, yaani {b}.
Lekin {b} pehle aata aur attack baad mein.
Bas order ulta ho gaya: pehle {b}, phir apna plan.
Dikkat yeh ki {p} se saamne wale ka idea zinda reh gaya, {b} use sambhalta.
Par king ko pehle set karna tha, aur woh kaam {b} karta.
Lekin thoda sabr rakhte toh {b} se sab control mein rehta.
Par sochna tha saamne wala kya chahta hai, {b} uska jawab tha.
Lekin attack ke josh mein {b} jaisa safety move reh gaya.
Par strong player yahan ruk kar {b} chalta.
Bas yaad rakho, yahan {b} zaroori tha aur {p} thoda jaldi.""",
"critical_defensive_save": """
Great! {p} hi woh move tha jo sab bacha leta hai.
Shabaash, dabaav mein bhi sahi darwaza dhoondh liya: {p}.
Kya nazar hai! Baaki moves kaafi kharab the, {p} akela sahi.
{p}! Yahan galti ki jagah hi nahi thi, aur {ne} galti nahi ki.
Bahut khoob, {p} se position sambhal gayi.
Thande dimaag ka inaam hai {p}.
Mushkil move tha, aur {p} bilkul perfect hai.
Is move par garv banta hai, {p} hi asli raasta tha.
Saamne wala kuch aur chahta tha, {p} ne plan tod diya.
Bahut mazboot! {p} se koi compromise nahi.""",
"opening_mistake": """
Par opening mein har move keemti hai, aur {p} thoda dheela hai.
Lekin {p} se development peeche reh jaata hai.
Bas yaad rakho, pehle army nikalni hai aur {p} usmein kam madad karta hai.
Dikkat yeh ki {p} se saamne wale ko aasaan game milta hai.
Par {b} zyada kaam karta, {p} mein time jaata hai.
Lekin center aur king pehle aate hain, {p} unhe zyada nahi deta.
Par adventure se pehle tayyari chahiye thi, {p} thoda jaldi hai.
Lekin jo pieces abhi so rahe hain, unhe jagana zyada zaroori tha.
Par {p} se turant kuch nahi bigadta, dheere dheere bojh banta hai.
Bas ek behtar raasta tha, {b}, aur {p} se woh reh gaya.""",
"opening_book_plan": """
Badhiya! {p} opening ka healthy move hai.
Bilkul sahi raah, {p} se board par hissa pakka.
Achhe game ki shuruaat aise hoti hai: {p}.
{p} jaana pehchana aur bharose wala move hai.
Simple aur sahi: {p} se pieces ko jagah milti hai.
Mujhe pasand aaya, {p} principle ke saath chala gaya.
Shabaash, {p} ke baad castle aur development aasaan.
{p} mein koi jaldbaazi nahi, bas mazboot buniyaad.
Ekdum natural plan: {p}, phir baaki pieces.
{p} par poora bharosa kiya ja sakta hai.""",
"positional_upgrade": """
Bahut badhiya, {p} se position chupchaap behtar ho gayi.
{p} dikhne mein simple hai par bahut kaam ka.
Waah, {p} se army ko achha kaam mil gaya.
Yahi positional chess hai: {p}.
Tactic na ho toh kuch sudharo, aur {p} ne wahi kiya.
Mujhe yeh lambi soch pasand aayi: {p}.
{p} ka fayda kai moves tak milta rahega.
Shabaash, {p} se pieces pehle se zyada kaam ke ho gaye.
{p} se saamne wale ko sochne ka naya sawaal mil gaya.
Neat! {p} position mein ek aur mazboot eent jodta hai.""",
"positional_mistake": """
Par yahan ek baareek baat hai: {p} thoda position chhod deta hai.
Lekin {p} ka nuksaan dheere dheere dikhta hai.
Bas {b} ke saath compare karo, farak samajh aayega.
Dikkat yeh ki {p} se saamne wale ka game comfortable ho jaata hai.
Par poochho, {p} se kya behtar hua? Zyada kuch nahi.
Lekin chhoti concessions jud jaati hain aur {p} unmein se ek hai.
Par position kuch aur maang rahi thi.
Lekin {p} natural lagta hai, phir bhi eval gir jaata hai.
Par sahi square aur sahi plan {b} ke paas tha.
Bas itna sa farak, par {p} se aage mushkil badhti hai.""",
"endgame_technique": """
Badhiya technique! {p} bilkul sahi tareeka hai.
Endgame mein har tempo sona hai aur {p} ne barbaad nahi kiya.
Shabaash, {p} se bache hue pieces ka kaam badh gaya.
Waah, {p} ekdum kitaabi soch hai.
{p} se goal ek kadam aur paas.
Shaant, saaf aur sahi: {p}.
Mujhe yeh precision pasand aayi: {p}.
{p} dikhata hai ki {ko} endgame ki samajh hai.
Koi jaldi nahi, koi waste nahi: {p}.
{p} yaad rakho, aise pattern baar baar aate hain.""",
"endgame_blunder": """
Par endgame bahut naazuk hota hai aur {p} yahan mehenga hai.
Lekin itne kam pieces mein ek dheela move bhi bhaari padta hai.
Bas tempo ka hisaab {p} se bigad gaya.
Dikkat yeh ki {p} se saamne wale ko wahi time mil gaya jo chahiye tha.
Par sahi tareeka {b} tha, {p} usse hat jaata hai.
Lekin king aur pawns ko yahan bahut dhyan se sambhalna tha.
Par {p} se aage ka raasta kaafi mushkil ho jaata hai.
Lekin {b} aur {p} ka farak control aur ummeed ka hai.
Par yeh woh galti hai jo endgame aasani se maaf nahi karta.
Bas ek precise move reh gaya: {b}.""",
"solid_plan": """
Achha, samajhdaari wala move: {p}.
{p} se sab control mein hai, good.
Koi drama nahi, bas sahi chess: {p}.
Nice! {p} apna kaam chupchaap karta hai.
{p} se risk kam aur options khule.
Theek soch hai, {p} position sambhalta hai.
Aisi quiet moves hi game banati hain: {p}.
{p} bilkul reasonable hai, engine bhi santusht.
Badhiya, {p} se balance bana hua hai.
{p} chala gaya, aur plan aage badh sakta hai.""",
}

# warm "I see why you tried it" lines, chosen by what the move visibly does
INSTINCT = {
    "capture": "Material uthane ka mann hona bilkul natural hai.|{p} se kuch haath lag raha tha, toh lalach samajh aata hai.|Capture dikhte hi haath apne aap chal jaata hai, main samajhta hoon.",
    "check": "Check dene ka josh kaun nahi samjhega.|King ko check dikhte hi {p} chalna natural lagta hai.|Check active lagta hai, toh {ki} soch samajh aati hai.",
    "castle": "Castle karne ka idea sahi direction mein tha.|King ko safe karna achhi aadat hai, aur {ne} wahi socha.",
    "attack": "{t} par pressure banana sahi instinct tha.|{ko} {t} par nishana dikha, achhi nazar hai.|{t} ko chhedna natural idea tha.",
    "defend": "{t} ko bachane ka idea bilkul sahi tha.|{ne} {t} ki chinta ki, yeh achhi aadat hai.|Pehle {t} ko sambhalna, soch ekdum sahi thi.",
    "escape": "Attacked piece ko hatana natural tha.|Khatre se piece nikaalna sahi soch thi.",
    "develop": "Piece bahar nikalna bilkul sahi soch thi.|Development ka idea achha hai, isliye {p} natural lagta hai.|{ne} piece ko game mein laana chaha, jo sahi hai.",
    "storm": "Attack shuru karne ka josh samajh aata hai.|King ki taraf badhna kisko tempting nahi lagta.|Pawn aage badha ke attack banana, soch toh himmat wali thi.",
    "king": "King ko set karne ka idea samajh aata hai.|King ki fikar karna achhi baat hai.",
    "active": "Piece ko active karna chahte the, yeh samajh aata hai.|{p} active dikhta hai, isliye soch natural hai.",
    "quiet": "Main samajh sakta hoon {p} kyun socha, dikhne mein safe lagta hai.|{p} natural sa move lagta hai, koi bhi soch sakta hai.",
}

REPLY = """Ab suno saamne wala kya kar sakta hai: {r}.
Yahin catch hai: {r}.
Sabse tez jawab {r} hai.
{r} dekho, problem yahan se shuru hoti hai.
Aur saamne se {r} aa sakta hai.
Is move ka tod {r} hai."""
BETTER = """Ab {b} dekho, yahi saaf raasta tha.
Ek cleaner tareeka tha: {b}.
Agli baar aisi position mein {b} jaisa move socho.
Wahi soch rakho, bas move {b} wala chuno.
Yahan main {b} suggest karta.
Dekho {b} kya karta hai."""
NEAR = """{b} zara sa behtar tha, par {ka} move bhi bahut paas hai.
Engine {b} ko thoda aage rakhta hai, farak chhota hai.
{b} bhi kamaal tha, bas thoda sa upar."""
CONTINUE = """Chalo, ab aage ka plan dekhte hain.
Idea aise aage badhta hai.
Yeh line follow karo, point samajh aayega.
Aage kuch aisa ho sakta hai.
Agle moves dhyan se dekho.
Plan kuch yun khulta hai."""
EVAL = """White ke nazariye se eval {before} se {after} ho gaya.
Numbers mein: best se {before} tha, {p} ke baad {after} (White view).
Eval bar {before} se {after} par aa gayi, White ki taraf se.
Engine ke hisaab se {before} mil sakta tha, ab {after} hai.
Score {before} → {after}, White ke hisaab se."""
GOOD_EVAL = """Engine score {after} hai, White ki taraf se.
White ke nazariye se position {after} par hai.
Eval {after} par tika hai (White view)."""
CLOSER = """Koi baat nahi, yeh pattern ek baar dikh gaya toh agli baar pakad loge.
Tension mat lo, aise hi moments se seekh pakki hoti hai.
Agli baar bas ek second saamne wale ke checks aur captures dekh lena.
Yeh position yaad rakhna, yahi isko useful banata hai.
Har strong player ne aise moments se hi seekha hai."""

LESSON_TEXT = {
    "mate_pattern": "Mate ke pattern pehchano|Jab enemy king ke paas squares kam hon, woh check dhoondho jo aakhri square bhi le le.",
    "checks_first": "Sabse pehle checks|Koi bhi idea sochne se pehle har check calculate karo, shayad mate ho.",
    "back_rank": "Back rank ka dhyan|Apne pawns ke peeche band king ko ek escape square ya back rank guard chahiye.",
    "king_escape": "King ko raasta do|Jab tak heavy pieces board par hain, king ke free squares ginte raho.",
    "count_defenders": "Pehle gino, phir chalo|Jis square par ja rahe ho, wahan attackers aur defenders gin lo.",
    "loose_piece": "Khula piece khatra hai|Jiska koi defender nahi, woh target hai. Har move ke baad dekho.",
    "fork_alert": "Double attack se bacho|Dekho kahin saamne ka ek piece do cheezon par ek saath hamla toh nahi kar sakta.",
    "pin_alert": "Pin ki izzat karo|Bade piece ko bachane wala piece aazaadi se hil nahi sakta, us par bharosa mat karo.",
    "skewer_alert": "Ek line mein mat khade ho|King ya queen kisi piece ke saath ek line mein ho toh skewer ka khatra hai.",
    "discovered_alert": "Peeche wale piece ko dekho|Saamne ka piece hile toh poochho, kaunsi line khul gayi.",
    "use_fork": "Do nishane ek saath|Aisa move dhoondho jo do threats banaye, dono ka jawab dena mushkil hota hai.",
    "use_pin": "Pin ka fayda uthao|Pinned piece kamzor defender hota hai, us par aur dabaav daalo.",
    "use_skewer": "Aage wale ko hatao|Do enemy pieces ek line mein hon toh aage wale ko hilne par majboor karo.",
    "use_discovery": "Chhupa attack kholo|Ek piece hatao, peeche wale ka attack khule, aur do threats ek saath.",
    "win_material": "Free maal dhyan se lo|Har capture check karo, kabhi material sirf ek move ke liye milta hai.",
    "sacrifice_for_attack": "Activity bhi daulat hai|Material tabhi do jab aage ka follow-up concrete aur calculated ho.",
    "only_move": "Critical moment par ruko|Jab ek move baaki se bahut behtar ho, har candidate calculate karke use dhoondho.",
    "king_off_open_file": "Open file se hato|Attack se pehle king ko enemy rook aur queen ki line se bahar nikalo.",
    "diagonal_safety": "Khatarnak diagonal chhodo|King par nishana lagaye bishop ya queen ko line khulne se pehle hi seriously lo.",
    "luft_prophylaxis": "Waqt par luft banao|Ek chhota pawn move aage ki back rank tension khatam kar sakta hai.",
    "stop_counterplay": "Pehle unka plan roko|Poochho saamne wala kya chahta hai, aur sasta ho toh rok do.",
    "queen_not_early": "Queen ko thoda rukne do|Jaldi nikli queen ka peecha hota hai, aur har peecha free move deta hai.",
    "one_piece_once": "Naya piece nikalo|Opening mein bina tactic ke ek hi piece baar baar mat chalo.",
    "castle_early": "Jaldi castle karo|Files khulte hi center wala king target ban jaata hai.",
    "develop_before_attack": "Pehle army, phir attack|Aadhi army se kiya attack aksar thak jaata hai.",
    "control_center": "Center ke liye lado|Center mein pawns aur pieces board par zyada control dete hain.",
    "outpost": "Outpost dhoondho|Jis square par pawn attack na kar sake, wahan knight bahut taakatwar hota hai.",
    "rook_seventh": "Saatvi rank ka rook|Wahan rook pawns khaata hai aur king ko band rakhta hai.",
    "rook_open_file": "Rook ko open file do|Rook wahan lagao jahan apna pawn raasta na roke.",
    "bishop_pair": "Do bishops ki kadar|Dono milke dono rang cover karte hain, exchange se pehle socho.",
    "push_passer": "Passed pawn badhao|Passed pawn saamne wale ko baandh deta hai, peeche support ho toh aur bhi.",
    "pawn_weakness": "Pawn wapas nahi jaata|Har pawn move ya recapture permanent kamzori chhod sakta hai.",
    "king_shelter": "King ki chhat bachao|King ke saamne ke pawns uski deewar hain, bina wajah mat hilao.",
    "square_rule": "Square ka niyam|Defending king pawn ke square mein na ghus paaye toh pawn queen banega.",
    "rook_behind_passer": "Rook passer ke peeche|Peeche se rook ko pawn ke har kadam ke saath aur jagah milti hai.",
    "king_active": "King ko jagao|Kam pieces mein king ladne wala piece hai, use aage lao.",
    "opposition": "Opposition lo|King-pawn endgame mein jo doosre king ko hataaye, woh zameen jeet-ta hai.",
}


# ----------------------------------------------------------- move narration
def _pn(pt):
    return chess.piece_name(pt)


def _wala(b, s, oblique=False):
    """'c8 wala rook' / 'c8 wale rook' / 'd8 wali queen'."""
    pt = b.piece_type_at(s)
    return "%s %s %s" % (N(s), "wali" if pt == chess.QUEEN else "wale" if oblique else "wala", _pn(pt))


def _raha(pt):
    return "rahi" if pt == chess.QUEEN else "raha"


def _evasion(board, move):
    c = board.turn
    king = board.king(c)
    checkers = list(board.attackers(not c, king))
    if move.from_square == king:
        how = "king check se nikal jaata hai"
    else:
        how = "checking piece hi hat jaata hai" if move.to_square in checkers else "check block ho jaata hai"
    if len(list(board.legal_moves)) == 1:
        text = "Yeh majboori wala move hai, iske alawa koi legal move tha hi nahi; isse %s." % how
    else:
        text = "%s check mein hai, jawab dena zaroori tha; isse %s." % (side(c), how)
    first = checkers[0]
    if move.from_square == king and move.to_square != first and chess.square_distance(king, first) == 1:
        guards = list(board.attackers(not c, first))
        if guards:
            text += " King %s ko nahi maar sakta, kyunki %s use protect kar %s hai." % (
                _wala(board, first, True), _wala(board, guards[0]), _raha(board.piece_type_at(guards[0])))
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
            notes.append("%s ko %s par passed pawn mil gaya, queening se sirf %d kadam door." % (who, square, left))
        if grew["doubled"]:
            notes.append("%s ke %s-file par doubled pawns ban gaye." % (who, fresh["doubled"][0][0]))
        if grew["isolated"]:
            notes.append("%s ka %s wala pawn isolated ho gaya, saath dene wala padosi pawn nahi." % (who, fresh["isolated"][0]))
        if be.pcs(after, not color, chess.ROOK, chess.QUEEN):
            for f in be.files_around(after.king(color)):
                if be.file_state(board, f, color) == "closed" and be.file_state(after, f, color) != "closed":
                    notes.append("%s king ke paas se %s-file ka pawn cover hat gaya." % (who, "abcdefgh"[f]))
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
    if after.is_checkmate():
        return ["Checkmate! %s par khade king ke paas na bhaagne ki jagah hai, na block, na capture."
                % N(after.king(not c))]
    out = [_evasion(board, move)] if board.is_check() else []
    victim = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(to)
    if victim:
        back = any(m.to_square == to for m in after.legal_moves)
        out.append("%s par %s capture hota hai, aur %s." % (
            N(to), _pn(victim), "%s recapture kar sakta hai" % side(not c) if back else "recapture ka koi option nahi"))
    if board.is_castling(move):
        out.append("Castle karke king safe hua aur rook bhi game mein aa gaya.")
    if move.promotion:
        out.append("Pawn promote hokar %s ban gaya." % _pn(move.promotion))
    g = ar.geometry(board, move)
    direct = [a for a in g["attacks"] if a["from"] == N(to)]
    if piece == chess.KING:
        direct = [a for a in direct if not after.is_attacked_by(not c, chess.SQUARE_NAMES.index(a["square"]))]
    if after.is_check():
        n = len(list(after.legal_moves))
        out.append("Check! %s ke paas %s." % (side(not c), "sirf ek hi legal jawab hai" if n == 1
                                              else "%d legal jawab hain" % n))
        if to not in after.attackers(c, after.king(not c)):
            out.append("Yeh discovered check hai, peeche wale piece se.")
    if "fork" in g["tags"] and len(direct) >= 2:
        out.append("Double attack! %s ek saath nishane par." % " aur ".join(
            _wala(after, chess.SQUARE_NAMES.index(a["square"])) for a in direct[:2]))
    else:
        for a in [x for x in direct if x["target"] != "king"][:1]:
            out.append("Isse %s par seedha hamla hota hai." % _wala(after, chess.SQUARE_NAMES.index(a["square"]), True))
    for arrow in g["arrows"]:
        if arrow["kind"] in ("pin", "skewer"):
            out.append("%s tak ki line par %s ban gaya." % (arrow["to"], arrow["kind"]))
    for a in [x for x in g["attacks"] if x["from"] != N(to)][:1]:
        out.append("%s ki line khul gayi, ab %s par nazar hai." % (
            _wala(after, chess.SQUARE_NAMES.index(a["from"]), True),
            _wala(after, chess.SQUARE_NAMES.index(a["square"]), True)))
    if not after.is_check():
        passed_turn = be.after_move(after, chess.Move.null())
        mates = [x for x in be.immediate_threats(passed_turn) if x.endswith("#")]
        if mates:
            out.append("Agli chaal mein %s ki dhamki hai, yaani checkmate." % mates[0])
    out += _structure(board, after, c)
    if piece == chess.PAWN and be.non_pawn_material(board) > 13:
        had = _weak(board, c)
        holes = [q for q in _weak(after, c) if q not in had]
        if holes:
            out.append("%s ab weak square ban gaya, %s ka koi pawn ise dobara guard nahi kar sakta." % (N(holes[0]), side(c)))
    if piece == chess.PAWN:
        for x in after.pieces(chess.BISHOP, c):
            if abs((x & 7) - (to & 7)) <= 2 and _blocked(after, x, c) and not _blocked(board, x, c):
                out.append("%s ke zyaadatar pawns ab %s wale bishop ke rang par hain, woh bishop dheela pad sakta hai." % (side(c), N(x)))
    if (piece == chess.PAWN and not victim and N(to) in be.pawn_structure(after, c)["passed"]
            and not any("queening" in x for x in out)):
        out.append("Passed pawn aage badha, ab queening se %d kadam." % (7 - be.rel(to, c)))
    if piece == chess.KING:
        for name in be.pawn_structure(after, not c)["passed"]:
            pawn = chess.SQUARE_NAMES.index(name)
            if be.rel(pawn, not c) >= 4 and to in be.ray(pawn, 0, -1 if c else 1):
                out.append("King %s wale passed pawn ke raaste mein aa gaya." % name)
        heavy = be.file_pressure(board, c)
        if heavy is not None and be.file_pressure(after, c) is None:
            out.append("King %s-file se hat jaata hai, %s ki line se door." % (N(frm)[0], _wala(board, heavy, True)))
        elif not board.is_check() and be.non_pawn_material(board) <= 13 and be.center_distance(to) < be.center_distance(frm):
            out.append("King center ki taraf aa raha hai, endgame mein wahi uski jagah hai.")
    elif piece != chess.PAWN and not victim and board.is_attacked_by(not c, frm):
        out.append("Attack mein fase %s ko nikaal liya." % _pn(piece))
    target = board.king(not c)
    if (piece == chess.PAWN and be.non_pawn_material(board) > 13 and (target & 7) not in (3, 4)
            and abs((to & 7) - (target & 7)) <= 1 and be.rel(to, c) >= 3):
        out.append("%s king (%s) ki taraf pawn badh raha hai." % (side(not c), N(target)))
    old = board.attacks(frm)
    for t in sorted(after.attacks(to)):
        if (after.color_at(t) == c and t not in old and after.piece_type_at(t) != chess.KING
                and after.is_attacked_by(not c, t)):
            out.append("%s ko support mil gaya, jo attack mein tha." % _wala(after, t, True))
            break
    if piece in (chess.KNIGHT, chess.BISHOP) and be.rel(frm, c) == 0:
        out.append("%s develop ho gaya, ab game mein shamil." % _pn(piece).title())
    if piece == chess.KNIGHT and be.is_outpost(after, to, c):
        out.append("%s par knight ka outpost hai, koi pawn ise bhaga nahi sakta." % N(to))
    if piece == chess.ROOK and (frm & 7) != (to & 7) and be.file_state(after, to & 7, c) != "closed":
        out.append("Rook ne %s-file sambhal li." % N(to)[0])
    if piece == chess.ROOK and be.rel(to, c) == 6:
        out.append("Saatvi rank se rook side se pawns par hamla karta hai.")
    if piece == chess.PAWN and (board.king(c) & 7) not in (3, 4) and not be.king_safety(board, c)["luft"] and be.king_safety(after, c)["luft"]:
        out.append("King ko saans lene ki jagah (luft) mil gayi.")
    if piece == chess.PAWN and to in be.CORE:
        out.append("Center par pakad ban rahi hai.")
    if not out and fallback:
        if piece == chess.PAWN:
            held = [N(x) for x in sorted(after.attacks(to)) if after.color_at(x) != c]
            out.append("%s ko %s ke pieces se chheen liya." % (" aur ".join(held), side(not c)) if held
                       else "Pawn %s tak aage badha." % N(to))
        else:
            helps = [x for x in sorted(after.attacks(to)) if after.color_at(x) == c and x not in old]
            seen = [N(x) for x in sorted(after.attacks(to)) if after.color_at(x) != c][:3]
            if helps:
                out.append("Ab %s %s ko support de %s hai." % (_pn(piece), _wala(after, helps[0], True), _raha(piece)))
            else:
                out.append("%s se %s ab %s par nazar %s hai." % (
                    N(to), _pn(piece), ", ".join(seen), "rakhti" if piece == chess.QUEEN else "rakhta") if seen
                    else "%s ko %s par dobara set kiya." % (_pn(piece).title(), N(to)))
    return out


def narrate(board, move, index, mine, address_mover, suggested=False):
    san, c = board.san(move), side(board.turn)
    if index == 0 and not suggested:
        lead = "Aapne %s chala." % san if address_mover else "%s ne %s chala." % (c, san)
    elif index == 0:
        lead = "Maan lo aap %s chalte." % san if address_mover else "Maan lo %s %s chalta." % (c, san)
    elif not address_mover:
        lead = ("Phir %s %s khel sakta hai.", "%s se %s aa sakta hai.")[index % 2] % (c, san)
    elif mine:
        lead = ("Phir aap %s khel sakte ho.", "Yahan aapka %s banta hai.")[(index // 2) % 2] % san
    else:
        lead = ("Saamne se %s aa sakta hai.", "Jawab mein %s aa sakta hai.")[(index // 2) % 2] % san
    return " ".join([lead] + why(board, move)[:3])


# ----------------------------------------------- context beyond this one move
def appeal(board, move):
    """What makes the move look attractive: (kind, target text)."""
    c, frm, to = board.turn, move.from_square, move.to_square
    pt = board.piece_type_at(frm)
    after = be.after_move(board, move)
    for kind, hit in (("castle", board.is_castling(move)), ("capture", board.is_capture(move)),
                      ("check", board.gives_check(move)),
                      ("escape", pt not in (chess.PAWN, chess.KING) and board.is_attacked_by(not c, frm))):
        if hit:
            return kind, ""
    for t in sorted(after.attacks(to)):
        if after.color_at(t) == (not c) and after.piece_type_at(t) not in (chess.PAWN, chess.KING):
            return "attack", _wala(after, t, True)
    old = board.attacks(frm)
    for t in sorted(after.attacks(to)):
        if (after.color_at(t) == c and t not in old and after.piece_type_at(t) != chess.KING
                and after.is_attacked_by(not c, t)):
            return "defend", _wala(after, t, True)
    if pt in (chess.KNIGHT, chess.BISHOP) and be.rel(frm, c) == 0:
        return "develop", ""
    if pt == chess.KING:
        return "king", ""
    if pt == chess.PAWN and abs((to & 7) - (board.king(not c) & 7)) <= 1 and be.rel(to, c) >= 3:
        return "storm", ""
    return ("active" if be.rel(to, c) >= 3 else "quiet"), ""


def _replay(board, history, start_fen):
    """Play the game so far; None if the moves do not lead to this position."""
    if not history:
        return None
    b = chess.Board(start_fen or chess.STARTING_FEN)
    ids, count, trail = {}, {}, []
    for uci in history:
        m = chess.Move.from_uci(uci)
        if m not in b.legal_moves:
            return None
        victim = chess.PAWN if b.is_en_passant(m) else b.piece_type_at(m.to_square)
        number = b.fullmove_number
        pid = ids.pop(m.from_square, m.from_square)
        count[pid] = count.get(pid, 0) + 1
        b.push(m)
        ids[m.to_square] = pid
        trail.append((number, victim, be.material(b, chess.WHITE)))
    if b.fen().split()[0] != board.fen().split()[0]:
        return None
    return ids, count, trail


def context_notes(board, history, start_fen, win_before, bad, who):
    """Why the eval may already look ugly: deficit, shuffling, development, castling."""
    c, notes = board.turn, []
    game = _replay(board, history, start_fen)
    balance = be.material(board, c)
    if balance <= -3:
        since = ""
        if game:
            sign, trail = 1 if c else -1, game[2]
            before = [0] + [sign * t[2] for t in trail]
            for i in range(len(trail) - 1, -1, -1):
                number, victim, value = trail[i]
                if sign * value <= -3 < before[i]:
                    if victim:
                        since = " Yeh fasla move %d par bana, jab %s %s." % (
                            number, _pn(victim), "giri" if victim == chess.QUEEN else "gira")
                    break
        notes.append("%s pehle se %d points material peeche hai, isliye eval bar pehle se hi neeche hai.%s"
                     % (who, -balance, since))
    if win_before <= 10:
        notes.append("Is move se pehle hi position bahut mushkil thi, toh poora bojh is ek move par mat daalo.")
    if not bad:
        return notes
    if game and board.fullmove_number <= 15:
        ids, count = game[0], game[1]
        for square, pid in sorted(ids.items()):
            pt = board.piece_type_at(square)
            if count.get(pid, 0) >= 3 and board.color_at(square) == c and pt in (2, 3, 4, 5):
                notes.append("%s %s %s ab tak %d baar chal %s hai, baaki army ko time nahi mila." % (
                    who, "ki" if pt == chess.QUEEN else "ka", _pn(pt), count[pid],
                    "chuki" if pt == chess.QUEEN else "chuka"))
    home = be.undeveloped(board, c)
    if len(home) >= 2 and board.fullmove_number >= 6:
        notes.append("Abhi bhi %s ghar par baithe hain." % ", ".join(
            "%s ka %s" % (N(s), _pn(board.piece_type_at(s))) for s in sorted(home)))
    king = board.king(c)
    if (be.rel(king, c) == 0 and (king & 7) in (3, 4, 5) and not board.has_castling_rights(c)
            and be.pcs(board, not c, chess.ROOK, chess.QUEEN)):
        notes.append("King ab castle nahi kar sakta aur abhi bhi center ke paas hai.")
    return notes


def option_bullets(board, alternatives, played):
    """Up to three engine choices within 0.60 pawns of the best, each with its reason."""
    sign, scored = (1 if board.turn else -1), []
    for alt in list(alternatives or [])[:3]:
        line = [chess.Move.from_uci(u) for u in alt.get("pv", [])]
        if not line or line[0] not in board.legal_moves:
            continue
        mate, cp = alt.get("mate"), alt.get("cp", 0)
        value = (20000 - abs(mate)) * (1 if mate > 0 else -1) if mate else cp
        scored.append((value, cp, mate, line))
    if not scored:
        return "", []
    best, bullets = max(x[0] for x in scored), []
    for value, cp, mate, line in sorted(scored, key=lambda x: -x[0]):
        if best - value > 60:
            continue
        move, legal, b = line[0], [], board.copy(stack=False)
        for m in line[:4]:
            if m not in b.legal_moves:
                break
            legal.append(m)
            b.push(m)
        score = ar.eval_text(sign * cp, sign * mate if mate else None)
        if not mate and best > value:
            score += ", best se %.2f peeche" % ((best - value) / 100.0)
        text = "%s%s [%s]: %s" % (board.san(move), " (yahi chala gaya)" if move == played else "",
                                  score, " ".join(why(board, move)[:2]))
        if len(legal) > 1:
            text += " Line: %s." % board.variation_san(legal)
        bullets.append(text)
    if len(bullets) > 1:
        intro = "Yahan %d achhe raaste the, dekho har ek kyun kaam karta hai." % len(bullets)
    elif len(scored) > 1:
        intro = "Sach kahoon toh baaki options kaafi peeche hain, kaam ka yahi ek tha."
    else:
        intro = "Engine ka top raasta yeh hai."
    return intro, bullets


# ----------------------------------------------------------------- composer
def _verdict(v):
    if v.endswith("_mates"):
        return "%s ke paas forced mate hai." % v.split("_")[0].title()
    if v == "equal":
        return "Position lagbhag barabar hai."
    who, rest = v.split("_", 1)
    return "%s %s." % (who.title(), {"slightly_better": "thoda behtar hai", "clearly_better": "saaf behtar hai",
                                     "winning": "jeet ki position mein hai"}[rest])


def _hint(s, good):
    if s["hung"] and not good:
        return "Is baar nishana: %s par %s." % (s["hung"][0]["square"], s["hung"][0]["piece"])
    if s["left_files"]:
        return "Yahan khatra %s-file se aa raha tha, %s se." % tuple(s["left_files"][0])
    att = s["played_attacks"] if good else s["reply_attacks"]
    if len(att) < 2 and not good:
        att = s["best_attacks"]
    if len(att) >= 2:
        return "Yahan ek move mein %s (%s) aur %s (%s) dono nishane par aaye." % (
            att[0]["target"], att[0]["square"], att[1]["target"], att[1]["square"])
    if s["tempo_on_queen"]:
        return "Yahan %s se queen par tempo ke saath attack hota." % s["tempo_on_queen"][0]
    return ""


def compose(plan, fen, alternatives=None, history=None, address_mover=True, start_fen=None):
    board = chess.Board(fen)
    s, es, ms = plan["primary_fact_slots"], plan["eval_summary"], plan["material_summary"]
    arch, me = plan["archetype"], board.turn
    good = arch in en.GOOD or (arch == "prophylaxis_king_safety" and plan["tone"] == "praise")
    p, b = s["played_san"], s["best_san"]
    words = {"p": p, "b": b, "r": s["reply_san"] or "", "before": es["before"], "after": es["after"]}
    for key, mine, ending in (("ne", "aapne", " ne"), ("ka", "aapka", " ka"), ("ko", "aapko", " ko"),
                              ("ki", "aapki", " ki")):
        words[key] = mine if address_mover else side(me) + ending

    def pick(lines, salt, sep="\n"):
        options = lines.strip().split(sep)
        template = options[(board.ply() + zlib.crc32(salt.encode("utf-8"))) % len(options)]
        text = template.format(**words)
        # SAN and square names keep their case; only pronouns are capitalised
        return text[:1].upper() + text[1:] if template.startswith(("{ne}", "{ko}", "{ki}")) else text

    def walk(steps, suggested=False):
        now, out = board.copy(stack=False), []
        for i, step in enumerate(steps):
            move = chess.Move.from_uci(step["uci"])
            out.append(dict(step, hinglish=narrate(now, move, i, now.turn == me, address_mover, suggested)))
            now.push(move)
        return out

    raw = plan["step_visuals"]
    played = walk(raw["played_steps"])
    same_line = [x["uci"] for x in raw["played_steps"]] == [x["uci"] for x in raw["best_steps"]]
    best = [dict(x) for x in played] if same_line else walk(raw["best_steps"], suggested=True)
    move = chess.Move.from_uci(played[0]["uci"])
    reply = chess.Move.from_uci(played[1]["uci"]) if len(played) > 1 else None

    extra, moved = [], good and p == b  # past tense for a move played, conditional for one suggested
    if not good and reply and p != b:
        after_p, after_b = be.after_move(board, move), be.after_move(board, chess.Move.from_uci(best[0]["uci"]))
        sq = reply.to_square
        if not after_p.is_capture(reply) and len(after_b.attackers(me, sq)) > len(after_p.attackers(me, sq)):
            extra.append("%s %s ko cover karta, jahan %s aana chahta hai." % (b, N(sq), s["reply_san"]))
    for file_, square in s["left_files"]:
        extra.append("%s se king %s-file se %s, jahan %s ki line thi." % (
            b, file_, "hat gaya" if moved else "hat jaata",
            _wala(board, chess.SQUARE_NAMES.index(square), True)))
    for square, diagonal in s["left_diagonals"]:
        extra.append("%s se %s diagonal bhi %s, jis par %s se nazar thi." % (
            b, diagonal, "chhoot gayi" if moved else "chhoot jaati", square))
    if arch in ("prophylaxis_king_safety", "critical_defensive_save"):
        if s["new_defenders"]:
            extra.append("%s se %s ko ek aur defender %s." % (b, ", ".join(s["new_defenders"]),
                                                              "mila" if moved else "milta"))
        if s["denied_squares"]:
            extra.append("%s se %s jaise moves %s." % (b, ", ".join(s["denied_squares"][:3]),
                                                       "ruk gaye" if moved else "rukte"))

    sections = []

    def section(title, intro, bullets, tone):
        sections.append({"title": title, "intro": intro, "bullets": bullets, "tone": tone})

    key = "prophylaxis_missed" if arch == "prophylaxis_king_safety" and not good else arch
    opener = pick(OPENERS[key], key)
    if good:
        mine = why(board, move)[:3] + (extra if moved else [])
    else:
        kind, target = appeal(board, move)
        words["t"] = target
        opener = pick(INSTINCT[kind], kind, "|") + " " + opener
        mine, after = [], be.after_move(board, move)
        if reply:
            then = be.after_move(after, reply)
            if then.is_checkmate():
                mine.append("Isse %s allow hota hai, jo checkmate hai." % s["reply_san"])
            elif after.is_capture(reply) and after.piece_type_at(reply.to_square):
                if any(m.to_square == reply.to_square for m in then.legal_moves):
                    mine.append("Isse %s allow hota hai, jo %s ko capture karta hai, bhale recapture mil jaaye."
                                % (s["reply_san"], _wala(after, reply.to_square, True)))
                else:
                    mine.append("Isse %s allow hota hai, yaani %s par %s ka nuksaan, aur recapture bhi nahi."
                                % (s["reply_san"], N(reply.to_square), _pn(after.piece_type_at(reply.to_square))))
            elif s["reply_attacks"]:
                targets = [_wala(then, chess.SQUARE_NAMES.index(a["square"]), True) for a in s["reply_attacks"][:2]]
                mine.append("Isse %s allow hota hai, jo %s par %s hamla karta hai." % (
                    s["reply_san"], " aur ".join(targets), "ek saath" if len(targets) > 1 else "seedha"))
        heavy = be.file_pressure(after, me)
        if heavy is not None:
            mine.append("%s ka king abhi bhi %s par hai, aur usi %s-file par %s ki line hai." % (
                side(me), N(after.king(me)), N(after.king(me))[0], _wala(after, heavy, True)))
        if arch != "hanging_piece_blunder":
            mine += why(board, move, fallback=False)[:2]
    section("%s move: %s" % ("Aapka" if address_mover else side(me) + " ka", p), opener, mine,
            "good" if good else "bad")
    if not good:
        if len(played) > 1:
            section("%s ka jawab" % ("Saamne wale" if address_mover else side(not me)), pick(REPLY, "reply"),
                    [x["hinglish"] for x in played[1:4]], "warning")
        if p != b:
            section("Behtar tha: %s" % b, pick(BETTER, "better"), extra + [x["hinglish"] for x in best[:3]], "good")
    elif p != b:
        section("Engine ki pasand: %s" % b, pick(NEAR, "near"), extra + [x["hinglish"] for x in best[:2]], "neutral")
    elif len(best) > 1:
        section("Aage kaise khelein", pick(CONTINUE, "continue"), [x["hinglish"] for x in best[1:5]], "neutral")

    intro, options = option_bullets(board, alternatives, move)
    if options:
        section("Aur kya options the?", intro, options, "neutral")
    notes = context_notes(board, history, start_fen, es["win_pct_before"], not good,
                          "Aapki side" if address_mover else side(me))
    if notes:
        section("Game ka context", "Ek nazar poore game par, taaki eval bar confuse na kare.", notes, "neutral")

    mate = "#" in es["after"] or "#" in es["before"]
    if mate:
        verdict_intro = "Engine ko forced mate dikh raha hai (%s, White view)." % (
            es["after"] if "#" in es["after"] else es["before"])
    else:
        verdict_intro = pick(GOOD_EVAL if good else EVAL, "eval")
    facts = [_verdict(es["verdict_after"])]
    if not good and not mate and es["loss_pawns"] >= 0.6:
        facts.append("Is ek move se lagbhag %.1f pawns ka farak pada." % es["loss_pawns"])
    down, up = ms["played_line_change"], ms["best_line_change"]
    mover_name = "%s side" % side(me)
    if good and down < 0:
        facts.append("Is line mein %s abhi %d points material peeche hai." % (mover_name, -down))
    elif down < 0:
        facts.append("%s ke baad %s %d points material aage nikal jaata hai." % (p, side(not me), -down))
    elif up > 0:
        facts.append("%s wali line mein %s %d points material aage rehta." % (b, side(me), up))
    elif not good and not mate:
        facts.append("In lines mein material nahi girta, nuksaan position ka hai.")
    if good and es["only_move"] and es["second_best"]:
        facts.append("Doosra koi move paas bhi nahi tha, second best ka score %s hai." % es["second_best"])
    if s["sacrificed_points"] and down >= 0:
        facts.append("Lagbhag %d points material ka investment hai." % s["sacrificed_points"])
    if not good:
        facts.append(pick(CLOSER, "closer"))
    section("Seedhi baat", verdict_intro, facts, "neutral")

    lesson = plan["lesson_key"]
    title = take = None
    if lesson:
        title, take = LESSON_TEXT[lesson].split("|")
        take = " ".join(filter(None, (take, _hint(s, good))))
    return {"headline": HEADLINES[arch], "tip_title": title, "key_takeaway": take,
            "sections": sections, "played_steps": played, "best_steps": best}


# ---------------------------------------------------------------- self-test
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

    fails, times, essays = [], [], []

    def check(name, ok):
        print("%s %s" % ("OK  " if ok else "FAIL", name))
        if not ok:
            fails.append(name)

    def build(fen, plan, **kw):
        start = time.time()
        out = compose(plan, fen, **kw)
        times.append((time.time() - start) * 1000)
        return out

    def text(out):
        return " | ".join(en._strings(out))

    def section_of(out, title):
        return next((x for x in out["sections"] if x["title"] == title), None)

    broken = re.compile(u"\\{\\w*\\}|%[sd]|[\u0900-\u097F]|\\b(oont|haathi|ghoda|ghode|wazir|pyada|raja)\\b", re.I)
    for fen, plan in plans:
        essays.append(build(fen, plan))
    bad = [m.group(0) for out in essays for m in broken.finditer(text(out))]
    check("%d essays: no placeholders, Devanagari or literal piece names %s" % (len(essays), bad[:2]), not bad)
    check("every step has Hinglish text", all(st["hinglish"] for o in essays for st in o["played_steps"] + o["best_steps"]))
    check("16 archetypes, each with 10+ different openers",
          {pl["archetype"] for _, pl in plans} == set(ar.TONES) and set(ar.TONES) <= set(OPENERS)
          and all(len(set(v.strip().split("\n"))) >= 10 for v in OPENERS.values()))
    fen0, plan0 = plans[0]
    ok = set(LESSON_TEXT) == set(ar.LESSONS)
    for key in ar.LESSONS:
        out = compose(dict(plan0, lesson_key=key), fen0)
        ok = ok and bool(out["tip_title"] and out["key_takeaway"]) and not broken.search(text(out))
    check("all %d lessons" % len(ar.LESSONS), ok)
    mistakes = [o for o in essays if o["sections"][0]["tone"] == "bad"]
    check("mistakes validate the idea first, then the catch",
          all(re.search(r"[.!] (Par|Lekin|Bas|Dikkat) ", o["sections"][0]["intro"]) for o in mistakes))

    def index(arch):
        return next(i for i, (_, pl) in enumerate(plans) if pl["archetype"] == arch)

    kfen, kplan = plans[index("prophylaxis_king_safety")]
    lines = [{"pv": ["c1b1", "a7a6", "g2g4"], "cp": 130}, {"pv": ["h2h4"], "cp": 70}, {"pv": ["g2g4", "c8c3"], "cp": -10}]
    kb1 = build(kfen, kplan, alternatives=lines)
    opts = section_of(kb1, "Aur kya options the?")
    check("options: Kb1 and h4 explained, weak g4 left out",
          bool(opts) and [x.split()[0] for x in opts["bullets"]] == ["Kb1", "h4"])
    check("Kb1 essay: g4 allows Rxc3, c-file named",
          "Rxc3 allow" in text(kb1) and "c-file" in text(kb1))
    other = compose(kplan, kfen, address_mover=False)
    check("a suggested move is not narrated as played",
          kb1["best_steps"][0]["hinglish"].startswith("Maan lo aap Kb1")
          and kb1["played_steps"][0]["hinglish"].startswith("Aapne g4"))
    check("single target is never 'ek saath'", not any(
        "ek saath" in x and " aur " not in x and "Double" not in x and "nishane" not in x
        for o in essays for x in en._strings(o) if "allow hota" in x))
    check("White/Black wording when not addressing the mover", other["sections"][0]["title"] == "White ka move: g4")

    def game(moves, played, pv, ref, **kw):
        b = chess.Board()
        for u in moves.split():
            b.push(chess.Move.from_uci(u))
        fen = b.fen()
        return build(fen, real(fen, played, pv, ref, **kw), history=moves.split())

    shuffle = game("g1f3 e7e5 f3g5 b8c6 g5f3 g8f6", "f3g5", ["e2e4"], ["h7h6"], cp_best=40, cp_played=-40)
    check("history: knight shuffling called out", "3 baar" in text(shuffle))
    behind = game("e2e4 e7e5 d1g4 g8f6 g4g7 f8g7", "b1c3", ["d2d4"], [], cp_best=-700, cp_played=-720)
    check("history: explains the earlier queen loss", "move 3 par" in text(behind) and "queen giri" in text(behind))
    reply = essays[-1]["best_steps"][1]["hinglish"]
    check("Kf1 explained as forced", "majboori" in reply and "protect kar" in reply)

    for title, out in (("Kb1 vs g4, with options", kb1), ("Hanging queen", essays[-2]),
                       ("f2+ Kf1", essays[-1]), ("History: shuffling", shuffle)):
        _show(title, out)
    print("\ncompose(): max %.1f ms, average %.1f ms" % (max(times), sum(times) / len(times)))
    print("%d failed" % len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(_self_test())
