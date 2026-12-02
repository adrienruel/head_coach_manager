"""
Moteur de jeu : pilote l'offseason (re-signatures, free agency, draft), les échanges, la saison et les presets pour
une équipe humaine (ou, sans interface, pour toutes les équipes).

Ce fichier est une façade : le code vit dans des modules cohérents, tous réexportés ici pour que le serveur, les tests
et les scripts puissent continuer à écrire `engine.fonction(...)`.

    core       sauvegarde, tâches longues, données, marché des salaires, contrats
    views      effectif, fiche joueur, besoins par poste
    lifecycle  démarrage, presets, intersaison, économie
    offseason  re-signatures et free agency par enchères
    draft_api  draft côté jeu (la logique est dans Draft/session.py)
    season     saison, forme/blessures, prolongations, résultats
    trade_api  échanges de joueurs et de picks

Toutes les fonctions supposent que le répertoire courant est la racine du projet.
"""
from Game import coach_hiring, gm_requests, modes, core, draft_api, lifecycle, offseason, scenarios, scouting_api, season, staff, trade_api, views
from Game import economy, free_agency as FA, player_status as PS, player_trading as PT, presets, team_mode, trade_windows  # noqa: F401

for _module in (core, views, lifecycle, offseason, draft_api, season, trade_api, scenarios, staff, coach_hiring, modes, gm_requests, scouting_api):
    for _name, _value in vars(_module).items():
        if not _name.startswith("__"):
            globals().setdefault(_name, _value)
del _module, _name, _value
