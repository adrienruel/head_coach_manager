"""
Directeurs généraux (GM) des équipes IA (logique pure).

Attributs (0-100)
  negotiation  efficacité des négociations de salaires : un bon négociateur signe ses joueurs sous le prix du marché
               (jusqu'à -8 %) et un mauvais au-dessus (jusqu'à +8 %), en agents libres comme en re-signatures ;
  trading      efficacité dans les échanges : un bon GM exige davantage de valeur pour accepter (marges x1,5 à 100), un mauvais
               se laisse plus facilement convaincre (x0,5 à 0).
Philosophie (0-100) : elle fixe la philosophie de l'équipe (Teams/draft_philosophy.csv)
  future_orientation  0 = gagner maintenant, 100 = construire l'avenir
  need_focus          0 = meilleur joueur disponible, 100 = comble les besoins
  trade_activity      0 = n'échange presque jamais, 100 = très actif
  pick_hoarding       0 = remonte au classement de la draft, 100 = accumule les picks (recule)
  potential_focus     0 = joueurs prêts, 100 = potentiel
Trait (hors fichier de philosophie)
  character_tolerance 0 = Trouble_Averse, 100 = Troublemaker_Risk_Taker : malus des joueurs à problèmes à la draft (Game/conduct.py)
"""
import numpy as np

SKILLS = ["negotiation", "trading"]
PHILOSOPHY = ["future_orientation", "need_focus", "trade_activity", "pick_hoarding", "potential_focus"]
TRAITS = ["character_tolerance"]       # 0 = Trouble_Averse (fuit les joueurs à problèmes), 100 = Troublemaker_Risk_Taker (les accepte) : voir Game/conduct.py
PRICE_EDGE = 0.08
TRADE_EDGE = 0.5
HIGH, LOW = 65, 35


def generate_gm(rng, name, gm_id):
    age = int(rng.integers(38, 70))
    out = {"gm_id": gm_id, "name": name, "age": age}
    for a in SKILLS:
        out[a] = int(np.clip(round(rng.normal(60, 15) + 0.1 * (age - 52)), 25, 95))
    for p in PHILOSOPHY + TRAITS:
        out[p] = int(np.clip(round(rng.normal(50, 22)), 0, 100))
    return out


def _z(value):
    return float(np.clip((float(value) - 50.0) / 50.0, -1.0, 1.0))


def price_factor(negotiation):
    """Multiplicateur du salaire qu'un GM obtient : 0,92 pour le meilleur négociateur, 1,08 pour le pire."""
    return 1.0 - PRICE_EDGE * _z(negotiation)


def trade_scale(trading):
    """Multiplicateur des exigences d'une équipe lors d'un échange (0,5 à 1,5, 1,0 pour un GM moyen)."""
    return 1.0 + TRADE_EDGE * _z(trading)


def team_philosophy(gm):
    """Colonnes de Teams/draft_philosophy.csv déduites de la philosophie du GM."""
    def pick(value, high, mid, low):
        return high if value >= HIGH else (low if value <= LOW else mid)
    return {
        "Future_philosophy": pick(gm["future_orientation"], "Value_Future", "Neutral", "Value_Now"),
        "Trading_tendency": pick(gm["trade_activity"], "Heavy_Trader", "Neutral", "Light_Trader"),
        "Trading_direction": pick(gm["pick_hoarding"], "Trade_Down", "Neutral", "Trade_Up"),
        "Need_or_value": pick(gm["need_focus"], "Need", "Neutral", "Value"),
        "Actual_or_potential": pick(gm["potential_focus"], "Potential", "Neutral", "Actual"),
    }


def firing_probability(wins, games=17):
    """Probabilité de licenciement d'un GM selon le bilan de la saison (plus patient qu'avec un head coach)."""
    if wins <= 3:
        return 0.55
    if wins <= 5:
        return 0.30
    if wins <= 8:
        return 0.10
    return 0.02
