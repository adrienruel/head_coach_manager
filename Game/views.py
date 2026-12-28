"""
Vues en lecture de votre équipe : effectif, fiche joueur, besoins par poste.

Ce module fait partie de Game/engine.py (façade qui réexporte tout) : voir ce fichier pour la vue d'ensemble.
"""
import os
import numpy as np
import pandas as pd
from Players.add_fullbacks import roster_minimum as _roster_minimum      # ce fichier lu avec la ligne FB, même s'il date d'avant le poste
from Game import chemistry, economy
from Players import roles
from Game import stats as game_stats
from Game import stats_view
from Game import progression_report, roster_flags
from FootballEngine.roster import youth_bonus
from Game.core import write_save
from Game.core import POSITIONS, load_flags, write_flags, _eval_for_team, _fmt, load_status, release_contract, teams_info, _commit, OFFSEASON_ROSTER_LIMIT


def team_needs(save):
    """Besoins de votre équipe à chaque poste, calculés à la volée (effectif actuel, sans écrire de fichier)."""
    import Teams.team_needs_generate as tn
    ti, team = save["team_index"], save["team"]
    ratings = pd.read_csv("Players/all_players_ratings.csv")[["player_id", "position", "grade"]]
    rt = pd.read_csv("Rosters/roster_table.csv")
    mine = rt[rt["team"] == ti].merge(ratings, left_on="player", right_on="player_id")
    minmax = _roster_minimum()
    ev = pd.read_csv("Teams/team_players_evaluation.csv")
    ev = ev[ev["Team"] == team]
    out = {}
    for pos in POSITIONS:
        group = mine[mine["position"] == pos]
        row = minmax[minmax["position"] == pos].iloc[0]
        out[pos] = {"need": tn.position_need(pos, group, ev, minmax), "count": int(len(group)),
                    "minimum": int(row["minimum"]), "maximum": int(row["maximum"]), "starters": int(row["for_ratings"]),
                    "best": [round(float(g), 1) for g in group["grade"].sort_values(ascending=False).head(int(row["for_ratings"]))]}
    return out


def roster_view(save):
    ti, team = save["team_index"], save["team"]
    ratings = roles.add_roles(pd.read_csv("Players/all_players_ratings.csv"))
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    mine = rt[rt["team"] == ti].merge(ct[ct["Team"] == ti][["Player", "Offer"]], left_on="player", right_on="Player", how="left")
    mine = mine.merge(ratings[["player_id", "name", "position", "role", "age", "exp", "type", "college", "production"]
                             if "college" in ratings.columns else ["player_id", "name", "position", "role", "age", "exp", "type"]],
                      left_on="player", right_on="player_id", how="left")
    ev = _eval_for_team(team)
    for col in ("Grade", "Potential Grade", "Final Grade"):
        mine[col] = mine["player_id"].map(ev[col]) if col in ev.columns else np.nan
    mine = mine.rename(columns={"Grade": "grade", "Potential Grade": "potential", "Final Grade": "final", "Offer": "salary"})
    status = load_status()
    if len(status):
        st = status.drop_duplicates("player_id").set_index("player_id")
        mine["production"] = mine["player_id"].map(st["production"]).round(1)
        mine["injured_weeks"] = mine["player_id"].map(st["injured_weeks"])
        mine["refuses"] = mine["player_id"].map(st["refuses_extension"]).fillna(False)
        if "morale" in st.columns and chemistry.on():
            mine["morale"] = mine["player_id"].map(st["morale"]).round(0)
        if "wear" in st.columns:
            mine["wear"] = mine["player_id"].map(st["wear"]).fillna(0).round(0)                       # usure de la saison (0-100)
    keep = ["player_id", "name", "position", "role", "age", "exp", "type", "grade", "potential", "final", "salary", "contract"]
    from Game import conduct
    levels = conduct.known_levels(mine["player_id"])                                  # niveau CONNU seulement (suspension passée, alerte, scouting)
    mine["character"] = mine["player_id"].map(levels)
    from Game import dev_focus
    chosen = save.get("dev_focus") or {}
    mine["focus"] = mine["player_id"].map(lambda p: chosen.get(p, dev_focus.DEFAULT))
    mine["suspended_weeks"] = mine["player_id"].map(conduct.suspended_weeks()).fillna(0).astype(int)
    keep += [c for c in ("production", "injured_weeks", "refuses", "wear", "morale", "focus", "character", "suspended_weeks") if c in mine.columns]
    flags = load_flags()
    mine["flag"] = mine["player_id"].map(flags)
    mine["exp"] = mine["exp"].fillna(0)
    from Game import guarantees
    table = guarantees.stored()
    mine["guarantee"] = [round(guarantees.pct_for(pid, float(sal or 0), int(a), save["year"], table), 2) for pid, sal, a in zip(mine["player_id"], mine["salary"], mine["age"])]
    from Game import skill_tree
    kept = skill_tree.WIZARD if skill_tree.owns(save, "cap_wizard") else 1.0
    mine["dead_if_cut"] = [kept * guarantees.dead_cap(float(sal or 0), int(c), g, save["year"]) for sal, c, g in zip(mine["salary"], mine["contract"], mine["guarantee"])]
    keep += ["guarantee", "dead_if_cut", "flag"]
    mine = mine[keep].round({"grade": 1, "potential": 1, "final": 1})
    order = {p: i for i, p in enumerate(POSITIONS)}
    mine = mine.sort_values(by=["position", "grade"], key=lambda s: s.map(order) if s.name == "position" else -s.fillna(0))
    from Game import personas, rookie_reveal
    rows = rookie_reveal.mask_rows(save, _fmt(mine))
    if personas.enabled(save):
        known, nicks = personas.load(), personas.nicknames_of([r["player_id"] for r in rows])
        for r in rows:                                                                                            # surnom et tag le plus parlant
            r["nick"], r["rep"] = nicks.get(str(r["player_id"])), next(iter(personas.tags_of(r["player_id"], 1, known)), None)
    return rows


