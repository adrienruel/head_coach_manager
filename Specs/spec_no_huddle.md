# Spec : no huddle (jeux travaillés en no huddle) et scouting des situations spéciales

Statut : décisions prises (voir §7), implémenté dans la copie de travail (moteur, scouting, apprentissage) ; écrans Playbook / Game plan / Entraînement à faire.

## 1. Ce qui existe déjà (à réutiliser)

- `ai.clock_mode` : « hurry » (2-minute drill de la mi-temps, ou fin de match en étant mené, ≤ 5:00 au 4e quart) et « milk » (5-minute offense, devant au 4e quart). Aujourd'hui « hurry » = horloge rapide (`game._runoff`, sorties de terrain) mais **sans coût ni apprentissage** : n'importe quel jeu se joue en no huddle comme au huddle.
- `situations.py` : situation `two_minute` (Q2/Q4, ≤ 2:00) avec préparation d'équipe (`sit_ready`), maîtrise des joueurs (`sit:two_minute`), focus de la semaine. La 5-minute offense n'est **pas** une situation.
- `ai.Tendencies` : ce que chaque équipe a montré (par bucket `down-distance`, profondeur, côté des courses, couvertures, blitz) ; semé avec l'historique de la saison (`seed`, plafond `cap`, poids = qualité du coordinateur). Aucune ventilation par situation spéciale.
- Apprentissage des jeux : `Players/playbook_mastery.csv` (clé par jeu / motion / `sit:`), `Game/playbook_learning.py` (`week_update`, `_called`, entraînement).

## 2. Le no huddle comme paquet travaillé

**Idée** : un jeu se connaît « au huddle » et se connaît « en no huddle ». En no huddle il n'y a pas de huddle pour expliquer : le jeu passe par un signal (mot, geste). Seuls les jeux **travaillés en no huddle** s'exécutent bien à ce rythme.

- **Clé de maîtrise** `nh:<play_id>` (même fichier, même mécanique que `motion:<id>`) : maîtrise du jeu *en no huddle*, par joueur. Elle plafonne autour de la maîtrise du jeu au huddle et monte avec les snaps joués en no huddle et un créneau d'entraînement « No huddle ».
- **Paquet no huddle** de l'OC : sous-ensemble du playbook (taille limitée : ~6 + 1 par tranche de 15 points de `play_calling` de l'OC, plafond 14 ; la qualité du QB, `awareness`, joue aussi). Par défaut construit par l'IA selon son schéma (Air Raid / West Coast : grand ; Power Run : petit) et ce que les joueurs maîtrisent ; modifiable par le joueur dans l'onglet Playbook (vue « No huddle », comme la vue Motions).
- **Effet au match** (jeu appelé en no huddle) :
  - Cadence : décompte de l'horloge selon `tempo` de l'OC et la maîtrise (déjà le cas pour « hurry » ; un no huddle hors 2 minutes devient possible : l'OC peut l'appeler quand il veut, « tempo » ↑ = plus souvent).
  - Jeu hors du paquet ou mal maîtrisé : probabilité d'erreur (faux départ, mauvais alignement = points en moins pour les joueurs concernés, `exec_points` sur `nh:` au lieu du jeu). Un joueur qui connaît le jeu au huddle mais pas en no huddle joue à une maîtrise réduite (moyenne pondérée 40 % jeu / 60 % `nh:`).
  - **Personnel figé** : l'attaque ne change pas de personnel entre deux jeux (le personnel du snap précédent reste, sauf blessure) ; la défense ne substitue pas non plus (même package). C'est le vrai levier du no huddle (mismatches).
  - **Défense contrainte** : peu de temps pour s'ajuster : pas d'audible défensif (voir `spec` audibles : `DEF_OPPORTUNITY` à 0) et un seul appel simplifié (couverture de base de son package). Un bon DC (`gameplanning`) en garde un peu.
  - **Fatigue** : la rotation (`rotation.py`) compte les snaps consécutifs sans repos : les lignes se fatiguent plus vite (déjà modélisé par snaps, à valider).
- **Quand l'IA le choisit** : 2-minute drill, mené en fin de match, « tempo » élevé en début de match (Air Raid, Option/RPO), et pour imposer un rythme après une grosse série (momentum) ; jamais en 5-minute offense (on use l'horloge).

## 3. Entraînement et apprentissage

