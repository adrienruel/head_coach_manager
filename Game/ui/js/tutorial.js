/* ---------- Tutoriels par écran : une courte visite guidée (4 à 6 étapes) proposée à la première visite, rejouable avec le bouton « ? ----------
   Une visite = une liste d'étapes {find, title, text}. `find` renvoie l'élément à mettre en valeur (étape sautée s'il est absent, sauf `center`).
   Ce qui a été vu est gardé dans le navigateur (localStorage), pas dans la partie : une nouvelle partie ne relance pas les visites. */
const Tut={done:{},off:false,offered:{},cur:null,i:0,steps:[],banner:null};
try{Tut.done=JSON.parse(localStorage.getItem("tut_done")||"{}");Tut.off=localStorage.getItem("tut_off")==="1"}catch(e){}
const tutSave=()=>{try{localStorage.setItem("tut_done",JSON.stringify(Tut.done));localStorage.setItem("tut_off",Tut.off?"1":"0")}catch(e){}};

/* aides pour trouver un élément de l'écran */
const tutH=t=>{const h=[...document.querySelectorAll("#main h2,#main h3")].find(x=>x.textContent.includes(t));return h?(h.closest(".card")||h):null};
const tutTH=t=>[...document.querySelectorAll("#main th")].find(x=>x.textContent.trim().startsWith(t))||null;
const tutQ=c=>document.querySelector("#main "+c);
const tutP=t=>{const p=[...document.querySelectorAll("#main p,#main h3")].find(x=>x.textContent.includes(t));return p||null};
const tutB=fn=>document.querySelector(`#main button[onclick^="${fn}"]`);

