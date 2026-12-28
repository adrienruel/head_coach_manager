"""
Philosophie des universités et connaissance du playbook des rookies.

Chaque programme universitaire a une philosophie : un schéma offensif et un schéma défensif (ceux des coordinateurs NFL, FootballEngine/schemes.py).
Un rookie arrive en NFL en connaissant un peu les jeux de son université : ceux que son schéma favorise, dans la limite de ce qu'un étudiant
retient (COLLEGE_CAP), selon la qualité du staff universitaire (coaching) et son learning. Ce qu'il ne connaît pas part de 0, comme avant.
La connaissance est écrite une seule fois, à l'arrivée (rookie minicamp, Game/playbook_learning.py), dans Players/playbook_mastery.csv.

Équilibrage (phase à venir) : COLLEGE_CAP, FULL_AT, MIN_FAMILIARITY, COACH_SPAN, LEARN_SPAN, SKILL_SHARE ; mesurer avec Tests/test_college_playbook.py
et Game/college_playbook.report().
"""
import hashlib

from FootballEngine import assignments, knowledge, schemes

COLLEGE_CAP = 38.0           # maîtrise d'un jeu au cœur du schéma pour un étudiant de staff moyen (un vétéran du playbook est à 66+)
FULL_AT = 2.0                # poids de schéma à partir duquel un jeu est « au cœur » du schéma (familiarité 1)
MIN_FAMILIARITY = 0.3        # en dessous, le jeu n'est pas connu du tout
COACH_SPAN = 0.25            # ± part de la maîtrise selon le coaching du programme (50 = neutre ; 20 à 95)
LEARN_SPAN = 0.15            # ± part de la maîtrise selon le learning du joueur (70 = neutre)
FAMILIARITY_POWER = 2.0      # un jeu non cité par le schéma (poids 1) pèse (1/FULL_AT)^2 = 0,25 : inconnu ; un jeu cité fortement est bien su
SKILL_SHARE = 0.9            # assignations partagées (blocs, protections) : part de la maîtrise du jeu

W, A, AR, EP, WZ, PR, OP = ("West Coast", "Air Coryell", "Air Raid / Spread", "Erhardt-Perkins", "Wide Zone (Shanahan)", "Power Run", "Option / RPO")
D43, D34, T2, C3, F6, PM, P46, ZB, MU = ("4-3 Under", "3-4 Base", "Tampa 2", "Cover 3 (Seattle)", "Fangio (Cover 6)", "Press Man", "46 Pressure",
                                          "Zone Blitz (LeBeau)", "Multiple (Hybrid)")

# (schéma offensif, schéma défensif) : identité réelle approximative des programmes
PHILOSOPHY = {
    "Alabama": (PR, F6), "Georgia": (PR, MU), "Ohio State": (AR, C3), "Michigan": (PR, D43), "Clemson": (AR, D43), "LSU": (A, PM), "Texas": (AR, C3),
    "Oklahoma": (AR, D34), "Notre Dame": (PR, D43), "USC": (AR, ZB), "Oregon": (OP, C3), "Penn State": (PR, ZB), "Florida": (OP, D43),
    "Texas A&M": (EP, D43), "Florida State": (A, D43), "Miami": (A, T2), "Tennessee": (AR, D43), "Auburn": (OP, C3), "Ole Miss": (AR, D43),
    "Wisconsin": (PR, D34), "Iowa": (PR, T2), "Utah": (WZ, D43), "Washington": (AR, C3), "UCLA": (W, D43), "Oklahoma State": (AR, D43),
    "Michigan State": (PR, P46), "Nebraska": (WZ, D43), "Arkansas": (EP, D34), "South Carolina": (W, D43), "Kentucky": (PR, D34),
    "Missouri": (AR, D43), "Virginia Tech": (EP, PM), "North Carolina": (AR, D43), "NC State": (EP, D34), "Pittsburgh": (PR, P46),
    "Louisville": (A, ZB), "Kansas State": (OP, D43), "TCU": (AR, D34), "Baylor": (AR, F6), "Texas Tech": (AR, D34), "West Virginia": (AR, D34),
    "Minnesota": (WZ, D43), "Stanford": (W, D34), "California": (W, D34), "Arizona State": (OP, D43), "Colorado": (AR, MU),
    "Mississippi State": (AR, D43), "Vanderbilt": (EP, D43), "Boise State": (WZ, C3), "Cincinnati": (EP, ZB), "Houston": (AR, D34),
    "UCF": (OP, D43), "Memphis": (AR, D43), "SMU": (AR, D43), "Tulane": (OP, ZB), "San Diego State": (WZ, D34), "Appalachian State": (OP, D43),
    "Fresno State": (AR, D43), "Toledo": (AR, D43), "Liberty": (OP, D34), "Western Kentucky": (AR, D43), "Troy": (AR, D43), "Marshall": (EP, D43),
    "Air Force": (OP, D34),
}


