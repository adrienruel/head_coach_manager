# Création de formations et personnalisation des concepts

## Principe
Le joueur dessine, il ne fixe jamais de chiffres. L'équilibrage (fit, défenses battues, calibrage) reste porté par les concepts, écrits par nous.
Le joueur crée ses formations et personnalise les joueurs hors noyau. Créer ses propres concepts : hors périmètre pour l'instant.

## Étape 1 : formation (fait, sans interface : FootballEngine/custom_formation.py)
- 5 OL et QB fixes (snap au choix), 5 joueurs à placer selon le personnel.
- Sur la ligne ou en retrait, pas d'entre-deux ; 7 sur la ligne ; extrémités éligibles ; ni hors-jeu, ni hors terrain, ni superposés.
- Un joueur sur la ligne qui n'est pas à l'extrémité est « couvert » : légal, mais ne peut pas recevoir.
- Numérotation #1, #2, #3 depuis la touche, de chaque côté ; les backs à part.

## Étape 2 : concepts éligibles (faite pour tous les concepts : FootballEngine/concept_eligibility.py)
- Noyau décrit par position réelle (côté, numéro, back), pas par étiquette (X, Z, SL) comme geometry.CONCEPT_ROUTES.
- Exemples : mesh = deux drags venant de côtés opposés ; smash = #1 hitch + #2 corner d'un même côté ; verticals = quatre routes profondes ;
  power = guard qui tire et assez de bloqueurs au point d'attaque.
- Retour : éligible ou non, de quel côté, et la raison du refus.

## Étape 3 : joueurs hors noyau (à faire)
- Route choisie dans le catalogue, sans amener de défenseur dans la zone du noyau ; protection minimale ; noyau dans les deux premières lectures.

## Étape 4 : banc de test (fait : FootballEngine/play_lab.py)
- Les routes modifiées pèsent réellement : le moteur 2D les joue, sans bonus ajouté.
- Jeu bien travaillé par l'attaque. Mauvais : pas de succès contre une défense non préparée. Trop fort : encore fort contre une défense très préparée.
- Alerte sans blocage. Notes des jeux existants : Specs/play_lab_reference.txt.
- Corrigés (recalage 2D seulement) : rub_pick, angle, inside_veer_right.

## Jeu personnalisé (fait : FootballEngine/custom_play.py)
- CustomPlay = jeu de base + formation + côté du noyau + tracés des joueurs libres ; un joueur couvert bloque.
- Jouable en match : OffCall.custom (moteur 2D ; le moteur abstrait joue le jeu de base). Un audible remplace le jeu perso.
- Courses : seule la formation change. RPO non personnalisables. Note et alerte : play_lab.check(custom).
- Écran « Play designer » (Game/play_designer.py, ui/js/designer.js) : glisser les joueurs, choisir le jeu, retoucher, tester, enregistrer
  (team_settings.custom_plays) ; les jeux enregistrés s'appellent en match (« My plays »).
- Reste : vue pré-snap avec la formation du joueur, jeux perso dans la call sheet et les matchs simulés.

## À trancher
- Le moteur abstrait (matchs simulés) ignore les routes et n'est pas couvert par ce banc.
- Jeux notés « mauvais » (bubble_screen, qb_sneak) : le sneak est un jeu de courte distance, ce barème ne lui convient pas.

## Concepts créés par le joueur

