"""
Versions du jeu : ce que vous gérez vous-même, et ce que votre staff fait à votre place.

  hardcore   tout est à vous
  light      une semaine se joue en un clic ; vous gardez les choix qui font une équipe (signatures, draft, échanges, appels d'attaque)
  custom     votre propre partage, tâche par tâche

Une version est un partage des tâches (save["delegation"], Game/delegation.py) et, pour Light, deux modules en moins (MODULES) : l'apprentissage du playbook et la cohésion d'équipe. Un module coupé
l'est pour les 32 équipes, tout le monde joue au niveau moyen de la ligue : ni avantage, ni changement de difficulté. On change de version quand on veut ; toucher une seule tâche fait passer en custom. Une tâche confiée est tenue par la même IA que celle des autres équipes.
`run` enchaîne les étapes de l'intersaison qui ne sont pas à vous.
"""
from Game import delegation

LABELS = {"hardcore": ("Hardcore", "Everything is yours: practices, game plan, depth chart, press, scouting, contracts, draft. Nothing happens without you."),
          "light": ("Light", "One click per week. Your staff runs the building; you keep the choices that shape a team, and the games. No team chemistry, no playbook to learn."),
          "custom": ("Custom", "You decide, task by task, what you run yourself.")}
DEFAULT = "hardcore"
# ce que Light vous laisse, selon le mode de jeu ; le reste passe au staff
LIGHT_KEEPS = {
    "gm_coach": {"offense_live", "contracts", "free_agency", "draft", "trades"},
    "gm": {"contracts", "free_agency", "draft", "trades", "staff_recruiting"},
    "coach": {"offense_live", "defense_live", "depth", "staff_recruiting"},
    "career": {"offense_live", "defense_live", "game_management", "contracts", "free_agency", "draft", "trades"},
}
WEEKLY = ("offense_plan", "defense_plan", "special_teams", "media", "locker")          # tout ce qui arrête une semaine de saison
# éléments du jeu qu'on peut couper (save[clé], actif par défaut) ; les autres réglages restent dans Season > Settings
MODULES = ("playbook_learning", "team_chemistry")            # coupés dans Light ; lus aussi par le moteur (FootballEngine/knowledge.py)
FEATURES = {
    "playbook_learning": ("Learning the playbook", "Players must practice a play to run it well"), "team_chemistry": ("Team chemistry", "Morale, captains, playing time requests"),
    "season_goals": ("Owner's goals", "Three goals a season"), "owner_whim": ("The owner's obsession", "He wants more than wins"), "bidding_calls": ("Bidding wars", "Agents call you back in free agency"),
    "special_skills": ("Skill trees", "For you and for the coaches and GMs of the league"), "player_traits": ("Player traits", "Gunslingers, mentors, cold-weather players and the like"), "personas": ("Reputations", "Tags, nicknames, players who turn the page"), "rivalries": ("Coach rivalries", "They remember"),
    "memories": ("Memories", "The league remembers its rare moments"), "legends": ("Star prospects", "From the next draft class"), "stories": ("Stories", "Careers told in chapters, and players who come to talk"), "prime_time": ("Prime time", "From the next season"),
    "pro_bowl": ("Pro Bowl", "Coach your conference before the Super Bowl"),
    "rankings": ("Power rankings", "All 32 teams, ranked every week"),
    "record_watch": ("Record watch", "Records and milestones in sight"), "weekly_report": ("The Weekly Report", "The Tuesday show"), "ceremonies": ("Farewells and honors", "Retirements, Hall of Fame"),
}


def light(mode):
    """{tâche: confiée au staff} de la version light pour ce mode de jeu."""
    keep = LIGHT_KEEPS.get(mode, LIGHT_KEEPS["gm_coach"])
    return {k: k not in keep for k in delegation.RESPONSIBILITIES}


def _light_tasks(save):
    """Les tâches sont-elles partagées comme dans Light ? (seules comptent celles que vous pourriez tenir)"""
    from Game import modes
    mine = {k: delegation.is_delegated(save, k) for k in delegation.RESPONSIBILITIES if k != "locker" and delegation.holds(save, k)}      # le vestiaire dépend lui-même des modules
    ref = light(modes.mode_of(save))
    return any(mine.values()) and all(ref[k] == v for k, v in mine.items())


