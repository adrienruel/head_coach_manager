"""
Vivier de prospects : chaque poste génère plus de candidats que la classe n'en compte, puis les meilleurs (note + bruit de scouting) se déclarent à la draft.
C'est ce qui donne un plancher naturel aux rookies : un joueur très faible ne passe pas la sélection (sauf coup de chance, le bruit rend la coupe floue),
sans plancher artificiel ni empilement de notes identiques.
"""
BASE_COUNTS = {"QB": 25, "RB": 40, "WR": 50, "TE": 25, "OL": 80, "DL": 60, "LB": 35, "CB": 50, "S": 35, "K": 10, "P": 10}     # taille de la classe, par poste   # OL 80 / DL 60 : classe en proportion des titulaires (5 OL contre 4 DL par équipe) ; à 70/70 les OL s'épuisaient (aucun OL libre >= 70 contre 35 DL)
OVERSAMPLE = 2.2                  # candidats générés / places dans la classe
SELECT_NOISE = 1.0                # écart-type du bruit de scouting ajouté à la note avant la sélection (points de l'échelle d'origine)


def n(base):
    """Nombre de candidats à générer pour une classe de `base` joueurs."""
    return int(round(base * OVERSAMPLE))