`custom_concept.py` : 1 à 5 rôles (désignés par position, dans l'ordre de lecture), tracé préréglé / dessiné (4 points) / bloc, exigence d'alignement, profondeur, play action, rollout, tracé des autres joueurs. Passes seulement.
Le moteur 2D joue le concept ; la maîtrise repart de zéro à chaque refonte et s'acquiert en séance et aux snaps. Recalage 2D : médiane des jeux du livre de même profondeur.
Alerte « trop fort » par play_lab, sans blocage. Limites : pas de courses ni d'écrans ; ni les matchs simulés ni l'IA ne les utilisent.

## Concepts de course créés par le joueur

`FootballEngine/custom_run.py`. Le joueur choisit le trou (A, B, C, large), le schéma de bloc (la technique travaillée), les linemen qui tirent,
l'action du champ arrière (directe, contre-pas, draw), le porteur (coureur ou QB) et jusqu'à cinq tâches (bloquer, mener, crack, bloquer le
défenseur arrière, leurre). Comme tout jeu, le concept part à 0 et se travaille chaque semaine ; le banc de test avertit sans jamais bloquer.

## Note par tracé

En match, un receveur (WR, TE, RB) est noté sur la technique du tracé qu'il court sur ce snap, et n'apprend que celui-là. Chaque joueur a ses
points forts et faibles par tracé (`knowledge.technique_talent`).

## Fronts défensifs créés par le joueur

`FootballEngine/custom_front.py`. Le joueur place sa ligne et ses linebackers (les couvertures placent les arrières). Règles : profondeur et largeur
bornées, pas deux joueurs au même endroit, ligne équilibrée (autant de linemen de chaque côté, un seul par côté hors de la zone des tackles).
Aucun bonus : seul l'alignement joue. Le front part à 0 ; la ligne est portée par sa technique, les linebackers par le front de base.
Face à ces fronts, la protection coulisse (chaque OL prend son rusher dans l'ordre). Le banc `front_lab` avertit sans bloquer.
Étapes suivantes : blitz (fonctionnement et nombre de joueurs), puis couvertures (nombre de joueurs et règles).

## Système de pression du joueur (0 à 11 rushers)

- Écran « Pressure designer » : on clique les défenseurs qui mettent la pression, chacun avec son chemin (droit sur le QB ou par un trou) et son départ (au snap ou retardé). Tous les autres jouent la couverture appelée.
- Aucun nombre imposé et aucun bonus caché : le moteur 2D joue les joueurs où on les envoie. Un lineman qui ne rushe pas couvre et reste dans la boîte contre la course.
- La pression part à 0 : technique de la ligne (un trou, ou stunt) et blitz du livre pour les autres, comme pour un front.
- Test (alerte seulement) : courses, passes et screen contre la pression et contre aucun blitz, même personnel, Cover 3.
- Utilisable dans les matchs suivis en direct, avec le personnel pour lequel elle a été créée.

## Couvertures du joueur (nombre de joueurs + règles)

- Écran « Coverage designer » : pour chaque défenseur, « pas en couverture » ou une mission (zone profonde ou courte, flat, ou homme sur le n°1, 2, 3 d'un côté ou le back) et une règle (zone : rester ou « match » ; homme : avec coussin ou press). Modèles de départ : Cover 3, Cover 2, Quarters, homme avec un profond.
- La pression décide qui rushe : un joueur envoyé laisse sa mission vide ; un joueur sans mission qui ne rushe pas se poste en zone courte. Pas de receveur à ce numéro : zone courte de ce côté.
- Aucun bonus caché ; la couverture part à 0, compensée par la Cover 3 (zone) ou la Cover 1 (homme) des LB, CB et S.
- Test (alerte seulement) : courses et passes contre la couverture et contre la Cover 3, sans blitz.
- Utilisable dans les matchs suivis en direct, avec le personnel pour lequel elle a été créée.

## Import d'un playbook par IA

- Écran « Import playbook » : le joueur télécharge un fichier de contexte (généré depuis le code : jeux, concepts, limites, format), le donne à l'IA de son choix avec son playbook (PDF, PowerPoint), puis dépose le fichier JSON rendu. Le jeu n'appelle aucune IA.
- Formations, concepts, jeux, fronts, pressions et couvertures passent par les mêmes contrôles que dans les éditeurs. Rapport avant écriture : importé, ajusté (≈), refusé avec la raison (à renvoyer à l'IA). L'IA liste dans `not_imported` ce qu'elle n'a pas pu traduire.
- Même nom = remplacement ; limites de chaque section respectées ; tout ce qui est importé part à 0 comme une création du joueur.

## Trois styles de couverture : man, zone, règles

- Chaque côté se règle à part (Man, Zone, Palms, Quarters) et se mélange librement ; les joueurs du milieu gardent leur mission.
- Règle de lecture : un défenseur extérieur et un intérieur lisent le #2 (vertical à 8 yards, sorti tôt, dedans ou resté) et prennent le #1, le #2 ou aident en profondeur sur le #1, selon la table du côté (modifiable). Le back compte comme #2 s'il n'y a qu'un receveur.
- Lecture ratée : selon la maîtrise de la couverture et la lucidité du défenseur, il applique un autre cas.
- La Cover 4 du livre est une Quarters de lecture (et non plus quatre zones profondes).
- Trips : un défenseur près de la ligne lit le #3 (table « #3 » du côté : #3, #2 ou zone courte) et le safety opposé peut « poach » (il prend le #3 s'il monte vertical, sinon il reste haut). Modèle « Trips » ; son test se joue contre une formation trips.

## Le carnet de la défense (FootballEngine/looks.py)

- Une procédure = formation + motion (« sans motion » compte). Une formation du joueur a la sienne ; un jeu perso aligné comme une formation du jeu compte comme elle.
- La défense retient les jeux vus par procédure : match en cours, film de la saison, saison précédente à moitié poids.
- Elle mise à la 3e fois (2 sur 2 vus), davantage ensuite, plus tôt si le coordinateur est bon ; sous 60 % pour le jeu le plus vu, la procédure ne dit rien.
- Jeu attendu : points pour la défense et, chez une IA, tags ajustés. Autre jeu depuis la même procédure : l'attaque en profite.
- Les jeux perso enregistrent leur motion ; l'import de playbook accepte « motion ».

## Arbre des tracés et options (FootballEngine/route_tree.py)

- 59 tracés classés par famille (arbre 0-9, jeu rapide, intermédiaire, traversants, profonds, doubles mouvements, backs/TE). Chaque tracé a sa note de technique.
- Options ajoutées à un tracé (`out+speed`) : break (speed : garde la vitesse ; hard : plant, payant pour un bon receveur), fin (sit / run), release (inside / outside / stutter).
- TE et backs : chip (frappe le rusher puis part), delay (protège puis sort), check (reste si un rusher est pour lui). Interdit aux WR. Le QB ne regarde un bloqueur sorti qu'après 0,5 s.

## Assignations de bloc des courses (FootballEngine/run_blocks.py)

- Concept de course : une assignation par lineman, nommée par rapport au côté du jeu (auto par défaut), et pour TE, backs et WR.
- Drive, down, reach, scoop, combo (double puis montée au linebacker), double, climb, hinge, cut, pulls (kick out, lead, trap) ; TE/backs : kick out, wham, slice, arc, insert, lead ; WR/TE : crack, stalk, run off.
- Chacune change la cible, le trajet ou l'angle du bloc, et a sa propre note de technique. Un kick out, trap ou wham laisse sa cible monter libre un instant.
