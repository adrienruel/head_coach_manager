"""
Page de progression : évolution de vos joueurs entre deux saisons, vue par VOS scouts (évaluations avant / après), et non la
vraie progression cachée. La comparaison est pure ; les instantanés sont écrits par Game/lifecycle.py avant la progression.
"""
import pandas as pd

SNAPSHOT_PATH = "Players/eval_previous.csv"


def compare(before, after, ratings):
    """
    before : (Team, player_id, Grade, Potential Grade) évaluations d'avant la progression, joueurs sous contrat ;
    after  : mêmes colonnes, évaluations d'après ; ratings : player_id, name, position, age.
    Retourne une ligne par joueur de `before` encore évalué : notes avant/après et variations, triée par |variation|.
    """
    if before is None or len(before) == 0:
        return pd.DataFrame()
    merged = before.merge(after[["Team", "player_id", "Grade", "Potential Grade"]], on=["Team", "player_id"], suffixes=("_before", "_after"))
    merged = merged.merge(ratings[["player_id", "name", "position", "age"]], on="player_id", how="left")
    merged["delta_grade"] = merged["Grade_after"] - merged["Grade_before"]
    merged["delta_potential"] = merged["Potential Grade_after"] - merged["Potential Grade_before"]
    out = merged.rename(columns={"Grade_before": "grade_before", "Grade_after": "grade_after",
                                 "Potential Grade_before": "potential_before", "Potential Grade_after": "potential_after"})
    return out.reindex(out["delta_grade"].abs().sort_values(ascending=False).index).reset_index(drop=True)
