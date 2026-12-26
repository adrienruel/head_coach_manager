import pandas as pd
import numpy as np
import os

from Players.development import (development_scores, coach_quality_by_player, ensure_hidden_columns,
                                 align_potentials, growth_multiplier, shift_potentials)

GRADE_TARGETS_PATH = "Players/grade_targets.csv"
ARCHIVE_PATH = "Players/archived_players.csv"
YEARS_UNSIGNED_LIMIT = 3      # saisons sans contrat avant archivage


def _stochastic_round(x):
    base = np.floor(x)
    return int(base + (np.random.rand() < x - base))


FIXED_TRAITS = ("size", "durability")          # gabarit et santé de base : ni progression, ni déclin, ni potentiel (la santé se perd par les blessures, Game/body)
GROWTH_UNTIL = {"physical": 26, "technical": 28, "mental": 34}      # âge avant lequel le joueur progresse encore
DECLINE_START = {"physical": 26, "technical": 28, "mental": 34}     # âge du premier déclin mesurable (avant : plateau)
DECLINE_SCALE = {"physical": 1.0, "technical": 0.9, "mental": 0.4}
FOCUS_GAIN, FOCUS_OTHERS, FOCUS_DECLINE = 1.5, 0.75, 0.6
AUTO_GAIN, AUTO_OTHERS, AUTO_DECLINE = 1.25, 0.9, 0.8             # focus « auto » : même logique, effet modeste
BALANCED_GAIN, BALANCED_DECLINE = 1.1, 0.9               # focus d'intersaison : catégorie ciblée / autres catégories / déclin de la catégorie ciblée
GROWTH_BASE = 0.7                                                   # progression de base réduite : les rookies arrivent plus haut, le drive fait la différence (Players/development.DRIVE_SPEED)
PHYSICAL_GROWTH = 0.8                                               # les progrès des attributs physiques sont un peu freinés (les vieux étaient surnotés)
YOUNG_GROWTH_BOOST = {22: 1.8, 23: 1.6, 24: 1.4, 25: 1.2}            # coefficient de progression des jeunes (<= 22 ans : x1,5) : les années 1-3 comptent plus de titulaires, comme en NFL
DRIVE_DECLINE = {"physical": 0.10, "technical": 0.06, "mental": 0.03}   # hygiène de travail : par écart-type de drive, part du déclin moyen en moins (en plus si drive bas) ; le physique réagit le plus
DRIVE_DECLINE_BOUNDS = (0.75, 1.25)                                  # le facteur reste dans cette fourchette (drive à ±2,5 écarts-types ou plus : plafonné)
DECLINE_CAP = 4.5                                                   # perte moyenne maximale par an et par attribut


# Déclin par poste : (années de décalage du début du déclin, multiplicateur de sa vitesse). Un QB ou un OL tient bien plus longtemps, un RB s'use vite.
POSITION_DECLINE = {"QB": (3, 0.8), "OL": (2, 0.9), "K": (6, 0.5), "P": (6, 0.5), "LS": (7, 0.4), "RB": (-2, 1.2), "FB": (-2, 1.1), "CB": (-1, 1.1), "WR": (-1, 1.0)}


def decline_mean(cat, age, position=None):
    """
    Variation moyenne annuelle d'un attribut après la phase de croissance : plateau, puis un déclin nul au début qui s'accélère avec l'âge
    (t = années depuis le début du déclin ; -0,2 t - 0,08 t² : -0,3 la 1re année, -1,3 à la 3e, -3 à la 5e, plafond à -4,5).
    `position` : décale le début du déclin et change sa vitesse (POSITION_DECLINE).
    """
    shift, speed = POSITION_DECLINE.get(position, (0, 1.0))
    t = age - (DECLINE_START[cat] + shift) + 1
    if t <= 0:
        return 0.0
    return -min(DECLINE_CAP, speed * DECLINE_SCALE[cat] * (0.2 * t + 0.08 * t * t))


def drive_decline_factor(cat, drive_term):
    """Multiplicateur du déclin moyen d'un joueur selon son drive (en écarts-types) : un joueur à l'excellente hygiène de travail décline moins vite, un joueur négligent plus vite."""
    if drive_term is None or not np.isfinite(drive_term):
        return 1.0
    low, high = DRIVE_DECLINE_BOUNDS
    return float(min(high, max(low, 1.0 - DRIVE_DECLINE.get(cat, 0.0) * float(drive_term))))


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


