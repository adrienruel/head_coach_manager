# Spec : calendrier daté, semaine au training camp et en pré-saison, fraîcheur toute la saison

Statut : décisions prises (§7). Phase A (calendrier daté et usure de l'intersaison) codée dans la copie de travail ; phases B à D à faire.

## 1. Ce qui existe

- `Game/preseason.py` : 4 étapes (`camp`, `g1`, `g2`, `g3`) puis la coupe à 53. Pas de réunion des coachs, de focus, ni d'apprentissage hebdomadaire sur ces étapes (seuls les snaps de match comptent).
- La semaine de saison régulière a le cycle complet (réunion du lundi, focus, parts d'entraînement, feuille d'appels).
- **L'usure existe déjà** (`Game/player_status.py`, colonne `wear`) : la charge de jeu s'accumule semaine après semaine (`WEAR_LOAD` par poste, âge, remplaçants moins), fond pendant la semaine de repos ou une blessure (`WEAR_BYE_RECOVERY`), est freinée par le staff médical (`recovery`), retire jusqu'à 2,5 points d'attributs à l'entrée en match (`knowledge.wear_penalty`) et augmente les blessures d'usure. À l'intersaison il en reste 15 % (`WEAR_OFFSEASON_KEEP`). **La fraîcheur d'un joueur = 100 − usure** : pas de nouvelle valeur à stocker.
- Il n'existe **aucune date** : ni calendrier daté, ni jour de match (jeudi / dimanche / lundi), ni jours de repos entre deux matchs.

## 2. Calendrier NFL de référence (sources : NFL.com, SI, NBC, saison 2025)

Les offsets sont pris par rapport au coup d'envoi de la semaine 1 (jeudi après Labor Day : 4 septembre 2025).

| Événement | 2025 | Offset / semaine 1 |
|---|---|---|
| Arrivée des rookies | 12–20 juillet (selon l'équipe) | −52 à −46 j |
| Arrivée des vétérans (tout l'effectif) | au plus tard 22 juillet | −44 j |
| Hall of Fame Game | 31 juillet | −35 j (deux équipes seulement) |
| Pré-saison 1 / 2 / 3 | 7–10, 14–17, 21–23 août | −28, −21, −14 j |
| Coupe à 53 | 26 août | −9 j |
| Semaine 1 | 4 septembre | 0 |

Fin du camp : le camp ouvre à date fixe (22 juillet) ; **la date de la semaine 1 est le paramètre**. Une semaine 1 plus tôt (par exemple le 28 août au lieu du 4 septembre) raccourcit le camp d'une semaine ; une semaine 1 plus tard l'allonge d'une semaine. Camp = semaines entières entre l'arrivée des vétérans et la première semaine de pré-saison : 2 semaines en 2025.

Le repos entre deux matchs : un jeudi après un dimanche = 4 jours ; la recherche ne montre pas d'augmentation claire des blessures par match sur semaine courte (risque relatif 0,97 sur 2012–2017, étude AJSM 2020 : pas de hausse significative ; seul le quarterback pourrait être plus touché, non significatif). On modèle donc la semaine courte par une **récupération partielle de l'usure** (et un effet modeste), pas par une explosion des blessures.

## 3. Ce qu'on construit

**A. Calendrier daté (fait dans la copie).** `Game/season_calendar.py` : date de la semaine 1 (par défaut le jeudi après Labor Day de l'année de la sauvegarde ; réglage `season_start` : décalage en semaines ou date), semaines de camp / de pré-saison avec dates, jours de repos. Usure de l'intersaison : la part conservée dépend du nombre de jours entre la fin de la saison précédente et le camp (`0,15` pour la référence NFL) ; une saison qui démarre plus tôt laisse moins de temps de récupération donc des joueurs moins frais.

**B. Une vraie semaine au camp et en pré-saison.** Chaque semaine de camp et de pré-saison reprend le cycle d'une semaine de saison : réunion des coachs, focus de la semaine (même choix qu'en saison), parts d'entraînement (équipes spéciales, situation, no huddle, drills), apprentissage hebdomadaire (`playbook_learning.week_update`), plan de match pour les 3 matchs de pré-saison. Le camp (semaines avant la première semaine de pré-saison) a un focus d'apprentissage plutôt qu'un adversaire.

**C. Usure / fraîcheur toute la saison.** Charge d'entraînement du camp (par poste, plus forte à 20 % d'entraînement), snaps de pré-saison (titulaires ménagés), jours de repos entre matchs (jeudi), semaine de bye. L'usure recule à raison de `WEAR_RECOVERY ** (jours/7)`. Affichage : barre « Fraîcheur » dans l'effectif et la réunion des coachs.

**D. Début de saison anticipé.** Réglage du jour de la semaine 1 : la saison peut commencer plus tôt ou plus tard d'un nombre de semaines entières. Conséquences : camp plus court (moins d'apprentissage et de scouting des rookies), intersaison plus courte (moins de récupération donc plus d'usure au match 1).

## 4. Fichiers

`Game/season_calendar.py` (nouveau), `Game/player_status.py` (usure d'intersaison selon les jours, charge de camp / pré-saison, récupération selon les jours de repos), `Game/preseason.py` (étapes datées, semaines de camp), `Game/gameweek.py` (réunion des coachs pour une semaine de camp), `Game/playbook_learning.py` (`week_update` par semaine de camp), UI : écran Pré-saison, réglage du début de saison. Tests : `Tests/test_season_calendar.py`.

## 5. Mesures de calibrage

- Usure moyenne des titulaires au match 1 : pré-saison complète vs saison démarrée une semaine plus tôt (cible : +2 à +4 points d'usure, soit environ −0,1 point d'attributs).
- Apprentissage au camp : une semaine de camp ≈ une semaine de saison à entraînement égal.
- Jeudi : usure de départ plus haute que le dimanche (environ +4 points), blessures par match inchangées dans le bruit.

## 6. Questions tranchées

1. « Commencer le 15 au lieu du 22 » : on fait varier la **date de début de saison** (semaine 1) ; l'ouverture du camp reste à date fixe.
2. La fraîcheur s'applique **toute la saison** (bye, jeudi, enchaînement de matchs) : elle s'appuie sur l'usure existante.
3. Le calendrier **calque la NFL** : camp ouvert le 22 juillet, 3 matchs de pré-saison, coupe, semaine 1 le jeudi après Labor Day.

## 7. Phases

A calendrier daté + usure d'intersaison selon les jours ; B semaine complète au camp et en pré-saison ; C jours de repos, jeudi, bye et charge de camp dans l'usure ; D réglage du début de saison dans l'interface.
