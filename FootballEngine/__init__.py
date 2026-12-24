"""
FootballEngine : moteur de match indépendant de toute représentation.

    roster / playbook   données (joueurs, coachs) et vocabulaire tactique (personnels, jeux, couvertures, tags)
    resolve             résolution d'une action (course, passe avec lectures du QB, coups de pied)
    ai                  choix des appels : attaque, défense (qui devine sans connaître le jeu), situations de 4e essai
    game                déroulement d'un match (downs, temps, possessions, score) -> flux de PlayEvent
    events              événements structurés (JSON) : seul contrat avec les renderers
    render_text         renderer texte ; les renderers 2D / 3D consommeront les mêmes événements
    balance             simulation de milliers de matchs et indicateurs d'équilibrage
    geometry / sim2d / plays2d   moteur 2D (Game(engine="2d")) : alignements, noyau spatial, jeux joués dans l'espace (+ trace)
    compare2d / view2d  calibrage 2D contre le moteur abstrait ; replay HTML des traces
"""
# pandas 3 stocke les textes en Arrow par défaut : lecture élément par élément ~2-3 fois plus lente ; le jeu lit surtout ligne par ligne.
try:
    import warnings as _w
    import pandas as _pd
    with _w.catch_warnings():
        _w.simplefilter("ignore")
        _pd.options.future.infer_string = False
except Exception:
    pass

from FootballEngine.events import PlayEvent  # noqa: F401
from FootballEngine.game import Game, simulate_game  # noqa: F401
import gc as _gc
_gc.set_threshold(200_000, 50, 100)          # des millions de petits objets vivants (joueurs, maîtrises, actions) : le ramasse-miettes les parcourait sans cesse (~10 % du temps d'une saison)
