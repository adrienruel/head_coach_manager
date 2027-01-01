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
- [x] Pénalités qui viennent de l'action (`fouls2d.live`, `Game._live_foul`) : holding surtout quand un bloqueur est battu, coup sur le QB quand le rush arrive, masque ou croche-pied au plaquage. L'action jouée revient, ou les yards s'ajoutent au bout ; la défense refuse la faute quand l'action l'arrange déjà. Même nombre total qu'avant (~6,3 par équipe).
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

## 23/12/2026 (midi) — Game day : appels courts, temps mort à tout moment, coups de pied sur n'importe quelle tentative

- [x] **No huddle** : la feuille ne montre plus que 8 jeux au plus, tirés du paquet no huddle (`suggest.no_huddle` : 3 courses au plus, toujours une passe courte, une moyenne et une longue). Un paquet écrit par le joueur (onglet Playbook) est montré en entier.
- [x] **Audibles** : 6 jeux au plus à la ligne (`suggest.audibles` : votre feuille d'audibles d'abord, puis le paquet no huddle, compatibles avec le personnel et la formation).
- [x] **Temps mort** à la ligne, casque coupé compris, et en défense après l'appel jusqu'au snap (décision `set`) : les appels sont annulés, on rappelle un jeu. Demandé pendant une action, il part dès que le ballon est mort (sauf horloge déjà arrêtée).
- [x] **Field goal et punt** sur n'importe quelle tentative (boutons de la feuille d'attaque, `special` dans l'appel).
- [x] **Substitutions par formation** hors match (onglet Depth chart) : les formations dessinées par le joueur y sont aussi (clé `my:...`).
- [x] Field goal avant la 4e tentative quand il ne reste plus le temps de rejouer (`ai.kick_before_fourth`), et temps mort pris pour garder le temps de botter (`Game._save_the_clock`, partie sans horloge réelle).

## 23/12/2026 (après-midi) — retours sur le moteur 3D

- [x] **Punt** : le long snapper est au milieu de la ligne, plié sur le ballon, et un protecteur personnel reste devant le punter (`returns2d`). Sans LS dans l'effectif (c'est le cas des 32 équipes du dépôt), un joueur de ligne snappe au lieu d'un joueur pris au hasard (`special_teams.snapper`).
- [x] **Faux départ** : le drapeau ne tombe plus avant votre appel en défense ; il arrive au snap.
- [x] **Feintes de course** : sur play-action, le back passe au contact du QB puis continue vers la ligne ; même chose quand le QB lance sur un RPO ou garde sur une option.
- [x] Sur `counter_read` et `power_read`, quand le QB gardait, c'est le back qui portait le ballon en 2D : corrigé, rendement recalé.
- [x] **Équipes spéciales** : les six phases se règlent en plein match (Lineup, « Special teams »), gardées pour les matchs suivants.

## 23/12/2026 (fin d'après-midi) — grand ménage des animations 3D

