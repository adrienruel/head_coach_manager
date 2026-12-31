"""
Audibles : changer le jeu ou la défense à la ligne après avoir lu l'alignement adverse.

1. AVANT le match, le staff écrit la feuille d'audibles (`build_sheet`) : « si la défense joue en homme, passe sur tel concept », « si elle blitze, tel jeu »...
   C'est une responsabilité : par défaut le coordinateur (OC en attaque, DC en défense) ; le head coach ou le GM peut la prendre (`team.audible_by` :
   "coordinator" | "hc" | "gm"). La qualité de celui qui l'écrit fixe le nombre d'audibles de la feuille et la justesse de leurs cibles.
   Une feuille peut aussi être imposée (`team.audible_sheet = {"offense": [...], "defense": [...]}`).
2. PENDANT le match, le quarterback (en défense : la défense) lit l'alignement ; si la lecture correspond à un audible de la feuille et qu'il vaut le coup,
   il faut qu'il s'en SOUVIENNE : conscience du jeu et maîtrise de la cible. Sinon le jeu appelé reste (aucune pénalité).
3. S'il l'appelle, les joueurs l'exécutent comme n'importe quel jeu : la maîtrise qu'ils ont du nouveau jeu fait la qualité de l'exécution (déjà dans le match).

Même règles pour le joueur et l'IA. Aucun tirage du match n'est consommé : tout passe par une clé déterministe (graine | numéro du jeu | audible).
"""
import random
from typing import Dict, List, Optional, Tuple

from FootballEngine import ai as ai_mod
from FootballEngine.concepts import PLAY_CONCEPT
from FootballEngine.playbook import COVERAGES, PASS_CONCEPTS, PASS_MATCHUPS, RUN_PLAYS

ENABLED = True               # False : aucun audible dans les matchs (tests, comparaisons)
CALLERS = ("coordinator", "hc", "gm")
GM_BASELINE = 38.0            # un GM n'a pas le métier du terrain : lecture médiocre sauf s'il a un profil de jeu (attribut play_calling éventuel)
MARGIN = 2.0                  # gain minimum (points de fit) pour qu'un audible vaille le coup
DEF_MARGIN = 1.5
SAMPLE_NOISE = 1.6            # bruit du choix des cibles quand la feuille est écrite par un staff médiocre (points de fit)
MAX_AUDIBLES = {"offense": 7, "defense": 2}      # taille maximale d'une feuille écrite par le joueur (le staff en écrit autant : deux réponses par lecture, une à la course)
OPPORTUNITY = 0.55            # part des occasions où le quarterback va vraiment à la ligne regarder la défense
DEF_OPPORTUNITY = 0.40
DEF_WEIGHTS = {"short": 0.5, "intermediate": 0.3, "deep": 0.2}
# Situation : les « points de fit » disent quelle couverture un jeu bat, pas combien il rapporte d'habitude. Le choix pèse donc aussi les yards que chaque jeu gagne
# sur le terrain (mesurés avec les étiquettes, pass_matchups.json) : quitter un bon jeu pour un jeu moyen « adapté » coûte plus qu'il ne rapporte.
EV_YARDS = {"short": 6.5, "intermediate": 7.4, "deep": 8.5}      # jeu jamais mesuré : gain moyen selon sa profondeur
RUN_EV = 4.4
YARD_WEIGHT = 3.0             # points de fit par yard d'espérance perdu : la même échelle que les étiquettes (playbook.FIT_PER_YARD)
STICK_REACH = {"short": 6.0, "intermediate": 11.0, "deep": 17.0}      # où le jeu envoie le ballon : sur 3e et 9, une moyenne de 6 yards ne dit pas si la ligne est atteinte
SCREEN_REACH = 3.0
SECOND_ANSWER = 55.0          # niveau du responsable à partir duquel il prépare deux réponses par lecture
HEARD = 2                     # un audible crié à la ligne s'entend : la fois suivante, la défense reconnaît le mot, comme si elle avait vu le jeu deux fois de plus
KNOWN_COST = 0.12             # part des yards que perd un concept que toute la défense reconnaît (mesuré sur le terrain, plays2d._recognized)
STICK_WEIGHT = 1.0            # points par yard manquant pour le premier down (3e et 4e down) en plus
SHEET_YARD_WEIGHT = 0.4       # la feuille préfère aussi, à fit égal, des jeux qui gagnent des yards