def _stats_history(player_id):
    """Statistiques saison par saison du joueur (None sans historique) : voir career_stats.player_history ; jamais bloquant pour la fiche."""
    try:
        from Game import career_stats, hall_of_fame
        table = career_stats.season_table()
        honors = {}
        allpro, bowl = hall_of_fame.honor_years(player_id)
        for y in allpro:
            honors.setdefault(int(y), []).append("All-Pro")
        for y in bowl:
            honors.setdefault(int(y), []).append("Pro Bowl")
        hist = hall_of_fame._history()
        return career_stats.player_history(table, player_id, hist, honors)
    except (OSError, KeyError, ValueError):
        return None


def player_detail(save, player_id):
    """Fiche joueur vue par les scouts de l'équipe (erreur persistante, mêmes tirages que l'évaluation)."""
    from Teams.scouting import BASE_SD, CATEGORIES, MENTAL_MIN_FACTOR, perceived_drive, scout_scale, team_normals
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    is_prospect = not (ratings["player_id"] == player_id).any()                       # prospect de la prochaine draft : fichiers Draft/
    if not is_prospect and os.path.exists("Draft/all_prospects_ratings.csv") and save.get("phase") in ("coach_hiring", "resign", "free_agency", "draft")             and not (save.get("draft") or {}).get("initial"):
        # la préparation de la draft verse la classe dans le fichier des joueurs AVANT les sélections : tant que la draft n'a pas eu lieu, un prospect reste un prospect
        # (palier de scouting, notes masquées), sinon sa fiche montrerait ses vraies valeurs
        is_prospect = bool((pd.read_csv("Draft/all_prospects_ratings.csv", usecols=["player_id"])["player_id"] == player_id).any())
    if is_prospect:
        ratings = pd.read_csv("Draft/all_prospects_ratings.csv") if os.path.exists("Draft/all_prospects_ratings.csv") else ratings
    if not (ratings["player_id"] == player_id).any():
        return {"retired": True, "id": player_id}                                     # il a quitté la ligue : il ne reste que sa carrière
    p = ratings[ratings["player_id"] == player_id].iloc[0]
    attrs = pd.read_csv("Players/attribute_cat.csv", sep=";")
    weights = pd.read_csv("Players/Players_weights.csv", sep=";")
    scouts = pd.read_csv("Teams/team_scouts.csv")
    scouts = scouts[scouts["Team"] == save["team"]].iloc[0]
    z = team_normals(save["team"], [player_id], len(attrs)).iloc[0].values
    w = weights[(weights["Position"] == p["position"]) & (weights["Philosophy"] == "Balanced")]
    relevant = [] if w.empty else [a for a in attrs["Attribute"] if a in w.columns and w.iloc[0][a] > 0]
    own = save["team_index"] in set(pd.read_csv("Rosters/roster_table.csv").query("player == @player_id")["team"])
    from Draft import user_scouting                        # séances de scouting en saison : un prospect suivi est mieux connu
    pos_reps, ply_reps = user_scouting.reps_for(save["team"])
    seen = user_scouting.factor_of(p["position"], player_id, pos_reps, ply_reps)
    if is_prospect:                                        # l'erreur dépend aussi du palier de connaissance (voir Game/prospect_view.py)
        from Game import prospect_view
        seen *= prospect_view.attr_noise_multiplier(save, player_id)
    out = []
    pot_all = pd.read_csv("Draft/all_prospects_potentials.csv" if is_prospect else "Players/all_players_potentials.csv")
    pot_rows = pot_all[pot_all["player_id"] == player_id]
    pot = pot_rows.iloc[0] if len(pot_rows) else p
    for j, (att, cat) in enumerate(zip(attrs["Attribute"], attrs["Category"])):
        if att not in relevant:
            continue
        sd = BASE_SD[cat] * scout_scale(scouts.get(f"{p['position']}_{cat}", 5)) * (0.6 if own else 1.0) * (max(seen, MENTAL_MIN_FACTOR) if cat == "mental" else seen)
        c = CATEGORIES.index(cat)
        noise = sd * (np.sqrt(0.36) * z[c] + np.sqrt(0.64) * z[3 + j])
        value = int(np.clip(round(p[att] + noise), 0, 99))
        ceiling = int(np.clip(round(pot[att] + noise), 0, 99)) if att in pot and not pd.isna(pot[att]) else value
        out.append({"attribute": att, "category": cat, "value": value, "potential": max(value, ceiling)})
    info = {k: (None if pd.isna(p.get(k)) else p.get(k)) for k in ("name", "position", "age", "exp", "type", "college", "production")}
    drive = perceived_drive(save["team"], p.to_frame().T, scouts, [(0.6 if own else 1.0) * seen])         # interview : lecture bruitée du drive
    info["drive_estimate"] = int(round(float(drive[0])))
    info["role"] = roles.classify(p.to_frame().T).iloc[0] or None
    info["role_label"] = roles.LABELS.get(info["role"])
    info = {k: (v.item() if hasattr(v, "item") else v) for k, v in info.items()}
    # stats clés : les 6 attributs qui pèsent le plus pour ce poste
    key = []
    if not w.empty:
        weight_of = {a_: float(w.iloc[0][a_]) for a_ in relevant}
        by_name = {a_["attribute"]: a_ for a_ in out}
        key = [by_name[a_] for a_ in sorted(weight_of, key=weight_of.get, reverse=True)[:6] if a_ in by_name]
    # évaluation de votre équipe (ligue) ou tableau de draft (prospects)
    ev = None
    team_ev = pd.read_csv("Teams/team_players_evaluation.csv")
    row = team_ev[(team_ev["Team"] == save["team"]) & (team_ev["Player"] == p["name"])]
    if not row.empty:
        ev = {"grade": float(row.iloc[0]["Grade"]), "potential": float(row.iloc[0]["Potential Grade"]),
              "final": float(row.iloc[0]["Final Grade"])}
    elif os.path.exists("Draft/draftboards.csv"):
        board = pd.read_csv("Draft/draftboards.csv")
        row = board[(board["Team"] == save["team"]) & (board["player_id"] == player_id)]
        if not row.empty:
            ev = {"grade": float(row.iloc[0]["Grade"]), "potential": float(row.iloc[0]["Potential Grade"]),
                  "final": float(row.iloc[0]["Final Grade"])}
    contract = None
    rt = pd.read_csv("Rosters/roster_table.csv")
    held = rt[rt["player"] == player_id]
    if not held.empty:
        names = teams_info()["Team"].tolist()
        ct = pd.read_csv("Rosters/contracts.csv")
        sal = ct[ct["Player"] == player_id]["Offer"]
        contract = {"team": names[int(held.iloc[0]["team"])], "years": int(held.iloc[0]["contract"]),
                    "salary": float(sal.iloc[0]) if len(sal) else None}
    status = load_status()
    form = None
    if len(status) and (status["player_id"] == player_id).any():
        st = status[status["player_id"] == player_id].iloc[0]
        form = {"production": round(float(st["production"]), 1), "games": int(st["games"]),
                "injured_weeks": int(st["injured_weeks"]), "refuses": bool(st["refuses_extension"])}
    line = None
    totals = game_stats.season_totals(game_stats.load_season(save["year"]))
    mine = totals[totals["player_id"] == player_id]
    if len(mine):
        line = game_stats.stat_line(mine.iloc[0])
    from Game import playbook_learning
    playbook = playbook_learning.player_mastery(player_id) if own else None          # maîtrise du playbook : vos joueurs seulement
    hurt = [{"year": i.get("year", save.get("year")), "week": i.get("week"), "preseason": i.get("preseason"), "part": i.get("part"), "weeks": int(i.get("weeks", 0)), "lost": i.get("lost") or {}}
            for i in (save.get("injuries") or []) if i.get("player_id") == player_id]
    detail = {"injury_history": hurt, "info": info, "attributes": out, "key": key, "eval": ev, "contract": contract, "form": form, "season_line": line,
              "stats": stats_view.player_log(player_id, save["year"]), "playbook": playbook}
    if not is_prospect:
        detail["history"] = _stats_history(player_id)
        from Game import hall_of_fame
        detail["tags"] = hall_of_fame.tags(player_id)                              # palmarès : MVP, titres, All-Pro, Pro Bowl
    if contract:
        from FootballEngine import view2d
        detail["figure"] = view2d.figure(contract["team"], player_id, p["position"])      # portrait : la figurine du match en 3D
    from Game import appearance
    body_row = appearance.of([player_id]).get(player_id)
    detail["measures"] = appearance.measures(body_row) if body_row else None
    from Draft import legends
    from Game import hype, memories
    from Game import pressroom
    detail["said"] = memories.safe(pressroom.said_of, save, player_id) if save else None        # ce que vous avez dit de lui devant la presse
    detail["press"] = memories.safe(hype.past, player_id)                       # ce que la presse avait promis avant sa draft
    detail["story"] = legends.public(player_id)                                  # personnage emblématique : surnom, accroche, lien (faits publics)
    from Game import stories
    detail["life"] = memories.safe(stories.of, save, player_id)                  # son histoire, chapitre par chapitre
    if is_prospect:
        from Game import prospect_view                      # jamais scouté : seulement une lettre, pas de notes ni d'attributs
        prospect_view.mask_detail(save, player_id, detail, durability=p.get("durability"))
        from Game import personas
        if personas.enabled(save):
            detail["persona"] = {"tags": [], "nickname": personas.nickname(player_id), "origin": "", "mine": False,
                                 "hint": personas.hint(player_id, save["team"], save["year"], p.get("drive", 60) or 60) if (detail.get("scouting") or {}).get("tier", 0) >= 4 else None}
        from Game import memories, special_skills
        detail["scenes"] = memories.safe(special_skills.scenes, save, player_id)
        from Game import traits
        detail["traits"] = traits.view(save, player_id, p["position"], scouted=(detail.get("scouting") or {}).get("tier", 0))
    else:
        from Game import traits
        detail["traits"] = traits.view(save, player_id, p["position"], 0 if pd.isna(p.get("age")) else float(p.get("age")), 0 if pd.isna(p.get("grade")) else float(p.get("grade")))
        from Game import conduct
        detail["conduct"] = conduct.player_history(player_id)                 # dossier public : incidents depuis son arrivée dans la ligue
        detail["suspended_weeks"] = conduct.suspended_weeks().get(player_id, 0)
        if own:
            from Game import body, dev_focus
            srow = status[status["player_id"] == player_id].iloc[0] if len(status) and (status["player_id"] == player_id).any() else None
            detail["body"] = body.view(player_id, float(p.get("durability", 75) or 75), srow)               # santé par zone du corps
            from FootballEngine import knowledge as KN_
            ex = 0.0 if pd.isna(p.get("exp")) else float(p.get("exp"))
            ex = ex if ex > 0 else max(0.0, float(p.get("age", 22)) - 22.0)
            detail["locker"] = None if not chemistry.on() else {"morale": None if srow is None or "morale" not in srow.index or pd.isna(srow["morale"]) else round(float(srow["morale"])),
                                "leadership": chemistry.label(KN_.leadership(player_id, ex), chemistry.LEAD_CUTS), "sensitivity": chemistry.label(KN_.sensitivity(player_id)),
                                "captain": player_id in (save.get("captains") or [])}
            detail["wear"] = None if srow is None or "wear" not in srow.index else round(float(srow["wear"] or 0), 0)
            detail["dev_focus"] = {**dev_focus.view(save), "current": (save.get("dev_focus") or {}).get(player_id, dev_focus.DEFAULT)}      # focus d'intersaison
            from Game import position_change
            detail["conversion"] = position_change.view(save, player_id)
        from Game import rookie_reveal
        rookie_reveal.mask_detail(save, player_id, detail)                      # rookie de cette classe pas encore connu : palier de scouting
        if "scouting" not in detail:                                            # traits cachés lus par vos scouts (leur note mentale fixe la marge d'erreur)
            from Game import hidden_read
            ex_ = 0.0 if pd.isna(p.get("exp")) else float(p.get("exp"))
            detail["hidden_est"] = hidden_read.estimate(save["team"], player_id, scouts.get(f"{p['position']}_mental", 5), ex_ if ex_ > 0 else max(0.0, float(p.get("age", 22)) - 22.0), own, seen)
        from Game import memories, personas
        if personas.enabled(save):
            detail["persona"] = {**personas.view(player_id), "mine": bool(own)}              # réputation : tags observés, surnom
        from Game import record_watch
        detail["record"] = memories.safe(record_watch.of_player, save, player_id)          # un record ou un palier à portée
        from Game import special_skills
        detail["scenes"] = memories.safe(special_skills.scenes, save, player_id)          # ce que vos compétences permettent avec lui
        if memories.enabled(save):
            detail["memories"] = memories.safe(memories.of_person, player_id) or []      # ses souvenirs les plus forts (rien si rien de marquant)
        k = conduct.known_character(player_id)                                  # le niveau reste caché tant que vous ne l'avez pas appris
        if k:
            detail["character"] = {**conduct.level_info(k["level"]), "source": k["source"]}
    return detail


