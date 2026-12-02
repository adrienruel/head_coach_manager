"""
Mode interactif en console : vous pilotez une équipe (attaque, défense, 4e essai), l'IA joue l'autre.

    python -m FootballEngine.play Patriots Chiefs --user Patriots [graine]

Sert de banc d'essai du moteur : une interface graphique n'aura qu'à fournir un contrôleur de même forme (offense_call, defense_call, fourth_down).
"""
import sys

from FootballEngine import render_text, roster
from FootballEngine.ai import DefCall, OffCall
from FootballEngine.game import Game
from FootballEngine.playbook import COVERAGES, DEFENSE_TAGS2, OFFENSE_TAGS, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS


def ask(prompt, options, default=None):
    """Demande un choix parmi `options` (liste de chaînes) ; Entrée = défaut, « ? » = laisser l'IA décider (None)."""
    listing = " · ".join(f"{i + 1}) {o}" for i, o in enumerate(options))
    while True:
        raw = input(f"{prompt}\n   {listing}\n   > ").strip()
        if raw == "?":
            return None
        if raw == "" and default is not None:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        if raw in options:
            return raw
        print("   choix invalide")


class ConsoleController:
    def __init__(self, team):
        self.team = team

    def _header(self, s, game):
        print("\n" + "=" * 60)
        print(f"Q{s.quarter} {render_text.format_clock(s.clock)}  {game.home.name} {game.score[game.home.name]} - {game.score[game.away.name]} {game.away.name}")
        print(f"{s.down}e & {s.distance} · position {s.yard_line}")

    def offense_call(self, s, game):
        self._header(s, game)
        print("(? = laisser l'IA décider)")
        kind = ask("Course ou passe ?", ["run", "pass"])
        if kind is None:
            return None
        personnel = ask("Personnel", list(OFF_PERSONNEL), "11")
        if personnel is None:
            return None
        if kind == "run":
            play = ask("Jeu de course", list(RUN_PLAYS))
            return OffCall(personnel, "run", play) if play else None
        play = ask("Concept de passe", list(PASS_CONCEPTS))
        if play is None:
            return None
        tag = ask("Tag (Entrée = aucun)", list(OFFENSE_TAGS), "")
        return OffCall(personnel, "pass", play, tag or None)

    def defense_call(self, s, off_personnel, game):
        self._header(s, game)
        print(f"La défense voit : personnel offensif {off_personnel}")
        personnel = ask("Personnel défensif", ["4-3", "3-4", "nickel", "dime"])
        if personnel is None:
            return None
        coverage = ask("Couverture", list(COVERAGES), "cover_3")
        blitz = ask("Blitz (Entrée = aucun)", ["none", "lb", "db", "zone", "all_out"], "none")
        tag1 = ask("Tag 1 (Entrée = aucun)", ["run", "pass"], "")
        tag2 = ask("Tag 2 (plus risqué)", list(DEFENSE_TAGS2[tag1]), "") if tag1 else None
        return DefCall(personnel, coverage, blitz or "none", (tag1 or None, tag2 or None))

    def fourth_down(self, s, options, game):
        self._header(s, game)
        print(f"4e essai : field goal de {options['fg_distance']} yards ({options['fg_probability']:.0%}), conseillé : {options['suggested']}")
        return ask("Décision", ["go", "fg", "punt"], options["suggested"])


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    user = sys.argv[sys.argv.index("--user") + 1] if "--user" in sys.argv else args[0]
    args = [a for a in args if a != user] if user in args and len(args) > 2 else args
    home, away = roster.load_team(args[0]), roster.load_team(args[1])
    game = Game(home, away, seed=int(args[2]) if len(args) > 2 else None, controllers={user: ConsoleController(user)})
    result = game.play()
    sys.stdout.reconfigure(encoding="utf-8")
    print(render_text.transcript(result))
