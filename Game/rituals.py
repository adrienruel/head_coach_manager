"""
Rituels de l'équipe (Specs/spec_personnages_vivants.md, section 14), une fois par an chacun :

  L'arrivée des rookies      après la draft : ce que les anciens leur réservent
  Le vote des capitaines     début de saison : l'équipe vote, vous respectez le vote ou non
  Le dernier tour de piste   dernier match à domicile : un vétéran qui n'en jouera peut-être plus ici

Tout passe par la file des moments (Game/moments.py). Réservé à celui qui dirige l'équipe (mode Coach, GM + Coach, Carrière en head coach). Se désactive : save["rituals"] = False.
"""
import pandas as pd

from Game import memories, moments, tradeoffs
from Game.special_skills import _u

VETERAN = {"QB": 37, "K": 38, "P": 38, "RB": 31}          # âge à partir duquel un match peut être le dernier (33 pour les autres postes)
VETERAN_AGE, VETERAN_YEARS = 33, 3
SNUBBED = -9.0                                            # moral d'un élu dont vous refusez le brassard


def enabled(save):
    from Game import delegation, special_skills
    return not delegation.is_delegated(save, "media") and bool(save.get("rituals", True)) and "hc" in special_skills.roles(save)


def _mine(save):
    """Votre effectif, avec expérience, leadership et sensibilité."""
    from Game import chemistry
    from Game.season import _roster_players
    f = chemistry._frame(_roster_players(save), pd.read_csv("Players/all_players_ratings.csv"))
    return f[f["team_name"] == save["team"]].copy()


def _opt(tone, text, fx, line, *tell):
    """`tell` : ce qu'on voit avant de choisir, « + » ou « - » devant. Comme en salle de presse, chaque choix a un prix."""
    return {"tone": tone, "text": text, "fx": fx, "line": line, "hints": [{"text": t[1:].strip(), "good": t[0] == "+", "big": False} for t in tell] or tradeoffs.hints(tone, fx)}


def _push(save, key, title, place, text, options, until, neutral):
    """`neutral` : (texte, {}, réaction) de la réponse sans effet, toujours en dernier."""
    return moments.push(save, {"id": f"ritual-{save['year']}-{key}", "kind": "ritual", "title": title, "place": place, "until": until, "steps": [{"by": "", "text": text, "options": [*options, _opt(tradeoffs.NEUTRAL, *neutral)]}]})


# ---------------------------------------------------------------- arrivée des rookies
def on_rookies(save, picks):
    """Après la draft : les rookies sont là, et les anciens ont une idée."""
    if not enabled(save):
        return False
    new = {str(p["player_id"]) for p in picks if p["team"] == save["team"]}
    f = _mine(save)
    f["player_id"] = f["player_id"].astype(str)
    kids, vets = f[f["player_id"].isin(new)], f[(f["exp"] >= 5) & ~f["player_id"].isin(new)]
    if len(kids) < 3 or vets.empty:
        return False
    first = memories.nice(kids.sort_values("grade", ascending=False).iloc[0]["name"])
    shy = kids.sort_values("sens", ascending=False).iloc[0]
    boss = memories.nice(vets.sort_values("leadership", ascending=False).iloc[0]["name"])
    k, v = kids["player_id"].tolist(), vets["player_id"].tolist()
    text = f"{len(kids)} rookies walk into the building. {boss} is waiting for them by the door, with a list and a smile that promises nothing good. He looks at you first."
    return _push(save, "rookies", "The new kids", "Rookie camp", text, [
        _opt("show", "Talent show. Everybody sings, everybody suffers.", {"players": {**{p: 1.5 for p in k + v}, str(shy["player_id"]): -7.0}, "chem": 2.5},
             f"{first} sings a ballad with his eyes closed. By the second verse the room is singing with him. {memories.nice(shy['name'])} would have paid not to go up there.", "+Cohesion up", "+Everybody a little happier", "-Hard on the shy ones"),
        _opt("dinner", "The rookies buy dinner. Tradition is tradition.", {"players": {**{p: 4.0 for p in v}, **{p: -3.0 for p in k}}, "chem": 0.5},
             f"{boss} orders for the whole table, twice. {first} looks at the bill, then at his contract, then at the bill.", "+Veterans happy", "-Rookies pay for it"),
        _opt("mentor", "Each rookie gets a veteran. He carries nothing but his playbook.", {"players": {**{p: 5.0 for p in k}, **{p: -1.5 for p in v}}, "chem": 1.0},
             f"{boss} folds the list and puts it away. \"Fine. {first} is with me.\" You will never know what was on that list.", "+Rookies happy", "+Cohesion up", "-Veterans lose their fun"),
        _opt("work", "No show, no dinner. Meetings at seven.", {"players": {p: -1.5 for p in k + v}, "owner": 0.8, "learn": 0.25}, "At seven, everybody is there. Nobody has learned anybody's name.", "+Camp practices pay off more", "+Owner up", "-Everybody a little colder"),
    ], "phase", ("Your list, your building. I was never here.", {}, f"{boss} shrugs and puts the list in his pocket. The day goes on."))


# ---------------------------------------------------------------- vote des capitaines
def votes(save, f):
    """L'équipe vote : le leadership compte, l'ancienneté aussi, et un peu l'humeur du jour. Les trois élus, du mieux élu au moins bien."""
    score = {r.player_id: r.leadership + 1.2 * min(float(r.exp), 10.0) + (4.0 if r.starter else -14.0) + 9.0 * (_u("captain", save["year"], r.player_id) - 0.5) for r in f.itertuples()}
    return sorted(score, key=lambda p: -score[p])[:3]


