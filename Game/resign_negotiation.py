"""
Patience d'un joueur pendant la négociation de sa re-signature.

Chaque offre refusée irrite le joueur : plus l'offre est basse par rapport à ce qu'il demande, plus la jauge d'irritation monte (une offre très basse la fait
bondir). Même une offre proche coûte un peu (marchander à répétition use sa patience). À 100 il refuse de re-signer et ira sur le marché ; la loyauté le rend plus patient :
un joueur loyal encaisse mieux les offres basses, un joueur peu loyal s'agace vite. Une offre acceptée ne coûte rien. L'état est remis à zéro chaque saison.
"""
LIMIT = 100.0
BASE_GAIN = 4.0                      # chaque offre refusée, même proche
SHORTFALL_GAIN = 90.0                # + 90 x (écart relatif)^1,2 : une offre 10 % trop basse ~ +10, 30 % ~ +25, 50 % ~ +43
LOYALTY_EDGE = 0.6                   # facteur 1,3 pour une loyauté de 0 ... 0,7 pour 100 (1,0 à 50)
MOODS = [(25, "Patient"), (50, "Wary"), (75, "Annoyed"), (100, "About to walk")]


def gain(shortfall, loyalty):
    """Hausse de l'irritation pour une offre refusée avec cet écart relatif (0 à 1) à ce qu'il demande, selon sa loyauté (0-100)."""
    s = max(0.0, min(1.0, float(shortfall)))
    factor = 1.3 - LOYALTY_EDGE * float(loyalty) / 100.0
    return float(round((BASE_GAIN + SHORTFALL_GAIN * s ** 1.2) * factor, 1))


def mood(irritation):
    for limit, label in MOODS:
        if irritation < limit:
            return label
    return MOODS[-1][1]


def state(save):
    """{player_id: {irritation, rounds}} de la saison en cours (remis à zéro si la saison a changé)."""
    neg = save.get("resign_neg")
    if not neg or neg.get("year") != save.get("year"):
        neg = save["resign_neg"] = {"year": save.get("year"), "players": {}}
    return neg["players"]


def get(save, player_id):
    return state(save).get(player_id, {"irritation": 0.0, "rounds": 0})


def walked(save, player_id):
    return get(save, player_id)["irritation"] >= LIMIT


def refuse(save, player_id, shortfall, loyalty):
    """Enregistre une offre refusée ; retourne (nouvelle irritation, hausse, a-t-il claqué la porte)."""
    p = state(save).setdefault(player_id, {"irritation": 0.0, "rounds": 0})
    from Game import skill_tree
    g = round(gain(shortfall, loyalty) * (skill_tree.LISTEN if skill_tree.owns(save, "listener") else 1.0), 1)          # Good Listener : il encaisse mieux
    p["irritation"] = float(min(LIMIT, p["irritation"] + g))
    p["rounds"] += 1
    return p["irritation"], g, p["irritation"] >= LIMIT


def view(save, player_id):
    p = get(save, player_id)
    return {"irritation": round(p["irritation"]), "mood": mood(p["irritation"]), "walked": p["irritation"] >= LIMIT, "rounds": p["rounds"]}