IDLE_WEEKS_PER_POINT = {"physical": 10.0, "technical": 20.0, "mental": 80.0}   # semaines de blessure / suspension pour perdre 1 point par attribut de la catégorie
WEAR_AGE_START, WEAR_AGE_SLOPE, WEAR_AGE_MAX = 28, 0.2, 2.5                     # un joueur de plus de 28 ans se remet moins bien d'une absence : x1,4 à 30 ans, x2 à 33 ans (plafond x2,5)
FREE_AGENT_LOSS = {"physical": 1.5, "technical": 1.0, "mental": 0.3}            # perte moyenne par an d'un joueur sans équipe (pas de jeu, pas de staff) ; il ne progresse plus


def wear_factor(age):
    """Coefficient d'usure des absences selon l'âge : 1 jusqu'à WEAR_AGE_START, puis croissant."""
    if age is None or age <= WEAR_AGE_START:
        return 1.0
    return min(WEAR_AGE_MAX, 1.0 + WEAR_AGE_SLOPE * (age - WEAR_AGE_START))


def layoff_loss(cat, idle_weeks, free_agent, age=None):
    """Points perdus par un attribut de la catégorie `cat` à cause de l'inactivité (semaines de blessure ou de suspension, d'autant plus lourdes que le joueur est âgé) ou d'une année sans équipe."""
    mean = idle_weeks / IDLE_WEEKS_PER_POINT.get(cat, 1e9) * wear_factor(age) + (FREE_AGENT_LOSS.get(cat, 0.0) if free_agent else 0.0)
    return _stochastic_round(mean) if mean > 0 else 0


PLAY_GROWTH_MIN, PLAY_GROWTH_MAX, PLAY_GROWTH_AGE = 0.6, 1.3, 25         # plus un jeune joue, plus il progresse : x0,6 sans jouer, x1,3 en titulaire à plein temps (jusqu'à 25 ans)
IN_SEASON_SHARE = 0.4                                                       # part de la croissance annuelle acquise pendant la saison (le reste à l'intersaison)


def play_multiplier(age, snap_share):
    """Coefficient de progression selon le temps de jeu (snap_share : 0 à 1 ; None = inconnu, neutre)."""
    if snap_share is None or age > PLAY_GROWTH_AGE:
        return 1.0
    return PLAY_GROWTH_MIN + (PLAY_GROWTH_MAX - PLAY_GROWTH_MIN) * min(1.0, max(0.0, snap_share))


def player_progression(actual_row, potential_row, attributes, dev=0.0, drive_term=0.0, focus=None, idle_weeks=0, free_agent=False,
                       snap_share=None, growth_scale=1.0, in_season=False):
    """`snap_share` : part de temps de jeu (modifie la croissance des jeunes). `growth_scale` : fraction de la croissance annuelle appliquée (intersaison : 1 - IN_SEASON_SHARE).
    `in_season` : palier de milieu de saison, croissance seule (ni déclin, ni usure : ils restent à l'intersaison).
    `focus` (physical / technical / mental) : intersaison orientée sur une catégorie (x1,5 de progression, déclin atténué), les autres progressent moins. `dev` : score de développement (coach, chance) et `drive_term` (drive en écarts-types) : amplifient / réduisent les progressions positives."""
    age = actual_row['age']
    if focus == 'auto':
        focus = 'auto:' + auto_category(actual_row, potential_row, attributes)
    multiplier = growth_multiplier(dev, drive_term) * play_multiplier(age, snap_share) * growth_scale
    for attr, cat in zip(attributes['Attribute'], attributes['Category']):
        actual_value = actual_row[attr]
        if actual_value <= 10:  # attribut non applicable au poste (valeur de remplissage)
            continue
        diff = potential_row[attr] - actual_value

        # règles d'amélioration selon catégorie et âge : croissance jusqu'à un âge, plateau, puis déclin qui s'accélère avec l'âge
        if cat not in GROWTH_UNTIL or attr in FIXED_TRAITS:
            continue
        if age < GROWTH_UNTIL[cat]:
            improvement = np.random.randint(-1, 6)
        elif in_season:
            continue
        else:
            improvement = _stochastic_round(decline_mean(cat, age, actual_row.get('position')) * drive_decline_factor(cat, drive_term) + np.random.uniform(-1.5, 1.5))
        if in_season and improvement < 0:
            improvement = 0
        if focus:
            gain, shield = _focus_effect(focus, cat)
            if improvement > 0:
                improvement = _stochastic_round(improvement * gain)
            elif improvement < 0:
                improvement = -_stochastic_round(-improvement * shield)
        if improvement > 0:
            young = YOUNG_GROWTH_BOOST.get(max(age, 22), 1.0)
            improvement = _stochastic_round(improvement * GROWTH_BASE * multiplier * young)
        if improvement > 0 and cat == "physical":
            improvement = _stochastic_round(improvement * PHYSICAL_GROWTH)
        if free_agent and improvement > 0:
            improvement = 0                                         # sans équipe : aucun progrès
        loss = 0 if in_season else layoff_loss(cat, idle_weeks, free_agent, age)
        actual_value = actual_value + min(diff, improvement) - loss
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
    out, position = np.full(len(df), np.nan), df['position'].to_numpy(dtype=object)
    for pos, w in weights_by_pos.items():
        rows = np.flatnonzero(position == pos)
        if len(rows):
            cols = [c for c in w.index if c in df.columns]
            ww = w[cols]
            out[rows] = _weighted_sum(df[cols].to_numpy(dtype=float)[rows] * ww.to_numpy(dtype=float)) / ww.sum()
    return pd.Series(out, index=df.index)


