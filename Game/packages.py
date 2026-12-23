"""Écran des compositions hors match : packages de substitution de votre équipe (FootballEngine/substitutions.py), gardés avec les réglages d'équipe."""
from FootballEngine import roster, substitutions as SUB, team_settings as TS, view2d


def change(current, side, key, slot, player_id):
    """Réglages avec une place changée (player_id vide : le staff décide). Un joueur déjà placé ailleurs dans ce package quitte son ancienne place."""
    out = {s: {k: dict(v) for k, v in rows.items()} for s, rows in (current or {}).items()}
    row = out.setdefault(side, {}).setdefault(key, {})
    if slot is None:
        row.clear()
    else:
        for s in [s for s, p in row.items() if p == player_id]:
            row.pop(s)
        if player_id:
            row[slot] = player_id
        else:
            row.pop(slot, None)
    return SUB.clean(out)


def view(save):
    team = roster.load_team(save["team"])
    TS.apply(team)
    return SUB.view(team, numbers=view2d.jersey_numbers([(p.id, p.position) for lst in team.players.values() for p in lst]))


def set_slot(save, body):
    team = save["team"]
    TS.update(team, {"packages": change(TS.get(team).get("packages"), body.get("side"), body.get("key"), body.get("slot"), body.get("player_id"))})
    return view(save)
