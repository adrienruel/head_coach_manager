"""
Le travail que les statistiques classiques ne montrent pas, crédité action par action : blocs de la ligne (pressions et sacks concédés, duels de course gagnés), pressions des rushers,
couverture (ballons lancés sur un défenseur, yards et touchdowns concédés, passes défendues). C'est ce qui permet de juger un OL ou un CB sur sa saison (Game/production.py).

Moteur 2D : ce qui s'est vraiment passé (les duels de l'action). Moteur abstrait : l'action n'a pas de duels, seulement un résultat ; les responsables sont tirés d'après les
joueurs en présence et ce résultat. Le tirage est à part (`game._credit_rng`) : il ne change aucun match.
"""
import math

FIELDS = ["pass_blocks", "press_allowed", "sacks_allowed", "run_blocks", "run_wins", "pressures", "cov_targets", "cov_cmp", "cov_yds", "cov_td", "pds"]
# moteur abstrait : réglé sur les duels du moteur 2D (Tests/test_production.py)
LINE_SHARE = 0.91                       # part des pressions qui viennent d'un homme bloqué par la ligne (le reste : un blitzeur libre, un RB ou un TE)
BLAME_SCALE = 12.0                      # points d'écart (rusher - bloqueur) qui multiplient par e la chance d'être celui qui a cédé
RUN_BASE, RUN_SCALE, RUN_YARD = 2.5, 16.0, 0.12       # duel de course : chance de le gagner (logistique) selon l'écart de niveau, puis selon les yards de l'action
PD_RATE = 0.27                          # part des passes incomplètes sur un défenseur qui sont défendues (le reste : ballon mal lancé ou lâché)


def _pb(p):
    return p.mix(pass_block_footwork=.5, pass_block_strenght=.5)


def _rv(p):
    return p.mix(pass_rush_technique=.55, pass_rush_strength=.45)


def _rb(p):
    return p.mix(run_block_strength=.5, run_block_footwork=.5)


def _shed(p):
    return p.mix(block_shedding=.5, strength=.3, tackle=.2)


def _pick(rng, items, weights):
    x = rng.random() * sum(weights)
    for it, w in zip(items, weights):
        x -= w
        if x <= 0:
            return it
    return items[-1]


def on_pass(game, off, dfn, res, off_team, def_team):
    """Protection : une fois par passe, sack ou course du QB pressé. À appeler quand l'action compte (pas de pénalité)."""
    rng = game._credit_rng
    for o in off.ol:
        game._bump(o, off_team, pass_blocks=1)
    sack = res.kind == "sack"
    if sack or "pressure" in res.flags:
        if res.work is not None:
            blame, by = res.work.get("blame"), res.work.get("by")
        else:
            by = res.defender if sack else _pick(rng, dfn.dl + dfn.lb, [math.exp(_rv(d) / BLAME_SCALE) * (1.0 if d in dfn.dl else 0.12) for d in dfn.dl + dfn.lb]) if dfn.dl else None
            blame = _pick(rng, off.ol, [math.exp(-_pb(o) / BLAME_SCALE) for o in off.ol]) if off.ol and rng.random() < LINE_SHARE else None
        if by is not None:
            game._bump(by, def_team, pressures=1)
        if blame is not None:
            game._bump(blame, off_team, press_allowed=1, sacks_allowed=int(sack), pass_blocks=int(blame not in off.ol))       # un TE ou un RB resté bloquer : son bloc est compté ici


def on_target(game, res, yards, td, def_team):
    """Couverture : le défenseur le plus proche du receveur visé."""
    d = res.defender
    if d is None:
        return
    done = res.kind == "complete"
    broken = res.kind == "interception" or res.kind == "incomplete" and not res.dpi and (res.work["broken"] if res.work is not None else game._credit_rng.random() < PD_RATE)
    game._bump(d, def_team, cov_targets=1, cov_cmp=int(done), cov_yds=int(yards) if done else 0, cov_td=int(done and td), pds=int(broken))


def on_run(game, off, dfn, res, yards, off_team):
    """Course : chaque bloqueur engagé a gagné son duel ou non."""
    if res.work is not None:
        for p, won in res.work.get("blocks", ()):
            game._bump(p, off_team, run_blocks=1, run_wins=int(won))
        return
    rng = game._credit_rng
    lead = [off.fb] if off.fb is not None else []
    for p in off.ol + off.tes + lead:
        front = dfn.dl if p in off.ol else dfn.lb or dfn.dl
        if not front:
            continue
        edge = _rb(p) - _shed(rng.choice(front))
        x = RUN_BASE + edge / RUN_SCALE + RUN_YARD * (max(-3, min(12, yards)) - 4.3)
        game._bump(p, off_team, run_blocks=1, run_wins=int(rng.random() < 1.0 / (1.0 + math.exp(-x))))


__all__ = ["FIELDS", "on_pass", "on_run", "on_target"]
