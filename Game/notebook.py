"""
Le carnet du coach : des notes écrites au coaches meeting ou devant le rapport de scouting, relues pendant le match. Une note peut viser un moment (« 3rd and long ») et un côté du
ballon : le match la ressort toute seule quand ce moment arrive. Le carnet d'un adversaire se retrouve la fois suivante.

État : save["notebook"] = {adversaire: {"notes": [{"id", "text", "side", "when"}], "at": "année|semaine de la dernière note"}}
"""
from Game.core import write_save

MAX_NOTES, MAX_TEXT, MAX_TEAMS = 30, 240, 32
SIDES = {"": "Any time", "offense": "We have the ball", "defense": "They have the ball"}
WHEN = {"": "Any situation", "first_ten": "1st and 10", "second_long": "2nd and long", "third_short": "3rd and short", "third_long": "3rd and long", "red_zone": "Red zone",
        "backed_up": "Backed up", "two_minute": "2-minute drill", "ahead": "We are ahead", "behind": "We are behind"}


def _opponent(save, team=None):
    if team:
        return str(team)
    from Game import gameweek
    g = gameweek.upcoming_game(save) if save.get("phase") in ("season", "preseason") else None
    return g["opponent"] if g else None


def view(save, team=None):
    opp = _opponent(save, team)
    book = (save.get("notebook") or {}).get(opp) or {}
    return {"opponent": opp, "notes": book.get("notes") or [], "at": book.get("at", ""), "sides": SIDES, "when": WHEN, "max": MAX_NOTES}


def _book(save, team):
    opp = _opponent(save, team)
    if not opp:
        raise ValueError("No opponent to prepare for this week.")
    books = save.setdefault("notebook", {})
    b = books.pop(opp, None) or {"notes": []}
    books[opp] = b                                                         # le dernier carnet ouvert passe en fin de liste : les plus vieux partent les premiers
    for old in list(books)[:-MAX_TEAMS]:
        del books[old]
    b["at"] = f"{save.get('year')}, week {int(save.get('week') or 0) + 1}"
    return b


def put(save, body):
    """Ajoute une note, ou modifie celle dont l'identifiant est donné."""
    text = " ".join(str(body.get("text") or "").split())[:MAX_TEXT]
    side, when = body.get("side") or "", body.get("when") or ""
    if not text:
        raise ValueError("The note is empty.")
    if side not in SIDES or when not in WHEN:
        raise ValueError("Unknown moment.")
    b = _book(save, body.get("team"))
    note = next((n for n in b["notes"] if n["id"] == body.get("id")), None)
    if note is None:
        if len(b["notes"]) >= MAX_NOTES:
            raise ValueError(f"A notebook holds {MAX_NOTES} notes: a coach has to be able to read it during the game.")
        note = {"id": max([n["id"] for n in b["notes"]] + [0]) + 1}
        b["notes"].append(note)
    note.update(text=text, side=side, when=when)
    write_save(save)
    return view(save, body.get("team"))


def drop(save, body):
    b = _book(save, body.get("team"))
    b["notes"] = [n for n in b["notes"] if n["id"] != body.get("id")]
    write_save(save)
    return view(save, body.get("team"))
