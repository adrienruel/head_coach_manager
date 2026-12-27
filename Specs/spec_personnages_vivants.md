# Spec : personnages vivants (souvenirs, prospects emblématiques, presse)

Statut : lots 1 (souvenirs), 2 (prospects emblématiques), 3 (réputations et surnoms), 4 (compétences spéciales et scènes) et présentation du match en 3D codés le 23/12/2026, lots 5 (presse, prime time, retraites et Hall of Fame) et 6 (coachs emblématiques, rivalités, conférences de presse, rituels) le 24/12/2026, lot 7 (Weekly Report) et lot 8 (Record Watch) le 24/12/2026. **Chantier fermé le 24/12/2026 : les huit lots sont codés.** Laissés de côté : la reformulation par le LLM des répliques de presse (section 13) et des textes du Weekly Report (section 18). À mesurer au prochain Health check long : stabilité des gems et des busts, Hall of Famers par tour de draft, records par saison. Base lue au départ : branche `develop`, commit `fa9fc477`.

## 1. Objectif

Donner au jeu un univers dont on se souvient : des personnages reconnaissables, une histoire commune et des moments rares. La direction artistique est hors périmètre.

## 2. Règles communes

1. **Rare avant tout.** Un souvenir est exceptionnel. Si tout est marquant, rien ne l'est.
2. **Le code calcule les faits.** Le LLM ne fait que les raconter, et un gabarit prend le relais.
3. **Les traits cachés se devinent** par les comportements, jamais par une jauge.
4. **Chaque nouveauté se désactive**, pour comparer les simulations avec et sans.
5. **Les parties en cours reçoivent les nouveautés**, avec une mémoire qui démarre vide.
6. **Tout est jouable sans LLM** (section 15).
7. **Un choix est un arbitrage.** Aucune réponse n'est la bonne à tous les coups : ce qu'elle gagne d'un côté, elle le coûte de l'autre, et on le voit avant de choisir.

## 3. Découpage en lots

| Lot | Contenu | Sections |
| --- | --- | --- |
| 1 | Journal des souvenirs, affiché sur la fiche du joueur. Rien d'autre | 4 |
| 2 | Vivier emblématique | 5 |
| 3 | Tags, surnoms, rachat et rechute | 6, 7 |
| 4 | Compétences spéciales et scènes avec les joueurs | 8 |
| 5 | Presse, prime time, Hall of Fame | 9, 10, 11 |
| 6 | Coachs emblématiques, rivalités, conférences de presse, figures et rituels | 5.6, 12, 13, 14 |
| 7 | Weekly Report : l'émission du mardi | 18 |
| 8 | Record Watch : paliers de carrière et records en vue, pendant la saison et pendant le match en 3D | 19 |
| 3D | Présentation pendant le match en 3D : indépendant des autres lots, enrichi par chacun | 17 |

Après le lot 1, jouer une saison entière avant de poursuivre : c'est le test de l'immersion.

## 4. Souvenirs

La mémoire couvre les joueurs, le head coach, le GM et la franchise.

| Événement | Seuil pour être retenu | Ressort plus tard |
| --- | --- | --- |
| Victoire ou défaite de justesse en playoffs | Écart d'un score ou moins, action décisive en fin de match | Retrouvailles, héros ou fautif |
| Trick play sur 4e tentative | Match clé (playoffs, rival, course à la qualification), issue du match en jeu | Audace du coach, réussie ou ratée |
| Soirée magistrale au Monday Night Football | Performance parmi les meilleures de la saison à ce poste | Réputation nationale |
| Blockbuster trade | Star ou 1er tour échangé | Bilan à 1 et 3 ans |
| Gros contrat qui tourne mal | Contrat du haut du marché, longue blessure ou net échec | Masse salariale, critiques du propriétaire |
| Gros contrat réussi | Contrat du haut du marché et saison All-Pro ou titre | Crédit du GM |
| Steal ou flop de draft | Écart extrême avec l'attendu | Réputation de drafteur |
| Exploit ou record | Record de la franchise ou de la ligue | Articles anniversaires |

Budget de rareté (valeurs de départ, à calibrer) :

- Chaque souvenir a une date, des participants et une intensité calculée par le code. Sous le seuil, il n'est pas enregistré.
- Un joueur garde ses 5 souvenirs les plus forts. La plupart des joueurs n'en ont aucun ou un seul.
- La franchise garde toute sa chronique.
- 2 à 3 événements au plus sont mis en avant par semaine.

Choix faits au lot 1 (`Game/memories.py`) :

- **Match clé** : playoffs, match de division, ou semaine 13 et plus entre deux équipes encore en vie. Les rivaux s'ajouteront avec le lot 6.
- **Monday Night** : ajouté au lot 5. À partir de la semaine 4, performance parmi les 3 meilleures de la saison à son poste.
- **Échange géant** : une star change d'équipe, ou plusieurs 1ers tours contre un titulaire. Un simple échange de picks ne compte pas.
- **Gros contrat** : les 2 plus gros salaires du poste (4 pour les QB), jugés pendant 3 saisons. Au premier passage, les contrats déjà signés sont seulement notés.
- **Steal** : All-Pro ou Pro Bowler choisi au 4e tour ou après, dans ses 4 premières saisons. **Flop** : top 10 qui n'est toujours pas titulaire après 3 saisons.
- **Record** : seulement après 5 saisons d'histoire. Un record de franchise doit aussi entrer dans le top 3 de la ligue.
- **Exploit d'un match** : seuils très hauts, et meilleur total de la saison à ce moment-là.
- Textes en anglais, comme l'interface. Réglage : Season > Settings > Memories (`MEMORIES=off` pour une simulation sans).

Mesuré sur 6 saisons sans équipe humaine : 10 à 19 souvenirs par saison dans toute la ligue, soit environ un pour deux équipes. En 6 ans, 67 joueurs ont un souvenir, 17 en ont deux, un seul en a trois.

## 5. Prospects emblématiques

### 5.1 Vivier

305 fiches (300, puis 5 fullbacks quand le poste a été créé) générées une seule fois, relues, puis figées dans `Draft/legends.csv`. Elles restent modifiables à la main.

