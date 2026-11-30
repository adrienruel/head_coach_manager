"""
Draft automatique (sans équipe humaine) : toutes les équipes sont gérées par l'IA.

La logique (tableaux de draft, échanges de picks, contrats de rookies, mise à jour du capital de picks) vit dans
Draft/session.py et Draft/trading.py : c'est la même que dans le jeu (Game/). Ce module ne fait que l'orchestrer et,
si `fast_mode` est faux, commenter la draft pick par pick.
"""
import time

import pandas as pd

from Draft import trading as trading_logic
from Draft.session import DraftSession


def main(fast_mode=True, trading=True, year=None):
    capital = pd.read_csv("Rosters/draft_capital.csv")
    if year is None:
        year = int(capital["Year"].min())
    # les picks futurs valent la moyenne de leur tour (voir Draft/trading.py)
    capital = trading_logic.refresh_future_values(capital, year, pd.read_csv("Draft/picks_value.csv"))
    capital.to_csv("Rosters/draft_capital.csv", index=False)

    save = {"team": None, "year": year, "draft": {"picks": [], "finished": False}}
    session = DraftSession(save)
    session.allow_trades = trading

    def narrate(pick):
        if fast_mode:
            return
        print(f"Avec le pick n°{pick['pick']} de la draft {year}, les {pick['team']} sélectionnent {pick['name']} ({pick['position']})")
        time.sleep(1)

    session.simulate_all(narrate)

    for t in session.draft["trades"]:
        print(f"Échange : les {t['seller']} cèdent le pick n°{t['pick']} aux {t['buyer']} contre {', '.join(t['received'])}")

    recap = session.recap()
    prospects = pd.read_csv("Draft/all_prospects_espn.csv")
    prospects = prospects.drop(columns=[c for c in prospects.columns if c.startswith("Unnamed") or c in ("position", "player_id")])
    recap.merge(prospects, how="left", on="name").to_csv("Draft/draft_recap.csv", index=False)
    pd.DataFrame(session.draft["trades"]).to_csv("Draft/trade_log.csv", index=False)

    trading_logic.rollover_capital(session.capital, year).to_csv("Rosters/draft_capital.csv", index=False)
    from Teams import team_needs_generate
    team_needs_generate.main()
    return recap
