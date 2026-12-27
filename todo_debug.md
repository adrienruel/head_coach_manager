# Todo debug

Retours de jeu à corriger (26/12).

- [x] Tracés dans la end zone : les joueurs sortent du terrain sans réfléchir (les routes doivent tenir compte de la ligne de fond et des lignes de touche). **Fait** : receveurs et défenseurs freinent avant la ligne de fond et les lignes de touche (`sim2d.Body.inside`) ; au fond de l'en-but, le receveur glisse le long de la ligne. Seul le receveur visé peut encore sortir, en courant après un ballon trop long.
- [x] Facemask : le drapeau n'est pas fluide. Le jeu finit, les joueurs se replacent, PUIS le drapeau tombe ; il doit tomber pendant l'action. **Fait** : le mouchoir part au moment du plaquage. La faute n'est plus rejouée sur un deuxième alignement : juste l'annonce, puis l'action suivante.
- [x] Mon attaque est longue à se mettre en place (délai entre deux jeux, replacement des 11 joueurs). **Fait** : huddle et mise en place plus rapides : 3,9 s au lieu de 5,6 entre l'appel et la ligne, snap automatique 2 s après (3,2 avant), pause après l'action raccourcie.
- [x] Coup d'envoi : le kicker envoie toujours en touchback. Le coach choisit entre « full power » (distance) et « placement kick » (botté placé, vers la zone de retour). **Fait** : choix « Full power » ou « Placement kick » avant chaque coup d'envoi (`FootballEngine/kickoff_calls.py`), l'IA mélange les deux et le taux de touchbacks de la ligue reste à 22 %.
- [x] Faire entrer les remplaçants, voire la 2e et la 3e équipe, surtout en présaison et en blowout (règle de sortie des titulaires selon l'écart et le temps restant). **Fait** : règle `ai.garbage_tier` (écart et temps restant, 2e puis 3e équipe, retour des titulaires si l'écart fond) en plus de la rotation de présaison ; en match, Lineup > « Who plays » pour décider soi-même.
- [x] Scramble du QB : il n'est jamais sacké quand il scramble. Plaqué derrière la ligne, c'est un scramble de 0 yard (ou négatif), pas un sack. **Fait** : il glissait au sol avant même d'avoir passé la ligne ; il court maintenant jusqu'à la ligne, et rattrapé derrière elle c'est un sack. Il ne part plus en courant avec un défenseur libre sur lui.
- [x] Training camp et calendrier d'entraînement (training calendar) pas alignés : les semaines/jours du camp ne correspondent pas à ceux du calendrier. **Fait** : une seule date de début par semaine de camp (`season_calendar.camp_start`), le calendrier affiche « Training camp, week N » et s'arrête à la fin d'une semaine de camp tant que la ligue ne l'a pas jouée.
- [x] Mode OC : mon head coach n'appelle jamais de timeout (l'IA du HC devrait en demander quand c'est pertinent : fin de mi-temps, drive adverse qui s'emballe, clock à arrêter). **Fait** : le head coach demande ses temps morts en horloge normale et en horloge réelle (et le staff aussi quand on laisse finir le match) ; il peut en prendre un pour casser une série adverse qui s'emballe.

## Équilibrage décidé le 27 décembre

- [x] Beaters offensifs : ramenés de 18/16 à 10/9 points (couverture précise : 24 à 13). Mesuré sur les mêmes passes avec et sans tag, dans le moteur 2D : le bon tag vaut +1,75 yard (+3,4 avant), le mauvais -1,1 (-2,0 avant). La limite de l'alerte « Tags too strong » du Play designer a suivi (6).
- [x] Moteur simulé : l'écran redevient la réponse au blitz total, +1,8 yard (+0,6 avant ; +2,2 en 2D, la référence). Réglage : `SCREEN_BLITZ_YAC` dans `FootballEngine/resolve.py`.
- [x] Légendes : cinq fullbacks ajoutés (305 fiches). Bo Tallchester est lié au coureur Cato Whitlock : ils peuvent arriver dans la même draft.

- [x] Sacks du moteur 2D : ramenés vers 2,5 par équipe et par match (3,1 depuis que le QB rattrapé derrière la ligne compte comme un sack). Réglage : `SACK_BIAS`.

Moyenne de points par équipe après ces réglages : 22,2 dans le moteur simulé (23,8 avant), 21,7 en 2D (20,5 avant, écart dans le bruit de la mesure).
