# Équilibrage : à corriger

**Vérifié sur `28ffc3fb`** (avec 60a23ab0 et 64301ab3). Numéros de ligne indicatifs (relevés sur `6b966ab0`).

**Mesure :** une saison de 17 journées de la ligue 2050 dans chaque moteur, sans blessures. Ce qui demande plusieurs saisons vient du health check sur `e661ab09` (11 saisons, moteur rapide).

## Règles

- **Le 2D fait foi** : le corriger là où il a tort, puis aligner le rapide (tolérance environ 10 % ou 1 yard).
- Toute règle de jeu va **dans les deux moteurs** : `FootballEngine/plays2d.py` et `resolve.py`.
- Comparer les moteurs sur des **matchs complets** : le banc `compare2d.bench` n'applique pas les termes `in_game` du rapide et le fausse.
- Repères NFL **de mémoire** : à vérifier avant un réglage fin.

## État des points

| # | Point | État | Priorité |
|---|---|---|---|
| 1 | Le rapide creuse trop l'écart entre QB faibles et bons | ✅ réglé le 30/12 : écart-type de complétion entre QB 6,9 dans les deux moteurs (11 avant en rapide) | faite |
| 2 | Interceptions 2D liées aux mauvaises décisions | ✅ réglé le 30/12 : défenseur que le QB ne voit pas, ballon qui file derrière, ricochets ; 0,80 par match, 3 à 4 % pour une awareness de 61-73 contre 2,1 % au-dessus de 77 | faite |
| 3 | Passe 2D | ✅ réglé le 30/12 : courte 71,7 % et 1,1 % d'interceptions, 2,5 sacks par match | faite |
| 4 | Gérer l'avance en 2e mi-temps | ✅ réglé le 30/12 : +14 points, 48 % de passes au Q3, 38 % au début du Q4, 22 % à la fin (serré : 59 %) ; dosé par le head coach et le coordinateur | faite |
| 5 | Éviter les bons défenseurs (Revis) | ✅ réglé le 30/12 : le meilleur quart des CB est visé 2,4 fois par match en 2D et 2,6 en rapide, contre 3,2 et 4,2 pour les autres | faite |
| 6 | Plaquages assistés | ✅ réglé le 30/12 : colonne `assist_tackles`, `tackles` = total comme en NFL (63 à 68 par équipe), un sack compte un plaquage et un tfl ; meilleur total encore haut en 2D (environ 200) | faite |
| 7 | Les mêmes équipes dominent | 🟡 pas réglé sur 11 saisons (persistance 0,59 pour 0,42 au plus) : causes mesurées le 31/12, un choix à faire | haute |
| 8 | Petits points | 🟡 voir la section | basse |
| 9 | Attributs sans effet visible | 🟡 vision et agilité du RB, blocage de passe du RB, awareness de l'OL faits ; le reste ouvert | moyenne |
| 10 | Double team sur un DL désigné | ✅ réglé le 31/12 | faite |
| 11 | Accepter ou refuser une pénalité | ✅ réglé le 31/12 | faite |
| 12 | Gestion du temps par l'IA | ✅ réglé le 31/12 | faite |
| 13 | Stats anormales au retest | ✅ réglé le 31/12, tableau dans la section | haute |
| 14 | Audibles modifiables pendant le match | ✅ réglé le 31/12 | faite |

## Vue d'ensemble

| Par équipe et par match | Rapide | 2D | NFL |
|---|---|---|---|
| Points | 24,3 | 25,8 | 22-23 |
| Yards par course | 3,85 | 4,23 | 4,2-4,4 |
| Yards par tentative | 6,85 | 6,99 | 7,0 |
| Complétion | **60,0 %** | 63,8 % | 65 % |
| Yards à la passe | 250 | 259 | 220 |
| TD à la passe | 1,78 | 1,87 | 1,4 |
| Interceptions | 0,87 | 0,77 | 0,75-0,8 |
| Sacks | 2,39 | **1,71** | 2,4 |
| Rating médian des titulaires | 94 | 98 | 92 |
| QB à 4 000 yards | 18 | **22** | 10 |
| Receveurs à 1 000 yards | **53** | 31 | 25-30 |

---

## 1. Le rapide creuse trop l'écart entre QB faibles et bons

Matchs complets, titulaires groupés par précision :

| Précision | QB | Complétion rapide / 2D | Yards par tentative rapide / 2D | INT rapide / 2D |
|---|---|---|---|---|
| ≤ 78 | 4 | **46,8** / 55,1 % | **5,3** / 5,8 | **3,7** / 2,5 % |
| 79-84 | 9 | 59,9 / 64,6 % | 7,0 / 7,1 | 2,3 / 2,1 % |
| 85-90 | 14 | 62,8 / 65,7 % | 7,3 / 7,4 | 2,1 / 2,0 % |
| 91+ | 5 | 66,1 / 67,2 % | 7,2 / 7,1 | 2,1 / 2,1 % |

- Pires cas : 32 % de complétion en rapide (le plus bas en 2D : 51 %).
- Interceptions par note du QB (< 76 / 76-82 / 82+) : **4,33 / 2,06 / 1,31 %** en rapide, **2,49 / 2,00 / 1,86 %** en 2D.
- Un QB à 35 interceptions en une saison (2D : 22 au maximum).

**Cause probable :** e52bc3a1 a monté le poids de la précision (`COMP_ACC_SLOPE` 0,0051 → 0,0130) et ajouté celui de l'awareness (`COMP_AWARE_SLOPE = 0.0070`), en plus de l'amplification des écarts à `QB_REF` (précision 89, awareness 83), au-dessus de la moyenne des titulaires. `MATCH_INT = 1.35` s'applique par-dessus.

**Sur 11 saisons de health check** (`e661ab09`, moteur rapide inchangé depuis) : meilleur rating moyen **138** (record NFL 122,5), écart-type des ratings entre titulaires 24,8 (limite 15, NFL 10-11), complétion 58,9 % (limite basse 60).

**À faire :** réduire ces pentes jusqu'à retrouver le 2D sur les quatre groupes, sur des matchs complets. Vérifier les deux bouts, pas seulement les faibles.

---

## 2. Interceptions en 2D

**But : awareness basse → mauvaise décision → interception.** Une bonne awareness doit presque supprimer ces erreurs.

**Constat :** la moyenne est maintenant bonne (0,77 par équipe et par match). Mais entre un QB noté < 76 et un 82+, l'écart n'est que de 2,49 à 1,86 %. À précision et bras égaux (banc 2D), l'awareness 54 / 66 / 78 / 90 donne 2,6 / 1,8 / 1,2 / 1,3 % : rien ne change au-delà de 78. Garder la moyenne à 0,77 en ajoutant la différence.