- [x] **Contrôle automatique** : `Tests/animation_audit.js` rejoue des actions image par image et relève sauts, pivots instantanés, joueurs mal tournés, ballon qui saute ou loin des mains, corps imbriqués. Joué par `Tests/test_animations_3d.py` (Chrome ou Edge avec WebGL, sauté sinon).
- [x] **Trace** : la première image est celle du snap. Avant, elle manquait et tous les gestes (remise, lancer, réception) avaient un dixième de seconde de décalage.
- [x] **Ballon** : un point d'accroche par situation (`anchor`), l'écart est rattrapé en douceur. Sur play action il ne quitte plus les mains du QB, qui s'écarte pour laisser passer le back.
- [x] **Orientation** : tout le monde fait face à l'adversaire avant le snap ; un joueur ne pivote et ne glisse plus d'un coup ; les receveurs se tournent vers la passe ; chacun suit le ballon des yeux.
- [x] **Entre deux actions** : l'horloge peut défiler, les joueurs gardent une allure normale ; fondu quand la caméra change de place ; un faux départ garde l'alignement déjà affiché.
- [x] Reverse et jet sweep : le receveur court jusqu'à sa place avant le snap au lieu d'y apparaître.
- [x] **Kick return** : le deuxième retourneur est sur le terrain (il n'y était pas) et ouvre la voie.
- [x] Anneau au sol où le ballon va tomber ; poteaux cachés quand ils barrent l'écran ; caméra plus haute et plus loin.
- [x] Abstrait : la complétion en match rejoint le 2D (66 contre 68 %), `Tuning.COMP_CONTEXT`.
- [ ] Reste : quelques corps qui se touchent dans la mêlée (environ 2 % des actions).

## Étape 2 — abstrait aligné sur le 2D (23/12/2026), premier passage
Mesure sur 600 matchs, données committées (checkout propre). Réglages du moteur abstrait (resolve.Tuning) : complétion par profondeur 0,91 / 0,77 / 0,62 (base), yards après réception court 5,8, passes profondes à 18,5 yards en moyenne (24,5 avant), interceptions par profondeur 0,35 / 1,1 / 1,15 (0,6 / 1,0 / 1,8), temps de pression 0,7 / 1,38 / 1,65 (0,8 / 1,0 / 1,2), balle jetée hors pression quand la meilleure fenêtre est sous −3,5 (SAFE_AWAY, comme le 2D).
- Par famille, abstrait contre 2D : court cmp 79,9 / 78,7 %, 5,46 / 5,41 yards par passe ; intermédiaire 67,4 / 66,7 %, 8,79 / 8,86 ; profond 44,3 / 45,9 %, 9,54 / 9,50 ; interceptions 0,6 / 0,8 %, 2,7 / 3,2 %, 5,8 / 5,3 % ; par dropback 4,48 / 4,59, 6,61 / 6,64, 6,72 / 6,29.
- Match (120 matchs) : 7,20 / 7,11 yards par passe, cmp 65 / 65 %, interceptions 0,58 / 0,60, sacks 2,62 / 2,52, ypc 4,23 / 4,30, points 21,9 / 20,7.
- Reste : la queue explosive du court (20+ à 0,6 % en abstrait contre 3,5 % en 2D : demande une distribution de yards après réception à queue lourde), pa_boot et pa_post (abstrait 8,7 et 10,6 yards par passe contre 7,2 et 7,2), points +1,3, scrambles (abstrait 1-2 % contre 4-7 % en 2D), coup de pied, pénalités. Tolérances du test d'accord resserrées (ypa 0,5, cmp 0,03).
- Deuxième passage (23/12) : yards après réception en loi gamma (forme 0,75 : médiane bien sous la moyenne, longue queue, comme le 2D) au lieu d'une gaussienne + gros gain artificiel ; moyennes court 6,3 / intermédiaire 3,9 ; échappées du QB (SCRAMBLE_BASE 0,27) ; balle jetée en poche propre ramenée à 0,04. Résultat : 20+ du court 3,4 % (2D 3,5 %), échappées 3,1 / 5,7 / 6,9 % (2D 3,7 / 5,4 / 6,8 %), balles jetées 6,0 / 7,8 / 10,2 % (2D 4,3 / 5,6 / 9,9 %), par dropback 4,51 / 6,64 / 6,85 (2D 4,59 / 6,64 / 6,29). Match (120) : points 21,1 / 20,7, yards par passe 7,06 / 7,11, sacks 2,50 / 2,52, ypc 4,38 / 4,30, interceptions 0,58 / 0,60. Reste : 20+ de l'intermédiaire (6 % contre 9 %), pa_boot / pa_post, balles jetées courtes un peu hautes.

### Étape 2, passe 3 : pa_boot et pa_post (abstrait aligné sur le 2D)
- `PassConcept` gagne `air_mult` (profondeur moyenne, sans le comportement « écran » de `air_scale`) et `comp_adj` (complétion), recalages sur le 2D.
- pa_post : `air_mult=0.7` → y/att 14.3 → 10.7 (2D 10.5), y/cmp 22.9 → 17.1 (2D 17.6), 20+ 45 % → 20 % (2D 19 %).
- pa_boot : `comp_adj=-0.15`, `air_mult=0.95` → cmp 87 → 73 % (2D 73,5 %), y/att 12.3 → 10.1 (2D 9.3).
- Reste : waggle et curl sont plus hauts en 2D (16.1 et 15.0 y/att contre 12.1 et 11.7 en abstrait), scrambles des boots (abstrait 7,5 % contre 0–2 % en 2D), sprint_out (sacks 5,6 % contre 2,1 %).
- Mesuré sur données propres (worktree) : 79 tests moteur passent ; en local `test_both_engines_agree` échoue sur `pass_td` à cause des données locales qui gonflent le 2D.
- Passe 3 bis : `PassConcept.time_mult` (temps de pression) et `scramble_mult` (le QB sorti de la poche court moins), plus `air_mult` pour waggle (1.35) et curl (1.3). Résultats abstrait / 2D : waggle 15.5 / 16.1 y/att (20+ 27 % / 28 %, scrambles 0.4 % / 0.3 %) ; curl 14.7 / 15.0 ; sprint_out 6.7 / 6.9 (sacks 3.7 % / 2.1 %, pression 16.5 % / 16.6 %) ; pa_boot scrambles 1.6 % / 1.8 %.
- Écarts restants : slant (2D 9.2 y/att contre 6.7), mesh (cmp 91 % contre 74 %), curl 20+ (31 % contre 21 %).
- Passe 3 ter : slant (`yac=3.0, air_mult=1.3, comp_adj=-0.09`) abstrait / 2D : cmp 83 % / 82 %, y/att 8.9 / 9.2, y/cmp 10.7 / 11.3, 20+ 8 % / 11 % ; mesh (`comp_adj=-0.22, yac=1.3`) : cmp 75 % / 74 %, y/att 6.3 / 6.0, y/cmp 8.4 / 8.0.
- Passe 3 quater : sprint_out (`comp_adj=-0.15, yac=1.2`) abstrait / 2D : cmp 81 % / 80 %, y/att 6.9 / 6.9, y/cmp 8.6 / 8.6, 20+ 4.8 % / 4.9 % ; curl (`air_mult=1.2, yac=2.2`) : y/att 14.9 / 15.0, cmp 79 % / 79 %, mais 20+ 33 % / 21 % (la queue du YAC gamma est plus lourde que celle du 2D sur ce concept).
- **Correction passe 3 (important)** : les passes 3 à 3 quater avaient été calées avec mes données locales, qui gonflent le 2D plus que l'abstrait (slant 2D 9.2 en local contre 7.2 en données propres). Tout recalé en données propres (worktree) : abstrait / 2D en y/att : pa_boot 7.5 / 7.2, pa_post 8.0 / 8.3 (cmp 49 % / 49 %), waggle 13.0 / 13.0, mesh 5.7 / 5.4, slant 7.0 / 7.2, curl 11.7 / 11.7, sprint_out 6.2 / 6.0. Règle : toute calibration abstrait contre 2D se fait en données propres. Le 2D réagit plus fort que l'abstrait à la qualité du roster (à regarder : le 2D amplifie les écarts de notes).

### Méthode d'accord abstrait / 2D selon la qualité du roster (`FootballEngine/agreement.py`, `Tests/test_engine_agreement.py`)
- Mêmes joueurs, mêmes jeux (10 jeux), 5 scénarios : base, attaque ±10, défense ±10 points d'attributs ; mesure = rendement par jeu (INT = -45), regroupé par famille (passes, courses) pour un bruit d'environ 3 %. Objectif : 10 % max d'écart. Lancer : `python -m FootballEngine.agreement 1000 5` (en données propres).
- Résultat actuel (n=1000, abstrait / 2D) : base passes 5.5 / 5.8 (-5 %), courses 4.4 / 4.9 (-10 %) ; attaque -10 : passes -0.2 / -0.2, courses 2.5 / 2.8 ; attaque +10 : passes 10.8 / 15.8 (-31 %), courses 6.3 / 6.4 ; défense -10 : passes 10.5 / 15.4 (-32 %), courses 6.5 / 9.0 (-28 %) ; défense +10 : passes 1.3 / 1.4, courses 3.0 / 2.9. Le 2D réagit environ 1,5 fois plus que l'abstrait quand l'attaque domine.
- Sensibilité par groupe (+10 points, yards par jeu, abstrait / 2D) : QB +1.05 / +2.53, WR+TE +3.34 / +4.39, OL passe +0.34 / +1.28, DL passe -2.02 / -0.20, CB+S -2.42 / -2.84, OL course +1.31 / +0.34, RB +0.40 / +0.55, DL+LB course -1.21 / -1.19. Pistes : QB et OL passe trop faibles en abstrait, DL passe trop forte (et trop faible en 2D ?), OL course trop forte en abstrait.
- Tous les tests du fichier sont `expectedFailure` en attendant la correction.

### Équilibrage abstrait / 2D (23/12/2026) : 10 % ou 1 yard

- Référence : le 2D, inchangé. Réglages généraux dans `resolve.Tuning`, réglages par jeu dans `FootballEngine/abstract_fit.json`, écrits par `python -m FootballEngine.fit_abstract` (à relancer après un changement du 2D ou des concepts).
- Par famille (passes, courses) et pour les cinq effectifs, tout est dans la tolérance ; `Tests/test_engine_agreement.py` n'a plus de `expectedFailure`.
- Match complet (250 à 300 matchs), abstrait / 2D : 23,0 / 21,1 points, 4,71 / 4,64 yards par course, 7,59 / 7,46 yards par passe, 65 / 68 % de complétion, 0,73 / 0,64 interception.
- [ ] Jeu par jeu, 12 mesures sur 50 dépassent encore la tolérance (700 essais par mesure, bruit d'environ 0,5 yard) : surtout deep contre une défense +10, curl à l'effectif de départ, pa_post avec une attaque -10.

### Retours, punts, lancer, catchs et focus (23/12/2026)

- Kick return : le deuxième retourneur choisit l'homme libre le plus dangereux et va à sa rencontre (`plays2d._lead_block`). Contact dans 67 % des retours au lieu de 12 % (600 retours) ; retour moyen 19,3 yards au lieu de 17,7.
- Punt : max protect, balanced, max cover. Retour : punt block, balanced, max return (`FootballEngine/punt_calls.py`), dans les deux moteurs, choisis par vous ou par le coach IA.
- Le holder regarde le ballon, attrape le snap et le pose ; le lancer a un armé, un pas, un fouetté et un suivi ; quelques catchs par match sortent de l'ordinaire (plongeon, une main, au-dessus du défenseur, orteils sur la ligne), avec annonce et ralenti.
- Focus du prochain jeu au-dessus de la feuille d'appels : stop run / pass, press, joueurs doublés ; en attaque, ce que la passe vise à battre.
- [x] Punt bloqué ramassé et ramené, parfois jusqu'au touchdown (~1 sur 5), ou safety dans l'en-but (`Game._block_recovery`, scène `scenes2d.blocked_punt`).
- [x] Field goal et extra point bloqués (`Game._kick_block`, `scenes2d.place_kick(..., picked)`) : l'auteur du contre perce au milieu, le ballon peut être ramené, la caméra suit. La fréquence dépend du travail des équipes spéciales (`special_teams.block_points`).
- [ ] Pas encore de faute sur le punter.

### Ballons perdus (23/12/2026)

- `resolve.lost_fumble` (les deux moteurs) : une fois sur deux environ, le défenseur se couche dessus ; sinon il le ramène, 9 yards en moyenne, parfois tout le terrain. La défense repart de la fin du retour ; environ 8 % des ballons perdus finissent en touchdown. Fréquence inchangée : 0,34 par équipe et par match en 2D, 0,36 en abstrait.
- Trace : `plays2d._show_fumble` (marques fumble avec les rebonds, loose_dive, fumble_recovery, pile), puis le retour des interceptions. Jamais relue par la simulation.
- 3D : bras du plaqueur sur le ballon, rebonds de travers, plongeons, mise en boule ou ramassage en courant ; la caméra descend sur le ballon, annonce FUMBLE!, puis l'équipe qui l'a.
- Stats : forced_fum, fum_rec, def_td (interceptions ramenées comprises).
- Le tas (23/12/2026) : quand le défenseur se couche sur le ballon, les 8 plus proches des deux équipes (porteur et plaqueur compris) se jettent en cercle par-dessus lui (`plays2d._pile_up`, marques `pile_up` puis `pile`), le tas reste au sol 2,4 secondes (suspense), l'arbitre vient au bord, se penche, puis désigne l'équipe qui a le ballon (geste déjà là) pendant qu'on se relève. Possession décidée avant, comme toujours : seule la mise en scène change.
- [x] Ballon perdu après une réception (0,5 %) et sur un retour de coup de pied (0,8 %).
- [x] Ballon lâché récupéré par l'attaque (01/01/2027) : le ballon s'arrête à un point du terrain et le premier joueur qui y arrive l'a, des deux équipes (`plays2d._lost_ball`) ; un bloqueur qui lui tourne le dos réagit plus tard. Part gardée par l'attaque : courses 39 %, réceptions 21 %, sacks 55 %, retours 33 %, reprise telle quelle par le rapide (`resolve.KEPT_SHARE`). Autant de ballons perdus qu'avant (0,45 par équipe et par match en 2D, 0,48 avant). Au 4e essai et dans les deux dernières minutes, un ballon repris plus loin revient là où il a été lâché.

### Screens (23/12/2026)

- Avant : en under center et en pistol, le slip et le middle screen partaient à côté du QB ou derrière lui (jusqu'à toutes les fois). Le parcours du back dépend maintenant de la ligne de mêlée et du ballon, plus de sa place au snap ; le QB recule de deux yards de plus, attend que le back soit devant lui, et ne lance plus jamais vers l'arrière.
- Trois OL laissent passer les rushers et sortent bloquer, chacun son homme (deux au milieu et sur le slip) ; la défense met un temps à lire l'écran selon son awareness.
- Yards par jeu, 2D / abstrait (500 essais) : screen 5,9 / 6,1, slip 5,3 / 5,4, middle 5,7 / 6,0, bubble 4,9 / 5,2, tunnel 4,6 / 5,0. Dans l'abstrait, seuls ces cinq jeux et le swing ont été recalés.
- Tests : `Tests/test_screens.py`.

### Punts près de l'en-but (23/12/2026)

- `FootballEngine/punts.py`, les deux moteurs : quand sa jambe l'enverrait dans l'en-but, le punter vise au lieu de taper à fond (point de chute entre les 6 et les 11 yards, ou la touche) ; `kick_accuracy` règle la cible, l'écart, la réussite vers la touche et le rebond en arrière.
- Le retourneur laisse filer un ballon qui tombe près de sa ligne (presque toujours à moins de 4 yards, deux fois sur trois vers les 9) : touchback, ou la couverture l'arrête avant (« downed »). Nouveaux résultats : `downed`, `out_of_bounds` ; drapeaux `pin`, `let_go`, `spot_N`.
- Mesuré (90 matchs 2D) : 38 % des punts dans les 20 derniers yards, 5 à 6 % de touchbacks, 15 % arrêtés par la couverture, 5 % en touche. Quand il vise : la moitié dans les 10 derniers yards, 13 % de touchbacks. Points par match : 22,0 au lieu de 22,5.
- 3D : rebonds, retourneur qui s'écarte en faisant signe, couvreur qui pose la main sur le ballon, bandeau PINNED AT THE N. Stats : `punt_in20`, `punt_tb`.

### Plaquages et yards après contact (23/12/2026)

- Trace (`plays2d._show_fall`, sans effet sur le match) : la marque « contact » dit comment le porteur est pris (`hit` stoppé net, `wrap` de face, `side`, `legs` plongeon dans les jambes, `back` rattrapé), les yards poussés, les défenseurs proches qui viennent finir (trois au plus) et le coéquipier qui pousse derrière. La poussée est plus lente (3 à 5 yards par seconde au lieu de 4 à 7).
- 3D : le porteur baisse les épaules et pousse sur ses jambes, saute sur un pied quand l'autre est pris, traîne celui qui est pendu à son dos ; il tombe en avant s'il a poussé, à la renverse s'il est stoppé net. Plaquage manqué : bras tendu, tour sur lui-même, épaule qui renverse le défenseur (truck) ou saut par-dessus (hurdle).
- Commentaires : yards gagnés après contact, gros coup, défenseur renversé.
- Tests : `Tests/test_tackles_shown.py`.

### Présentation, lot 1 : ralentis et public (26/12/2026)

- **Ralentis** (`replay_director.js`, caméras dans `replay3d.js`, `shotCam`) : deux plans de 5 à 7 secondes en tout, choisis selon l'action (derrière le QB, au ras du sol, ligne de but, bord de touche, caméra suspendue, derrière les poteaux). La caméra basse cherche un côté où personne ne bouche la vue. Toujours pour un touchdown, un ballon perdu, une faute, une réception spectaculaire, un field goal des deux dernières minutes ; un gros gain ou un sack sur 3e tentative au plus toutes les 10 actions. Touche R : la dernière action.
- **Public** (`replay_crowd.js`) : environ 12 000 silhouettes, un seul appel de dessin. Debout sur 3e tentative adverse, silencieux pour son attaque, fête, fin de match serrée, ola quand la maison mène, départs quand c'est plié, coin des visiteurs. Le son suit la tension.
- Réglages (pause > Controls) : « Several angles », « Living crowd » ; tribune peinte en qualité très basse. Aucun effet sur les résultats.
- Tests : `Tests/test_presentation_3d.py`.

### Présentation, lot 2 : duels de ligne et gestes du porteur (26/12/2026)

- Trace : `duels` ([bloqueur, défenseur, début, fin, écart, dégagé]) et style du porteur (`s` : power, shifty). Lus à la fin, aucun tirage : mêmes scores avant et après.
- `replay_moves.js` : mains accrochées, celui qui domine est bas et pousse, l'autre se redresse et recule ; swim ou rip quand le défenseur se dégage ; pancake (un au plus par action, 5 à 8 par match).
- Porteur : épaule et bras tendu pour un power, crochet, tour sur lui-même et saut pour un shifty ; crochets montrés là où sa course casse près d'un défenseur.
- Réglage : « Line battles and running styles ».

### Présentation, lot 3 : petites scènes (26/12/2026)

- `replay_scenes.js` : des figurines posées le temps d'un plan, entre deux actions. Faits : `Game/show.scenes`, tirés des histoires (`Game/stories.py`).
- Avant le coup d'envoi : deux rivaux face à face (sinon les deux joueurs à suivre), le joueur qui revient de blessure.
- Pendant le match : le banc et le coach après un gros moment (joie ou grimace, au plus une fois toutes les 5 actions) ; la personne qui compte pour un joueur, au premier rang avec sa pancarte (un match sur trois).
- Fin : poignée de main des coachs, joueur du match avec ses coéquipiers ; au Super Bowl, trophée et confettis.
- Réglage : « Stories and sideline ». Tests : `Tests/test_show_scenes.py`.

### Pro Bowl (26/12/2026)

- `Game/pro_bowl.py` : AFC contre NFC, entre les finales de conférence et le Super Bowl. Vous dirigez votre conférence (2D ou 3D), sauf si votre équipe joue le Super Bowl ; en mode GM vous regardez ; sinon il est simulé.
- Exhibition : ni blessure, ni usure, ni statistique. Chacun garde le casque de son club (`kits.hats`). « Next » s'arrête cette semaine-là. Réglage : My Profile > Game version.

### Power rankings (26/12/2026, hors 3D)

- `Game/power_rankings.py` : les 32 équipes après la présaison, chaque semaine et chaque ronde. Effectif valide et saison passée, puis résultats corrigés de l'adversaire. Aucun effet sur le jeu ; réglage : My Profile > Game version. Sur une saison simulée, corrélation avec les victoires finales : 0,74 avant la saison, 0,87 en semaine 5.
