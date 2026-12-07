import pandas as pd
import numpy as np
import os

from Players.development import (development_scores, coach_quality_by_player, ensure_hidden_columns,
                                 align_potentials, growth_multiplier, shift_potentials)

GRADE_TARGETS_PATH = "Players/grade_targets.csv"
ARCHIVE_PATH = "Players/archived_players.csv"
YEARS_UNSIGNED_LIMIT = 3      # saisons sans contrat avant archivage
MAX_NORMALIZATION_SHIFT = 2   # décalage max (en points) appliqué par an et par poste
NORMALIZE_GRADES = True       # False : plus de recalage annuel de la moyenne des notes de chaque poste sur Players/grade_targets.csv (test : league_health --no-normalize)


def _stochastic_round(x):
    base = np.floor(x)
    return int(base + (np.random.rand() < x - base))


GROWTH_UNTIL = {"physical": 26, "technical": 28, "mental": 34}      # âge avant lequel le joueur progresse encore
DECLINE_START = {"physical": 27, "technical": 29, "mental": 34}     # âge du premier déclin mesurable (avant : plateau)
DECLINE_SCALE = {"physical": 1.0, "technical": 0.9, "mental": 0.4}
FOCUS_GAIN, FOCUS_OTHERS, FOCUS_DECLINE = 1.5, 0.75, 0.6
AUTO_GAIN, AUTO_OTHERS, AUTO_DECLINE = 1.25, 0.9, 0.8             # focus « auto » : même logique, effet modeste
BALANCED_GAIN, BALANCED_DECLINE = 1.1, 0.9               # focus d'intersaison : catégorie ciblée / autres catégories / déclin de la catégorie ciblée
DECLINE_CAP = 4.5                                                   # perte moyenne maximale par an et par attribut


def decline_mean(cat, age):
    """
    Variation moyenne annuelle d'un attribut après la phase de croissance : plateau, puis un déclin nul au début qui s'accélère avec l'âge
    (t = années depuis le début du déclin ; -0,2 t - 0,08 t² : -0,3 la 1re année, -1,3 à la 3e, -3 à la 5e, plafond à -4,5).
    """
    t = age - DECLINE_START[cat] + 1
    if t <= 0:
        return 0.0
    return -min(DECLINE_CAP, DECLINE_SCALE[cat] * (0.2 * t + 0.08 * t * t))


def auto_category(actual_row, potential_row, attributes):
    """Catégorie que le staff privilégie sans consigne : le physique à partir de 28 ans (freiner le déclin), sinon celle où la marge est la plus grande."""
    if actual_row['age'] >= DECLINE_START["physical"]:
        return "physical"
    room = {}
    for attr, cat in zip(attributes['Attribute'], attributes['Category']):
        if attr in actual_row and actual_row[attr] > 10 and attr in potential_row and not pd.isna(potential_row[attr]):
            room.setdefault(cat, []).append(max(0.0, potential_row[attr] - actual_row[attr]))
    return max(room, key=lambda c: np.mean(room[c])) if room else "technical"


def _focus_effect(focus, cat):
    """(multiplicateur des progrès, multiplicateur du déclin) d'une catégorie selon le focus ; focus 'auto:<cat>' = auto ayant choisi <cat>."""
    if focus == "balanced":
        return BALANCED_GAIN, BALANCED_DECLINE
    if focus.startswith("auto:"):
        return (AUTO_GAIN, AUTO_DECLINE) if cat == focus[5:] else (AUTO_OTHERS, 1.0)
    return (FOCUS_GAIN, FOCUS_DECLINE) if cat == focus else (FOCUS_OTHERS, 1.0)


