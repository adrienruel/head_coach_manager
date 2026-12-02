"""
Marché des entraîneurs de l'intersaison (logique pure, sans fichiers) : enchères par tours et construction de staffs par l'IA.

Tours : 1 head coachs ; 2 coordinateurs (OC, DC, ST) ; 3 coachs de poste ; 4 tout poste encore vacant. À chaque tour chaque
équipe fait jusqu'à 3 offres par poste vacant (l'IA selon sa construction de staff, vous selon vos choix) ; chaque coach retient
l'offre qui lui plaît le plus (argent, niveau de l'équipe, philosophie proche du head coach, durée selon sa motivation) et
l'accepte si elle dépasse son seuil. Un coach pris ne revient pas sur le marché, un poste pourvu ferme les autres offres.

IA : un staff cohérent. Le head coach vient d'abord ; les coordinateurs et coachs de poste sont choisis pour leur note ET leur
proximité de philosophie avec le head coach (les coachs de poste aussi avec leur coordinateur), en respectant le budget (une
réserve est gardée pour les postes encore vacants) ; un head coach très bon en play calling peut cumuler le poste d'OC / DC.
"""
import numpy as np

from Coaches import coach_model as M

ROUNDS = 4
ROUND_ROLES = {1: ["HC"], 2: ["OC", "DC", "ST"], 3: ["QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB", "SCOUT", "PHYSIO"],
               4: ["HC", "OC", "DC", "ST", "QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB", "SCOUT", "PHYSIO"]}
ALL_ROLES = ROUND_ROLES[4]
OFFERS_PER_ROLE = 3
SHORTLIST = 12                     # candidats retenus avant le tirage des offres
SOFTMAX_TEMPERATURE = 5.0
PASSES_PER_ROUND = 8               # un tour se rejoue tant que des équipes trouvent preneur
MIN_RATING = 45.0
COHERENCE_POINTS = 60.0            # poids de la proximité de philosophie dans le choix de l'IA (points de note)
COST_POINTS = {"HC": 0.7, "OC": 1.5, "DC": 1.5, "ST": 3.0, "SCOUT": 3.0, "PHYSIO": 3.0}     # points de note retirés par million de salaire
POSITION_COST_POINTS = 3.0
CUMUL_SHARE = 0.4                  # un coach qui cumule un second poste touche 40 % du salaire demandé en plus
HC_DOUBLE_PLAY_CALLING = 72        # un head coach au moins aussi fort en play calling peut cumuler OC ou DC


def _cost_weight(role):
    return COST_POINTS.get(role, POSITION_COST_POINTS)


def fit_floor(round_no):
    return 0.9 if round_no <= 3 else 0.6


def vacancies(staff):
    """Postes vacants d'une équipe. staff : {rôle: coach_id}."""
    return [r for r in ALL_ROLES if r not in staff]


SCOUT_NEEDS_WEIGHT = 0.6           # poids de l'adéquation d'un scout aux besoins de l'équipe (points de note par point d'écart)