def release_player(save, player_id):
    """Coupe un joueur de votre effectif. Retourne la masse salariale morte laissée à votre charge."""
    from Game import skill_tree
    dead = release_contract(save["team_index"], player_id, save["year"], skill_tree.WIZARD if skill_tree.owns(save, "cap_wizard") else 1.0)
    return {"ok": True, "dead_cap": dead, "claimed_by": _waiver_claim(save, player_id)}


def _waiver_claim(save, player_id):
    """Waivers : une équipe IA peut réclamer le joueur que vous venez de couper (selon son niveau à son poste). Retourne l'équipe ou None."""
    import zlib
    from Game import roster_flags
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    row = ratings[ratings["player_id"] == player_id]
    if row.empty:
        return None
    pos = row.iloc[0]["position"]
    same = ratings[ratings["position"] == pos]["grade"]
    fraction = float((same > row.iloc[0]["grade"]).mean())
    rng = np.random.default_rng(zlib.crc32(f"claim-{save['year']}-{save.get('week', 0)}-{player_id}".encode()))
    if rng.random() >= roster_flags.claim_probability(fraction):
        return None
    teams = teams_info()["Team"].tolist()
    rt = pd.read_csv("Rosters/roster_table.csv")
    sizes = rt.groupby("team").size()
    options = [i for i, t in enumerate(teams) if t != save["team"] and sizes.get(i, 0) < OFFSEASON_ROSTER_LIMIT]
    if not options:
        return None
    ti = int(rng.choice(options))
    _commit(ti, player_id, int(economy.min_salary(save["year"])), 1)
    return teams[ti]


