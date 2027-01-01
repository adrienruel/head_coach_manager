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
  evaluation          0-100 : l'œil du GM pour ce que le moteur de match récompense. Tout GM juge les joueurs en partie sur ses préférences (les pondérations
                      d'attributs de sa philosophie) et en partie sur ce qu'il croit que le moteur récompense (Players/engine_weights.csv, voir
                      Teams/engine_fit.py) : un bon GM s'en fait une idée juste et s'y fie davantage, un GM faible se trompe (attributs surestimés ou oubliés,
                      à sa façon). Absent des anciens fichiers : tiré de façon stable depuis l'identifiant du GM.
  character_tolerance 0 = Trouble_Averse, 100 = Troublemaker_Risk_Taker : malus des joueurs à problèmes à la draft (Game/conduct.py)
"""
import zlib

import numpy as np
import pandas as pd

SKILLS = ["negotiation", "trading"]
PHILOSOPHY = ["future_orientation", "need_focus", "trade_activity", "pick_hoarding", "potential_focus"]
TRAITS = ["character_tolerance", "evaluation"]       # 0 = Trouble_Averse (fuit les joueurs à problèmes), 100 = Troublemaker_Risk_Taker (les accepte) : voir Game/conduct.py
EVAL_MEAN, EVAL_SD = 55.0, 20.0
FIT_MIN, FIT_MAX, FIT_FLOOR, FIT_CEIL = 0.30, 0.75, 25.0, 80.0          # part du jugement qui suit le moteur : tout GM le voit un peu, un bon GM davantage
ERR_MAX, ERR_MIN = 0.70, 0.10                                         # erreur de lecture du moteur (écart-type du log de chaque poids) : forte pour un GM faible, légère pour un bon
PRICE_EDGE = 0.08
TRADE_EDGE = 0.5
HIGH, LOW = 65, 35


PROGRESS_ATTRS = ("negotiation", "trading", "evaluation")    # les compétences d'un GM : elles progressent vers leur potentiel puis reculent avec l'âge (comme celles des coachs)
GM_RATE = 0.15                                               # part de l'écart au potentiel comblée chaque année
GM_DECLINE_AGE = 60                                          # à partir de cet âge, 0 à 2 points perdus par an et par compétence
SKILL_FLOOR, SKILL_CEIL = 10, 95
GM_TARGET_MEAN = {"negotiation": 60.0, "trading": 60.0, "evaluation": EVAL_MEAN}
MAX_SHIFT = 1.0                                              # recalage annuel maximal de la moyenne de la ligue (les GM ne dérivent pas vers 95)


def _gap(age, rng):
    """Marge de progression d'un GM : réelle chez un jeune GM, presque nulle après 55 ans."""
    if age <= 45:
        return float(rng.uniform(4, 14))
    if age <= 55:
        return float(rng.uniform(1, 8))
    return float(rng.uniform(0, 3))


def add_potentials(gm, rng):
    """Potentiel de chaque compétence (colonnes pot_*) pour un GM qui n'en a pas encore."""
    out = dict(gm)
    for a in PROGRESS_ATTRS:
        cur = evaluation(out) if a == "evaluation" else float(out[a])
        out[a] = int(round(cur))
        pot = out.get("pot_" + a)
        if pot is None or pot != pot:
            out["pot_" + a] = int(min(SKILL_CEIL, round(cur + _gap(int(out["age"]), rng))))
    return out


def progress(gm, rng):
    """Évolution annuelle d'un GM : chaque compétence se rapproche de son potentiel (plus lentement près du plafond), recul avec l'âge."""
    out = add_potentials(gm, rng)
    age = int(out["age"])
    for a in PROGRESS_ATTRS:
        cur, pot = float(out[a]), float(out["pot_" + a])
        gain = max(0.0, pot - cur) * GM_RATE * float(rng.uniform(0.5, 1.5)) * float(np.clip((96 - cur) / 25.0, 0.15, 1.0))
        value = cur + int(gain) + (1 if rng.random() < gain - int(gain) else 0)
        if age >= GM_DECLINE_AGE:
            value -= int(rng.integers(0, 3))
        out[a] = int(np.clip(value, SKILL_FLOOR, max(pot, cur, SKILL_FLOOR)))
    return out


