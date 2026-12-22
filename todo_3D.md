# TODO — Préparer la 3D

Ordre décidé le 22/12/2026 : (1) finaliser le moteur 2D, (2) aligner l'abstrait sur le 2D, (3) définir et suivre les étapes vers la 3D.
Le 2D devient la référence de la simulation ; l'abstrait n'est qu'un substitut rapide. Voir aussi `todo_matchengine.txt` (état détaillé du 2D).

## État de départ (mesuré le 22/12/2026)
- Vitesse : abstrait 0,20 s par match, 2D 0,53 s (0,60 s avec trace) : le 2D est 2,7 fois plus lent (saison de 272 matchs : ~2,4 min contre ~54 s).
- Couverture : 69 courses sur 72 et 72 passes sur 73 jouées en 2D. Pas en 2D : `jet_sweep_left`, `jet_sweep_right`, `reverse`, `flea_flicker`.
  Tirés au sort comme en abstrait : distance des dégagements, field goals, touchbacks ; pénalités décidées avant l'action ; 9 % des sorties en touche.
- `python -m FootballEngine.compare2d 120 1` (mêmes graines) : match entier proche (points -4,5 %, actions -0,9 %), mais par famille de jeu :
  passes courtes +35 % de yards par dropback et 6,7 % de gains de 20 yards et plus (abstrait 0,4 %) ; intermédiaires -21 % ; profondes +34 % de complétions,
  +71 % de sorties en touche ; écrans -70 à -82 % ; courses intérieures +67 % de gains de 10 yards et plus.
  Les réglages de contexte par jeu (T2.CONCEPT_ADJ, T2.RUN_ADJ) compensent : mesh et verticals sont structurellement trop forts dans l'espace.
- Code : `plays2d.py` 1 963 lignes, `pass_2d` ~410 lignes en une seule fonction.
- Trace actuelle : positions x, y en décimètres par pas de 0,1 s, sans hauteur du ballon, orientation, état d'animation ni événements de contact typés.

## Étape 1 — Finaliser le 2D
- [ ] Mesure complète de l'écart 2D / abstrait par famille de jeu et par situation (1 000 matchs, mêmes graines) ; classer les corrections par poids.
- [ ] Corriger la géométrie à l'origine des écarts (mesh, verticals, passes courtes explosives, écrans, courses 10+), puis retirer les compensations CONCEPT_ADJ / RUN_ADJ.
- [ ] Jouer en 2D : jet sweeps, reverse, flea flicker.
- [ ] Équipes spéciales spatiales : dégagements (distance), field goals, touchbacks.
- [ ] Pénalités spatiales (tenue quand un bloqueur est battu, interférence sur un ballon disputé) : il faut pouvoir annuler une action jouée.
- [ ] Remplacer le tirage de 9 % de sorties en touche (Game._out_of_bounds) par des sorties réelles.
- [ ] Découper `run_2d` et `pass_2d` en étapes nommées (placement, protection, routes, lecture, lancer, réception, course après la prise) : points d'accroche de l'animation.
- [ ] Stabiliser les tests du 2D (test_2d_exploits.test_a_varied_game_plan_beats_the_ai, à revoir).
- [ ] Figer un schéma de trace versionné (voir étape 3).

## Étape 2 — Aligner l'abstrait sur le 2D
- [ ] Inverser `compare2d` : 1 000 matchs 2D = vérité ; recaler l'abstrait (resolve.py, Tuning) pour reproduire les distributions par famille et par situation.
- [ ] Test de non-régression à chaque changement du 2D (écarts maximaux tolérés par famille).
- [ ] Décider du sort des fonctions propres au 2D (jeux, fronts, couvertures, pressions créés par le joueur) : effet de substitution en abstrait, ou jeu uniquement en 2D.
- [ ] Décider si l'abstrait reste (health check, vitesse) ou disparaît (le 2D ne coûte que 2,7 fois plus).
- [ ] Refaire sur le 2D les mesures d'équilibre : systèmes avec effectifs adaptés (`Tests/scheme_fit_balance.py`), concepts (`FootballEngine/play_lab.py`, seuil « trop fort » des passes à revoir : la médiane a monté de 1,6 à 2,75 yards après les protections / routes d'option).
  Constats à vérifier en 2D : un effectif adapté vaut +5,6 à +11,5 points par match en attaque et +3,3 à +10,3 en défense (abstrait) ; l'écart entre systèmes adaptés est de 5 points en attaque (Wide Zone 24,7 contre Erhardt-Perkins 19,3) et de près de 8 en défense (Fangio 10,0 contre 4-3 Under 17,7) ;
  les passes réagissent peu au talent (QB, receveurs, ligne de passe) par rapport aux courses.

## Étape 3 — Chemin vers la 3D (hypothèses à valider)
- Rôle de la 3D : couche de rendu qui relit la trace du 2D (comme le replay 2D actuel). La simulation reste en Python et reproductible. Une physique 3D complète serait un autre projet.
- [ ] Schéma de trace v2 : hauteur du ballon, orientation des joueurs, état d'animation (course, plaquage, saisie, lancer, bloc), événements de contact typés, identité des joueurs (apparence).
- [ ] Choix du rendu : WebGL (Three.js) dans l'interface actuelle (le moins coûteux) ou moteur externe (Godot, Unity).
- [ ] Tranche verticale : une course intérieure animée avec des personnages de base.
- [ ] Bibliothèque d'animations et correspondance état -> animation.
- [ ] Caméras (derrière l'attaque, diffusion, rejeu), puis pré-snap et équipes spéciales.
- [ ] Taille des rejeux (compression), performance du rendu.