DEPTH_PATH = "Rosters/depth_chart.csv"
DEPTH_ELIGIBLE = {"FB": ("FB", "RB", "TE")}          # postes qui peuvent figurer Ã  la composition d'un poste : le fullback peut Ãªtre un RB ou un TE (sans pÃ©nalitÃ© de poste), sans quitter leur groupe


def _depth_table():
    return pd.read_csv(DEPTH_PATH) if os.path.exists(DEPTH_PATH) else pd.DataFrame(columns=["team", "position", "rank", "player_id"])


def depth_chart(save):
    """
    Composition de votre équipe par poste : l'ordre choisi (ou, à défaut, le classement par note) ; les `n` premiers sont
    titulaires. Un poste sans ordre choisi est géré automatiquement par le moteur (meilleurs joueurs d'abord).
    """
    team, ti = save["team"], save["team_index"]
    ratings = roles.add_roles(pd.read_csv("Players/all_players_ratings.csv"))[["player_id", "name", "position", "age", "role"]]
    rt = pd.read_csv("Rosters/roster_table.csv")
    mine = rt[rt["team"] == ti].merge(ratings, left_on="player", right_on="player_id")
    inactive = {p for p, f in load_flags().items() if f in ("IR", "PS")}
    mine = mine[~mine["player_id"].isin(inactive)]                    # un joueur à l'IR ou à l'équipe d'entraînement ne joue pas
    ev = _eval_for_team(team)
    mine["grade"] = mine["player_id"].map(ev["Grade"])
    status = load_status()
    injured = status.drop_duplicates("player_id").set_index("player_id")["injured_weeks"].to_dict() if len(status) else {}
    depth = _depth_table()
    depth = depth[depth["team"] == team]
    youth_pref = save.get("depth_youth")                              # votre préférence jeunes / vétérans pour la composition automatique (None : celle du head coach)
    out = {}
    for pos in [p for p in POSITIONS if p not in ("K", "P", "LS")]:          # un seul K, P et LS : composition gérée par le depth chart des équipes spéciales
        order = depth[depth["position"] == pos].sort_values("rank")["player_id"].tolist()
        allowed = DEPTH_ELIGIBLE.get(pos, (pos,))
        group = mine[mine["position"] == pos].copy()
        if len(allowed) > 1:                                          # les joueurs d'un autre poste que vous y avez placÃ©s
            group = mine[(mine["position"] == pos) | (mine["player_id"].isin(order) & mine["position"].isin(allowed))].copy()
        custom = bool(order)
        rank = {pid: i for i, pid in enumerate(order)}
        group["_rank"] = group["player_id"].map(rank).fillna(10_000)
        group["_sel"] = group["grade"].fillna(0) + (youth_bonus(group["age"], youth_pref) if youth_pref is not None and not custom else 0.0)     # même règle que le moteur
        group = group.sort_values(["_rank", "_sel"], ascending=[True, False])
        if not custom and pos in roles.SLOTS:                          # composition automatique : chaque rôle à son emplacement (LT, LG, C...)
            rows = group.fillna({"grade": 0}).to_dict("records")
            group = pd.DataFrame(roles.auto_order(pos, rows))
        out[pos] = {"custom": custom, "starters": economy.STARTERS.get(pos, 1), "slots": roles.SLOTS.get(pos),
                    "eligible": [{"player_id": r.player_id, "name": r.name, "position": r.position} for r in mine[mine["position"].isin(allowed) & (mine["position"] != pos) & ~mine["player_id"].isin(group["player_id"])].itertuples()] if len(allowed) > 1 else [],
                    "players": [{"player_id": r.player_id, "name": r.name, "age": int(r.age), "role": r.role or None, "position": r.position,
                                 "grade": None if pd.isna(r.grade) else round(float(r.grade), 1),
                                 "injured_weeks": int(injured.get(r.player_id, 0))} for r in group.itertuples()]}
    return out