const gdQ=c=>typeof GD!=="undefined"&&GD.on?document.querySelector(".gd "+c):null;                    // écran du match en 3D
const TOURS={
  roster:{tab:"roster",name:"Roster",steps:[
    {center:1,title:"Your roster",text:"This is your squad: every player under contract. A one-minute tour of what you can read and do here."},
    {find:()=>tutH("Roster —"),title:"The 53-man limit",text:"The header counts your active roster out of 53. Injured reserve and the practice squad (16 spots) do not count. The numbers per position turn red when you are below the minimum. If the roster is invalid, a warning appears with an Auto-correct button."},
    {find:()=>tutTH("Grade"),title:"Grade and potential",text:"Grade is a player's current level, Pot. his ceiling. These are your scouts' estimates, not the exact truth: they can be wrong, especially for young players. Click any column to sort."},
    {find:()=>tutTH("Health"),title:"Form, health, morale, wear",text:"Form is recent production. Health shows injuries and suspensions, Morale how happy he is, and Wear how worn down he is: high wear means more injury risk and a few lost points in games. Rest weeks and a good medical staff lower it."},
    {find:()=>tutTH("Guar."),title:"Contracts and cuts",text:"Salary and years left, Guar. (the guaranteed share, owed even if you cut him) and If cut (the dead payroll that stays on your cap). Check these before pressing Cut. Re-sign extends a contract by a year at a lower yearly salary."},
    {find:()=>tutTH("Status"),title:"Injured list and practice squad",text:"A player out for 4+ weeks can go to the injured list (IR) and a young player (2 years of experience or less) to the practice squad. Neither counts toward the 53. Click a player's name to open his full file."}]},
  depth:{tab:"depth",name:"Depth chart",steps:[
    {find:()=>tutH("Depth chart"),title:"Who starts",text:"For each position the first player in the list starts, and if he is injured the next one plays. A position you have not touched is automatic: the best players first."},
    {find:()=>{const r=tutQ('input[type=range]');return r?r.closest(".row"):null},title:"Veterans or youth",text:"For automatic positions, this slider decides between players of close grade: toward veterans or toward youth. “Head coach's choice” lets your coach decide."},
    {find:()=>tutQ(".grid2 .card"),title:"One card per position",text:"Use the ↑ ↓ arrows to reorder. The bold rows are the starters. The card says whether the order is “set by hand” or “automatic”, and Reset gives it back to automatic."},
    {find:()=>tutQ(".grid2 .card"),title:"Out of position",text:"Offensive line slots are LT, LG, C, RG and RT, and defensive line slots LE, DT-L, DT-R and RE. A player placed out of position (shown in red) loses some attribute points."},
    {find:()=>tutH("Special teams"),title:"Special teams",text:"Eleven players per phase, and any position can play there. Knowledge of the phase matters a lot, and starters used on special teams get tired and risk injury (the ⚠ exposure column)."}]},
  playbook:{tab:"playbook",name:"Playbook",steps:[
    {center:1,title:"Your playbook",text:"The playbook is the list of plays your team can run and defend."},
    {find:()=>tutQ(".pbcard")||tutH("Playbook"),need:"playbook_learning",title:"Mastery",text:"Each play shows a mastery from 0 to 100: the average knowledge of the players involved. Low mastery means mistakes and weaker results in games, so a play with a low number is risky to call."},
    {find:()=>tutH("Assignments"),title:"Assignments",text:"Assignments are shared tasks (blocking schemes, pass protections, line tasks). A player learns them once and every play that uses them benefits. A play is learned with the coordinator's teaching, an assignment with the coordinator and the position coach."},
    {center:1,need:"playbook_learning",title:"How it grows",text:"Mastery builds up with practice during the week and in camp, and fades every week for what you leave aside. A player's learning sets how fast he learns, how slowly he forgets and how many plays he can keep in mind. The teaching rating of your coordinators and position coaches sets how fast, which is one more reason to look at the Staff screen."}]},
  pbcalls:{tab:"playbook",name:"Motions, audibles and no huddle",steps:[
    {find:()=>tutQ(".pbtabs"),title:"Extra views",text:"Besides the plays themselves, the playbook has views for Motions, Audibles and No huddle. Switch between them with the tabs at the top."},
    {center:1,title:"Motions",text:"A motion is a player moving before the snap (a receiver crossing the formation, a back going out wide). It gives the defense something to read and helps against man coverage, but a poorly known motion (and an undisciplined staff) can draw an illegal motion or false start flag. Players learn a motion by running it in games and in practice."},
    {center:1,title:"Audibles",text:"Before the game the staff writes an audible sheet: if the defense shows man, zone or a blitz, switch to this play. At the line your QB reads the defense, so his awareness matters, and he must remember the audible. If he forgets, the called play stands, with no penalty. Players then run the new play with their own mastery of it, and the choice looks at down, distance and field position, so a deep play is not swapped for a short screen when you need a first down."},
    {center:1,title:"Who calls them",text:"By default the coordinator writes the sheet and the better he is, the more audibles it holds and the better they are chosen. The head coach or the GM can take the job instead, and you can write the sheet yourself: a sheet you set replaces the staff's. There are no defensive audibles in no huddle."},
    {center:1,title:"No huddle",text:"In no huddle the offense skips the huddle: snaps come faster and the personnel is frozen on both sides, so the defense cannot substitute or audible. Your team calls only from a limited package of plays, practiced in the weekly no-huddle slot. A play outside the package is run with weaker execution. It is not allowed when you run the clock in the 5-minute offense."}]},
  daycal:{tab:"daycal",name:"Training calendar",steps:[
    {find:()=>tutH("Training calendar"),title:"Practice day by day",text:"From training camp to the Super Bowl, every day has three slots: morning and afternoon on the field, and an evening slot for film, the gym or rest. The week of a game is the days since the last game."},
    {find:()=>tutQ("table"),title:"Plan or let the staff decide",text:"Pick what you want for any slot. The star marks the staff pick, used when you set nothing and by Skip to… Rest days follow the NFL rules, and the days after a game are recovery days: practicing hard there raises wear and injury risk."},
    {find:()=>tutB("dcNext"),title:"Next day and Skip to…",text:"Next day plays one day with your plan (or the staff's). Skip to… plays several days and stops before a game. Players learn plays, situations and defensive elements as the days are played. Wear and training risk follow what you chose: more gym and fewer rests wear the squad more."},
    {center:1,title:"What to practice",text:"Play packages (short passes, deep passes, runs...) rehearse your offense, and a full-team session also lets the defense work its base. A defense session works fronts, coverages or blitzes twice as hard. Situations drill goal line, short yardage, 3rd and long, red zone, the 2-minute offense and the 5-minute offense. The staff advice points at the situations that cost you the most."},
    {center:1,title:"Film and focus",text:"A film session on the next opponent gives a small bonus on the focus you chose for the week: it does not replace practice. In coordinator mode, when the head coach chooses rest, special teams, fitness or film, the slot is his; when your unit practices, you choose its focus."},
    {center:1,title:"Playoffs",text:"The calendar follows your playoff run too: a bye for the top seed, one game a round, and two weeks before the Super Bowl. It stops once you are eliminated or have played the final."}]},
  locker:{tab:"locker",name:"Team chemistry",steps:[
    {find:()=>tutH("Team chemistry")||tutQ(".card"),title:"Team chemistry",text:"A score from 0 to 100 that gives up to ±1 attribute point to all your players in games. Morale and momentum inside a game play an additional role."},
    {find:()=>tutQ(".bar"),title:"What drives it",text:"Four parts: recent results, the morale of your starters, your coaching staff, and the leadership of the locker room. The weakest bar is where you can gain the most."},
    {find:()=>tutH("Captains"),title:"Captains",text:"A captain with strong leadership lifts morale, limits the damage of troublemakers and bad streaks, and softens adverse momentum in a game. Left on automatic, the best leaders among your starters are chosen."},
    {find:()=>tutH("Player requests"),title:"Player requests",text:"Players sometimes ask for more playing time. Promising it gives +10 morale, but he must be a starter within 3 weeks or he will be furious. Declining costs 5 morale and he will not ask again for 4 weeks."},
    {find:()=>tutTH("Sensitivity"),title:"Sensitivity",text:"How strongly a player reacts to results, touchdowns and turnovers during a game. Sensitive players swing more in both directions."}]},
  staff:{tab:"staff",name:"Staff",steps:[
    {find:()=>tutH("Staff —"),title:"Your coaching staff",text:"Head coach, coordinators and position coaches. The line at the top compares your staff payroll with your budget."},
    {find:()=>tutQ("table.scores"),title:"Reading a row",text:"Each row shows the coach, his rating, his attributes and his contract. An open position says so, and Hire or Search lets you fill it. Fire a coach to free his spot, then hire a free agent coach."},
    {find:()=>tutH("Assistant GM"),title:"Assistant GM",text:"An assistant GM covers your weak spots: where he beats your own sheet, your negotiation and trading skills move toward his."}]},
  profile:{tab:"profile",name:"My Profile",steps:[
    {find:()=>tutQ(".profhead"),title:"Progress points",text:"Your salary and your season goals pay progress points. Spend them on your skills, or on the skill trees below."},
    {find:()=>tutH("Skill trees"),title:"Skill trees",text:"Each special skill opens a tree. The last skill of a tree also takes an achievement. You will not get everything, so pick a style."},
    {find:()=>tutH("Game version"),title:"Game version",text:"Hardcore leaves everything to you. Light plays a week in one click. Custom lets you choose, task by task, what your staff does for you. Change it whenever you like."}]},
  scouting:{tab:"scouting",name:"Opponent report",steps:[
    {find:()=>tutH("Scouting report"),title:"Opponent report",text:"Pick any team and season. The Next opponent button jumps to your next game. The report is built from games already played, so it fills up as the season goes."},
    {find:()=>tutH("Film room"),title:"Film room",text:"Every snap they played. Filter by situation, formation or personnel, group the snaps the way you like, and find what they give away. Write it in your notebook: it comes back during the game."},
    {find:()=>tutH("Offense"),title:"Their offense",text:"Pass or run share, calls by situation, personnel groups and favourite plays. Use it to predict what they will call, and to see which blockers lose their matchups under pressure."},
    {find:()=>tutH("Defense"),title:"Their defense",text:"Man versus zone, how often they blitz, their coverages and the weak links in coverage. Build your game plan around the players they cannot cover."}]},
  prospects:{tab:"prospects",name:"Draft scouting",steps:[
    {find:()=>tutH("Draft Prospects"),title:"Draft prospects",text:"The class of the next draft. Filter by position or name, and keep a watch list for the players you like."},
    {find:()=>tutQ("p.muted[style*='font-size:12px']")||tutH("Draft Prospects"),title:"What you know about a prospect",text:"Your knowledge advances in tiers: 1 overall grade (a letter), 2 overall potential (a letter), 3 a first estimate of all grades, 4 a refined estimate, 5 the hidden attributes (drive, learning, durability, consistency, clutch, character)."},
    {find:()=>tutH("Scouting"),title:"Scouting events",text:"The Senior Bowl, Combine, Pro Days and private workouts let your scouts see more of the prospects you choose, within a budget. Pick who to look at, then go to the next step."},
    {center:1,title:"Estimates, not truth",text:"What you read is your scouts' estimate. The better your scouts, the smaller the error, but a prospect can still surprise you in both directions."}]},
  trade:{tab:"trade",name:"Trades",steps:[
    {find:()=>tutH("Propose a trade"),title:"Propose a trade",text:"Pick a team. Each team has a mode (contender, rebuilding...) and a GM with negotiation and trading skills, shown here. A contender and a rebuilding team do not value the same things."},
    {find:()=>tutH("You cede"),title:"What you give",text:"Tick the players and picks you offer. The For me column is what the player costs you in trade points, and For them what he is worth to the other team."},
    {find:()=>tutH("You receive"),title:"What you get",text:"Tick what you ask for. The line below the lists tells you how both sides value the deal and warns you about any problem (cap, roster size)."},
    {find:()=>tutP("The current draft picks"),title:"Value depends on the roster",text:"Current and future picks can be traded alone or with players. A player's value depends on his position and his backup: a starter with an excellent backup is cheap to trade, and a player is almost worthless to a team already full at his position."},
    {find:()=>tutH("Offers on your trading block"),title:"Trading block",text:"Tick On the block next to a player to receive offers in picks, or use Shop to offer him to the whole league right now."},
    {find:()=>tutH("Players available in the league"),title:"Players on the market",text:"Teams list players they want to move (refusing to re-sign, surplus, rebuilding, cap, injury). Negotiate opens a trade already filled in."},
    {find:()=>tutH("Pick offers for your players"),title:"Offers you receive",text:"Teams also call you. Review the offers and accept the ones you like; the others expire. They refresh every trade week."}]},
  fa:{tab:"fa",name:"Free agency",steps:[
    {find:()=>tutH("Free agen")||tutH("Roster fill"),title:"Free agency",text:"Free agency runs week by week. Every player demands a minimum price, often above his value, and nothing is signed instantly: you learn at the end of the week whether he chose you."},
    {find:()=>tutTH("Demand"),title:"Demand",text:"The minimum he accepts. A green arrow means he lowered it because nobody met it."},
    {find:()=>tutTH("Your offer"),title:"Your offer",text:"Place a max offer with salary per year, years and guaranteed share. At the end of the week he signs with the highest offer that meets his minimum. The winner pays the minimum or the second offer plus 2%, never more than his max. If another team is ahead of you, his agent calls you before the week ends and you can raise."},
    {find:()=>tutP("Pending offers"),title:"Pending offers",text:"Your active offers and the maximum amount reserved for them. Keep an eye on it against your cap space."},
    {find:()=>tutB("calNext"),title:"Moving on",text:"Next week resolves all offers. Finish → draft ends free agency. In the preseason, remaining free agents sign directly at their price."}]},
  resign:{tab:"resign",name:"Re-signings",steps:[
    {find:()=>tutH("expiring contracts"),title:"Expiring contracts",text:"These players' deals end this offseason. Anyone you do not re-sign hits the market. Propose at least his asking price."},
    {find:()=>tutTH("Loyalty"),title:"Loyalty",text:"A loyal player asks less of his own team to re-sign."},
    {find:()=>tutTH("Patience"),title:"Patience",text:"Every refused offer irritates him, and lowballs irritate him a lot. At 100% he refuses to re-sign."},
    {find:()=>tutTH("Offer"),title:"Your offer",text:"Set the yearly salary, the number of years and the guaranteed share, then send it. A bigger guarantee protects the player and is owed if you cut him."},
    {find:()=>tutH("Roster evolution"),title:"Roster evolution",text:"How your scouts re-evaluated everyone after the season: grade and potential, before and after. It is their estimate, not the real progression, which stays hidden."},
    {find:()=>tutB("finishResign"),title:"Finish",text:"When you are done, Finish re-signings opens free agency."}]},
  draft:{tab:"draft",name:"The draft",steps:[
    {find:()=>tutH("Draft "+(S?S.year:"")),title:"The draft",text:"The header shows how many picks have been made and when your next ones come. Durations follow the NFL; between 2 and 5 minutes teams can accept a trade, and if your time runs out your staff chooses for you. The speed selector changes how fast the clock runs."},
    {find:()=>tutQ(".row.mt10"),title:"On the clock",text:"The pick number, the round and the team that is choosing now. When it is you, select your player."},
    {find:()=>tutH("Your draft board"),title:"Your draft board",text:"The prospects ranked from what your scouts know. Choose from it on your turn, and prepare it before."},
    {find:()=>tutB("shopPick"),title:"Look for buyers",text:"Tell the league you are open to offers for your pick: up to 3 teams answer right away. The offers stay valid while your pick is on the clock, and ignoring them keeps the pick."},
    {find:()=>tutH("ESPN Mock Draft"),title:"ESPN mock draft",text:"A mock draft built before the draft from ESPN rankings and team needs, to compare with what really happens."}]},
  week:{tab:"season",name:"The game week",when:()=>!!tutH("Coaches meeting"),steps:[
    {find:()=>tutH("Coaches meeting"),title:"Monday: coaches meeting",text:"Your week starts here: a review of the last game, scouting of your next opponent, the focus of the week and your play calling sheet. The next days are practice, then the game."},
    {find:()=>tutP("Last game review"),title:"Last game review",text:"The result, with a box score, a 2D replay or highlights, a comparison of the two teams and the key plays."},
    {find:()=>tutP("Scouting:"),title:"Scouting the opponent",text:"The film room holds every snap of the team you face. Your staff will not tell you what it means: that is your job."},
    {find:()=>tutP("Decisions: focus of the week")||tutH("Decisions"),title:"Focus of the week",text:"Pick a few focuses on offense and defense. Each is a bet on what your opponent will do: it pays when it happens, it costs when it does not. Watch his film first, and hover a focus to see what it bets on."},
    {find:()=>tutP("Plays worked this week"),title:"Plays worked this week",text:"The plays your team rehearses this week, with their average mastery. The higher it is when you call them on Sunday, the better they work."},
    {find:()=>tutB("startLive"),title:"Play it or simulate it",text:"Play live game puts you in charge of the calls. Simulate week lets your staff play it for you. You can leave parts of the game to your staff in My Profile, under Game version."}]},
  live:{tab:"season",name:"Live game",manual:true,steps:[
    {find:()=>tutQ(".card"),title:"The scoreboard",text:"Score, quarter and clock, timeouts left, down and distance, and the field: the blue dot is the ball and the yellow line is the first down. Touchdowns and turnovers shift the momentum, which affects morale."},
    {find:()=>tutQ(".csheet"),title:"Call the play",text:"This is your play calling sheet. The box for the current situation is on top: one click calls the play. Turn the sheet over (All plays) to search your whole playbook. The more your players know a play, the better it works. On defense you choose the front, coverage and pressure."},
    {find:()=>tutB("liveCall"),title:"Send the call",text:"Press Call play (or Call Defense) to snap the ball. You then see what happened and call the next one."},
    {find:()=>tutB("liveAuto("),title:"Let the coordinator decide",text:"Not sure what to call, or want a breather? Your coordinator picks this play for you, and you keep control for the next one."},
    {center:1,title:"Big decisions",text:"At key moments the game asks you: go for it on 4th down, kick a field goal or punt, a full power or a placement kickoff, onside kick, timeout, and a halftime plan. The suggested option is highlighted, and you can always choose another."},
    {find:()=>tutB("liveAutoRest"),title:"Skip ahead",text:"Skip to the final score lets the staff play the rest of the game. Quitting a game is not possible without it."}]},
  gd_offense:{tab:"season",name:"3D game day: calling a play",manual:true,gd:true,steps:[
    {find:()=>gdQ(".r3hud"),title:"The clock is running",text:"Score, quarter, game clock, down and distance, and where the ball is. The white box is the play clock: you have 40 or 25 seconds to snap the ball. The dots are the timeouts left. Time is stopped while you read this."},
    {find:()=>gdQ(".gdpanel .csnow")||gdQ(".gdpanel .csheet")||gdQ(".gdpanel .card"),title:"Your play calling sheet",text:"The plays you prepared for this situation come first, with your coordinator's suggestions. One click, or a key from 1 to 6, calls the play and the team breaks the huddle. The other side of the sheet has your whole playbook."},
    {find:()=>gdQ(".gdbar"),title:"Timeout, replay, pause",text:"Take a timeout (T), watch the last play again (R), pause for the statistics and the settings (P), change the camera, or turn the sound off."},
    {center:1,title:"Look around",text:"Drag on the field to turn the camera, and pinch or use Shift and the wheel to zoom. If you let the play clock run out it is a delay of game, five yards. After two of those your coordinator calls the plays you miss."}]},
  gd_line:{tab:"season",name:"3D game day: at the line",manual:true,gd:true,steps:[
    {find:()=>gdQ(".gdline p"),title:"Read the defense",text:"Your team is set. This line tells you what the defense shows: number of deep safeties, men in the box, and who might blitz. They can be bluffing."},
    {find:()=>gdQ(".gdline .row:last-of-type")||gdQ(".gdline"),title:"Snap it or change it",text:"The ball is snapped by itself after three seconds, or at once with Space. An audible changes the play without a huddle, and stops the countdown while you choose. But the headset goes off at 15 seconds on the play clock: after that your quarterback decides alone, with the audible sheet of your staff. Run the clock down waits until the last second."}]},
  gd_defense:{tab:"season",name:"3D game day: on defense",manual:true,gd:true,steps:[
    {find:()=>gdQ(".gdpanel .csnow")||gdQ(".gdpanel .csheet")||gdQ(".gdpanel .card"),title:"Your defensive call",text:"Same sheet, other side of the ball. Pick a coverage and a pressure before they snap. Your staff matches the personnel to theirs and keeps your call."},
    {find:()=>gdQ(".r3hud"),title:"They decide when to snap",text:"The offense snaps at its own pace, so call early. If you do not call anything, your coordinator does it and the game goes on."}]},
  preseason:{tab:"preseason",name:"Preseason",steps:[
    {find:()=>tutH("Preseason "),title:"The preseason",text:"Three preseason games are really played across the league, injuries included. Starters play only part of each game, then the backups and rookies get snaps, and that playing time helps them learn the playbook."},
    {find:()=>tutP("Scouting budget"),title:"Scouting budget",text:"You have a number of points to spend on observing players. Each observation tells you more about a player you do not know well yet, such as a rookie or a free agent."},
    {find:()=>tutH("Training camp"),title:"Training camp",text:"Choose the plays or defensive elements your team works on and the players who practice them. The fewer the elements and players, the more each one learns, and fast learners gain more. Without a choice the staff picks the recommended base."},
    {find:()=>tutH("Final cuts"),title:"Final cuts",text:"Before the season you must be down to 53 players. The staff suggests who to cut, and shows what the other teams cut: good players released there may be worth signing."},
    {find:()=>tutH("Players to Discover"),title:"Players to discover",text:"Observe a player to raise your knowledge tier and see his grade more precisely. Every observation uses points from the budget."}]},
  teams:{tab:"teams",name:"League teams",steps:[
    {find:()=>tutH("League teams"),title:"Every team",text:"Pick any team to read its roster, or choose All league to browse every player under contract at once."},
    {find:()=>tutQ("select"),title:"Team picker",text:"The first option, All league, lists every player in the league, 50 per page, sorted by grade. Choose a team to see its roster, its picks and its payroll."},
    {find:()=>tutTH("Pot."),title:"Grade and potential",text:"These are your scouts' estimates, not the real values, so they can be wrong. Sort by potential to find young players with a high ceiling."},
    {find:()=>tutQ("input[placeholder]"),title:"Search and filter",text:"In All league view, filter by position or search a player or a team by name. The Next and Previous buttons move through the pages."},
    {find:()=>tutH("Picks held"),title:"Picks held",text:"The draft picks a team owns, with their value. From a team screen, Propose a trade opens the trade screen with that team selected."}]},
  stats:{tab:"stats",name:"Statistics",steps:[
    {find:()=>tutH("Statistics"),title:"Statistics",text:"Season stats for every player and team. Choose the season, then switch between Players, Teams and History."},
    {find:()=>tutQ("select"),title:"Season",text:"Past seasons are kept. Older seasons may only keep individual player statistics."},
    {find:()=>tutQ("table"),title:"Sort and read",text:"Click a column to sort. In Players view pick a statistical category and optionally a single team. Click a name to open the player's full file."}]},
  news:{tab:"news",name:"News",steps:[
    {find:()=>tutH("News"),title:"The media",text:"Articles and commentary written throughout the year: prospects, the pre-draft calendar, free agency, previews, the live draft and the draft recap. The media only knows public information."},
    {find:()=>tutQ("select"),title:"Writing mode",text:"News is written in the background and the simulation never waits for it. You can turn it off, use templates, or use a local AI model if one is available on your computer."},
    {find:()=>{const b=tutQ('button[onclick^="NEWS_FILTER"]');return b?b.parentElement:null},title:"Filters",text:"Filter the feed by series, for example only prospects or only the draft recap."}]},
  career:{tab:"career",name:"Career",steps:[
    {find:()=>tutH("Season Goals"),title:"Season goals",text:"Your head coach and your owner set them at kickoff, based on the strength of the roster. Meeting them builds your reputation, your owner's confidence, and earns progress points."},
    {find:()=>tutH("Responsibilities"),title:"Responsibilities",text:"What you control at your current level. Locked responsibilities open as you level up, and until then the AI handles them."},
    {find:()=>tutH("Offers"),title:"Offers",text:"Other teams make offers based on your reputation, for a higher role or a better team. Accepting makes you change teams in the same game, and the AI takes your old spot."},
    {find:()=>tutH("History"),title:"History",text:"Your results season by season and how your reputation moved."}]},
  schemes:{tab:"schemes",name:"Schemes",steps:[
    {find:()=>tutQ(".card .row"),title:"Offense and defense systems",text:"Pick a side, then a system. Each system is a football philosophy with its own plays, formations and ideal personnel."},
    {find:()=>tutH("Football culture")||tutQ(".grid2"),title:"Culture and strengths",text:"Where the system comes from, what it is known for, the personnel it wants, and the strengths and weaknesses that come with it."},
    {find:()=>tutQ(".pbtabs")||tutH("Coverages"),title:"What it runs",text:"Formations, signature plays and favourite passes and runs on offense, or coverages and pressures on defense. Signature plays are worked all week and give a small execution bonus."}]},
  season:{tab:"season",name:"Season and game plan",steps:[
    {center:1,title:"A week of football",text:"Each week has a game plan, practices, and the game itself. You can play the game live, simulate it, or let your staff take part of the decisions."},
    {find:()=>tutH("Standing week plan"),title:"Standing week plan",text:"The game plan (Monday) highlights well-graded players at the positions concerned. Practices (Tuesday to Friday) strengthen the offense or the defense, or shorten injuries. It applies every week until you change it, on top of the day-by-day choices of the Week tab."},
    {find:()=>tutH("Standings"),title:"Standings",text:"Where you stand in the division and the conference. The playoffs depend on it."},
    {find:()=>tutH("Your Games"),title:"Your games",text:"Results and schedule. Open a game to read its box score."}]}
};

