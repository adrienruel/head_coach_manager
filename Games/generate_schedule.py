import pandas as pd
import os
import shutil
import stat
import time
def remove_readonly(func, path, excinfo):
    """Error handler to remove read-only attribute"""
    os.chmod(path, stat.S_IWRITE)
    func(path)

def safe_remove_folder(folder_path, max_retries=3):
    """Safely remove a folder with retries"""
    for attempt in range(max_retries):
        try:
            if os.path.exists(folder_path):
                shutil.rmtree(folder_path, onerror=remove_readonly)
            return True
        except PermissionError:
            if attempt < max_retries - 1:
                time.sleep(0.5)  # Wait before retry
            else:
                # Last resort: just empty the contents
                print(f"Warning: Could not delete {folder_path}, emptying contents instead")
                try:
                    for item in os.listdir(folder_path):
                        item_path = os.path.join(folder_path, item)
                        try:
                            if os.path.isfile(item_path):
                                os.chmod(item_path, stat.S_IWRITE)
                                os.remove(item_path)
                            elif os.path.isdir(item_path):
                                shutil.rmtree(item_path, onerror=remove_readonly)
                        except:
                            pass
                except:
                    pass
                return False




WEEKS = 18                      # 17 matchs + 1 semaine de repos par équipe, comme en NFL
BYE_WEEKS = range(5, 13)        # semaines de repos : 4 équipes par semaine
PAIRINGS = [((0, 1), (2, 3)), ((0, 2), (1, 3)), ((0, 3), (1, 2))]     # appariement des 4 divisions d'une conférence (rotation sur 3 ans)


def build_matchups(teams, year):
    """
    Les 272 matchs de la saison (Home, Away, Type), construits comme en NFL pour chaque équipe :
    6 matchs de division, 4 contre une division de sa conférence (rotation de 3 ans), 4 contre une division de l'autre
    conférence (rotation de 4 ans), 2 contre les équipes de même rang des deux autres divisions de sa conférence et
    1 contre une équipe de même rang d'une division de l'autre conférence (17e match).
    teams : DataFrame Team / Conference / Division ; l'ordre des équipes dans une division donne leur « rang ».
    """
    conferences = {}
    for conf, g in teams.groupby("Conference", sort=True):
        conferences[conf] = [list(teams[teams["Division"] == d]["Team"]) for d in sorted(g["Division"].unique())]
    games = []
    for conf, divs in conferences.items():
        # division : aller et retour
        for d in divs:
            for a in range(4):
                for b in range(a + 1, 4):
                    games.append((d[a], d[b], "Division"))
                    games.append((d[b], d[a], "Division"))
        # division de la conférence affrontée cette année : 4 x 4 matchs, 2 à domicile et 2 à l'extérieur pour chacun
        pairs = PAIRINGS[year % 3]
        for x, y in pairs:
            for i, a in enumerate(divs[x]):
                for j, b in enumerate(divs[y]):
                    games.append((a, b, "Intra Conference") if (i + j + year) % 2 == 0 else (b, a, "Intra Conference"))
        # même rang dans les deux autres divisions : le graphe des divisions restantes est un cycle de 4, orienté en cercle
        paired = {d: o for x, y in pairs for d, o in ((x, y), (y, x))}
        rest = [(d, o) for d in range(4) for o in range(4) if d < o and paired[d] != o]
        cycle = [rest[0][0]]
        while len(cycle) < 4:
            cur = cycle[-1]
            nxt = next(o for (a, b) in rest for o in ((b,) if a == cur else (a,) if b == cur else ()) if o not in cycle)
            cycle.append(nxt)
        if year % 2:
            cycle.reverse()
        for k in range(4):
            d, o = cycle[k], cycle[(k + 1) % 4]
            for r in range(4):
                games.append((divs[d][r], divs[o][r], "Same Rank"))
    # autre conférence : une division, puis le 17e match contre une autre division de même rang
    (c1, d1), (c2, d2) = sorted(conferences.items())
    for i in range(4):
        j = (i + year) % 4
        for a in range(4):
            for b in range(4):
                games.append((d1[i][a], d2[j][b], "Extra Conference") if (a + b + i + year) % 2 == 0 else (d2[j][b], d1[i][a], "Extra Conference"))
        j17 = (i + year + 1) % 4
        for r in range(4):
            a, b = d1[i][r], d2[j17][r]
            games.append((a, b, "Extra Conference") if year % 2 == 0 else (b, a, "Extra Conference"))
    return games