def set_depth(save, position, order):
    """Fixe l'ordre de vos joueurs à un poste (liste d'identifiants, titulaires d'abord)."""
    rt = pd.read_csv("Rosters/roster_table.csv")
    ratings = pd.read_csv("Players/all_players_ratings.csv").set_index("player_id")
    mine = set(rt[rt["team"] == save["team_index"]]["player"])
    if position not in POSITIONS:
        raise ValueError("Unknown position.")
    if len(set(order)) != len(order) or not all(p in mine and ratings.loc[p, "position"] in DEPTH_ELIGIBLE.get(position, (position,)) for p in order):
        raise ValueError("This list contains a player who is not on your roster at this position.")
    depth = _depth_table()
    depth = depth[~((depth["team"] == save["team"]) & (depth["position"] == position))]
    rows = pd.DataFrame({"team": save["team"], "position": position, "rank": range(len(order)), "player_id": order})
    pd.concat([depth, rows], ignore_index=True).to_csv(DEPTH_PATH, index=False)
    return {"ok": True}


def set_depth_youth(save, youth):
    """Préférence de composition automatique (0 vétérans ... 100 jeunes ; None : celle du head coach) pour les postes dont vous n'avez pas fixé l'ordre."""
    from FootballEngine import roster as R
    value = None if youth is None else max(0.0, min(100.0, float(youth)))
    save["depth_youth"] = value
    rows = R.team_youth()
    rows.pop(save["team"], None)
    if value is not None:
        rows[save["team"]] = value
    pd.DataFrame({"Team": list(rows), "youth": list(rows.values())}).to_csv(R.YOUTH_PATH, index=False)
    write_save(save)
    return {"ok": True, "depth_youth": value}


