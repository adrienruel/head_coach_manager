"""
Création de votre playbook (écran « Create your playbook », Game/ui/js/pbcreate.js). Head coach : le vôtre, en attaque et en défense. Coordinateur (mode Carrière) :
celui de votre côté du ballon. Deux voies : la création rapide (un système, sa version à vous, retouchable) et, en attaque, « de zéro » (vous choisissez et
dessinez). Le playbook est rangé dans les réglages d'équipe et appliqué au coach par roster._with_playbook_choice (FootballEngine/playbook_design.py).
"""
from dataclasses import replace

from FootballEngine import coach_book as CB, playbook_design as PD, roster, schemes as SCH, team_settings as TS
from FootballEngine.playbook import BLITZES, COVERAGES, FORMATIONS, OFF_PERSONNEL, formation_allowed
from Game import modes

ROLES = {"offense": "OC", "defense": "DC"}
SITUATION_LABELS = {"first_ten": "1st and 10", "second_long": "2nd and long", "third_short": "3rd and short", "third_long": "3rd and long", "red_zone": "Red zone",
                    "backed_up": "Backed up near your goal line", "after_turnover": "After a turnover", "after_sack": "After a sack"}


def who(save, side):
    """(« HC » | « OC » | « DC », votre coach) pour ce côté du ballon, ou None si ce playbook n'est pas le vôtre à écrire."""
    staff = roster._load_coaches("Coaches").get(save.get("team")) or {}
    if modes.controls_coach(save):
        return ("HC", staff["HC"]) if "HC" in staff else None
    if modes.mode_of(save) == "career" and not save.get("unemployed"):
        from Game import oc_career
        if oc_career.has_power(save, side + "_live") and ROLES[side] in staff:
            return ROLES[side], staff[ROLES[side]]
    return None


def at_start(save) -> bool:
    """La partie vient de commencer et aucune saison n'a été jouée."""
    return save.get("start_year") == save.get("year") and save.get("phase") not in ("season", "season_done")


def wanted(save) -> bool:
    """Proposer la création en début de partie ?"""
    return bool(save.get("playbook_setup")) and at_start(save) and any(who(save, s) for s in ROLES)


def _label(key: str, side: str) -> str:
    if side == "defense":
        return COVERAGES[key].name if key in COVERAGES else BLITZES[key].name if key in BLITZES else key
    runs, passes = PD.run_families(), PD.concepts()
    return runs[key][0] if key in runs else passes[key].name if key in passes else key


def _design(save, side):
    return (TS.get(save.get("team")).get("playbook_design") or {}).get(side)


def _summary(design, side) -> dict:
    return {**{k: v for k, v in design.items() if k != "own"}, "drawn": len(design.get("own", ())),
            "labels": {k: _label(k, side) for k in list(design.get("fav", ())) + list(design.get("blitz", ())) + [h["play"] for h in design.get("habits", ())]}}


def view(save, side="offense"):
    me = who(save, side)
    out = {"side": side, "can": me is not None, "at_start": at_start(save)}
    if me is None:
        return out
    role, coach = me
    schemes = SCH.OFFENSE_SCHEMES if side == "offense" else SCH.DEFENSE_SCHEMES
    staff = roster._load_coaches("Coaches").get(save["team"]) or {}
    coordinator = staff.get(ROLES[side])
    design = _design(save, side)
    default = next((s for s in (coach.scheme, coordinator.scheme if coordinator else "") if s in schemes), next(iter(schemes)))
    table = CB.OFF_HABITS if side == "offense" else CB.DEF_HABITS
    out.update(role=role, owner=coach.name, schemes=sorted(schemes), default_scheme=default,
               current=_summary(design, side) if design and design.get("owner") == coach.name else None,
               tend={k: getattr(coach, k) for k in PD.TENDENCIES[side]},
               habit_situations=[{"id": k, "label": SITUATION_LABELS[k]} for k in table])
    if side == "defense":
        out.update(coverages=[{"id": k, "label": v.name} for k, v in COVERAGES.items() if "custom" not in k],
                   blitzes=[{"id": k, "label": v.name} for k, v in BLITZES.items() if k != "none" and "custom" not in k])
        return out
    cfg = TS.get(save["team"])
    from FootballEngine import custom_concept as CC
    out.update(runs=[{"id": k, "label": v[0]} for k, v in PD.run_families().items()],
               passes=[{"id": k, "label": c.name, "depth": c.depth, "play_action": c.play_action, "trick": c.trick} for k, c in PD.concepts().items()],
               formations=[{"id": k, "label": f["label"], "snap": f["snap"],
                            "run": any(formation_allowed(k, p, "run") for p in OFF_PERSONNEL), "pass": any(formation_allowed(k, p, "pass") for p in OFF_PERSONNEL)}
                           for k, f in FORMATIONS.items()],
               my_formations=[f["name"] for f in (cfg.get("custom_formations") or []) + (cfg.get("custom_procedures") or [])],
               my_concepts=[{"name": c["name"], "kind": "run" if CC.is_run(c) else "pass"} for c in cfg.get("custom_concepts") or []],
               pass_situations=[{"id": k, "label": SITUATION_LABELS[k]} for k in PD.SITUATIONS],
               minimums={"runs": PD.MIN_RUNS, "passes": PD.MIN_PASSES, "depth": PD.MIN_DEPTH, "formations": PD.MIN_FORMATIONS}, max_favorites=PD.MAX_FAVORITES)
    return out


