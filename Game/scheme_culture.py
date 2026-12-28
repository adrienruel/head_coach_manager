"""
Football culture of the schemes: where each system comes from, what it asks of the players, who made it famous.
Texts shown in the scheme preview (Game/playbook_view.scheme_preview) and in the coach creation screen.
Keys are the scheme names of FootballEngine/schemes.py.
"""

OFFENSE = {
    "West Coast": {
        "tagline": "Short, timed passes as an extended running game.",
        "origin": "Built by Bill Walsh with the 49ers (Joe Montana, late 1970s-80s), from ideas first tried by Paul Brown's Bengals.",
        "philosophy": "Throw high-percentage passes on rhythm (3-step drops, slants, hitches, stick) so the passing game replaces the run: "
                      "the QB reads quickly, receivers catch and run, and the defense is stretched horizontally before one shot downfield.",
        "known_for": "Bill Walsh, Joe Montana, Jerry Rice; the huge coaching tree: Mike Holmgren, Andy Reid, Mike Shanahan, Jon Gruden.",
        "strengths": ["Ball security and efficiency", "Beats pressure with quick throws", "Yards after the catch"],
        "weaknesses": ["Needs accurate QBs and precise route runners", "Fewer explosive plays", "Struggles when forced to play from far behind"],
        "ideal": "An accurate, quick-thinking QB, receivers who win after the catch, a back who catches.",
    },
    "Air Coryell": {
        "tagline": "Vertical offense: deep timing routes and a QB who attacks downfield.",
        "origin": "Created by Don Coryell with the Chargers (Dan Fouts, late 1970s-80s), inspired by Sid Gillman; refined by Joe Gibbs, Norv Turner and Mike Martz.",
        "philosophy": "Number each route on a tree, send receivers deep to stretch the defense vertically, and use play action and the run to open the intermediate and deep shots.",
        "known_for": "Don Coryell, Dan Fouts, Kellen Winslow; Martz's 'Greatest Show on Turf' Rams; Norv Turner's Cowboys.",
        "strengths": ["Explosive plays", "Punishes single-high coverages", "Great with an elite arm and a star receiver"],
        "weaknesses": ["Needs a strong arm and good pass protection (long drops)", "More sacks and interceptions", "Weak when the line cannot hold"],
        "ideal": "A QB with arm strength, fast receivers who win deep, tackles who can protect for 3+ seconds.",
    },
    "Air Raid / Spread": {
        "tagline": "Spread the field, throw a lot, play fast.",
        "origin": "Hal Mumme and Mike Leach (Iowa Wesleyan, Kentucky, Texas Tech in the 1990s-2000s); in the NFL through Sean Payton-style spread ideas, Kliff Kingsbury and Mahomes.",
        "philosophy": "Four or five receivers, shotgun, a small number of concepts (mesh, verticals, smash) rehearsed until they are automatic; high tempo and volume.",
        "known_for": "Mike Leach, Hal Mumme, Lincoln Riley, Kliff Kingsbury; Patrick Mahomes and Baker Mayfield came from the system.",
        "strengths": ["Overloads defenders with receivers", "Fast tempo wears defenses down", "Few concepts, mastered deeply"],
        "weaknesses": ["Almost no power running", "Pass protection is stretched", "Fragile if the QB is hurt or the receivers are weak"],
        "ideal": "A smart, accurate QB, four good receivers, a line comfortable in pass sets.",
    },
    "Erhardt-Perkins": {
        "tagline": "Concept-based offense: any formation can run any play.",
        "origin": "Ron Erhardt and Ray Perkins with the Patriots (late 1970s); the Belichick-McDaniels-Weis era made it famous.",
        "philosophy": "Plays are named by concept, not by formation: the same concept is run from many personnel groups and alignments, forcing the defense to adjust every snap.",
        "known_for": "Bill Belichick, Josh McDaniels, Charlie Weis, Tom Brady's Patriots.",
        "strengths": ["Flexible: changes weekly to attack the opponent", "Multiple personnel groups", "Quick adjustments in game"],
        "weaknesses": ["Heavy mental load for players", "Needs a QB who processes fast", "No clear identity to lean on when struggling"],
        "ideal": "A cerebral QB, versatile tight ends and backs, players who learn quickly.",
    },
    "Wide Zone (Shanahan)": {
        "tagline": "Stretch zone runs and the play-action bootlegs that look identical.",
        "origin": "Alex Gibbs' zone blocking with Mike Shanahan's Broncos (Terrell Davis, 1990s); carried on by Kyle Shanahan, Sean McVay and Matt LaFleur.",
        "philosophy": "The line moves as one unit laterally, the back reads the blocks and cuts back. Every run has a play-action twin (boot, post, leak) that attacks the linebackers who step up.",
        "known_for": "Mike and Kyle Shanahan, Sean McVay, Matt LaFleur; Terrell Davis, Christian McCaffrey.",
        "strengths": ["Almost any back can produce", "Play action gets easy yards", "Keeps the defense guessing run or pass"],
        "weaknesses": ["Requires athletic, mobile linemen", "If the run is stopped, the whole system stalls", "Needs a QB who sells the fakes and throws on the move"],
        "ideal": "Athletic OL, a decisive one-cut back, a QB comfortable on bootlegs, a versatile fullback/TE.",
    },
    "Power Run": {
        "tagline": "Physical, downhill football: win by out-hitting the defense.",
        "origin": "The old school of Vince Lombardi's Packers sweep, Bill Parcells' Giants, and the 49ers and Ravens of the 2010s.",
        "philosophy": "Gap blocking with pulling guards, a fullback, heavy personnel (2 backs, 2 TEs) and play action off the run. Control the clock, wear the defense out, win the fourth quarter.",
        "known_for": "Vince Lombardi, Bill Parcells, Jim Harbaugh's 49ers, Derrick Henry, Jim Brown.",
        "strengths": ["Short-yardage and red zone dominance", "Controls the clock", "Protects a lead"],
        "weaknesses": ["Predictable", "Struggles to play from behind", "Needs a dominant line and big backs"],
        "ideal": "A road-grading line, a punishing back, a fullback, tight ends who block.",
    },
    "Option / RPO": {
        "tagline": "Make the defender wrong: read, then decide.",
        "origin": "From college option football (veer, wishbone, Georgia Tech); brought into the NFL by Colin Kaepernick's 49ers, Lamar Jackson's Ravens (Greg Roman), and RPO offenses.",
        "philosophy": "The QB reads a defender and keeps, hands off or pitches; RPOs add a pass option on the same snap. The offense uses the QB as a runner to gain a numbers advantage.",
        "known_for": "Lamar Jackson, Colin Kaepernick, Cam Newton, Greg Roman, Chip Kelly.",
        "strengths": ["Numbers advantage in the box", "Defenders are frozen by the read", "Unlocks running QBs"],
        "weaknesses": ["QB takes hits and injury risk", "Hard to play from behind", "Needs a mobile QB and athletic receivers"],
        "ideal": "A running QB, fast backs, receivers who block and run well after the catch.",
    },
    "Ruel Offense": {
        "tagline": "Few plays, many alignments: win by who lines up where.",
        "origin": "Coach Ruel's under-center playbook, drawn up for nine-man football in France: a hybrid of the Erhardt-Perkins and Shanahan systems.",
        "philosophy": "Wide zone and its bootleg are the base, and a handful of concepts are run from any look. The edge comes before the snap: a tight end split wide or in the slot, "
                      "a back who motions out. The defense keeps a linebacker on a receiver, or changes personnel and gets run over.",
        "known_for": "The Hip Iso: 12 personnel, the H split wide on the strong side comes back in motion and inserts as the lead blocker. Tight ends alone on the outside (TE iso), backs who leave the backfield.",
        "strengths": ["Creates mismatches with the same personnel on the field", "Small playbook, quickly learned", "Runs and bootlegs look the same"],
        "weaknesses": ["Needs a tight end who can win outside", "Few answers if the base concepts are stopped", "Less protection when the tight end is split out"],
        "ideal": "A tight end who runs routes like a receiver, a back who catches, an athletic line, a QB who throws on the move.",
    },
}