def player_progression(actual_row, potential_row, attributes, dev=0.0, drive_term=0.0, focus=None):
    """`focus` (physical / technical / mental) : intersaison orientée sur une catégorie (x1,5 de progression, déclin atténué), les autres progressent moins. `dev` : score de développement (coach, chance) et `drive_term` (drive en écarts-types) : amplifient / réduisent les progressions positives."""
    age = actual_row['age']
    if focus == 'auto':
        focus = 'auto:' + auto_category(actual_row, potential_row, attributes)
    multiplier = growth_multiplier(dev, drive_term)
    for attr, cat in zip(attributes['Attribute'], attributes['Category']):
        actual_value = actual_row[attr]
        if actual_value <= 10:  # attribut non applicable au poste (valeur de remplissage)
            continue
        diff = potential_row[attr] - actual_value

        # règles d'amélioration selon catégorie et âge : croissance jusqu'à un âge, plateau, puis déclin qui s'accélère avec l'âge
        if cat not in GROWTH_UNTIL:
            continue
        if age < GROWTH_UNTIL[cat]:
            improvement = np.random.randint(-1, 6)
        else:
            improvement = _stochastic_round(decline_mean(cat, age) + np.random.uniform(-1.5, 1.5))
        if focus:
            gain, shield = _focus_effect(focus, cat)
            if improvement > 0:
                improvement = _stochastic_round(improvement * gain)
            elif improvement < 0:
                improvement = -_stochastic_round(-improvement * shield)
        if improvement > 0 and multiplier != 1:
            improvement = _stochastic_round(improvement * multiplier)
        actual_value = actual_value + min(diff, improvement)
        actual_row[attr] = max(0, min(100, actual_value))  # bornage 0-100
    return actual_row


def _weights_by_position(weights_df):
    """Pondérations 'Balanced' par poste -> {position: Series (NaN retirés)}."""
    out = {}
    for _, r in weights_df[weights_df['Philosophy'] == 'Balanced'].iterrows():
        out[r['Position']] = r.drop(['Philosophy', 'Position']).dropna().astype(float)
    return out


def compute_grades(df, weights_by_pos):
    """Grade pondéré de chaque ligne de df (ratings ou potentiels)."""
    grades = pd.Series(np.nan, index=df.index)
    for pos, w in weights_by_pos.items():
        mask = df['position'] == pos
        if mask.any():
            cols = [c for c in w.index if c in df.columns]
            ww = w[cols]
            grades[mask] = (df.loc[mask, cols] * ww).sum(axis=1) / ww.sum()
    return grades


def recalculate_grade(actual_row, weights_df):
    # filtre les pondérations pertinentes
    weights = weights_df[
        (weights_df['Philosophy'] == 'Balanced') &
        (weights_df['Position'] == actual_row['position'])
    ].drop(columns=['Philosophy', 'Position'])

    if weights.empty:
        actual_row['grade'] = np.nan
        return actual_row

    row = weights.iloc[0]
    grade = (actual_row[row.index] * row).sum() / row.sum()
    actual_row['grade'] = grade
    return actual_row


def normalize_league(ratings, potentials, attributes, weights_df, signed_ids):
    """
    Ramène la moyenne des joueurs sous contrat de chaque poste vers sa cible
    (Players/grade_targets.csv, créée au premier appel à partir de l'état courant).
    On décale tous les attributs applicables du poste (ratings ET potentiels, du même
    montant, pour conserver la marge de progression), borné à +/- MAX_NORMALIZATION_SHIFT.
    Retourne (ratings, potentials) avec grades recalculés.
    """
    wbp = _weights_by_position(weights_df)
    ratings['grade'] = compute_grades(ratings, wbp)
    signed = ratings['player_id'].isin(signed_ids)
    current = ratings[signed].groupby('position')['grade'].mean()

    if os.path.exists(GRADE_TARGETS_PATH):
        targets = pd.read_csv(GRADE_TARGETS_PATH, index_col=0)['target']
    else:
        targets = current.rename('target')
        targets.to_csv(GRADE_TARGETS_PATH, header=True)
        print(f"Cibles de grade créées : {GRADE_TARGETS_PATH}")

    attr_cols = [a for a in attributes['Attribute'] if a in ratings.columns]
    pot = potentials.set_index('player_id', drop=False)
    pot = pot.reindex(ratings['player_id'])
    pot.index = ratings.index

    for pos, cur in current.items():
        if not NORMALIZE_GRADES or pos not in targets.index:
            continue
        delta = float(np.clip(targets[pos] - cur, -MAX_NORMALIZATION_SHIFT, MAX_NORMALIZATION_SHIFT))
        if abs(delta) < 0.05:
            continue
        mask = (ratings['position'] == pos).values
        base = np.floor(delta)
        frac = delta - base
        for attr in attr_cols:
            applicable = mask & (ratings[attr].values > 10)
            n = applicable.sum()
            if n == 0:
                continue
            shift = base + (np.random.rand(n) < frac)   # arrondi stochastique -> entiers
            ratings.loc[applicable, attr] = np.clip(ratings.loc[applicable, attr] + shift, 0, 99)
            ok = applicable & pot[attr].notna().values
            pot.loc[ok, attr] = np.clip(pot.loc[ok, attr] + shift[pot.loc[applicable, attr].notna().values], 0, 99)
        print(f"  normalisation {pos}: moyenne {cur:.2f} -> cible {targets[pos]:.2f} (decalage {delta:+.2f})")

    pot['player_id'] = ratings['player_id'].values
    from Players import spread
    ratings, pot = spread.maintain_spread(ratings, pot, attr_cols, wbp, compute_grades, signed_ids)   # garde des notes bien étalées
    ratings['grade'] = compute_grades(ratings, wbp)
    pot['potential_grade'] = compute_grades(pot, wbp)
    return ratings, pot.reset_index(drop=True)


