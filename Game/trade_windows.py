"""
Fenêtres d'échanges (logique pure) : à chaque étape de l'intersaison, puis chaque semaine de la saison jusqu'à la
deadline, on ouvre une étape d'échanges avant de continuer.
"""

TRADE_DEADLINE_WEEK = 9     # dernière semaine de matchs précédée d'une fenêtre d'échanges
OFFSEASON_PHASES = ("resign", "free_agency", "draft", "preseason")
LABELS = {"resign": "Re-signatures", "free_agency": "Free agency", "draft": "Draft", "preseason": "Avant-saison"}


def window(phase, week=0):
    """{'open': bool, 'label': str, 'detail': str} pour l'étape courante (`week` = semaines de matchs déjà jouées)."""
    if phase in OFFSEASON_PHASES:
        extra = " (les joueurs en fin de contrat ne peuvent pas être échangés)" if phase == "resign" else ""
        return {"open": True, "label": f"Échanges ouverts — {LABELS[phase]}", "detail": "Joueurs et picks" + extra}
    if phase == "season":
        if week < TRADE_DEADLINE_WEEK:
            return {"open": True, "label": f"Échanges ouverts — avant la semaine {week + 1}",
                    "detail": f"Dernière fenêtre : avant la semaine {TRADE_DEADLINE_WEEK}"}
        return {"open": False, "label": "Deadline des échanges passée",
                "detail": f"La dernière fenêtre était avant la semaine {TRADE_DEADLINE_WEEK}"}
    return {"open": False, "label": "Échanges fermés", "detail": ""}


def sim_target(done_week, requested, last_week):
    """
    Semaine visée par une simulation de plusieurs semaines. Une simulation groupée s'arrête avant la dernière
    fenêtre d'échanges (semaine TRADE_DEADLINE_WEEK - 1 jouée) pour ne pas la sauter.
    `requested` : nombre de semaines, 'regular' ou 'all'. Retourne (semaine visée, arrêtée_par_la_deadline).
    """
    target = last_week if requested in ("regular", "all") else min(last_week, done_week + int(requested))
    last_window = TRADE_DEADLINE_WEEK - 1
    if done_week < last_window < target:
        return last_window, True
    return target, False
