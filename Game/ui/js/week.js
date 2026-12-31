/* ---------- Historique : équipe saison par saison, leaders par saison (Players/career_stats.csv) ---------- */
const HIST_STATS={pass_yds:"Passing Yards",pass_td:"Passing TD",rush_yds:"Rushing yards",rush_td:"Rush TD",rec_yds:"Receiving yards",rec:"Receptions",tackles:"Tackles",sacks:"Sacks",ints:"Interceptions",fgm:"Field goals"};
async function vHistory(){
  const team=cache.histTeam||S.team, stat=cache.histStat||"pass_yds";
  try{
    const [h,l,st]=await Promise.all([api("/api/team_history?team="+encodeURIComponent(team)),api("/api/season_leaders?stat="+stat),api("/api/stats")]);
    const teams=st.team_names&&st.team_names.length?st.team_names:[team];
    const hist=h.length?h.map(y=>`<tr><td><b>${y.year}</b></td>${["Pass","Run","Receptions","Tackles","Sacks","Interceptions"].map(k=>{const x=y.leaders[k];
      return `<td>${x?`<a class="pl" onclick="showCareer('${x.player_id}')">${esc(x.name)}</a> <span class="muted">${x.value}</span>`:"-"}</td>`}).join("")}</tr>`).join(""):`<tr><td class="muted">No season played.</td></tr>`;
    const lead=l.map(y=>`<tr><td><b>${y.year}</b></td><td>${y.rows.map((r,i)=>`${i+1}. <a class="pl" onclick="showCareer('${r.player_id}')">${esc(r.name)}</a> <span class="muted">${esc(r.team)}</span> ${r.value}`).join(" · ")}</td></tr>`).join("");
    $("#main").innerHTML=`<div class="card"><div class="row"><h2 class="m0">History</h2><button class="btn" onclick="vStats()">← Stats</button></div>
      <p class="muted">One line per season, kept in saves and presets (history starts from the first season played).</p></div>
      <div class="card"><div class="row"><h3 class="m0">Team Leaders</h3><select onchange="cache.histTeam=this.value;vHistory()">${teams.map(t=>`<option ${t===team?"selected":""}>${esc(t)}</option>`).join("")}</select></div>
      <div class="ox"><table class="scores"><tr><th>Season</th><th>Pass</th><th>Run</th><th>Receptions</th><th>Tackles</th><th>Sacks</th><th>INT</th></tr>${hist}</table></div></div>
      <div class="card"><div class="row"><h3 class="m0">Leaders by Season</h3><select onchange="cache.histStat=this.value;vHistory()">${Object.entries(HIST_STATS).map(([k,v])=>`<option value="${k}" ${k===stat?"selected":""}>${v}</option>`).join("")}</select></div>
      <table class="scores">${lead||`<tr><td class="muted">No season.</td></tr>`}</table></div>`;
  }catch(e){toast(e.message,true)}
}

