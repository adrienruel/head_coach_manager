# Spec — Déroulé jour par jour (onglet Calendrier)

Statut : brouillon à valider. Remplace le pas « semaine » du training camp et de la préseason (voir `spec_semaine_camp_presaison.md`, phases B–D).

## Principe
- Un onglet **Calendrier** : chaque jour est découpé en **matin** et **après-midi**. Le joueur choisit l'activité de chaque demi-journée.
- Bouton **Next** : passe au jour suivant (applique les deux demi-journées du jour courant, puis avance la date).
- Bouton **Skip to…** : saute jusqu'à une date ou un événement (prochain match, fin du camp, cutdown, semaine 1). Les jours sautés utilisent le **plan par défaut** (celui du staff, ou le dernier plan enregistré).
- Les jours de match, de repos obligatoire et de cutdown sont fixés par le calendrier NFL (`season_calendar.py`) ; seuls les créneaux libres se choisissent.

## Trois créneaux par jour (décision du 21/12)
- **Matin et après-midi** : le terrain (repos, situation, package de jeux, 1 à 5 jeux). No huddle et équipes spéciales sont des situations.
- **Soir** : analyse vidéo (adversaire ou situation), fitness (salle de sport, entraînement personnel) ou repos. Le fitness et la vidéo ne se font que le soir.
- Veille de match : pas de fitness. Les parts de temps ST, no huddle et situation viennent du nombre de séances (une séance par semaine type = 10 %, plafond 20 %).

## Choix d'une demi-journée
| Choix | Effet principal | Usure |
|---|---|---|
| Workout | condition physique (athlétisme, endurance), léger gain de forme | élevée |
| Rest | récupération de l'usure, aucun apprentissage | négative (récupère) |
| Situation football | travail d'une situation (red zone, 3e down, 2 minutes, no huddle, fin de match…) : maîtrise `sit:*` | moyenne |
| Package de jeux | une famille (inside runs, outside runs, quick pass, deep pass, play-action, screens…) : maîtrise des jeux de la famille | moyenne |
| N jeux au choix | le joueur sélectionne n jeux précis (n limité par le budget de la demi-journée) | moyenne |

Les créneaux existants (focus de la semaine, entraînement no huddle, motions, situations) deviennent des choix de demi-journée : plus de pourcentages hebdomadaires, la répartition vient du nombre de demi-journées consacrées à chaque chose.

## Règles
- Apprentissage : chaque demi-journée travaille à la même cadence que l'actuel `week_update` ÷ (nombre de demi-journées d'une semaine type). La somme sur une semaine type doit rester égale au gain hebdomadaire actuel (non-régression de l'équilibre).
- Usure (`wear`) : appliquée par demi-journée ; `PS.camp_week` / `week_update` découpés en pas demi-journée. Un jour de repos entier récupère davantage qu'une répartition rest/workout.
- Veille de match : workout interdit ; l'après-midi est au maximum léger.
- Mode GM : le coach IA remplit le calendrier ; le joueur peut ne rien faire et utiliser Skip.
- IA des autres équipes : un plan par défaut par phase (camp, préseason, saison), pas de simulation jour par jour détaillée.
- La date de semaine 1 (−2 à +2 semaines) reste réglable avant le premier jour de camp et fixe le nombre de jours de camp.

## Étapes proposées
1. Modèle de données : `save["calendar_day"]`, plan par jour (`matin`, `apres_midi`), plan par défaut, journal des jours joués.
2. Moteur : `Game/day_plan.py` (activités, coûts, gains par demi-journée) branché sur `playbook_learning`, `training`, `player_status`.
3. API : `/api/calendar` (vue), `/api/calendar/plan`, `/api/calendar/next`, `/api/calendar/skip_to`.
4. UI : onglet Calendrier (grille jours × 2 créneaux), Next, Skip to, aperçu de l'usure et de la maîtrise attendues.
5. Camp et préseason d'abord, puis la saison régulière (jours entre deux matchs).
6. Tests : équivalence de gain avec la semaine actuelle, usure, skip = plan par défaut, jours de match.

## Décisions (validées)
- **Jour de match** : les demi-journées restent libres avant le match (analyse vidéo + choix d'un focus). Le match lui-même occupe la demi-journée concernée.
- **Toute l'année** : le déroulé jour par jour couvre toute la saison, du training camp au Super Bowl, (l'intersaison reste telle quelle pour l'instant) : une seule grille, pas de grille réduite entre deux matchs. Le camp n'est que la première phase.
- **Jeux au choix** : de 1 à 5 jeux par demi-journée. Moins on en choisit, plus chacun progresse vite (gain total de la demi-journée réparti entre les jeux, avec un plafond par jeu). Un seul jeu choisi = progression la plus rapide pour ce jeu.
- **Skip to** : applique la **recommandation du staff** pour chaque jour sauté (plus de « dernier plan utilisé »). Le staff tient compte de la date (veille de match, usure, situations à travailler, adversaire).
- **Recommandation du staff par défaut** : tout jour non rempli par le joueur est rempli par le staff ; le joueur peut modifier un jour avant de cliquer Next.

## Conséquences pour le développement
- Le rythme de simulation passe de la semaine au jour : `season.py` (usure, blessures, développement, entraînements) doit pouvoir avancer jour par jour tout en gardant le résultat d'une semaine équivalent à l'actuel.
- L'intersaison n'est pas concernée par ce chantier.
- Analyse vidéo : nouvelle activité (focus sur l'adversaire du prochain match ou sur une situation) qui alimente le rapport de scouting et la maîtrise `sit:*`.
- Le « focus » de la semaine existant devient le choix de la demi-journée d'analyse vidéo.

- **Jours imposés par la NFL** (repos obligatoire, jours de match, cutdown) : fixes, non modifiables.
- **Intersaison** (draft, free agency) : inchangée pour le moment, elle garde son déroulé actuel. Le jour par jour couvre du training camp au Super Bowl.

## Questions ouvertes
Aucune pour l'instant.
