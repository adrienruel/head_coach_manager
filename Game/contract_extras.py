"""
Contrats : restructuration et option de 5e année des rookies de 1er tour.

  * restructuration : un contrat de 2 à 4 ans restants s'étire d'un an à montant total égal : le salaire annuel baisse
    (économie de plafond maintenant, une année de plus à payer) ; une fois par joueur et par saison ;
  * option de 5e année : à la fin du contrat de rookie d'un joueur choisi au 1er tour, l'équipe peut le retenir un an à 90 % de
    son prix de marché (moins cher que le franchise tag) ; il faut 3 saisons écoulées depuis sa draft.
"""
OPTION_RATIO = 0.90
OPTION_AFTER_SEASONS = 3
MAX_YEARS = 5


def restructure_terms(salary, years):
    """(nouveau salaire annuel, nouvelle durée) ou None si le contrat ne peut pas être restructuré."""
    years = int(years)
    if not 2 <= years < MAX_YEARS or salary <= 0:
        return None
    return int(round(float(salary) * years / (years + 1), -3)), years + 1


def option_available(first_round, player_id, year, years_left):
    """Le joueur a été choisi au 1er tour, son contrat de rookie se termine et 3 saisons se sont écoulées depuis sa draft."""
    drafted = first_round.get(player_id)
    return drafted is not None and int(years_left) <= 1 and int(year) - int(drafted) >= OPTION_AFTER_SEASONS


def option_price(ask):
    return float(round(float(ask) * OPTION_RATIO, -3))
