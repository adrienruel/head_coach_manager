# Spec : motions (mouvements pré-snap) dans les playbooks

Statut : proposition, rien n'est codé. Étape 1 de la feuille de route « motions → audibles → create-a-play ».

## 1. Objectif

Un jeu offensif peut être appelé **avec une motion** : un joueur bouge avant le snap. La motion a trois effets réels, et pas un bonus plat :

1. **Information.** Elle révèle (imparfaitement) si la défense est en homme ou en zone. C'est le socle des audibles de l'étape suivante.
2. **Exécution.** Le joueur en motion arrive vite sur sa route ou son jet sweep. Un jeu avec motion se joue mieux si le joueur le maîtrise.
3. **Déséquilibre défensif.** Contre l'homme, un défenseur suit et la défense se déforme. Contre la zone, les défenseurs se passent le receveur.

Hors périmètre de l'étape 1 : déplacements défensifs pré-snap (rotations, disguise : étape audibles), éditeur visuel (étape create-a-play).

## 2. Repères NFL (sources)

- La motion est devenue courante : [PFF, 2025](https://www.pff.com/news/fantasy-football-2026-how-play-action-pre-snap-motion-and-rpo-rates-define-2026-fantasy-value/) la mesure sur 64 % des jeux, avec un EPA par jeu de 0,002 avec motion contre -0,042 sans. Voir aussi [PFF : usage record](https://www.pff.com/news/nfl-pre-snap-motion-usage-reaches-new-highs-across-the-nfl).
- Le gain a fondu à mesure que la motion se généralisait : environ 0,08 EPA/jeu en 2019, 0,03 en 2022 ([FiveThirtyEight](https://fivethirtyeight.com/features/the-ravens-pre-snap-motion-is-a-deadly-weapon-but-it-might-also-lead-to-more-penalties)). ESPN donne un écart de 0,08 (passes) et 0,11 (courses) à l'époque des Ravens ([ESPN](https://www.espn.com.au/nfl/story/_/id/28170117/pre-snap-motion-given-ravens-edge-why-more-teams-use-it)). Les Rams mesurent +1,4 yard par jeu et +8 points de réussite en 2024 ([therams.com](https://therams.com/news/the-rams-pre-snap-motion-always-has-a-distinct-purpose-and-the-stats-support-its-increased-usage-in-2024)).
- Lecture : un défenseur qui suit la motion à travers la formation indique l'homme. Des défenseurs qui se décalent et se passent le receveur indiquent la zone. Les deux peuvent être trompés : c'est un indice, pas une preuve ([scienceinsights](https://scienceinsights.org/what-is-motion-in-football-types-rules-and-uses/), [PFF : la zone se comporte mieux face au mouvement](https://www.pff.com/news/the-nfls-rate-of-man-coverage-is-declining-pff-data-explains-the-trend)).
- Les pénalités liées (faux départ, motion illégale) augmentent avec l'usage ([FiveThirtyEight](https://fivethirtyeight.com/features/the-ravens-pre-snap-motion-is-a-deadly-weapon-but-it-might-also-lead-to-more-penalties)).

Cibles de calibrage déduites : environ 40 à 60 % de jeux avec motion selon l'identité de l'équipe ; gain moyen de **+0,03 à +0,08 point de marge attendue par jeu** (soit environ +1 à +2 points par match, plafond), plus fort sur les courses que sur les passes. L'écart-type des gains se joue sur le schéma et la maîtrise, pas sur un bonus automatique.

## 3. Modèle de données

### 3.1 Registre (nouveau module `FootballEngine/motions.py`)

```
Motion(id, name, mover, kind, path, speed, formations, personnel, reveal, bonus_run, bonus_pass, tags)
```

- `mover` : rôle qui bouge (`slot` WR, `Y` TE, `RB`, `FB`). Le moteur choisit le joueur par l'étiquette de l'alignement (X, Z, SL, SR, SL2, Y, H, RB, FB), comme `CONCEPT_ROUTES`.
- `kind` : `motion` (le joueur est en mouvement au snap) ou `shift` (il bouge puis se fige 1 seconde : formation qui change, aucun risque de motion illégale).
- `path` : waypoints relatifs au point de départ et à la ligne de mêlée (même convention que `geometry.ROUTES` : profondeur et direction vers l'intérieur). La motion ne doit jamais avancer vers la ligne : au snap, le joueur est parallèle à la ligne ou recule.
- `reveal` : clarté de l'indice (0 à 1) : une motion longue et à travers la formation révèle davantage qu'un shift court.
- `formations`, `personnel` : alignements compatibles (réutilise `formation_allowed`). Validé à l'appel.

Motions de départ (12) : `jet_left/right` (WR de l'intérieur à pleine vitesse, jeu de course ou fake), `orbit` (RB passe de l'autre côté de la formation), `fly` (WR traverse l'arrière-champ), `short_in` / `short_out` (slot qui se rapproche ou s'écarte), `across` (TE passe de l'autre côté), `bunch_shift` (trips vers bunch), `trade` (deux receveurs changent de côté), `return` (motion puis retour), `rb_to_slot`, `te_to_wing`.

### 3.2 Appel

`ai.OffCall` gagne un champ `motion: Optional[str] = None` (même objet pour l'appel du joueur, de l'IA et du plan de match). `validate_off_call` refuse une motion inconnue, incompatible avec le personnel ou la formation, ou dont le joueur n'existe pas à l'alignement. **Sans motion, le comportement actuel est strictement inchangé** (voir 7).

### 3.3 Playbook

- Chaque schéma (`schemes.py`) reçoit une table `MOTION_USE` : taux de motion et liste pondérée des motions de son vocabulaire (Shanahan : forte, orbit et jet ; West Coast : motions courtes ; Air Raid : shifts et trades ; Power Run : rare ; Option : jet ; Erhardt-Perkins : modérée). Elle s'ajoute aux tables existantes de jeux pondérés, sans les modifier.
- La maîtrise d'une motion suit le modèle existant : clé `motion:<id>` dans `Players/playbook_mastery.csv`, avec une partie « assignation partagée » (`skill:motion_timing`) pour que la compétence se généralise d'une motion à l'autre. Apprise au training camp comme les jeux (compte dans la base offense).

## 4. Moteur

### 4.1 Pré-snap et défense (2D, `plays2d.py` et `geometry.py`)

- `presnap_look` renvoie **deux ou trois images** au lieu d'une (alignement avant motion, pendant, au snap). Le format de trace le supporte déjà (`frames`). Aucun tirage aléatoire : regarder ne change pas le résultat (règle actuelle conservée).
- Réaction défensive selon la couverture réelle appelée :
  - **Homme** : le défenseur assigné suit le joueur en motion (shadow). Un CB press suit moins loin ; avec une défense peu ou mal préparée, il est en retard.
  - **Zone** : les défenseurs se décalent d'un cran vers le côté de la motion et se passent le receveur, sans suivre.
  - **Disguise** : un bon DC (gameplanning, play-calling) peut tromper (suivre en zone, ne pas suivre en homme) avec une probabilité dépendant de ses qualités. Le tirage utilise un flux aléatoire séparé (voir 7).
- `look["motion_read"]` expose **ce que l'attaque en comprend** : un indice `man_prob` entre 0 et 1, calculé d'après la réaction réelle et la clarté `reveal`, plus le bruit d'un QB moyen. Un bon QB (awareness) lit mieux. Les audibles de l'étape suivante utilisent cet indice, pas la vraie couverture.

### 4.2 Exécution (2D)

- Le joueur en motion est un `Body` à qui l'on donne, avant le snap, le chemin de la motion. Il atteint le snap avec une vitesse initiale (`vx, vy`) : sa route démarre avec de la vitesse (gain de séparation), et un jet sweep part à pleine vitesse. Sans motion, le départ garde la vitesse zéro actuelle.
- Un joueur qui maîtrise mal la motion arrive en retard (timing) : son bonus disparaît ; avec une très mauvaise maîtrise, il y a un risque de faux départ ou de motion illégale (pénalité 5 yards, perte d'un essai de tempo). Le risque dépend aussi de la discipline du joueur et de l'awareness du QB.

### 4.3 Moteur abstrait (`game.py`, `resolve.py`)

- Les points d'adéquation sont recalculés avec la couverture **lue** : l'attaque qui lit l'homme choisit mieux ses cibles. On réutilise `read_bonus` (déjà passé à `pass_2d` et au moteur de ligue) : `read_bonus += MOTION_READ_POINTS * clarté * (1 - bruit)` ; plafonné.
- Bonus d'exécution : `bonus_run` (jet, orbit) et `bonus_pass` (shift qui crée un mismatch). Les valeurs de départ sont petites (0,2 à 0,6 point de note) et le cumul par jeu est plafonné à `MOTION_CAP`.
- Le jet sweep actuel (moteur abstrait seulement) devient une vraie motion + jeu de course en 2D.

## 5. IA

- Un OC choisit d'utiliser une motion d'après le taux du schéma, `tempo` et `trick_plays` de l'OC, et son niveau de lecture (un bon OC l'utilise pour diagnostiquer l'homme ou la zone aux downs importants).
- Le choix de la motion dépend du jeu (la motion « jet » accompagne un jeu de course extérieure ou un fake) et de la formation.
- Un joueur ou un OC sans la maîtrise suffisante évite la motion (même logique que pour les jeux peu maîtrisés).
- Défense : un DC qui lit une motion répétée peut ajuster (déjà couvert par les ajustements de mi-temps : tendances `GP.tendencies_from_events` à enrichir de `motion_rate` et `motion_man_rate`).

## 6. Interface

- **Playbook** (`playbook_view.py`, `playbook.js`) : chaque jeu liste ses motions possibles, avec le tracé du mouvement sur le diagramme, ce qu'elle révèle et son taux d'usage par schéma. Les motions apparaissent aussi dans la présentation du schéma (mode GM en lecture seule, déjà prévue) avec le niveau de maîtrise de l'effectif.
- **Appel en direct** (`match.js`) : liste déroulante « Motion » à côté du jeu et de la formation ; elle propose uniquement les motions légales pour cet alignement.
- **Replay 2D** : la phase pré-snap s'anime déjà en une image ; elle passe à plusieurs images avec flèche de motion.
- **Fiches de match** : compteur « jeux avec motion » et résultat comparé (rapport de fin de match).

## 7. Compatibilité et déterminisme

- Sans motion, **aucune ligne du moteur actuel ne change de comportement** : pas de tirage supplémentaire, résultats identiques à seed égale. Test dédié (rejouer 200 matchs avant et après).
- Tous les tirages liés à la motion (disguise, retard, pénalité) utilisent un **flux aléatoire séparé**, dérivé de la seed du match et du numéro du jeu : activer les motions ne décale donc pas les tirages des autres décisions.
- Anciennes sauvegardes : pas de colonne `motion:*` dans la maîtrise = maîtrise par défaut (même règle que pour les jeux). Aucune migration nécessaire. Les anciens appels sans le champ `motion` restent valides.

## 8. Tests et validation

**Tests unitaires** (`Tests/test_motions.py`) : validation (motion inconnue, légalité, formation incompatible, joueur absent), chemins qui ne s'avancent jamais vers la ligne, réaction homme/zone, `man_prob` ordonné (indice plus clair pour une motion longue), déterminisme, flux aléatoire séparé, absence d'effet sans motion, compatibilité des anciens appels, maîtrise nulle sans pénalité d'une autre action.

**Matchs contrôlés** (même seed, tout le reste égal, paires avec et sans motion, ≥ 20 000 jeux par cellule) :

| Mesure | Cible |
|---|---|
| Gain moyen par jeu avec motion | +0,03 à +0,08 point de marge attendue |
| Écart course / passe | course supérieure |
| Indice `man_prob` contre homme réel | AUC de 0,65 à 0,8 selon le QB |
| Maîtrise 30 contre 90 | écart net mais pas supérieur aux autres leviers (≈ quelques points de marge par match) |
| Disguise d'un DC fort | réduit l'indice sans l'annuler |

**Audit de leviers** : la motion doit rester un levier mineur à modéré (ordre du plan de match), pas devenir dominante. **Health check** : écart de force des équipes, persistance et taux de pénalités à contrôler. Je ne le lance pas sans votre demande.

## 9. Fichiers touchés

Nouveau : `FootballEngine/motions.py`, `Tests/test_motions.py`. Modifiés : `ai.py` (`OffCall`, validation, choix IA), `geometry.py` (chemins et alignement pendant la motion), `plays2d.py` (pré-snap multi-images, vitesse de départ, réaction des défenseurs), `game.py` (`read_bonus`, pénalités, journal), `schemes.py` (`MOTION_USE`), `knowledge.py` et `Game/playbook_learning.py` (maîtrise), `Game/playbook_view.py`, `Game/ui/js/playbook.js` et `match.js`, `gameplan.py` (tendances de motion).

## 10. Ordre de travail

1. Registre + validation + `OffCall.motion` (tests).
2. 2D : chemins, vitesse de départ, réaction homme/zone, `motion_read`.
3. Maîtrise et assignation partagée `motion_timing`.
4. Moteur abstrait : `read_bonus`, bonus plafonné, jet sweep unifié.
5. IA (OC et DC).
6. Calibrage par matchs contrôlés, puis audit de leviers.
7. Interface (playbook, appel en direct, replay).

Toutes les étapes se préparent dans une copie du projet tant qu'un health check tourne.

## 11. Décisions ouvertes

- La motion illégale ou le faux départ doivent-ils exister dès la première version, ou seulement le retard de timing ? (Je propose : les deux, avec un taux très bas, car les sources lient l'usage aux pénalités.)
- Le DC peut-il « disguiser » dès l'étape 1 ou seulement avec les audibles ? (Je propose : oui, mais simple, une probabilité par jeu.)
