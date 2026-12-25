"""Revue d'un match : statistiques par équipe, points marquants et gros jeux, à partir des événements (dicts)."""
from FootballEngine import render_text
from FootballEngine.events import giveaways


class _Ev:
    """Adaptateur léger : un dict d'événement lu comme un PlayEvent pour le renderer texte."""
    def __init__(self, d):
        self.__dict__.update(d)
        from types import SimpleNamespace
        self.situation = SimpleNamespace(**d["situation"])


def team_stats(events, team):
    off = [e for e in events if e["situation"]["offense"] == team and e["type"] in ("run", "pass", "sack")]
    third = [e for e in off if e["situation"]["down"] == 3]
    return {
        "plays": len(off), "yards": sum(e["yards"] for e in off),
        "pass_yards": sum(e["yards"] for e in off if e["type"] in ("pass", "sack")), "rush_yards": sum(e["yards"] for e in off if e["type"] == "run"),
        "first_downs": sum(bool(e["first_down"]) for e in off), "sacks_taken": sum(e["type"] == "sack" for e in off),
        "turnovers": giveaways(events, team),
        "third_down": f"{sum(bool(e['first_down'] or e['touchdown'] and not e['turnover']) for e in third)}/{len(third)}",
        "penalties": sum(e["type"] == "penalty" and e["result"] == "offense_penalty" and e["situation"]["offense"] == team for e in events),
        "explosive": sum("explosive" in e["flags"] for e in off),
    }


def game_recap(events, team, opponent, score):
    scoring = [e for e in events if e.get("points") and e["type"] not in ("extra_point", "two_point") or e["type"] in ("extra_point", "two_point") and e.get("points")]
    big = sorted((e for e in events if e["type"] in ("run", "pass") and not e["touchdown"]), key=lambda e: -e["yards"])[:3]
    turnovers = [e for e in events if e["turnover"] and "turnover_on_downs" not in e["flags"] or "return_fumble" in e["flags"]]

    def line(e):
        s = e["situation"]
        return {"quarter": s["quarter"], "clock": render_text.format_clock(s["clock"]), "team": s["offense"], "text": render_text.describe(_Ev(e))}
    return {"score": score, "teams": {t: team_stats(events, t) for t in (team, opponent)}, "scoring": [line(e) for e in scoring],
            "big_plays": [line(e) for e in big], "turnovers": [line(e) for e in turnovers]}