const toursOf=t=>Object.entries(TOURS).filter(([k,v])=>v.tab===t&&!v.manual);
function tutEl(){return document.getElementById("tut")||(()=>{const d=document.createElement("div");d.id="tut";d.hidden=true;d.innerHTML=`<div id="tutHole"></div><div id="tutBox" role="dialog" aria-live="polite"></div>`;document.body.appendChild(d);return d})()}
function tutStart(id){
  const tour=TOURS[id];if(!tour)return;
  Tut.cur=id;Tut.i=-1;Tut.steps=tour.steps;Tut.done[id]=1;tutSave();tutBannerClose();tutNext(1);
}
function tutValid(s){return (!s.need||!modOff(s.need))&&(s.center||(s.find&&s.find()))}
function tutNext(dir){
  let i=Tut.i+dir;
  while(i>=0&&i<Tut.steps.length&&!tutValid(Tut.steps[i]))i+=dir;
  if(i<0)i=Tut.i<0?0:Tut.i;
  if(i>=Tut.steps.length)return tutEnd();
  Tut.i=i;tutShow();
}
function tutLast(){for(let k=Tut.steps.length-1;k>Tut.i;k--)if(tutValid(Tut.steps[k]))return false;return true}
function tutShow(){
  const s=Tut.steps[Tut.i], root=tutEl(), box=$("#tutBox"), hole=$("#tutHole");
  const el=s.center?null:s.find();
  root.hidden=false;
  const n=Tut.steps.filter(tutValid).length, k=Tut.steps.slice(0,Tut.i+1).filter(tutValid).length;
  box.innerHTML=`<div class="tutn">${esc(TOURS[Tut.cur].name)} · ${k}/${n}</div><h3>${esc(s.title)}</h3><p>${esc(s.text)}</p>
    <div class="row tutb"><button class="btn" onclick="tutEnd()">Skip tour</button><span class="ml-auto"></span>
    <button class="btn" ${k<=1?"disabled":""} onclick="tutNext(-1)">Back</button><button class="btn primary" onclick="${tutLast()?"tutEnd()":"tutNext(1)"}">${tutLast()?"Done":"Next"}</button></div>`;
  if(el){el.scrollIntoView({block:"center",behavior:"instant"});}
  tutPlace();
}
function tutPlace(){
  if(!Tut.cur||$("#tut").hidden)return;
  const s=Tut.steps[Tut.i];if(!s)return;
  const el=s.center?null:s.find(), box=$("#tutBox"), hole=$("#tutHole");
  if(!el){hole.style.cssText="left:50%;top:50%;width:0;height:0";box.style.cssText="left:50%;top:50%;transform:translate(-50%,-50%)";return}
  const r=el.getBoundingClientRect(), pad=6, vh=innerHeight, vw=innerWidth;
  hole.style.cssText=`left:${r.left-pad}px;top:${r.top-pad}px;width:${r.width+pad*2}px;height:${r.height+pad*2}px`;
  const bw=Math.min(380,vw-24), bh=box.offsetHeight||190;
  const below=vh-r.bottom, above=r.top;
  let top=below>=bh+20||below>=above?Math.min(r.bottom+pad+12,vh-bh-12):Math.max(12,r.top-pad-12-bh);
  if(r.height>vh*0.6)top=Math.max(12,vh-bh-16);                      // grande zone : la bulle reste en bas de l'écran
  const left=Math.max(12,Math.min(r.left,vw-bw-12));
  box.style.cssText=`left:${left}px;top:${top}px;width:${bw}px`;
}
function tutEnd(){Tut.cur=null;const r=document.getElementById("tut");if(r)r.hidden=true}
addEventListener("resize",tutPlace);addEventListener("scroll",tutPlace,true);
addEventListener("keydown",e=>{if(Tut.cur){if(e.key==="Escape")tutEnd();else if(e.key==="ArrowRight")tutNext(1);else if(e.key==="ArrowLeft")tutNext(-1)}});