def _weighted_sum(points):
    """Somme de chaque ligne, une valeur absente comptant pour rien : au dernier chiffre près celle de DataFrame.sum(axis=1), sans construire de DataFrame."""
    missing = np.isnan(points)
    absent = bool(missing.any())
    points = np.ascontiguousarray(np.where(missing, 0.0, points))
    if len(points) == 1 or absent:                       # joueur seul ou valeurs absentes : pandas additionne ligne par ligne
        return points.sum(axis=1)
    total = points[:, 0].copy() if points.shape[1] else np.zeros(len(points))
    for j in range(1, points.shape[1]):                  # sinon colonne après colonne
        total += points[:, j]
    return total


_BALANCED = {"table": None, "rows": {}}


def _balanced_weights(weights_df, position):
    """([(attribut, poids)], somme) de la note équilibrée d'un poste, ou None ; gardé tant que la même table sert (un appel par joueur et par progression)."""
    if _BALANCED["table"] is not weights_df:
        _BALANCED.update(table=weights_df, rows={})
    if position not in _BALANCED["rows"]:
        w = weights_df[(weights_df['Philosophy'] == 'Balanced') & (weights_df['Position'] == position)].drop(columns=['Philosophy', 'Position'])
        _BALANCED["rows"][position] = None if w.empty else ([(c, float(v)) for c, v in w.iloc[0].items()], float(w.iloc[0].sum()))
    return _BALANCED["rows"][position]


def recalculate_grade(actual_row, weights_df):
    found = _balanced_weights(weights_df, actual_row['position'])
    if found is None:
        actual_row['grade'] = np.nan
        return actual_row
    total = 0.0
    values = dict(zip(actual_row.index, actual_row.array)) if isinstance(actual_row, pd.Series) else actual_row
    for c, w in found[0]:
        points = values[c] * w
        if points == points:                                  # attribut ou poids absent : ne compte pas
            total += points
    actual_row['grade'] = total / found[1]
    return actual_row


def recompute_grades(ratings, potentials, weights_df):
    """Recalcule les notes globales (niveau et potentiel) après la progression. Aucune normalisation : ni recalage de la moyenne par poste,
    ni étirement des écarts ; les notes de la ligue évoluent seulement par la progression, le déclin, les retraites et les nouvelles classes."""
    wbp = _weights_by_position(weights_df)
    ratings['grade'] = compute_grades(ratings, wbp)
    potentials = potentials.copy()
    potentials['potential_grade'] = compute_grades(potentials, wbp)
    return ratings, potentials


