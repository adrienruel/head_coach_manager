import Draft
import Draft.generate_draft_order
import Draft.initial_draft
import Players.generate_potential
import Teams.team_players_eval
import Players
import Players.generate_all
from Rosters import rosters_functions
from Teams import team_needs_generate
from Coaches import create_coaches
from Game import headless

# ============ PHASES INDIVIDUELLES ============

def initial_draft():
    print("🏈 Initial Draft Phase Started...")
    create_coaches.generate_coaches(300,300,60,initial=True)
    create_coaches.initial_hire_coaches() 
    rosters_functions.init_table()
    rosters_functions.initiate_draft_capital()
    rosters_functions.create_full_table()
    team_needs_generate.main()
    Draft.generate_draft_order.main(initial=True)
    Players.generate_all.main()
    Players.generate_potential.main()
    Teams.team_players_eval.main()
    Draft.initial_draft.main()
    rosters_functions.apply_offers_to_all_players()
    print("✅ Initial Draft Completed.")


def full_simulation(first_year=2024, years=4):
    """
    Ligue complète sans équipe humaine : création de la ligue (draft initiale), puis `years` saisons avec, entre chacune,
    une intersaison complète. Les saisons et intersaisons passent par Game/headless.py : même code que dans le jeu.
    """
    print("🚀 Starting Full Simulation...")
    initial_draft()
    headless.simulate_years(first_year, years)
    print("🏁 Simulation Completed Successfully.")


# ============ ENTRY POINT PROTECTION ============

if __name__ == "__main__":
    full_simulation()
