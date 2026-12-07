"""
Mode d'une équipe : "win_now" (contender), "rebuild" (reconstruction) ou "balanced".

Le mode change ce qu'une équipe est prête à payer lors d'un échange :
  * win_now : les vétérans valent plus, les jeunes de moins de 25 ans un peu moins, les picks nettement moins
    (elle les cède volontiers pour renforcer son effectif tout de suite) ;
  * rebuild : les vétérans (surtout 29 ans et plus) valent beaucoup moins, les jeunes plus, les picks nettement plus
    (elle vend ses vétérans et réclame des picks).
Le mode vient du bilan, de la force de l'effectif, de l'âge des titulaires et de la philosophie de l'équipe
(`Future_philosophy` : Value_Now / Neutral / Value_Future).
"""
import numpy as np

WIN_NOW_THRESHOLD = 0.60
REBUILD_THRESHOLD = 0.32
PHILOSOPHY_SHIFT = {"Value_Now": 0.08, "Value_Future": -0.08}
PICK_MULTIPLIER = {"win_now": 0.80, "rebuild": 1.25, "balanced": 1.0}
LABELS = {"win_now": "Win now", "rebuild": "Reconstruction", "balanced": "Équilibré"}


def mode_score(win_pct_percentile, strength_percentile, avg_starter_age, philosophy="Neutral"):
    """
    Score entre 0 et 1 (1 = contender). `*_percentile` : 1 = meilleure équipe de la ligue, 0 = pire.
    Un effectif âgé pousse vers win_now (fenêtre qui se referme), un effectif jeune vers la reconstruction.
    """
    base = 0.55 * float(win_pct_percentile) + 0.45 * float(strength_percentile)
    age_shift = 0.05 * float(np.clip(avg_starter_age - 27.5, -2, 2))
    return float(np.clip(base + age_shift + PHILOSOPHY_SHIFT.get(philosophy, 0.0), 0.0, 1.0))


HOARD_FROM, HOARD_SLOPE, HOARD_MAX = 1.5, 0.25, 0.4


def hoard_push(share_ratio):
    """Poussée vers win_now d'une équipe qui détient `share_ratio` fois la part moyenne du capital de picks : au-delà de 1,5 x, elle doit les dépenser."""
    return float(np.clip((share_ratio - HOARD_FROM) * HOARD_SLOPE, 0.0, HOARD_MAX))


def classify(score):
    if score >= WIN_NOW_THRESHOLD:
        return "win_now"
    if score <= REBUILD_THRESHOLD:
        return "rebuild"
    return "balanced"


def age_multiplier(mode, age):
    """Multiplicateur de la valeur d'un joueur selon son âge et le mode de l'équipe qui l'évalue."""
    if mode == "win_now":
        return 1.15 if age >= 28 else (0.90 if age <= 24 else 1.0)
    if mode == "rebuild":
        if age >= 29:
            return 0.65
        if age >= 27:
            return 0.85
        return 1.20 if age <= 24 else 1.0
    return 1.0


def pick_multiplier(mode):
    return PICK_MULTIPLIER.get(mode, 1.0)


def describe(mode, record=None, strength_rank=None):
    parts = []
    if record:
        parts.append(f"bilan {record}")
    if strength_rank:
        parts.append(f"effectif n°{strength_rank}")
    detail = " · ".join(parts)
    effect = {"win_now": "paie plus pour les vétérans, moins pour les picks",
              "rebuild": "veut des picks et des jeunes, brade ses vétérans",
              "balanced": "valorise joueurs et picks normalement"}[mode]
    return f"{LABELS[mode]} ({detail}) : {effect}" if detail else f"{LABELS[mode]} : {effect}"
