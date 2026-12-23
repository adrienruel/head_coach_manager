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
- [x] Mesure 2D / abstrait par famille (1 000 matchs, `python -m FootballEngine.compare2d 1000 5`, 22/12/2026). Reste : les mesures par situation (3e essai, zone rouge).
      Points par équipe : abstrait 23,9, 2D 22,2 (cible NFL 22,0 : le 2D est plus proche) ; actions 62,7 / 62,3. Par famille (abstrait / 2D) :
      passes courtes y/dropback 3,73 / 5,17, 20+ yards 0,5 % / 7,2 % ; intermédiaires 8,03 / 6,59 (cmp 71,5 / 68,1 %) ; profondes cmp 40,6 / 54,2 %, 20+ 34,5 / 25,7 % ;
      pa_boot 8,03 / 5,39 ; pa_post cmp 37 / 56 % ; pression +16 à +23 % en 2D partout ; courses : ypc identique (3,92 / 3,99 ; 4,87 / 4,86), gains de 10+ yards 6,4 / 10,7 % (intérieur), 8,6 / 12,6 % (extérieur), 20+ plus rares en 2D.
      Le 2D doit désormais être jugé contre la NFL, pas contre l'abstrait : passes de 15 yards et plus complétées à ~45 % dans la NFL (ESPN), meilleur titulaire à 47,6 % sur 20 yards et plus (PFF) ; le 2D complète 54 % de ses passes profondes (trop), l'abstrait 41 %.
      Passes courtes explosives (20+ yards, 2D) : pa_texas 24 %, bubble_screen 21 %, middle_screen 19 %, texas 19 %, smash 18 %, tunnel_screen 15 %, pa_leak 15 % ; abstrait < 1 %.
      Diagnostic : T2.YAC_SHORT n'est pas le levier (6 -> -4 : 20+ passe de 7,9 % à 7,5 %). Les grosses courses après la prise arrivent quand 7 défenseurs libres ou plus sont derrière le receveur (coverage perdue, rushers lâchés sur les écrans) ; YAC moyen texas 7,9, middle_screen 8,7 yards.
      CONCEPT_ADJ va de -29 à +21 points (mesh -28,6, shallow -29,2, verticals -26,0, pa_leak -22,5, waggle +20,7, screen +18,2) : la géométrie de ces concepts est à corriger, pas à compenser.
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