def main(focus=None):
    """`focus` : {player_id: catégorie} choisie par l'utilisateur pour ses joueurs (voir Game/dev_focus.py)."""
    focus = focus or {}
    # chargements uniques
    attributes = pd.read_csv("Players/attribute_cat.csv", sep=";")
    weights_df = pd.read_csv("Players/Players_weights.csv", sep=";")
    all_players = ensure_hidden_columns(pd.read_csv("Players/all_players_ratings.csv"))
    all_potential = pd.read_csv("Players/all_players_potentials.csv")

    # --- Développement : effet des coachs, de la mentalité et de la chance sur le potentiel et la croissance
    roster_table = pd.read_csv("Rosters/roster_table.csv")
    teams_info = pd.read_csv("Teams/team_info.csv", sep=";")
    quality = coach_quality_by_player(all_players, roster_table, teams_info,
                                      pd.read_csv("Coaches/team_coaches.csv"), pd.read_csv("Coaches/coaches.csv"))
    scores = development_scores(all_players, quality)
    all_potential = shift_potentials(all_players, all_potential, attributes, scores)
    potential_by_id = all_potential.drop_duplicates('player_id').set_index('player_id')

    updated_players = []

    for count, (index, player) in enumerate(all_players.iterrows()):
        pid = player['player_id']
        if pid not in potential_by_id.index:
            print(f"⚠️ Pas de potentiel pour {pid} ({player['name']}), progression ignorée")
            updated_players.append(player)
            continue
        player = player_progression(player.copy(), potential_by_id.loc[pid], attributes, dev=scores.loc[index, 'dev'], drive_term=scores.loc[index, 'drive_term'], focus=focus.get(pid, 'auto'))
        player = recalculate_grade(player, weights_df)
        updated_players.append(player)

        if count % 500 == 0:
            print(f"{count}/{len(all_players)} players updated")

    updated_df = pd.DataFrame(updated_players).reset_index(drop=True)

    # le potentiel rejoint le niveau avec l'âge (un ancien espoir qui décline n'a plus de marge)
    all_potential = align_potentials(updated_df, all_potential, attributes)

    # normalisation de fin d'année
    signed_ids = roster_table['player']
    updated_df, all_potential = normalize_league(updated_df, all_potential, attributes, weights_df, signed_ids)

    updated_df.sort_values('grade', ascending=False, inplace=True)
    updated_df.to_csv("Players/all_players_ratings.csv", index=False)
    all_potential.to_csv("Players/all_players_potentials.csv", index=False)
    print(updated_df.head(10))
    print("✅ Mise à jour terminée !")


