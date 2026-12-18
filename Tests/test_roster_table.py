import pandas
def rosters_test():
    rosters = pandas.read_csv("Rosters/full_roster.csv")
    #assert rosters['player'].is_unique == True
    roster_count = rosters.groupby(['team']).count().reset_index()
    #assert roster_count[roster_count['team'] > 53].shape[0] == 0

    salary_cap = pandas.read_csv("Rosters/contracts.csv")
    assert salary_cap.shape[0] == rosters.shape[0]
    salary_cap = salary_cap.groupby(['Team']).sum().reset_index()
    #assert salary_cap[salary_cap['Offer'] > 200_000_000].shape[0] == 0
