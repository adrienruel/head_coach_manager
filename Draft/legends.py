"""
Prospects emblématiques (Specs/spec_personnages_vivants.md, section 5) : 305 fiches écrites à l'avance, qui arrivent au compte-gouttes dans les drafts.

  Draft/legends.csv            fiches figées, fichier du jeu modifiable à la main (jamais repris ni écrasé par un preset)
  Draft/legends_seen.csv       état de la partie : qui est déjà apparu, dans quelle draft, sous quel player_id
  Players/hidden_traits.csv    état de la partie : traits cachés tirés dans les fourchettes de la fiche (lu par FootballEngine/knowledge.py)

Chaque draft en reçoit 2 à 5 (3 en moyenne). Chacun prend la place d'un des meilleurs prospects générés à son poste, le plus proche de son niveau : la
classe garde sa taille et sa force. Colonnes d'histoire : `arc` (fil de sa carrière, Game/story_texts.py), `story` (son passé), `thread` (l'objet qui le suit), `witness` (la personne qui compte) ; Game/stories.py en fait des chapitres.
Rien n'est garanti ensuite : écart de potentiel caché, drive, coaching et chance jouent comme pour les autres.
`python -m Draft.legends` contrôle les fiches après une modification à la main.
"""
import os

import numpy as np
import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
SEEN_PATH = "Draft/legends_seen.csv"
TRAITS_PATH = "Players/hidden_traits.csv"
SEEN_COLUMNS = ["legend_id", "draft_year", "player_id"]
TRAITS = ("drive", "consistency", "clutch", "loyalty", "leadership", "character")
TRAIT_COLUMNS = ["player_id", "consistency", "clutch", "loyalty", "leadership", "character"]     # le drive est déjà une colonne des joueurs
COUNT_SHARE = {2: 0.35, 3: 0.40, 4: 0.15, 5: 0.10}       # nombre par draft : 3 en moyenne
LINK_TOGETHER = 0.7                                      # un personnage lié (rival, frère, coéquipier) arrive souvent dans la même draft
REPLACE_AMONG = 5                                        # le prospect remplacé est l'un des 5 meilleurs de son poste (3 pour K et P)
LINK_TEXT = {"rival": "Rival", "brother": "Brother", "teammate": "College teammate"}
_CARDS = {"key": None, "df": None}


def enabled(save=None) -> bool:
    """Réglage de la partie (Season > Game engine) ; LEGENDS=off les coupe partout (simulations de calibrage, création d'une ligue de départ)."""
    return os.environ.get("LEGENDS", "").lower() != "off" and bool((save or {}).get("legends", True))


# ----------------------------------------------------------------------------- lecture
def _path():
    return "Draft/legends.csv" if os.path.exists("Draft/legends.csv") else os.path.join(_HERE, "legends.csv")      # dossier de travail temporaire : fiches du jeu


def cards():
    """Fiches indexées par legend_id (vide si le fichier manque)."""
    path = _path()
    if not os.path.exists(path):
        return pd.DataFrame()
    key = (path, os.path.getmtime(path))
    if _CARDS["key"] != key:
        df = pd.read_csv(path)
        for c in ("nickname", "link", "hook", "signature", "flaw", "arc", "thread", "witness", "story"):
            df[c] = df[c].fillna("").astype(str)
        _CARDS.update(key=key, df=df.set_index("legend_id", drop=False))
    return _CARDS["df"]


def full_name(card):
    """Même format que les noms générés : « NOM  Prénom »."""
    return f"{str(card['last']).upper()}  {card['first']}"


def names():
    """Noms réservés : le générateur de noms ne les donne jamais."""
    return {full_name(c) for c in cards().to_dict("records")}


def seen():
    if not os.path.exists(SEEN_PATH):
        return pd.DataFrame(columns=SEEN_COLUMNS)
    return pd.read_csv(SEEN_PATH, dtype={"legend_id": str, "player_id": str}).dropna(subset=["legend_id"])


def card_of(player_id):
    """Fiche du personnage qui porte ce player_id, ou None."""
    s = seen()
    hit = s[s["player_id"] == str(player_id)]
    if hit.empty or hit.iloc[-1]["legend_id"] not in cards().index:
        return None
    return cards().loc[hit.iloc[-1]["legend_id"]]


# ----------------------------------------------------------------------------- arrivée dans une classe
def _known_names():
    """Noms déjà portés dans la partie : un personnage homonyme d'un joueur attend une autre draft."""
    out = set()
    for path in ("Players/all_players_ratings.csv", "Players/archived_players.csv", "Players/retired_players.csv", "Coaches/coaches.csv", "Teams/gms.csv"):
        if os.path.exists(path):
            df = pd.read_csv(path, usecols=lambda c: c in ("name", "Name", "coach_name", "gm_name"))
            for c in df.columns:
                out |= set(df[c].dropna().astype(str))
    return out


