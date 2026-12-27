"""
Mesure ce que la météo change vraiment dans le moteur : mêmes matchs et mêmes graines, avec et sans.
    python -m Tests.weather_calibration [matchs]        (depuis une copie du jeu qui a des effectifs)
"""
import sys
from concurrent.futures import ProcessPoolExecutor

from FootballEngine import roster
from FootballEngine.game import simulate_game
from Game import weather as WX

CASES = {"calm": None, "wind 12": {"sky": "clear", "wind": 12}, "wind 17": {"sky": "clear", "wind": 17}, "wind 23": {"sky": "clear", "wind": 23},
         "rain": {"sky": "rain", "wind": 0}, "snow": {"sky": "snow", "wind": 0, "cold": True}, "cold": {"sky": "clear", "wind": 0, "cold": True}}


def one(job):
    case, seed, home, away, engine = job
    r = simulate_game(roster.load_team(home), roster.load_team(away), seed=seed, weather=CASES[case] and {**CASES[case], "dir": seed * 137 % 360}, engine=engine, keep_traces=False)
    n = dict.fromkeys(("att", "cmp", "pyd", "rush", "sack", "fga", "fgm", "fum", "punts", "puntyd", "points"), 0)
    n["points"] = sum(r.score.values())
    for e in r.events:
        if e.type == "pass":
            n["att"] += 1
            if e.result == "complete" or e.yards and e.result not in ("incomplete", "interception"):
                n["cmp"] += 1
                n["pyd"] += e.yards
        elif e.type == "run":
            n["rush"] += 1
        elif e.type == "sack":
            n["sack"] += 1
        elif e.type == "field_goal":
            n["fga"] += 1
            n["fgm"] += e.result == "good"
        elif e.type == "punt" and e.yards:
            n["punts"] += 1
            n["puntyd"] += e.yards
        n["fum"] += "fumble" in e.flags
    return case, n


def main(games=600, engine="abstract"):
    teams = list(__import__("pandas").read_csv("Teams/team_info.csv", sep=";")["Team"])
    jobs = [(c, i, teams[i % 32], teams[(i * 7 + 5) % 32 if (i * 7 + 5) % 32 != i % 32 else (i + 1) % 32], engine) for c in CASES for i in range(games)]
    total = {c: {} for c in CASES}
    with ProcessPoolExecutor() as pool:
        for case, n in pool.map(one, jobs, chunksize=10):
            for k, v in n.items():
                total[case][k] = total[case].get(k, 0) + v
    base = None
    for case, t in total.items():
        m = {"points": t["points"] / games, "comp%": 100 * t["cmp"] / t["att"], "ypa": t["pyd"] / t["att"],
             "pass%": 100 * (t["att"] + t["sack"]) / (t["att"] + t["sack"] + t["rush"]), "fg%": 100 * t["fgm"] / max(1, t["fga"]),
             "fum%": 100 * t["fum"] / (t["att"] + t["sack"] + t["rush"]), "punt": t["puntyd"] / max(1, t["punts"])}
        base = base or m
        print(f"{case:8}", "  ".join(f"{k} {v:.2f}" + ("" if case == "calm" else f" ({v - base[k]:+.2f})") for k, v in m.items()), flush=True)


if __name__ == "__main__":
    main(*(int(a) for a in sys.argv[1:2]), *sys.argv[2:3])
