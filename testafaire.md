# À tester

Correctifs du 28/12. Relancer le serveur (Python), puis Ctrl+F5 dans le navigateur (JS).

## Vérifié

- [x] **Temps morts adverses** : 900 matchs simulés. En défense, jamais avant 3:00 (4:00 s'il faut deux possessions) en horloge réelle. En attaque, l'IA menée ne les utilisait jamais : corrigé, elle les prend sous 2:00.
- [x] **Field goal de la gagne** : l'IA court maintenant presque toujours (elle lançait encore souvent). Corrigé aussi : à 3 secondes, en 4e tentative tout près du but, elle pouvait lancer au lieu de botter.
- [x] **Retour de punt** : 600 punts, 0 blocage du retourneur avant la réception (142 sans le correctif).
- [x] **Côté du terrain** : match 3D, 1er et 2e quart, 182 actions. Chaque équipe garde son sens, on change entre les quarts ; caméra TV, bancs et chaîne suivent. 3e et 4e quart pas joués à l'écran (même règle).
- [x] **Substitutions** : match 3D, 25 mises en place, aucun joueur n'entre après la sortie du huddle.
- [x] **Côté fort qui bascule au snap** : le staff choisissait le côté fort après avoir montré l'alignement (41 % des actions concernées). Il choisit avant.
- [x] **Scoring summary** : onglet en match (2D et pause 3D), à la fin du match et sur l'écran final 3D.
- [x] **Nom dans l'en-but** : celui de l'équipe à domicile aux deux bouts ; au Super Bowl et au Pro Bowl, chaque équipe garde le sien.
- [x] **Super Bowl** : remise du trophée puis MVP en 3D, MVP enregistré (saison complète jouée par le robot).
- [x] **Étiquettes sur la fiche** : MVP, SB MVP, SB Champ, OPOY, DPOY, OROY, DROY, All-Pro, Pro Bowl, avec les années.
- [x] **All-Pro et Pro Bowl** : à la production de la saison régulière, plus à la note. Nouvelles stats pour juger la ligne (pressions et sacks concédés, duels de course gagnés) et la couverture. Une saison déjà commencée ne les a que pour les matchs joués après la mise à jour.
- [x] **Créer un jeu en quatre étapes** : formation, shift (« Doubles TO Trips », règles Flip / Trade / Swap / Back over / Empty, ou à la main), motion dessinée, concept posé sur l'alignement au snap ; procédures réutilisables. Joué en 3D dans un match.
- [x] **Jeux dessinés retournés** : une fois sur deux, le moteur les jouait en miroir et un receveur perdait sa route. Corrigé.

## À regarder toi-même

- [ ] **Toss** (toss sweep, crack toss) : le QB lance le ballon en arrière au back parti au large. Vérifier le geste et la trajectoire en 3D, jamais vus à l'écran.
- [ ] **Traits cachés** : des mots (Exceptional, High, Medium, Weak) au lieu des chiffres avec ±, sur la fiche du joueur.
- [ ] **Maîtrise plus contrastée** (attaque) : les jeux peu connus baissent, les jeux bien connus montent. En passe rapide, un jeu mal appris raccourcit le tracé, comme en 2D. Regarder si l'écart te convient.
- [ ] Côté du terrain en 3e et 4e quart, et en prolongation.
- [ ] **Animation d'audible** (3D) : avant le snap, le QB se redresse, désigne les deux côtés et tape son casque ; bandeau « AUDIBLE: MESH → SCREEN ». Jamais vue à l'écran.
- [ ] **Audible** : le résultat de l'action dit « AUDIBLE: mesh → screen ». Le QB ne passe à une screen que s'il voit un blitz.
- [ ] **Huddle avant un punt** : il se forme à la ligne de scrimmage, pas là où le ballon tombe (un punt de chaque équipe).

## Limites connues

- Shift et motion : leur durée s'affiche dans l'éditeur, mais l'horloge du match ne la décompte pas encore.
- Field goal de la gagne : commencé à 1:40 ou moins, il part en général à 3 secondes. À 3:20, l'attaque arrive souvent en 4e tentative avant et botte plus tôt, ce qui est normal.
- Menée de 3 points (le FG ne fait qu'égaliser), l'IA joue comme avant.
- `test_show_blitz` (équilibre des faux blitz) échoue dans la suite complète et passe seul.

## En attente

- **Health check** : les saisons simulées après ces correctifs les utilisent, les précédentes non.
