"""
Le plan de cap d'une équipe sur deux ans, comme dans la vraie ligue : le plafond non dépensé se reporte sur la saison suivante.

Une équipe qui n'a pas de quoi jouer le titre (Game/team_mode.py) n'achète pas des titulaires pour gagner six matchs : elle met de l'argent de côté cette année, laisse partir ses
contrats chers et joue ses jeunes. L'année d'après, le report (core.carry_over) lui donne plus de plafond que les autres : elle se sert sur le marché.
Part mise de côté : 8 à 15 % du plafond, selon que le GM regarde loin ou non (future_orientation).

Le plan est décidé une fois par an, à l'ouverture des re-signatures : save["cap_plan"] = {"year", "teams": {équipe: {"phase", "save"}}}.
  saving    elle économise : ses dépenses (re-signatures, free agency, prolongations, échanges) s'arrêtent à `limit`
  spending  elle arrive avec un report : tout son plafond est à dépenser, et elle met le prix (free_agency.SPEND_BOOST)
Votre équipe n'a pas de plan tant que vous tenez les contrats : c'est à vous de choisir d'économiser.
"""
SAVE_MIN, SAVE_MAX = 0.08, 0.15          # part du plafond mise de côté : GM qui vit au jour le jour, GM qui regarde loin
SAVE_BELOW = 0.42                         # force estimée (0 à 1, team_mode.mode_score) sous laquelle on ne joue pas le titre : reconstruction, ou équipe moyenne qui n'y croit pas cette année
SPEND_FROM = 0.05                         # report (part du plafond) à partir duquel l'année est à la dépense
SPEND_PUSH = 0.6                          # envie de dépenser d'une équipe qui sort son report (0 à 1, voir team_mode.spend_pressure)
NOTES = {"saving": "saving cap room for next year", "spending": "cap room carried over from last year, ready to spend"}


def share(future_orientation):
    f = min(1.0, max(0.0, float(future_orientation) / 100.0))
    return SAVE_MIN + (SAVE_MAX - SAVE_MIN) * f


def decide(score, carry_share, future_orientation=50.0):
    """Plan d'une équipe : {"phase": "saving" | "spending", "save": part du plafond} ou None (elle dépense normalement)."""
    if carry_share >= SPEND_FROM:
        return {"phase": "spending", "save": 0.0}
    if score <= SAVE_BELOW:
        return {"phase": "saving", "save": round(share(future_orientation), 3)}
    return None


def ensure(save):
    """Décide le plan de l'année s'il ne l'est pas encore (ouverture des re-signatures)."""
    plan = save.get("cap_plan") or {}
    if plan.get("year") == save.get("year"):
        return plan["teams"]
    from Game import gm, modes, trade_api
    gms, carry, cap, out = gm.by_team(), save.get("cap_carry") or {}, float(save["cap"]), {}
    mine = save.get("team") if modes.handles(save, "contracts") else None
    for team, m in trade_api.TradeContext(save).modes().items():
        if team == mine:
            continue
        p = decide(m["score"], float(carry.get(team, 0.0)) / cap, (gms.get(team) or {}).get("future_orientation") or 50.0)
        if p:
            out[team] = p
    save["cap_plan"] = {"year": save["year"], "teams": out}
    return out


def of(save, team):
    plan = save.get("cap_plan") or {}
    return plan["teams"].get(team) if plan.get("year") == save.get("year") else None


def limit(save, team, cap):
    """Ce que l'équipe accepte de dépenser cette année sur un plafond de `cap` (report compris)."""
    p = of(save, team)
    return cap - p["save"] * float(save["cap"]) if p and p["phase"] == "saving" else cap


def limits(save, caps):
    return {t: limit(save, t, c) for t, c in caps.items()}


def push(save, team):
    p = of(save, team)
    return SPEND_PUSH if p and p["phase"] == "spending" else 0.0


def note(save, team):
    p = of(save, team)
    return NOTES[p["phase"]] if p else ""