/* ---------- Training camp (intersaison) : base offense et joueurs qui l'apprennent ---------- */
let CAMP=null;
/* rookie minicamp: runs automatically right before the training camp (once a year); the rookies' gain depends on their learning */
function minicampCard(c){
  const m=c.minicamp;
  if(m){
    return `<div class="card"><h2 class="mt0">Rookie minicamp</h2><p class="good">Done: ${m.count} rookies across the league worked their team's base${m.mine.length?` (${m.mine.length} on your team)`:""}.</p>
      ${m.mine.length?`<table class="scores"><tr><th>Rookie</th><th>Position</th><th class="num">Learning</th><th class="num">Mastery before</th><th class="num">After</th></tr>${m.mine.map(r=>`<tr><td>${nameLink(r)}</td><td>${posTag(r.position)}</td><td class="num">${r.learning}</td><td class="num">${num(r.before,1)}</td><td class="num"><b>${num(r.after,1)}</b></td></tr>`).join("")}</table>`:""}</div>`;
  }
  const w=c.rookies_waiting||[];
  return `<div class="card"><h2 class="mt0">Rookie minicamp</h2><p class="muted">Takes place just before the training camp: the rookies work your base offense or defense, and the faster they learn (<b>learning</b>), the more they gain. Nothing to do.</p>
    ${w.length?`<p>${w.map(r=>`${posTag(r.position)} ${nameLink(r)} <span class="muted">(learning ${r.learning})</span>`).join(" · ")}</p>`:`<p class="muted">No rookies on your roster.</p>`}</div>`;
}
async function offenseCampCard(){
  const c=CAMP=await api("/api/training_camp");
  if(c.done){
    return minicampCard(c)+`<div class="card"><h2 class="mt0">Training camp</h2><p class="good">Offense worked (${c.selected.length} games).</p>
      ${c.result?`<table class="scores"><tr><th>Game</th><th class="num">Mastery before</th><th class="num">After</th></tr>${c.result.map(r=>`<tr><td>${esc(r.label)}</td><td class="num">${num(r.before,1)}</td><td class="num"><b>${num(r.after,1)}</b></td></tr>`).join("")}</table>`:""}
      <p class="muted">During the season, your play calling sheet and your offensive focus from the coaches meeting improve every week, and a little with every snap in a game.</p></div>`;
  }
  window._camp={plays:new Set(c.selected),players:new Set(c.players_selected),onlyBook:true};
  return minicampCard(c)+`<div class="card" id="campCardBox"><h2 class="mt0">Training camp</h2>
    <p class="muted mb8 mt0">Pick the <b>base offense</b> your team works on (${c.min} to ${c.max} plays) and who works on it. The fewer the plays and the players, the more each one learns;
      a player with a high <b>learning</b> learns faster, forgets less and keeps more concepts in mind. What you stop practicing fades every week. Without a choice, the staff picks the recommended base${c.scheme?` for your ${esc(c.scheme)} offense`:""}.</p>
    <div class="row" style="gap:8px;flex-wrap:wrap;align-items:center;position:sticky;top:0;background:var(--card,#141a23);padding:6px 0;z-index:2">
      <span class="chip" id="campCount">${campCountText()}</span>
      <button class="btn" onclick="campRecommended()">★ Recommended base</button>
      <button class="btn" onclick="campClear()">Clear</button>
      <label class="muted fs12"><input type="checkbox" id="campBook" checked onchange="campBookToggle(this.checked)"> Only my coordinator's playbook</label>
      <button class="btn primary ml-auto" onclick="runCamp()">Start training camp</button></div>
    <div id="campPlays">${campPlaysHtml()}</div>
    <h3 class="sech">Players <span class="muted fs12 fw4">who works on the base · columns: learning, concepts he can keep in mind, mastery of the selected plays</span></h3>
    <div id="campPlayers">${campPlayersHtml()}</div></div>`;
}
function campChip(p){
  const on=window._camp.plays.has(p.id), rec=(CAMP.recommended||[]).includes(p.id);
  return `<button class="campchip ${on?"on":""}" data-id="${esc(p.id)}" onclick="campToggle('plays','${p.id}')" onmouseenter="campTip(event,'${p.id}')" onmousemove="campTipMove(event)" onmouseleave="campTipHide()" title="${rec?"Recommended by your staff · ":""}Team mastery ${num(p.mastery,0)}${p.in_playbook?"":" · not in your coordinator's playbook"}">${rec?"★ ":""}${esc(p.label)} <b class="${masteryClass(p.mastery)}">${num(p.mastery,0)}</b></button>`;
}
/* survol d'un concept : le schéma du jeu (celui du playbook, côté fort) à côté du curseur */
function campTip(e,id){
  let box=document.getElementById("campTip");if(!box){box=document.createElement("div");box.id="campTip";document.body.appendChild(box)}
  window._campTipId=id;
  const fill=()=>{if(window._campTipId!==id)return;const h=playPreview(id,fill);box.innerHTML=h||'<div class="muted fs12">Loading…</div>';box.style.display="block";campTipMove(e)};
  fill();
}
function campTipMove(e){const box=document.getElementById("campTip");if(!box||box.style.display!=="block")return;const w=box.offsetWidth,h=box.offsetHeight;let x=e.clientX+18,y=e.clientY+14;if(x+w>innerWidth-8)x=e.clientX-w-18;if(y+h>innerHeight-8)y=Math.max(8,innerHeight-h-8);box.style.left=x+"px";box.style.top=y+"px"}
function campTipHide(){window._campTipId=null;const box=document.getElementById("campTip");if(box)box.style.display="none"}
function campPlaysHtml(){
  const c=CAMP, st=window._camp, book=st.onlyBook;
  const shown=c.plays.filter(p=>!book||p.in_playbook||st.plays.has(p.id));
  const cats=c.categories.map(k=>({k,items:shown.filter(p=>p.category===k.id)})).filter(x=>x.items.length);
  const hidden=c.plays.length-shown.length;
  return cats.map(x=>`<div class="my8"><div class="muted" style="font-size:11px;text-transform:uppercase;letter-spacing:.05em;margin-bottom:3px">${esc(x.k.label)} <span style="opacity:.7">· ${x.items.filter(p=>st.plays.has(p.id)).length}/${x.items.length}</span></div>
    <div class="row" style="gap:4px;flex-wrap:wrap">${x.items.map(campChip).join("")}</div></div>`).join("")+(hidden?`<p class="muted fs12">${hidden} plays outside your coordinator's playbook are hidden (untick the filter to see them).</p>`:"");
}
function campPlayersHtml(){
  const c=CAMP, st=window._camp, order=["QB","RB","FB","WR","TE","OL"];
  return `<div class="row" style="gap:16px;flex-wrap:wrap;align-items:flex-start">`+order.map(pos=>{
    const g=c.players.filter(p=>p.position===pos); if(!g.length)return "";
    const all=g.every(p=>st.players.has(p.player_id));
    return `<div style="min-width:230px;flex:1 1 auto"><label style="font-weight:600"><input type="checkbox" ${all?"checked":""} onchange="campGroup('${pos}',this.checked)"> ${pos} <span class="muted" style="font-weight:400">(${g.filter(p=>st.players.has(p.player_id)).length}/${g.length})</span></label>
      <table class="scores" style="margin-top:2px">${g.map(p=>`<tr><td style="width:22px"><input type="checkbox" ${st.players.has(p.player_id)?"checked":""} onchange="campToggle('players','${esc(p.player_id)}')"></td><td>${nameLink(p)}</td><td class="num muted" title="Learning">${p.learning}</td><td class="num muted" title="How many concepts this player can keep fully in mind">${p.volume}</td><td class="num ${masteryClass(p.mastery)}" title="Mastery of the selected base">${num(p.mastery,0)}</td></tr>`).join("")}</table></div>`}).join("")+`</div>`;
}
function campCountText(){const c=CAMP, n=window._camp.plays.size, m=window._camp.players.size, over=c.players.filter(p=>window._camp.players.has(p.player_id)&&p.volume<n).length;return `${n}/${c.max} plays (min ${c.min}) · ${m} players${over?` · ${over} can't keep that many in mind`:""}`}
function campDraw(){
  const c=CAMP, n=window._camp.plays.size, m=window._camp.players.size, ok=n>=c.min&&n<=c.max;
  $("#campPlays").innerHTML=campPlaysHtml(); $("#campPlayers").innerHTML=campPlayersHtml();
  const el=document.getElementById("campCount"); el.className="chip "+(ok&&m?"good":"bad"); el.textContent=campCountText();
}
/* la sélection est enregistrée à chaque clic : elle ne se perd pas si on avance avant « Start » */
function campKeep(){api("/api/training_camp_run",{draft:true,plays:[...window._camp.plays],players:[...window._camp.players]}).catch(e=>toast(e.message,true))}
function campToggle(kind,id){const s=window._camp[kind];s.has(id)?s.delete(id):s.add(id);campDraw();campKeep()}
function campGroup(pos,on){CAMP.players.filter(p=>p.position===pos).forEach(p=>on?window._camp.players.add(p.player_id):window._camp.players.delete(p.player_id));campDraw();campKeep()}
function campRecommended(){window._camp.plays=new Set(CAMP.recommended);campDraw();campKeep()}
function campClear(){window._camp.plays=new Set();campDraw();campKeep()}
function campBookToggle(on){window._camp.onlyBook=on;campDraw()}
async function runCamp(){
  try{await api("/api/training_camp_run",{plays:[...window._camp.plays],players:[...window._camp.players]});toast("Training camp finished");go(tab,true)}catch(e){toast(e.message,true)}
}
/* ---------- training camp, défense : base défensive (fronts, couvertures, blitzes) et défenseurs qui la travaillent ---------- */
let DCAMP=null;
/* carrière : un coordinateur ne voit que le camp de son côté du ballon */
const campSide=()=>CAREER&&CAREER.enabled&&!CAREER.powers.some(p=>p.id==="coach_all")?CAREER.side:"";
async function campCard(){const side=campSide();return modOff("playbook_learning")?"":(side==="defense"?"":await offenseCampCard())+(side==="offense"?"":await defenseCampCard())}
async function defenseCampCard(){
  let c; try{c=DCAMP=await api("/api/defense_camp")}catch(e){return ""}
  if(c.done){
    return `<div class="card"><h2 class="mt0">Training camp — defense</h2><p class="good">Defense worked (${c.selected.length} elements).</p>
      ${c.result?`<table class="scores"><tr><th>Element</th><th class="num">Mastery before</th><th class="num">After</th></tr>${c.result.map(r=>`<tr><td>${esc(r.label)}</td><td class="num">${num(r.before,1)}</td><td class="num"><b>${num(r.after,1)}</b></td></tr>`).join("")}</table>`:""}</div>`;
  }
  window._dcamp={keys:new Set(c.selected),players:new Set(c.players_selected),onlyBook:true};
  return `<div class="card" id="dcampBox"><h2 class="mt0">Training camp — defense</h2>
    <p class="muted mb8 mt0">Pick the <b>base defense</b> your team works on (${c.min} to ${c.max} elements: fronts, coverages, blitzes) and the defenders who work on it. Same rules as the offense: the fewer the elements and the players, the more each one learns, and fast learners gain more.
      Without a choice, the staff picks the recommended base${c.scheme?` for your ${esc(c.scheme)} defense`:""}.</p>
    <div class="row" style="gap:8px;flex-wrap:wrap;align-items:center;position:sticky;top:0;background:var(--card,#141a23);padding:6px 0;z-index:2">
      <span class="chip" id="dcampCount">${dcampCountText()}</span>
      <button class="btn" onclick="dcampRecommended()">★ Recommended base</button>
      <button class="btn" onclick="dcampClear()">Clear</button>
      <label class="muted fs12"><input type="checkbox" checked onchange="dcampBookToggle(this.checked)"> Only my coordinator's playbook</label>
      <button class="btn primary ml-auto" onclick="runDefenseCamp()">Start defensive camp</button></div>
    <div id="dcampKeys">${dcampKeysHtml()}</div>
    <h3 class="sech">Players <span class="muted fs12 fw4">who works on the base · columns: learning, elements he can keep in mind, mastery of the selected elements</span></h3>
    <div id="dcampPlayers">${dcampPlayersHtml()}</div></div>`;
}
function dcampChip(k){
  const on=window._dcamp.keys.has(k.id), rec=(DCAMP.recommended||[]).includes(k.id);
  return `<button class="campchip ${on?"on":""}" onclick="dcampToggle('keys','${k.id}')" title="${rec?"Recommended by your staff · ":""}Team mastery ${num(k.mastery,0)}${k.in_playbook?"":" · not in your coordinator's playbook"}">${rec?"★ ":""}${esc(k.label)} <b class="${masteryClass(k.mastery)}">${num(k.mastery,0)}</b></button>`;
}
function dcampKeysHtml(){
  const c=DCAMP, st=window._dcamp, shown=c.keys.filter(k=>!st.onlyBook||k.in_playbook||st.keys.has(k.id)), hidden=c.keys.length-shown.length;
  return c.categories.map(cat=>({cat,items:shown.filter(k=>k.category===cat.id)})).filter(x=>x.items.length).map(x=>`<div class="my8"><div class="muted" style="font-size:11px;text-transform:uppercase;letter-spacing:.05em;margin-bottom:3px">${esc(x.cat.label)} <span style="opacity:.7">· ${x.items.filter(k=>st.keys.has(k.id)).length}/${x.items.length}</span></div>
    <div class="row" style="gap:4px;flex-wrap:wrap">${x.items.map(dcampChip).join("")}</div></div>`).join("")+(hidden?`<p class="muted fs12">${hidden} elements outside your coordinator's playbook are hidden (untick the filter to see them).</p>`:"");
}
function dcampPlayersHtml(){
  const c=DCAMP, st=window._dcamp;
  return `<div class="row" style="gap:16px;flex-wrap:wrap;align-items:flex-start">`+["DL","LB","CB","S"].map(pos=>{
    const g=c.players.filter(p=>p.position===pos); if(!g.length)return "";
    const all=g.every(p=>st.players.has(p.player_id));
    return `<div style="min-width:230px;flex:1 1 auto"><label style="font-weight:600"><input type="checkbox" ${all?"checked":""} onchange="dcampGroup('${pos}',this.checked)"> ${pos} <span class="muted" style="font-weight:400">(${g.filter(p=>st.players.has(p.player_id)).length}/${g.length})</span></label>
      <table class="scores" style="margin-top:2px">${g.map(p=>`<tr><td style="width:22px"><input type="checkbox" ${st.players.has(p.player_id)?"checked":""} onchange="dcampToggle('players','${esc(p.player_id)}')"></td><td>${nameLink(p)}</td><td class="num muted" title="Learning">${p.learning}</td><td class="num muted" title="How many concepts this player can keep fully in mind">${p.volume}</td><td class="num ${masteryClass(p.mastery)}" title="Mastery of the selected elements">${num(p.mastery,0)}</td></tr>`).join("")}</table></div>`}).join("")+`</div>`;
}
function dcampCountText(){const c=DCAMP, n=window._dcamp.keys.size, m=window._dcamp.players.size, over=c.players.filter(p=>window._dcamp.players.has(p.player_id)&&p.volume<n).length;return `${n}/${c.max} elements (min ${c.min}) · ${m} players${over?` · ${over} can't keep that many in mind`:""}`}
function dcampDraw(){
  const c=DCAMP, n=window._dcamp.keys.size, m=window._dcamp.players.size, ok=n>=c.min&&n<=c.max;
  $("#dcampKeys").innerHTML=dcampKeysHtml(); $("#dcampPlayers").innerHTML=dcampPlayersHtml();
  const el=document.getElementById("dcampCount"); el.className="chip "+(ok&&m?"good":"bad"); el.textContent=dcampCountText();
}
function dcampKeep(){api("/api/defense_camp_run",{draft:true,keys:[...window._dcamp.keys],players:[...window._dcamp.players]}).catch(e=>toast(e.message,true))}
function dcampToggle(kind,id){const s=window._dcamp[kind];s.has(id)?s.delete(id):s.add(id);dcampDraw();dcampKeep()}
function dcampGroup(pos,on){DCAMP.players.filter(p=>p.position===pos).forEach(p=>on?window._dcamp.players.add(p.player_id):window._dcamp.players.delete(p.player_id));dcampDraw();dcampKeep()}
function dcampRecommended(){window._dcamp.keys=new Set(DCAMP.recommended);dcampDraw();dcampKeep()}
function dcampClear(){window._dcamp.keys=new Set();dcampDraw();dcampKeep()}
function dcampBookToggle(on){window._dcamp.onlyBook=on;dcampDraw()}
async function runDefenseCamp(){
  try{await api("/api/defense_camp_run",{keys:[...window._dcamp.keys],players:[...window._dcamp.players]});toast("Defensive camp finished");go(tab,true)}catch(e){toast(e.message,true)}
}
function trainingBlock(t){
  const lab={playbook:"Playbook (75 %)",balanced:"Balanced (50 %)",personal:"Individual (25 % playbook)"};
  const r=t.report;
  const learn=!modOff("playbook_learning");
  return `${learn?`<p class="muted" style="margin-bottom:2px">Week's practices: time given to the playbook versus individual practice
    (playbook = meeting plays progress faster; individual = players progress on their attributes, especially the young ones).</p>
    <p class="row">${Object.entries(t.options).map(([k,v])=>`<button class="btn ${t.share===v?"primary":""}" onclick="setTraining(${v})">${lab[k]}</button>`).join("")}</p>`:""}
    ${stBlock(t.special_teams)}
    ${sitBlock(t.situational)}
    ${learn?nhBlock(t.no_huddle):""}
    ${r?`<p class="muted fs12">Week ${r.week}: ${r.players} player(s) improved (+${r.points} attribute points ; +${r.season} since the start of the season)${r.top&&r.top.length?" — "+r.top.map(x=>`${esc(x.name)} +${x.points}`).join(", "):""}</p>`:""}`;
}
function stBlock(st){
  if(!st)return "";
  const lab={light:"Minimum (0 %)",normal:"Normal (10 %)",intense:"Intensive (20 %)"};
  const pts=st.points, eff=pts>=0?"good":"bad";
  return `<p class="muted" style="margin:10px 0 2px">Special teams: time taken from the rest (playbook and personal training). It raises the preparation
    of your special units week after week: longer kickoffs, safer field goals, longer returns, tighter coverage, better onside kicks, more kicks blocked and fewer of yours.</p>
    <p class="row">${Object.entries(st.options).map(([k,v])=>`<button class="btn ${st.share===v?"primary":""}" onclick="setSt(${v})">${lab[k]}</button>`).join("")}</p>
    <div class="bar"><span class="l">Preparation</span><div class="t"><i class="cur" style="width:${st.readiness}%"></i></div><b style="width:34px;text-align:right">${Math.round(st.readiness)}</b></div>
    <p class="muted fs12">${st.rank?`#${st.rank} of ${st.teams} · `:""}<span class="${eff}">${pts>=0?"+":""}${num(pts,1)}</span> game advantage chunk
      (a chunk ≈ +1.5 yards per turnover, +1% field goal success, longer returns) ; an AI team trains at 10% (prep ~75).</p>${stAdvice(st.suggestions)}`;
}
function stAdvice(sg){
  if(!sg)return "";
  const t=sg.training, ub=sg.unused_backups||[], ex=sg.exposed_starters||[];
  const b=sg.blocks;
  return `${b?`<p class="muted fs12 my2">Against an average team, you block <b>${num(b.fg,1)}%</b> of field goals and <b>${num(b.punt,1)}%</b> of punts; <b>${num(b.own_fg,1)}%</b> and <b>${num(b.own_punt,1)}%</b> of yours are blocked. League average: ${num(b.league_fg,1)}% and ${num(b.league_punt,1)}%. Practice time, knowledge of the phase and the players you line up all count.</p>`:""}<p style="font-size:12px;margin:6px 0 2px"><b>Staff advice</b> — suggested practice: <b>${esc(t.level)}</b>. ${esc(t.why)}</p>
    ${ub.length?`<p class="muted fs12 my2">Backups not used on special teams: ${ub.slice(0,5).map(x=>`${esc(x.name)} (${esc(x.position)}, tackle ${x.tackle}, speed ${x.speed}${x.position==="RB"||x.position==="WR"||x.position==="TE"?" — offensive player who tackles":""})`).join(" · ")}</p>`:""}
    ${ex.length?`<p class="muted fs12 my2">Starters used on 3+ units (injury risk): ${ex.map(x=>`${esc(x.name)} (${x.phases.join("/")})`).join(" · ")}</p>`:""}`;
}
function sitBlock(sf){
  if(!sf)return "";
  const lab={light:"Minimum (0 %)",normal:"Normal (10 %)",intense:"Intensive (20 %)"};
  const side=(k,name)=>{const x=sf.sides[k];const eff=x.points>=0?"good":"bad";
    return `<div class="bar"><span class="l">${name}</span><div class="t"><i class="cur" style="width:${x.readiness}%"></i></div><b style="width:34px;text-align:right">${Math.round(x.readiness)}</b></div>
      <p class="muted" style="font-size:12px;margin:0 0 4px">${x.rank?`${x.rank} of ${x.teams} · `:""}<span class="${eff}">${x.points>=0?"+":""}${num(x.points,1)}</span> point(s) from team preparation in these situations</p>`};
  const m=sf.mastery||{}, sits=Object.keys(sf.labels||{});
  const row=k=>m[k]?sits.map(s=>`${esc(sf.labels[s])} ${Math.round(m[k][s])}`).join(" · "):"";
  return `<p class="muted" style="margin:10px 0 2px">Situational football: third down, short yardage / goal line, red zone and two-minute.
    Time taken from the rest (playbook and personal training). It raises your preparation in these situations week after week, on offense and on defense;
    players also learn them by playing them. A better prepared side gains the edge when the situation comes.</p>
    <p class="row">${Object.entries(sf.options).map(([k,v])=>`<button class="btn ${sf.share===v?"primary":""}" onclick="setSit(${v})">${lab[k]}</button>`).join("")}</p>
    ${side("offense","Offense")}${side("defense","Defense")}
    <p class="muted" style="font-size:12px;margin:6px 0 2px">This week's priority (twice the practice time for it, a little less for the others; an edge in that situation this week):</p>
    <p class="row"><button class="btn ${!sf.focus?"primary":""}" onclick="setSitFocus('')">All equally</button>${sits.map(s=>`<button class="btn ${sf.focus===s?"primary":""}" onclick="setSitFocus('${s}')">${esc(sf.labels[s])}</button>`).join("")}</p>
    ${m.offense&&!modOff("playbook_learning")?`<p class="muted fs12 my2">Starters' mastery — offense: ${row("offense")}</p>`:""}
    ${m.defense&&!modOff("playbook_learning")?`<p class="muted fs12 my2">Starters' mastery — defense: ${row("defense")}</p>`:""}
    <p class="muted fs12">An AI team trains at 10% (preparation ~${Math.round(sf.reference)}).</p>${sitAdvice(sf.advice,sf.labels)}`;
}
function nhBlock(nh){
  if(!nh)return "";
  const lab={light:"Minimum (0 %)",normal:"Normal (10 %)",intense:"Intensive (20 %)"};
  const m=nh.mastery;
  return `<p class="muted" style="margin:10px 0 2px">No huddle: time taken from the rest (playbook and personal training). Your offensive coordinator has a limited package of plays
    that your players rehearse without a huddle; only those plays are executed well at that tempo (2-minute offense, fast tempo). Players also learn them by playing them.</p>
    <p class="row">${Object.entries(nh.options).map(([k,v])=>`<button class="btn ${nh.share===v?"primary":""}" onclick="setNh(${v})">${lab[k]}</button>`).join("")}</p>
    ${nh.package.length?`<p class="muted fs12 my2">Package (${nh.package.length} plays) — starters' no-huddle mastery${m!=null?` <b>${Math.round(m)}</b>`:""} (a play outside the package: ${Math.round(nh.reference)}):
      ${nh.package.map(x=>`${esc(x.label)} <b>${Math.round(x.nh)}</b>${x.nh<x.play-8?` <span class="muted">(${Math.round(x.play)} in the huddle)</span>`:""}`).join(" · ")}</p>`:""}
    <p class="muted fs12">An AI team trains at 10%.</p>`;
}
async function setNh(v){try{await api("/api/nh_practice",{share:v});toast(`No huddle: ${v} % of time`);go(tab,true)}catch(e){toast(e.message,true)}}
function sitAdvice(a,labels){
  if(!a)return "";
  const is=a.issues||[];
  return `<p style="font-size:12px;margin:6px 0 2px"><b>Staff advice</b>${a.level?` — suggested practice: <b>${esc(a.level)}</b>`:""}${a.focus?`, priority: <b>${esc(labels[a.focus])}</b>`:""}. ${esc(a.why)}</p>
    ${is.length?`<p class="muted fs12 my2">${is.map(x=>`${esc(x.label)} (${x.side}): ${Math.round(x.rate*100)} % vs ${Math.round(x.league*100)} % on ${x.plays} plays`).join(" · ")}</p>`:""}`;
}
async function setSitFocus(v){try{await api("/api/sit_focus",{situation:v});toast(v?"Priority set for this week":"All situations equally");go(tab,true)}catch(e){toast(e.message,true)}}
async function setSit(v){try{await api("/api/sit_practice",{share:v});toast(`Situational football: ${v} % of time`);go(tab,true)}catch(e){toast(e.message,true)}}
async function setSt(v){try{await api("/api/st_practice",{share:v});toast(`Special Teams: ${v} % of time`);go(tab,true)}catch(e){toast(e.message,true)}}
async function setTraining(v){try{await api("/api/training_focus",{playbook:v});toast(`Drills: ${v} % playbook`);go(tab,true)}catch(e){toast(e.message,true)}}
function playbookBlock(pb){
  if(!pb)return "";
  const skills=pb.filter(r=>r.skill).sort((a,b)=>b.mastery-a.mastery);
  const rows=pb.filter(r=>!r.skill).sort((a,b)=>(b.base-a.base)||(b.mastery-a.mastery));
  const bar=r=>`<div class="bar"><span class="l">${r.base?"★ ":""}${esc(r.label)}</span><div class="t"><i class="cur" style="width:${r.mastery}%"></i></div><b style="width:34px;text-align:right">${Math.round(r.mastery)}</b></div>`;
  return `${skills.length?`<h3 class="sech">Assignments <span class="muted fs12 fw4">what he can do in any play (blocks, protections, line tasks)</span></h3>${skills.map(bar).join("")}`:""}
    <h3 class="sech">Playbook <span class="muted fs12 fw4">mastery of every play (★ base offense; 66 = league average)</span></h3>
    ${rows.map(r=>`<div class="bar"><span class="l">${r.base?"★ ":""}${esc(r.label)}</span><div class="t"><i class="cur" style="width:${r.mastery}%"></i></div><b style="width:34px;text-align:right">${Math.round(r.mastery)}</b></div>`).join("")}`;
}

/* ---------- Coaches meeting (lundi) ---------- */
function meetingCard(m,withActions=true,part){
  if(!m.available)return "";
  const g=m.next_game, r=m.review, f=m.focus;
  const stat=(label,a,b)=>`<tr><td class="num">${a}</td><td class="muted" style="text-align:center">${label}</td><td class="num">${b}</td></tr>`;
  let review=`<p class="muted">No games played yet.</p>`;
  if(r){
    const d=r.detail, me=S.team, ts=d?d.teams[me]:null, os=d?d.teams[r.opponent]:null;
    review=`<p><b class="${r.result==="W"?"good":r.result==="L"?"bad":""}">${r.result==="W"?"Win":r.result==="L"?"Loss":"Tie"} ${r.for}-${r.against}</b> ${r.at_home?"vs":"at"} ${esc(r.opponent)} (${weekTxt(r.week)})
      ${r.game_id!=null?` <button class="btn" onclick="showBoxScore('${esc(r.game_id)}')">Box score</button>`:""}${r.replay?` <button class="btn" onclick="R2D.onlyHl=false;openFullReplay('${esc(r.game_id)}')">▶ View in 2D</button> <button class="btn" onclick="R2D.onlyHl=true;openFullReplay('${esc(r.game_id)}')">Highlights</button>`:""}</p>
      ${d?`<table class="scores"><tr><th class="num">${esc(me)}</th><th></th><th class="num">${esc(r.opponent)}</th></tr>
        ${stat("Yards",ts.yards,os.yards)}${stat("Passing Yards",ts.pass_yards,os.pass_yards)}${stat("Rushing yards",ts.rush_yards,os.rush_yards)}
        ${stat("1st downs",ts.first_downs,os.first_downs)}${stat("3rd down",ts.third_down,os.third_down)}${stat("Sacks allowed",ts.sacks_taken,os.sacks_taken)}
        ${stat("Fumbles lost",ts.turnovers,os.turnovers)}${stat("Explosive plays",ts.explosive,os.explosive)}</table>
        <details><summary class="muted">Key Plays (${d.scoring.length})</summary>${d.scoring.map(x=>`<div class="muted fs12">Q${x.quarter} ${x.clock} · ${esc(x.text)}</div>`).join("")}</details>`
        :`<p class="muted fs12">Details unavailable (game played with the old engine).</p>`}`;
  }
  const title=m.playoffs?`Playoffs · ${esc(m.round||"")}`:m.preseason?esc(m.week):`Week ${m.week}`;
  if(!g&&m.preseason)return `<div class="card"><h2>${title} · Coaches meeting</h2><p class="muted">No opponent this week: the camp is about learning. Set how the practice time is shared (the weekly learning of every player runs at the end of the week, then the next step starts).</p>
    ${m.training?trainingBlock(m.training):""}</div>`;
  if(!g)return `<div class="card"><h2>${title} · Coaches meeting</h2><p class="muted">${m.playoffs?"Your team is not playing this round (unqualified, eliminated, or bye).":"Bye week: no game."}</p>${review}
    ${m.playoffs?`<button class="btn primary" onclick="simRound()">Simulate Round</button>`:""}</div>`;
  if(modeOf()==="gm")return `<div class="card"><h2>${title}</h2><p>Next game: <b>${g.at_home?"vs":"at"} ${esc(g.opponent)}</b> (${m.playoffs?esc(g.round):"week "+g.week}). Your AI coach handles the game plan and practices.</p>
    <h3>Last game review</h3>${review}${matchButtons(m)}</div>`;
  const sc=m.scouting, keys=(sc.report.keys||[]).slice(0,5), reads=sc.report.reads||[];
  const planOf=side=>m.can_plan?m.can_plan[side]:m.can_coach;               // mode Carrière : un coordinateur offensif ne prépare que l'attaque
  const opt=(list,sel,side)=>list.map(o=>`<label class="chip" style="cursor:pointer;margin:2px;display:inline-block"><input type="checkbox" ${sel.includes(o.id)?"checked":""} ${planOf(side)?"":"disabled"} onchange="toggleFocus('${side}','${o.id}',this)"> ${esc(o.label)}</label>`).join("");
  const sug=(f.suggestions||[]).map(x=>`<li><b>${esc((f[x.side+"_options"].find(o=>o.id===x.focus)||{}).label||x.focus)}</b> (${x.side==="offense"?"offense":"defense"}) — ${esc(x.reason)}${x.prior?` <span class="muted">(from their staff's reputation)</span>`:""} ${planOf(x.side)?`<button class="btn" onclick="applySuggestion('${x.side}','${x.focus}')">Select</button>`:""}</li>`).join("");
  const dbl=f.double||{max:0,options:{rushers:[],receivers:[]},rushers:[],receivers:[]};
  window._focus={offense:[...f.offense],defense:[...f.defense],max:f.max,double:{rushers:[...dbl.rushers],receivers:[...dbl.receivers],max:dbl.max}};
  const dopt=(list,key,side)=>list.map(o=>`<label class="chip" style="cursor:pointer;margin:2px;display:inline-block" title="${esc(o.name)}: rating ${num(o.value,0)}, grade ${num(o.grade,0)}"><input type="checkbox" ${dbl[key].includes(o.id)?"checked":""} ${planOf(side)?"":"disabled"} onchange="toggleDouble('${key}','${o.id}',this)"> ${esc(o.name)} <span class="muted">${esc(o.position)} ${num(o.value,0)}</span></label>`).join("");
  const dblBox=(key,side,title,help)=>dbl.max?`<div class="mt8"><b>${title}</b> <span class="muted fs12">(${dbl.max} at most) ${help}</span><div>${dopt(dbl.options[key],key,side)}</div></div>`:"";
  const head=`<div class="card"><h2>${title} · Coaches meeting</h2>
    <p>Next Game: <b>${g.at_home?"vs":"at"} ${esc(g.opponent)}</b> (${m.playoffs?esc(g.round):"week "+g.week}). Monday: game review, scouting, week focus, and play calling sheet.</p>
    <div class="grid2"><div><h3>Last game review</h3>${review}</div>
    <div><h3>Scouting: ${esc(g.opponent)}</h3>${keys.length?`<ul>${keys.map(k=>`<li>${esc(k)} ${keepBtn(k,g.opponent)}</li>`).join("")}</ul>`:`<p class="muted">Not enough games analyzed yet: use the staff profile below (scheme and philosophy) to build your game plan.</p>`}
      ${reads.length?`<h3>Reading their front (run game)</h3><ul>${reads.map(k=>`<li>${esc(k)}</li>`).join("")}</ul>`:""}
      ${sc.special?`<h3>2-minute / 5-minute offense</h3>${specialLines(sc.special.opponent)}<h3>What they know about you</h3>${specialLines(sc.special.you)}`:""}
      <button class="btn" onclick="cache.scoutTeam='${esc(g.opponent)}';go('scouting')">Full report</button></div></div>`;
  const decisions=`<div class="card"><h3 class="mt0">Decisions: focus of the week <span class="muted fs12">(${f.max} by side; +${f.points} execution pts × coordinator efficiency: offense ×${f.quality_offense}, defense ×${f.quality_defense})</span></h3>
    ${m.can_coach?"":`<p class="muted">GM Mode: the AI staff chooses the game plan.</p>`}
    <div class="grid2"><div><b>Offense</b>${planOf("offense")?"":` <span class="muted fs12">prepared by your offensive coordinator</span>`}<div>${opt(f.offense_options,f.offense,"offense")}</div>${dblBox("rushers","offense","Double team their pass rushers","One of your blockers (or your RB / TE if your line has none to spare) helps against each of them: fewer sacks, slightly less protection elsewhere.")}</div><div><b>Defense</b>${planOf("defense")?"":` <span class="muted fs12">prepared by your defensive coordinator</span>`}<div>${opt(f.defense_options,f.defense,"defense")}</div>${dblBox("receivers","defense","Double team their receivers","Bracket coverage on each of them: far fewer targets for him, a little more room for the others.")}</div></div>
    ${sug?`<p class="muted" style="margin-bottom:2px">Scouting advice:</p><ul>${sug}</ul>`:""}
    ${m.training?trainingBlock(m.training):""}
    ${m.practice&&m.practice.length&&!modOff("playbook_learning")?`<p class="muted" style="margin-bottom:2px">Plays worked this week (play calling sheet + offensive focus; average mastery of your offense):</p>
      <p>${m.practice.map(p=>`<span class="chip">${esc(p.label)} ${num(p.mastery,0)}</span>`).join(" ")}</p>`:""}
    ${withActions?matchButtons(m):""}</div>`;
  const staffBlock=staffCard(sc.staff,g.opponent)+lastSeasonBlock(sc.last_season,g.opponent);
  return part==="review"?head+"</div>"+NB.card(g.opponent)+staffBlock:part==="focus"?staffBlock+decisions:head+decisions.replace('<div class="card"><h3 class="mt0">','<h3>')+NB.card(g.opponent)+staffBlock;
}
const matchButtons=m=>`<p class="row">${m.can_coach?`<button class="btn primary" onclick="startLive()">▶ Play live game</button>`:modeOf()==="gm"?`<button class="btn primary" onclick="startLive()">👁 Watch game</button>`:""}
      <button class="btn ${m.can_coach||modeOf()==="gm"?"":"primary"}" onclick="${m.playoffs?"simRound()":"simWeeks(1)"}">⏩ Simulate ${m.playoffs?"Round":"week"}</button></p>`;

/* ---------- Semaine de jeu jour par jour ---------- */
function weekCard(m,wd){
  if(S.overview.quick_week&&m.available&&m.next_game)return quickWeekCard(m,wd);
  if(!m.available||!m.next_game||!wd||!wd.available||wd.bye||!wd.can_coach)return meetingCard(m)+(m.available&&m.next_game&&m.can_scout?collegeCard():"");
  const after=wd.days[wd.days.findIndex(d=>d.id===wd.day)+1]||{},gameDay=wd.days.find(d=>d.id==="sun").label,slot=(wd.game||{}).slot||{};
  const stepper=`<div class="card"><div class="row g6">${wd.days.map(d=>`<span class="chip ${d.state==="current"?"good":""}" style="${d.state==="done"?"opacity:.55":""}${d.state==="current"?";font-weight:700":""}">${d.state==="done"?"✓ ":""}${d.label} <span class="muted fs11">${d.role}</span></span>`).join('<span class="muted">›</span>')}</div>${slot.label||wd.short?`<p class="my4">${slot.label?`<span class="chip prime">${esc(slot.label)}</span> ${esc(slot.day)}, ${esc(slot.date)}, ${esc(slot.time)}. `:""}${wd.short?`<span class="warn">Short week: ${num(wd.rest,0)} days since your last game, ${wd.short===2?"two practices":"one practice"} fewer, and tired players recover less.</span>`:""}</p>`:""}${rivalLine(wd.game)}</div>`;
  const next=wd.day!=="sun"?`<p class="row"><button class="btn primary" onclick="weekAdvance()">${esc(({mon:"Finish the coaches meeting",sat:"Finish the day"}[wd.day]||"Next day")+" → "+after.label+(after.id==="sun"?" (game)":""))}</button>
    ${wd.day==="mon"?`<button class="btn" onclick="weekSkip()">Skip to game</button>`:""}</p>`:"";
  let body="";
  const bld=wd.day==="sun"?"":`<div class="card"><label class="row" style="gap:8px;cursor:pointer"><input type="checkbox" ${wd.team_building?"checked":""} onchange="setTeamBuilding(this.checked)"> <b>Team building this week</b> <span class="muted fs12">morale +3 for everyone and team cohesion up, but the last practice of the week is skipped.</span></label></div>`;
  if(wd.day==="mon"){
    const tabs=[["review","📋 Review & Scouting",meetingCard(m,false,"review")],["focus","🎯 Focus & Practices",meetingCard(m,false,"focus")],["sheet","📝 Play calling sheet",sheetCard()],
      ...(m.can_scout?[["college","🎓 College Scouting",collegeCard()]]:[]),["team","🤝 Team building",bld]];
    const cur=tabs.some(t=>t[0]===cache.meetTab)?cache.meetTab:"review";
    body=`<div class="subnav">${tabs.map(t=>`<button class="mt ${t[0]===cur?"on":""}" data-mt="${t[0]}" onclick="setMeetTab('${t[0]}')">${t[1]}</button>`).join("")}</div>`+
      tabs.map(t=>`<div class="mpanel" data-mt="${t[0]}" style="display:${t[0]===cur?"block":"none"}">${t[2]}</div>`).join("")+`<div class="card mt8">${next}</div>`;
  }
  else if(wd.day==="sat")body=saturdayCard()+`<div class="card mt8">${next}</div>`;
  else if(wd.day==="sun")body=`<div class="card"><h2>${esc(gameDay)} · Game Day</h2>${accumHtml(wd)}${matchButtons(m)}</div>`;
  else{
    const curDay=wd.days.find(d=>d.id===wd.day);
    if(curDay.team_building)return stepper+`<div class="card"><h2>${curDay.label} · Team building</h2><p class="muted">Today's practice is replaced by a team building session: morale +3 for everyone and team cohesion up. Untick it below to practice instead.</p>${accumHtml(wd)}${next}</div>`+bld;
    const cur=curDay.choice||{offense:null,defense:null};
    const sel=(side,list,v)=>`<select onchange="trainPick('${wd.day}','${side}',this.value)"><option value="">Light session (no focus)</option>${list.map(o=>`<option value="${o.id}" ${o.id===v?"selected":""}>${esc(o.label)}</option>`).join("")}</select>`;
    body=`<div class="card"><h2>${wd.days.find(d=>d.id===wd.day).label} · Practice</h2>
      <p class="muted">An offensive focus (you improve this play family) and a defensive one (you reduce their offense's performance on this family). Repeated days on the same focus accumulate; each loaded session increases the risk of practice injury (currently ×${wd.injury_risk}).</p>
      <div class="grid2"><label>Offense ${sel("offense",wd.options.offense,cur.offense)}</label><label>Defense ${wd.can_plan&&!wd.can_plan.defense?`<span class="muted">AI managed</span>`:sel("defense",wd.options.defense,cur.defense)}</label></div>
      ${accumHtml(wd)}${next}</div>`+bld;
  }
  return stepper+body;
}
const accumHtml=wd=>{
  const row=(l)=>l.length?l.map(x=>`${esc(x.label)} <b>×${x.weight}</b>`).join(" · "):"–";
  return `<p><b>Accumulated Bonuses</b> (cap ×${wd.max_weight}) — Offense: ${row(wd.accumulated.offense)} · defense: ${row(wd.accumulated.defense)}</p>`;
};
function setMeetTab(k){cache.meetTab=k;document.querySelectorAll('.mpanel').forEach(e=>e.style.display=e.dataset.mt===k?'block':'none');document.querySelectorAll('.subnav button.mt').forEach(b=>b.classList.toggle('on',b.dataset.mt===k))}
async function setTeamBuilding(on){try{await api("/api/team_building",{on});toast(on?"Team building planned this week":"Team building canceled");vSeason()}catch(e){toast(e.message,true)}}
/* « week 5 », ou le nom de la ronde en playoffs */
const weekTxt=w=>typeof w==="number"||/^\d+$/.test(w)?`week ${w}`:esc(w);
async function weekAdvance(){try{await api("/api/week_advance",{});await vSeason();updateNextSub()}catch(e){toast(e.message,true)}}
async function weekSkip(){try{await api("/api/week_skip",{});await vSeason();updateNextSub()}catch(e){toast(e.message,true)}}
window._train={};
async function trainPick(day,side,value){
  const t=window._train[day]||(window._train[day]={});t[side]=value||null;
  try{await api("/api/week_training",{day,offense:t.offense||null,defense:t.defense||null});vSeason()}catch(e){toast(e.message,true)}
}


/* ---------- Scouting universitaire (lundi) ---------- */
let COL={position:"QB",q:"",view:null};
function collegeCard(){return `<div class="card" id="collegeCard"><h2>College scouting</h2><p class="muted">Loading...</p></div>`}
async function loadCollege(){
  const qs="?position="+COL.position+(COL.q?"&q="+encodeURIComponent(COL.q):"");
  try{COL.view=await api("/api/prospect_scouting"+qs);renderCollege()}catch(e){const el=document.getElementById("collegeCard");if(el)el.innerHTML=`<h2>College scouting</h2><p class="muted">${esc(e.message)}</p>`}
}
function renderCollege(){
  const el=document.getElementById("collegeCard"),v=COL.view;if(!el||!v)return;
  if(!v.available){el.innerHTML=`<h2>College scouting</h2><p class="muted">${esc(v.reason||"")}</p>`;return}
  const line=l=>Object.entries(l||{}).map(([k,x])=>`${x} ${k.replace("pass_","").replace("rush_","").replace("rec_","").replace("_"," ")}`).join(" · ")||"—";
  const as=v.assigned, left=v.budget-v.used;
  const prow=r=>`<tr><td><a class="pl" onclick="showPlayer('${r.player_id}')">${esc(r.name)}</a> ${posTag(r.position)} <span class="muted">${esc(r.college)}</span></td>
    <td class="muted fs12">${r.games?r.games+" m · ":""}${esc(line(r.line))}</td>
    <td class="num">${r.estimate?(r.estimate.known?`${gr(r.estimate.grade)} <span class="muted">/</span> ${gr(r.estimate.potential)}`:`${letterTag(r.estimate.letter)} <span class="muted">/</span> ${r.estimate.pot_letter?letterTag(r.estimate.pot_letter):"–"}`):"–"}</td>
    <td class="num" title="The more accurate, the fewer mistakes your scouts make">×${r.precision}</td>
    <td>${r.scouted?`<button class="btn" onclick="collegeToggle('players','${r.player_id}')">Remove</button>`:`<button class="btn" ${left<v.costs.player?"disabled":""} onclick="collegeToggle('players','${r.player_id}')">Scout (${v.costs.player})</button>`}</td></tr>`;
  const head=`<thead><tr><th>Prospect</th><th>Season</th><th class="num" title="Grade / potential: letters (A+ to D) as long as the prospect is lightly scouted, numerical grades from tier 3">Eval.</th><th class="num">Accuracy</th><th></th></tr></thead>`;
  const rank=v.ranking.slice(0,10).map(r=>`<tr><td class="num">${r.rank}</td><td>${esc(r.college)}</td><td class="num">${r.wins}-${r.losses}</td></tr>`).join("");
  const res=v.results.slice(0,6).map(g=>`<div class="muted fs12">${esc(g.away)} ${g.away_score} @ ${esc(g.home)} ${g.home_score}</div>`).join("");
  el.innerHTML=`<h2>College scouting <span class="muted" style="font-size:13px;font-weight:400">week ${v.college_week}/${v.last_week} · draft ${v.draft_year}</span></h2>
    <p class="muted">Your scout level: ${v.level} → <b>${v.budget} points</b> per week (full position:  ${v.costs.position}, specific player: ${v.costs.player}). A position slightly improves the reading of all prospects; a player is much better known. Sessions accumulate from week to week.
      Used: <b>${v.used}</b> / ${v.budget}.</p>
    <div class="grid2"><div><h3>Standings</h3><table class="scores"><tbody>${rank||`<tr><td class="muted">Season not started</td></tr>`}</tbody></table></div>
      <div><h3>Week results</h3>${res||`<p class="muted">No games.</p>`}</div></div>
    <h3>Positions to scout this week</h3>
    <p class="row">${v.positions.map(p=>`<button class="btn ${as.positions.includes(p)?"primary":""}" ${!as.positions.includes(p)&&left<v.costs.position?"disabled":""} onclick="collegeToggle('positions','${p}')">${p}${v.position_reps[p]?` <span class="muted">×${v.position_reps[p]}</span>`:""}</button>`).join("")}</p>
    <h3>Prospects</h3>
    <div class="row"><label>Best at Position <select onchange="COL.position=this.value;COL.q='';loadCollege()">${v.positions.map(p=>`<option ${p===v.position?"selected":""}>${p}</option>`).join("")}</select></label>
      <input id="colQ" placeholder="Search prospect" value="${esc(COL.q)}" onkeydown="if(event.key==='Enter'){COL.q=this.value;loadCollege()}"> <button class="btn" onclick="COL.q=document.getElementById('colQ').value;loadCollege()">Search</button></div>
    ${v.search.length?`<table class="scores">${head}<tbody>${v.search.map(prow).join("")}</tbody></table>`:`<table class="scores">${head}<tbody>${v.leaders.map(prow).join("")}</tbody></table>`}
    ${v.watched.length?`<h3>Watched Prospects</h3><table class="scores">${head}<tbody>${v.watched.map(prow).join("")}</tbody></table>`:""}`;
}
async function collegeToggle(kind,id){
  const a=COL.view.assigned, list=[...a[kind]], i=list.indexOf(id);
  if(i>=0)list.splice(i,1);else list.push(id);
  try{COL.view=await api("/api/prospect_scout",{positions:kind==="positions"?list:a.positions,players:kind==="players"?list:a.players});await loadCollege()}catch(e){toast(e.message,true)}
}

/* ---------- Play calling sheet ---------- */
function sheetCard(){return `<div class="card" id="sheetCard"><h2>Play calling sheet</h2><p class="muted">Loading...</p></div>`}
const loadSheet=()=>CS.load();              // la feuille elle-même : callsheet.js
async function saveFocus(){
  try{const d=window._focus.double;await api("/api/meeting_focus",{offense:window._focus.offense,defense:window._focus.defense,double:d?{rushers:d.rushers,receivers:d.receivers}:undefined});toast("Saved game plan")}catch(e){toast(e.message,true);vSeason()}
}
function toggleFocus(side,id,box){
  const list=window._focus[side], i=list.indexOf(id);
  if(i>=0)list.splice(i,1);
  else{if(list.length>=window._focus.max){box.checked=false;toast(`At most ${window._focus.max} Side focus`,true);return}list.push(id)}
  saveFocus();
}
function toggleDouble(key,id,box){
  const d=window._focus.double, list=d[key], i=list.indexOf(id);
  if(i>=0)list.splice(i,1);
  else{if(list.length>=d.max){box.checked=false;toast(`At most ${d.max} players to double team`,true);return}list.push(id)}
  saveFocus();
}
function applySuggestion(side,id){
  const list=window._focus[side];
  if(!list.includes(id)){if(list.length>=window._focus.max)list.shift();list.push(id)}
  saveFocus().then(vSeason);
}


/* ---------- Samedi : revue de la semaine, conférence de presse, réunion d'équipe ---------- */
function saturdayCard(){
  const d=window._sat;
  if(!d||!d.available||d.bye)return `<div class="card"><h2>Saturday</h2><p class="muted">Nothing this week.</p></div>`;
  const tabs=[["recap","📰 Week recap"],["press","🎙️ Press conference"+(d.press.done?" ✓":"")],...(d.meeting?[["meet","🤝 Team meeting"+(d.meeting.chosen?" ✓":"")]]:[])];
  const cur=tabs.some(t=>t[0]===cache.satTab)?cache.satTab:"recap";
  const panels={recap:satRecap(d.recap),press:satPress(d),meet:d.meeting?satMeeting(d):""};
  return `<div class="subnav">${tabs.map(t=>`<button class="mt ${t[0]===cur?"on":""}" data-mt="${t[0]}" onclick="setSatTab('${t[0]}')">${t[1]}</button>`).join("")}</div>`+
    tabs.map(t=>`<div class="mpanel" data-mt="${t[0]}" style="display:${t[0]===cur?"block":"none"}">${panels[t[0]]}</div>`).join("");
}
function setSatTab(k){cache.satTab=k;setMeetTab(k)}
const satOrd=n=>n+((n%100>=11&&n%100<=13)?"th":{1:"st",2:"nd",3:"rd"}[n%10]||"th");
function satRecap(r){
  const rv=r.review, st=r.streak;
  const last=rv?`<p><span class="chip ${rv.result==="W"?"good":rv.result==="L"?"bad":""}">${rv.result}</span> <b>${rv.for}-${rv.against}</b> ${rv.at_home?"vs":"at"} ${esc(rv.opponent)} <span class="muted">(${weekTxt(rv.week)})</span></p>`:`<p class="muted">No game played yet.</p>`;
  const inj=r.injured.length?`<ul>${r.injured.map(i=>`<li>${nameLink(i)} ${posTag(i.position)} <span class="muted">out ${i.weeks} week(s)</span></li>`).join("")}</ul>`:`<p class="muted">No injured starter.</p>`;
  const clip=(r.clippings||[]).length?`<h3>Press clippings</h3>${r.clippings.map(c=>`<p class="muted">${esc(c.when?c.when[0].toUpperCase()+c.when.slice(1):"Week "+c.week)}${c.by?`, to ${esc(c.by)}`:""}: <i>“${esc(c.quote)}”</i></p>`).join("")}`:"";
  return `<div class="card"><h2 class="mt0">Week recap</h2>${last}
    <p>Record <b>${esc(r.record)}</b>${r.rank?` · ${satOrd(r.rank)} of ${r.teams} in the league`:""}${st?` · <span class="${st>0?"good":"bad"}">${Math.abs(st)} ${st>0?"wins":"losses"} in a row</span>`:""}</p>
    <p>Next: <b>${r.next.at_home?"vs":"at"} ${esc(r.next.opponent)}</b>${r.next.record?` <span class="muted">(${esc(r.next.record)})</span>`:""}</p>
    <h3>Injuries</h3>${inj}
    <h3>Club</h3><p>${modOff("team_chemistry")?"":`Locker room: <b>${r.locker?esc(String(r.locker.label)):"–"}</b>${r.locker?` <span class="muted">(cohesion ${num(r.locker.value,0)}, morale ${num(r.locker.morale,0)})</span>`:""} · `}Fans' popularity: <b>${r.popularity}</b> · Owner's patience: <b>${r.owner.patience}</b>${r.owner.expected_wins?` <span class="muted">(goal ${num(r.owner.expected_wins,1)} wins)</span>`:""}</p>${clip}</div>`;
}
/* ce qu'une réponse déplace : ce qu'elle donne, ce qu'elle coûte (Game/tradeoffs.py) */
const hintList=l=>(l||[]).map(h=>h.good==null?`<span class="muted">${esc(h.text)}</span>`:`<span class="${h.good?"good":"bad"}${h.big?" big":""}">${h.good?"+":"−"} ${esc(h.text)}</span>`).join("");
function satPress(d){
  const act=d.can_act;
  return `<div class="card"><h2 class="mt0">Press conference</h2>
    <p class="muted">Three questions, and no right answer: what pleases ${modOff("team_chemistry")?"the fans":"the locker room"} costs you somewhere else. A bold answer is a <b>promise</b> that Sunday's result will confirm or break, and repeating yourself wears thin. The last answer of each list changes nothing at all.</p>
    ${d.press.questions.map(q=>`<div style="margin:12px 0;padding:8px;border-left:3px solid var(--accent,#4a90d9)">${pressWho(q)}<p><b>“${esc(q.text)}”</b></p>
      ${q.answers.map(a=>`<p style="margin:3px 0"><button class="btn ${q.chosen===a.id?"primary":""}" ${(q.chosen!==null&&q.chosen!==undefined)||!act?"disabled":""} onclick="pressAnswer(${q.index},${a.id})">${esc(a.text)}</button> <span class="hints">${hintList(a.hints)}</span></p>`).join("")}</div>`).join("")}
    ${d.press.done?`<p class="good">Press conference over.</p>`:""}</div>`;
}
function satMeeting(d){
  const m=d.meeting, act=d.can_act;
  return `<div class="card"><h2 class="mt0">Team meeting</h2>
    <p class="muted">One speech per week, and each one costs something. It depends on how the last game went, and the same speech twice in a row works half as well.</p>
    <div class="grid2">${m.options.map(o=>`<div class="card m0"><b>${esc(o.label)}</b><p class="muted fs12">${esc(o.detail)}</p>
      <p class="hints">${hintList(o.hints)}</p>${o.again?`<p class="warn fs12">You gave this one last week.</p>`:""}
      <button class="btn ${m.chosen===o.id?"primary":""}" ${m.chosen||!act?"disabled":""} onclick="teamSpeech('${o.id}')">${m.chosen===o.id?"Given":"Give this speech"}</button></div>`).join("")}</div></div>`;
}
async function pressAnswer(index,choice){try{await api("/api/press_answer",{index,choice});vSeason()}catch(e){toast(e.message,true)}}
async function teamSpeech(speech){try{await api("/api/team_speech",{speech});vSeason()}catch(e){toast(e.message,true)}}

/* ---------- Opposing staff: scheme and philosophy are public (Game/scouting_api.staff_profile) ---------- */
function staffMeters(ms){return ms.map(m=>`<div class="bar" title="${esc(m.label)}: ${m.value}/100"><span class="l" style="width:92px;font-size:12px">${esc(m.low)}</span><div class="t"><i style="width:${m.value}%"></i></div><span class="l" style="width:130px;font-size:12px;text-align:right">${esc(m.high)}</span></div>`).join("")}
function staffSide(title,x){
  if(!x)return "";
  return `<div><h3 style="margin:0 0 2px">${title}: ${esc(x.scheme||"?")}</h3><p class="muted mb4 mt0">Coordinator ${esc(x.name)}${x.tagline?" · "+esc(x.tagline):""}</p>
    ${staffMeters(x.meters)}${x.expect.length?`<p style="margin:6px 0 2px"><b>Expect:</b> ${x.expect.map(esc).join(" · ")}</p>`:""}
    ${x.philosophy?`<p class="muted" style="font-size:12px;margin:4px 0">${esc(x.philosophy)}</p>`:""}
    ${x.weaknesses&&x.weaknesses.length?`<p class="fs12 my2"><span class="warn">Weak against:</span> ${x.weaknesses.map(esc).join(" · ")}</p>`:""}</div>`;
}
function staffCard(st,team){
  if(!st||(!st.offense&&!st.defense))return "";
  return `<div class="card"><h2 class="mt0">${esc(team||st.team)}: coaching staff <span class="muted fs12 fw4">public knowledge: scheme and philosophy${st.hc?" · head coach "+esc(st.hc.name):""}</span></h2>
    <div class="grid2">${staffSide("Offense",st.offense)}${staffSide("Defense",st.defense)}</div>${st.hc&&st.hc.st_style?`<p class="muted" style="margin:8px 0 0">Special teams: ${esc(st.hc.st_style)} (${st.hc.st_focus}/100).</p>`:""}${staffHistory(st)}</div>`;
}

function staffHistory(st){
  const h=(st&&st.history)||[];
  if(!h.length)return `<p class="muted fs12">No record of this staff's previous seasons yet (history starts with the first season played).</p>`;
  const line=(label,x)=>x?`${label} <b>${esc(x.name)}</b> (${esc(x.scheme||"?")})${x.same?"":` <span class="warn">changed</span>`}`:"";
  return `<p style="font-size:12px;margin:6px 0 0"><b>Previous seasons:</b> ${h.map(y=>`${y.year}: ${[line("OC",y.oc),line("DC",y.dc)].filter(Boolean).join(" · ")}`).join(" | ")}</p>`;
}
function lastSeasonBlock(ls,team){
  if(!ls)return "";
  const r=ls.record, o=ls.offense, d=ls.defense;
  return `<div class="card"><h2 class="mt0">${esc(team)} in ${ls.year} <span class="muted fs12 fw4">last season's tendencies (their staff may have changed)</span></h2>
    <p>${r?`Record ${r.wins}-${r.losses} · ${r.points_for} points scored / ${r.points_against} allowed`:""}${o?` · offense ${o.pass_pct}% pass / ${o.run_pct}% run, ${o.yds_per_play} yds/play`:""}${d?` · defense ${d.man_pct}% man / ${d.zone_pct}% zone, blitz ${d.blitz_pct}%`:""}</p>
    ${ls.keys.length?`<ul>${ls.keys.map(k=>`<li>${esc(k)}</li>`).join("")}</ul>`:""}
    <button class="btn" onclick="cache.scoutTeam='${esc(team)}';cache.scoutYear=${ls.year};go('scouting')">Full ${ls.year} report</button></div>`;
}