def clip(x, lo, hi):
    return max(lo, min(hi, x))


def rng_for(key: str, kind: str) -> random.Random:
    return random.Random(f"{key}|audible|{kind}")


def caller_of(team, side: str) -> Tuple[str, float]:
    """(responsable, qualité 0..100) de l'audible de l'équipe. side : « offense » ou « defense »."""
    by = getattr(team, "audible_by", None) or "coordinator"
    if by not in CALLERS:
        by = "coordinator"
    if by == "hc":
        c = team.hc
    elif by == "gm":
        gm = getattr(team, "gm", None)
        base = getattr(gm, "play_calling", None) if gm is not None else None
        return by, float(base) * 0.8 if base is not None else GM_BASELINE
    else:
        c = team.oc if side == "offense" else team.dc
    return by, 0.6 * c.play_calling + 0.4 * c.gameplanning


def read_accuracy(quality: float) -> float:
    """Probabilité de bien lire la famille de couverture / le blitz à la ligne."""
    return clip(0.55 + 0.4 * (quality - 50.0) / 50.0, 0.4, 0.97)


def expected_yards(call) -> float:
    """Gain moyen du jeu appelé (course : moyenne ; passe : ce que le jeu rapporte sur le terrain)."""
    if call.kind == "pass":
        measured = PASS_MATCHUPS.get("mean", {}).get(call.play)
        return measured if measured is not None else EV_YARDS.get(PASS_CONCEPTS[call.play].depth, 6.5)
    return RUN_EV


def reach(call) -> float:
    """Yards que le jeu vise (course : son gain moyen)."""
    if call.kind != "pass":
        return RUN_EV
    return SCREEN_REACH if PLAY_CONCEPT.get(call.play) == "screens" else STICK_REACH.get(PASS_CONCEPTS[call.play].depth, 6.0)


def situation_cost(here, alt, situation: Optional[dict]) -> float:
    """
    Ce que coûte (positif) ou rapporte (négatif) le changement de jeu en yards, compte tenu de la situation : down, distance, yards parcourus depuis son en-but.
    Aux 3e et 4e downs, rester sous la distance à parcourir pèse en plus ; près de la ligne, les yards au-delà de l'en-but ne comptent pas.
    """
    if not situation:
        return 0.0
    room = 100 - float(situation.get("yard_line", 50))
    need = min(float(situation.get("distance", 10)), room)
    ev_here, ev_alt = min(expected_yards(here), room), min(expected_yards(alt), room)
    known = situation.get("known") or {}                           # ce que la défense reconnaît déjà (resolve.familiarity) : un audible usé rapporte moins, le QB finit par garder le jeu appelé
    ev_here, ev_alt = (ev * (1.0 - KNOWN_COST * known.get(c.play, 0.0)) if c.kind == "pass" else ev for ev, c in ((ev_here, here), (ev_alt, alt)))
    cost = YARD_WEIGHT * clip(ev_here - ev_alt, -2.0, 8.0)
    if int(situation.get("down", 1)) >= 3:
        cost += STICK_WEIGHT * (max(0.0, need - reach(alt)) - max(0.0, need - reach(here)))
    return cost


# Ce que cachent les deux lectures possibles, à peu près selon les appels de la ligue
FAMILY_MIX = {"cover_3": {"cover_3": 0.45, "cover_2": 0.25, "cover_4": 0.2, "cover_6": 0.1}, "cover_1": {"cover_1": 0.6, "two_man": 0.25, "man": 0.15}}


def call_value(call, cov_id: str, blitz: bool) -> float:
    """Valeur d'un appel offensif contre une couverture et un blitz supposés (points pour l'attaque, même échelle que les fit des concepts)."""
    cov = COVERAGES[cov_id]
    if call.kind == "pass":
        c = PASS_CONCEPTS[call.play]
        mix = FAMILY_MIX.get(cov_id, {cov_id: 1.0})                  # le QB voit « homme » ou « zone », pas laquelle
        v = sum(w * max(-ai_mod.FIT_CAP, min(ai_mod.FIT_CAP, c.fit.get(k, 0.0))) for k, w in mix.items()) - 0.5 * cov.depth_strength.get(c.depth, 0.0)
        if blitz:
            v += max(-ai_mod.FIT_CAP, min(ai_mod.FIT_CAP, c.fit_blitz))
        elif call.tag == "blitz_beater":
            v -= 0.5
        return v
    r = RUN_PLAYS[call.play]
    return (r.fit.get("blitz", 0.0) if blitz else 0.0) + (1.0 if blitz and r.style == "draw" else 0.0)


