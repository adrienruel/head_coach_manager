"""
Évaluations « ESPN » des prospects et mock draft des médias (logique pure).

Les médias ne connaissent pas les prospects aussi bien que les scouts d'une équipe : leur note est un consensus (niveau actuel, potentiel,
production universitaire) avec une petite erreur propre à chaque prospect (identique d'une exécution à l'autre) ; les kickers et punters
sont sous-cotés, les QB légèrement sur-cotés. Le mock draft est généré UNE fois avant la draft : chaque équipe prend le mieux classé
ESPN encore disponible, avec un bonus ou un malus selon son besoin à ce poste.
"""
import zlib

import numpy as np
import pandas as pd

NOISE_SD = 2.5
POSITION_ADJUST = {"QB": 3.0, "K": -14.0, "P": -14.0, "RB": -2.0, "TE": -1.0, "OL": 0.5, "DL": 1.0, "CB": 0.5}
NEED_BONUS = {"Heavy Need": 4.0, "Need": 2.0, "No Need": 0.0, "Filled": -3.0, "No Room": -6.0}
REPEAT_PENALTY = 4.0           # une équipe qui vient de prendre un poste le prend moins volontiers ensuite
MOCK_PICKS = 64


def espn_scores(prospects, potentials=None):
    """Note ESPN de chaque prospect, Series indexée par player_id (plus haut = mieux classé)."""
    df = prospects.drop_duplicates("player_id").set_index("player_id")
    pot = None
    if potentials is not None and "potential_grade" in potentials.columns:
        pot = potentials.drop_duplicates("player_id").set_index("player_id")["potential_grade"].reindex(df.index)
    base = df["grade"].astype(float)
    if pot is not None:
        base = 0.65 * base + 0.35 * pot.fillna(base)
    if "production" in df.columns:
        base = base + 0.06 * (df["production"].fillna(50.0).astype(float) - 50.0)
    noise = np.array([np.random.default_rng(zlib.crc32(str(pid).encode())).normal(0, NOISE_SD) for pid in df.index])
    adjust = df["position"].map(POSITION_ADJUST).fillna(0.0)
    return (base + noise + adjust).rename("espn_score")


def espn_ranks(scores):
    return scores.rank(ascending=False, method="first").astype(int)


def mock_draft(order, scores, positions, names, needs, n=MOCK_PICKS):
    """
    order : DataFrame (Teams, Round, Pick) ; scores : notes ESPN ; positions / names : {player_id: ...} ;
    needs : {équipe: {poste: libellé de besoin}}. Retourne [{pick, round, team, player_id, name, position, espn_rank}] pour les n premiers picks.
    """
    ranks = espn_ranks(scores)
    available = scores.sort_values(ascending=False).copy()
    penalty = {}
    out = []
    for _, row in order.head(n).iterrows():
        team = row["Teams"]
        top = available.head(40)
        adjusted = {}
        for pid, score in top.items():
            pos = positions.get(pid)
            need = needs.get(team, {}).get(pos, "No Need")
            adjusted[pid] = score + NEED_BONUS.get(need, 0.0) - REPEAT_PENALTY * penalty.get((team, pos), 0)
        pid = max(adjusted, key=adjusted.get)
        pos = positions.get(pid)
        penalty[(team, pos)] = penalty.get((team, pos), 0) + 1
        out.append({"pick": int(row["Pick"]), "round": int(row["Round"]), "team": team, "player_id": pid, "name": names.get(pid, pid),
                    "position": pos, "espn_rank": int(ranks[pid])})
        available = available.drop(pid)
    return out
