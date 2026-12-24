"""
Surenchères de la free agency : avant de clore la semaine, l'agent de chaque joueur que vous visez vous rappelle si quelque chose coince.

Trois situations pour une offre :
  * vous êtes devant : rien à faire, il signe avec vous à la fin de la semaine (prix minimum ou 2e offre + 2 %, comme avant) ;
  * une autre équipe est devant (« outbid ») : vous voyez son offre et vous pouvez surenchérir RAISES fois. Les rivales répondent jusqu'à leur limite, que vous ne voyez pas.
    Un gros saut peut en faire renoncer une, mais une surenchère est ferme : si vous l'emportez, vous payez ce que vous avez annoncé ;
  * personne n'atteint son prix (« counter ») : si votre offre est assez proche il la prend, sinon il propose un prix entre sa demande et celle de la semaine prochaine.

Les limites des rivales sont tirées une fois, à l'ouverture des appels (`free_agency.team_offers`), et gardées dans save["fa"]["war"] : recharger la page ne change rien.
Tout est en « valeur pour le joueur » (salaire x crédit de la garantie et de la durée, Game/guarantees.py) pour comparer des contrats différents.
"""
import zlib

import numpy as np

from Game import free_agency as FA
from Game import guarantees as GU

RAISES = 3                         # surenchères possibles par joueur et par semaine
LOWBALL = 0.70                     # sous 70 % de sa demande, l'agent ne note même pas l'offre
MIN_STEP = 0.01                    # une surenchère doit dépasser l'offre en tête d'au moins 1 %
ANSWER = (0.02, 0.05)              # une rivale répond 2 à 5 % au-dessus de vous (jamais au-delà de sa limite)
JUMP_FREE, JUMP_SLOPE, JUMP_MAX = 0.06, 0.5, 0.06     # effet d'un gros saut : au-delà de +6 %, il entame la limite des rivales, de 6 % au plus
READ_RIGHT = 0.75                  # fiabilité de ce que votre staff croit savoir de la marge de la rivale
READS = ["near their limit", "still have some room", "want him badly"]


def enabled(save):
    return bool(save.get("bidding_calls", True))


def rng_for(save, week, pid, tag="war"):
    return np.random.default_rng(zlib.crc32(f"{tag}-{save['year']}-{week}-{pid}".encode()))


def _standing(rivals, value):
    """Offre en tête chez les rivales : (équipe, valeur). Elle n'annonce que ce qu'il faut pour vous battre ; ni sa limite ni celle des autres ne se lisent dedans."""
    top = max(rivals, key=lambda o: (o["max"], o["tiebreak"]))
    return {"team": top["team"], "value": float(min(top["max"], value))}


def _read(rng, case):
    """Ce que votre staff pense de la marge de la rivale en tête (vrai trois fois sur quatre)."""
    top = next(o for o in case["rivals"] if o["team"] == case["standing"]["team"])
    room = top["max"] / case["standing"]["value"] - 1
    level = 0 if room < 0.04 else 1 if room < 0.12 else 2
    if rng.random() > READ_RIGHT:
        level = int(np.clip(level + rng.choice([-1, 1]), 0, 2))
    return READS[level]


def open_case(p, bid, credit, rivals, week, rng, raises=RAISES):
    """
    Situation d'un joueur visé. p : dict du joueur (asking, market...) ; bid : votre offre {max, years, guarantee} ; credit : son crédit, promesses comprises ;
    rivals : offres des équipes IA (free_agency.team_offers).
    """
    value = float(bid["max"]) * credit
    rivals = [o for o in rivals if o["max"] >= p["asking"]]
    case = {"status": "lead", "kind": None, "asking": float(p["asking"]), "rivals": rivals, "standing": None, "left": raises, "raises": raises, "value": value,
            "firm": False, "agreed": False, "counter": None, "read": None, "log": []}
    if rivals:
        top = max(o["max"] for o in rivals)
        if value < p["asking"] or top > value:
            case.update(status="open", kind="outbid", standing=_standing(rivals, max(p["asking"], value) * (1 + rng.uniform(*ANSWER))))
            case["read"] = _read(rng, case)
        return case
    if value < p["asking"]:
        counter = float(round((p["asking"] + FA.lowered_asking(p["asking"], p["market"], week, rng)) / 2, -3))
        if value >= counter:
            case.update(kind="counter", firm=True, agreed=True)
            case["log"].append("Nobody met his price, so he takes your offer.")
        else:
            case.update(status="open", kind="counter", counter=counter)
    return case


def needed(case):
    """Valeur à atteindre pour que l'agent écoute."""
    return case["counter"] if case["kind"] == "counter" else case["standing"]["value"] * (1 + MIN_STEP)


def raise_offer(case, value, rng):
    """Votre surenchère (`value` : valeur pour le joueur, au moins `needed`). Modifie le cas ; il finit en « lead », reste « open » ou, après la dernière, en « lost »."""
    case["value"], case["firm"] = float(value), True
    if case["kind"] == "counter":
        case.update(status="lead", agreed=True)
        case["log"].append("Deal: he signs with you at the end of the week.")
        return case
    before = case["standing"]
    jump = value / before["value"] - 1
    scare = 1 - float(np.clip(JUMP_SLOPE * (jump - JUMP_FREE), 0.0, JUMP_MAX))
    out = []
    for o in case["rivals"]:
        o["max"] = float(o["max"] * scare)
        if o["max"] <= value:
            out.append(o["team"])
    case["left"] -= 1
    still = [o for o in case["rivals"] if o["max"] > value]
    if not still:
        case.update(status="lead", standing=None, read=None)
        case["log"].append(f"The {before['team']} drop out: he signs with you at the end of the week.")
        return case
    case["standing"] = _standing(still, value * (1 + rng.uniform(*ANSWER)))
    if before["team"] in out:
        case["log"].append(f"The {before['team']} drop out, but the {case['standing']['team']} go higher.")
    else:
        case["log"].append(f"The {case['standing']['team']} answer.")
    if case["left"] <= 0:
        case.update(status="lost", read=None)
        case["log"].append(f"His agent stops there: he picks the {case['standing']['team']}.")
    else:
        case["read"] = _read(rng, case)
    return case


def inside(case, rng):
    """Inside Man (Game/skill_tree.py) : le salaire autour duquel la rivale en tête s'arrêtera, à 3 % près ; None si personne n'est devant vous."""
    if not case["standing"]:
        return None
    top = next(o for o in case["rivals"] if o["team"] == case["standing"]["team"])
    return float(round(top["max"] / top["credit"] * rng.uniform(0.97, 1.03), -5))


def walk_away(case):
    case["status"] = "out"
    return case


def pending(war):
    return [pid for pid, c in (war or {}).get("cases", {}).items() if c["status"] == "open"]


def credit_terms(age, risk, charm):
    """De quoi recalculer le crédit dans l'interface : crédit = (base + slope x garantie) x years[durée]."""
    zero = GU.credit(0.0, GU.preferred_years(age), age, risk)
    return {"base": zero, "slope": GU.credit(1.0, GU.preferred_years(age), age, risk) - zero,
            "years": [GU.credit(GU.REF_PCT, y, age, risk) * charm for y in range(1, 6)]}