def draw(rng=None):
    """Tire les personnages de la prochaine draft parmi ceux jamais apparus : 2 à 5, un seul par poste sauf s'ils sont liés."""
    rng = rng or np.random.default_rng()
    pool = cards()
    if pool.empty:
        return []
    known = _known_names()
    gone = set(seen()["legend_id"])
    free = [i for i in pool.index if i not in gone and full_name(pool.loc[i]) not in known]
    target = int(rng.choice(list(COUNT_SHARE), p=list(COUNT_SHARE.values())))
    chosen = []
    for i in rng.permutation(np.array(free, dtype=object)):
        if len(chosen) >= target:
            break
        if i in chosen or pool.loc[i, "position"] in {pool.loc[j, "position"] for j in chosen}:
            continue
        chosen.append(i)
        other = pool.loc[i, "link"].partition(":")[2]
        if other in free and other not in chosen and len(chosen) < max(COUNT_SHARE) and rng.random() < LINK_TOGETHER:
            chosen.append(other)
    return chosen


def insert(df, ids, attributes, rng=None):
    """
    Met les personnages `ids` à la place de prospects de la classe `df` (mêmes lignes, même taille). Retourne (classe, {ligne: legend_id}).
    Remplacé : parmi les meilleurs du poste, celui dont la note est la plus proche de celle du personnage.
    """
    from Players.players_progression import _weights_by_position, compute_grades
    rng = rng or np.random.default_rng()
    weights = _weights_by_position(pd.read_csv("Players/Players_weights.csv", sep=";"))
    df, rows = df.copy(), {}
    for i in ids:
        card = cards().loc[i]
        new = {a: float(card[a]) for a in attributes if a in card.index and a in df.columns}
        grade = float(np.asarray(compute_grades(pd.DataFrame([{**{a: 10.0 for a in attributes}, **new, "position": card["position"]}]), weights))[0])
        same = df[(df["position"] == card["position"]) & ~df.index.isin(list(rows))]
        top = same["grade"].astype(float).nlargest(3 if card["position"] in ("K", "P") else REPLACE_AMONG)
        if top.empty:
            continue
        row = (top - grade).abs().idxmin()
        for a, v in new.items():
            df[a] = df[a].astype(float)
            df.loc[row, a] = v
        df["grade"] = df["grade"].astype(float)
        df.loc[row, ["name", "type", "grade", "age"]] = [full_name(card), card["type"], grade, int(card["age"])]
        df["drive"] = df["drive"].astype(float)
        df.loc[row, "drive"] = round(float(rng.uniform(card["drive_min"], card["drive_max"])), 1)
        rows[row] = i
    df["age"] = df["age"].astype(int)
    return df, rows


def set_colleges(df, rows):
    """Université de la fiche ; la production garde sa chance et change seulement de contexte universitaire."""
    from Draft.colleges import context_effect, load_colleges
    colleges = load_colleges()
    for row, i in rows.items():
        before, after = context_effect(colleges, [df.loc[row, "college"], cards().loc[i, "college"]])
        df.loc[row, "college"] = cards().loc[i, "college"]
        df.loc[row, "production"] = round(float(np.clip(df.loc[row, "production"] + after - before, 0, 100)), 1)
    return df


def register(df, rows, draft_year, rng=None):
    """
    Une fois les player_id attribués : note l'apparition et écrit les traits cachés tirés dans les fourchettes de la fiche. Un identifiant de cette classe
    a pu servir à un prospect jamais signé d'une ancienne classe : ses vieilles traces sont effacées.
    """
    rng = rng or np.random.default_rng()
    fresh = set(df["player_id"].astype(str))
    s = seen()
    s.loc[s["player_id"].isin(fresh), "player_id"] = None
    new = [{"legend_id": i, "draft_year": int(draft_year), "player_id": str(df.loc[row, "player_id"])} for row, i in rows.items()]
    if len(s) or new:
        pd.concat([s, pd.DataFrame(new, columns=SEEN_COLUMNS)], ignore_index=True)[SEEN_COLUMNS].to_csv(SEEN_PATH, index=False)
    old = pd.read_csv(TRAITS_PATH, dtype={"player_id": str}) if os.path.exists(TRAITS_PATH) else pd.DataFrame(columns=TRAIT_COLUMNS)
    old = old[~old["player_id"].isin(fresh)]
    traits = []
    for row, i in rows.items():
        c = cards().loc[i]
        t = {k: round(float(rng.uniform(c[f"{k}_min"], c[f"{k}_max"])), 1) for k in TRAIT_COLUMNS[1:-1]}
        lo, hi = int(c["character_min"]), int(c["character_max"])
        t["character"] = lo if rng.random() < 0.7 else hi                       # le plus souvent la borne basse : le pire caractère reste rare
        traits.append({"player_id": str(df.loc[row, "player_id"]), **t})
    if len(old) or traits:
        pd.concat([old, pd.DataFrame(traits, columns=TRAIT_COLUMNS)], ignore_index=True).to_csv(TRAITS_PATH, index=False)
        from FootballEngine import knowledge
        knowledge.forget_fixed_traits()