def player_retirement(player_row, league_avg_grade):
    age = player_row['age']
    grade = player_row['grade']

    # ---- Base retirement probability from age ----
    if age < 30:
        return False
    elif age < 35:
        retire_chance = 0.05 + (age - 30) * 0.10
    else:
        retire_chance = 0.55 + (age - 35) * 0.15

    # ---- Adjustment based on deviation from league average ----
    # deviation = positive si joueur > moyenne, négatif sinon
    deviation = grade - league_avg_grade

    # Convert deviation to an adjustment factor
    # Exemple : ±15 points → ±10% d’ajustement
    # Tu peux facilement changer ce coefficient (ici 0.10)
    grade_factor = - deviation / 15 * 0.10

    # Clamp pour éviter des valeurs extrêmes
    grade_factor = max(-0.20, min(0.20, grade_factor))

    # Combine âge + qualité
    adjusted_chance = retire_chance + grade_factor
    adjusted_chance = max(0, min(1, adjusted_chance))

    return np.random.rand() < adjusted_chance

def retire_players():
    all_players = pd.read_csv("Players/all_players_ratings.csv")
    all_potential = pd.read_csv("Players/all_players_potentials.csv")
    roster_table = pd.read_csv("Rosters/roster_table.csv")
    all_players['age'] += 1  # Incrémente l’âge de tous les joueurs
    # Expérience : +1 chaque saison (initialisée depuis l'âge si la colonne n'a jamais été tenue à jour)
    if 'exp' not in all_players.columns or all_players['exp'].fillna(0).max() <= 0:
        all_players['exp'] = (all_players['age'] - 23).clip(lower=0)
    all_players['exp'] = all_players['exp'].fillna(0).astype(int) + 1

    # Saisons consécutives sans contrat
    signed = all_players['player_id'].isin(roster_table['player'])
    if 'years_unsigned' not in all_players.columns:
        all_players['years_unsigned'] = 0
    all_players['years_unsigned'] = all_players['years_unsigned'].fillna(0).astype(int)
    all_players['years_unsigned'] = np.where(signed, 0, all_players['years_unsigned'] + 1)

    league_avg_grade = all_players.loc[signed, 'grade'].mean()
    retired_mask = np.array([player_retirement(p, league_avg_grade) for _, p in all_players.iterrows()], dtype=bool)
    archive_mask = (~retired_mask) & (all_players['years_unsigned'] >= YEARS_UNSIGNED_LIMIT).values

    retirees = all_players[retired_mask]
    archived = all_players[archive_mask]
    gone_ids = pd.concat([retirees, archived])['player_id']

    # les retraités sont mémorisés (Hall of Fame : voir Game/records.py)
    if len(retirees):
        retired_path = "Players/retired_players.csv"
        keep = [c for c in ('player_id', 'name', 'position', 'age', 'grade', 'exp', 'drive') if c in retirees.columns]
        retirees[keep].to_csv(retired_path, mode='a', header=not os.path.exists(retired_path), index=False)

    # archivage des joueurs sans contrat depuis trop longtemps (conservés hors du vivier actif)
    if len(archived):
        header = not os.path.exists(ARCHIVE_PATH)
        archived.to_csv(ARCHIVE_PATH, mode='a', header=header, index=False)

    all_players[~all_players['player_id'].isin(gone_ids)].to_csv("Players/all_players_ratings.csv", index=False)
    all_potential[~all_potential['player_id'].isin(gone_ids)].to_csv("Players/all_players_potentials.csv", index=False)
    roster_table[~roster_table['player'].isin(retirees['player_id'])].to_csv("Rosters/roster_table.csv", index=False)
    if os.path.exists("Rosters/contracts.csv"):                 # leur contrat disparaît aussi (sinon il pèserait pour toujours sur le plafond)
        contracts = pd.read_csv("Rosters/contracts.csv")
        contracts[~contracts['Player'].isin(gone_ids)].to_csv("Rosters/contracts.csv", index=False)
    print(f"✅ {len(retirees)} joueurs à la retraite : {', '.join(retirees['name'])}")
    print(f"📦 {len(archived)} joueurs archivés (sans contrat depuis {YEARS_UNSIGNED_LIMIT} saisons)")


if __name__ == "__main__":
    main()
