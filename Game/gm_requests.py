"""
Demandes au GM IA (mode Coach) : vous ne gérez pas l'effectif, mais vous pouvez dire à votre GM ce que vous voulez.

  keep            joueurs en fin de contrat à re-signer si le plafond le permet (même s'il y a de la profondeur à leur poste) ;
  let_go          joueurs en fin de contrat à ne pas re-signer ;
  draft_positions postes à privilégier à la draft (bonus sur le tableau de l'équipe, sans aller contre une grosse différence de niveau).
Le GM les respecte quand il déroule l'intersaison (Game/lifecycle.py : auto_offseason).
"""
import pandas as pd

from Game import modes
from Game.core import POSITIONS, market, write_save

DRAFT_BONUS = 6.0                   # points de note ajoutés au tableau pour un poste demandé


def requests_of(save):
    r = save.get("gm_requests") or {}
    return {"keep": list(r.get("keep", [])), "let_go": list(r.get("let_go", [])), "draft_positions": list(r.get("draft_positions", []))}


def _position_of(player_id):
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    row = ratings[ratings["player_id"] == player_id]
    return row.iloc[0]["position"] if len(row) else None


def set_request(save, kind, value, on=True):
    """Ajoute (on) ou retire (off) une demande ; keep et let_go s'excluent mutuellement."""
    if modes.controls_gm(save):
        raise ValueError("Vous êtes votre propre GM : agissez directement (re-signatures, draft...).")
    if kind not in ("keep", "let_go", "draft_positions"):
        raise ValueError("Demande inconnue.")
    if modes.mode_of(save) == "career":                       # mode Carrière : les demandes s'ouvrent à l'échelon « OC confirmé » et ne portent que sur l'attaque
        from Game import oc_career
        if not oc_career.has_power(save, "gm_requests"):
            raise ValueError("Mode Carrière : vous pourrez faire des demandes au GM en devenant OC confirmé.")
        allowed = oc_career.controlled_positions(save)
        if allowed is not None:
            position = value if kind == "draft_positions" else _position_of(value)
            if position not in allowed and not (position == "CB" and "DB" in allowed):
                raise ValueError("Mode Carrière : vos demandes au GM ne portent que sur les postes de votre côté du ballon.")
    if kind == "draft_positions" and value not in POSITIONS:
        raise ValueError("Poste inconnu.")
    r = requests_of(save)
    values = [v for v in r[kind] if v != value]
    if on:
        values.append(value)
        if kind in ("keep", "let_go"):
            other = "let_go" if kind == "keep" else "keep"
            r[other] = [v for v in r[other] if v != value]
    r[kind] = values[-12:] if kind == "draft_positions" else values
    save["gm_requests"] = r
    write_save(save)
    return r


def view(save):
    """Demandes en cours et joueurs concernés (ceux dont le contrat expire, avec leur prix)."""
    rt = pd.read_csv("Rosters/roster_table.csv")
    ratings = pd.read_csv("Players/all_players_ratings.csv").set_index("player_id")
    ask = market(save, ratings.reset_index())
    mine = rt[(rt["team"] == save["team_index"]) & (rt["contract"] <= 1)]
    r = requests_of(save)
    rows = [{"player_id": p, "name": ratings.loc[p, "name"], "position": ratings.loc[p, "position"], "age": int(ratings.loc[p, "age"]),
             "grade": round(float(ratings.loc[p, "grade"]), 1), "ask": float(ask.get(p, 0)), "keep": p in r["keep"], "let_go": p in r["let_go"]}
            for p in mine["player"]]
    rows.sort(key=lambda x: -x["ask"])
    enabled = not modes.controls_gm(save)
    positions = POSITIONS
    if modes.mode_of(save) == "career":
        from Game import oc_career
        enabled = enabled and oc_career.has_power(save, "gm_requests")
        allowed = oc_career.controlled_positions(save)
        if allowed is not None:
            positions = [p for p in POSITIONS if p in allowed]
            rows = [x for x in rows if x["position"] in allowed]
    return {"enabled": enabled, "requests": r, "expiring": rows, "positions": positions}


def prioritize_board(board, team, positions):
    """Tableau de draft d'une équipe avec un bonus aux postes demandés (DataFrame Team, Position, Final Grade) ; copie."""
    if not positions:
        return board
    board = board.copy()
    mask = (board["Team"] == team) & (board["Position"].isin(positions))
    board.loc[mask, "Final Grade"] += DRAFT_BONUS
    return board
