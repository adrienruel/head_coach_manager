/* ---------- Pré-saison : training camp + 3 matchs, observation des rookies / jeunes recrutés (Game/preseason.py) ---------- */
async function vPreseason(){
  const p=await api("/api/preseason");
  if(!p.available){$("#main").innerHTML=`<div class="card muted">${esc(p.reason||"")}</div>`;return}
  const steps=p.steps.map(s=>`<span class="chip ${s.state==="done"?"good":s.state==="current"?"warn":""}">${s.state==="done"?"✔ ":""}${esc(s.label)}</span>`).join(" ");
  const left=p.budget-p.spent;
  const rows=p.players.map(x=>`<tr><td>${posTag(x.position)}</td><td><a class="pl" onclick="showPlayer('${x.player_id}')">${esc(x.name)}</a> ${x.mine?"":'<span class="chip">Free agent</span>'}</td><td class="num">${x.age}</td>
    <td>${esc(x.tier_name)}</td><td class="num">${esc(x.letter||"?")}${x.pot_letter?` <span class="muted">/ ${esc(x.pot_letter)}</span>`:""}</td><td class="num muted">${x.observed}/${p.max_observations}</td><td class="num">${x.played?x.played+" %":"–"}</td>
    <td class="num">${p.can_scout&&!p.finished?`<button class="btn" ${left<p.cost||x.observed>=p.max_observations?"disabled":""} onclick="preseasonObserve('${x.player_id}')">Observe (${p.cost} pts)</button>`:""}</td></tr>`).join("");
  const gm=g=>{const mine=g.home===S.team||g.away===S.team;return `<tr ${mine?'style="font-weight:700"':""}><td class="num">${g.round}</td><td>${esc(g.away)}</td><td class="num">${g.away_score}</td><td class="num">${g.home_score}</td><td>${esc(g.home)}</td></tr>`};
  const games=p.games.length?`<div class="card"><h2>Preseason games</h2><table class="scores"><tr><th class="num">#</th><th>Away</th><th class="num"></th><th class="num"></th><th>Home</th></tr>${p.games.map(gm).join("")}</table>
    <details style="margin-top:6px"><summary class="muted">Rest of the league (last round)</summary><table class="scores">${p.league_games.map(gm).join("")}</table></details></div>`:"";
  const log=p.log.length?p.log.slice().reverse().map(l=>`<div><b>${esc(l.step)}</b>${l.game?` — ${esc(l.game.away)} ${l.game.away_score}, ${esc(l.game.home)} ${l.game.home_score}`:""}${(l.injuries||[]).length?` — <span class="bad">injured: ${l.injuries.map(i=>esc(i.name)+" ("+i.weeks+" wk)").join(", ")}</span>`:""}: ${l.changes.length?l.changes.map(c=>`${esc(c.name)} (${esc(c.position)}) Tier ${c.from}→${c.to}`).join(", "):'<span class="muted">no tier change</span>'}</div>`).join(""):'<p class="muted">No plays made.</p>';
  const camp=modeOf()==="gm"?"":await campCard();                 // mode GM : le coach IA gère le training camp
  let meet="",sheet="";
  if(!p.finished&&modeOf()!=="gm"){try{const m=await api("/api/meeting");if(m.available){meet=meetingCard(m,false);if(m.can_coach)sheet=sheetCard()}}catch(e){}}      // la même réunion des coachs qu'en saison : focus, entraînements
  let showCard="";if(!p.finished&&modeOf()!=="gm"){try{showCard=preseasonShowCard((await api("/api/film")).preseason)}catch(e){}}
  const cal=p.camp&&p.camp.calendar?`<p class="muted fs12">Calendar (NFL pattern): ${p.camp.calendar.map(c=>`${esc(c.label)} ${esc(dcDay(c.start))}`).join(" · ")}. Camp: ${p.camp.weeks} week(s).${p.finished?"":` Today: <b>${esc(dcDay(p.camp.today))}</b>, the same day as in the <a class="pl" onclick="go('daycal')">training calendar</a>.`}</p>`:"";
  $("#main").innerHTML=`<div class="card"><h2>Preseason ${S.year}</h2><div class="row g6">${steps}</div>
    <p class="muted">The three preseason games are really played, league-wide (injuries included): starters play only part of each game (1, 2 then 1 quarter), then the backups and rookies get snaps. Playing time makes players learn the playbook and your coaches learn who your rookies are. Keep a close eye on the players you are interested in (including undrafted free agents) so they can pass the knowledge tiers before you cut them.</p>
    <p class="row"><b>Scouting budget: ${left}/${p.budget} pts</b> <button class="btn primary" onclick="nextStep()" ${p.finished&&p.cutdown&&!p.cutdown.ok?"disabled title=\"Cut your roster to 53 first\"":""}>${p.finished?"Start season":(p.step>=1?(p.live&&p.live.can&&!p.live.played?"Play preseason game "+p.step+" (live)":"Play preseason game "+p.step):"Start training camp")}</button>
      ${p.live&&p.live.can&&!p.live.played&&!p.finished&&p.step>=1?`<button class="btn" onclick="preseasonAdvance()" title="The staff plays your game for you">Simulate it</button>`:""}
      ${p.live&&p.live.watch&&!p.live.played&&!p.finished&&p.step>=1?`<button class="btn" onclick="startLive()">👁 Watch game</button>`:""}
      ${p.live&&p.live.game?`<span class="muted">${p.live.game.at_home?"vs":"at"} <b>${esc(p.live.game.opponent)}</b>${p.live.played?" · played live, results pending":""}</span>`:""}</p></div>
    ${cal}${shiftCtl(p)}${showCard}${meet}${sheet}${camp}${cutdownCard(p)}${games}<div class="card"><h2>Players to Discover</h2>${rows?`<table class="scores"><tr><th>Pos</th><th>Player</th><th class="num">Age</th><th>Knowledge</th><th class="num">Grade</th><th class="num">Obs.</th><th class="num" title="Average share of the team's snaps played in preseason games">Snaps</th><th></th></tr>${rows}</table>`:'<p class="muted">All your rookies are already fully known.</p>'}</div>
    <div class="card"><h2>Journal</h2>${log}</div>`;
  if(sheet)loadSheet();
}
/* dernier jour de la présaison : coupes à 53 (votre effectif + ce que les équipes IA ont coupé) */
function cutdownCard(p){
  const c=p.cutdown; if(!c)return "";
  const adv=(c.advice||[]).slice(0,c.over>0?Math.max(c.over,5):5).map(a=>`<tr><td>${posTag(a.position)}</td><td>${esc(a.name)}</td><td class="num">${a.age}</td><td class="num">${num(a.grade,1)}</td><td class="muted">${a.reasons.map(esc).join(" · ")}</td>
    <td class="num"><button class="btn" onclick="cut('${a.player_id}','${esc(a.name).replace(/'/g,"")}',${Math.round(a.dead_if_cut||0)}).then(vPreseason)">Cut</button></td></tr>`).join("");
  const ai=c.ai&&c.ai.total?`<p class="muted" style="margin:8px 0 0">The other ${c.ai.teams} teams cut ${c.ai.total} players to reach 53. Best players cut: ${c.ai.notable.slice(0,8).map(x=>`${esc(x.name)} (${esc(x.position)}, ${num(x.grade,0)}, ${esc(x.team)})`).join(" · ")}. They are now free agents.</p>`:"";
  return `<div class="card"><h2>Final cuts</h2>
    <p>Roster: <b class="${c.over>0?"bad":"good"}">${c.size}</b> / ${c.limit}${c.over>0?` — cut <b>${c.over}</b> more player(s)`:""}</p>
    ${c.issues.length?`<ul>${c.issues.map(i=>`<li class="bad">${esc(i)}</li>`).join("")}</ul>`:'<p class="good">Your roster is in order: you can start the season.</p>'}
    <div class="row g6"><button class="btn" onclick="go('roster')">Open roster</button>${c.gm_auto||c.issues.length?`<button class="btn" onclick="preseasonAutoCut()" title="The staff completes missing positions, cuts the lowest-rated players and fixes the cap">Let the staff fix it</button>`:""}</div>
    ${adv?`<table class="scores mt8"><tr><th>Pos</th><th>Player</th><th class="num">Age</th><th class="num">Grade</th><th>Staff's advice</th><th></th></tr>${adv}</table>`:""}${ai}</div>`;
}
async function preseasonAutoCut(){
  try{await api("/api/auto_fix_roster",{});toast("Roster fixed by your staff");await vPreseason()}catch(e){toast(e.message,true)}
}
async function preseasonObserve(id){
  try{const r=await api("/api/preseason_observe",{player_id:id});toast(r.tier_after>r.tier_before?"New tier reached!":"Observation recorded");await vPreseason()}catch(e){toast(e.message,true)}
}
async function preseasonAdvance(){startJob("/api/preseason_advance",{})}

function shiftCtl(p){
  const c=p.camp;if(!c||modeOf()==="gm")return "";
  const opts=[];for(let k=-c.max_shift;k<=c.max_shift;k++)opts.push(`<option value="${k}" ${k===c.shift?"selected":""}>${k===0?"NFL date":k<0?`${-k} week(s) earlier`:`${k} week(s) later`}</option>`);
  const eff=c.wear_effect;
  return `<div class="card"><div class="row" style="gap:8px"><b>Week 1 date</b> <select onchange="setSeasonShift(this.value)" ${c.can_change?"":"disabled"}>${opts}</select><span class="muted">${esc(c.week1)} · ${c.weeks} camp week(s)</span></div>
    <p class="muted fs12" style="margin:4px 0 0">An earlier start shortens the camp and the rest: ${eff>0?`players begin the season more worn`:eff<0?`players begin the season fresher`:"no change"}. It applies to the whole season and can be changed only before the first week of camp.</p></div>`;
}
async function setSeasonShift(v){try{await api("/api/season_start_shift",{shift:+v});toast("Season start updated");vPreseason()}catch(e){toast(e.message,true)}}
