"""
Vivier de prospects : chaque poste génère plus de candidats que la classe n'en compte, puis les meilleurs (note + bruit de scouting) se déclarent à la draft.
C'est ce qui donne un plancher naturel aux rookies : un joueur très faible ne passe pas la sélection (sauf coup de chance, le bruit rend la coupe floue),
sans plancher artificiel ni empilement de notes identiques.
"""
BASE_COUNTS = {"QB": 25, "RB": 40, "FB": 7, "WR": 50, "TE": 25, "OL": 80, "DL": 60, "LB": 35, "CB": 50, "S": 35, "K": 10, "P": 10}     # taille de la classe, par poste   # OL 80 / DL 60 : classe en proportion des titulaires (5 OL contre 4 DL par équipe) ; à 70/70 les OL s'épuisaient (aucun OL libre >= 70 contre 35 DL)
OVERSAMPLE = 2.2                  # candidats générés / places dans la classe
SELECT_NOISE = 1.0                # écart-type du bruit de scouting ajouté à la note avant la sélection (points de l'échelle d'origine)


LETTERS = ("F", "D-", "D", "D+", "C-", "C", "C+", "B-", "B", "B+", "A-", "A", "A+")
ESPN = ((89, "A+"), (87, "A"), (85, "A-"), (83, "B+"), (81, "B"), (79, "B-"), (78, "C+"), (77, "C"), (76, "C-"), (75, "D+"), (74, "D"), (73, "D-"))     # note minimale de chaque lettre


def letters(values):
    """Attributs (50 à 99) en lettres, comme les médias les donnent."""
    step = (99 - 50) / 12
    return [LETTERS[int((v - 50) / step)] for v in values]


def espn_grade(values):
    """Note générale en lettre."""
    return [next((letter for least, letter in ESPN if v >= least), "F") for v in values]


def n(base):
    """Nombre de candidats à générer pour une classe de `base` joueurs."""
    return int(round(base * OVERSAMPLE))
