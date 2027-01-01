"""
Ce que le moteur de match récompense vraiment, poste par poste (Players/engine_weights.csv).

La note d'un joueur (Players/Players_weights.csv) pèse les attributs à la main ; le moteur, lui, en récompense certains plus que d'autres (course
des OL avant la passe, couverture en zone des CB avant la couverture à l'homme...). Les poids du fichier viennent d'une régression sur 24 000 matchs
d'effectifs tirés au hasard (marge de points ~ moyenne des attributs des titulaires de chaque poste ; seuls les attributs significatifs, normalisés).
Tout GM mélange ce qu'il croit que le moteur récompense à ses préférences (philosophie) ; un GM à l'œil (Teams/gm_model.evaluation) s'en fait une idée juste
et s'y fie davantage, un GM faible déforme ces poids à sa façon (attributs surestimés ou oubliés) : ses équipes recrutent alors des joueurs qui plaisent plus qu'ils ne font gagner.
"""
import os
import zlib

import numpy as np
import pandas as pd

PATH = "Players/engine_weights.csv"
GMS_PATH = "Teams/gms.csv"
_CACHE = {"mtime": None, "weights": {}}


def engine_weights():
    """{poste: {attribut: poids}} (poids normalisés à 1) ; vide sans fichier."""
    if not os.path.exists(PATH):
        return {}
    mtime = os.path.getmtime(PATH)
    if _CACHE["mtime"] != mtime:
        df = pd.read_csv(PATH, sep=";")
        _CACHE.update(mtime=mtime, weights={pos: dict(zip(g["attribute"], g["weight"])) for pos, g in df.groupby("Position")})
    return _CACHE["weights"]


def position_scales():
    """{poste: points de marge par match pour +1 point sur tous les attributs récompensés de la moyenne des titulaires} : l'importance du poste pour le moteur."""
    if not os.path.exists(PATH):
        return {}
    df = pd.read_csv(PATH, sep=";")
    return dict(df.groupby("Position")["scale"].first()) if "scale" in df.columns else {}


class Eye(float):
    """L'œil d'un GM : une part (le float lui-même, 0 à 1) de son jugement suit le moteur, tel qu'il le comprend (`sigma` : erreur de lecture, `key` : son identifiant,
    qui fixe SES erreurs). Un simple float (sans erreur) reste accepté partout."""

    def __new__(cls, share, sigma=0.0, key=""):
        obj = super().__new__(cls, share)
        obj.sigma, obj.key = float(sigma), str(key)
        return obj

    def __reduce__(self):
        return (Eye, (float(self), self.sigma, self.key))


def perceived_engine(position, eye):
    """Ce que ce GM croit que le moteur récompense à ce poste : les poids du moteur, chacun déformé par une erreur propre au GM (log-normale d'écart-type
    `sigma`, tirée de façon stable par GM, poste et attribut), renormalisés."""
    engine = engine_weights().get(position)
    if not engine:
        return None
    sigma = float(getattr(eye, "sigma", 0.0))
    if sigma <= 0:
        return dict(engine)
    key = zlib.crc32(str(getattr(eye, "key", "")).encode())
    out = {a: w * float(np.exp(sigma * np.random.default_rng([key, zlib.crc32(f"{position}|{a}".encode())]).standard_normal())) for a, w in engine.items()}
    total = sum(out.values())
    return {a: w / total for a, w in out.items()}


def blend(weights, position, fit):
    """Poids d'équipe (Series normalisée) mélangés à ceux que le GM croit récompensés par le moteur, à raison de `fit` (0 : inchangés, 1 : ceux du moteur)."""
    engine = perceived_engine(position, fit)
    if not engine or fit <= 0:
        return weights
    keep = dict(engine)
    out = (1.0 - fit) * weights.reindex(sorted(set(weights.index) | set(keep)), fill_value=0.0)
    for a, w in keep.items():
        out[a] = out.get(a, 0.0) + fit * w
    return out / out.sum()


def user_team():
    """L'équipe dont VOUS tenez le poste de GM (modes GM et GM + Coach, ou carrière qui le permet), sinon None : ses évaluations restent les vôtres, sans l'œil d'un GM IA.
    À appeler dans le processus principal (la partie en cours est lue via Game.core, y compris la simulation sans humain)."""
    try:
        from Game import core, modes
        save = core.load_save()
        if save.get("team") and modes.controls_gm(save):
            return save["team"]
    except (ImportError, OSError, ValueError, KeyError, TypeError):
        pass
    return None


def gms_by_team(exempt=None):
    """{équipe: ligne de son GM}, sans l'équipe `exempt` (la vôtre, si vous en êtes le GM)."""
    if not os.path.exists(GMS_PATH):
        return {}
    df = pd.read_csv(GMS_PATH)
    return {r["Team"]: r for r in df[df["Team"].fillna("") != ""].to_dict("records") if r["Team"] != exempt}


def team_fits(exempt=None):
    """{équipe: part de l'évaluation qui suit le moteur} d'après le GM en poste ; vide sans fichier de GM. `exempt` : équipe sans œil (la vôtre)."""
    from Teams import gm_model
    return {t: Eye(gm_model.fit_share(r), gm_model.eye_error(r), r.get("gm_id", t)) for t, r in gms_by_team(exempt).items()}
