"""
Surnoms (Specs/spec_personnages_vivants.md, section 7) : listes par poste pour l'arrivée, et par déclencheur pour ceux qu'on gagne sur le terrain.
Aucun nom ni surnom de joueur réel n'est visé ; un surnom n'est porté que par un seul joueur en activité (Game/personas.py).
"""
ARRIVAL = {
    "QB": "The Mailman|Sidewinder|Radar|The Conductor|Longshot|The Architect|Quicksilver|Laser Show|The Skipper|Bluebird|Matchstick|The Natural|Rainmaker Jr.|Slingshot|The Metronome Kid|Compass",
    "RB": "The Tractor|Locomotive|Pinball|Slippery When Wet|Bulldozer|Rumble|Jitterbug|The Plow|Hot Wheels|Stampede|Cannonball|Snake Eyes|Zigzag|The Anvil|Boomerang|Sledge|Whirlwind|Crowbar",
    "WR": "Jetpack|Smooth|Skywalk|The Glove|Ghost|Honey|Lightning Bug|Sticky|Houdini Hands|Razor|The Kite|Turbo|Silk Road|High Rise|Gazelle|Catapult|Neon|Breeze|Satellite|Trampoline|The Thief",
    "TE": "Moose|The Closet|Big Mitts|Tugboat|Bear Hug|The Bridge|Timber|Forklift|Pillow Hands|Treehouse|Ox|The Couch|Lumber",
    "OL": "The Fridge Door|Mount Rushless|Biscuit|The Vault|Concrete|Big Country Road|Grizzly|Pancake House|Boulder|The Garage|Tank|Meatloaf|Bedrock|Drawbridge|The Buffet|Cement Mixer|Gravy|Mammoth|The Piano Mover|Brick|Dumpling|Rhino|Sequoia|Bus Stop",
    "DL": "Wrecking Ball|Sandstorm|The Blender|Hurricane|Jackhammer|The Bouncer|Dynamite|Sasquatch|Black Ice|Bulldog|Avalanche|The Crusher|Volcano|Bad News|Tornado|Sawmill|Demolition|Thunderclap|Big Trouble|The Landlord",
    "LB": "The Sheriff|Heat Seeker|Tomahawk|Wolfpack|Hammer|The Enforcer|Badger|Headlights|Bloodhound|Barbed Wire|Pitbull|The Bailiff|Firewall|Wolverine|The Patrol",
    "CB": "Velcro|Blanket|Picket Fence|Glue|Handcuffs|The Island|Shadowbox|Static Cling|No Vacancy|Second Skin|Cat Burglar|Bubble Wrap|Zipper|Padlock|Flypaper|Umbrella|Dead Bolt",
    "S": "Night Owl|The Hawk|Lights On|Missile|The Eraser|Crash|Spotlight|Bodyguard|Sonar|The Janitor|Deep Freeze|Watchtower|Last Call|Smoke Alarm",
    "K": "Automatic|Golden Toe|Leg Day|Sunday Shoes|Metro|Center Cut|Tick Tock",
    "P": "Moonshot|The Launchpad|Sky King|Coffin Corner|Big Tower|Elevator",
}
# formules à partir du prénom : quand la liste du poste est épuisée, ou pour varier
FORMULAS = ("Big {f}", "{f} the Great", "Uncle {f}", "Pops {f}", "Sweet {f}", "Doc {f}", "{f} Two Times", "Cowboy {f}", "Little {f}", "Easy {f}", "King {f}", "{f} Thunder", "Lucky {f}", "Young {f}")
EARNED = {
    "trick": ("The Magician", "Sleight of Hand", "Trapdoor", "The Illusionist", "Abracadabra", "Hocus Pocus", "Card Trick", "Smoke and Mirrors", "The Con Man", "Rabbit in a Hat"),
    "playoff": ("January", "Mr. January", "Big Stage", "Last Call Hero", "Winter Warrior", "Sudden Death", "The Finisher", "Overtime", "Cold Blood", "Buzzer", "The Closer", "Ice Age", "Nine Lives", "Game Seven"),
    "comeback": ("Lazarus", "The Phoenix", "Second Wind", "Back from the Dead", "Rubber Man", "The Return", "Encore", "Unbreakable", "Round Two", "Boomerang Kid"),
    "coach": ("The Gambler", "Mad Scientist", "Wild Card", "All In", "Long Odds", "Double or Nothing", "The Daredevil", "High Stakes"),
}


def arrival(position, first, taken, rng):
    """Surnom d'arrivée libre pour ce poste (`rng` : random.Random), ou None si tout est pris."""
    pool = [n for n in ARRIVAL.get(position, "").split("|") if n and n not in taken]
    forms = [f.format(f=first) for f in FORMULAS if f.format(f=first) not in taken]
    if pool and (rng.random() < 0.75 or not forms):
        return rng.choice(pool)
    return rng.choice(forms) if forms else None


def earned(trigger, taken, rng):
    pool = [n for n in EARNED[trigger] if n not in taken]
    return rng.choice(pool) if pool else None


def clean(text):
    """Surnom choisi par l'utilisateur : espaces resserrés, guillemets retirés ; ValueError s'il n'est pas affichable."""
    name = " ".join(str(text or "").replace('"', "").replace("“", "").replace("”", "").split())
    if not name:
        return ""
    if len(name) > 24:
        raise ValueError("A nickname is 24 characters at most.")
    if not all(c.isalnum() or c in " '-.&!" for c in name) or not any(c.isalpha() for c in name):
        raise ValueError("Letters, digits, spaces and ' - . & ! only.")
    return name
