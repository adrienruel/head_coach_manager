"""
Les demandes de temps de jeu, en dialogue (Specs/spec_personnages_vivants.md, section 14). Les règles restent celles de Game/chemistry.py : promettre, refuser. S'y ajoute une troisième réponse,
« Go and earn it », qui dépend de l'homme : un bourreau de travail aime ça, un écorché vif non.
La phrase vient de ce qu'on sait de lui (réputation publique, Game/personas.py), jamais d'un trait caché ; l'effet, lui, suit le vrai caractère.
"""
from Game.special_skills import _u

OPENING = {
    "troubled": ["He did not knock. \"So I stand on the sideline now? Tell me to my face.\"", "\"I kept my mouth shut for weeks. I am done with that.\""],
    "worker": ["He is there at six in the morning, notebook open. \"What do I have to fix to get on the field?\"", "\"I am not complaining, coach. I just want to know what is missing.\""],
    "leader": ["He closes the door behind him. \"The guys ask me why I am not playing. I would like to have an answer.\"", "\"I can help this team more than I am helping it now. You know that.\""],
    "mercenary": ["\"My agent asked me for my numbers this week. It was a short call.\"", "\"I have a contract to earn, coach. I cannot earn it from the bench.\""],
    "thin": ["He sits down, says nothing, then says it all at once. \"Did I do something wrong?\"", "\"I saw the depth chart. I would rather have heard it from you.\""],
    "loyal": ["\"I turned down other teams to stay here. I did not picture it from this side of the line.\"", "\"You know I am not going anywhere. That is why I am asking you, and nobody else.\""],
    "": ["\"Coach, do you have a minute? I think I should be playing more.\"", "\"I play better than this. I need the snaps to show it.\"", "He looks at the depth chart on your wall. \"Is that final?\""],
}
ANSWERS = {
    "promise": {"": ["He shakes your hand a second longer than usual. He will be counting.", "\"Thank you, coach.\" He is already on his phone when he leaves."], "mercenary": ["\"Good. I will tell my agent.\" He means it."],
                "thin": ["He breathes out. You had not noticed that he was holding it."]},
    "refuse": {"": ["He nods, and does not say goodbye.", "\"Understood.\" It is the kind of word that means something else."], "troubled": ["The door slams. The whole hallway knows."], "worker": ["\"Alright.\" He goes back to the weight room."]},
    "later": {"": ["\"You will think about it,\" he repeats. He knows where your office is.", "He nods. You both look at the clock."]},
    "earn_good": ["He almost smiles. \"That is all I wanted to hear.\"", "\"Tomorrow, six o'clock,\" he says. He will be there at five."],
    "earn_flat": ["He shrugs. \"I thought I had.\"", "He looks at you for a while. \"Fine.\""],
    "earn_bad": ["\"Earn it? With what, the warm-ups?\" He leaves the door open behind him.", "His face closes. That was the wrong sentence for him."],
}
EARN = {"good": 4.0, "flat": -1.5, "bad": -8.0}
DRIVEN, SENSITIVE = 70.0, 62.0


def _kind(player_id):
    from Game import personas
    known = [t["id"] for t in personas.tags_of(str(player_id), 6)]
    group = {"relapsed": "troubled"}
    return next((group.get(k, k) for k in known if group.get(k, k) in OPENING), "")


def _pick(options, *seed):
    return options[int(_u("scene", *seed) * len(options)) % len(options)]


def opening(save, r):
    """Ce qu'il dit en entrant dans votre bureau."""
    return _pick(OPENING[_kind(r["player_id"])], r["player_id"], r.get("week"))


def earn(player_id):
    """« Gagne ta place » : l'effet suit son vrai caractère. Retourne (cas, moral)."""
    from Game.special_skills import _person, _traits
    t = _traits(player_id, _person(player_id))
    case = "good" if t["drive"] >= DRIVEN and t["sens"] < SENSITIVE + 12 else "bad" if t["sens"] >= SENSITIVE else "flat"
    return case, EARN[case]


def reply(player_id, answer, case=""):
    if answer == "earn":
        return _pick(ANSWERS[f"earn_{case}"], player_id, "earn")
    d = ANSWERS[answer]
    return _pick(d.get(_kind(player_id)) or d[""], player_id, answer)