**Cause :** en 2D la chance d'interception dépend des mains du défenseur et de la profondeur, pas du QB. Un QB imprécis exige même plus de séparation (`THR_ACC`), ce qui le protège.

### Deux sources à séparer

1. **Décision (dépend du QB)** : rare avec une bonne awareness, fréquente avec une basse.
2. **Malchance (tout QB)** :
   - drop qui finit chez un défenseur (aujourd'hui toujours incomplet, `w.mark("drop", ...)`) ;
   - passe cassée à la réception (`breakup`) qui reste en l'air (seul le ballon touché **en vol** peut être intercepté, `TIP_INT`) ;
   - **passe mal ajustée** (au-dessus ou derrière le receveur) captée par un défenseur placé plus loin. Aujourd'hui un ballon hors de portée n'est intercepté que si un défenseur est à moins de 1,45 yard du point de chute (`dd < T2.PLAY_R`, `INT_STRAY`) : le ballon n'a pas de hauteur et ne continue pas sa trajectoire. Lui donner une trajectoire au-delà du receveur ;
   - autres ricochets.

### Mécanique retenue : le défenseur que le QB ne voit pas (à mesurer)

Il croit la fenêtre ouverte et lance vers le défenseur : l'interception vient de la position des joueurs.

```
P(ne pas voir) = clip(0,012 x (88 - awareness), 0, 0,6)     # par défenseur et par action
```

Point de départ seulement : 41 % par défenseur à 54, sans doute trop.

- Modulé aussi par la pression, la maîtrise du jeu appelé, le déguisement du coordinateur défensif.
- Peut disparaître : surtout un LB ou un safety en zone venant de côté. Jamais le défenseur collé à son receveur.
- Ne pas punir deux fois : l'awareness joue déjà sur `read_ok`, `noise_sd`, `max_reads`.
- Option : le défenseur pas vu part plus tôt sur le ballon.

| Où (`plays2d.py`) | Quoi |
|---|---|
| `pass_2d`, près de `read_ok` (~3319) | tirer une fois par action la liste des défenseurs pas vus |
| `_window` (~3006), `_lane` (~3776) | les ignorer, **seulement** dans la perception du QB |
| progression (~3520-3565) | passer la liste à ces deux fonctions |
| `_throw_and_catch`, `d.info["ball_t"]` (~4340) | option du départ anticipé |

Les autres appels de `_window` (drapeau `qb_misread`) restent exacts.

### Replis si ça ne suffit pas

- **Coefficient**, avant `out_of_field = ...` (~4415) :
  `bold *= 1.35 * R.clip(1.0 + 0.015 * (78.0 - qbp["awareness"]) + 0.015 * (82.0 - qbp["accuracy"]), 0.7, 1.7)`
- **QB prudent après une interception** : plus de séparation exigée, retombe après des réussites, dosé par `sensitivity()`, pas pour un gunslinger.
- **Banc** pour un QB qui enchaîne les interceptions.

---

## 3. Passe 2D : courte trop sûre, sacks bas

| Passe (yards aériens) | Complétion rapide / 2D | INT rapide / 2D | Part rapide / 2D |
|---|---|---|---|
| Courte (< 8) | 68,1 / **75,6 %** | 1,8 / **0,6 %** | 63 / 52 % |
| Moyenne (8-17) | 61,5 / 58,4 % | 2,8 / 2,9 % | 29 / 36 % |
| Profonde (18+) | 35,3 / 42,0 % | 7,2 / 6,0 % | 8 / 11 % |
| Ballons jetés | 5,6 % | 2,6 % | |

Réglé ou proche : yards par tentative (6,99), complétion (63,8 %), profonde (dans la norme), interceptions en moyenne.

**Reste à faire :**

1. **Passe courte trop sûre :** ramener la complétion de 76 vers 70 % et remonter les interceptions (0,6 %).
2. **Sacks trop bas :** 1,71 par match, viser 2,4.
3. TD (1,87) et QB à 4 000 yards (22) encore hauts.

**La maîtrise du playbook n'est pas la cause.** Même saison 2D, avec la maîtrise (jeux appelés sus à 70 en attaque, 81 en défense) puis module coupé (55 et 74 pour tous) : à corriger dans le moteur de passe.

| 2D | Avec maîtrise | Sans |
|---|---|---|
| Complétion courte | 75,6 % | 77,4 % |
| Interceptions courtes | 0,6 % | 0,6 % |
| Sacks par match | 1,71 | 1,86 |
| Complétion globale | 63,8 % | 64,9 % |
| Yards par tentative | 6,99 | 7,08 |
| TD à la passe | 1,87 | 1,79 |

---

## 4. Gérer l'avance en 2e mi-temps

**Symptôme** *(health check sur `6b966ab0`)* : jusqu'à 62 TD (record 55) et 6 600 yards (record 5 477) pour un QB.

**Code (`ai.py`), équipe devant :**

| Règle | Effet actuel |
|---|---|
| `clock_mode`, `MILK_Q4 = 300` | 5-minute offense sous 5:00, quel que soit l'écart |
| `situation_pass_prob`, Q3 | au plus -8 points de % de passes |
| `situation_pass_prob`, Q4 | réduction seulement sous 7:00 |

**Trou :** au Q4 entre 15:00 et 7:00, l'avance ne change rien.

**Mesuré sur `28ffc3fb`** (part de passes, équipe devant de 14 points et plus / match serré à 7 points ou moins) :

| Moment | Rapide | 2D |
|---|---|---|
| Q3 | 47 / 59 % | 50 / 58 % |
| Q4, de 15:00 à 7:00 | **56 / 61 %** | **59 / 59 %** |
| Q4, sous 7:00 | 24 / 52 % | 22 / 59 % |

**À faire :**

- Dès le Q3, moins de passes selon l'avance, de plus en plus avec le temps.
- 5-minute offense plus tôt si l'avance est grande (modèle : `hurry_window`). Exemple : 5:00 jusqu'à 7 points, puis +45 s par point ; possible dès le Q3.
- 7 points ou moins en début de Q3 : presque aucun changement.
- **Philosophie du coach :** prudent = gère plus tôt, agressif = attaque plus longtemps (`aggressiveness`) ; `run_pass` du coordinateur règle l'ampleur.

**Vérifier :** `stat_max_pass_td`, `top_qb_yards`, `points_per_team`, `one_score_share`, `blowout_share`.

---

## 5. Éviter les bons défenseurs (Revis)

**But :** bons coachs et bons QB ne lancent pas vers un corner comme Revis : il doit être **nettement le moins visé**.

| CB par quart de note, faible → meilleur | Rapide | 2D |
|---|---|---|
| Cibles par joueur | 76 / 101 / 88 / 78 | 66 / 60 / 61 / 65 |
| Yards par cible | 6,5 / 7,3 / 6,4 / 6,4 | 6,6 / 7,4 / 7,8 / 6,9 |
| Complétion | 64 / 62 / 62 / 54 % | 66 / 61 / 61 / 59 % |

Les meilleurs CB défendent mieux, mais sont autant visés que les autres (surtout en 2D).

**Cause :** la couverture pèse sur l'ouverture pendant l'action, rien ne fait éviter un défenseur avant le snap. `STAR_ATTENTION` ne vise que les receveurs.

**À faire :**

- **Coach :** progression qui commence loin du meilleur corner, selon son gameplanning (`_progression` dans `plays2d.py` ; `candidates` dans `resolve.py`).
- **QB :** exige une fenêtre plus nette face à un défenseur réputé ; un bon QB respecte cette méfiance, un mauvais lance quand même.
- Les cibles perdues vont aux autres receveurs.

---

## 6. Plaquages assistés

| Meilleur joueur | Rapide | 2D | NFL |
|---|---|---|---|
| Plaquages | 130 | 180 | 170+ (assistés compris) |
| Plaquages pour perte | **9** | 27 | 20-30 |

- **Aucun plaquage assisté** : un seul plaqueur par action (`game.py` ~1357 course, ~1461 passe).
- **`tfl` sur les courses seulement** : un sack n'ajoute que `sacks=1`.

**À faire :** 1 ou 2 assistants dans une colonne `assist_tackles`, et un sack compté aussi en plaquage et `tfl`. **Attention :** en 2D le meilleur est déjà à 180 en solo ; ajouter des assistés impose de répartir les plaquages solo. Adapter `stat_max_tackles` (`Game/league_health.py`) et `Game/boxscore.py`.

---

## 7. Les mêmes équipes dominent (à diagnostiquer)

**31/12, mesuré en fin de 11e saison** (moteur rapide, chaque équipe rejouée 24 fois, écart de force réelle en points par match ; NFL environ 6) :

| Ce qu'on égalise entre les 32 équipes | Écart de force |
|---|---|
| Rien | 9,0 |
| Les joueurs (mêmes notes par poste) | 6,6 |
| Les notes des coachs | 7,7 |
| La cohésion et le moral | 8,1 |
| Les systèmes de jeu | 9,6 (plus en cause) |
| La maîtrise du playbook | 9,0 (pas en cause) |
| Joueurs, coachs et systèmes | 4,6 |

Les systèmes ne sont plus en cause. Il reste les joueurs, puis les coachs, puis la cohésion (gagner la fait monter, ce qui fait gagner). Baisser le poids des coachs de 30 % et celui de la cohésion et du moral de 40 % ramène l'écart de 8,5 à 7,6. **Pas appliqué : c'est un choix de jeu**, ça rend ces leviers moins utiles au joueur.

11 saisons sur `e661ab09` : persistance des victoires **0,59** (limite 0,42), écart de force réelle entre équipes 0,18 (limite 0,16, NFL ~0,145), 1,3 équipe à 15 victoires et plus par saison. **Cause trouvée (30/12)** : le **système de jeu**, pas les joueurs. Sur 5 saisons, la note du QB n'a aucun lien avec les victoires (corrélation autour de 0), le staff 0,1, les autres titulaires 0,35. Chaque équipe vivait sur un seul concept : `texas` 49 % des passes en West Coast, `rub_pick` 28 % en Erhardt-Perkins, `pa_leak` 25 % en Wide Zone, `swing` 17 % (3,7 yards) en Option. Un système dont le jeu favori rapporte beaucoup gagnait 8,1 yards par passe, un autre 5,5, et le système reste avec le coach. La maîtrise du playbook pèse aussi (0,6 avec les yards), surtout parce qu'elle suit ces jeux.

**Corrigé :** un concept déjà appelé dans le match s'use, le goût du système pèse moins, un même audible ne sert que deux fois par match. Écart de points entre équipes : 7,6 → 5,8 (NFL environ 6). Reste à faire : `swing`, `bubble_screen` et les RPO rapportent encore trop peu, `verticals` et `pa_leak` beaucoup. Ancienne piste : mesurer effectifs, coachs, maîtrise du playbook, argent. L'écart entre QB (point 1) en est peut-être une partie, non vérifié.

---

## 8. Petits points

**Au 31/12 :**
- Fullbacks : leur note globale ne bouge pas (70,7 → 70,5 en 8 saisons). Ce sont une trentaine de joueurs, et les générés ont un profil différent de ceux du départ. Je n'ai pas touché à la progression pour ça.
- Coordinateurs : 2 saisons en moyenne, dans les limites du health check. Rien à corriger à mon avis.
- Audible oublié : voir le tableau du point 13.

- Interceptions par poste (rapide / 2D) : CB 43 / 32 %, LB 32 / 22 %, S 25 / 46 % (en 2D les safeties en font trop, les CB trop peu).
- Audible oublié : 3,4 yards d'écart avec l'audible appelé (limite 2,5).
- Fullbacks qui dérivent *(mesuré sur `6b966ab0`)* : bloc de passe +10, catching -7, plus jeunes.
- Coordinateurs *(mesuré sur `6b966ab0`)* : 2 saisons en moyenne.

---

## 9. Attributs sans effet visible

**Fait le 31/12 :**
- RB, agilité : le porteur tente un crochet en un contre un avant le contact. Réussi, le défenseur passe dans le vide ; raté, il perd son élan. Effet modeste : 0,2 à 0,5 yard par course selon la mesure.
- OL, awareness : face à un blitz, un lineman peut ne pas voir venir son homme.
- RB, blocage de passe : 26 % de pressions avec un bon bloqueur, 30,5 % avec un mauvais, contre un blitz à six.
- Trouvé en route : garder le tight end et le back à la protection rapportait 8,3 yards au lieu de 7,1, même sans blitz. Maintenant 7,3, et 7,7 contre un blitz.

**Matrice refaite le 01/01, note complète : `chantier_attributs.md`.** Le route running des WR est tombé le 30/12 à 22 h 49, quand `RECEIVER_WEIGHT` est passé de 2,0 à 0,6 (et pas à cause des receveurs qui tournaient autour de leur cassure). L'awareness de l'OL sert bien face au blitz (+0,8 yard, 3 sacks de moins pour 100 passes).

**Encore ouvert :** blocage de passe du TE, blocage de course des WR, awareness et force des DL, CB et S. La matrice a été refaite sur le moteur final (`FootballEngine/attribute_matrix.html`).

**Mesure :** `python -m FootballEngine.attribute_lab` (page `FootballEngine/attribute_matrix.html`), moteur 2D. Tous les joueurs d'un poste à +15 puis -15 sur une seule note, écart en yards par action, **environ 0,3 de marge d'erreur à la passe et 0,15 à la course**. Mesuré le 30/12 vers 19 h, avant les dernières corrections des zones et de la lecture du QB : à refaire sur le moteur final.

**Ce qui pèse bien :** QB précision 4,2 / awareness 3,6 / bras 3,2 ; WR vitesse 3,4 / réception 2,2 / route running 2,1 ; CB vitesse 2,9 / couverture homme 2,2 / awareness 1,6 ; à la course, appuis de l'OL 1,3 / force 1,2, block shedding des DL 1,3, vitesse du RB 1,2.

| Poste | Attribut | Écart mesuré | Remarque | Priorité |
|---|---|---|---|---|
| RB | vision | 0,2 → **1,3** (course) | ✅ réglé le 30/12 : il fonce dans le trou qu'il a vu, ou il cherche et piétine | faite |
| RB | agilité | 0,3 (course) | devrait compter sur les coupes et les plaquages évités | moyenne |
| OL | awareness | 0,0 | devrait servir à prendre les stunts, les blitz et le bon homme au 2e rideau | moyenne |
| RB, TE | blocage de passe (2 notes) | 0,0 à 0,1 | ils n'aident qu'en deuxième rideau : à cinq rushers la ligne prend tout le monde ; la note doit décider quand il en vient six | moyenne |
| WR | blocage de course (2 notes) | moins de 0,1 | leur bloc existe, mais sa qualité change peu | moyenne |
| DL | awareness | 0,2 (course) | devrait servir à lire les blocs, les traps et les écrans | basse |
| S | force, block shedding | 0,0 à 0,1 | rarement bloqués : normal en partie | basse |
| CB | force | 0,0 | devrait jouer sur la presse à la ligne | basse |
| LB, S, CB | réception | 0,1 à 0,3 | joue sur les interceptions, mal mesurées en yards | à mesurer en INT |
| RB | tenue de balle | 0,05 | joue sur les fumbles, mal mesurés en yards | à mesurer en fumbles |

**À faire :** corriger dans l'ordre des priorités, par un mécanisme visible sur le terrain (pas un bonus caché), puis refaire la matrice et le recalage du rapide. Ne pas toucher aux notes elles-mêmes ni à la progression.

---

## 10. Le double team sur un DL désigné ne se fait qu'une fois sur deux (2D)

✅ **Réglé le 31/12.** La ligne glisse d'un cran : le lineman libre est toujours le voisin du DL désigné. Pris à deux sur 97 % des passes (68 % avant), et ses sacks sont divisés par deux. Les autres rushers, seuls face à leur homme, en prennent un peu plus.

**Symptôme (partie en cours, 31/12) :** un DL à 5 sacks alors qu'il est désigné « double team » depuis son 2e.

**Mesure** (`22f7f73b`, matchs 2D, DL désigné dès le début) : à 4 rushers il reste toujours un lineman libre, mais le DL désigné n'est pris à deux que sur **47 %** des passes (206 sur 438). Tous rushs confondus : 37 à 41 % (6 à 10 % sans désignation). Ses sacks ne baissent pas sur l'échantillon (16 et 16 ; 10 sans, 11 avec pour un autre DL).

**Cause :** dans `pass_2d` (`plays2d.py`), le lineman sans rusher reçoit `info["help"]`, mais n'engage que s'il passe à moins de 3 yards du DL (`help_t.dist(o) < 3.0`). C'est le lineman resté sans homme, souvent à l'opposé : écart latéral médian au snap de **4,5 yards** quand la prise à deux n'a pas lieu (227 cas sur 232 avec un aideur assigné), 2,1 quand elle a lieu.

**À faire :** faire aider le voisin du DL désigné (et décaler les assignations), ou faire glisser la protection vers lui. Vérifier qu'à 4 rushers le DL désigné est pris à deux presque toujours et que ses sacks baissent. Le moteur rapide applique toujours son bonus : revérifier l'alignement des deux.

---

## 11. Pénalités : animation de l'arbitre et choix d'accepter ou refuser (ajout, priorité basse)

✅ **Réglé le 31/12.** L'IA compare les deux suites (down, distance, position) et refuse quand l'action l'arrange mieux. Quand le choix se discute, le jeu vous le demande, avec le conseil du staff. Une pénalité refusée est écrite dans le compte rendu. L'arbitre avait déjà ses gestes (`replay3d.js`).

- **Animation :** l'arbitre annonce la faute avec le geste correspondant (le match 3D lance déjà le mouchoir, `replay3d.js`).
- **Choix :** proposer au coach **accepter ou refuser** la pénalité, avec les deux situations affichées (down, distance, position). Aujourd'hui je n'ai trouvé aucune logique de refus dans le moteur. L'IA doit faire ce choix elle aussi (refuser quand le résultat du jeu est meilleur), dans les deux moteurs.

---

## 12. Gestion du temps par l'IA (à revoir)

✅ **Réglé le 31/12.** Votre head coach ne prend un temps mort pour casser une série qu'en 1re mi-temps, après 5 premiers essais et 60 yards (avant : 3 et 40, à tout moment). Menée d'un ou deux points et à portée de field goal, l'IA use bien l'horloge ; l'équipe qui mène se sert désormais de ses temps morts pour garder de quoi répondre. Drill de 2 minutes avant la mi-temps aussi avec 10 points d'avance.

Cas signalés en partie (avant les correctifs d'équilibrage, à revérifier) :
- temps morts pris beaucoup trop tôt ;
- fin de match, menée de 2 points et déjà à portée de field goal : l'IA se presse pour marquer un touchdown au lieu de faire tourner l'horloge et de taper au dernier moment.

À revoir : temps morts (`timeout_choice`, `staff_timeout`), rythme (`clock_mode`), coup de pied avant le 4e down (`kick_before_fourth`) dans `ai.py`, spike et genou dans `game.py`. Le point 4 (gérer l'avance) ne couvre que l'équipe qui mène.

---

## 13. Stats anormales après les correctifs (retest sur `22f7f73b`, priorité haute)

✅ **Après la nuit du 31/12**, saisons complètes depuis le preset (3 en 2D, 11 en rapide) :

| Stat | Rapide | 2D | NFL |
|---|---|---|---|
| Points par équipe | 24-27 | 23-24 | 22-23 |
| Complétion | 64-65 % | 64-65 % | 65 % |
| Interceptions par match | 0,73-0,92 | 0,72-0,79 | 0,75-0,8 |
| Sacks par match | 2,4-2,9 | 2,3-2,6 | 2,4 |
| Yards par course | 4,2-4,65 | 4,1-4,4 | 4,2-4,4 |
| Receveurs à 1 000 yards | 17-43 | 18-23 | 25-30 |
| Record de sacks d'un joueur | 14-20 | 19-24 | 22,5 |
| Record de plaquages | 166-179 | 186-210 | ~180 |
| Rating moyen des titulaires (écart-type) | 91-99 (11-22) | 92 (11,5-13,8) | 92 (10-11) |

Ce qui était faux :
- **Cibles** : sur beaucoup de jeux, le QB visait presque toujours le même joueur (`mesh` 98 % au tight end, `swing` jamais au back). Il choisit maintenant son côté avant le snap, le coordinateur place son premier receveur (tête du depth chart) là où va le ballon, et le moteur rapide tire ses cibles dans les parts mesurées en 2D (`target_share.json`, à refaire quand le 2D change).
- **Plaquages** : dans les matchs de ligue (sans graine), le plaquage assisté allait toujours au même coéquipier. Un corner finissait à 241 plaquages.
- **Routes** : un receveur qui dépassait sa cassure tournait autour au lieu de repartir.
- **Écrans** : le tunnel sous center finissait en sack une fois sur deux, la bulle partait trop tard.

Encore haut : le meilleur QB dépasse souvent 5 500 yards, et le moteur rapide gagne environ 2 points par match en 10 saisons.

3 saisons de 17 journées par moteur, ligue 2050, sans blessures.

| Stat | Rapide | 2D | NFL |
|---|---|---|---|
| Receveurs à 1 000 yards | **42-50** | **10-13** | 25-30 |
| Record de sacks d'un joueur | 15-19 | **20-27** | 22,5 |
| Record de plaquages (avec assistés) | 153-168 | **206-227** | ~180 |
| Record de plaquages pour perte | 20-28 | **38-43** | ~30 |
| Yards par tentative | 6,7-6,9 | **6,4-6,5** | 7,0 |
| Complétion, passe courte | 68-69 % | **74 %** | ~70 % |
| Complétion globale | 61-61,5 % | 63 % | 65 % |
| Écart de points entre équipes (écart-type de la marge) | 7,7-9,2 | 7,1-8,4 | ~6 |

- **Receveurs :** les deux moteurs sont en désaccord complet. En rapide trop de receveurs à 1 000 yards, en 2D trop peu : comparer la répartition des cibles entre receveurs.
- **Records défensifs en 2D :** un même défenseur concentre trop de sacks et de plaquages.
- **Éviter les bons CB (point 5) :** net en rapide (meilleur quart visé 14 à 28 % de moins), faible en 2D (8 à 13 %).
- **Domination (point 7) :** écart entre équipes encore au-dessus de la NFL ; à confirmer par un health check de 11 saisons.

Ce qui tient sur les 3 saisons : écart entre QB faibles et bons identique dans les deux moteurs, gestion de l'avance, sacks par équipe (2,3 à 2,6), meilleur rating de QB (108-118).

---

## 14. Modifier les audibles pendant le match (ajout, priorité moyenne)

✅ **Réglé le 31/12.** Écran Lineup du match, onglet « Audibles » : ajouter ou retirer à tout moment, en attaque et en défense, pris en compte au snap suivant. L'écran dit aussi quels audibles l'adversaire commence à reconnaître.

**Aujourd'hui :** la feuille d'audibles se règle avant le match (Playbook → Audibles). En match, aucun écran ne permet d'en ajouter ou d'en retirer, et le moteur la construit une fois par match puis la garde (`_audible_sheet`, `game.py`). En pré-snap on peut seulement changer de jeu à la ligne.

**À faire :** pouvoir ajouter et retirer des audibles en cours de match, au moins à la mi-temps (et idéalement entre deux séries), en attaque et en défense, avec prise en compte immédiate. C'est d'autant plus utile que la défense reconnaît maintenant un audible répété.

---

## Vérifier après chaque fix

- `Game/reports/league_health.txt` et `.csv` : `int_per_team_game`, `completion_pct`, `sacks_per_team_game`, `qb_rating_mean`, `points_per_team` (à partir de la saison 3).
- Les quatre groupes de précision du point 1, dans les deux moteurs.

## La défense apprend pendant le match (31/12)

Le point 7 tenait en partie à deux limites arbitraires : « pas plus de deux fois le même audible » et l'usure des jeux chez l'IA. La première est supprimée, la seconde allégée. À la place, une règle visible sur le terrain, la même pour l'IA et pour le joueur :

- La première fois, la défense ne sait rien. Ensuite, plus elle a vu un concept dans le match, plus ses joueurs le reconnaissent. Un bon coordinateur défensif et une bonne awareness accélèrent l'apprentissage.
- En 2D, un défenseur qui reconnaît le jeu quitte sa zone et coupe la route. Effet mesuré après environ 7 répétitions : `out` 7,8 → 5,9 yards, `curl` 6,1 → 5,0, `pa_leak` 9,7 → 8,0, `texas` 7,9 → 7,1.
- La feinte du même concept punit cette défense : `sluggo` après la slant (5,7 → 8,9), `stick_nod` après le stick (8,6 → 11,3). L'IA s'en sert quand la route de base a été assez vue.
- Un audible répété s'entend : la défense reconnaît le mot. Le staff prépare donc deux réponses par lecture, et le QB passe à l'autre quand la première est usée.
- Résultat : le jeu le plus appelé d'un système passe sous 28 % des passes (`texas` en West Coast était à 43 % sans les deux derniers ajouts).
- `double_move` : le receveur tournait autour de sa fausse cassure et le QB lançait dessus. Corrigé pour toutes les routes : un receveur emporté par sa vitesse repart d'où il est. La feinte rapporte maintenant 6,9 → 8,6 yards.

## Domination, bonus cachés, renouvellement des coachs (31/12)

**Bonus cachés retirés.** Jeu signature (+1,2), adéquation au système (jusqu'à ±2), ajustement de mi-temps (+1,5 à 2), points de procédure lue (jusqu'à 12), points du counter (jusqu'à 8). En 2D aussi : points de front, de formation et de couverture par jeu. À la place, ce que la défense a vu se joue sur le terrain : le linebacker qui reconnaît la course file au trou (jusqu'à −0,9 yard), trompé il part de l'autre côté (+1 yard). À la mi-temps, ce que le staff a revu compte comme vu 4 fois de plus.

**Encore en place, à savoir :** qualité des coachs (`COACH_POINTS`), focus du plan de match, préparation aux situations, mentalité de 3e essai, moral et cohésion. Le moteur rapide garde ses points par jeu (`play.fit`, `play.bonus`) : il n'a pas de terrain, ils servent à le caler sur le 2D.

**Playbook personnel (`coach_book.py`) :** 8 à 12 favoris, 2 formations, 2 ou 3 habitudes par coordinateur offensif ; 2 couvertures, une pression, 1 ou 2 habitudes en défense.

**Film (`film.py`, `Teams/film.json`) :** une fiche par coach, qui le suit d'équipe en équipe. Un favori se lit après 4 à 6 matchs, davantage s'il marche et si le coach gagne. La moitié s'oublie à l'intersaison. Un novice n'a aucun film : seule sa philosophie est connue, puis la présaison donne une idée (elle compte à moitié et chacun cache son jeu).

**Renouvellement :** semaines 5, 9, 13 et intersaison. Le coach remplace ses jeux usés et ses habitudes lues, et invente des passes (`coach_lab.py`) répétées en 2D avant d'être gardées. Play calling : nombre d'idées et choix du moment. Gameplanning : qualité de l'analyse, pour ses jeux comme pour ceux des autres.

**Vestiaire (`locker_life.py`) :** réunion, titulaire sous son niveau, match piège, suffisance, ego, coordinateur courtisé, fatigue. Chaque événement part d'un fait mesuré. Deux semaines au moins entre deux événements.

**Élan :** il vient de la surprise, et un favori mené se crispe.

**Trouvé en route :**
- En rapide, blitzer coûtait 0,65 yard par passe à la défense, alors qu'en 2D ça lui en rapporte 0,3. Les coachs qui blitzent perdaient toutes leurs saisons. Corrigé.
- En rapide, un jeu créé (coach ou joueur) rapportait 3 yards de trop : aucun calage. Corrigé.
- Une équipe qui changeait ses deux coordinateurs et s'effondrait pouvait finir à −34 points par match. Elle revient maintenant aux bases et son moral remonte plus vite.

**Poids des joueurs (vérifié le 31/12, rien à corriger).** Les titulaires d'un poste montent d'un écart-type d'équipe, mêmes affiches rejouées, points par match (rapide / 2D) : OL 1,0 / 1,0 ; DL 0,5 / 0,5 ; QB 1,2 / 0,7 ; LB 1,4 / 0,4 ; CB 0,6 / −0,1 ; WR 0,3 / 0,0 (erreur ± 0,2 / ± 0,3 à 0,4). En yards par action, bien moins bruité, les deux moteurs sont d'accord à l'erreur près : QB +0,24 / +0,31 à la passe, CB −0,15 / −0,13, LB −0,20 / −0,13 à la passe et −0,12 / −0,18 à la course. En égalisant les joueurs entre équipes, l'écart de force passe de 6,4 à 4,4 : c'est le premier facteur.

**Reste ouvert :**
- Domination : voir la section suivante (0,43 sur 11 saisons rapides, limite 0,42 ; 0,59 puis 0,50 avant).
- **Chantier à part : creuser l'écart entre les effectifs.** Les équipes se ressemblent trop (écart-type de la note moyenne des WR entre équipes : 1,3 point ; QB 2,2). Bien recruter se voit donc peu. Ça touche à la progression et à la draft : health check complet, et risque de renforcer la domination.

---
## Domination : diagnostic et plan de cap (31/12, soir)

**Diagnostic** (6 saisons, 24 000 matchs où chaque morceau d'une équipe est le sien ou celui de la moyenne) : écart entre équipes = joueurs 44 %, maîtrise du playbook 24 %, moral 21 %, coachs 7 %. Ce qui dure l'année d'après : joueurs 50 %, playbook 30 %, moral 18 %. Baisser un de ces poids ne change presque rien au lien d'une année à l'autre (0,03 au mieux). La cause : rien ne redistribue les effectifs, toutes les équipes dépensaient 97 % du plafond, faibles ou fortes.

**Report de plafond (`core.carry_over`) :** 100 % du plafond non utilisé, sans limite, pour tout le monde, comme dans la NFL (il était limité à 10 % pour le joueur, 5 % pour l'IA). Le health check (`headless.py`) ne l'appliquait pas du tout : corrigé.

**Plan de cap (`Game/cap_plan.py`) :** une équipe qui n'a pas de quoi jouer le titre (score sous 0,42) garde 8 à 15 % de son plafond selon que son GM regarde loin, puis dépense son report l'année d'après. Mesuré : −6,7 points par match l'année d'avant, −3,5 l'année d'épargne, −1,1 puis −0,5 ensuite. Limité aux seules équipes « rebuild », le plan touchait 2 ou 3 équipes par an et ne changeait rien à la ligue.

**Coordinateurs (`coach_hiring.unit_ranks`) :** un coordinateur se fait un nom par les points et les yards de son unité. Premier quart de la ligue : on l'appelle pour un poste de head coach, et les universités le courtisent davantage. Les 8 meilleures attaques gardaient leur coordinateur à 65 %, maintenant 48 %.

**À confirmer :** une seule série de 11 saisons ; d'une série à l'autre, le lien varie d'environ 0,05 à réglage égal.

---
## Le joueur a-t-il un impact ? Expert coach et expert GM (31/12)

Joueurs scriptés, avec seulement ce que l'interface montre. Mêmes équipes, mêmes staffs, mêmes règles que l'IA.

**Coach** (points par match contre l'IA, mêmes affiches, 500 matchs en 2D, 600 à 800 en rapide) :

| | 2D | Rapide |
|---|---|---|
| Expert complet (film, jeux, couvertures, tags, 4e essais, plan) | +4,8 ± 0,9 | +8,7 ± 0,8 |
| Choix des jeux en attaque | +2,7 ± 0,8 | +4,8 ± 0,7 |
| Couvertures, tags et appariements en défense | +2,0 ± 0,9 | +4,6 ± 0,8 |
| 4e essais | +0,5 ± 0,5 | |
| Plan de match tiré du film | −2,0 ± 0,9 | −0,8 ± 0,5 |
| Novice (appels au hasard) | −6,0 ± 0,8 | −4,7 ± 0,8 |

**Plan de match (refait le 01/01, voir la dernière section) :** la valeur d'un focus (`gameplan.matchup_fit`) vient des notes des joueurs adverses et du style du coordinateur, pas de ce que l'équipe montre en match. Même en lisant cette adéquation exacte, on ne bat pas nettement le plan du staff (−1,6 ± 0,8 en 2D, +0,7 ± 0,4 en rapide).

**GM** (2 ligues rapides de 6 saisons, 4 équipes expertes et 4 novices par ligue, moyennes 2038-2042) : expert 10,2 victoires et +4,2 points par match (7,2 victoires avant), novice 8,6 (8,2 avant), IA environ 8,2. Le novice perd pourtant 0,5 à 1 point de note chez ses titulaires sans perdre de matchs : mal gérer n'est pas puni.

---
## Expert GM + coach sur 10 saisons, et camp des coordinateurs (01/01)

Une équipe tenue par l'expert (GM et coach, ses matchs en 2D), 31 équipes IA. Falcons : 5 Super Bowls en 10 ans. Bears : 0, puis 6 en 10 ans après la correction ci-dessous.

**Bug corrigé :** depuis les playbooks personnels, un coordinateur avait une dizaine de favoris et n'en travaillait qu'un ou deux au camp. `ai_base_offense` et `ai_base_defense` partent maintenant de ses favoris (7 à 8 au camp), et `refresh_bases` met la base à jour quand il installe un jeu en saison. Ligue stable : 23,8 points par match, 63 % de passes réussies, 4,4 yards par course, lien n/n+1 0,40.

**Pas réglé :** les équipes IA en Option / RPO restent dernières (−3,0 points par match avant, −4,4 ± 0,7 après ; 5,9 victoires). Leurs joueurs et leurs coachs sont dans la moyenne, et à maîtrise égale le système vaut les autres en 2D. La maîtrise du QB à la course reste à 60 contre 75 à 92 ailleurs.

**À surveiller :** Falcons avant correction et Bears après, l'expert gagne 11 titres en 20 saisons : un très bon joueur domine beaucoup.

**Coach seul (01/01), GM IA, 10 saisons chacun, camp corrigé :** Bears 3 Super Bowls, 10,4 victoires ; Falcons 4 Super Bowls, 12,0 victoires (dont 3 avec un head coach noté 53 en play calling et 46 en gameplanning). En GM + coach : 6 et 5 (Falcons mesurés avant la correction du camp). Ces Falcons ont une attaque dans les 9 premières chaque année avec un QB classé 21e à 32e ; chez les Bears, l'attaque tombe de 1re à 21e quand le QB passe de 1er à 32e. Poids du QB à vérifier.

---
## Le plan de match est un pari sur le film (01/01)

**Avant :** la valeur d'un focus venait d'un calcul caché (notes adverses, style du coordinateur). Lire le film perdait 2 points par match contre le staff.

**Maintenant (`gameplan.bet`, dans les deux moteurs) :** un focus gagne `mise × (1 − part)` quand ce qu'il prépare arrive, et coûte `mise × part` sinon, où `part` est la fréquence moyenne dans la ligue (`SHARE`). Il vaut donc environ zéro contre une équipe moyenne. Aucune note adverse n'entre dans sa valeur.
- Défense (`stop_*`, `cover_*`) : les défenseurs reconnaissent le jeu ou mordent (`defense_read`, `with_read`), et exécutent mieux ou moins bien (`defense_exec`).
- Attaque contre la défense (`beat_man`, `beat_zone`, `protection`) et pression : points d'exécution.
- Travail sur soi (`run_*`, `pass_*`, `press_man`, `zone_discipline`) : ces jeux mieux exécutés, les autres un peu moins.
- Mordre coûte plus de terrain que reconnaître n'en rapporte (mesuré) : `BITE` et `RUSH_ON_RUN` compensent.
- Le staff IA lit le même film, avec une erreur qui dépend de son gameplanning (`STAFF_BLUR`).

**Mesures, réglage final** (points par match contre la même équipe sans plan, mêmes affiches) :

| | 2D (1000 matchs) | Rapide (1600 matchs) |
|---|---|---|
| Plan tiré du film | +3,1 ± 0,6 | +3,5 ± 0,5 |
| Plan du staff | +1,7 ± 0,6 | +2,4 ± 0,5 |
| Plan au hasard | −0,4 ± 0,6 | +0,1 ± 0,5 |

**Score moyen, mêmes affiches, avant → après :** 25,9 → 25,4 en 2D (700 matchs), 25,1 → 24,3 en rapide (1500). Course 4,39 → 4,30 en 2D, passe 7,83 → 7,81.

**À savoir :** un plan au hasard perd 2 points contre celui du staff, mais ne fait pas pire que pas de plan du tout. Pas encore vérifié sur plusieurs saisons enchaînées.

---
## À dépiler (01/01, 14 h 21)

| # | Chantier | État |
|---|---|---|
| A | **Échange en pistol sur les jeux à lecture** : le QB se retourne vers le back et le défenseur lu est dans son dos (141° en moyenne, 30° en shotgun). Il doit faire un pas de côté, garder la poitrine vers le défenseur et tendre le ballon derrière lui. | fait : il s’écarte, le back passe entre eux ; pistol et shotgun se valent en read option (3,6 yards). Reste les pitchs et power read |
| B | **Nouvelle attaque Run n Shoot**, distincte d'Air Coryell : personnel 10, tous les receveurs lisent la couverture et choisissent leur route (Go, Choice, Switch, Streak, Slide), motion qui révèle homme ou zone, courses draw, trap et zone intérieure. Défauts organiques : pas de TE pour bloquer, et une lecture différente entre QB et receveur envoie le ballon dans le vide. | fait (01/01) : cinq concepts et le système ; le QB lit le même défenseur que le receveur. En 2D (150 matchs, mêmes affiches, maîtrises égales) : 21,2 points, écart +2,2 ± 1,2, contre +1,1 à +2,6 pour Air Raid, Coryell et West Coast. Reste : aucun coordinateur actuel ne le joue, moteur rapide pas calé sur ces concepts, pas de faiblesse visible au blitz |
| C | **Évaluation des joueurs selon la philosophie**, avec la variance du GM et des scouts. Coach ou GM : ça dépend de leur poids. **Un coach réputé impose son profil** ; un coach sans réputation suit davantage la vision du GM. Health check complet (salaires, starters par tour, âge). | fait : réputation du head coach (note, expérience, bilan, titres ; `Coaches/reputation.py`), vision du GM (`Teams/gm_model.vision`), part des coachs de 15 à 90 % dans les profils cherchés (joueurs et draft), visible dans Staff et la fiche adverse. La composition suit toujours les coachs. Si vous êtes le GM, vos évaluations suivent vos coordinateurs. Avant / après sur 6 saisons : âge des titulaires 26,7 / 26,7, titulaires issus du tour 1 6,2 / 7,3 %, des tours 1 à 3 16,9 / 17,1 %, masse salariale 99 % du plafond, parts de salaire par poste à moins de 1 point |
| D | **Le TE ne sert à rien** : route running 0,2 puis −0,2 yard (marge 0,3), vitesse et réception 0,4, blocs de course 0,3, blocage de passe 0,1. Il doit peser par ce qui le définit : bloquer au point d'attaque, libérer la ligne, et être un problème pour les linebackers et les safeties dans le milieu. | fait (01/01) : resté en protection, il prend l'ailier seul s'il en est capable et rend le tackle à l'intérieur, sinon il double avec lui (avant, 2 fois sur 3 il ne touchait personne) ; son poids réel (250 livres contre 205 pour un safety) compte au ballon disputé, au plaquage manqué et en tombant ; il casse les plaquages par la puissance ; le coordinateur va chercher son duel contre un LB ou un safety qu'il domine (`plays2d._edge_block`, `_heft_edge`, `_hunted_end`). En matchs complets, ses notes à +12 contre −12 : 3,9 ± 0,9 puis 5,8 ± 0,8 points par match (WR 10,7, RB 9,8, OL 16,5). Points par équipe inchangés. Reste : awareness et route running du TE seuls pèsent peu |
| E | Pass rush des LB, tenue de balle et protection des RB, presse des CB (`chantier_attributs.md`) | fait (02/01) : le blitzeur arrivé lancé joue un choc au contact, le back doit voir le blitzeur avant de le tenir, le corner fort retient son receveur, les coachs pressent selon leurs corners. Chiffres dans `chantier_attributs.md`. 60 matchs 2D : 19,7 points par équipe avant et après |
| F | Test de débauchage des coachs instable (un échec sur quatre environ) | fait : le coordinateur choisi était parfois aussi head coach, donc indébauchable |
| G | **Blitz** : « green dog » (le défenseur en homme part sur le QB si son vis-à-vis bloque ; battu par un back ou un TE qui bloque puis sort), « Everyone » à sept rushers ou plus, blitz d'un défensive back. Face à une surcharge, le QB et son receveur chaud coupent court s'ils la voient | fait. 200 matchs 2D : 19,6 puis 19,7 points par équipe, sacks 6,2 % puis 6,4 % |
| H | **Routes à lecture** : le receveur parti ailleurs que le ballon doit le voir, freiner et se retourner ; la maîtrise du jeu par le QB et le receveur compte dans la lecture (`plays2d.same_page`, affichée dans le playbook) | fait. En désaccord, 22 % de passes complétées (63 % avant) ; désaccord 13 % sur un jeu su à 100, 38 % sur un jeu su à 20 |
| I | L'IA appelle « bloque puis sort » pour son back : 6 % de ses passes, plus souvent quand elle attend de l'individuelle ou a déjà vu un green dog. Le moteur a été corrigé avant : le back cogne vraiment le rusher du bord, ramasse un rusher échappé, et le QB lui lance tout de suite si son défenseur l'a lâché. Contre un green dog : 4,9 -> 5,4 yards par passe (7,2 quand elle va au back). Ailleurs : neutre. Le tight end aussi : il cogne et sort en 0,7 s au lieu de 1,5, garde sa place dans les lectures ; il ne coûte presque plus rien (-0,2 yard au hasard des appels, neutre quand l'IA le choisit). Back et tight end ensemble contre un green dog : +1,1 yard | fait |
| J | **Un plan de match sensé bat-il l'IA ?** | fait (02/01) : oui. 420 matchs 2D : un plan varié qui lit la situation +3,3 points par match, un coach qui connaît le rendement des jeux et la couverture probable +4,5 (marge 0,8). L'ancien plan du test perdait 1,6 point parce qu'il enchaînait douze jeux depuis deux alignements : la défense les reconnaissait. Moteur inchangé, test corrigé. Détail dans `balance.md` |
| K | **Jeux de passe trop faibles** en match : bubble screen 2,4 -> 3,6 yards (4,8 contre la Cover 3, presque rien contre l'individuelle collée : voulu), wheel 2,8 -> 4,5, sprint out 3,9 -> 4,5 et pertes de balle (4e descentes ratées comprises) 6 % -> 5 %. Répétés à chaque action ils perdent contre l'IA (-22, -14, -8,5 points par match). Reste : l'IA appelle beaucoup le sprint out | fait |


---
## Health check 25 saisons sur `8c6d9bb4c` (TE, duels, évaluation par philosophie)

Comparé au run précédent (`6f6bcb76e`). Un seul run de chaque côté : les petits écarts sont du bruit. Il ne couvre ni la formation unbalanced ni le playbook du joueur, commités après.

**Ce qui va mieux**
- La persistance des victoires et la dynastie des Buccaneers ne sont plus signalées : 16 champions différents (14 avant).
- Le staff compte un peu plus : corrélation staff / victoires de −0,02 à 0,18, mandat moyen d'un head coach de 5,7 à 4,7 saisons, plus long mandat de 24 à 17.
- Moins de busts : 4,8 % puis 3,0 %.
- Les dérives d'agilité et d'apprentissage des QB ont disparu. Saisons sans victoire : 2 puis 1.

**Moyennes sur 25 saisons (avant → après)**

| | Avant | Après |
|---|---|---|
| Sacks par équipe et par match | 2,29 | 2,42 |
| Joueurs à 10 sacks et plus | 18,8 | 22,4 |
| Fumbles par équipe et par match | 0,52 | 0,49 |
| Passes complétées | 62,5 % | 62,0 % |
| Passer rating moyen | 83,9 | 82,7 |
| Points par équipe | 22,8 | 22,6 |

Les sacks en hausse et les fumbles en baisse vont dans le sens du commit des duels.

**À traiter**

| Priorité | Point | Détail |
|---|---|---|
| 1 | **Les notes expliquent moins les résultats** | Corrélation victoires / note du QB 0,25 → 0,16, des autres titulaires 0,18 → 0,13, note du QB / passer rating 0,57 → 0,45, victoires par point de note 0,87 → 0,77. Hypothèse, non vérifiée : les nouveaux effets (duels, TE) pèsent sans être dans la note. À confirmer par un second run avant de toucher à la note. |
| 2 | **Blessés en playoffs qui rejouent au tour suivant** | 2,8 sur les 5 dernières saisons (maximum 2,0). Signalé aussi aux runs précédents, mais la moyenne sur 25 saisons est de 2,0 (2,16 avant) : à la limite. |
| 3 | **Équipes qui ménagent leurs titulaires** | Elles gagnent 68 % sur les 5 dernières saisons (maximum 65 %), 53 % sur 25 saisons. Échantillon petit (3 % des titulaires) : à surveiller, pas à corriger. |
| 4 | **Saisons à 4 000 yards** | Alerte de dérive 5,6 → 10,4 QB ; la moyenne sur 25 saisons ne bouge pas (7,4 → 7,3). |
| 5 | **Dérives d'attributs** | Réceptions et durabilité des FB en hausse, awareness des FB en baisse, learning des S +6, taille des S −5. Les FB sont peu nombreux ; les S reviennent d'un run à l'autre pour le learning. |
| 6 | **Équipes avec moins de 2 guards** | Plus en alerte, mais arrive encore (moyenne 0,2 équipe par saison). |