| Champ | Contenu |
| --- | --- |
| `legend_id` | Identifiant stable, distinct du `player_id` |
| Identité | Nom, surnom facultatif, poste, âge, université |
| Attributs de départ | À l'échelle rookie, avant les boosts de classe |
| Potentiel plancher | 90 à 97 |
| Qualité signature | Un attribut ou trait nettement au-dessus |
| Faille | Fragilité, drive irrégulier, caractère ou lacune technique |
| Traits cachés | Fourchettes : drive, régularité, sang-froid, loyauté, caractère |
| Lien | Rival, frère ou coéquipier de fac (facultatif) |
| Accroche | Une phrase, faite de faits publics |
| Histoire (section 20) | `arc`, `story`, `thread`, `witness` |

- Postes répartis en proportion de la taille des positions dans une classe.
- Noms : mélange d'origines issues de `utils/name_pools.py`, associations sonores composées à la main et réservées.
- Aucun vétéran emblématique dans la ligue initiale.
- Un emblématique retiré peut devenir coach.

Exemples de ton :

| Nom | Poste | Signature | Faille |
| --- | --- | --- | --- |
| Dario « Canon » Vance | QB | Bras hors norme | Lit mal les couvertures |
| Tre Holloway | WR | Vitesse pure | Fragile |
| Gus Brannigan | OL | Mur en protection | Lent au bloc de course |
| Malik Sorrel | DL | Pass rush explosif | Caractère difficile |
| Eli Navarro | LB | Capitaine né | Athlète moyen en couverture |
| Jonah Kitt | CB | Couverture homme | Trop sûr de lui, régularité faible |

### 5.2 Arrivée dans les drafts

- 2 à 5 par draft, 3 en moyenne. Une seule apparition par carrière.
- Chacun remplace un des meilleurs prospects générés au même poste : la classe garde sa taille et à peu près sa force.
- Deux personnages liés arrivent souvent dans la même draft.
- La presse les met en avant, mais potentiel réel et traits cachés restent secrets.

### 5.3 Bust et gems : mécanique inchangée

L'écart de potentiel caché (écart-type 6,5), le drive, le coaching, la chance et le retrait du niveau à l'arrivée s'appliquent comme aux autres. Seul ajout : un potentiel plancher propre, appliqué après `lift_potentials` et **avant** l'écart caché. Un emblématique peut donc échouer.

### 5.4 Branchement

1. `Draft/generate_all_prospects.ratings_df` : insérer les emblématiques avant l'attribution des `player_id`, en gardant `legend_id`.
2. `Draft/generate_prospects_potential.main` : appliquer le potentiel plancher.
3. Traits cachés : ils dérivent du `player_id`. Écrire les valeurs tirées dans les fourchettes, comme surcharges.
4. `Draft/legends_seen.csv` : apparitions, incluses dans les sauvegardes et presets.

### 5.5 Choix faits au lot 2 (`Draft/legends.py`)

- **Fiches** : `Draft/legends.csv` se modifie à la main ; `python -m Draft.legends` contrôle le résultat (doublons, université, lien réciproque, fourchettes). Un preset ne l'enregistre pas et ne l'écrase pas.
- **`legend_id`** : gardé dans `legends_seen.csv` avec le `player_id`, pas dans les fichiers de joueurs. Un identifiant de prospect jamais signé peut resservir : ses vieilles traces sont alors effacées.
- **Remplacement** : parmi les 5 meilleurs du poste (3 pour K et P), celui dont la note est la plus proche.
- **Traits cachés** : `Players/hidden_traits.csv` (régularité, sang-froid, loyauté, leadership, caractère), lu par `FootballEngine/knowledge.fixed_trait`. Le drive reste une colonne du joueur.
- **Potentiel plancher** : 92 en moyenne, 96 pour 8 fiches seulement.
- **Ce que tout le monde voit** : surnom, accroche et lien, sur la page des prospects, le tableau de draft, la mock draft, la fiche du joueur, le big board et le commentaire du pick. La qualité signature et la faille ne sont jamais affichées.
- **Réglage** : Season > Settings > Star prospects, ou `LEGENDS=off`. `Game/league_health.py` les coupe par défaut, car l'état qu'il exporte peut devenir la ligue de départ (`LEGENDS=on` pour les mesurer).
- **Mesures** : sur 12 classes avec et 12 sans, note moyenne 67,4 contre 67,3 et top 32 à 75,3 dans les deux cas. Sur 148 personnages suivis quatre fois pendant cinq ans (progression seule, coachs et temps de jeu inégaux), 51 % atteignent 85, 33 % restent sous 83 et 16 % sous 80 ; le même personnage varie de 6 points en moyenne d'une carrière à l'autre.

### 5.6 Coachs emblématiques

Dix fiches de coachs, sur le même principe que les prospects : écrites une fois, relues, puis figées dans `Coaches/coach_legends.csv`.

| Champ | Contenu |
| --- | --- |
| Identité | Nom, surnom facultatif, âge d'arrivée, poste d'origine, ancien joueur ou non |
| Jeu | Schéma, philosophie, une qualité signature, une faille |
| Tempérament | De placide à explosif : règle la vitesse à laquelle il se fait des rivaux |
| Compétence | Une compétence spéciale (section 8) |
| Lien | Rival ou ancien mentor, facultatif et réciproque |
| Accroche | Une phrase, faite de faits publics |

- Aucun dans la ligue de départ. Ils arrivent un par un sur le marché des coachs, un tous les deux ans environ, une seule fois par carrière.
- Chacun prend la place d'un coach généré : la classe garde sa taille.
- N'importe quelle équipe peut le recruter, la vôtre aussi. Il peut échouer et être renvoyé comme un autre.
- On voit son histoire et son surnom. Sa faille se découvre à l'usage.
- Code : `Coaches/coach_legends.py`. 45 % de chances d'une arrivée par an, et une arrivée sûre après trois ans d'attente. `python -m Coaches.coach_legends` contrôle les fiches après une modification. Même réglage que les prospects emblématiques.

## 6. Tags, rachat et rechute

### 6.1 Archétypes

Un tag résume ce qu'on a **observé**. Il n'apparaît qu'une fois les preuves réunies.