def philosophy(college):
    """(schéma offensif, schéma défensif) d'un programme ; un programme inconnu reçoit une philosophie stable tirée de son nom."""
    if college in PHILOSOPHY:
        return PHILOSOPHY[college]
    h = int(hashlib.sha1(str(college).encode()).hexdigest()[:8], 16)
    offs, defs = [W, A, AR, EP, WZ, PR, OP], list(schemes.DEFENSE_SCHEMES)      # liste fixe : un nouveau système ne change pas la philosophie des programmes
    return offs[h % len(offs)], defs[(h // 7) % len(defs)]


def offense_familiarity(scheme_name):
    """{jeu: 0..1} : poids du jeu dans le schéma, ramené à FULL_AT (course et passes)."""
    sch = schemes.offense_scheme(scheme_name)
    out = {}
    for key, table in (("concepts", assignments.PASS_CONCEPTS), ("runs", assignments.RUN_PLAYS)):
        for play in table:
            w = schemes.play_weight(sch, key, play)
            if play in sch.get("signature", ()):
                w = max(w, FULL_AT)
            out[play] = min(1.0, w / FULL_AT) ** FAMILIARITY_POWER
    return {p: f for p, f in out.items() if f >= MIN_FAMILIARITY}


def defense_familiarity(scheme_name):
    """{clé défensive: 0..1} : fronts, couvertures et blitz (selon le type) favorisés par le schéma."""
    sch = schemes.defense_scheme(scheme_name)
    out = {}
    fronts = sch.get("fronts", {})
    top = max(fronts.values(), default=1.0)
    for f, w in fronts.items():
        out[f"front:{f}"] = min(1.0, w / top)
    cov = sch.get("coverage", {})
    top = max(cov.values(), default=1.0)
    for c, w in cov.items():
        out[f"cov:{c}"] = min(1.0, w / top)
    for c in sch.get("signature", ()):
        out[f"cov:{c}"] = 1.0
    bt = sch.get("blitz_types", {})
    top = max(bt.values(), default=1.0)
    for b, w in bt.items():
        out[f"blitz:{b}"] = min(1.0, w / top) * min(1.0, float(sch.get("blitz", 1.0)))
    return {k: f for k, f in out.items() if f >= MIN_FAMILIARITY}


def college_quality(coaching, learning):
    """Multiplicateur de maîtrise : staff universitaire (coaching 50 neutre) et capacité d'apprentissage du joueur (learning 70 neutre)."""
    c = max(-1.0, min(1.0, (float(coaching) - 50.0) / 45.0))
    l = max(-1.0, min(1.0, (float(learning) - 70.0) / 30.0))
    return (1.0 + COACH_SPAN * c) * (1.0 + LEARN_SPAN * l)


def known_plays(college, position, coaching, learning):
    """{clé: maîtrise} que sait un rookie de ce poste venu de cette université (offense : jeux ; défense : front, couverture, blitz)."""
    off, dfn = philosophy(college)
    q = COLLEGE_CAP * college_quality(coaching, learning)
    if position in knowledge.OFFENSE_POSITIONS:
        fam = offense_familiarity(off)
    elif position in knowledge.DEFENSE_POSITIONS:
        fam = defense_familiarity(dfn)
    else:
        return {}
    out = {k: round(min(60.0, q * f), 1) for k, f in fam.items()}
    for play, m in list(out.items()):                                             # assignations partagées du jeu (blocs, protections, tâches)
        for s in assignments.skills_for(position, play):
            out[s] = max(out.get(s, 0.0), round(m * SKILL_SHARE, 1))
    return out


def seed_rookies(book, rookies, college_of, coaching_of):
    """Écrit dans `book` (playbook_learning.Book) la connaissance d'arrivée des rookies : sans effet sur ce qu'ils savent déjà. Retourne le nombre de lignes."""
    n = 0
    for pid in rookies:
        pos = book._pos.get(pid, "")
        college = college_of.get(pid)
        if not college or not isinstance(college, str):
            continue
        learning = book.players.loc[pid, "learning"] if pid in book.players.index else 70.0
        for key, m in known_plays(college, pos, coaching_of.get(college, 50.0), float(learning)).items():
            if (pid, key) not in book.m and m > book.default(pid, key):
                book.m[(pid, key)] = m
                n += 1
    return n


def report(colleges=None):
    """Aperçu pour l'équilibrage : par programme, philosophie et nombre de jeux connus d'un QB / OL / LB moyens."""
    import pandas as pd
    df = pd.read_csv("Draft/colleges.csv") if colleges is None else colleges
    rows = []
    for r in df.itertuples():
        off, dfn = philosophy(r.college)
        qb, ol, lb = (known_plays(r.college, p, r.coaching, 70.0) for p in ("QB", "OL", "LB"))
        plays = [m for k, m in qb.items() if assignments.is_play(k)]
        rows.append({"college": r.college, "offense": off, "defense": dfn, "qb_plays": len(plays), "qb_mean": round(sum(plays) / max(1, len(plays)), 1),
                     "ol_keys": len(ol), "lb_keys": len(lb)})
    return pd.DataFrame(rows)