def progress_frame(df, rng):
    """Progression annuelle de tous les GM (en poste ou libres), puis recalage de la moyenne de la ligue vers sa cible (au plus MAX_SHIFT par an)."""
    rows = [progress(r, rng) for r in df.to_dict("records")]
    out = pd.DataFrame(rows).reindex(columns=list(df.columns) + [c for c in list(PROGRESS_ATTRS) + ["pot_" + a for a in PROGRESS_ATTRS] if c not in df.columns])
    for a in PROGRESS_ATTRS:
        shift = float(np.clip(GM_TARGET_MEAN[a] - out[a].mean(), -MAX_SHIFT, MAX_SHIFT))
        if abs(shift) < 0.05:
            continue
        base = np.floor(shift)
        move = base + (rng.random(len(out)) < shift - base)
        out[a] = np.clip(out[a] + move, SKILL_FLOOR, SKILL_CEIL).astype(int)
        out["pot_" + a] = np.clip(np.maximum(out["pot_" + a] + move, out[a]), SKILL_FLOOR, SKILL_CEIL).astype(int)
    return out


def generate_gm(rng, name, gm_id):
    age = int(rng.integers(38, 70))
    out = {"gm_id": gm_id, "name": name, "age": age}
    for a in SKILLS:
        out[a] = int(np.clip(round(rng.normal(60, 15) + 0.1 * (age - 52)), 25, 95))
    for p in PHILOSOPHY + TRAITS:
        out[p] = int(np.clip(round(rng.normal(50, 22)), 0, 100))
    out["evaluation"] = int(np.clip(round(rng.normal(EVAL_MEAN, EVAL_SD)), 10, 95))
    return add_potentials(out, rng)


def evaluation(gm):
    """L'œil d'un GM (0-100) ; pour un GM sans cette colonne (anciennes parties), une valeur stable tirée de son identifiant."""
    try:
        value = float(gm["evaluation"])
        if value == value:
            return value
    except (KeyError, TypeError, ValueError):
        pass
    seed = zlib.crc32(str(gm.get("gm_id", "") if hasattr(gm, "get") else "").encode())
    return float(np.clip(round(np.random.default_rng(seed).normal(EVAL_MEAN, EVAL_SD)), 10, 95))


def eye_skill(gm):
    """L'œil du GM ramené à 0-1 (0 : 25 et moins, 1 : 80 et plus)."""
    return float(np.clip((evaluation(gm) - FIT_FLOOR) / (FIT_CEIL - FIT_FLOOR), 0.0, 1.0))


def fit_share(gm):
    """Part de l'évaluation d'un joueur qui suit le moteur de match (le reste suit les préférences de sa philosophie) : FIT_MIN pour un GM sans œil, FIT_MAX pour le meilleur."""
    return FIT_MIN + (FIT_MAX - FIT_MIN) * eye_skill(gm)


def eye_error(gm):
    """Erreur de lecture du moteur : chaque GM se fait SA propre idée de ce qui compte (attributs surestimés ou négligés, stable tant qu'il est en poste) ;
    écart-type, en logarithme, appliqué à chaque poids du moteur : ERR_MAX pour un GM sans œil, ERR_MIN pour le meilleur."""
    return ERR_MAX - (ERR_MAX - ERR_MIN) * eye_skill(gm)


VISION_SD = 12.0


def vision(gm):
    """
    Le football auquel croit ce GM : un schéma d'attaque et un de défense, avec ses nuances, tirés de façon stable depuis son identifiant. C'est lui qui fixe les profils
    de joueurs que le GM cherche quand son head coach n'a pas le poids d'imposer les siens (Teams/coach_philosophy.py).
    """
    from Coaches import coach_model as M
    rng = np.random.default_rng(zlib.crc32((str(gm.get("gm_id", "")) + "|vision").encode()))
    out = {}
    for side, table, keys in (("OFF", M.OFFENSE_SCHEMES, ("run_pass", "pass_depth")), ("DEF", M.DEFENSE_SCHEMES, ("blitz", "man_zone"))):
        scheme = list(table)[int(rng.integers(len(table)))]
        out[side] = {"scheme": scheme, **{k: float(np.clip(table[scheme].get(k, 50.0) + rng.normal(0, VISION_SD), 0, 100)) for k in keys}}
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
        "Actual_or_potential": pick(gm["potential_focus"], "Potential", "Neutral", "News"),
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
