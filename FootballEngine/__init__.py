"""
FootballEngine : moteur de match indépendant de toute représentation.

    roster / playbook   données (joueurs, coachs) et vocabulaire tactique (personnels, jeux, couvertures, tags)
    resolve             résolution d'une action (course, passe avec lectures du QB, coups de pied)
    ai                  choix des appels : attaque, défense (qui devine sans connaître le jeu), situations de 4e essai
    game                déroulement d'un match (downs, temps, possessions, score) -> flux de PlayEvent
    events              événements structurés (JSON) : seul contrat avec les renderers
    render_text         renderer texte ; les renderers 2D / 3D consommeront les mêmes événements
    balance             simulation de milliers de matchs et indicateurs d'équilibrage
"""
from FootballEngine.events import PlayEvent  # noqa: F401
from FootballEngine.game import Game, simulate_game  # noqa: F401
