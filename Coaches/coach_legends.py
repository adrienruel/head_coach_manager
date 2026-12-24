"""
Coachs emblématiques (Specs/spec_personnages_vivants.md, section 5.6) : dix fiches écrites à l'avance, qui arrivent une par une sur le marché des coachs.

  Coaches/coach_legends.csv        fiches figées, fichier du jeu modifiable à la main (jamais repris ni écrasé par un preset)
  Coaches/coach_legends_seen.csv   état de la partie : qui est arrivé, quelle année, sous quel coach_id

Chacun prend la place d'un coach généré du même côté du ballon. Rien n'est garanti ensuite : un peu de hasard sur ses attributs, puis il progresse, change
d'équipe et se fait renvoyer comme un autre. Même réglage que les prospects emblématiques (Draft/legends.py : Season > Settings, ou LEGENDS=off).
`python -m Coaches.coach_legends` contrôle les fiches après une modification à la main.
"""
import os

import numpy as np
import pandas as pd

from Coaches import coach_model as M

_HERE = os.path.dirname(os.path.abspath(__file__))
SEEN_PATH = "Coaches/coach_legends_seen.csv"
SEEN_COLUMNS = ["coach_key", "year", "coach_id"]
CHANCE, LONG_WAIT = 0.45, 3                              # chance d'en voir arriver un chaque année ; après tant d'années sans personne, c'est sûr
NOISE = 3.0                                              # écart-type du hasard sur chaque attribut à l'arrivée
NEUTRAL_TEMPER = 40.0
LINKS = {"rival": "rival", "mentor": "pupil", "pupil": "mentor"}
_CARDS = {"key": None, "df": None}


# ---------------------------------------------------------------- fiches
def _path():
    return "Coaches/coach_legends.csv" if os.path.exists("Coaches/coach_legends.csv") else os.path.join(_HERE, "coach_legends.csv")


def cards():
    path = _path()
    if not os.path.exists(path):
        return pd.DataFrame()
    key = (path, os.path.getmtime(path))
    if _CARDS["key"] != key:
        df = pd.read_csv(path)
        for c in ("nickname", "secondary", "skill", "link", "hook", "signature", "flaw"):
            df[c] = df[c].fillna("").astype(str)
        _CARDS.update(key=key, df=df.set_index("coach_key", drop=False))
    return _CARDS["df"]


def full_name(card):
    return f"{str(card['last']).upper()}  {card['first']}"


def names():
    """Noms réservés : aucun autre coach généré ne les porte."""
    return {full_name(c) for c in cards().to_dict("records")}


def seen():
    if not os.path.exists(SEEN_PATH):
        return pd.DataFrame(columns=SEEN_COLUMNS)
    return pd.read_csv(SEEN_PATH, dtype={"coach_key": str, "coach_id": str})


def card_of(coach_id):
    s = seen()
    hit = s[s["coach_id"] == str(coach_id)]
    return cards().loc[hit.iloc[-1]["coach_key"]] if len(hit) and hit.iloc[-1]["coach_key"] in cards().index else None


# ---------------------------------------------------------------- arrivée
def draw(year, rng, known=()):
    """Le personnage qui arrive cette année, ou None. `known` : noms déjà portés par des coachs de la partie."""
    pool, s = cards(), seen()
    if pool.empty or (len(s) and int(s["year"].max()) >= int(year)):
        return None
    free = [k for k in pool.index if k not in set(s["coach_key"]) and full_name(pool.loc[k]) not in set(known)]
    waited = int(year) - int(s["year"].max()) if len(s) else 0
    if not free or not (waited > LONG_WAIT or rng.random() < CHANCE):
        return None
    # celui dont le rival ou le mentor est déjà là vient plus volontiers : les deux histoires se croisent
    w = np.array([3.0 if pool.loc[k, "link"].partition(":")[2] in set(s["coach_key"]) else 1.0 for k in free])
    return str(rng.choice(np.array(free, dtype=object), p=w / w.sum()))


def build(key, rng):
    """Coach complet (mêmes champs que coach_model.generate_coach) : la fiche, à quelques points près."""
    c = cards().loc[key]
    out = {"name": full_name(c), "age": int(c["age"]), "position": c["position"], "secondary position": c["secondary"], "scheme": c["scheme"], "motivation": c["motivation"],
           "played_pro": bool(c["played_pro"])}
    out.update({a: int(np.clip(round(float(c[a]) + rng.normal(0, NOISE)), 25, M.ATTRIBUTE_CEILING)) for a in M.ATTRS})
    out.update(M.potentials_for(out, out["age"], rng))
    out.update({p: float(c[p]) for p in M.PHILOSOPHY})
    return out


