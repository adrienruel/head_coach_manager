"""
Qui une équipe IA signe : risque de blessure, risque de comportement et rapport qualité / prix, en plus de la note.

  * risque de blessure (0 à 1) : zones du corps abîmées (séquelles), durabilité, blessure en cours, historique de blessures, usure et âge ;
  * risque de comportement : le malus de caractère que l'équipe connaît du joueur (Game/conduct.CharacterView, selon la philosophie de son GM) rapporté au seuil de refus ;
  * rapport qualité / prix : un joueur qui demande plus que sa valeur de marché est moins attractif, un joueur qui demande moins l'est davantage (la loyauté
    d'un joueur qui re-signe baisse son prix : Game/economy.loyalty_factor).
Free agency : ces trois éléments baissent ou relèvent le montant maximal que l'équipe est prête à offrir (free_agency.resolve_week). Re-signatures : ils déplacent la note
avec laquelle l'équipe classe ses joueurs à garder (offseason.finish_resign). Aucun effet sur les joueurs de l'utilisateur.
"""
import numpy as np
import pandas as pd

INJURY_BID_W = 0.20            # un joueur à risque de blessure maximal : -20 % de l'offre maximale
BEHAVIOR_BID_W = 0.20          # idem pour un risque de comportement au seuil de refus
VFM_W = 0.5                    # sensibilité au rapport qualité / prix : un joueur qui demande 20 % de plus que sa valeur : -10 % d'offre
VFM_BOUNDS = (0.85, 1.12)
INJURY_GRADE_PTS = 3.0         # re-signature : points de note retirés à un joueur au risque de blessure maximal
VFM_GRADE_PTS = 4.0            # re-signature : points de note pour un prix 100 % sous le marché (borné à +/-2)
BEHAVIOR_REFUSAL = 6.0         # malus de caractère à partir duquel une équipe ne re-signe plus (conduct.RESIGN_REFUSAL)


def _clip01(x):
    return np.clip(x, 0.0, 1.0)


def injury_risk(durability, age, fragility=1.0, injured_weeks=0.0, injury_total=0.0, wear=0.0):
    """Risque de blessure d'un joueur, 0 (solide) à 1 (très exposé). Les paramètres peuvent être des tableaux."""
    if type(durability) is float and type(age) in (int, float) and type(injured_weeks) is float and (fragility, injury_total, wear) == (1.0, 0.0, 0.0) and durability == durability and injured_weeks == injured_weeks:
        clip = lambda x: 0.0 if x < 0.0 else 1.0 if x > 1.0 else x            # noqa: E731    un seul joueur (échanges) : le même calcul sans tableaux
        return clip(0.30 * 0.0 + 0.25 * clip((75.0 - durability) / 45.0) + 0.15 * 0.0 + 0.15 * clip(injured_weeks / 16.0) + 0.10 * 0.0 + 0.05 * clip((age - 29.0) / 8.0))
    body = _clip01((np.asarray(fragility, dtype=float) - 1.0) / 1.5)                 # zones du corps abîmées : même échelle que knowledge.fragility
    dura = _clip01((75.0 - np.asarray(durability, dtype=float)) / 45.0)
    history = _clip01(np.asarray(injury_total, dtype=float) / 40.0)
    current = _clip01(np.asarray(injured_weeks, dtype=float) / 16.0)
    tear = _clip01(np.asarray(wear, dtype=float) / 100.0)
    old = _clip01((np.asarray(age, dtype=float) - 29.0) / 8.0)
    return _clip01(0.30 * body + 0.25 * dura + 0.15 * history + 0.15 * current + 0.10 * tear + 0.05 * old)


def injury_risks(ratings, status=None, body=None):
    """Risque de blessure de chaque joueur de `ratings` (player_id, age, durability) : Series indexée par player_id. `status` : Players/player_status.csv ; `body` : séquelles par zone."""
    from FootballEngine import knowledge as KN
    df = ratings.drop_duplicates("player_id").set_index("player_id")
    st = status.drop_duplicates("player_id").set_index("player_id").reindex(df.index) if status is not None and len(status) else None
    body = body or {}
    ids = list(df.index)
    dur = pd.to_numeric(df["durability"], errors="coerce").fillna(70.0).values if "durability" in df else np.full(len(df), 70.0)
    frag = np.array([KN.fragility(KN.body_ratings(str(p), float(d), body.get(p))) for p, d in zip(ids, dur)])
    col = lambda name: st[name].fillna(0.0).values if st is not None and name in st.columns else np.zeros(len(df))      # noqa: E731
    risk = injury_risk(dur, df["age"].values, frag, col("injured_weeks"), col("injury_total"), col("wear"))
    return pd.Series(risk, index=ids)


