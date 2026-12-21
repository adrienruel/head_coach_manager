# Création de formations et personnalisation des concepts

## Principe
Le joueur dessine, il ne fixe jamais de chiffres. L'équilibrage (fit, défenses battues, calibrage) reste porté par les concepts, écrits par nous.
Le joueur crée ses formations et personnalise les joueurs hors noyau. Créer ses propres concepts : hors périmètre pour l'instant.

## Étape 1 : formation (fait, sans interface : FootballEngine/custom_formation.py)
- 5 OL et QB fixes (snap au choix), 5 joueurs à placer selon le personnel.
- Sur la ligne ou en retrait, pas d'entre-deux ; 7 sur la ligne ; extrémités éligibles ; ni hors-jeu, ni hors terrain, ni superposés.
- Un joueur sur la ligne qui n'est pas à l'extrémité est « couvert » : légal, mais ne peut pas recevoir.
- Numérotation #1, #2, #3 depuis la touche, de chaque côté ; les backs à part.

## Étape 2 : concepts éligibles (passes et courses faites : FootballEngine/concept_eligibility.py ; écrans, play action, rollout, trick à faire)
- Noyau décrit par position réelle (côté, numéro, back), pas par étiquette (X, Z, SL) comme geometry.CONCEPT_ROUTES.
- Exemples : mesh = deux drags venant de côtés opposés ; smash = #1 hitch + #2 corner d'un même côté ; verticals = quatre routes profondes ;
  power = guard qui tire et assez de bloqueurs au point d'attaque.
- Retour : éligible ou non, de quel côté, et la raison du refus.

## Étape 3 : joueurs hors noyau (à faire)
- Route choisie dans le catalogue, sans amener de défenseur dans la zone du noyau ; protection minimale ; noyau dans les deux premières lectures.

## À trancher
- Les routes modifiées changent-elles le résultat ? Proposition : bonus / malus faible, plafonné, avec contrepartie.
- Formations existantes avec un tight end couvert (ex. trey en 11, ace en 12) : le moteur peut-il lui envoyer le ballon ? À vérifier.
