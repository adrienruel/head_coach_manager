"""
Modes de jeu, à la OOTP.

  gm        vous gérez l'effectif (re-signatures, free agency, draft, échanges, contrats) et le staff (marché des coachs, scout,
            physio) ; un coach IA fait la composition, le plan de match et les entraînements ;
  coach     vous gérez la composition, le plan de match et les entraînements ; un GM IA gère contrats, free agency, draft, staff et
            effectif, et l'intersaison se déroule automatiquement ;
  gm_coach  vous gérez tout (mode par défaut, celui des sauvegardes d'avant les modes).

`controls_gm` / `controls_coach` disent si vous tenez ces deux rôles ; quand vous n'en tenez pas un, l'IA le fait pour votre équipe.
"""
DEFAULT = "gm_coach"
MODES = {
    "gm": {"label": "GM", "detail": "Vous gérez l'effectif, les contrats, la draft, les échanges et le staff. Un coach IA fait la composition, "
                                    "le plan de match et les entraînements."},
    "coach": {"label": "Coach", "detail": "Vous gérez la composition, le plan de match et les entraînements. Un GM IA gère contrats, free agency, "
                                          "draft, échanges et staff : l'intersaison se déroule toute seule."},
    "gm_coach": {"label": "GM + Coach", "detail": "Vous gérez tout : effectif, staff, composition, plan de match."},
}


def mode_of(save):
    mode = (save or {}).get("mode") or DEFAULT
    return mode if mode in MODES else DEFAULT


def controls_gm(save):
    return mode_of(save) in ("gm", "gm_coach")


def controls_coach(save):
    return mode_of(save) in ("coach", "gm_coach")


def listing():
    return [{"id": k, **v} for k, v in MODES.items()]