def ai_offers(team, roles, pool, staff, coaches_by_id, payroll, budget, appeal, year, round_no, rng, needs=None):
    """
    Offres d'une équipe IA pour les postes `roles` (déjà vacants) : liste de dicts {team, role, coach_id, salary, years}.
    pool : liste de coachs libres (Series / dicts) ; staff : {rôle: coach_id} actuel de l'équipe.
    """
    hc = coaches_by_id.get(staff.get("HC"))
    coords = {r: coaches_by_id.get(staff.get(r)) for r in ("OC", "DC")}
    open_roles = [r for r in ALL_ROLES if r not in staff]
    offers = []
    for role in roles:
        reserve = sum(M.ask_salary(55, r, year) * 0.8 for r in open_roles if r != role)
        room = budget - payroll - reserve
        scored = []
        for c in pool:
            primary, secondary = c["position"], c["secondary position"] if isinstance(c["secondary position"], str) else ""
            if M.fit_multiplier(role, primary, secondary) < fit_floor(round_no):
                continue
            rating = M.fit_rating(c, role, primary, secondary)
            if rating < MIN_RATING:
                continue
            reference = hc
            if role in M.OFFENSE_POSITIONS and coords["OC"] is not None:
                reference = coords["OC"]
            elif role in M.DEFENSE_POSITIONS and coords["DC"] is not None:
                reference = coords["DC"]
            align = M.alignment(c, reference, role)
            ask = M.ask_salary(rating, role, year)
            offer = ask * float(rng.uniform(1.0, 1.12))
            if offer > room:
                continue
            score = rating + COHERENCE_POINTS * (align - 0.5) - _cost_weight(role) * offer / 1e6
            if role == "SCOUT" and needs:
                from Coaches import scout_model
                score += SCOUT_NEEDS_WEIGHT * (scout_model.needs_score(c, needs) - rating)      # un scout bon aux postes qui manquent à l'équipe
            if role in ("OC", "DC") and hc is not None and M.side_of(hc["position"]) != "ST"                     and M.side_of(hc["position"]) != ("OFF" if role == "OC" else "DEF"):
                score += 4.0                                              # complète un head coach venu de l'autre côté du ballon
            if role == "HC":
                score -= 6.0 if (int(c["age"]) < 38 or int(c["age"]) > 68) else 0.0
                score -= 8.0 if c["position"] == "ST" else 0.0            # un head coach vient plutôt de l'attaque ou de la défense
            scored.append((score, c, offer))
        if role in ("OC", "DC") and hc is not None and hc["coach_id"] in staff.values():
            held = [r for r, cid in staff.items() if cid == hc["coach_id"]]
            if role not in held and len(held) == 1:
                eff = M.effective_attributes(hc, held + [role], role)
                rating = M.fit_rating(eff, role, hc["position"], hc["secondary position"] if isinstance(hc["secondary position"], str) else "")
                price = CUMUL_SHARE * M.ask_salary(rating, role, year)
                if rating >= MIN_RATING and price <= room:
                    # le head coach cumule le poste : cohérent par construction (c'est lui), économique, mais note réduite
                    scored.append((rating + COHERENCE_POINTS * 0.5 - _cost_weight(role) * price / 1e6, hc, price, True))
        scored.sort(key=lambda t: -t[0])
        shortlist = scored[:SHORTLIST]
        if len(shortlist) > OFFERS_PER_ROLE:
            # les équipes ne visent pas toutes les mêmes coachs : tirage pondéré par la note dans la liste courte
            w = np.exp((np.array([t[0] for t in shortlist]) - shortlist[0][0]) / SOFTMAX_TEMPERATURE)
            idx = rng.choice(len(shortlist), size=OFFERS_PER_ROLE, replace=False, p=w / w.sum())
            shortlist = [shortlist[i] for i in sorted(idx)]
        for entry in shortlist:
            score, c, offer = entry[0], entry[1], entry[2]
            if len(entry) > 3:
                offers.append({"team": team, "role": role, "coach_id": c["coach_id"], "salary": float(round(offer, -3)),
                               "years": int(rng.integers(2, 5)), "cumul": True})
                continue
            rating = M.fit_rating(c, role, c["position"], c["secondary position"] if isinstance(c["secondary position"], str) else "")
            years = int(rng.integers(3, 6)) if rating >= 70 and int(c["age"]) <= 62 else int(rng.integers(1, 4))
            offers.append({"team": team, "role": role, "coach_id": c["coach_id"], "salary": float(round(offer, -3)), "years": years})
    return offers


def resolve_round(offers, coaches_by_id, staffs, payrolls, budget, appeals, round_no, year):
    """
    Les coachs choisissent leur offre. staffs : {équipe: {rôle: coach_id}} (modifié) ; payrolls : {équipe: $} (modifié).
    Retourne (embauches, rapport) : embauches = liste d'offres acceptées ; rapport = {(équipe, rôle, coach_id): (statut, raison)}.
    """
    hires, report = [], {}
    by_coach = {}
    for o in offers:
        by_coach.setdefault(o["coach_id"], []).append(o)

    def rating_of(o):
        c = coaches_by_id[o["coach_id"]]
        return M.fit_rating(c, o["role"], c["position"], c["secondary position"] if isinstance(c["secondary position"], str) else "")

    order = sorted(by_coach, key=lambda cid: -max(rating_of(o) for o in by_coach[cid]))
    hired_ids = set()
    for cid in order:
        c = coaches_by_id[cid]
        best, best_u = None, -1.0
        for o in by_coach[cid]:
            key = (o["team"], o["role"], cid)
            team_staff = staffs.setdefault(o["team"], {})
            if o["role"] in team_staff:
                report[key] = ("annulée", "poste déjà pourvu")
                continue
            if cid in hired_ids and not o.get("cumul"):
                report[key] = ("refus", "a déjà signé ailleurs")
                continue
            if not o.get("cumul") and payrolls.get(o["team"], 0.0) + o["salary"] > budget:
                report[key] = ("refus", "budget du staff dépassé")
                continue
            rating = rating_of(o)
            if o.get("cumul"):
                u = 1.0
            else:
                ask = M.ask_salary(rating, o["role"], year)
                reference = coaches_by_id.get(team_staff.get("HC"))
                u = M.utility(c["motivation"], o["salary"], ask, o["years"], appeals.get(o["team"], 0.5), M.alignment(c, reference, o["role"]))
            if u > best_u:
                best, best_u = o, u
        if best is None:
            continue
        rating = rating_of(best)
        if not best.get("cumul") and best_u < M.reservation(rating, round_no):
            report[(best["team"], best["role"], cid)] = ("refus", M.refusal_reason(c["motivation"]))
            continue
        staffs[best["team"]][best["role"]] = cid
        payrolls[best["team"]] = payrolls.get(best["team"], 0.0) + best["salary"]
        if not best.get("cumul"):
            hired_ids.add(cid)
        hires.append(best)
        report[(best["team"], best["role"], cid)] = ("embauché", "")
        for o in by_coach[cid]:
            key = (o["team"], o["role"], cid)
            if key not in report:
                report[key] = ("refus", "a choisi une autre offre")
    for o in offers:
        report.setdefault((o["team"], o["role"], o["coach_id"]), ("refus", "a choisi une autre offre"))
    return hires, report