DEFENSE = {
    "4-3 Under": {
        "tagline": "Four down linemen, aggressive and balanced.",
        "origin": "Evolved from Tom Landry's Flex 4-3; the Under front (defensive line shifted to the strong side) was popularized by Jimmy Johnson's Cowboys and Pete Carroll's teams.",
        "philosophy": "One-gap penetration up front, fast linebackers who flow to the ball, and a balanced base that can play Cover 3 or man.",
        "known_for": "Jimmy Johnson, Dave Wannstedt, Monte Kiffin; Ray Lewis's Ravens played a 4-3.",
        "strengths": ["Balanced against run and pass", "Simple for young players", "Great with a dominant pass rusher"],
        "weaknesses": ["Needs a strong 3-technique", "Fewer disguises than hybrid fronts"],
        "ideal": "A disruptive 3-tech DT, a Will and Sam who run, a rangy middle linebacker.",
    },
    "3-4 Base": {
        "tagline": "Three linemen, four linebackers: confuse the offense about who rushes.",
        "origin": "Bud Wilkinson's Oklahoma; first in the NFL with Bum Phillips' Oilers, then Bill Parcells' Giants (Lawrence Taylor) and Belichick's Patriots.",
        "philosophy": "A two-gap nose tackle takes on blockers while outside linebackers rush from both sides; the offense never knows who will blitz.",
        "known_for": "Bill Parcells, Bill Belichick, Wade Phillips, Dick LeBeau's Steelers.",
        "strengths": ["Disguised blitzes", "Versatile linebackers who rush and cover", "Big nose tackle stops the inside run"],
        "weaknesses": ["Needs an elite nose tackle", "Needs athletic edge rushers", "Depends on linebacker depth"],
        "ideal": "A 330-lb nose tackle, two pass-rushing OLBs, strong inside linebackers.",
    },
    "Tampa 2": {
        "tagline": "Zone with two deep safeties, the middle linebacker covers the middle.",
        "origin": "Tony Dungy and Monte Kiffin's Buccaneers (1996-2001): Derrick Brooks, Warren Sapp, John Lynch.",
        "philosophy": "Four rushers, two deep halves and a middle linebacker who drops 20 yards: keep everything in front of you, tackle well, wait for turnovers.",
        "known_for": "Tony Dungy, Monte Kiffin, Lovie Smith, Brian Urlacher.",
        "strengths": ["Few explosive plays allowed", "Turnovers from tipped passes", "Fast, sure tacklers"],
        "weaknesses": ["Seam routes and the deep middle", "Needs a front four that gets pressure alone", "Struggles against power running"],
        "ideal": "A speedy MLB, a disruptive three-tech, two instinctive safeties, cover linebackers.",
    },
    "Cover 3 (Seattle)": {
        "tagline": "Single-high safety, big press corners, rally and hit.",
        "origin": "Pete Carroll's Seahawks and the Legion of Boom (Earl Thomas, Kam Chancellor, Richard Sherman).",
        "philosophy": "Three deep defenders, four underneath. Press-bail corners disrupt timing, the free safety reads the QB's eyes and the strong safety plays like a linebacker.",
        "known_for": "Pete Carroll, Dan Quinn, Richard Sherman, Earl Thomas.",
        "strengths": ["Takeaways", "Hard to run deep against", "Strong in the red zone"],
        "weaknesses": ["Holes in the flats and shallow crossers", "Needs tall press corners and a rangy free safety", "Vulnerable to quick passes"],
        "ideal": "Tall, long corners, a ball-hawk free safety, a hard-hitting strong safety.",
    },
    "Fangio (Cover 6)": {
        "tagline": "Disguise and match: two-high looks that become quarters, half or man.",
        "origin": "Vic Fangio, from the Bears' '46' roots to the 2018 Bears (Khalil Mack); a modern quarters-based system.",
        "philosophy": "Light boxes, two-high safeties and match coverages (quarters on one side, half on the other) that look the same pre-snap and change after the snap. Dime and nickel on passing downs.",
        "known_for": "Vic Fangio, Brandon Staley, Khalil Mack, the 2018 Bears.",
        "strengths": ["Takes away deep shots", "Confuses QBs with disguise", "Flexible against spread offenses"],
        "weaknesses": ["Needs smart, communicating DBs", "Light boxes give up inside runs", "Complex to learn"],
        "ideal": "Smart safeties, versatile nickel/dime defenders, one elite edge rusher.",
    },
    "Press Man": {
        "tagline": "Win at the line: man coverage with a deep safety, and pressure.",
        "origin": "Rex Ryan's Jets, Wade Phillips' 2015 Broncos 'No Fly Zone', the 2017 Jaguars (Jalen Ramsey, A.J. Bouye).",
        "philosophy": "Cornerbacks jam receivers at the line, the free safety plays over the top, the pass rush finishes before the receivers get open.",
        "known_for": "Rex Ryan, Wade Phillips, Jalen Ramsey, Aqib Talib.",
        "strengths": ["Disrupts timing routes", "Pairs with blitzes", "Takes away the quick game"],
        "weaknesses": ["Picks and rubs", "Big plays when a corner loses", "Requires elite corners"],
        "ideal": "Physical, fast corners; a rangy free safety; a strong pass rush.",
    },
    "46 Pressure": {
        "tagline": "Eight in the box: send heat from everywhere.",
        "origin": "Buddy Ryan's 1985 Bears (Singletary, Dent, McMichael), named after jersey number 46 (Doug Plank).",
        "philosophy": "Overload the line of scrimmage with safeties and linebackers near it, blitz often, and make the QB throw before the routes develop.",
        "known_for": "Buddy Ryan, Rex and Rob Ryan, Jim Johnson's Eagles.",
        "strengths": ["Sacks and takeaways", "Stuffs the run", "Breaks offensive rhythm"],
        "weaknesses": ["Deep passes against single coverage", "Needs excellent corners", "Gives up big plays when blitz is picked up"],
        "ideal": "Dominant linebackers, corners who can cover alone, disruptive defensive linemen.",
    },
    "Multiple (Hybrid)": {
        "tagline": "No fixed identity: the plan changes every week.",
        "origin": "The modern 'multiple' defense of Bill Belichick and others: fronts and coverages are picked by the opponent, not by a doctrine.",
        "philosophy": "Take the best of every system: change the front, the coverage and the pressure each game to remove what the offense does best.",
        "known_for": "Bill Belichick, Steve Spagnuolo, Brian Flores.",
        "strengths": ["No major weakness", "Adapts to every opponent", "Hard to prepare for"],
        "weaknesses": ["No signature play or specialty", "Needs a coordinator who prepares well and players who learn fast"],
        "ideal": "Versatile players who can do several jobs.",
    },
}


def info(side, name):
    return (OFFENSE if side == "offense" else DEFENSE).get(name)
