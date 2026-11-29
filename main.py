import Draft
import Draft.draft
import Draft.draft_preparation
import Draft.draftboard
import Draft.generate_all_prospects
import Draft.generate_prospects_potential
import Draft.initial_draft
import Players.generate_potential
import Players.players_progression
import Teams.team_players_eval
import Players
import Players.generate_all
import Draft.generate_draft_order
from Rosters import rosters_functions
from Teams import team_needs_generate
from Games import generate_schedule, play_season
from Tests import test_roster_table
from Coaches import create_coaches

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


def nfl_draft(year):
    print(f"📋 Starting {year} NFL Draft...")
    Draft.generate_all_prospects.main()
    Draft.generate_prospects_potential.main()
    team_needs_generate.main()
    Draft.draftboard.main()
    Draft.draft_preparation.main()
    Draft.generate_draft_order.main(year=year)
    Draft.draft.main(trading=True)
    print(f"✅ {year} NFL Draft Completed.")


def season(year=2024):
    print(f"🏆 Starting {year} Season Simulation...")
    print("Filling Rosters")
    rosters_functions.fill_roster_all_teams()
    print("Making Roster Cuts")
    rosters_functions.all_teams_roster_cuts(53)
    test_roster_table.rosters_test()
    print("TEST PASSED WOOHOO")
    print("Generating Schedule")
    generate_schedule.main(year)
    print("Start Regular Season")
    play_season.play_season(year)
    play_season.compute_standings(year)
    play_season.compute_playoffs_seeding(year)

    print("🎯 Playing Playoffs...")
    play_season.play_wildcard_round(year)
    play_season.play_divisional_round(year)
    play_season.play_conference_championships(year)
    play_season.play_super_bowl(year)
    print(f"✅ {year} Season Completed.")


def offseason(year):
    print(f"🌱 Starting {year} Offseason...")
    create_coaches.coaches_offseason(year)

    
    Players.players_progression.retire_players()
    test_roster_table.rosters_test()
    Players.players_progression.main()
    test_roster_table.rosters_test()
    Teams.team_players_eval.main()
    test_roster_table.rosters_test()
    rosters_functions.resign_players_all_team()
    print("resigning")
    test_roster_table.rosters_test()
    rosters_functions.update_contracts()
    print("update contracts")
    test_roster_table.rosters_test()
    rosters_functions.conduct_free_agency()
    print("Free agency")
    test_roster_table.rosters_test()
    nfl_draft(year)
    print(f"✅ {year} Offseason Completed.")


# ============ MAIN PIPELINE ============

def full_simulation():
    print("🚀 Starting Full Simulation...")
    initial_draft()

    for year in range(2024, 2028):
        print(f"\n======================")
        print(f"📅 SIMULATING YEAR {year}")
        print(f"======================")

        season(year)
        offseason(year + 1)

    print("🏁 Simulation Completed Successfully.")


# ============ ENTRY POINT PROTECTION ============

if __name__ == "__main__":
    rosters_functions.resign_players_all_team()
    print("resigning")
    test_roster_table.rosters_test()
   