def potential_floors(player_ids):
    """Potentiel plancher de chaque prospect (0 = aucun), aligné sur `player_ids`."""
    s = seen().dropna(subset=["player_id"])
    pool = cards()
    floors = {p: float(pool.loc[i, "potential_floor"]) for p, i in zip(s["player_id"], s["legend_id"]) if i in pool.index}
    return np.array([floors.get(str(p), 0.0) for p in player_ids])


# ----------------------------------------------------------------------------- ce que tout le monde sait (aucun chiffre, aucun trait caché)
def public(player_id):
    """Histoire publique du personnage : surnom, accroche, passé et lien. None pour un joueur ordinaire."""
    card = card_of(player_id)
    if card is None:
        return None
    out = {"nickname": card["nickname"] or None, "hook": card["hook"], "past": card["story"], "link": None}
    kind, _, other = card["link"].partition(":")
    if other in cards().index:
        o = cards().loc[other]
        s = seen()
        hit = s[s["legend_id"] == other]
        pid = None if hit.empty or pd.isna(hit.iloc[-1]["player_id"]) else hit.iloc[-1]["player_id"]
        out["link"] = {"kind": LINK_TEXT.get(kind, kind.capitalize()), "name": f"{o['first']} {o['last']}", "position": o["position"], "college": o["college"], "player_id": pid}
    return out


def public_class(player_ids):
    """{player_id: histoire publique} pour les personnages présents parmi `player_ids`."""
    here = set(map(str, player_ids))
    return {p: public(p) for p in seen()["player_id"].dropna() if p in here}


# ----------------------------------------------------------------------------- contrôle des fiches
def problems():
    """Liste des erreurs des fiches (vide = tout va bien) : à relancer après une modification à la main."""
    from Draft.colleges import REAL_COLLEGES
    from Draft.generate_prospects import pool as class_pool
    from Game.story_texts import ARCS
    att = pd.read_csv("Players/attribute_cat.csv", sep=";")["Attribute"].tolist()
    df, out = pd.read_csv(_path()), []
    for col in ("legend_id",):
        out += [f"{v} : identifiant en double" for v in df[col][df[col].duplicated()]]
    full = [full_name(c) for c in df.to_dict("records")]
    out += [f"{n} : nom en double" for n in {n for n in full if full.count(n) > 1}]
    by_id = df.fillna("").set_index("legend_id")
    for i, c in by_id.iterrows():
        if c["college"] not in REAL_COLLEGES:
            out.append(f"{i} : université inconnue ({c['college']})")
        if c["position"] not in class_pool.BASE_COUNTS:
            out.append(f"{i} : poste inconnu ({c['position']})")
        if not 90 <= float(c["potential_floor"]) <= 97:
            out.append(f"{i} : potentiel plancher hors de 90-97")
        out += [f"{i} : {k} vide" for k in ("hook", "story", "thread", "witness") if not str(c[k]).strip()]
        if c["arc"] not in ARCS or c["arc"] == "heir":
            out.append(f"{i} : fil d'histoire inconnu ({c['arc']})")
        if "\u2014" in "".join(map(str, c.values)):
            out.append(f"{i} : tiret long dans un texte")
        out += [f"{i} : fourchette {t} à l'envers" for t in TRAITS if float(c[f"{t}_min"]) > float(c[f"{t}_max"])]
        out += [f"{i} : {a} hors de 10-99" for a in att if a in by_id.columns and not 10 <= float(c[a]) <= 99]
        kind, _, other = str(c["link"]).partition(":")
        if other:
            if kind not in LINK_TEXT or other not in by_id.index:
                out.append(f"{i} : lien inconnu ({c['link']})")
            elif by_id.loc[other, "link"] != f"{kind}:{i}":
                out.append(f"{i} : le lien avec {other} n'est pas réciproque")
            elif kind == "teammate" and by_id.loc[other, "college"] != c["college"]:
                out.append(f"{i} : coéquipier de {other} dans une autre université")
    return out


if __name__ == "__main__":
    found = problems()
    print("\n".join(found) if found else f"{len(cards())} fiches, aucune erreur.")