def reset_depth(save, position):
    depth = _depth_table()
    depth[~((depth["team"] == save["team"]) & (depth["position"] == position))].to_csv(DEPTH_PATH, index=False)
    return {"ok": True}


def st_depth(save):
    """
    Depth chart des équipes spéciales de votre équipe : six phases de 11 cases (FootballEngine/special_teams.py). Une case fixée à la main garde son joueur ;
    les autres sont remplies automatiquement. Pour chaque case : le joueur retenu, sa connaissance de la phase et son aptitude, et les candidats classés par aptitude.
    """
    from FootballEngine import roster as R
    inactive = {p for p, f in load_flags().items() if f in ("IR", "PS")}
    return st_view(R.load_team(save["team"]), inactive)


def st_view(team, inactive=(), plan=None):
    """Les six phases d'une équipe chargée (`plan` : alignements déjà calculés, en plein match). Les joueurs blessés pendant le match ne sont plus proposés."""
    from FootballEngine import special_teams as ST
    chosen = ST.load_depth().get(team.name, {})
    everyone = [p for lst in team.players.values() for p in lst if p.id not in inactive and not getattr(p, "out", False)]
    rk = ST.ranks(team)
    out = {}
    for phase in ST.PHASES:
        auto = dict(plan[phase] if plan else ST.auto_unit(team, phase, chosen.get(phase)))
        slots = []
        for name, role in ST.SLOTS[phase]:
            p = auto.get(name)
            cands = []
            if role in ST.ROLE_WEIGHTS:
                ranked = sorted(everyone, key=lambda q: -ST.fitness(q, phase, role, rk.get(q.id, 99)))[:25]
                cands = [{"player_id": q.id, "name": q.name, "position": q.position, "grade": round(q.grade, 1), "fit": round(ST.fitness(q, phase, role, rk.get(q.id, 99)), 1),
                          "knowledge": round(ST.st_mastery(q, phase)), "starter": rk.get(q.id, 99) < ST.STARTERS.get(q.position, 0),
                          "tackle": round(q["tackle"]), "speed": round(q["speed"]), "suggested": bool(p is not None and q.id == p.id)} for q in ranked]
            slots.append({"slot": name, "role": role, "fixed": name in (chosen.get(phase) or {}), "specialist": role not in ST.ROLE_WEIGHTS,
                          "player": None if p is None else {"player_id": p.id, "name": p.name, "position": p.position, "grade": round(p.grade, 1),
                                                           "knowledge": round(ST.st_mastery(p, phase)), "exposure": round(ST.star_cost(p, phase), 1)},
                          "candidates": cands})
        out[phase] = {"label": ST.LABELS[phase], "slots": slots, "custom": bool(chosen.get(phase))}
    return out