/* proposition à la première visite d'un écran (ou à l'ouverture d'un match en direct) */
function tutBannerClose(){const b=document.getElementById("tutBanner");if(b)b.remove()}
const tutReady=id=>{const t=TOURS[id];return (!t.when||t.when())&&t.steps.some(tutValid)};
function tutOffer(id){
  tutBannerClose();
  const b=document.createElement("div");b.id="tutBanner";
  b.innerHTML=`<b>New here?</b> A one-minute tour: <b>${esc(TOURS[id].name)}</b>.
    <span class="row"><button class="btn primary" onclick="tutStart('${id}')">Start the tour</button><button class="btn" onclick="tutBannerClose()">Not now</button><button class="btn" onclick="Tut.off=true;tutSave();tutBannerClose();toast('Tours turned off. Use the ? button to bring them back.')">Don't offer tours</button></span>`;
  document.body.appendChild(b);
}
function tutArrive(t){
  if(!S||S.phase==="setup"||Tut.off||(typeof LIVE!=="undefined"&&LIVE)||(typeof tabsFor==="function"&&!tabsFor(S.phase).includes(t)))return;
  const ids=toursOf(t).map(([k])=>k).filter(k=>!Tut.done[k]&&!Tut.offered[k]);
  if(!ids.length)return;
  let tries=0;const wait=setInterval(()=>{
    tries++;
    if(tab!==t||tries>30){clearInterval(wait);return}
    const m=document.getElementById("main");
    if(m&&m.querySelector(".card:not(.muted)")&&!/Loading/.test(m.textContent.slice(0,40))){
      clearInterval(wait);
      const id=ids.find(tutReady);
      if(!id)return;
      Tut.offered[id]=1;tutOffer(id);
    }
  },150);
}
function tutLiveArrive(){                     // appelé par renderLive : propose la visite du match en direct la première fois
  if(Tut.off||Tut.done.live||Tut.offered.live||Tut.cur||!tutReady("live"))return;
  Tut.offered.live=1;tutOffer("live");
}
/* bouton « ? » : visite de l'écran courant + liste de toutes les visites */
function tutOpen(id){
  closeModal();const t=TOURS[id];
  if(t.gd){if(GD.on)return GD.tour(true);toast("Open a 3D game to see this tour.");return}
  if(t.manual){if(typeof LIVE!=="undefined"&&LIVE)tutStart(id);else toast("Open a live game to see this tour.");return}
  go(t.tab);
  let tries=0;const wait=setInterval(()=>{                         // l'écran se charge en asynchrone : on attend que la première étape à montrer existe (5 s au plus), sinon la visite perdrait ses premières étapes
    tries++;const first=t.steps.find(s=>!s.center);
    if(!first||tutValid(first)||tries>25){clearInterval(wait);tutStart(id)}
  },200);
}
function tutMenu(){
  const list=Object.entries(TOURS).filter(([k,t])=>!S||S.phase==="setup"||tabsFor(S.phase).includes(t.tab));
  $("#modalBox").innerHTML=`<div class="row jsb"><h2 class="m0 fs16">Tutorials</h2><button class="btn" onclick="closeModal()">Close</button></div>
    <p class="muted">A short guided tour per screen. They are offered once automatically; replay any of them here.</p>
    <table class="scores">${list.map(([k,t])=>`<tr><td><b>${esc(t.name)}</b></td><td class="muted">${Tut.done[k]?"seen":"not seen"}</td><td><button class="btn" onclick="tutOpen('${k}')">${Tut.done[k]?"Replay":"Start"}</button></td></tr>`).join("")}</table>
    <div class="row" style="margin-top:10px"><label><input type="checkbox" ${Tut.off?"":"checked"} onchange="Tut.off=!this.checked;tutSave()"> Offer a tour when I open a screen for the first time</label>
    <button class="btn ml-auto" onclick="Tut.done={};Tut.offered={};tutSave();toast('All tours marked as not seen');tutMenu()">Mark all as not seen</button></div>`;
  $("#modal").style.display="flex";
}
function tutHelp(){
  if(S&&S.phase!=="setup"){
    if(typeof LIVE!=="undefined"&&LIVE)return tutStart("live");
    const id=toursOf(tab).map(([k])=>k).find(tutReady);
    if(id)return tutStart(id);
  }
  tutMenu();
}
(function(){const b=document.createElement("button");b.id="tutBtn";b.className="btn";b.textContent="?";b.title="Tutorials: tour of this screen (click) · all tutorials (right-click)";
  b.onclick=tutHelp;b.oncontextmenu=e=>{e.preventDefault();tutMenu()};document.body.appendChild(b)})();