- Nouveau créneau d'entraînement (Game/training.py) : « No huddle » (0 / 10 / 20 % du temps, comme `sit_share`). Il fait monter `nh:` pour les jeux du paquet (taux comme `MOTION_WEEK_RATE`) et la préparation `two_minute`.
- Les snaps joués en no huddle comptent pour `nh:` (comme les snaps de motion).
- Oubli partiel à l'intersaison et au changement d'équipe/de coordinateur (même règle que les autres clés).

## 4. Scouting des situations spéciales

**Ce que l'adversaire peut scouter** : les jeux appelés en **2-minute offense** et en **5-minute offense**, par équipe, sur la saison (et le match en cours).

- Deux nouvelles situations de scouting : `two_minute` (déjà classée) et `five_minute` (4e quart, ≤ 5:00, équipe devant ; en « milk »). Hors de ces situations les tendances actuelles restent.
- `Tendencies` garde, par situation spéciale : part passe/course, profondeur, côté des courses, jeux exacts (top 3), personnel, formation, motion. Stockage dans l'historique de la saison (`_history`) pour être resemé au match suivant (`seed`, poids plafonné, qualité du coordinateur adverse = `gameplanning`).
- **Usage par la défense (IA ou DC du joueur)** : en 2-minute / 5-minute, la défense parie sur ce que l'adversaire a montré : couverture/blitz/tags pris sur les jeux fréquents (même mécanique que `detail_shares` + tags, effet plafonné). Un attaquant **prévisible** (peu de variété) est exploité ; un attaquant varié ne l'est pas. Mesure de prévisibilité = entropie normalisée des jeux appelés dans la situation (affichée dans le rapport).
- **Contre-mesure** : l'OC qui sait être scouté varie (plus de jeux du paquet no huddle, moins le même top-3) ; l'IA le fait avec `gameplanning`.
- **Rapport de scouting** : dans la préparation du match (onglet Game plan) : « En 2-minute offense : 71 % de passes, 40 % courtes, jeux les plus appelés : … ; en 5-minute offense : 78 % de courses, inside zone ×6… », pour l'adversaire et pour soi-même (ce que les autres savent de vous).

## 5. Données et fichiers

- Clés de maîtrise : `nh:<play_id>` (aucun nouveau fichier). Paquet no huddle : dans le playbook de l'équipe (même stockage que les motions).
- Nouveau module `FootballEngine/nohuddle.py` (paquet, coût d'exécution, personnel figé, choix IA), `situations.py` (+ `five_minute`), `ai.py` (Tendencies par situation spéciale), `game.py` (mode no huddle dans `_play`, personnel figé, pas d'audible défensif), `Game/playbook_learning.py`, `Game/training.py`, UI Playbook (« No huddle ») et Game plan (rapport de scouting).
- Tests : `Tests/test_no_huddle.py` (paquet, maîtrise `nh:`, personnel figé, pas d'audible défensif, scouting, prévisibilité exploitée, déterminisme).

## 6. Mesures de calibrage (avant de livrer)

- Match IA contre IA avec/sans no huddle : pts/match, jeux/match, yards/jeu, pénalités, fatigue ; NFL : le no huddle gagne ~+6 à 8 jeux/match pour les équipes qui l'utilisent beaucoup, sans gain de yards/jeu évident ; 2-minute drill : ~0,4 pt/drive de plus que la moyenne.
- Scouting : une attaque prévisible (même top-3) perd ~0,3 à 0,5 yard/jeu en 2/5-minute ; une attaque variée : ~0.

## 7. Décisions

1. Paquet limité de jeux no huddle + créneau d'entraînement dédié (`training.nh_share`, 0/10/20 %, `nh_practice` dans la sauvegarde).
2. Scouting symétrique : toute équipe scoute les 2-minute / 5-minute offense de l'adversaire (saison + match en cours) ; le rapport montre aussi ce que les autres savent de vous.
3. **2-minute offense et 5-minute offense sont des appellations, pas l'horloge** : une équipe menée de 10 points active sa 2-minute offense à 5:00 (fenêtre = 2:00 + 18 s par point de retard, plafond 10:00, +-30 % selon l'agressivité du head coach ; `ai.hurry_window`). La 5-minute offense est réservée à l'équipe qui mène (à égalité, on n'essaie pas de faire tourner l'horloge).