def _final_week(games, teams, rng):
    """Indices des 16 matchs de division de la dernière semaine : dans chaque division, deux équipes se rencontrent, puis les deux autres."""
    chosen = []
    for _, g in teams.groupby("Division"):
        members = list(g["Team"])
        rng.shuffle(members)
        for a, b in ((members[0], members[1]), (members[2], members[3])):
            options = [i for i, (h, w, k) in enumerate(games) if k == "Division" and {h, w} == {a, b}]
            chosen.append(rng.choice(options))
    return chosen


def assign_weeks(games, teams, rng, attempts=400):
    """
    Répartit les matchs sur 18 semaines : chaque équipe joue une fois par semaine sauf sa semaine de repos, la dernière
    semaine est faite de matchs de division, deux équipes ne se rejouent pas deux semaines de suite.
    Semaine par semaine : couplage parfait des équipes actives parmi les matchs restants (tirage aléatoire, relance en cas d'impasse).
    """
    import networkx as nx
    names = list(teams["Team"])
    for _ in range(attempts):
        order = names[:]
        rng.shuffle(order)
        bye = {t: BYE_WEEKS[i // 4] for i, t in enumerate(order)}          # 4 équipes au repos par semaine de 5 à 12
        remaining = list(range(len(games)))
        week_of = {}
        last = {}
        ok = True
        for idx in _final_week(games, teams, rng):                         # dernière semaine : un match de division par équipe
            week_of[idx] = WEEKS
            remaining.remove(idx)
            last[(games[idx][0], games[idx][1])] = WEEKS
        for week in range(1, WEEKS):
            active = {t for t in names if bye[t] != week}
            for _try in range(30):
                g = nx.Graph()
                g.add_nodes_from(active)
                for idx in remaining:
                    h, a, kind = games[idx]
                    if h in active and a in active and last.get((h, a)) not in (week - 1, week + 1) and last.get((a, h)) not in (week - 1, week + 1):     # week + 1 : la dernière semaine est fixée d'avance
                        w = rng.random()
                        if g.has_edge(h, a):
                            if w > g[h][a]["weight"]:
                                g[h][a].update(weight=w, idx=idx)
                        else:
                            g.add_edge(h, a, weight=w, idx=idx)
                match = nx.max_weight_matching(g, maxcardinality=True)
                if len(match) * 2 == len(active):
                    break
            else:
                ok = False
                break
            for h, a in match:
                idx = g[h][a]["idx"]
                week_of[idx] = week
                remaining.remove(idx)
                last[(games[idx][0], games[idx][1])] = week
        if ok and not remaining:
            return week_of
    raise RuntimeError("Unable to generate a valid schedule.")


def main(year):
    

# Method 1: Create folder or empty if exists
    folder_path = "Games/" + str(year)
    folder_path2 = "Games/" + str(year) + "/GameLogs"
    safe_remove_folder(folder_path)
    os.makedirs(folder_path2, exist_ok=True)
    # Chargement des données
    team_df = pd.read_csv("Teams/team_info.csv", sep=";")
    import random
    rng = random.Random(int(year) * 7919)                       # même calendrier pour une même année
    games = build_matchups(team_df, int(year))
    week_of = assign_weeks(games, team_df, rng)
    rows = sorted(((week_of[i], h, a, kind) for i, (h, a, kind) in enumerate(games)), key=lambda r: r[0])
    schedule = pd.DataFrame([[n, w, h, a, kind] for n, (w, h, a, kind) in enumerate(rows)],
                            columns=["GameId", "Week", "Home", "Away", "Type"])

    # --- Sauvegarde
    schedule.to_csv(f"Games/{year}/schedule.csv", index=False)
    print(f"Schedule {year} generated with {len(schedule)} matchs.")
    return schedule


if __name__ == "__main__":
    main(2015)