def st_suggestions(save):
    """
    Conseils du staff pour les équipes spéciales : remplaçants à utiliser (surtout les attaquants qui plaquent), titulaires exposés sans nécessité, phases mal connues
    et réglage d'entraînement conseillé (voir training.st_advice). Rien n'est fait à votre place.
    """
    from FootballEngine import roster as R
    from FootballEngine import special_teams as ST
    from Game import training
    team = R.load_team(save["team"])
    chosen = ST.load_depth().get(save["team"], {})
    prof = ST.profile(team, chosen)
    rk = ST.ranks(team)
    inactive = {p for p, f in load_flags().items() if f in ("IR", "PS")}
    field = [p for lst in team.players.values() for p in lst if p.id not in inactive and p.position not in ST.SPECIALIST]
    weakest = {}                                           # le moins bon joueur aligné dans chaque rôle : un remplaçant n'est conseillé que s'il fait mieux
    byid = {p.id: p for p in field}
    for pid, e in prof.items():
        for role in set(e["roles"]):
            if pid in byid:
                weakest[role] = min(weakest.get(role, 1e9), ST.skill(byid[pid], role))
    unused = []
    for p in field:
        if p.id in prof or rk.get(p.id, 99) < ST.STARTERS.get(p.position, 0):
            continue
        role, val = ST.aptitude(p)
        if val <= weakest.get(role, 0.0):
            continue
        unused.append({"player_id": p.id, "name": p.name, "position": p.position, "role": role, "aptitude": round(val, 1), "tackle": round(p["tackle"]), "speed": round(p["speed"]),
                       "note": ("Offensive player who tackles" if p.position in ("RB", "WR", "TE") and p["tackle"] >= 55 else "Backup with no special-teams role")})
    unused.sort(key=lambda x: -x["aptitude"])
    exposed = [{"player_id": pid, "name": next(q.name for q in field if q.id == pid), "phases": e["phases"]} for pid, e in prof.items() if e["starter"] and len(e["phases"]) >= 3]
    know = {}
    for phase in ST.PHASES:
        vals = [ST.st_mastery(p, phase) for _, p in ST.unit(team, phase, chosen) if p.position not in ST.SPECIALIST]
        know[phase] = round(sum(vals) / len(vals)) if vals else 0
    return {"unused_backups": unused[:8], "exposed_starters": exposed, "knowledge": know, "training": training.st_advice(save, know), "blocks": ST.block_outlook(team)}


