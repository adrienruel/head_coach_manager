/* ---------- Saison ---------- */
function leadersCard(s){
  if(!s.leaders||!Object.keys(s.leaders).length)return "";
  return `<div class="card"><h2>Season leaders</h2><div class="grid2">${Object.entries(s.leaders).filter(([k,v])=>v.length).map(([title,list])=>`<table class="scores"><tr><th colspan="3">${esc(title)}</th></tr>${list.map(p=>`<tr><td><a class="pl" onclick="showPlayer('${p.player_id}')">${esc(p.name)}</a> ${posTag(p.position)}</td><td class="muted">${esc(p.team)}</td><td class="num"><b>${p.value}</b></td></tr>`).join("")}</table>`).join("")}</div></div>`;
}
function planCard(s){
  if(!s.plan_options||s.regular_done||modeOf()==="gm")return "";
  S.planNow={...s.week_plan};
  const sel=(k,list,cur)=>`<select onchange="setPlan('${k}',this.value)">${list.map(o=>`<option value="${o.id}" ${o.id===cur?"selected":""}>${esc(o.label)}</option>`).join("")}</select>`;
  return `<div class="card"><h2>Standing week plan</h2><div class="row"><label>Game plan (Monday) ${sel("plan",s.plan_options.plan,s.week_plan.plan)}</label>
    <label>Practices (Tuesday–Friday) ${sel("practice",s.plan_options.practice,s.week_plan.practice)}</label></div>
    <p class="muted">Applies every week, simulated or played, on top of the day-by-day choices of the Week tab. The game plan highlights well-graded players at the concerned positions; practice strengthens the offense or defense, or shortens injuries (recovery). Valid until you change it.</p></div>`;
}
async function setPlan(kind,value){
  const cur=(S.planNow||{practice:"balanced",plan:"balanced"});cur[kind]=value;S.planNow=cur;
  try{await api("/api/week_plan",{practice:cur.practice,plan:cur.plan});toast("Week plan saved")}catch(e){toast(e.message,true)}
}
const COUNT_LABELS={pass_blocks:"Pass blocks",press_allowed:"Press. allowed",sacks_allowed:"Sacks allowed",run_blocks:"Run blocks",run_wins:"Run blocks won",pressures:"Pressures",cov_targets:"Cov. targets",cov_cmp:"Cov. comp.",cov_yds:"Cov. yds",cov_td:"Cov. TD",pds:"Passes def.",pass_att:"Passes",pass_cmp:"Comp.",pass_yds:"Pass yds",pass_td:"Passing TD",int_thrown:"INT",rush_att:"Runs",rush_yds:"Rush Yds",rush_td:"Rushing TD",targets:"Targets",rec:"Rec.",rec_yds:"Rec. yds",rec_td:"Receiving TD",tackles:"Tackles",tfl:"TFL",sacks:"Sacks",ints:"Int.",fga:"FG attempted",fgm:"FG made",punts:"Punts",punt_yds:"Punt yds",punt_in20:"Punts in 20",punt_tb:"Punt TB",fumbles_lost:"Fumbles",long_snaps:"Long snaps",bad_snaps:"Bad snaps",st_snaps:"ST snaps",st_tackles:"ST tackles",kick_blocks:"Kicks blocked",kr_att:"Kick returns",kr_yds:"KR yds",kr_td:"KR TD",pr_att:"Punt returns",pr_yds:"PR yds",pr_td:"PR TD",forced_fum:"Forced fumbles",fum_rec:"Fumble rec.",def_td:"Def. TD"};
async function showCareer(pid){
  try{const d=await api("/api/player_career?id="+pid);
    $("#modalBox").innerHTML=`<div class="row jsb"><h2 class="m0">${esc(d.name)} ${d.hall_of_fame?`<span class="chip good">Hall of Fame${d.hall_of_fame_year?" "+d.hall_of_fame_year:""}</span>`:""}</h2><button class="btn" onclick="closeModal()">Close</button></div>
      <p class="muted">${esc(d.position)} · ${d.seasons} season(s) · career record ${d.score}${d.retired?" · retired":""}</p>
      ${honorTags(d)}
      ${d.years.length?"":`<p class="muted">No statistics in the league's books.</p>`}<div class="ox"${d.years.length?"":" hidden"}><table class="scores"><tr><th>Year</th><th>Team</th>${d.columns.map(c=>`<th>${esc(COUNT_LABELS[c]||c)}</th>`).join("")}</tr>
      ${d.years.map(y=>`<tr><td>${y.year}</td><td>${esc(y.team)}</td>${d.columns.map(c=>`<td class="num">${y[c]}</td>`).join("")}</tr>`).join("")}
      <tr class="fw7"><td colspan="2">Career</td>${d.columns.map(c=>`<td class="num">${d.totals[c]}</td>`).join("")}</tr></table></div>
      ${careerCurves(d.curves)}`;
    $("#modal").style.display="flex"}catch(e){toast(e.message,true)}
}
/* courbes saison par saison : statistique principale du poste et note de performance, contre la moyenne des titulaires du poste */
function lineChart(pts,key,peerKey,label){
  if(pts.length<2)return "";
  const W=420,H=150,P=28,vals=pts.flatMap(p=>[p[key],peerKey?p[peerKey]:null]).filter(v=>v!=null);
  const lo=Math.min(0,...vals),hi=Math.max(1,...vals),X=i=>P+i*(W-2*P)/(pts.length-1),Y=v=>H-P+( -(v-lo)/(hi-lo||1))*(H-2*P);
  const path=k=>pts.map((p,i)=>p[k]==null?"":`${i&&pts[i-1][k]!=null?"L":"M"}${X(i).toFixed(1)},${Y(p[k]).toFixed(1)}`).join("");
  return `<div><b style="font-size:13px">${esc(label)}</b><svg viewBox="0 0 ${W} ${H}" style="width:100%;max-width:${W}px;display:block">
    <line x1="${P}" y1="${H-P}" x2="${W-P}" y2="${H-P}" stroke="#3a4a5a"/>
    ${peerKey?`<path d="${path(peerKey)}" fill="none" stroke="#9fb3c8" stroke-dasharray="4 3" stroke-width="1.5"/>`:""}
    <path d="${path(key)}" fill="none" stroke="#60a5fa" stroke-width="2.5"/>
    ${pts.map((p,i)=>`<circle cx="${X(i)}" cy="${Y(p[key])}" r="3.5" fill="#60a5fa"><title>${p.year}: ${p[key]}</title></circle>
      <text x="${X(i)}" y="${H-8}" font-size="10" fill="#9fb3c8" text-anchor="middle">${p.year}</text>`).join("")}
    <text x="${P}" y="12" font-size="10" fill="#9fb3c8">${hi}</text></svg></div>`;
}
function careerCurves(c){
  if(!c||c.points.length<2)return "";
  const L=k=>COUNT_LABELS[k]||k;
  return `<h3 class="sech">Season by season <span class="muted fs12 fw4">(dots: average of starters at position)</span></h3>
    <div class="grid2">${lineChart(c.points,c.main,"peer_"+c.main,L(c.main))}${lineChart(c.points,c.second,null,L(c.second))}${lineChart(c.points,"perf","peer_perf","Performance grade (50 = expected)")}</div>`;
}
async function loadRecords(){
  const el=$("#recs");if(!el)return;
  try{const r=await api("/api/records");
    const recs=Object.entries(r.records).map(([k,l])=>`<tr><td>${esc(k)}</td><td>${l.map(x=>`<a class="pl" onclick="showPlayer('${x.player_id}')">${esc(x.name)}</a> ${x.value} <span class="muted">(${esc(x.team)} ${x.year})</span>`).join(" · ")}</td></tr>`).join("");
    const H=r.hall_of_fame, pos=Object.entries(H.by_position||{}).map(([k,v])=>`${posTag(k)} ${v}`).join(" · ");
    const classes=(H.classes||[]).map(c=>`<h3 style="margin:10px 0 4px">Class of ${c.year}</h3><table class="scores">${c.members.map(x=>`<tr><td><a class="pl" onclick="showCareer('${x.player_id}')">${esc(x.name)}</a> ${x.first_ballot?`<span class="chip good" title="Elected on the first ballot">1st ballot</span>`:""}</td><td>${posTag(x.position)}</td><td class="muted">${esc(x.summary||"")}</td><td class="num" title="Hall of Fame score">${Math.round(x.score)}</td></tr>`).join("")}</table>`).join("");
    const cands=(H.candidates||[]).map(x=>`<tr><td><a class="pl" onclick="showCareer('${x.player_id}')">${esc(x.name)}</a></td><td>${posTag(x.position)}</td><td class="muted">${esc(x.summary||"")}</td><td class="num ${x.eligible?"good":"muted"}" title="Elected if the score reaches ${H.threshold}">${Math.round(x.score)}</td><td class="num muted">${x.ballots?x.ballots+" ballot(s)":"new"}</td></tr>`).join("");
    el.innerHTML=`<div class="card"><h2>League records (${r.years[0]}–${r.years[r.years.length-1]})</h2><table class="scores">${recs}</table>
      <div id="allpro"></div>
      <h2 style="margin-top:12px">Hall of Fame <span class="muted fs12 fw4">${H.total} member(s) ${pos?"· "+pos:""}</span></h2>
      ${classes||`<p class="muted">No members yet: players become eligible 5 seasons after their last game and are voted in each year (score ${H.threshold}+ : All-Pro seasons, awards, rings, career length and production for their position).</p>`}
      ${cands?`<h3 style="margin:12px 0 4px">On the ballot</h3><table class="scores">${cands}</table>`:""}</div>`;loadAllPro();}catch(e){}
}
async function loadAllPro(year){
  const el=$("#allpro");if(!el)return;
  try{const d=await api("/api/all_pro"+(year?"?year="+year:""));
    if(!d.years.length){el.innerHTML="";return}
    const block=(rows)=>rows.map(g=>`<tr><td>${posTag(g.position)}</td><td>${g.players.map(p=>`<a class="pl" onclick="showCareer('${p.player_id}')">${esc(p.name)}</a> <span class="muted">(${esc(p.team)})</span>`).join(" · ")}</td></tr>`).join("");
    const who=(g,c)=>g.players.filter(p=>p.conference===c).map(p=>`<a class="pl" onclick="showCareer('${p.player_id}')">${esc(p.name)}</a> <span class="muted">(${esc(p.team)})</span>`).join(" · ");
    const bowl=(rows)=>`<tr><th></th><th>AFC</th><th>NFC</th></tr>`+rows.map(g=>`<tr><td>${posTag(g.position)}</td><td>${who(g,"AFC")}</td><td>${who(g,"NFC")}</td></tr>`).join("");
    let pb=null;try{pb=((await api("/api/pro_bowl")).history||[]).find(r=>r.year===d.year)}catch(e){}
    const sbs=d.super_bowls||[];
    el.innerHTML=`${sbs.length?`<h2 style="margin-top:12px">Super Bowls</h2><table class="scores"><tr><th>Year</th><th>Champion</th><th>Runner-up</th><th>Super Bowl MVP</th></tr>${sbs.map(g=>`<tr><td>${g.year}</td><td><b>${esc(g.champion)}</b></td><td class="muted">${esc(g.runner_up)}</td><td>${g.mvp?`<a class="pl" onclick="showCareer('${g.mvp.player_id}')">${esc(g.mvp.name)}</a> ${posTag(g.mvp.position)}`:""}</td></tr>`).join("")}</table>`:""}<h2 style="margin-top:12px">All-Pro &amp; Pro Bowl <select onchange="loadAllPro(this.value)">${d.years.slice().reverse().map(y=>`<option value="${y}" ${y===d.year?"selected":""}>${y}</option>`).join("")}</select></h2>
      <h3 style="margin:8px 0 4px">First-team All-Pro</h3><table class="scores infotab">${block(d.all_pro)}</table>
      <h3 style="margin:8px 0 4px">Pro Bowl <span class="muted fs12 fw4">(per conference, by what they did on the field this season: 3 QB, 4 WR, 8 OL, 6 DL...)</span></h3>${pb?`<p>${proBowlLine(pb)}</p>`:""}<table class="scores infotab">${bowl(d.pro_bowl)}</table>`}catch(e){}
}
/* ---------- Pro Bowl : la semaine libre avant le Super Bowl ---------- */
function proBowlLine(r){const sc=Object.entries(r.score).sort((a,b)=>b[1]-a[1]),m=r.mvp;return `<b>${sc[0][0]} ${sc[0][1]} - ${sc[1][1]} ${sc[1][0]}</b>${r.coached?` <span class="chip good">You coached the ${esc(r.side)}</span>`:""}${m?`<br>Player of the game: <a class="pl" onclick="showCareer('${m.player_id}')">${esc(m.name)}</a> <span class="muted">(${esc(m.position)}, ${esc(m.team)}) ${esc(m.line)}</span>`:""}`}
async function proBowlCard(s){
  if(!s.regular_done)return "";
  const d=await api("/api/pro_bowl");
  if(d.result)return `<div class="card"><h2>⭐ Pro Bowl</h2><p>${proBowlLine(d.result)}</p></div>`;
  if(!d.open)return "";
  const pl=r=>`<a class="pl" onclick="showCareer('${r.player_id}')">${esc(r.name)}</a> <span class="muted">(${esc(r.team)}${r.alternate?", alternate":""})</span>`,hc=c=>`${c} <span class="muted fw4">${esc(d.staff[c].coach||"")} (${esc(d.staff[c].team)})</span>`;
  const mine=d.mine.length?`<p>Your Pro Bowlers: ${d.mine.map(r=>`<a class="pl" onclick="showCareer('${r.player_id}')">${esc(r.name)}</a> ${posTag(r.position)}${r.why?` <span class="warn fs12">${esc(r.why)}</span>`:""}`).join(" · ")}</p>`:`<p class="muted">None of your players was selected this year.</p>`;
  return `<div class="card"><h2>⭐ Pro Bowl: AFC vs NFC</h2>
    <p>${d.busy?"Your team plays the Super Bowl: another staff coaches your conference.":d.can_coach?`Your staff has been chosen to coach the <b>${esc(d.side)}</b>. If you have a play calling sheet, it comes with you.`:d.can_watch?`Your coach leads the <b>${esc(d.side)}</b>.`:"The staffs play it before the Super Bowl."} <span class="muted">An exhibition: no injuries, no fatigue, no season statistics.</span></p>
    ${mine}
    <p class="row">${d.can_coach?`<button class="btn primary" onclick="startLive(false,'pro_bowl')">▶ Coach the ${esc(d.side)}</button>`:d.can_watch?`<button class="btn primary" onclick="startLive(false,'pro_bowl')">👁 Watch the game</button>`:""}<button class="btn" onclick="simProBowl()">⏩ Simulate</button></p>
    <details><summary>Rosters</summary><table class="scores infotab"><tr><th></th><th>${hc("AFC")}</th><th>${hc("NFC")}</th></tr>${d.positions.map(g=>`<tr><td>${posTag(g.position)}</td><td>${g.AFC.map(pl).join(" · ")}</td><td>${g.NFC.map(pl).join(" · ")}</td></tr>`).join("")}</table>
    ${d.absent.length?`<p class="muted fs12">Selected but not playing: ${d.absent.map(r=>`${esc(r.name)} (${esc(r.team)}, ${esc(r.why)})`).join(" · ")}</p>`:""}</details></div>`}
async function simProBowl(){try{await api("/api/pro_bowl_sim",{});vSeason()}catch(e){toast(e.message,true)}}
function noticeCard(s){
  const n=(s.notices||[]).slice(-4).reverse(); if(!n.length)return "";
  return `<div class="card"><h2>Your team news</h2>${n.map(x=>`<p class="warn">${x.week?`Week ${x.week}`:"Preseason"}: ${esc(x.text)}</p>`).join("")}</div>`;
}
function scenarioCard(s){
  const c=s.scenario; if(!c)return "";
  const st=c.done==="won"?`<b class="good">Goal achieved!</b>`:c.done==="lost"?`<b class="bad">Missed Goal.</b>`:`<span class="muted">${c.seasons_left} season(s) remaining · titles ${c.titles} · Playoffs ${c.playoffs}</span>`;
  return `<div class="card"><h2>Scenario: ${esc(c.label)}</h2><p>${esc(c.detail)}</p><p>${st}</p>${c.event?`<p class="bad">${esc(c.event)}</p>`:""}</div>`;
}
/* ce que veut le propriétaire en plus des victoires (Game/owner.py) */
const whimLine=w=>w?`<div class="whim"><p class="my4"><b>${esc(w.owner)}</b> <span class="muted">${esc(w.name)}</span></p><p class="my4">“${esc(w.said)}”</p><p class="my4 muted">${esc(w.goal)}${w.rank?`: you rank <b>${w.rank}</b> of ${w.of}. <span class="${w.tone}">${esc(w.mood)}</span>`:"."} Worth up to ${w.max} confidence points either way at the end of the season.</p></div>`:"";
function ownerCard(s){
  const o=s.owner; if(!o)return "";
  const h=o.history||[],end=h[h.length-1],last=end&&end.wins!=null?end:null;             // l'historique contient aussi les renvois et les signatures ({year, team, event})
  const past=o.summary.seasons||h.length?`<p class="muted">Career: ${o.summary.seasons} season(s) · ${o.summary.titles} title(s) · ${o.summary.wins}-${o.summary.losses}${o.summary.best?` · best season: ${o.summary.best.wins} wins (${o.summary.best.year}, ${esc(o.summary.best.team)}, ${esc(o.summary.best.stage)})`:""}</p>
      <table class="scores">${h.slice().reverse().map(x=>x.wins==null?`<tr><td>${x.year}</td><td>${esc(x.team||"")}</td><td colspan="4" class="muted">${esc(x.event||"")}</td></tr>`:`<tr><td>${x.year}</td><td>${esc(x.team)}</td><td class="num">${x.wins}-${x.losses}</td><td class="muted">goal ${num(x.expected,1)}</td><td>${esc(x.stage)}</td><td class="muted">${x.patience_before}→${x.patience}</td></tr>`).join("")}</table>`:"";
  if(S.overview.unemployed)return past?`<div class="card"><h2>Your career</h2>${past}</div>`:"";                 // sans poste : le propriétaire de l'ancien club ne vous juge plus
  return `<div class="card" style="border-color:${o.fired?"var(--bad)":"var(--line)"}"><h2>Owner</h2>
    ${last?`<p>Objective: <b>${num(last.expected,1)} wins</b> · result: <b>${last.wins}-${last.losses}</b> · ${esc(last.stage)}</p>`:""}
    ${o.objective?`<p class="muted">What your owner judges (mode ${esc(MODE_LABEL[o.mode]||o.mode)}): ${esc(o.objective)}</p>`:""}
    ${last&&last.detail?`<p class="muted">Last season: wins ${last.detail.wins>=0?"+":""}${last.detail.wins} · benefit ${last.detail.finance>=0?"+":""}${last.detail.finance} · popularity ${last.detail.popularity>=0?"+":""}${last.detail.popularity}${last.detail.roster?` · weak roster, not your fault +${last.detail.roster}`:""}${last.detail.goals?` · his goals ${last.detail.goals>0?"+":""}${last.detail.goals}`:""}${last.detail.whim?` · his obsession ${last.detail.whim>0?"+":""}${last.detail.whim}`:""}${last.detail.rivals?` · games against a rival ${last.detail.rivals>0?"+":""}${last.detail.rivals}`:""}${last.detail.scenario?` · scenario ${last.detail.scenario>0?"+":""}${last.detail.scenario}`:""} confidence points</p>`:""}
    ${whimLine(o.whim)}
    <div class="row"><span>Owner confidence: ${lv(o.patience)} — ${esc(o.verdict)}</span></div>
    ${o.finance&&o.finance.profit!=null?`<p class="muted">Popularity: ${lv(o.finance.popularity)} · Season: Revenue ${money(o.finance.revenue)} · expenses ${money(o.finance.expenses)} · <span class="${o.finance.profit>=0?"good":"bad"}">profit ${money(o.finance.profit)}</span> (the owner also judges benefit and popularity; staff budget follows revenue)</p>`:""}
    <div class="capbar" style="margin:6px 0 10px"><i style="width:${Math.round((lvI(o.patience)+1)/7*100)}%;background:${o.patience<35?"var(--bad)":o.patience<50?"var(--warn)":"var(--good)"}"></i></div>
    ${o.fired?(o.mode==="career"?`<p class="bad"><b>You have been fired.</b> Teams are offering you a position:</p><div class="row">${o.job_offers.map(t=>`<button class="btn primary" onclick="newJob('${t}')">Join the ${esc(t)}</button>`).join("")}</div>`:`<p class="bad"><b>You have been fired.</b> See your job offers below (you can also take none).</p>`):""}
    ${past}</div>`;
}
async function newJob(team){if(!await uiConfirm(`Join the ${team}?`))return;try{await api("/api/new_job",{team});cache={};await refresh()}catch(e){toast(e.message,true)}}
function awardsCard(s){
  if(!s.awards||!Object.keys(s.awards).length)return "";
  return `<div class="card"><h2>Season trophies</h2><table class="scores">${Object.entries(s.awards).filter(([k,v])=>v).map(([title,p])=>`<tr><td><b>${esc(({"Best offensive player":"Offensive Player of the Year","Best defensive player":"Defensive Player of the Year"})[title]||title)}</b></td><td>${p.player_id?`<a class="pl" onclick="showPlayer('${p.player_id}')">${esc(p.name)}</a>`:esc(p.name)} ${posTag(p.position)}</td><td class="muted">${esc(p.team)}</td></tr>`).join("")}</table></div>`;
}
function seasonCommon(s,me){
  const divs={};s.standings.forEach(r=>(divs[r.Division]??=[]).push(r));
  return `<div class="card"><h2>Standings</h2><div class="grid2">${Object.keys(divs).sort().map(d=>`<table class="scores"><tr><th colspan="3">${esc(d)}</th></tr>${divs[d].map(r=>`<tr ${r.Team===me?'style="font-weight:700"':""}><td>${esc(r.Team)}</td><td class="num">${r.Wins}-${r.Losses}${r.Ties?"-"+r.Ties:""}</td></tr>`).join("")}</table>`).join("")}</div></div>`;
}
const slotChip=x=>x&&x.prime?`<span class="chip prime" title="${esc(x.label)}">${esc({kickoff:"KICKOFF",thanksgiving:"THANKSGIVING",tnf:"TNF",sat:"SAT",snf:"SNF",mnf:"MNF"}[x.slot]||"")}</span>`:"";
/* les affiches de prime time de la semaine à venir (Game/prime_time.py) */
const primeCard=(s,me)=>(s.showcase||[]).length?`<div class="card"><h2>In prime time this week</h2><div class="slate">${s.showcase.map(g=>`<div class="${[g.home,g.away].includes(me)?"me":""}"><span class="chip prime">${esc(g.label)}</span><b>${esc(g.away)} at ${esc(g.home)}</b><span class="muted fs12">${esc(g.day)} ${esc(g.date)}, ${esc(g.time)}${g.flexed===1?" · moved here from Sunday afternoon":""}</span></div>`).join("")}</div></div>`:"";
const gameRow=(g,me)=>`<tr><td>W${g.Week}</td><td>${g.Home===me?"vs "+esc(g.Away):"@ "+esc(g.Home)} ${slotChip(g.slot)}</td><td class="muted fs12">${g.slot?`${esc(g.slot.day)} ${esc(g.slot.date)}${g.result?"":", "+esc(g.slot.time)}`:""}</td><td class="num">${g.result?(g.Home===me?g.Home_Score+"–"+g.Away_Score:g.Away_Score+"–"+g.Home_Score):""}</td><td><b class="${g.result==="W"?"good":g.result==="L"?"bad":"muted"}">${g.result||"Upcoming"}</b></td><td>${g.result&&g.GameId!=null?`<button class="btn" onclick="showBoxScore('${g.GameId}')">Box</button>`:""}</td></tr>`;
/* semaines de saison régulière sans match de l'équipe : ligne « Bye » à sa place */
function withByes(games){
  const reg=games.filter(g=>Number.isFinite(+g.Week)), weeks=reg.map(g=>+g.Week);
  if(!weeks.length)return games;
  const max=Math.max(...weeks), out=[];
  for(let w=1;w<=max;w++){const g=reg.filter(x=>+x.Week===w);if(g.length)out.push(...g);else out.push({bye:true,Week:w})}
  return out.concat(games.filter(g=>!Number.isFinite(+g.Week)));
}
async function engineCard(){
  const m=await api("/api/match_engine"), e=m.engine, le=m.live_engine||"2d";
  return `<div class="card"><div class="row"><b>Game engine</b>
    <button class="btn ${e==="old"?"primary":""}" onclick="setEngine('old')">Old</button>
    <button class="btn ${e==="new"?"primary":""}" onclick="setEngine('new')">New (playbook, coverages, tags, QB reads)</button>
    <span class="muted">The new engine powers the detailed scouting report. Applies to the next games.</span></div>
    <div class="row" style="margin-top:6px"><b>Live game</b>
    <button class="btn ${le==="2d"?"primary":""}" onclick="setLiveEngine('2d')">2D Engine (each play replayed on the field)</button>
    <button class="btn ${le==="abstract"?"primary":""}" onclick="setLiveEngine('abstract')">Text only</button>
    <span class="muted">League simulation remains on the fast engine.</span></div>
    <div class="row" style="margin-top:6px"><b>Memories</b>
    <button class="btn ${m.memories?"primary":""}" aria-pressed="${m.memories}" onclick="setMemories(true)">On</button>
    <button class="btn ${m.memories?"":"primary"}" aria-pressed="${!m.memories}" onclick="setMemories(false)">Off</button>
    <span class="muted">The league remembers its rare moments: playoff thrillers, blockbuster trades, draft steals. They show on the player page and during 3D games.</span></div>
    <div class="row" style="margin-top:6px"><b>Reputations</b>
    <button class="btn ${m.personas?"primary":""}" aria-pressed="${m.personas}" onclick="setPersonas(true)">On</button>
    <button class="btn ${m.personas?"":"primary"}" aria-pressed="${!m.personas}" onclick="setPersonas(false)">Off</button>
    <span class="muted">Players earn tags and nicknames from what they do. Troubled players can turn the page, or fall back.</span></div>
    <div class="row" style="margin-top:6px"><b>Player traits</b>
    <button class="btn ${m.player_traits?"primary":""}" aria-pressed="${m.player_traits}" onclick="setTraits(true)">On</button>
    <button class="btn ${m.player_traits?"":"primary"}" aria-pressed="${!m.player_traits}" onclick="setTraits(false)">Off</button>
    <span class="muted">Some players have a way of their own: gunslingers, taunters, cold-weather men. Each trait has a price.</span></div>
    <div class="row" style="margin-top:6px"><b>Special skills</b>
    <button class="btn ${m.special_skills?"primary":""}" aria-pressed="${m.special_skills}" onclick="setSkills(true)">On</button>
    <button class="btn ${m.special_skills?"":"primary"}" aria-pressed="${!m.special_skills}" onclick="setSkills(false)">Off</button>
    <span class="muted">Head coaches and GMs have a few gifts: talk to a troubled player, lift a locker room, charm a free agent. Yours are on the Staff page.</span></div>
    <div class="row" style="margin-top:6px"><b>Prime time</b>
    <button class="btn ${m.prime_time?"primary":""}" aria-pressed="${m.prime_time}" onclick="setPrime(true)">On</button>
    <button class="btn ${m.prime_time?"":"primary"}" aria-pressed="${!m.prime_time}" onclick="setPrime(false)">Off</button>
    <span class="muted">Big games move to Thursday, Sunday and Monday night, and some weeks are shorter. Applies to the next season.</span></div>
    ${[["pressroom","Press room","The same four journalists follow you for your whole career. They remember your promises, and sometimes they wait for you after a game."],["rituals","Team rituals","Rookie day, the captains\' vote, and a last walk for a veteran."],["record_watch","Record watch","Players who get close to a record or a milestone, during the season and during 3D games."],["weekly_report","The Weekly Report","June Calloway sums up the week around the league, every Tuesday. You can skip it."],["season_goals","Owner\'s goals","Three goals a season, based on the strength of your roster. They move his confidence and earn you progress points."],["bidding_calls","Bidding wars","In free agency, agents call you back before the week ends: raise your offer or let the player go."],["owner_whim","The owner\'s obsession","Stars, young players, savings or a show: he wants more than wins."]].map(([k,n,t])=>`<div class="row" style="margin-top:6px"><b>${n}</b>
    <button class="btn ${m[k]?"primary":""}" aria-pressed="${m[k]}" onclick="setLife('${k}',true)">On</button>
    <button class="btn ${m[k]?"":"primary"}" aria-pressed="${!m[k]}" onclick="setLife('${k}',false)">Off</button>
    <span class="muted">${t}</span></div>`).join("")}
    <div class="row" style="margin-top:6px"><b>Coach rivalries</b>
    <button class="btn ${m.rivalries?"primary":""}" aria-pressed="${m.rivalries}" onclick="setRivals(true)">On</button>
    <button class="btn ${m.rivalries?"":"primary"}" aria-pressed="${!m.rivalries}" onclick="setRivals(false)">Off</button>
    <span class="muted">Head coaches remember who knocked them out, who took their job and who talked too much.</span></div>
    <div class="row" style="margin-top:6px"><b>Farewells and honors</b>
    <button class="btn ${m.ceremonies?"primary":""}" aria-pressed="${m.ceremonies}" onclick="setCeremonies(true)">On</button>
    <button class="btn ${m.ceremonies?"":"primary"}" aria-pressed="${!m.ceremonies}" onclick="setCeremonies(false)">Off</button>
    <span class="muted">Full screens when a star retires or enters the Hall of Fame, and a Hall of Fame for your franchise that you vote for.</span></div>
    <div class="row" style="margin-top:6px"><b>Star prospects</b>
    <button class="btn ${m.legends?"primary":""}" aria-pressed="${m.legends}" onclick="setLegends(true)">On</button>
    <button class="btn ${m.legends?"":"primary"}" aria-pressed="${!m.legends}" onclick="setLegends(false)">Off</button>
    <span class="muted">Two to five young men with a story join each draft class, and now and then a coach with a story joins the market. Big promise, no guarantee. Applies to the next class.</span></div></div>`;
}
async function setPersonas(on){try{await api("/api/personas",{on});toast(on?"Reputations are back":"Reputations are off");vSeason()}catch(err){toast(err.message,true)}}
async function setTraits(on){try{await api("/api/player_traits",{on});toast(on?"Player traits are back":"Player traits are off");vSeason()}catch(err){toast(err.message,true)}}
async function setSkills(on){try{await api("/api/special_skills",{on});toast(on?"Special skills are back":"Special skills are off");vSeason()}catch(err){toast(err.message,true)}}
async function setLife(k,on){try{await api(`/api/${k}_set`,{on});toast(on?"On":"Off");vSeason()}catch(err){toast(err.message,true)}}
async function setRivals(on){try{await api("/api/rivalries_set",{on});toast(on?"Rivalries are back":"Rivalries are off");vSeason()}catch(err){toast(err.message,true)}}
async function setPrime(on){try{await api("/api/prime_time",{on});toast(on?"Next season will have its prime-time games":"Next season will be scheduled at random");vSeason()}catch(err){toast(err.message,true)}}
async function setCeremonies(on){try{await api("/api/ceremonies",{on});toast(on?"Farewells and honors are back":"Farewells and honors are off");vSeason()}catch(err){toast(err.message,true)}}
async function setLegends(on){try{await api("/api/legends",{on});toast(on?"The next class will have its characters":"The next class will be ordinary");vSeason()}catch(err){toast(err.message,true)}}
async function setMemories(on){try{await api("/api/memories",{on});toast(on?"The league will remember":"Nothing new will be remembered");vSeason()}catch(err){toast(err.message,true)}}
async function setLiveEngine(e){try{await api("/api/live_engine",{engine:e});toast("Live game: "+(e==="2d"?"2D engine":"texte"));vSeason()}catch(err){toast(err.message,true)}}
async function setEngine(e){try{await api("/api/match_engine",{engine:e});toast("Engine: "+(e==="new"?"nouveau":"ancien"));vSeason()}catch(err){toast(err.message,true)}}
async function vSeason(){
  await vSeasonBody();
  if(["preseason","season"].includes(S.phase)&&!LIVE){const slot=document.getElementById("engSlot"),h=await engineCard();
    if(slot)slot.innerHTML=h;else if(!tab||tab==="season")$("#main").insertAdjacentHTML("beforeend",h)}
}
async function vSeasonBody(){
  if(S.phase==="preseason"){
    const c=await api("/api/roster_check");
    $("#main").innerHTML=momentsCard()+`<div class="card"><h2>Preseason ${S.year}</h2>
      ${c.issues.length?`<p class="bad">${c.issues.map(esc).join("<br>")}</p><button class="btn" onclick="autoFix().then(vSeason)">Auto-correct</button> <button class="btn" onclick="go('roster')">Manage Roster</button>`:`<p class="good">Your roster is valid (${c.size} players).</p>`}
      <p class="row"><button class="btn primary" ${c.issues.length?"disabled":""} onclick="startSeason()">Start the season (week by week)</button>
      <button class="btn" ${c.issues.length?"disabled":""} onclick="simSeason()">Simulate all (season + playoffs)</button></p>
      <p class="muted">The start of the season prepares the rosters of other teams and the schedule. One week = 16 games; the full season takes about 2 minutes.</p></div>`
      +await campCard();
    return;
  }
  if(S.phase==="season"){
    const live=await api("/api/live");
    if(live.active){LIVE=live;renderLive();return}
    const s=await api("/api/season"), me=S.team;
    const meet=await api("/api/meeting"), wd=await api("/api/week_days");
    window._sat=(wd&&wd.day==="sat"&&!wd.bye)?await api("/api/saturday"):null;
    const left=s.weeks-s.week, goals=await goalsCard();
    const win=S.overview.trade_window;
    const page=`<div class="card"><div class="row"><h2 class="m0">Season ${S.year} — ${s.week<s.weeks?`week ${s.week+1} of ${s.weeks}`:`regular season over (${s.weeks} weeks)`}</h2>
      <span class="chip ${win.open?"good":"muted"}">${esc(win.label)}</span>${win.open?`<button class="btn" onclick="go('trade')">Open Trades</button>`:""}
      ${s.owner_expected&&!goals?`<span class="muted ml-auto">Owner's goal: ${num(s.owner_expected,1)} wins</span>`:""}</div>
      <p class="muted">${esc(win.detail)}. Multi-week simulations stop before the final trade week.</p>
      <p class="row">${s.regular_done?`<button class="btn primary" onclick="simPlayoffs()">Simulate playoffs</button>`:
        `<button class="btn primary" onclick="simWeeks(1)">+1 week</button>${left>=4?`<button class="btn" onclick="simWeeks(4)">+4 weeks</button>`:""}
         <button class="btn" onclick="simWeeks('regular')">End of regular season</button>`}
        <button class="btn" onclick="simSeason()">Simulate all</button></p>
      ${(s.until||[]).length?`<p class="row g8"><b>Simulate until…</b><select id="simUntil">${s.until.map(o=>`<option value="${esc(o.id)}">${esc(o.label)}</option>`).join("")}</select><button class="btn primary" onclick="simUntil()">Simulate ▶</button><span class="muted fs12">Stops before the last trade window if the target is beyond it.</span></p>`:""}</div>
      ${subNav("season",[["week","📅 Week"],["league","📊 Games & League"],["settings","⚙️ Settings"]])}
      <div class="sub" data-sub="week">${goals}<div id="momentsSlot">${momentsCard()}</div><div id="reportSlot">${await reportCard()}</div>${await recordCard()}${await proBowlCard(s)}${await rankingsCard()}${meet?weekCard(meet,wd):""}${scenarioCard(s)}${noticeCard(s)}</div>
      <div class="sub" data-sub="league">${primeCard(s,me)}<div class="grid2"><div class="card"><h2>Your Games</h2><table class="scores">${withByes(s.my_games).map(g=>g.bye?`<tr class="muted"><td>W${g.Week}</td><td colspan="5">Bye week</td></tr>`:gameRow(g,me)).join("")}</table></div>${seasonCommon(s,me)}</div>
      ${await scoreboardCard()}${leadersCard(s)}</div>
      <div class="sub" data-sub="settings">${planCard(s)}<div id="engSlot"></div></div>`;
    if(tab&&tab!=="season")return;                                    // on a changé d'écran pendant le chargement
    $("#main").innerHTML=page;setSub("season",SUBS.season||"week");
    if(document.getElementById("sheetCard"))loadSheet();
    if(document.getElementById("collegeCard"))loadCollege();
    return;
  }
  if(S.phase!=="season_done"){$("#main").innerHTML=phaseWaitCard("The season",`The regular season (${S.year}) starts after the draft and the preseason. Until then, follow the current step of the offseason.`);return}
  const s=await api("/api/season");
  if(!s.played){$("#main").innerHTML=`<div class="card muted">Results unavailable.</div>`;return}
  const me=S.team, myStand=s.standings.find(r=>r.Team===me);
  const rnd=(n,l)=>l.length?`<h2>${n}</h2><table class="scores">${l.map(g=>`<tr><td>${esc(g.Away)}</td><td class="num">${g.Away_Score}</td><td>@</td><td>${esc(g.Home)}</td><td class="num">${g.Home_Score}</td></tr>`).join("")}</table>`:"";
  $("#main").innerHTML=`<div class="card"><h2>Season ${S.year} ended</h2>
    <p>Summary ${esc(me)}: <b>${myStand.Wins}-${myStand.Losses}${myStand.Ties?"-"+myStand.Ties:""}</b> · ${s.made_playoffs?"<b class='good'>playoff qualified</b>":"<span class='muted'>unqualified</span>"}</p>
    <p>Champion: <b>${esc(s.champion)}</b>${s.champion===me?" 🏆":""}</p>
    <button class="btn primary" onclick="nextYear()">Advance to offseason ${S.year+1} →</button></div><div id="reportSlot">${await reportCard()}</div>${await jobCard()}
   <div class="grid2"><div class="card"><h2>Your Games</h2><table class="scores">${withByes(s.my_games).map(g=>g.bye?`<tr class="muted"><td>W${g.Week}</td><td colspan="5">Bye week</td></tr>`:gameRow(g,me)).join("")}</table></div>
   <div class="card"><h2>Playoffs</h2>${rnd("Wild card",s.wildcard)}${rnd("Divisional",s.divisional)}${rnd("Conference Finals",s.conference)}${rnd("Super Bowl",[s.super_bowl])}</div></div>
   ${scenarioCard(s)}<div id="recs"></div>${await goalsCard()}${ownerCard(s)}${awardsCard(s)}${leadersCard(s)}${seasonCommon(s,me)}`;
  const firstCard=$("#main").firstElementChild;if(firstCard){firstCard.insertAdjacentHTML("afterend",`<div id="seasonReview"></div>`);loadSeasonReview()}      // bilan de la saison (js/reviews.js)
  loadRecords();
}
async function loadExtensions(standalone){
  const d=await api("/api/extensions"); const box=$("#ext"); if(!box)return;
  if(!d.open){box.innerHTML=standalone?`<div class="card"><h2>Extensions</h2><p class="muted">Extensions happen during the regular season, week by week. None are possible now.</p></div>`:"";return}
  const trend=r=>r.trend==null?"":(r.trend>2000?`<span class="bad" title="His price has increased by ${money(r.trend)} since last week">↑ ${money(r.trend)}</span>`:r.trend<-2000?`<span class="good" title="His price has dropped">↓ ${money(-r.trend)}</span>`:`<span class="muted">=</span>`);
  box.innerHTML=`<div class="card"><h2>Extensions</h2>
    <p class="muted">Every regular season week, you can extend a player. His price follows his <b>forme</b> (production) and his <b>Health</b> : he rises if he performs, drops if he is less good or injured. Some players in their final year <b>refuse to re-sign</b> (🚪): they can be traded, or forced with an offer at 130% of their price. The new contract replaces the old immediately.</p>
    ${table([{h:"Player",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Age",k:"age",num:1},
      {h:"Grade",k:"grade",num:1,f:r=>gr(r.grade)},
      {h:"Form",k:"production",num:1,f:r=>`<span class="${r.production>=58?"good":r.production<=42?"bad":""}">${num(r.production,0)}</span>`},
      {h:"Health",k:"injured_weeks",num:1,f:r=>r.injured_weeks>0?`<span class="bad">🩹 ${r.injured_weeks} wk</span>`:`<span class="muted">fit</span>`},
      {h:"Contract",k:"years",num:1,f:r=>`${r.years} yr${r.years>1?"s":""} · ${money(r.salary)}${r.refuses&&r.years<=1?" 🚪":""}`},
      {h:"Price",k:"ask",num:1,f:r=>`${money(r.ask)} ${trend(r)}`},
      {h:"Patience",k:"irritation",num:1,f:r=>`<span title="Negotiation patience: every refused offer irritates him, lowballs a lot; loyal players tolerate more. At 100% he stops talking until next season." class="${r.walked?"bad":r.irritation>=50?"warn":"muted"}"><span style="display:inline-block;width:54px;height:7px;background:#1f2937;border-radius:4px;vertical-align:middle"><span style="display:block;height:7px;width:${Math.round((lvI(r.irritation||0,"wear")+1)/7*100)}%;background:${r.irritation>=75?"#ef4444":r.irritation>=50?"#f59e0b":"#22c55e"};border-radius:4px"></span></span> ${r.walked?"Walked":esc(r.mood||"Patient")}</span>`},
      {h:"Offer (M$ / yr)",f:r=>`<input id="xs_${r.player_id}" type="number" step="0.1" min="1" value="${(r.ask/1e6).toFixed(2)}"> <input id="xy_${r.player_id}" class="small" type="number" min="1" max="5" value="3"> yrs ${gInput('xg_'+r.player_id,r.guarantee)} <button class="btn primary" onclick="extend('${r.player_id}')">Extend</button>`}],d.players,"ext")}</div>`;
}
async function extend(id){
  const salary=Math.round(parseFloat($("#xs_"+id).value)*1e6), years=parseInt($("#xy_"+id).value);
  try{const r=await api("/api/extend",{player_id:id,salary,years,...guarInput("xg_"+id)});
    if(r.accepted){toast("Extension signed!");cache={};await refreshOverview()}else{toast(r.reason,true);cache={};await refreshOverview()}}catch(e){toast(e.message,true)}
}
async function startSeason(){
  let c;try{c=modeOf()==="coach"?{issues:[]}:await api("/api/roster_check")}catch(e){return toast(e.message,true)}
  if(c.issues.length&&!roMessage("roster")){                                                              // effectif incomplet : on le dit et on propose de le corriger
    if(!await uiConfirm(`Your roster is not ready for the season. Let your staff fix it (free agents, then cuts)?\n\n${c.issues.join("\n\n")}`,{ok:"Fix it and start",cancel:"I will do it"}))return go("roster");
    try{await act("/api/auto_fix_roster",{})}catch(e){return}
    cache={};
  }else if(!await uiConfirm("Start season?"))return;
  startJob("/api/season_start",{})}
async function simWeeks(w){startJob("/api/season_sim",{weeks:w})}
function simUntil(){const el=document.getElementById("simUntil");if(el&&el.value)startJob("/api/season_sim_until",{until:el.value})}
async function simRound(){startJob("/api/playoff_round",{})}
/* équipe éliminée : « Next » s'arrête à la semaine du Pro Bowl, s'il y a quelque chose à y faire */
async function simToProBowl(){const s=await api("/api/season"),pb=await api("/api/pro_bowl");if(pb.on&&!pb.result&&modeOf()&&!S.overview.unemployed&&(s.until||[]).some(o=>o.id==="round:super_bowl"))return startJob("/api/season_sim_until",{until:"round:super_bowl"});return simPlayoffs()}
async function simPlayoffs(){startJob("/api/season_playoffs",{})}
async function simSeason(){if(!await uiConfirm("Simulate the rest of the season, including playoffs?"))return;startJob("/api/sim_season",{})}
async function nextYear(){
  let extra="";
  try{const j=await api("/api/job_market");if(j.offers&&j.offers.length&&!j.unemployed)extra="\n\nYou have pending job offers: moving on without accepting one leaves you without a job (the AI runs your club) until next year's offers.";}catch(e){}
  if(!await uiConfirm("Advance to the next offseason? (progression, retirements, scouting: 1 to 2 minutes)"+extra))return;startJob("/api/next_year",{})}
/* ---------- marché de l'emploi : contrat, démission, offres (durée plus courte = salaire plus élevé), période sans poste (Game/job_market.py) ---------- */
async function jobCard(){
  let j;try{j=await api("/api/job_market")}catch(e){return ""}
  if(!j.role&&!j.unemployed&&!j.offers.length)return "";
  const c=j.contract;
  const status=j.unemployed?`<p class="bad"><b>You have no job.</b> The AI runs the ${esc(j.team)}; you can simulate the season or follow the steps without taking part. New offers arrive at the end of every season.</p>`
    :c?`<p>Contract: <b>${esc(c.role)}</b> with the ${esc(c.team)} · <b>${c.years_left}</b> year(s) left · ${money(c.salary)} per year${c.years_left<=0?` <span class="warn">— expired: choose an extension or another club</span>`:""}</p>`:"";
  const rows=j.offers.map(o=>`<tr><td><b>${esc(o.label)}</b></td><td><select id="yrs_${o.id}">${o.options.map(x=>`<option value="${x.years}" ${x.years===3?"selected":""}>${x.years} yr · ${money(x.salary)}/yr</option>`).join("")}</select></td><td class="num"><button class="btn primary" onclick="jobAccept('${o.id}')">Accept</button></td></tr>`).join("");
  return `<div class="card bd-accent"><h2>💼 Your job</h2>${status}
    ${rows?`<p class="muted">A shorter contract pays more per year, a longer one is safer. You can take none.</p><table class="scores">${rows}</table>`:(j.unemployed?`<p class="muted">No offers right now.</p>`:"")}
    ${j.can_quit?`<div class="row mt8"><button class="btn danger" onclick="jobQuit()">Resign</button><span class="muted fs12">You leave your post; other clubs may contact you at the end of the season.</span></div>`:""}</div>`;
}
async function jobAccept(id){
  const years=+document.getElementById("yrs_"+id).value;
  if(!await uiConfirm(`Sign for ${years} year(s)?`))return;
  try{await api("/api/job_accept",{id,years});toast("Contract signed");cache={};await refresh()}catch(e){toast(e.message,true)}
}
async function jobQuit(){
  if(!await uiConfirm("Resign from your post? The AI takes over the club and you will have no job until you accept an offer."))return;
  try{await api("/api/job_quit",{});toast("You resigned");cache={};await refresh()}catch(e){toast(e.message,true)}
}

/* on attend que TOUS les fichiers soient lus : ceux chargés après celui-ci (calendrier, tutoriel…) manquaient parfois quand le serveur répondait vite, et le jeu ne s'ouvrait pas */
const startUi=()=>refresh().catch(function(e){window.showFatal("Could not load the game: "+(e&&e.message?e.message:e)+". The server might be down or in error: check the terminal where it's running.")});
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",startUi);else startUi();
