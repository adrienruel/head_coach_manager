"""
Création du personnage du joueur : un coach, un GM, ou les deux selon le mode, avec UN SEUL pool de points à répartir.

  GM        fiche GM (négociation, échanges)                              POOL_GM points
  Coach     fiche coach (6 attributs) : vous êtes le head coach          POOL_SINGLE points
  GM+Coach  les deux fiches : un pool partagé, donc moins bon dans chaque rôle  POOL_DUAL points
  Carrière  fiche coach, coordinateur au départ (Game/oc_career)         POOL_SINGLE points

Ensuite, vos points de salaire (Game/career_points) font progresser les deux fiches.
"""
from Coaches import coach_model as M
from Game import oc_career

BASE, MAX, MIN = oc_career.CHARACTER_BASE, oc_career.CHARACTER_MAX, oc_career.CHARACTER_MIN
POOL_SINGLE, POOL_DUAL = oc_career.CHARACTER_POINTS, 50
GM_BASE, POOL_GM = 52, 24                    # la fiche GM n'a que deux notes : avec le pool du coach, les deux partiraient au maximum
GM_SKILLS = ("negotiation", "trading")
HAS_COACH = {"coach", "gm_coach", "career"}
HAS_GM = {"gm", "gm_coach"}


def pool(mode):
    return POOL_DUAL if mode == "gm_coach" else POOL_GM if mode == "gm" else POOL_SINGLE


def build(mode, character, rng=None):
    """
    Valide la création et construit {"coach": dict | None, "gm": dict | None, "side": str}.
    `character` : name, age, side ("offense" / "defense"), scheme, boosts (attributs du coach), gm_boosts (compétences du GM).
    """
    if not character:                                           # sans personnage (anciens appels, scripts) : la partie démarre comme avant, sauf en mode Carrière
        if mode == "career":
            raise ValueError("Career Mode: Create your coach (name, age, scheme).")
        return {"coach": None, "gm": None, "side": "offense"}
    name = str(character.get("name") or "").strip()
    if not name:
        raise ValueError("Name your character.")
    coach_boosts = {a: int(v) for a, v in (character.get("boosts") or {}).items() if int(v)} if mode in HAS_COACH else {}
    gm_boosts = {a: int(v) for a, v in (character.get("gm_boosts") or {}).items() if int(v)} if mode in HAS_GM else {}
    if any(a not in GM_SKILLS or GM_BASE + v < MIN or GM_BASE + v > MAX for a, v in gm_boosts.items()):
        raise ValueError("Invalid GM point distribution.")
    if sum(coach_boosts.values()) + sum(gm_boosts.values()) > pool(mode):
        raise ValueError(f"You have {pool(mode)} points at maximum.")
    side = character.get("side") or "offense"
    from Game import special_skills
    out = {"coach": None, "gm": None, "side": side,
           "skills": special_skills.at_creation({r for r, ok in (("hc", mode in HAS_COACH), ("gm", mode in HAS_GM)) if ok}, character.get("skills"))}
    if mode in HAS_COACH:
        out["coach"] = oc_career.new_character(name, character.get("age"), character.get("scheme"), coach_boosts, rng=rng, side=side, points=pool(mode))
    if mode in HAS_GM:
        out["gm"] = {"name": name, **{k: GM_BASE + gm_boosts.get(k, 0) for k in GM_SKILLS}, "seasons": 0}
    return out


def install(save, built, mode):
    """Place le personnage dans la sauvegarde : fiche GM, et coach installé comme head coach de l'équipe (mode Carrière : coordinateur, voir oc_career)."""
    if built.get("skills"):
        save["skills"] = dict(built["skills"])                              # compétences spéciales (Game/special_skills.py)
    if built.get("gm"):
        save["user_gm"] = built["gm"]
    if built.get("coach") and mode != "career":
        oc_career.install(save, built["coach"], side=built["side"], role="HC")
    if mode != "career" and (built.get("coach") or built.get("gm")):
        from Game import job_market
        job_market.ensure_contract(save)                       # contrat de départ : 3 ans


def move_head_coach(save, new_team, rng=None):
    """Après un licenciement (hors mode Carrière) : votre head coach prend le poste du nouveau club ; l'ancien est repourvu par le marché IA."""
    import numpy as np
    import pandas as pd
    from Game import coach_hiring
    tc = pd.read_csv(coach_hiring.TEAM_COACHES)
    mine = tc[(tc["Coach"] == oc_career.USER_COACH_ID) & (tc["Position"] == "HC")]
    if mine.empty:
        return False
    old_team, row = mine.iloc[0]["Team"], mine.iloc[0].to_dict()
    tc = tc[tc["Coach"] != oc_career.USER_COACH_ID]
    tc = tc[~((tc["Team"] == new_team) & (tc["Position"] == "HC"))]
    row["Team"] = new_team
    tc = pd.concat([tc, pd.DataFrame([row])], ignore_index=True)
    tc.to_csv(coach_hiring.TEAM_COACHES, index=False)
    coach_hiring.fill_vacancies(int(save["year"]), [old_team], rng or np.random.default_rng(), roles=["HC"])
    return True