def feature_on(save, key):
    """Cet élément du jeu est-il actif ? Une partie Light d'avant les modules n'a rien d'écrit : ils y sont coupés aussi."""
    if key in save:
        return bool(save[key])
    return key not in MODULES or not _light_tasks(save)


def modules_off(save):
    return frozenset(k for k in MODULES if not feature_on(save, k))


def freeze(save):
    """Écrit l'état des modules avant de toucher aux tâches (feature_on les déduit du partage quand rien n'est écrit)."""
    for k in MODULES:
        save[k] = feature_on(save, k)


def current(save):
    """Version de cette partie, déduite de ce qui est vraiment confié et des modules actifs."""
    off = modules_off(save)
    if not any(delegation.is_delegated(save, k) for k in delegation.RESPONSIBILITIES if delegation.holds(save, k)):
        return "custom" if off else "hardcore"
    return "light" if len(off) == len(MODULES) and _light_tasks(save) else "custom"


def apply(save, version, tasks=None, features=None):
    """Pose une version sur la sauvegarde (sans l'écrire). `tasks` : {tâche: confiée}, pour custom."""
    from Game import modes
    if version not in LABELS:
        raise ValueError("Unknown version.")
    freeze(save)
    before = modules_off(save)
    if version != "custom":
        for k in MODULES:
            save[k] = version != "light"
    if version == "custom":
        chosen = {k: bool(v) for k, v in (tasks or {}).items() if k in delegation.RESPONSIBILITIES}
        save["delegation"] = {**(save.get("delegation") or {}), **chosen}
    else:
        save["delegation"] = light(modes.mode_of(save)) if version == "light" else {}
    for k, v in (features or {}).items():
        if k in FEATURES:
            save[k] = bool(v)
    _switched(save, before)
    _tidy(save)


def _switched(save, before):
    """Un module vient d'être coupé ou rallumé en cours de partie."""
    from Game import chemistry, playbook_learning
    from Game.core import _sync_modules
    off = modules_off(save)
    if off == before:
        return
    _sync_modules(save)
    if save.get("phase") in (None, "setup"):
        return
    if "team_chemistry" in off ^ before:
        chemistry.start_over()                                # moral et cohésion repartent du neutre, pour toute la ligue
    if "playbook_learning" in before - off:
        playbook_learning.start_over()                        # personne n'a rien appris pendant la coupure : tout le monde repart du niveau moyen


def _tidy(save):
    """Ce qui attendait votre réponse et n'est plus à vous."""
    if delegation.is_delegated(save, "media"):
        save["moments"] = [m for m in save.get("moments") or [] if m.get("kind") not in ("press", "ritual")]
    if delegation.is_delegated(save, "locker") or not feature_on(save, "team_chemistry"):
        save["requests"] = []


def set_version(save, version):
    from Game.core import write_save
    if version == "custom":
        raise ValueError("Change any task to make your own version.")
    apply(save, version)
    write_save(save)
    return view(save)


def set_feature(save, key, on):
    from Game.core import write_save
    if key not in FEATURES:
        raise ValueError("Unknown setting.")
    freeze(save)
    before = modules_off(save)
    save[key] = bool(on)
    _switched(save, before)
    _tidy(save)
    write_save(save)
    return view(save)


def _tasks(held, delegated):
    return [{"group": g, "label": label, "tasks": [{"key": k, "label": r["label"], "to": r["to"], "delegated": bool(delegated.get(k))} for k, r in delegation.RESPONSIBILITIES.items() if r["group"] == g and k in held]}
            for g, label in delegation.GROUPS.items() if any(r["group"] == g and k in held for k, r in delegation.RESPONSIBILITIES.items())]


def template(mode):
    """Avant une nouvelle partie : les versions et les tâches de ce mode."""
    save = {"mode": mode, "phase": "resign", "team": "-"}
    if mode == "career":
        save["career_mode"] = {"level": "oc1", "side": "offense"}
    held = {k for k in delegation.RESPONSIBILITIES if delegation.holds(save, k)}
    return {"versions": _labels(), "groups": _tasks(held, {}), "light": {k: v for k, v in light(mode).items() if k in held}, "features": [{"key": k, "label": a, "text": b, "on": True} for k, (a, b) in FEATURES.items()]}


