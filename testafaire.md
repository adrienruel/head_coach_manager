# À tester

Correctifs du 28/12. Relancer le serveur (Python), puis Ctrl+F5 dans le navigateur (JS).

## En match

- [ ] **Temps morts adverses** : mené d'un score, l'IA ne doit plus les utiliser avant les 3 dernières minutes en défense (4 s'il lui faut deux possessions), 2 en attaque.
- [ ] **Field goal de la gagne** : l'adversaire à égalité ou mené de 1 ou 2 points, déjà à 35 yards ou moins de ton en-but, sous 4:00 : il doit courir, laisser tourner le chrono et botter à la fin, sans no huddle ni temps mort.
- [ ] **Retour de punt** : le retourneur ne bloque plus le gunner avant d'avoir le ballon.
- [ ] **Côté du terrain** : les équipes ne changent plus de côté à chaque possession (seulement aux changements de quart). Vérifier aussi les bancs, les coachs, la chaîne et la caméra TV.
- [ ] **Substitutions** : plus de changement de joueurs visible après la sortie du huddle.

Les deux points d'affichage (côté du terrain, substitutions) n'ont **jamais été vérifiés à l'écran**.

## Limites connues

- Field goal de la gagne, simulé sur 150 fins de match : à 1:40 du terme, le FG part en général à 3 secondes de la fin. À 3:20, l'attaque arrive souvent en 4e tentative avant et botte plus tôt, ce qui est normal.
- Menée de 3 points (le FG ne fait qu'égaliser), l'IA joue comme avant.

## En attente

- **Maîtrise (plus de variance)** : pas poussée. `test_engine_agreement` échoue avec (écart à 1,20 fois la tolérance). Choix à faire : relever le seuil `UNLEARNED_FROM` dans le moteur 2D vers 40 (passe de justesse, 0,99), réduire le contraste, ou attendre.
- **Suite de tests complète** : pas relancée sur ce code ; seuls les modules touchés l'ont été.
- **Health check** : les saisons simulées après ces correctifs les utilisent, les précédentes non.