SLOTS_OFF = (("man", "pass"), ("blitz", "pass"), ("zone", "pass"), ("blitz", "run"), ("man", "run"), ("zone", "run"))
SLOTS_DEF = (("run", "run"), ("pass", "pass"))
TYPICAL = {"man": ("cover_1", False), "zone": ("cover_3", False), "blitz": ("cover_3", True)}


def slot_count(quality: float, side: str) -> int:
    """Nombre d'audibles de la feuille : un bon staff en prépare plus (le quarterback ne peut pas en retenir une dizaine)."""
    n = 1 + int(clip((quality - 30.0) / 22.0, 0.0, 3.0))
    return n if side == "offense" else min(n, 2)


def build_sheet(team, side: str, know, key: str) -> List[dict]:
    """
    Feuille d'audibles écrite avant le match par le responsable (coordinateur par défaut). Offense : [{"trigger": man|zone|blitz, "kind": pass|run, "play": id}] ;
    défense : [{"trigger": run|pass, "coverage": id}]. Un staff médiocre choisit des cibles moins justes ; tous préfèrent les jeux que leurs joueurs savent.
    Une feuille imposée (team.audible_sheet) remplace celle-ci.
    """
    forced = (getattr(team, "audible_sheet", None) or {}).get(side)
    if forced is not None:
        return list(forced)
    by, q = caller_of(team, side)
    rng = rng_for(key, f"sheet|{side}")
    noise = SAMPLE_NOISE * (1.0 - clip((q - 25.0) / 65.0, 0.0, 1.0)) + 0.3
    sheet = []
    if side == "offense":
        for trig, kind in SLOTS_OFF[:slot_count(q, side)]:
            cov, blitz = TYPICAL[trig]
            pool = [c for c in PASS_CONCEPTS.values() if not c.trick] if kind == "pass" else [r for r in RUN_PLAYS.values() if _run_ok(r, "11") and not r.rpo]
            def score(c):
                m = know(c.id) if know else None
                alt = ai_mod.OffCall("11", kind, c.id, None, None, None)
                return call_value(alt, cov, blitz) + SHEET_YARD_WEIGHT * (expected_yards(alt) - 6.0) + (0.04 * (m - 66.0) if m is not None else 0.0) + rng.gauss(0, noise)
            ranked = sorted(((score(c), i, c) for i, c in enumerate(pool)), key=lambda x: (-x[0], x[1]))
            sheet.append({"trigger": trig, "kind": kind, "play": ranked[0][2].id})
            if kind == "pass" and q >= SECOND_ANSWER:                    # une deuxième réponse à la même lecture : quand la défense connaît la première, le QB passe à l'autre
                sheet.append({"trigger": trig, "kind": kind, "play": ranked[1][2].id})
    else:
        for trig, kind in SLOTS_DEF[:slot_count(q, side)]:
            best = max(COVERAGES, key=lambda c: coverage_value(c, kind) + rng.gauss(0, noise))
            sheet.append({"trigger": trig, "coverage": best})
    return sheet


def _recall(awareness: float, mastery: Optional[float]) -> float:
    """Probabilité que le quarterback (en défense : la défense) se souvienne de l'audible : conscience du jeu et maîtrise de la cible."""
    m = 66.0 if mastery is None else mastery
    return clip(0.40 + 0.50 * (m - 66.0) / 34.0 + 0.35 * (awareness - 70.0) / 30.0, 0.05, 0.97)


