# Todo debug

Retours de jeu à corriger (26/12).

- [ ] Tracés dans la end zone : les joueurs sortent du terrain sans réfléchir (les routes doivent tenir compte de la ligne de fond et des lignes de touche).
- [ ] Facemask : le drapeau n'est pas fluide. Le jeu finit, les joueurs se replacent, PUIS le drapeau tombe ; il doit tomber pendant l'action.
- [ ] Mon attaque est longue à se mettre en place (délai entre deux jeux, replacement des 11 joueurs).
- [x] Coup d'envoi : le kicker envoie toujours en touchback. Le coach choisit entre « full power » (distance) et « placement kick » (botté placé, vers la zone de retour). **Fait** : choix « Full power » ou « Placement kick » avant chaque coup d'envoi (`FootballEngine/kickoff_calls.py`), l'IA mélange les deux et le taux de touchbacks de la ligue reste à 22 %.
- [x] Faire entrer les remplaçants, voire la 2e et la 3e équipe, surtout en présaison et en blowout (règle de sortie des titulaires selon l'écart et le temps restant). **Fait** : règle `ai.garbage_tier` (écart et temps restant, 2e puis 3e équipe, retour des titulaires si l'écart fond) en plus de la rotation de présaison ; en match, Lineup > « Who plays » pour décider soi-même.
- [x] Scramble du QB : il n'est jamais sacké quand il scramble. Plaqué derrière la ligne, c'est un scramble de 0 yard (ou négatif), pas un sack. **Fait** : il glissait au sol avant même d'avoir passé la ligne ; il court maintenant jusqu'à la ligne, et rattrapé derrière elle c'est un sack. Il ne part plus en courant avec un défenseur libre sur lui.
- [ ] Training camp et calendrier d'entraînement (training calendar) pas alignés : les semaines/jours du camp ne correspondent pas à ceux du calendrier.
- [x] Mode OC : mon head coach n'appelle jamais de timeout (l'IA du HC devrait en demander quand c'est pertinent : fin de mi-temps, drive adverse qui s'emballe, clock à arrêter). **Fait** : le head coach demande ses temps morts en horloge normale et en horloge réelle (et le staff aussi quand on laisse finir le match) ; il peut en prendre un pour casser une série adverse qui s'emballe.