| Tag | Source cachée ou historique | Se révèle quand |
| --- | --- | --- |
| Patron du vestiaire | Leadership ≥ 70 | Capitaine, ou une saison dans l'équipe |
| Sang-froid | Clutch ≥ 70 | Plusieurs fins de match serrées réussies |
| Se cache | Clutch ≤ 30 | Plusieurs fins de match serrées ratées |
| Métronome | Régularité ≥ 85 | Une saison pleine |
| Intermittent | Régularité ≤ 50 | Une saison pleine |
| Bourreau de travail | Drive ≥ 80 | Progression et échos du staff |
| Dilettante | Drive ≤ 40 | Stagnation et échos du staff |
| Fidèle | Loyauté ≥ 75 | Une prolongation négociée |
| Mercenaire | Loyauté ≤ 25 | Une négociation ou un départ |
| À fleur de peau | Sensibilité ≥ 75 | Variations de moral répétées |
| Homme de verre | Blessures répétées | 3 blessures en 3 saisons |
| Revenant | Longue blessure puis retour au niveau | Saison du retour |
| Sulfureux | Niveau de conduite 2 ou 3 | Suspension ou alerte connue |
| Repenti | Ancien incident | Article sur son changement |

- Seuils à calibrer pour qu'un tag reste rare. 2 tags affichés au plus.
- Le scouting avancé d'un prospect peut donner un indice, parfois faux.
- Les tags choisissent le ton des scènes et des articles, sans bonus.

### 6.2 Rachat et rechute

| État | On y entre quand | Risque d'incident | Ce qu'on lit |
| --- | --- | --- | --- |
| Sulfureux | Suspension ou alerte connue | Celui de son niveau | L'article sur l'incident |
| Repenti | Au moins une saison sans incident, puis un tirage favorisé par l'âge, les capitaines et le head coach | Réduit de moitié | Un portrait |
| Rechute | Nouvel incident d'un Repenti | Plus élevé qu'avant, avec un plafond | Un article qui rappelle ses promesses |
| Rangé | 3 saisons de suite en Repenti | Très faible | Un article de fond, rare |

- La sincérité d'un Repenti est cachée et pèse sur le risque de rechute.
- Après une rechute, un second rachat est possible, mais plus difficile.
- Chaque changement d'état arrive en notification et sur la fiche, même actualités désactivées.

## 7. Surnoms

| Type | Quand | Exemple |
| --- | --- | --- |
| D'arrivée | Environ 1 prospect sur 10 | « Le Tracteur » |
| Trick play décisif | Souvenir enregistré | « Le Magicien » |
| Soirée du lundi | Souvenir enregistré | « Monsieur Lundi Soir » |
| Action gagnante en playoffs | Souvenir enregistré | « Janvier » |
| Retour après une longue blessure | Tag Revenant | « Lazare » |

- Un surnom gagné vient d'un fait réel et remplace celui d'arrivée. Il reste rare : quelques-uns par saison dans toute la ligue.
- Unique parmi les joueurs actifs, un seul par personne. Les head coachs peuvent en gagner.
- Choisi dans des listes par poste et déclencheur ; le LLM peut en proposer, après validation.
- Vous pouvez renommer un joueur de votre équipe.

### 7.1 Choix faits au lot 3 (`Game/personas.py`, `Game/nicknames.py`)

- Un tag demande un trait marqué et des preuves accumulées ; deux tags affichés au plus. Seul le rachat a un effet, sur le risque d'incident.
- **Mesuré** sur cinq saisons simulées : 305 joueurs sous contrat sur 2163 ont une réputation, soit environ 9 par équipe ; 21 surnoms gagnés en tout ; entre 5 et 15 souvenirs par saison.
- **Réglage** : Season > Settings > Reputations, ou `PERSONAS=off`.

## 8. Compétences spéciales du head coach et du GM

| Compétence | Rôle | Effet | Limite ou risque |
| --- | --- | --- | --- |
| Grand frère | HC | Inciter un Sulfureux à se ranger | Il peut se braquer |
| Meneur d'hommes | HC | Relancer un vestiaire au plus bas | Une fois par saison |
| Pédagogue | HC | Accélérer l'apprentissage du playbook d'un rookie | Prend une séance |
| Main de fer | HC | Moins d'incidents dans l'effectif | Les sensibles perdent du moral |
| Beau parleur | GM | Convaincre un Mercenaire à offre égale | Une promesse à tenir |
| Enquêteur | GM | Sonder la sincérité ou le caractère | Réponse parfois fausse, usage limité |
| Requin | GM | De meilleurs termes en échange | Les autres GM se méfient |

**Grand frère** : on choisit une approche (écouter, recadrer, responsabiliser). La réussite **augmente les chances du tirage de rachat** ; elle ne rend pas Repenti sur-le-champ, et la saison sans incident reste exigée. Un échec coûte du moral et peut fuiter dans la presse. Une tentative par joueur et par saison. Le jeu affiche une estimation (faible, incertaine, bonne).

Acquisition : une compétence à la création (`Game/profile.py`), d'autres par la carrière, 3 au plus. Les HC et GM de l'IA en ont aussi. Un ancien Repenti devenu coach a de bonnes chances d'être Grand frère.

### 8.1 Choix faits au lot 4 (`Game/special_skills.py`)