def set_st_depth(save, phase, slot, player_id):
    """Fixe le joueur d'une case des équipes spéciales (player_id vide : la case redevient automatique)."""
    from FootballEngine import special_teams as ST
    if phase not in ST.PHASES or slot not in dict(ST.SLOTS[phase]):
        raise ValueError("Unknown special teams slot.")
    if dict(ST.SLOTS[phase])[slot] not in ST.ROLE_WEIGHTS:
        raise ValueError("This slot is held by the specialist (kicker, punter, long snapper).")
    rows = pd.read_csv(ST.DEPTH_PATH, dtype=str) if os.path.exists(ST.DEPTH_PATH) else pd.DataFrame(columns=["team", "phase", "slot", "player_id"])
    rows = rows[~((rows["team"] == save["team"]) & (rows["phase"] == phase) & (rows["slot"] == slot))]
    if player_id:
        rt = pd.read_csv("Rosters/roster_table.csv")
        if player_id not in set(rt[rt["team"] == save["team_index"]]["player"]):
            raise ValueError("This player is not on your roster.")
        rows = rows[~((rows["team"] == save["team"]) & (rows["phase"] == phase) & (rows["player_id"] == player_id))]      # un joueur par case dans la phase
        rows = pd.concat([rows, pd.DataFrame([{"team": save["team"], "phase": phase, "slot": slot, "player_id": player_id}])], ignore_index=True)
    rows.to_csv(ST.DEPTH_PATH, index=False)
    return {"ok": True}


def reset_st_depth(save, phase=None):
    from FootballEngine import special_teams as ST
    if os.path.exists(ST.DEPTH_PATH):
        rows = pd.read_csv(ST.DEPTH_PATH, dtype=str)
        drop = (rows["team"] == save["team"]) & ((rows["phase"] == phase) if phase else True)
        rows[~drop].to_csv(ST.DEPTH_PATH, index=False)
    return {"ok": True}


def set_roster_flag(save, player_id, flag):
    """Place un joueur sur la liste des blessés (IR), à l'équipe d'entraînement (PS), ou le réactive (flag = None)."""
    rt = pd.read_csv("Rosters/roster_table.csv")
    if not ((rt["team"] == save["team_index"]) & (rt["player"] == player_id)).any():
        raise ValueError("This player is not on your roster.")
    flags = load_flags()
    if flag in (None, "", "ACTIVE"):
        flags.pop(player_id, None)
        write_flags(flags)
        return {"ok": True}
    ratings = pd.read_csv("Players/all_players_ratings.csv").set_index("player_id")
    status = load_status()
    injured = status.drop_duplicates("player_id").set_index("player_id")["injured_weeks"].to_dict() if len(status) else {}
    mine_ids = set(rt[rt["team"] == save["team_index"]]["player"])
    ps_count = sum(1 for p, f in flags.items() if f == "PS" and p in mine_ids)
    ok, why = roster_flags.validate(flag, int(injured.get(player_id, 0)), int(ratings.loc[player_id, "exp"]), flags.get(player_id), ps_count)
    if not ok:
        raise ValueError(why)
    flags[player_id] = flag
    write_flags(flags)
    return {"ok": True}


def progression_view(save):
    """Évolution de vos joueurs d'une saison à l'autre selon vos scouts : (note, potentiel) avant / après la progression."""
    if not os.path.exists(progression_report.SNAPSHOT_PATH):
        return {"available": False, "players": []}
    before = pd.read_csv(progression_report.SNAPSHOT_PATH)
    before = before[before["Team"] == save["team"]]
    ev = pd.read_csv("Teams/team_players_evaluation.csv")
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    table = progression_report.compare(before, ev[ev["Team"] == save["team"]].drop_duplicates("player_id"), ratings)
    rt = pd.read_csv("Rosters/roster_table.csv")
    table = table[table["player_id"].isin(set(rt[rt["team"] == save["team_index"]]["player"]))] if len(table) else table
    if not len(table):
        return {"available": False, "players": []}
    cols = ["player_id", "name", "position", "age", "grade_before", "grade_after", "delta_grade", "potential_before", "potential_after", "delta_potential"]
    return {"available": True, "players": _fmt(table[cols].round(1))}
