"""
L'arbitrage des réponses (conférences de presse, scènes de presse, discours du samedi) : chaque choix a un prix, aucun ne bat les autres partout.

Axes d'une réponse (`fx`), tous du même ordre de grandeur (environ -2 à +2) :
  morale  le vestiaire       pop  les fans        owner  la patience du propriétaire      opp  ce que ça réveille chez l'adversaire du prochain match (positif = mauvais pour vous)
  player  un joueur précis   rival  « jab » ou « respect »     promise  une victoire promise     press  (selon le ton) la confiance du journaliste
Les règles, vérifiées par Tests/test_tradeoffs.py : une réponse neutre, sans aucun effet, ferme chaque liste ; toute autre réponse coûte quelque chose, aucune n'en domine une autre, et leur valeur totale reste proche (SPREAD).
Et ce qui marche s'use : le même ton, semaine après semaine, rapporte de moins en moins (`fresh`).
"""
TONE = {"own": 0.6, "praise": 0.4, "measured": 0.2, "confident": 0.2, "jab": 0.5, "respect": 0.3, "defend": -0.2, "callout": 0.4, "blame": 0.3, "deflect": -0.7}      # confiance des journalistes
OPP_SCALE, OWNER_SCALE, POP_SCALE = 4.0, 0.25, 0.65       # moral des joueurs adverses (un seul match), points de patience, points de popularité
WEIGHT = {"morale": 1.0, "pop": 1.0, "owner": 0.8, "opp": -0.7, "player": 0.15, "chem": 0.7, "learn": 6.0}
PROMISE, JAB, RESPECT, TRUST = -0.7, -0.3, 0.1, 0.5       # valeur moyenne d'une promesse (tenue une fois sur deux), d'une rivalité qui monte, qui retombe, de la confiance de la presse
SPREAD = 0.75
MEMORY, WEAR, WEAR_MAX = 6, 0.15, 0.5                     # réponses récentes prises en compte ; perte par répétition au-delà de deux


NEUTRAL = "neutral"                                       # la réponse sans effet, toujours la dernière de la liste


def value(tone, fx):
    """Valeur totale d'une réponse, pour l'équilibrage seulement (jamais affichée)."""
    v = sum(w * float(fx.get(k, 0.0)) for k, w in WEIGHT.items()) + TRUST * TONE.get(tone, 0.0)
    return v + (PROMISE if fx.get("promise") else 0.0) + {"jab": JAB, "respect": RESPECT}.get(fx.get("rival"), 0.0)


def axes(tone, fx):
    """Chaque axe orienté pour que plus soit mieux."""
    out = {k: float(fx.get(k, 0.0)) * (-1 if k == "opp" else 1) for k in WEIGHT}
    out.update(press=TONE.get(tone, 0.0), promise=-1.0 if fx.get("promise") else 0.0, rival={"jab": -1.0, "respect": 1.0}.get(fx.get("rival"), 0.0), burn=-1.0 if fx.get("burn") else 0.0)
    return out


def dominates(a, b):
    """La réponse `a` (ton, effets) fait-elle au moins aussi bien que `b` partout, et mieux quelque part ?"""
    x, y = axes(*a), axes(*b)
    return all(x[k] >= y[k] - 1e-9 for k in x) and any(x[k] > y[k] + 1e-9 for k in x)


def problems(name, options):
    """Défauts d'équilibre d'une question : liste de textes, vide si l'arbitrage tient."""
    last_tone, last_fx = options[-1]
    out = [] if last_tone == NEUTRAL and not last_fx else [f"{name}: pas de réponse neutre à la fin"]
    options = [o for o in options if o[0] != NEUTRAL]
    out += [f"{name}: {t} ne coûte rien" for t, fx in options if min(axes(t, fx).values()) >= 0]
    out += [f"{name}: {a[0]} domine {b[0]}" for a in options for b in options if a is not b and dominates(a, b)]
    vals = [value(t, fx) for t, fx in options]
    if max(vals) - min(vals) > SPREAD:
        out.append(f"{name}: écart de valeur {max(vals) - min(vals):.2f} ({', '.join(f'{t} {v:.2f}' for (t, _), v in zip(options, vals))})")
    return out


def fresh(log, tone):
    """Part des gains gardée quand ce ton revient trop souvent dans vos dernières réponses."""
    n = sum(e.get("tone") == tone for e in (log or [])[-MEMORY:])
    return max(WEAR_MAX, 1.0 - WEAR * max(0, n - 2))


def worn(fx, share):
    """Les gains s'usent, pas les coûts."""
    return {k: (v * share if isinstance(v, (int, float)) and not isinstance(v, bool) and (v < 0 if k == "opp" else v > 0) else v) for k, v in fx.items()}


def live(fx):
    """Les effets qui existent dans cette partie : sans cohésion, plus de moral ; sans apprentissage du playbook, plus de séances qui rapportent (Game/versions.py)."""
    from FootballEngine import knowledge as KN
    dead = (() if KN.module_on(KN.CHEMISTRY) else ("morale", "chem", "player", "players", "told", "opp", "opponent")) + (() if KN.module_on(KN.PLAYBOOK) else ("learn",))
    return {k: v for k, v in fx.items() if k not in dead} if dead else fx


def hints(tone, fx, who="him", opponent="your opponent", share=1.0):
    """Ce que la réponse déplace, en clair : [{"text", "good"}]."""
    if tone == NEUTRAL:
        return [{"text": "No effect", "good": None, "big": False}]
    out, fx = [], live(fx)

    def add(key, up, down, floor=0.15):
        v = float(fx.get(key) or 0.0)
        if abs(v) >= floor:
            out.append({"text": up if v > 0 else down, "good": (v > 0) != (key == "opp"), "big": abs(v) >= (4 if key == "player" else 0.8)})
    add("morale", "Locker room up", "Locker room down")
    add("pop", "Fans up", "Fans down")
    add("owner", "Owner up", "Owner down")
    add("player", f"{who} up", f"{who} down", 0.8)
    add("chem", "Cohesion up", "Cohesion down")
    add("learn", "Practices pay off more", "Practices pay off less", 0.03)
    add("opp", f"Fires up {opponent}", f"Cools down {opponent}")
    if fx.get("rival"):
        out.append({"text": "Rivalry heats up" if fx["rival"] == "jab" else "Rivalry cools down", "good": fx["rival"] != "jab", "big": False})
    if fx.get("promise"):
        out.append({"text": "Promise: win on Sunday", "good": False, "big": True})
    if abs(TONE.get(tone, 0.0)) >= 0.5:
        out.append({"text": "Press up" if TONE[tone] > 0 else "Press down", "good": TONE[tone] > 0, "big": False})
    if share < 1.0:
        out.append({"text": "They have heard this one before", "good": False, "big": False})
    return out or [{"text": "No effect", "good": None, "big": False}]