def _labels():
    return [{"id": k, "label": a, "text": b} for k, (a, b) in LABELS.items()]


def view(save):
    held = {k for k in delegation.RESPONSIBILITIES if delegation.holds(save, k)}
    return {"version": current(save), "versions": _labels(), "groups": _tasks(held, {k: delegation.is_delegated(save, k) for k in held}),
            "features": [{"key": k, "label": a, "text": b, "on": feature_on(save, k)} for k, (a, b) in FEATURES.items()]}


# ---------------------------------------------------------------- l'interface s'allège avec ce que vous confiez
def quick_week(save):
    """Plus rien ne vous attend entre deux matchs : la semaine se joue d'un clic."""
    from Game import modes
    if not modes.runs_week(save):
        return False
    held = [k for k in WEEKLY if delegation.holds(save, k)]
    return bool(held) and all(delegation.is_delegated(save, k) for k in held)


def hidden_tabs(save):
    """Écrans qui ne servent plus à rien une fois leur tâche confiée."""
    d = lambda *ks: all(delegation.is_delegated(save, k) for k in ks)      # noqa: E731
    out = []
    if d("offense_plan", "defense_plan", "special_teams") or not feature_on(save, "playbook_learning"):
        out.append("daycal")
    if quick_week(save):
        out.append("scouting")
    if d("locker") or not feature_on(save, "team_chemistry"):
        out.append("locker")
    if current(save) == "light":
        out += ["customize", "pbimport"]
    return out


def overview(save):
    return {"version": current(save), "delegated": [k for k in delegation.RESPONSIBILITIES if delegation.is_delegated(save, k)], "quick_week": quick_week(save), "hidden_tabs": hidden_tabs(save), "off": sorted(modules_off(save))}


# ---------------------------------------------------------------- l'intersaison sans vous
def _next_step(save):
    """Ce qui se jouerait maintenant sans vous : (libellé, fonction) ; None si la suite vous revient."""
    from Game import coach_hiring, draft_api, offseason, offseason_calendar as CAL, udfa
    out = lambda k: delegation.is_delegated(save, k)      # noqa: E731
    phase = save.get("phase")
    if phase == "coach_hiring" and out("staff_recruiting"):
        return "Your GM hires the staff...", lambda p: coach_hiring.auto_market(save)
    if phase == "resign" and out("contracts"):
        return "Your GM handles the re-signings...", lambda p: offseason.finish_resign(save)
    if phase == "free_agency":
        cur = CAL.current_index(save)
        kind = CAL.STEPS[cur][2] if cur is not None else None
        if kind == "predraft" and out("scouting") or kind == "fa_week" and out("free_agency"):
            return f"{CAL.STEPS[cur][1]}...", lambda p: CAL.play_current(save)
        if kind == "draft" and out("draft"):
            def go(p):
                offseason.finish_free_agency(save)
                draft_api.prepare_draft(save, p)
            return "Preparing the draft...", go
    if phase == "draft" and out("draft"):
        def pick(p):
            from Game.core import load_save
            draft_api.sim_draft_rest(save)
            draft_api.finish_draft(load_save(), p)
        return "Your GM drafts...", pick
    if phase == "preseason" and out("draft") and udfa.is_open(save):
        return "Undrafted players...", lambda p: udfa.finish(save)
    return None


def run(progress=lambda m: None):
    """Joue tout ce que vous avez confié, dans l'ordre, jusqu'à la première décision qui vous revient. Retourne les étapes jouées."""
    from Game.core import load_save
    done = []
    for _ in range(40):
        save = load_save()
        step = _next_step(save) if save.get("team") and not save.get("fired") else None
        if step is None:
            break
        progress(step[0])
        step[1](progress)
        done.append(step[0].rstrip("."))
    return done


def play_preseason(progress=lambda m: None):
    """Camps et matchs de présaison confiés : tout est joué ; si l'effectif aussi est confié, la saison commence."""
    from Game import preseason, season, udfa
    from Game.core import load_save
    save = load_save()
    if save.get("phase") != "preseason":
        raise ValueError("No preseason in progress.")
    if udfa.is_open(save):
        udfa.finish(save)
    progress("Your staff runs the camps and the preseason games...")
    preseason.finish(save, progress)
    save = load_save()
    if delegation.is_delegated(save, "roster"):
        season.start_season(save, progress)