- **Noms en jeu** : Big Brother, Leader of Men, Teacher, Iron Fist (coach) ; Closer (appelé Smooth Talker jusqu'au 24/12/2026), Investigator, Shark (GM) ; Smooth Talker est depuis l'arbre de la parole, ouvert aux deux rôles.
- **Arbres** (`Game/skill_tree.py`, 24/12/2026) : chaque compétence est la racine d'un arbre de quatre cases, achetées avec les points de progression (salaire et objectifs). Deux cases de natures différentes, puis une dernière qui demande aussi un exploit. La première racine d'un rôle est offerte, les suivantes coûtent 6, 9, 12 points ; une case 8, la dernière 14. L'expérience n'ouvre plus de compétence : ce qui restait à choisir dans une ancienne partie est rendu en points.
- **Acquisition** : une par rôle à la création, la 2e après 3 saisons, la 3e après 7 ; un titre compte pour deux saisons de plus. Une partie en cours choisit sa première compétence sur la page Staff.
- **IA** : tirées de l'identifiant et des attributs du coach ou du GM, deux au plus, rien à stocker. Leurs effets sont automatiques. Un ancien Repenti devenu coach est Big Brother 8 fois sur 10 environ. L'Investigator de l'IA n'a pas encore d'effet.
- **Big Brother** : écouter porte sur les sensibles, recadrer sur les autres, responsabiliser sur ceux qui ont l'étoffe d'un cadre ; aucune approche ne domine (48 % de réussite chacune en moyenne, 60 % en choisissant la bonne). Réussi : 20 points de plus au tirage de rachat. Raté : moral en baisse, fuite dans la presse une fois sur trois (article). L'estimation affichée a une marge d'erreur.
- **Leader of Men** : possible sous 50 de moral moyen des titulaires, trois tons, 5 à 12 points gagnés selon le groupe.
- **Teacher** : une séance fait gagner environ 10 % du chemin restant sur les jeux de la feuille d'appels ; l'équipe perd sa séance de jeux suivante. Une fois par semaine.
- **Iron Fist** : 30 % d'incidents en moins, les plus sensibles perdent un peu de moral chaque semaine.
- **Closer** : 3 fois par saison, prix 10 % plus bas et préférence à offre égale, avec une promesse (être titulaire, ou 10 victoires) jugée en fin de saison. Une promesse rompue coûte 20 points de moral et rend les suivantes moins crédibles.
- **Investigator** : 3 enquêtes par saison (caractère, sincérité d'un Repenti), justes 4 fois sur 5.
- **Shark** : 12 points d'échange en plus, 4 de moins à chaque échange conclu, jusqu'à la saison suivante.
- **Scènes** : boutons sur la fiche du joueur, répliques écrites dans le code. [ ] Les faire formuler par le LLM reste à faire.
- **Réglage** : Season > Settings > Special skills, ou `SKILLS=off`.

## 9. Presse : les meilleurs prospects

Environ 8 prospects par draft, emblématiques ou générés, choisis sur le public (consensus, production, mesures).

| Rubrique | Moment |
| --- | --- |
| La cuvée | Début de saison |
| Le phénomène (portrait) | Toutes les 4 semaines |
| Le duel | Deux rivaux ou même poste |
| Combine et Pro Days | Pré-draft |
| La nuit de la draft | Au pick |
| Verdict | Après la 1re puis la 3e saison |

La hype peut se tromper, et la presse s'en souvient. Elle pèse un peu sur les attentes du propriétaire et la popularité. Nouvelles séries dans `Game/news_series.py`.

## 10. Matchs en prime time

La date de la semaine 1 est déjà calée (`Game/season_calendar.py`). Il reste à donner un jour et un créneau à chaque match.

| Créneau | Heure (ET) | Déplacement d'affiche (flex) |
| --- | --- | --- |
| Thursday Night | 20 h 00 | 2 fois au plus, semaines 13 à 17 |
| Sunday Night | 20 h 20 | 2 fois au plus en semaines 5 à 10, libre de 11 à 17 |
| Monday Night | 20 h 15 | Semaines 12 à 17 |

- Thursday Night dès l'ouverture, trois matchs à Thanksgiving, des matchs le samedi en fin de saison, ni jeudi ni lundi en semaine 18.
- Prime time pour les grosses affiches : rivalités, champion en titre, stars.
- Semaine courte après le lundi et avant le jeudi : effet sur la forme, les blessures et le programme d'entraînement.
- Règles de flex : [NFL.com, procédures 2026](https://www.nfl.com/legal/flexible-scheduling-procedures).

## 11. Retraites et Hall of Fame

### 11.1 Écran de départ à la retraite

Aujourd'hui les retraites sont traitées en début d'intersaison (`Game/lifecycle.py`) sans écran dédié. On en ajoute un, après ce traitement.

| Qui part | Traitement |
| --- | --- |
| Légende de votre franchise, ou star de la ligue | Plein écran : carrière, surnom, plus forts souvenirs, mot d'adieu |
| Joueur marquant de votre équipe | Carte d'adieu dans la liste |
| Les autres | Simple liste |

- Le plein écran reste rare : 0 à 3 par intersaison.
- Il annonce ce qui suit : éligibilité au Hall of Fame dans 5 saisons, ou reconversion comme coach.
- Si le joueur devient coach, vous pouvez lui proposer un poste depuis cet écran.
- Les coachs marquants, et les rivaux, ont aussi droit à leur départ.

### 11.2 Cérémonie du Hall of Fame

L'élection et un article existent (`Game/hall_of_fame.py`, `Game/news_events.py`). On ajoute un écran par intronisé (carrière, surnom, souvenirs) et un discours qui cite les coachs et coéquipiers marquants.

### 11.3 Hall of Fame de la franchise

Chaque franchise a son propre panthéon, à côté du Hall of Fame de la ligue. **Un seul intronisé par an**, choisi par le vote des fans et le vôtre.

- **Éligibles** : anciens joueurs et coachs retirés qui ont marqué la franchise (longévité, titres, souvenirs).
- **Scrutin** : 3 ou 4 finalistes. Les fans votent selon la popularité, les statistiques et les souvenirs ; vous choisissez votre préféré.
- **Résultat** (proposition) : les fans et vous comptez à parts égales ; en cas d'égalité, vous tranchez.
- **Effets** : suivre les fans soigne la popularité. Honorer un mal-aimé peut faire réagir la presse.
- **Cérémonie** : à la mi-temps d'un match à domicile, nom affiché au stade.
- Pas de candidat à la hauteur : pas d'intronisation cette année-là.
- Les équipes de l'IA tiennent aussi le leur.

### 11.4 Choix faits au lot 5

- **Presse** (`Game/hype.py`, `Game/news_prospects.py`) : huit prospects suivis, dont quatre emblématiques au plus. La hype part du rang au consensus, avec une part de hasard : la presse se trompe parfois et l'écrit au verdict. Portraits aux semaines 2, 6, 10 et 14, duel à la semaine 12.
- **Effets de la hype** : 2 points de popularité au plus à la draft, 0,35 victoire attendue en plus au maximum, 1 point de popularité au verdict. Votre équipe seulement. Rien si les actualités sont coupées.
- **Prime time** (`Game/prime_time.py`) : 5 soirées par équipe au départ, 7 avec les déplacements, 2 jeudis au plus. Une affiche n'est déplacée que si l'autre match est nettement meilleur. Avant un match du jeudi, on perd un ou deux entraînements.
- **Départs** (`Game/farewell.py`) : trois pleins écrans au plus. Les saisons d'avant la partie sont comptées, pas leurs statistiques. Un poste promis devient une offre au tour du marché qui concerne ce poste.
- **Vote de la franchise** (`Game/franchise_hof.py`) : les fans donnent 3, 2, 1 et 0 points, vous en donnez 3 à votre préféré. À égalité, vous tranchez. Un favori qui dépasse la moitié des voix gagne un point de plus : votre choix perd s'il était leur dernier. Éligible deux saisons après le dernier match, avec trois saisons dans l'équipe (quatre pour un head coach).
- **Cérémonie de la franchise** : premier match à domicile à partir de la semaine 4.
- **Réglages** : Season > Settings, « Prime time » et « Farewells and honors ». La presse suit le réglage des actualités.
- [x] Les rivalités entre coachs comptent dans le choix des affiches (lot 6).

## 12. Rivalité entre coachs

Une rivalité naît de faits, reste rare et dure plusieurs saisons.

| Origine | Exemple |
| --- | --- |
| Ancien adjoint | Votre coordinateur parti diriger une autre équipe |
| Playoffs | Élimination de justesse, ou deux éliminations par le même coach |
| Division | Série de matchs serrés pour le titre |
| Contentieux | Joueur ou assistant débauché, pique en conférence de presse |

- Trois niveaux : tension, rivalité, ennemi juré. Sans nouvel épisode, elle retombe.
- Effets : affiche candidate au prime time, pression du propriétaire, questions de la presse, moral plus sensible au résultat. Aucun bonus direct sur le terrain.
- Un head coach en a rarement plus d'une ou deux. Les coachs de l'IA ont aussi les leurs.
- Fiche de rivalité : bilan des confrontations et souvenirs communs.

### 12.1 Choix faits au lot 6 (`Game/rivalries.py`)

- La rivalité suit les hommes, pas les équipes. La vôtre vous suit dans un autre club, et s'arrête si l'un des deux prend sa retraite.
- Le tempérament des deux coachs règle la vitesse. Par coach : un ennemi juré, deux rivalités et trois tensions au plus.
- Sur huit saisons rejouées avec trois tirages différents : une à cinq vraies rivalités dans la ligue à un moment donné, environ une tension par coach.
- Effets : prime time, moral (jusqu'à 45 % plus sensible au résultat), patience du propriétaire (5 points au plus par saison), questions de la presse, affiche d'avant-match en 3D.
- Un coach de l'IA au sang chaud lâche parfois une phrase avant le match ; on vous demande d'y répondre le samedi.
- Écrans : carte « Rivals » de la page Staff, rappel dans la semaine de match.

## 13. Conférences de presse

`Game/saturday.py` propose déjà la conférence d'avant-match : trois questions tirées du contexte, un ton par réponse, des effets sur le moral et la popularité, des promesses jugées le dimanche. On l'enrichit.

| Moment | Questions sur |
| --- | --- |
| Avant le match (existant) | Adversaire, rival, joueur en difficulté, souvenir commun |
| Après un match marquant (nouveau) | Le trick play, la défaite de justesse, la soirée d'un joueur |
| Événement (nouveau) | Blockbuster trade, incident d'un joueur, draft, limogeage |

- Des journalistes récurrents, avec chacun un style et une mémoire : ils rappellent vos promesses et vos anciennes réponses.
- Une pique contre un rival fait monter la rivalité ; un hommage l'apaise.
- Défendre ou recadrer un joueur pèse sur son moral et reste dans sa mémoire.
- Une conférence d'après-match ou d'événement reste exceptionnelle. On peut la déléguer à un adjoint.
- Questions et réponses sont écrites par gabarits ; le LLM ne fait que varier la formulation.

### 13.1 Arbitrage (`Game/tradeoffs.py`)

Chaque réponse déplace plusieurs axes : vestiaire, fans, propriétaire, adversaire du dimanche, un joueur précis, rivalité, confiance de la presse.

| Ton | Ce qu'il gagne | Ce qu'il coûte |
| --- | --- | --- |
| Confiant | Vestiaire et fans | Réveille l'adversaire, promesse à tenir |
| Il prend sur lui | Vestiaire et presse | Le propriétaire en prend note |
| Il accuse | Fans et propriétaire | Le vestiaire |
| Mesuré | Propriétaire, calme l'adversaire | Ni les fans ni les joueurs ne vibrent |
| Il esquive | Protège le vestiaire | La confiance de la presse, qui pèse sur la suite |

- Trois règles, vérifiées par `Tests/test_tradeoffs.py` pour toutes les questions : toute réponse coûte quelque chose, aucune n'en bat une autre partout, et leurs valeurs totales restent proches.
- Le même ton répété rapporte de moins en moins ; son coût reste entier.
- **Discours du samedi** : même règle, avec l'apprentissage du playbook comme troisième axe. Une séance vidéo apprend beaucoup et pèse sur le moral, un jour de repos fait l'inverse. Le résultat du dernier match change la donne, et le même discours deux semaines de suite vaut moitié moins.
- Les gains et les coûts sont affichés sous chaque réponse.
- **Une réponse neutre** ferme chaque liste : aucun effet, ni gain ni coût, et pas d'article. Elle existe aussi pour les discours (« Keep it short »), les rituels et les demandes de temps de jeu (« I will think about it », le joueur revient deux semaines plus tard). En moyenne, les autres réponses rapportent un peu plus : la neutre est le choix sûr, pas le meilleur.

### 13.2 Choix faits au lot 6 (`Game/pressroom.py`)

- **Quatre journalistes** : Nora Quist (vos promesses), Eddie Barlow (les histoires), Priya Raman (les chiffres), Gus Hartigan (les questions qui fâchent). Leur humeur amplifie ou étouffe l'écho de vos réponses.
- **Après un match** : quatre conférences au plus par saison, deux semaines d'écart au moins, deux questions au plus.
- **Événements** : gros échange, titulaire suspendu au moins deux matchs, premier tour de draft, limogeage d'un head coach ou d'un coordinateur.
- **Mémoire** : une promesse revient une fois, tenue ou non. Un joueur défendu demande 3 % de moins en négociation pendant deux ans, un joueur accablé 5 % de plus. Un coach humilié à son départ garde le journal.
- **Adjoint** : il répond de façon mesurée, avec 40 % des effets ; la presse note votre absence. Sans réponse avant le match suivant, l'occasion est passée.
- [ ] Le LLM ne reformule pas encore ces répliques.

## 14. Autres figures et rituels

- **Propriétaire** : une lubie (stars, jeunes, économies, spectacle) qui colore ses attentes.
- **Scènes avec les joueurs** : les demandes existantes (`Game/chemistry.py`) deviennent des dialogues selon le caractère.
- **Rituels** : arrivée des rookies, vote des capitaines, adieux d'un vétéran (voir 11.1).

### 14.1 Choix faits au lot 6

- **Propriétaire** (`Game/owner.py`) : une lubie par équipe, différente d'une partie à l'autre. Il compare votre équipe aux 31 autres ; jusqu'à 3 points de patience en plus ou en moins en fin de saison. En mode Coach, jamais sur la masse salariale ni les stars.
- **Demandes de temps de jeu** (`Game/player_scenes.py`) : chacun parle selon sa réputation publique. Une troisième réponse, « gagne ta place », plaît aux travailleurs et blesse les écorchés vifs.
- **Rituels** (`Game/rituals.py`) : un choix par rituel, avec son prix. Le dernier tour de piste ne concerne qu'un vétéran de 33 ans ou plus (37 pour un QB), avec trois saisons dans l'équipe, et une seule fois dans sa carrière.
- **File des moments** (`Game/moments.py`) : conférences et rituels s'ouvrent une fois tout seuls, puis attendent sur la page Saison.
- **Réglages** : Season > Settings, « Press room », « Team rituals », « The owner's obsession » et « Coach rivalries ».

## 15. Avec ou sans LLM local

Le LLM change le style des textes, jamais les règles, les choix ni les informations.

| Élément | Avec LLM | Sans LLM |
| --- | --- | --- |
| Articles et discours | Rédigés par le modèle | Gabarits à plusieurs variantes |
| Scènes avec un joueur | Répliques formulées | Répliques écrites par archétype et situation |
| Surnoms | Propositions en plus | Listes |
| Fiches emblématiques | Aucun besoin en jeu | Livrées avec le jeu |

On reprend les modes de `Game/news.py` (IA, gabarit, désactivé) avec repli si Ollama ne répond pas. Les choix sont des boutons, jamais du texte libre. Chaque lot est testé sans LLM d'abord.

## 16. Tests

- [x] Aucun `legend_id` ne sort deux fois dans une carrière.
- [x] La taille de chaque classe est inchangée.
- [x] Sur de nombreuses carrières, un même personnage réussit parfois et échoue parfois.
- [ ] Les taux de gems et de busts restent stables (`python -m Game.league_health`).
- [x] Le nombre de souvenirs et de surnoms par saison reste dans le budget de rareté.
- [x] Une sauvegarde existante se charge avec une mémoire vide.
- [x] La mock draft ESPN et la fiche de scouting affichent les emblématiques.
- [x] Hall of Famers par tour de draft : la mesure et ses alertes font partie du Health check (`python -m Game.league_health`, 25 saisons par défaut). Elle se lit donc à chaque passage, sans test à part.

`Game/league_health.py` ventile les membres par tour (`hof_r1`, `hof_r1_3`, `hof_late`) et donne la part des emblématiques (`hof_legends`). Les fourchettes sont des propositions, à caler sur les chiffres NFL.

| Tranche | Part visée |
| --- | --- |
| 1er tour | 35 à 60 % |
| Tours 1 à 3 | Au moins 65 % |
| Tours 4 à 7 et non draftés | 8 à 30 % |

Seuls les joueurs draftés en cours de partie comptent. Il faut au moins 40 membres, quitte à cumuler plusieurs ligues. Suivre à part emblématiques et joueurs générés.

## 17. Présentation pendant le match en 3D

Le match doit ressembler à une retransmission. Rien ne touche au moteur de match, et rien n'annonce une action pas encore montrée. Tout se coupe dans Pause > Controls.

| Moment | À l'écran | État |
| --- | --- | --- |
| Avant le match | Survol du stade et affiche : bilans, classement, série en cours, enjeu, dernier match ou souvenir commun | Fait |
| Avant le match | Les deux coachs sur leur ligne de touche, avec leur souvenir le plus fort | Fait |
| Avant le match | 4 joueurs à suivre : visage, statistiques, honneur | Fait |
| Après une action forte | Bandeau du joueur : chiffres du jour, de la saison, souvenir (une fois par match) | Fait |
| Temps morts | Longue série, 100 yards, QB en fin de match serrée, kicker avant une botte qui compte | Fait |
| Fin des 1er et 3e quarts | Survol et chiffres des deux équipes | Fait |
| Fin du match | Joueur du match | Fait |
| Dans le stade | Deux écrans géants : score, situation, annonces, visage du joueur mis en avant | Fait |
| Entrée des joueurs | Sortie du tunnel, présentation des titulaires | À faire |
| Autres matchs | Scores du jour en bas de l'écran | À faire |
| Prime time | Plan d'ouverture à part, date et heure, stade de nuit (jour, crépuscule ou nuit selon l'horaire) | Fait |
| Mi-temps | Cérémonie du Hall of Fame de la franchise ; les noms des derniers intronisés restent au bord du terrain | Fait |
| Rivalités | Un plan à part avant le match : les deux coachs, leur bilan, la dernière étincelle | Fait |
| Surnoms | Affichés dans les bandeaux et l'affiche | Fait |
| Super Bowl | Confettis, remise du trophée | À faire |

Rareté : 40 secondes au moins entre deux bandeaux, sauf touchdown et perte de balle. Faits : `Game/show.py`. Affichage : `Game/ui/js/broadcast.js`.

## 18. Weekly Report

Une émission disponible chaque mardi de la saison, présentée par une personne. Elle raconte la semaine de toute la ligue ; votre équipe y passe quand elle le mérite, comme les autres.

| Ordre | Séquence | Contenu | Source |
| --- | --- | --- | --- |
| 1 | Résultats | Tous les scores de la semaine, surprises en avant | `season_results.csv` |
| 2 | Game of the week | Résumé du meilleur match, avec ses temps forts | Journal du match, replay 3D |
| 3 | Players of the week | Un joueur offensif et un joueur défensif, avec leurs actions | Statistiques de la semaine |
| 4 | Play of the week | La plus belle action de la ligue | Journaux des matchs |
| 5 | Injury report | Blessés importants et durée d'absence | Blessures de la semaine |
| 6 | Course aux playoffs (dès la semaine 10) | Têtes de série du moment, équipes en chasse, chances de chacun | Classement, calendrier |
| 7 | Course aux trophées (dès la semaine 10) | MVP, OPOY, DPOY, COTY, OROY et DROY : trois candidats chacun | Statistiques, bilans |
| 8 | À venir | Les matchs de la semaine suivante et leurs enjeux | Calendrier, classement |

- **Présentation** : un ou une journaliste fixe, en figurine, avec sa façon de parler. La même personne toute la carrière.
- **Lecture** : on passe d'une séquence à l'autre, ou on ferme l'émission à tout moment. Rien n'est obligatoire.
- **Choix du meilleur match et de la plus belle action** : calculés par le code (écart, retournements, enjeu, fin de match ; distance, difficulté, moment). Le LLM ne fait que les raconter.
- **Point technique** : seuls les matchs joués en 2D ou en 3D ont une trace. Pour montrer l'action d'un match simulé, on rejoue cette action dans le moteur 2D jusqu'à retrouver le même résultat, comme pour les conversions à deux points.
- **Lien avec les souvenirs** : l'émission puise dans le journal (section 4) sans créer de souvenir elle-même.
- **Semaine de playoffs** : même émission, centrée sur la ronde jouée. Après le Super Bowl, une édition spéciale.

### 18.1 Choix faits au lot 7 (`Game/weekly_report.py`, `Game/ui/js/report.js`)

- **June Calloway** présente toute la carrière. Ancienne kickeuse universitaire, phrases courtes, humour sec, et un faible pour les kickers.
- **Rien ne ralentit la simulation** : l'émission est préparée quand on l'ouvre (une à deux secondes), depuis les fichiers des matchs. Une partie en cours l'a donc tout de suite.
- **Accès** : une carte sur la page Saison, dès la fin des matchs de la semaine, pour ne pas la perdre quand on simule semaine par semaine. Elle ne s'ouvre jamais seule.
- **Surprise** : le vainqueur avait un bilan plus faible d'au moins 30 points de pourcentage, après quatre matchs joués.
- **Match de la semaine** : écart final, action décisive à la fin, prolongation, changements de leader, remontée, points, bilans des deux équipes. L'écran montre la courbe du score et cinq moments.
- **Joueurs de la semaine** : comparés aux autres matchs de la saison à leur poste, pour qu'un QB ne gagne pas à chaque fois.
- **Action de la semaine** : distance, difficulté (couverture serrée, pression, plaquage cassé, trick play, 4e tentative), moment. Un exploit dans un match déjà joué compte moins.
- **Blessés** : titulaires absents trois semaines ou plus, six au maximum. En playoffs, seulement les équipes encore en course.
- **Course aux playoffs** (`Game/races.py`) : même ordre que les vraies têtes de série. Les chances viennent de 3 000 fins de saison tirées au sort d'après les bilans. « Clinched » et « Out » ne s'affichent que si c'est mathématiquement joué. Votre équipe est toujours sur le tableau. Après la dernière semaine : le tableau final.
- **Course aux trophées** : les mêmes calculs que les trophées remis en fin de saison, avec le mouvement depuis la semaine passée.
- **Trophées de fin de saison revus**, pour que la course ait une arrivée :
  - coach de l'année : ses victoires contre ce qu'on attendait de son effectif et contre la saison passée ; il peut être vous ;
  - deux rookies de l'année, un par côté du ballon, au lieu d'un seul ;
  - attaquant de l'année jugé contre les meilleurs de son poste, sinon un QB gagnait les deux trophées chaque saison ;
  - défenseur de l'année : les sacks, interceptions et fumbles provoqués comptent enfin, plus seulement les plaquages.
- **Édition spéciale** : le Super Bowl, ses joueurs, son action, les trophées, et cinq souvenirs de la saison.
- **Revoir une action** (`FootballEngine/rerun.py`) : un match joué en 2D ou en 3D montre sa vraie trace. Sinon, l'action est rejouée dans le moteur 2D avec les mêmes joueurs et les mêmes appels jusqu'à retrouver le même résultat (au plus trois yards d'écart, jamais sur un touchdown). Les touchdowns sortent en moins d'une seconde. Une action très rare peut rester introuvable : le texte reste seul.
- **Réglage** : Season > Settings, « The Weekly Report ».
- [ ] Les textes viennent de gabarits ; le LLM ne les raconte pas encore.

## 19. Record Watch

Suivre un joueur qui approche d'un palier ou d'un record, jusqu'au moment où il y arrive ou le manque. Le code calcule tout ; le LLM ne fait que raconter.

### 19.1 Ce qu'on suit

| Type | Exemples |
| --- | --- |
| Palier de carrière | 10 000 yards à la passe, 5 000 à la course, 100 touchdowns, 100 sacks, 300e victoire d'un head coach |
| Palier de saison | 4 000 yards à la passe, 1 000 à la course ou à la réception, 10 sacks |
| Record de saison | De la franchise, puis de la ligue |
| Record de carrière | De la franchise, puis de la ligue |
| Record sur un match | Yards, touchdowns, sacks, interceptions |
| Série en cours | Victoires de suite, matchs de suite avec un touchdown, field goals de suite |

- Sources : `Game/records.py`, `Game/career_stats.py` et `Coaches/hc_history.csv`.
- Un record de la ligue n'est suivi qu'après cinq saisons d'histoire, comme pour les souvenirs.
- Les vétérans ont joué avant le début de la partie, sans statistiques. Pour eux, pas de palier de carrière : seulement les records de saison et de match.

### 19.2 Pendant la saison

- **Carte « Record Watch »** sur la page Saison : cinq lignes au plus, avec le total, ce qui manque et le rythme (« 1 412 yards, 213 de moins que le record, en avance de 40 »). Vos joueurs d'abord, puis le reste de la ligue.
- **Entrée dans la liste** : à partir de la semaine 6, si la projection sur la saison atteint 95 % du record ; un palier, s'il est à portée dans les trois prochains matchs. Un joueur qui décroche quitte la liste.
- **Avant le match** : l'affiche dit ce qui peut tomber dimanche.
- **Presse** : un article quand un record de ligue devient crédible, un autre quand il tombe ou échappe de peu au dernier match. Deux articles au plus par joueur et par saison.
- **Suites** : un record battu devient un souvenir (section 4), et ceux qui le détenaient sont cités.
- **Un choix** : dernier match sans enjeu, un joueur à quelques yards d'un record. Le faire jouer malgré le risque de blessure, ou le ménager. Il s'en souviendra.

### 19.3 Pendant un match en 3D

| Moment | À l'écran |
| --- | --- |
| Avant le match | Dans les joueurs à suivre : « 38 yards du record de la franchise » |
| À portée d'une action | Compteur discret dans un coin, mis à jour après chaque jeu |
| Record ou palier atteint | Bandeau doré, nom sur les écrans géants, clameur du public, coéquipiers autour de lui |
| Fin de match | Rappel dans le résumé : atteint, ou combien il manque |

- Le compteur n'apparaît que si le total peut tomber dans la série en cours. Un seul à la fois, le plus important d'abord.
- Rien ne s'affiche avant la fin de l'action montrée, comme pour le reste de l'habillage (section 20).
- Aucun effet sur le résultat des actions.
- À l'extérieur, un record adverse est accueilli froidement par le public.

### 19.4 Rareté et tests

- Un record de ligue par saison en moyenne, trois au plus, après dix saisons. À mesurer dans le Health check, avec le nombre de paliers.
- Un record annoncé comme atteint l'est vraiment dans les statistiques de fin de match, en 2D, en 3D et en simulation.
- Se désactive dans Season > Settings et, pour le match, dans Pause > Controls.

### 19.5 Choix faits au lot 8 (`Game/record_watch.py`, `Game/record_live.py`)

- **Histoire nécessaire** : cinq saisons pour un record de saison de la ligue, trois pour celui d'une franchise ou d'un match, dix pour un record de carrière.
- **Carrières** : un record de carrière n'est suivi que si celui qui le détient est parti. Entre deux joueurs actifs, il changerait de main chaque semaine. Un joueur arrivé avant la première saison connue n'a pas de palier de carrière.
- **Records sur un match** : gardés dans `Players/game_records.csv`, car les statistiques match par match ne sont conservées que deux saisons.
- **Playoffs** : ils ne comptent ni dans la saison ni dans la carrière, comme en NFL.
- **Vos joueurs et la ligue** : tous les paliers pour les vôtres ; pour les autres, seulement ceux dont toute la ligue parle (5 000 yards à la passe, 2 000 à la course, 100 sacks en carrière...).
- **Séries** : sept victoires, sept matchs de suite avec un touchdown, vingt field goals sans échec. Elles s'affichent sur la carte, sans record à battre.
- **Mesure** sur six saisons rejouées d'une ligue simulée : 0, 2, 1, 10, 2 et 1 records de ligue. Les dix tombent l'année où les records de saison s'ouvrent. Le Health check suit la moyenne à partir de la onzième saison (0,3 à 3 par an).
- **Aussi dans** : la fiche du joueur, et une séquence du Weekly Report quand il y a quelque chose à dire.
- **Dernier match** : la question ne vient que si votre saison est jouée (éliminé, ou première place assurée). Trois réponses, dont une neutre. Un joueur ménagé ne joue vraiment pas.
- **Pendant le match en 3D** : le compteur et le bandeau suivent les mêmes comptes que le moteur (vérifié joueur par joueur dans `Tests/test_record_watch.py`). Un total en yards peut redescendre sur une action perdante après le bandeau.
- **Après un saut dans le match** : le bandeau du dernier record tombé s'affiche au retour.

## 20. Histoires en chapitres

Une carrière se lit comme une histoire : une question au départ, des chapitres quand il arrive quelque chose, une fin.

### Qui en a une

- **Les 300 prospects emblématiques.** Quatre colonnes de plus dans `Draft/legends.csv` : `arc` (le fil), `story` (son passé, deux ou trois phrases), `thread` (un objet qui le suit), `witness` (une personne qui compte).
- **Trois joueurs ordinaires par an au plus** : un choix de fin de draft devenu star, un retour de longue blessure, le successeur d'une star retraitée, un vétéran titré après quatre équipes.

### Les 15 fils (16 avec celui du successeur)

Chacun pose une question et a ses propres phrases aux tournants : haut ou bas de draft, révélation, panne, titre, trois fins.

| Fil | Question |
| --- | --- |
| `doubted` | Combien de temps joue-t-on contre des gens qui ne regardent plus ? |
| `prodigy` | Deviendra-t-il ce que tout le monde avait décidé ? |
| `family`, `home`, `bond` | Pour qui joue-t-il, qui laisse-t-il, que reste-t-il d'une paire séparée ? |
| `duel` | Lequel des deux nommera-t-on en premier ? |
| `show`, `quiet`, `fire` | Qu'y a-t-il sous le bruit, le silence, la colère ? |
| `mind`, `late`, `grind`, `gift`, `glass`, `captain` | Jusqu'où vont l'intelligence, le départ tardif, le travail, le don, un corps fragile, un meneur ? |

### Les chapitres

Un chapitre = un **fait calculé** (jamais inventé) + une phrase écrite. Draft, première saison, révélation, panne, blessure de 6 semaines ou plus, retour, changement d'équipe, premier face à face avec le personnage lié (puis en playoffs seulement), équipe commune, grande soirée ou soirée ratée (journal des souvenirs), titre, trophée, déclin, fin, Hall of Fame. Deux au plus par joueur en fin de saison.

La fin dépend de la carrière : `great`, `good` ou `short`.

### Ses visites

Un joueur de votre équipe vient vous parler, une fois toutes les 3 semaines au plus : une scène propre à son fil, et une aux tournants (blessure, panne, révélation, arrivée). Mêmes règles que la presse : chaque réponse a un prix, la dernière est sans effet. Il garde vos réponses en mémoire : confiance de -3 à +3, moral au début de la saison suivante, et rappel à la dernière page. Rien ne touche aux notes.

### Où ça se voit

Écran **Stories** (menu League), fiche du joueur, séquence « The story of the week » du Weekly Report, portrait dans News aux grands tournants, avis de saison pour les vôtres.

- Code : `Game/stories.py` (règles), `Game/story_texts.py` (textes), `Players/stories.csv` (état, dans les sauvegardes). Réglage : My Profile > Game version > Stories.
- Partie commencée avant : chaque emblématique déjà arrivé reçoit un premier chapitre « The story so far ».
- Contrôle : `python -m Draft.legends`, `python -m unittest Tests.test_stories`.
