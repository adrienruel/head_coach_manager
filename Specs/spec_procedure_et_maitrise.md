# Spec : un jeu = une procédure + un concept, et la maîtrise qui va avec

Statut : lot 1 (éditeur et terrain) codé le 28/12/2026 ; lots 2 à 4 à faire. Attaque seulement ; la défense suivra le même découpage plus tard.

## 1. Principe

**Procédure** = formation de départ, puis shift (facultatif), puis motion (facultative).
**Concept** = qui fait quoi une fois le ballon snappé.
**Jeu** = une procédure + un concept.

Décidé avec Adrien :
- la formation, le shift et la motion s'apprennent **séparément** : une motion apprise sert dans tous les jeux qui l'utilisent ;
- l'attaque d'abord ;
- l'IA utilise aussi les shifts, à une fréquence qui dépend de sa philosophie.

## 2. Ce qui existe déjà

| | Aujourd'hui | À changer |
|---|---|---|
| Formation | libre (`custom_formation.py`) | rien |
| Shift | un seul, `bunch_shift`, rangé parmi les 11 motions : jamais shift **et** motion | une étape à part, libre |
| Motion | une des 11 toutes faites (`motions.py`) | trajet libre en plus des raccourcis |
| Concept | monté sur l'alignement de **départ** (`custom_play.build`) | monté sur l'alignement **au snap** |
| Carnet de la défense | retient les jeux par formation + motion (`looks.py`) | ajouter le shift |
| Maîtrise | une seule note : 65 à 85 % de technique, le reste pour le jeu (`knowledge.mastery_of`) | trois notes, trois effets (section 5) |

Erreur de règle à corriger au passage : `trade` fait bouger **deux** joueurs en même temps et les laisse partir en mouvement au snap. C'est illégal en NFL. Il devient un shift.

## 3. Création de jeu

L'éditeur suit l'ordre réel, une étape à la fois, avec le terrain toujours visible :

1. **Start** : personnel, snap, alignement. Comme aujourd'hui.
2. **Shift** (facultatif) : on déplace un ou plusieurs joueurs vers un deuxième alignement. Un fantôme montre d'où ils viennent.
   Trois façons de l'appeler, même mécanique :
   - **formation TO formation** (« Doubles TO Trips ») : chaque joueur prend la place la plus proche dans la formation d'arrivée ;
   - **une règle** qui marche depuis n'importe quelle formation et se recalcule si le départ change : Mirror, Trade, Swap, Back over, Empty ;
   - à la main.
3. **Motion** (facultative) : un joueur, un trajet dessiné (3 points au plus) ou un des raccourcis. Il est encore en mouvement au snap, ou il s'arrête avant.
4. **Concept** : posé sur l'alignement au snap. Les numéros #1, #2, #3 affichés sont ceux du snap.
5. **Aperçu et test** : l'action entière se rejoue, shift et motion compris.

### Règles vérifiées (message clair, rien n'est corrigé en silence)

- Départ : l'alignement n'a pas besoin d'être légal si un shift suit ; celui du snap doit l'être.
- Shift : le QB et les receveurs, TE et backs peuvent bouger ; les cinq OL restent en place (première version).
- Après un shift, tout le monde est figé une seconde avant la motion ou le snap.
- Motion : un seul joueur ; il ne va pas vers l'avant au snap ; il ne part pas de la ligne s'il laisse un alignement illégal.
- Durée totale affichée. En no huddle, un shift long est signalé : il mange l'horloge.
- Jamais deux joueurs au même endroit à l'arrivée d'un shift ou d'une motion.

### Bibliothèque

- Une procédure se nomme et se réutilise (« Trips right, Z shift, jet »). 30 au plus.
- Depuis une procédure, « ajouter un concept » crée un jeu de plus sans tout refaire.
- L'écran d'une procédure liste les jeux qui en sortent et ce que la défense peut en deviner : c'est le carnet vu de ton côté.

### Données