def offense_audible(call, dcall, sheet: List[dict], qb_awareness: float, qb_know, key: str, situation: Optional[dict] = None):
    """
    Le quarterback lit la défense. Retourne (nouvel appel ou None, info) ; info décrit la lecture et l'issue (None : aucun audible de la feuille ne s'applique).
    qb_know : fonction jeu -> maîtrise du quarterback (ou None). Result : « ok » (appelé) ou « forgot » (il ne s'en est pas souvenu : le jeu appelé reste).
    """
    rng = rng_for(key, "off")
    if rng.random() > OPPORTUNITY:
        return None, None
    acc = read_accuracy(qb_awareness)
    true_man = COVERAGES[dcall.coverage].family == "man"
    saw_man = true_man if rng.random() < acc else not true_man
    blitz_seen = (dcall.blitz != "none") if rng.random() < acc else (dcall.blitz == "none")
    perceived = "cover_1" if saw_man else "cover_3"
    here = call_value(call, perceived, blitz_seen)
    best, best_gain = None, MARGIN
    for r in sheet:
        if r["kind"] != call.kind or r["play"] == call.play:
            continue
        if not ((r["trigger"] == "blitz" and blitz_seen) or (r["trigger"] == "man" and saw_man) or (r["trigger"] == "zone" and not saw_man)):
            continue
        if PLAY_CONCEPT.get(r["play"]) == "screens" and not blitz_seen:        # sans blitz, la screen ne vaut pas le jeu appelé (mesuré : cover 1, 6,0 yards contre 8,4 pour mesh)
            continue
        alt = ai_mod.OffCall(call.personnel, call.kind, r["play"], None, call.formation, call.motion, strength=call.strength)
        if not _legal(alt) or (call.kind == "run" and not _run_ok(RUN_PLAYS[r["play"]], call.personnel)):
            continue
        gain = call_value(alt, perceived, blitz_seen) - here - situation_cost(call, alt, situation)
        if gain >= best_gain:
            best, best_gain = alt, gain
    if best is None:
        return None, None
    m = qb_know(best.play) if qb_know else None
    info = {"from": call.play, "to": best.play, "gain": round(best_gain, 1), "read": "man" if saw_man else "zone", "blitz_seen": blitz_seen,
            "read_ok": saw_man == true_man, "recall": round(_recall(qb_awareness, m), 2)}
    if rng.random() < info["recall"]:
        info["result"] = "ok"
        return best, info
    info["result"] = "forgot"
    return None, info


def _typical(man: bool) -> str:
    return "cover_1" if man else "cover_3"


def _legal(call) -> bool:
    try:
        ai_mod.validate_off_call(call)
    except ValueError:
        return False
    return True


def _run_ok(r, personnel) -> bool:
    from FootballEngine.playbook import OFF_PERSONNEL
    p = OFF_PERSONNEL[personnel]
    return not (r.min_rb and p.rb < r.min_rb) and r.carrier == "RB" and not r.trick and not r.option and not r.max_yards


def coverage_value(cov_id: str, kind: str) -> float:
    """Valeur d'une couverture pour la défense contre un type de jeu supposé (points pour la défense)."""
    cov = COVERAGES[cov_id]
    if kind == "run":
        return 8.0 * (cov.run_support - 0.8)
    return sum(w * cov.depth_strength.get(d, 0.0) for d, w in DEF_WEIGHTS.items()) + 0.3 * cov.pressure


def defense_audible(dcall, off_call, sheet: List[dict], quality: float, know_def, key: str):
    """
    La défense lit la formation et la motion (le type de jeu). Retourne (nouvel appel ou None, info).
    know_def : fonction (front, coverage, blitz) -> maîtrise moyenne des défenseurs (ou None) : c'est elle qui fait que la défense se souvient de l'audible.
    Le personnel, le front et le blitz restent ceux de l'appel d'origine.
    """
    rng = rng_for(key, "def")
    if rng.random() > DEF_OPPORTUNITY:
        return None, None
    seen = off_call.kind if rng.random() < read_accuracy(quality) else ("run" if off_call.kind == "pass" else "pass")
    here = coverage_value(dcall.coverage, seen)
    best, best_gain = None, DEF_MARGIN
    for r in sheet:
        if r["trigger"] != seen or r["coverage"] == dcall.coverage:
            continue
        gain = coverage_value(r["coverage"], seen) - here
        if gain >= best_gain:
            best, best_gain = r["coverage"], gain
    if best is None:
        return None, None
    m = know_def(dcall.front, best, dcall.blitz) if know_def else None
    info = {"from": dcall.coverage, "to": best, "gain": round(best_gain, 1), "read": seen, "read_ok": seen == off_call.kind,
            "recall": round(_recall(quality, m), 2)}
    if rng.random() < info["recall"]:
        info["result"] = "ok"
        return ai_mod.DefCall(dcall.personnel, best, dcall.blitz, dcall.tags, dcall.press and COVERAGES[best].family == "man", dcall.pass_est, dcall.front, dcall.show), info
    info["result"] = "forgot"
    return None, info