def _idle_weeks(path="Players/player_status.csv", reset=True):
    """{player_id: semaines de blessure ou de suspension de la saison} (colonne idle_weeks de l'état des joueurs, remise à zéro après usage)."""
    if not os.path.exists(path):
        return {}
    status = pd.read_csv(path)
    if "idle_weeks" not in status.columns:
        return {}
    idle = {p: float(w) for p, w in zip(status["player_id"], status["idle_weeks"].fillna(0)) if w > 0}
    if reset and idle:
        status["idle_weeks"] = 0.0
        status.to_csv(path, index=False)
    return idle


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

    idle = _idle_weeks()
    from Game import playing_time
    share = playing_time.season_share()
    signed_ids = set(roster_table["player"])
    updated_players = []

    for count, (index, player) in enumerate(all_players.iterrows()):
        pid = player['player_id']
        if pid not in potential_by_id.index:
            print(f"⚠️ No potential for {pid} ({player['name']}), progression ignored")
            updated_players.append(player)
            continue
        player = player_progression(player.copy(), potential_by_id.loc[pid], attributes, dev=scores.loc[index, 'dev'], drive_term=scores.loc[index, 'drive_term'], focus=focus.get(pid, 'auto'),
                                    idle_weeks=idle.get(pid, 0), free_agent=pid not in signed_ids,
                                    snap_share=share.get(str(pid), 0.0), growth_scale=1.0 - IN_SEASON_SHARE)
        player = recalculate_grade(player, weights_df)
        updated_players.append(player)

        if count % 500 == 0:
            print(f"{count}/{len(all_players)} players updated")

    updated_df = pd.DataFrame(updated_players).reset_index(drop=True)

    # le potentiel rejoint le niveau avec l'âge (un ancien espoir qui décline n'a plus de marge)
    all_potential = align_potentials(updated_df, all_potential, attributes)

    updated_df, all_potential = recompute_grades(updated_df, all_potential, weights_df)

    updated_df.sort_values('grade', ascending=False, inplace=True)
    updated_df.to_csv("Players/all_players_ratings.csv", index=False)
    all_potential.to_csv("Players/all_players_potentials.csv", index=False)
    playing_time.reset()                                         # nouvelle saison : compteurs de snaps remis à zéro
    print(updated_df.head(10))
    print("✅ Update complete!")


# Retraite. Âge moyen de la dernière saison NFL par poste (11 130 carrières terminées entre 1980 et 2019) : QB 28,9, OL 28,0, DL 27,6, TE 27,4, LB 27,3,
# CB/S 27,1, RB 26,7, WR 26,6, K/P 31,0 ; tous postes 27,4. La courbe d'âge ci-dessous est décalée par poste de l'écart à la moyenne (RETIRE_POSITION_AGE),
# calée aussi sur l'âge des effectifs NFL (~10 % des joueurs ont 30 ans ou plus).
RETIRE_BASE = {28: 0.04, 29: 0.08, 30: 0.15, 31: 0.27, 32: 0.40, 33: 0.54, 34: 0.68, 35: 0.80}   # probabilité de retraite à cet âge (avant décalage par poste) ; au-delà de 35 : 0,80 + 0,07 / an
RETIRE_POSITION_AGE = {"QB": 1.5, "OL": 0.6, "DL": 0.2, "TE": 0.0, "LB": -0.1, "CB": -0.3, "S": -0.3, "RB": -0.7, "FB": -0.4, "WR": -0.8, "K": 3.6, "P": 3.6, "LS": 4.5}
RETIRE_GRADE_SPAN, RETIRE_GRADE_WEIGHT = 15.0, 0.12                # un joueur sous la moyenne de la ligue de 15 points : +12 points de probabilité (au-dessus : -12)
# Sans équipe : un joueur qui n'est plus signé depuis des saisons abandonne (probabilité par nombre de saisons consécutives sans contrat, doublée passé 30 ans).
RETIRE_UNSIGNED = {1: 0.10, 2: 0.30, 3: 0.60}                      # au-delà de 3 saisons : 0,60
RETIRE_UNSIGNED_AGE = 30
# Blessures accumulées : séquelles par zone, durabilité, historique, usure (Game/signing.injury_risk, 0 à 1). Au-delà de RETIRE_INJURY_FROM la probabilité grimpe.
RETIRE_INJURY_FROM, RETIRE_INJURY_WEIGHT = 0.35, 0.45


