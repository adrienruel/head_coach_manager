# Commandes utiles (branche `develop`)

Toutes les commandes se lancent depuis le dossier du jeu, dans PowerShell.

## Installation (une seule fois)

Il faut Python 3.9 ou plus : https://www.python.org/downloads/ (cocher « Add python.exe to PATH »).

```powershell
python -m pip install -r requirements.txt
```

## Lancer le jeu

Le plus simple : double-cliquer sur `Draft GM.exe`. Fermer la fenêtre arrête le jeu.

Sur un PC sans Python : `Draft GM standalone.exe` (construit avec `build_standalone.bat`), à laisser dans le dossier du jeu. Il accepte `--resume`.

**Attention :** un double-clic démarre une **nouvelle partie** (l'ancienne va dans la sauvegarde `autosave`). Pour reprendre, utiliser une des commandes avec `--resume`.

| Commande | Effet |
|---|---|
| `python -m Game.server --resume` | **Reprend la partie en cours** |
| `python -m Game.server` | **Nouvelle partie** : les données sont remises à zéro (l'ancienne partie va dans la sauvegarde `autosave`) |
| `python -m Game.server --resume --port 8800` | Utilise un autre port |
| `& ".\Draft GM.exe" --resume` | Reprend la partie avec le lanceur |

Arrêter le serveur : `Ctrl+C`.

## Touches pendant un match

| Touche | Action |
|---|---|
| `Espace` | Passer l'animation ou lancer l'action |
| `1` à `9` | Choisir un jeu proposé |
| `R` | Revoir l'action |
| `T` | Temps mort |
| `C` | Changer de caméra (match 3D) |
| `L` | Composition |
| `S` | Menu « Skip to » (avancer dans le match) |
| `P` ou `Échap` | Pause |

## Mettre à jour le code

```powershell
git switch develop      # la branche la plus à jour
git pull                # récupérer les nouveautés
git status              # voir les fichiers modifiés
```

Jouer modifie des fichiers de données suivis par Git : `git pull` ou `git switch` peut alors refuser de continuer.

## Simulation et sauvegardes

| Commande | Effet |
|---|---|
| `python -m Game.make_save 3 Colts` | Crée une sauvegarde jouable après la semaine 3 |
| `python -m Game.headless 3` | Simule 3 saisons sans joueur (modifie les données de la ligue) |
| `python main.py` | Recrée une ligue (draft initiale) puis simule 4 saisons (**écrase les données**) |
| `python -m Game.presets compact` | Compresse les sauvegardes |

## Essayer le moteur de match

| Commande | Effet |
|---|---|
| `python -m FootballEngine.play Patriots Chiefs --user Patriots` | Jouer un match en mode texte dans la console |
| `python -m FootballEngine.render_text Patriots Chiefs` | Récit écrit d'un match simulé |
| `python -m FootballEngine.view2d Patriots Chiefs` | Crée une page HTML qui rejoue un match en 2D |
| `python -m FootballEngine.balance 300 7` | Statistiques d'équilibrage sur 300 matchs (graine 7) |

## Outils de développement

| Commande | Effet |
|---|---|
| `python -m Game.league_health 12 --from-preset --report-dir=essai` | Bilan de santé de la ligue sur 12 saisons |
| `python -m Game.league_health 25 --cycle` | Draft initiale + 25 saisons, puis remplace le preset de base (très long, remet le Hall of Fame à zéro) |
| `python -m Game.make_base --start-year=2026` | Reconstruit le preset de base |
| `python -m Tests.season_robot --mode gm` | Un robot joue une saison dans le navigateur (demande `pip install playwright`) |
| `python -m unittest Tests.test_stats` | Lance un fichier de tests |
| `.\build_launcher.bat` | Reconstruit `Draft GM.exe` (demande `pip install pyinstaller`) |
| `.\build_standalone.bat` | Construit `Draft GM standalone.exe` (demande `pip install pyinstaller -r requirements.txt`) |

Lancer les tests dans une **copie** du projet : certains écrivent dans les fichiers du jeu.