`CustomPlay` gagne `shift` (positions d'arrivée des joueurs déplacés) et `motion` accepte un trajet dessiné en plus d'un identifiant. Les jeux déjà enregistrés restent jouables tels quels : sans le nouveau champ `anchor: "snap"`, leur concept reste monté sur le départ. Le modifier dans l'éditeur le passe au nouveau montage, avec un avertissement si les numéros changent.

## 4. Sur le terrain

- **Moteur 2D et 3D** (`presnap2d.py`) : huddle, alignement, shift, une seconde figé, motion, snap. La motion actuelle garde sa mécanique.
- **La défense face à un shift** : elle se réaligne sur la nouvelle formation (côté fort, vis-à-vis en homme). Un shift renseigne peu sur la couverture. Son intérêt : elle a moins de temps pour s'ajuster, d'où un léger retard si elle connaît mal son appel ou si le shift est tardif.
- **Carnet** : la clé devient formation **au snap** + motion, et le shift compte à part. Deux départs différents qui arrivent au même alignement se ressemblent donc pour la défense : c'est l'intérêt du shift.
- **Moteur abstrait** : mêmes gains et mêmes erreurs, sans le mouvement.
- Aucun gain caché : l'effet d'un shift vient du retard d'ajustement, pas d'un bonus fixe.

## 5. Maîtrise

### Trois familles, trois effets

| Famille | Clés | Si c'est mal su | Qui |
|---|---|---|---|
| **Procédure** | `form:<id>`, `shift:<règle>`, `motion:<id>` | mise en place lente, départ en retard, formation ou motion illégale | tous (`form`), ceux qui bougent (`shift`, `motion`) |
| **Concept** | le jeu, comme aujourd'hui | mauvaise route, bloc oublié, mauvais trou, QB qui saute une lecture | les onze, selon le poste |
| **Technique** | `skill:…`, comme aujourd'hui | duel perdu : points d'attributs | les onze |

La technique garde seule les points d'attributs. Elle ne se mélange plus au concept : `WEIGHTS` et le multiplicateur `FAMILIARITY` disparaissent pour l'attaque. C'est ce mélange qui obligeait à forcer le contraste.

### Erreurs de concept

À chaque action, chaque joueur concerné peut se tromper. La chance dépend de sa maîtrise du concept, de son awareness, et de la difficulté de sa tâche (une lecture ou une route à option est plus dure qu'un bloc droit devant).

| Poste | Erreur | Conséquence |
|---|---|---|
| WR, TE | court une autre route, ou s'arrête trop tôt | la lecture est fausse, risque d'interception si le QB lance quand même |
| OL, TE au bloc | prend le mauvais homme | un défenseur arrive libre |
| RB, FB | mauvais trou, protection oubliée | course bouchée, ou blitzeur libre |
| QB | saute une lecture, ou lance trop tard | moins bon choix |

L'erreur est **racontée** : le commentaire et le film du match la nomment (« Moore ran the wrong route »). On sait donc quoi travailler.

### Niveaux de départ et transfert

- Un concept jamais vu ne part plus de 0 : il démarre à une part de ce que le joueur connaît du concept le plus proche (même schéma de bloc, ou routes en commun).
- Une formation courante du livre est à moitié connue d'un vétéran ; une formation créée par le joueur part bas, mais s'apprend en quelques semaines.
- Une formation du livre légèrement déplacée (moins d'un yard par joueur) compte comme la même.
- `learning` joue sur la procédure et le concept ; l'expérience, surtout sur la technique et les formations du livre.
- Un nouveau coordinateur change les concepts et les procédures. Les techniques restent.

- Un shift « A TO B » n'a pas de clé à lui : il demande de connaître les deux formations, plus une technique commune (se replacer vite). Une règle a sa clé, apprise une fois pour toutes les formations.

### Entraînement

Le temps de la semaine se partage entre les trois. Travailler un jeu fait progresser son concept, et un peu la procédure qui le porte. D'où le vrai choix : peu de procédures et beaucoup de concepts, ou l'inverse.

### Affichage

Trois barres par jeu (Procedure, Concept, Technique) et le nom du joueur le plus faible sur chacune. Fini la note unique.

## 6. L'IA et les shifts

Part des actions, au milieu de la fourchette ; le tempo et le goût du risque du coordinateur la déplacent, comme aujourd'hui pour la motion.

| Philosophie | Shift | Motion (actuelle) | Vocabulaire dominant |
|---|---|---|---|
| Erhardt-Perkins | **35 %** | 35 % (35) | changer d'alignement avec les mêmes concepts |
| Wide Zone (Shanahan) | 10 % | **60 %** (55) | orbit, jet, across |
| West Coast | 20 % | 40 % (40) | motions courtes, back qui sort |
| Air Coryell | 15 % | 30 % (30) | fly, jet |
| Power Run | 15 % | 20 % (20) | TE qui change de côté |
| Option / RPO | 5 % | 45 % (50) | jet, orbit |
| Air Raid / Spread | **5 %** | **20 %** (40) | rapide et statique |

Les trois lignes en gras suivent les indications d'Adrien ; le reste est un point de départ à ajuster, pas une mesure. En no huddle, les shifts sont divisés par trois. Une équipe évite un shift ou une motion que ses joueurs connaissent mal.

## 7. Cibles de réglage

- Titulaires sur leur base : environ **1 erreur visible par match et par équipe**.
- Effectif remanié ou rookies sur des jeux neufs : 3 à 5.
- Pénalités d'avant-snap de la ligue : inchangées en moyenne.
- Points et yards moyens de la ligue : inchangés à 2 % près.
- Écart entre une attaque qui connaît tout et une qui ne connaît rien : à peu près celui voulu par le commit du 28/12, mais expliqué par des actions qu'on voit.
- Les deux moteurs d'accord : `test_engine_agreement`, et `test_show_blitz` qui doit repasser au vert.

## 8. Ordre des travaux

1. **Éditeur et terrain** : shift, motion libre, concept monté au snap, bibliothèque de procédures, animation 2D et 3D, carnet. Jouable tout de suite, sans toucher à la maîtrise.
2. **Maîtrise en trois familles** : clés, erreurs, transfert, entraînement, barres, réglage par simulation, conversion des parties en cours (le niveau actuel d'un jeu devient celui de son concept).
3. **Shifts de l'IA** : le tableau de la section 6.
4. Plus tard : la défense (front, couverture, blitz ; ajustement au shift).

## 9. Où on en est (28/12/2026)

- **Fait** : lot 1. Code : `FootballEngine/shifts.py` (shifts nommés), `motions.py` (motions dessinées), `presnap2d.py` (`shift`), `custom_play.py` (`shift`, `shift_call`, `anchor`), `Game/play_designer.py`, `Game/ui/js/designer.js`. Tests : `Tests/test_procedure.py`.
- **Prochain** : lot 2, la maîtrise en trois familles. Il remplace `WEIGHTS` et `FAMILIARITY` en attaque.
- **Flip, Bounce et Scatter** (playbook d'Adrien, faits) : « Bounce to Trips » nomme le **départ**, la formation appelée est l'arrivée. Bounce : Y et H partent en tight ends du côté opposé. Scatter : Y, Z et H partent en bunch à droite. `shifts.STARTS`, préfixe `from:`.
- **Import** : `shift` sur un jeu (« bounce », « flip », « scatter », ou la formation de départ) ; `formation` est celle d'arrivée. 60 jeux au plus.
- **Noms** (décidé par Adrien) : « Twins to Trips » de formation à formation, « Bounce to Trips » pour un shift à règle (`shifts.full_name`).
- **Flip** (décidé par Adrien, comme dans son playbook) : « Flip to Trips », Y part à l'autre bout de la ligne et H en miroir de sa place, puis ils rejoignent la formation appelée. L'ancienne règle, qui retourne toute la formation, s'appelle « Mirror » (identifiant `rule:flip` inchangé).
- **Côté fort** : un jeu dessiné est retourné en entier (places, shift, motion, tracés, sens de la course) quand le staff choisit l'autre côté (`custom_play.oriented`), jamais au hasard de la position du ballon.
- **Motions du playbook** (faites) : hip, zip, hop, harry, hotel, house, haze.
- **Pas fait** : l'horloge du match ne décompte pas la durée du shift et de la motion.
- **Tests en échec, sans lien avec le lot 1** (à revoir au lot 2) : `test_show_blitz` (équilibre), `test_fouls_and_lineup` (faute de 10 yards), `test_review_fixes` (3es tentatives : 33,5 %, minimum 35). `test_punt_calls` (retours) et `test_scenes_2d` (field goal) échouent dans la suite complète et passent seuls.