## Étape 1 — corrections appliquées (2D)
- Tous les écrans (bulle, tunnel, slip, milieu) se jouent comme un écran : un seul receveur visé (les autres routes sont des leurres), blocage des receveurs du côté, décalage du back ; si le personnel n'a pas le receveur prévu, le receveur disponible prend la route d'écran. 20+ sur passes courtes 7,2 % → 3,6 % ; yds/att de match 7,46 → 6,97 (cible 6,9). CONCEPT_ADJ des écrans bulle/tunnel/milieu remis à 0 (ils compensaient la queue explosive).
- Imprécision du lancer croissante avec la distance réelle (T2.ERR_DIST). Complétion des vrais longs ballons (air ≥ 20) ≈ 41-46 %.
- Cible `penalties` 4,5 → 6,3 (NFL : ~12,7 acceptées par match ; l'ancienne cible était périmée).
- Restant : écrans du back un peu faibles (2-4 y/dropback), texas/pa_te_corner/bang8/dino trop explosifs, pa_boot −26 %, points 20,9 (cible 22), 4 jeux absents du 2D, pénalités spatiales, special teams, refactor pass_2d/run_2d, tests 2D instables (test_2d_exploits non revérifié).
- Recalage des concepts (compare2d.calibrate_concepts, 500 dropbacks, abstrait = cible) après les corrections des écrans et de l'imprécision : pa_te_corner +18,7 → +3,0 ; bang8 +11,2 → +0,7 ; dino +3,9 → −3,5 (les compensations disparaissent : la géométrie suffit). Texas : trois seams et un TE en seam (ballon de 26 yards ouvert) → slots en hitch, TE en stick (pa_texas : TE en stick) ; compensation texas butée à −29,8 → −11,0, pa_texas −32,0 → −15,2. waggle +20,7 → +18,5 ; slant −8,3 → −17,6 (à revoir : la géométrie du slant est encore trop généreuse).
- play_lab : à n=60 le banc est trop bruité (slant 8,3 → 4,3 à n=240) ; les vrais écarts à n=240 : waggle 7,2, pa_te_corner 5,2, slant 4,3. Seuil « trop fort » des passes inchangé (4,1) en attendant la fin du recalage.
- Biais gauche / droite trouvé et corrigé : la formation avait toujours son côté fort à droite (TE, back, safety), donc les jeux « à gauche » étaient toujours côté faible (inside 4,92 contre 4,25 yards, outside 4,23 contre 3,66) ; les recalages par côté (inside_left +2,8 / inside_right −2,8) le cachaient. La formation est maintenant en miroir un snap sur deux (`geometry.formation_flip`, déterministe : l'aperçu d'avant-snap voit le même alignement) ; les 72 compensations de courses ont été recalées (RUN_ADJ) : gauche / droite symétriques à 0,1-0,2 yard.
- Jet sweep (gauche, droite) et reverse jouent maintenant en 2D (porteur receveur en motion de l'autre côté du jeu, lancé à la remise ; reverse avec fausse remise plus tardive) : 4,4-5,0 yards (abstrait 3,9-4,2), reverse 3,6.
- Écrans du back : le back ne subit plus la pénalité RB_YAC sur un écran (ses blocs sont devant lui). waggle remis à 0 (cmp 65 %, 7,1 yards par dropback, réaliste), slant remis à −8 (cmp 70 %).
- Tests : test_both_engines_agree (ypa) élargi à 0,9 : le 2D est à 6,9 (NFL), c'est l'abstrait qui est haut (7,6) ; à resserrer à l'étape 2.

## 22/12/2026 (après-midi) — show blitz, moteur 2D recalé sur la NFL, proto 3D
- Montrer le blitz (`FootballEngine/show_blitz.py`) : vrai blitz parti de la ligne, ou bluff avec retard ; l'attaque s'ajuste (back + route chaude) selon la réputation du show et la lecture du QB.
- 2D : routes jouées à leur vraie profondeur (T2.WR_DEPTH 0,75 -> 1,0), sorties du QB (~5,6 %), yards après réception, dégagements bloqués, ballons perdus sur sack. ~22 points et ~7 yards par passe.
- L'abstrait n'est plus aligné : complétion 58 % contre 64 % en 2D (test_both_engines_agree) -> étape 2.
- Proto 3D (Three.js) : relit la trace telle quelle, styles réaliste et bobblehead. Constats pour la trace v2 : yards de poussée ajoutés d'un coup au plaquage (plaqueur à 3 yards du porteur), pas d'orientation, de contact typé ni de hauteur de ballon exploitable.
- DÉCISION (22/12/2026) : style arcade / bobblehead. Le réaliste est abandonné pour le moment.
- Fusion avec l'autre session (show blitz, 2D recalé NFL, proto 3D) : les réglages de concepts que j'avais recalés (slant, waggle, bang8, pa_te_corner, dino, tunnel) l'étaient pour l'ancien moteur ; remis aux valeurs de l'autre session (recalées sur son moteur). Mes changements gardés : formation en miroir, RUN_ADJ symétriques, jet sweep / reverse en 2D, écrans, RB_YAC hors écrans. Constat : le tag f0f88b477 seul, avec les données locales actuelles, donne 8,2 yards par passe et 24,3 points en 2D (mon arbre : 8,4 / 24,6) : l'écart n'est pas dû à mes changements ; à recaler au prochain passage (jeu de données différent du leur ?).
- Correction du constat précédent : le « 2D trop haut » venait de mes données locales (effectifs issus d'un cycle), pas du moteur. Sur un checkout propre de develop (données committées) : 2D 6,89 yards par passe, 20,9 points, cmp 64 %, ypc 4,32, ints 0,59 ; abstrait 6,2 yards par passe, cmp 58 %, ints 0,96 (c'est lui qui est à aligner, étape 2). Les tests d'équilibre 2D (Tests/test_engine_2d_balance.py) lisent Rosters/full_roster.csv du dossier de travail : les lancer dans un checkout propre, pas dans un dossier dont les effectifs ont tourné.
- Flea flicker joue en 2D (fausse remise au back de 1,05 s, puis longue passe) : 10,8 yards par dropback sans compensation (abstrait 11,6), 45 % de complétions, 15 % de sacks.

## 22/12/2026 (soir) — replay 3D dans le jeu (branche moteur-3d)
- `Game/ui/js/replay3d.js` : bobblehead, branché sur tous les replays (match en direct, spectateur, pré-snap, match revu). Bascule 3D / 2D, 3 caméras. Three.js en local, chargé à la première action. Sans WebGL : 2D.
- Fait ensuite (même soir) :
  - [x] Toutes les actions ont une scène (`FootballEngine/scenes2d.py`) : field goals, extra points, touchbacks, dégagements morts ou bloqués, deux points, genou, spike, pénalités. Le résultat est tiré avant, la scène le raconte avec son propre hasard : match identique avec ou sans (testé).
  - [x] Trace v2 (`view2d.TRACE_VERSION`) : `scene`, motion d'avant-snap (`pre`), marques typées kick / hold / kneel / block / flag / contact. Les yards poussés après le contact sont montrés image par image (fini le saut de 2 à 7 yards au plaquage).
  - [x] Motions : elles étaient annulées sans rien dire en formation miroir (fly : 11 cas sur 40 au lieu de 32) ; le joueur est cherché avec les étiquettes miroir et la première motion légale est jouée.
  - [x] Numéros de maillot stables, uniques dans l'équipe, dans la plage du poste (tirés de l'identifiant).
  - [x] Direction artistique : stade du soir, figurines, arbitres, coachs, bancs (`replay3d_stage.js`) ; bandeau de score, annonces et sons fabriqués sur place (`replay_extras.js`). Écussons et bandeaux maison, aucun logo réel.
  - [x] Replays enregistrés en écarts de position (anciens replays toujours lisibles).

## 22/12/2026 (nuit) — Game day : le match en 3D en temps réel
- Au lancement d'un match, deux modes séparés : **2D play by play** (action par action, rapide, sans horloge) et **3D Game day** (`Game/ui/js/gameday.js`).
- Horloge réelle (`FootballEngine/gameclock.py`, `Game(real_clock=True)`) : play clock 40 / 25 s, horloge de jeu qui tourne ou non, sorties en touche, deux minutes, temps morts à la demande, retard de jeu. Même volume d'actions que le moteur normal (~125 contre ~124) ; moteur normal inchangé (testé).
- Déroulé : fin d'action, joueurs qui se relèvent, huddle, appel du jeu, mise en place, lecture de la défense et audible, snap (automatique, ou « Run the clock down »). Changements de personnel depuis la touche. En défense, l'IA snappe à son rythme ; sans appel, le coordinateur s'en charge.
- « Fast clock » (activé par défaut) : après l'appel, les deux horloges défilent jusqu'à :14 pendant que l'équipe se place, sauf en fin de mi-temps, sans huddle ou mené en fin de match. Un match prend alors environ 50 à 55 minutes (85 à 90 sans).
- Play calling sheet (`Game/ui/js/callsheet.js`) : la même feuille s'écrit le lundi et sert à appeler en match, en 2D et en 3D. Case du moment en tête, playbook complet au verso, cases vides remplies par le coordinateur, jeux créés acceptés. Une feuille par côté du ballon ; en défense le staff adapte le personnel à celui d'en face en gardant l'appel. Taille des cases selon la fréquence de la situation (`callsheet.MAX` et `DEFAULT` : 15 jeux de 1st down écrits par le staff). Le coordinateur choisit dans la feuille selon score, chrono et défense (`sheet_caller.py`). Un quart de chaque séance va aux jeux de la feuille (`playbook_learning.SHEET_SHARE`).
- Suggestions du coordinateur (`FootballEngine/suggest.py`) : 4 jeux ou 3 couvertures en un clic, sans effet sur le match.
- Expérience de match (revue du 22/12/2026 au soir) : résultat de chaque action (gain, joueurs, plaqueur, défense en face, situation suivante), nom au-dessus du porteur, ralenti (R, et automatique sur touchdown et turnover), pause (P) avec statistiques en direct, fil du match et réglages, rappel de l'appel défensif, ballon posé à quelle ligne, présentation du match, meilleurs joueurs à la fin, caméra qui suit les longs gains et les actions le long de la touche (écran en hauteur compris), public plus fort sur 3e et 4e essai adverse.
- Reste de cette liste : fait le 23/12/2026, voir ci-dessous.

## 23/12/2026 — moteur 3D : fin de la liste du 22/12
- [x] « Glissade » du porteur en fin d'action. Deux causes : les yards après contact ajoutés en une image (déjà corrigé dans le jeu, restait dans le proto) et la sortie en touche (`plays2d._step_out` : 3 à 4 yards d'un coup, maintenant pas à pas). Résultats des matchs identiques (12 matchs comparés). Les recalages de 1 à 2 yards des autres joueurs (duels de bloc) sont lissés à l'écran (`calm` dans `replay3d.js`).
- [x] Animations (`acting` et `pose`) : plongeon du receveur sur un ballon trop long, saut, ballon claqué par le défenseur, bras tendu ou tour sur soi-même quand un plaquage est raté, ballon allongé vers la marque ou l'en-but, glissade du QB pieds devant, 6 célébrations (selon l'action et le joueur), coéquipiers qui rejoignent le marqueur.
- [x] Chaînes (deux perches, chaîne, numéro du down) sur la touche côté visiteurs ; un arbitre va chercher le ballon et le pose sur la nouvelle ligne.
- [x] Mi-temps : fanfare aux couleurs de l'équipe à domicile (bloc, cercle, initiale), cadence jouée par le navigateur, carte des chiffres de la première période.
- [x] Commentaires (`Game/ui/js/commentary.js`) : texte par défaut, voix du navigateur en option, ou rien (pause, onglet Controls). Ne lit que les actions déjà montrées.
- [x] Visites guidées du mode 3D (attaque, à la ligne, défense) : le temps s'arrête pendant la lecture.
- [x] Motion d'avant-snap montrée aussi en vue 2D, positions interpolées.
- [x] Portrait en figurine sur la fiche joueur (`R3D.portrait`, `view2d.figure`) : même tête, numéro et maillot qu'en match.
- [x] Qualité graphique : automatique (baisse d'un cran sous 34 images par seconde) ou choisie ; images par seconde affichées dans la pause.
- [x] Bootleg (moteur 2D) : le QB sortait toujours à gauche alors que waggle, sprint out, PA wheel et PA sprint inondent la droite, et un snap sur deux est en miroir : un lancer sur deux partait à l'opposé de sa course. Il sort maintenant du côté des routes (`plays2d._boot_side`) : 70 à 88 % des lancers du bon côté. CONCEPT_ADJ de pa_boot 6,0 -> 0,0 (rendement conservé) ; waggle reste à +20,7 (8,8 yards par dropback, trop haut : à recaler). Les jeux créés par le joueur sortent toujours à gauche.
- [x] Remise et play action animés : poche du back, ballon tendu à deux mains, fausse remise (marque `fake` dans la trace), main vide cachée sur la hanche.
- [x] Coups de pied refaits : le pied touche le ballon (tee, ballon lâché du punter, ballon tenu), élan jusqu'au ballon, snap du punt visible, plus de téléportation après la frappe, kicker de field goal du bon côté pour un droitier, repère de frappe sur l'onside kick. Équipe sans kicker dans l'effectif (Cardinals, Chiefs, Patriots, Seahawks) : un remplaçant botte à l'écran (`returns2d._stand_in`), sans effet sur le match ; les effectifs restent à compléter.
- [x] Retours d'interception montrés (`plays2d._show_return`) : la longueur était déjà tirée au sort, la course va maintenant jusqu'à ce point (plaqueur, blocs, poursuite, pick six, genou dans l'en-but). Trace seulement, résultats identiques.
- [x] Pénalités montrées (`FootballEngine/fouls2d.py`) : chaque pénalité a un nom qui va avec ses yards. Holding, interférence offensive, croche-pied, roughing the passer et facemask se voient pendant une vraie action (celle que vous avez appelée quand la faute tombe sur votre jeu), avec mouchoir, signal de l'arbitre et ralenti cadré sur la faute. Faux départ et hors-jeu : avant le snap. Trace seulement, résultats identiques. Reste : le moteur tire toujours la pénalité avant l'action (une vraie faute causée par un duel perdu serait un autre chantier), le hors-jeu ne donne pas de free play.
- [x] Compositions en match (`Game/ui/js/lineup.js`, touche L) : ordre de chaque poste, énergie, et packages (« en Trips, ce joueur au slot ») par formation ou par personnel (`FootballEngine/substitutions.py`), pris en compte au snap suivant. Packages aussi dans l'onglet Depth chart, gardés avec les réglages d'équipe et utilisés dans tous les matchs de l'équipe.
- [x] « Skip to » (touche S) : fin de la possession, ma prochaine possession, red zone, fin du quart, mi-temps, deux minutes, 4e quart, fin du match. Le staff joue, puis un résumé montre ce qui s'est passé.
- [x] Casque coupé à :15 de play clock (`gameclock.HEADSET_CUT`) : plus de changement de jeu depuis le banc, le QB décide avec la feuille d'audibles. L'horloge rapide s'arrête à :22 pour laisser le temps de changer, puis file jusqu'à :11 pour le snap.
- [x] Changement de quart avant le snap : l'écran gardait l'horloge à 0:00 et répondait « auto » à votre place ; nouvel avant-snap et nouvel appel.
- [ ] Reste : lire ces images par seconde sur une vraie carte graphique et sur un téléphone ; voix à écouter sur un vrai poste ; mesure du premier essai avec les chaînes ; cérémonie d'avant-match (pile ou face).