def quick(save, body):
    """Une version toute faite d'un système (chaque `seed` en donne une autre), avec de quoi la retoucher : ses jeux et ses formations."""
    side = body.get("side") or "offense"
    me = who(save, side)
    schemes = SCH.OFFENSE_SCHEMES if side == "offense" else SCH.DEFENSE_SCHEMES
    if me is None or body.get("scheme") not in schemes:
        raise ValueError("You cannot build this playbook.")
    coach = replace(me[1], scheme=body["scheme"], design=None, book=f"{me[1].name}#{int(body.get('seed') or 0)}")
    book = CB.born("off" if side == "offense" else "def", coach)
    fav = [CB.run_family(p) for p in book["fav"]]
    design = {"mode": "quick", "scheme": coach.scheme, "owner": me[1].name, "fav": fav, "forms": book.get("forms", []),
              "habits": [{"when": h["when"], "play": CB.run_family(h["play"]) if side == "offense" else h["play"]} for h in book["habits"]],
              "tend": {k: getattr(me[1], k) for k in PD.TENDENCIES[side]}}
    if side == "defense":
        design["blitz"] = book.get("blitz", [])
        return _summary(PD.clean(side, design), side)
    from Game import playbook_learning as PL
    bare = replace(coach, book=me[1].name)
    inside = PL.offense_playbook(bare)
    out = _summary(PD.clean(side, design), side)
    out["content"] = {"runs": [k for k, (_, pid) in PD.run_families().items() if pid in inside], "concepts": [k for k in PD.concepts() if k in inside],
                      "formations": {f: 1.0 for f, w in SCH.offense_scheme(coach.scheme).get("formations", {}).items() if f in FORMATIONS and w >= 0.8}}
    out["labels"].update({k: _label(k, side) for k in out["content"]["runs"] + out["content"]["concepts"]})
    return out


def _playbook_of(team, side):
    """Les jeux que le coordinateur de ce côté fait travailler aujourd'hui, ses favoris d'abord."""
    from Game import playbook_learning as PL
    coach = (roster.coach_table().get(team) or {}).get(ROLES[side])
    if coach is None:
        return []
    book = CB.of("off" if side == "offense" else "def", coach)
    keys = PL.offense_playbook(coach) if side == "offense" else PL.defense_playbook(coach)
    fav = set(book.get("fav", ()))
    first = lambda k: (k if side == "defense" else CB.run_family(k)) not in fav and k.split(":")[-1] not in fav      # noqa: E731
    return sorted(keys, key=lambda k: (first(k), k)) + [key for _, key in CB.own_plays(book)]


def save_design(save, body):
    side = body.get("side") or "offense"
    me = who(save, side)
    if me is None:
        raise ValueError("You cannot build this playbook.")
    role, coach = me
    team = save["team"]
    design = PD.clean(side, {**(body.get("design") or {}), "owner": coach.name, "own": []})
    todo = PD.missing(design)
    if todo:
        raise ValueError(" ".join(todo))
    if side == "offense":
        design["own"] = PD.build_drawn(team, design)
    before = _playbook_of(team, side)
    cfg = TS.get(team)
    fields = {"playbook_design": {**(cfg.get("playbook_design") or {}), side: design}}
    if role == "HC":
        fields["playbook_choice"] = {**(cfg.get("playbook_choice") or {}), side: {"from": "HC", "hc": coach.name, "scheme": design["scheme"]}}
    TS.update(team, fields)
    roster.clear_cache()
    if at_start(save):
        from Game import playbook_learning as PL
        PL.level_start(team, side, before, _playbook_of(team, side))
        roster.clear_cache()
    if save.get("playbook_setup"):                              # c'est fait : la proposition de début de partie disparaît
        dismiss(save, {})
    return view(save, side)


def delete(save, body):
    side = body.get("side") or "offense"
    me = who(save, side)
    if me is None:
        raise ValueError("You cannot change this playbook.")
    cfg = TS.get(save["team"])
    designs = {k: v for k, v in (cfg.get("playbook_design") or {}).items() if k != side}
    fields = {"playbook_design": designs or None}
    if me[0] == "HC":
        choice = {k: v for k, v in (cfg.get("playbook_choice") or {}).items() if k != side}
        fields["playbook_choice"] = choice or None
    TS.update(save["team"], fields)
    roster.clear_cache()
    return view(save, side)


def dismiss(save, body):
    from Game import engine
    save["playbook_setup"] = False
    engine.write_save(save)
    return {"ok": True}


def new_game():
    """Nouvelle partie : les playbooks créés et les choix de la partie précédente ne suivent pas."""
    for team in list(TS.load()):
        if {"playbook_design", "playbook_choice"} & set(TS.get(team)):
            TS.update(team, {"playbook_design": None, "playbook_choice": None})