def on_season_start(save):
    if not enabled(save):
        return False
    from Game import chemistry
    f = _mine(save)
    f["player_id"] = f["player_id"].astype(str)
    if len(f) < 10:
        return False
    names = {r.player_id: f"{memories.nice(r.name)} ({r.position})" for r in f.itertuples()}
    chosen = votes(save, f)
    now = [str(p) for p in chemistry.captains(save, save["team"], f)]
    out = [p for p in chosen if p not in now]
    listed = lambda ids: ", ".join(names[p] for p in ids[:-1]) + (" and " if len(ids) > 1 else "") + names[ids[-1]]      # noqa: E731
    text = f"The players voted for their captains, on folded pieces of paper, in {memories.nice(f[f['player_id'] == chosen[0]].iloc[0]['name'])}'s helmet. The names: {listed(chosen)}."
    if out:
        text += f" You had {listed(now)} in mind."
    options = [_opt("accept", "It is their team. Sew the letters on.", {"captains": chosen, "players": {**{p: 4.0 for p in chosen}, **{p: -5.0 for p in now if p not in chosen}}, "chem": 2.0},
                    "The three of them walk out together to the first practice. Nobody had asked them to.", "+Cohesion up", *(["-Your own choice is passed over", "-You do not pick the leaders"] if out else ["-The others wanted to hear why"]))]
    if out:
        options.append(_opt("overrule", f"Thank them, and name {listed([p for p in now if p not in chosen])} anyway.", {"captains": now, "players": {**{p: 6.0 for p in now if p not in chosen}, **{p: SNUBBED for p in out}}, "morale": -0.8, "chem": -1.5, "owner": 0.8},
                            f"{memories.nice(f[f['player_id'] == out[0]].iloc[0]['name'])} finds the folded papers in a bin. He keeps one.", "+The leaders you want", "+Owner up", "-The players feel ignored", "-Cohesion down"))
    else:
        options.append(_opt("speech", "Accept, and tell each of them why he was chosen.", {"captains": chosen, "players": {p: 8.0 for p in chosen}, "morale": -0.4, "chem": 1.0}, "You had not planned to speak for that long. A few players looked at the clock, and at who was not named.", "+Your captains will remember it", "-The others notice who was not named"))
    return _push(save, "captains", "The vote", "Team meeting room", text, options, "week", ("Thank them, and leave the letters as they are for now.", {}, "The helmet goes back to its owner. Nothing changes, and nobody asks."))


# ---------------------------------------------------------------- dernier tour de piste
def _years_here(save):
    from Game import career_stats
    t = career_stats.season_table()
    t = t[t["team"] == save["team"]] if len(t) else t
    return t.groupby(t["player_id"].astype(str))["year"].nunique().to_dict() if len(t) else {}


def last_home_week(save):
    from Game import gameweek
    s = gameweek._sched(save["year"])
    s = s[s["Home"] == save["team"]] if s is not None else None
    return int(s["Week"].max()) if s is not None and len(s) else None


def on_week(save, week):
    """Avant le dernier match à domicile : un vétéran qui a compté ici, et qui n'y rejouera peut-être plus."""
    if not enabled(save) or last_home_week(save) != int(week) + 1:
        return False
    f, here = _mine(save), _years_here(save)
    f["player_id"] = f["player_id"].astype(str)
    old = f[[int(r.age) >= VETERAN.get(r.position, VETERAN_AGE) and here.get(r.player_id, 0) >= VETERAN_YEARS for r in f.itertuples()]]
    done = set(save.get("ovations") or [])
    old = old[~old["player_id"].isin(done)]
    if old.empty:
        return False
    r = old.assign(w=old["player_id"].map(here) * 3 + old["grade"] / 10).sort_values("w", ascending=False).iloc[0]
    pid, name = str(r["player_id"]), memories.nice(r["name"])
    last = name.split()[-1]
    save["ovations"] = [*done, pid][-40:]
    note = {"kind": "ovation", "key": pid, "intensity": 56, "headline": f"A last walk for {name}", "detail": f"Introduced last at home, alone, after all these years with the {save['team']}. The stadium stood up before the announcer had finished his name.",
            "people": [memories._player({"id": pid, "name": r["name"], "position": r["position"]}, save["team"], "good", "The whole stadium stood up for him")]}
    return _push(save, "veteran", "Maybe the last one", "Your office", f"{name} is {int(r['age'])}, and he was here before most of this team. Nobody has said the word retirement, but he has asked for more tickets than usual for Sunday, and his parents are flying in.", [
        _opt("walk", f"Introduce {last} last, alone. Let the stadium do the rest.", {"players": {pid: 12.0}, "pop": 1.2, "owner": -0.5, "learn": -0.15, "memory": note}, f"The noise starts before his name. {last} looks at the ground all the way to midfield, and it is not to check the grass.", "+He will never forget it", "+Fans up", "-A week of rehearsal and phone calls: practices pay off less", "-Owner down"),
        _opt("captain", f"Give {last} the coin toss, and say nothing to the press.", {"players": {pid: 7.0}, "morale": 0.6, "pop": -0.4}, "He calls heads. He always calls heads. He keeps the coin.", "+He is touched", "+Locker room up", "-The fans find out too late"),
        _opt("quiet", "It is a game like the others. Treat it like one.", {"players": {pid: -5.0}, "owner": 0.6, "learn": 0.10}, f"{last} says he prefers it that way. His parents had a sign.", "+Everybody works on the game", "+Owner up", "-He expected more"),
    ], "week", ("Leave it to the stadium crew.", {}, "They do what they do every week. It is a good crew."))