def behavior_risk(penalty):
    """Risque de comportement vu par une équipe : son malus de caractère rapporté au seuil de refus (0 si rien de connu)."""
    return float(np.clip(float(penalty) / BEHAVIOR_REFUSAL, 0.0, 1.2))


def value_for_money(market, price):
    """Multiplicateur de l'offre selon le rapport qualité / prix : < 1 si le joueur demande plus que sa valeur de marché, > 1 s'il demande moins."""
    if price <= 0 or market <= 0:
        return 1.0
    return float(np.clip(1.0 + VFM_W * (market / price - 1.0), *VFM_BOUNDS))


def bid_factor(injury, behavior, market, asking):
    """Free agency : multiplicateur de l'offre maximale d'une équipe IA pour un agent libre (risques et rapport qualité / prix)."""
    return float(max(0.4, 1.0 - INJURY_BID_W * injury - BEHAVIOR_BID_W * behavior) * value_for_money(market, asking))


def resign_adjustment(injury, market, price):
    """Re-signature : points de note ajoutés (+) ou retirés (-) au classement d'un joueur à garder (risque de blessure et rapport qualité / prix de son prix de re-signature)."""
    vfm = float(np.clip(VFM_GRADE_PTS * (market / price - 1.0), -2.0, 2.0)) if price > 0 and market > 0 else 0.0
    return vfm - INJURY_GRADE_PTS * float(injury)


# Re-signature par l'équipe IA : le JOUEUR décide aussi de rester ou de tester le marché. Sa décision dépend de sa loyauté, de ses attentes croissantes (son prix de marché
# par rapport à son salaire actuel : un joueur sous-payé est tenté de partir) et de sa production de l'an passé (un joueur en forme sait ce qu'il vaut).
RESIGN_LEAVE_BASE = 0.26          # chance de base de tester le marché (loyauté 50, salaire au prix du marché, production normale)
RESIGN_LOYALTY_SLOPE = 0.22       # un joueur de loyauté 99 : 0,22 de moins ; de loyauté 5 : 0,22 de plus
RESIGN_EXPECT_SLOPE = 0.25        # par 100 % d'écart entre son prix de marché et son salaire actuel
RESIGN_PERF_SLOPE = 0.04          # production 100 : +0,04 ; production 0 : -0,04 (50 = attendu)
RESIGN_MORALE_SLOPE = 0.30        # moral de l'an dernier (0-100, 60 = neutre) : un joueur à 100 : 0,30 de moins ; à 20 : 0,30 de plus
RESIGN_PERF_GRADE_PTS = 1.5       # l'équipe aussi classe mieux un joueur en forme (points de note pour une production de 100)


def resign_leave_probability(loyalty, market, salary, production, morale=None):
    """Probabilité qu'un joueur en fin de contrat refuse de re-signer avec son équipe et parte sur le marché (0,03 à 0,85). `morale` : moral de la saison écoulée (60 = neutre)."""
    mood = 60.0 if morale is None or (isinstance(morale, float) and np.isnan(morale)) else float(morale)
    gap = float(np.clip(market / max(float(salary), 1.0) - 1.0, -0.5, 1.5)) if salary and market else 0.0
    prod = 50.0 if production is None or (isinstance(production, float) and np.isnan(production)) else float(production)
    p = (RESIGN_LEAVE_BASE + RESIGN_EXPECT_SLOPE * gap - RESIGN_LOYALTY_SLOPE * (float(loyalty) - 50.0) / 50.0
         + RESIGN_PERF_SLOPE * (prod - 50.0) / 50.0 - RESIGN_MORALE_SLOPE * (mood - 60.0) / 40.0)
    return float(np.clip(p, 0.03, 0.85))


def resign_performance_points(production):
    """Points de note ajoutés (+) ou retirés (-) au classement d'un joueur à garder selon sa production de l'an passé."""
    prod = 50.0 if production is None or (isinstance(production, float) and np.isnan(production)) else float(production)
    return RESIGN_PERF_GRADE_PTS * float(np.clip((prod - 50.0) / 50.0, -1.0, 1.0))