def arrive(rows, year, rng, known=()):
    """Remplace un coach généré de `rows` (du même côté du ballon) par le personnage de l'année. Retourne (rang de la ligne, coach_key) ou None."""
    key = draw(year, rng, known)
    if key is None:
        return None
    side = M.side_of(cards().loc[key, "position"])
    spots = [i for i, r in enumerate(rows) if M.side_of(r["position"]) == side and not r.get("former_player_id")]
    if not spots:
        return None
    rows[spots[-1]] = build(key, rng)
    return spots[-1], key


def register(key, year, coach_id):
    pd.concat([seen(), pd.DataFrame([[key, int(year), str(coach_id)]], columns=SEEN_COLUMNS)], ignore_index=True).to_csv(SEEN_PATH, index=False)


# ---------------------------------------------------------------- ce qu'on sait de lui
def public(coach_id):
    """Surnom, accroche et lien. None pour un coach ordinaire. Ni qualité signature, ni faille."""
    c = card_of(coach_id)
    if c is None:
        return None
    kind, _, other = c["link"].partition(":")
    out = {"nickname": c["nickname"] or None, "hook": c["hook"], "link": None}
    if other in cards().index:
        s = seen()
        hit = s[s["coach_key"] == other]
        o = cards().loc[other]
        text = {"rival": "Old rival", "mentor": "Former pupil", "pupil": "Mentor"}[kind]
        out["link"] = {"kind": text, "name": f"{o['first']} {o['last']}", "coach_id": hit.iloc[-1]["coach_id"] if len(hit) else None}
    return out


def nickname(coach_id):
    c = card_of(coach_id)
    return (c["nickname"] or None) if c is not None else None


def temperament(coach_id, default=None):
    """0 (placide) à 100 (explosif). Un coach ordinaire a le sien, tiré de son identifiant."""
    c = card_of(coach_id)
    if c is not None:
        return float(c["temperament"])
    if default is not None:
        return float(default)
    import zlib
    return float(np.clip(np.random.default_rng(zlib.crc32(f"temper|{coach_id}".encode())).normal(NEUTRAL_TEMPER, 18), 0, 100))


def skill(coach_id):
    """Compétence spéciale de la fiche : « » s'il n'en a pas, None pour un coach ordinaire (Game/special_skills.py la tire alors au sort)."""
    c = card_of(coach_id)
    return None if c is None else c["skill"]


# ---------------------------------------------------------------- contrôle des fiches
def problems():
    from Draft import legends
    from Game.special_skills import SKILLS
    df, out = cards(), []
    full = [full_name(c) for c in df.to_dict("records")]
    out += [f"{n} : nom en double" for n in {n for n in full if full.count(n) > 1 or n in legends.names()}]
    for k, c in df.iterrows():
        side = M.side_of(c["position"])
        if c["scheme"] not in M.SCHEMES.get(side, {}):
            out.append(f"{k} : schéma inconnu pour ce côté du ballon ({c['scheme']})")
        if c["skill"] and SKILLS.get(c["skill"], {}).get("role") != "hc":
            out.append(f"{k} : compétence inconnue ({c['skill']})")
        if c["motivation"] not in M.MOTIVATIONS:
            out.append(f"{k} : motivation inconnue ({c['motivation']})")
        out += [f"{k} : {a} hors de 0-99" for a in M.ATTRS + M.PHILOSOPHY + ["temperament"] if not 0 <= float(c[a]) <= 99]
        if max(M.ATTRS, key=lambda a: c[a]) != c["signature"]:
            out.append(f"{k} : la qualité signature n'est pas son meilleur attribut")
        if not str(c["hook"]).strip():
            out.append(f"{k} : pas d'accroche")
        kind, _, other = c["link"].partition(":")
        if other and (kind not in LINKS or other not in df.index or df.loc[other, "link"] != f"{LINKS[kind]}:{k}"):
            out.append(f"{k} : lien inconnu ou non réciproque ({c['link']})")
    return out


if __name__ == "__main__":
    found = problems()
    print("\n".join(found) if found else f"{len(cards())} fiches, aucune erreur.")