def retirement_probability(age, position=None, grade=None, league_avg_grade=None, years_unsigned=0, injury_risk=0.0):
    """Probabilité annuelle de retraite : âge (décalé par poste), niveau, saisons sans équipe, blessures accumulées."""
    eff = float(age) - RETIRE_POSITION_AGE.get(position, 0.0)
    def at(a):
        return RETIRE_BASE[a] if a in RETIRE_BASE else (0.0 if a < 28 else min(1.0, 0.80 + 0.07 * (a - 35)))
    if eff < 28:
        base = 0.0
    else:
        lo = int(np.floor(eff))
        base = at(lo) + (at(lo + 1) - at(lo)) * (eff - lo)
    adjust = 0.0
    if grade is not None and league_avg_grade is not None and not pd.isna(grade):
        adjust = float(np.clip(-(grade - league_avg_grade) / RETIRE_GRADE_SPAN * RETIRE_GRADE_WEIGHT, -RETIRE_GRADE_WEIGHT, RETIRE_GRADE_WEIGHT))
    p = base + (adjust if base > 0 else 0.0)
    yu = int(years_unsigned or 0)
    if yu > 0:
        idle = RETIRE_UNSIGNED.get(yu, RETIRE_UNSIGNED[max(RETIRE_UNSIGNED)])
        p = 1.0 - (1.0 - p) * (1.0 - idle * (2.0 if age >= RETIRE_UNSIGNED_AGE else 1.0))
    inj = float(injury_risk or 0.0)
    if inj > RETIRE_INJURY_FROM:
        p = 1.0 - (1.0 - p) * (1.0 - RETIRE_INJURY_WEIGHT * (inj - RETIRE_INJURY_FROM) / (1.0 - RETIRE_INJURY_FROM))
    return float(np.clip(p, 0.0, 1.0))


def player_retirement(player_row, league_avg_grade, injury_risk=0.0):
    return bool(np.random.rand() < retirement_probability(player_row['age'], player_row.get('position'), player_row['grade'], league_avg_grade,
                                                          player_row.get('years_unsigned', 0), injury_risk))


def _injury_risks_of(players):
    """Risque de blessure cumulé de chaque joueur (Series par player_id) ; vide si l'état des joueurs est absent."""
    try:
        from Game import signing
        from Game.core import load_status
        from FootballEngine import knowledge
        return signing.injury_risks(players, load_status(), knowledge.load_body())
    except Exception:
        return pd.Series(dtype=float)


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
    risks = _injury_risks_of(all_players)
    retired_mask = np.array([player_retirement(p, league_avg_grade, float(risks.get(p['player_id'], 0.0))) for _, p in all_players.iterrows()], dtype=bool)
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
        if os.path.exists(ARCHIVE_PATH):                   # une colonne ajoutée depuis (conversion de poste...) : on aligne sur l'union des colonnes, sinon les lignes ne collent plus à l'en-tête
            old = pd.read_csv(ARCHIVE_PATH)
            if set(archived.columns) <= set(old.columns):
                archived.reindex(columns=old.columns).to_csv(ARCHIVE_PATH, mode='a', header=False, index=False)
            else:
                pd.concat([old, archived], ignore_index=True).to_csv(ARCHIVE_PATH, index=False)
        else:
            archived.to_csv(ARCHIVE_PATH, index=False)

    all_players[~all_players['player_id'].isin(gone_ids)].to_csv("Players/all_players_ratings.csv", index=False)
    all_potential[~all_potential['player_id'].isin(gone_ids)].to_csv("Players/all_players_potentials.csv", index=False)
    roster_table[~roster_table['player'].isin(retirees['player_id'])].to_csv("Rosters/roster_table.csv", index=False)
    if os.path.exists("Rosters/contracts.csv"):                 # leur contrat disparaît aussi (sinon il pèserait pour toujours sur le plafond)
        contracts = pd.read_csv("Rosters/contracts.csv")
        contracts[~contracts['Player'].isin(gone_ids)].to_csv("Rosters/contracts.csv", index=False)
    print(f"✅ {len(retirees)} retired players: {', '.join(retirees['name'])}")
    print(f"📦 {len(archived)} archived players (without contract since {YEARS_UNSIGNED_LIMIT} seasons)")


if __name__ == "__main__":
    main()
