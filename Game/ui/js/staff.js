/* coach emblématique (Coaches/coach_legends.py) : son surnom, son histoire, son rival ou son mentor */
const legendChip=c=>c.legend&&c.legend.nickname?` <em class="nick">“${esc(c.legend.nickname)}”</em>`:"";
const legendLine=c=>c.legend?`<div class="fs12 tale">${esc(c.legend.hook)}${c.legend.link?` <span class="muted">${esc(c.legend.link.kind)}: ${esc(c.legend.link.name)}.</span>`:""}</div>`:"";
/* ---------- Staff d'entraîneurs ---------- */
const ST={role:null,q:""};
const ATTR_SHORT={team_chemistry:"CHE",play_calling:"PLC",gameplanning:"GPL",discipline:"DIS",teaching:"TEA",player_developpement:"DEV"};
const ATTR_LONG={team_chemistry:"Team chemistry (morale)",play_calling:"Play calling",gameplanning:"Gameplanning",discipline:"Discipline (penalties)",teaching:"Teaching (playbook)",player_developpement:"Player development"};
/* sans cohésion d'équipe, il reste ce que la personnalité du coach apporte à toute son équipe en match */
const attrLong=a=>a==="team_chemistry"&&modOff("team_chemistry")?"Leadership (whole team)":ATTR_LONG[a];
const PHIL_SHORT={run_pass:"Pass",aggressiveness:"Agg.",trick_plays:"Trick",blitz:"Blitz",man_zone:"Man",tempo:"Tempo",pass_depth:"Deep"};
const scoutLine=(c)=>(c.specialty?`<span class="chip good" title="Preferred position: his best position">${esc(c.specialty)}</span> `:"")+Object.entries(c.evals).map(([p,v])=>`<span ${p===c.specialty?'style="font-weight:700"':""} title="${c.ceilings?"Potential: "+c.letters.ceilings[p]:""}">${p} ${cl(v,null,c.letters.evals[p])}</span>`).join(" · ")+` · <span title="Player potential evaluation">POT ${cl(c.eval_potential,null,c.letters.eval_potential)}</span>`;
const physioLine=(c)=>`Recovery ${cl(c.physio.recovery,null,c.letters.physio.recovery)} · Prevention ${cl(c.physio.injury_prevention,null,c.letters.physio.injury_prevention)} · Stamina ${cl(c.physio.cardio,null,c.letters.physio.cardio)} · ${modOff("team_chemistry")?"Leadership":"Morale"} ${cl(c.physio.team_chemistry,null,c.letters.physio.team_chemistry)}`;
const ATTR_LEGEND=`<p class="legend">Coach attributes: <b>CHE</b> leadership and team chemistry · <b>PLC</b> play calling · <b>GPL</b> gameplanning · <b>DIS</b> discipline · <b>TEA</b> teaching · <b>DEV</b> player development. Letters rank him against the coaches who hold the same kind of job in the league (head coaches, coordinators, position coaches): B- is the middle of the league, one in five gets an A. Potential after the slash; hover for the exact numbers.</p>`;
const attrLine=(c)=>c.kind==="scout"?scoutLine(c):c.kind==="physio"?physioLine(c):Object.keys(ATTR_SHORT).map(a=>`<span title="${attrLong(a)}: ${c.attrs[a]} (potential ${c.potentials[a]})">${ATTR_SHORT[a]} ${cl(c.attrs[a],c.attrs[a]+" / pot. "+c.potentials[a],c.letters.attrs[a])}<span class="muted">/${c.letters.potentials[a]}</span></span>`).join(" · ");
const philLine=(c)=>c.kind==="scout"||c.kind==="physio"?"":Object.keys(PHIL_SHORT).map(p=>`${PHIL_SHORT[p]} ${c.philosophy[p]}`).join(" · ");
const ROLE_NAMES={SCOUT:"Scout",PHYSIO:"Physio",HC:"Head coach",OC:"Offensive coordinator",DC:"Defensive coordinator",ST:"ST Coordinator",QB:"QB Coach",RB:"RB Coach",WR:"WR Coach",TE:"TE Coach",OL:"OL Coach",DL:"DL Coach",LB:"LB Coach",DB:"DB Coach"};
async function endFiring(){try{await api("/api/coach_firing_done",{});toast("Firings complete: the coach market is open");await vStaff();updateNextSub()}catch(e){toast(e.message,true)}}
async function answerPoach(cid,keep){try{const r=await api("/api/coach_poach_answer",{coach_id:cid,keep});if(r.accepted===false)toast(r.reason,true);else{toast(keep?"Retained coach":"Coach left");cache={};vStaff()}}catch(e){toast(e.message,true)}}
function poachBlock(m){
  const rows=(m.poach||[]).map(o=>`<tr><td><b>${esc(o.name)}</b> <span class="muted">${esc(ROLE_NAMES[o.from_role]||o.from_role)} · ${cl(o.old_rating,null,o.old_letter)}</span></td>
    <td>${o.college?`<b>${esc(o.team)}</b> (university) wants to hire him as a coach`:`${esc(o.team)} offers him: <b>${esc(ROLE_NAMES[o.to_role]||o.to_role)}</b>`} <span class="muted">(${o.college?"":cl(o.rating,null,o.letter)+" at this position · "}${money(o.salary)} · ${o.years} yrs)</span>${o.why?`<br><span class="muted fs12">${esc(o.why)}</span>`:""}</td>
    <td>${o.answer==="kept"?`<span class="good">Retained</span>`:o.answer==="left"?`<span class="muted">Gone</span>`:`<button class="btn primary" title="Salary +25 % (${money(o.current_salary*1.25)}, contract of at least 2 years" onclick="answerPoach('${o.coach_id}',true)">Keep (+25 %)</button> <button class="btn" onclick="answerPoach('${o.coach_id}',false)">Let go</button>`}</td></tr>`).join("");
  return rows?`<h3>Offers received by your coaches</h3><p class="muted">Teams with an open position want to promote your coaches (position coach → coordinator, coordinator → head coach) and universities want to hire some of them (never your head coach). Keep them by increasing their salary, or let them go: their position becomes vacant.</p><table class="scores">${rows}</table>`:"";
}
function firingCard(m){
  const rows=(m.review||[]).map(r=>`<tr><td><b>${esc(r.label)}</b></td><td>${esc(r.name)}</td><td class="num">${cl(r.rating,null,r.letter)}</td><td class="num muted" title="Rank among league coaches at this position">${r.percentile}%</td>
    <td class="num">${r.contract} yr${r.contract>1?"s":""} · ${money(r.salary||0)}</td><td class="num" title="Half of the remaining contract years">${r.severance?money(r.severance):"–"}</td>
    <td style="white-space:normal;min-width:150px" class="${r.advice==="fire"?"warn":"muted"}">${r.advice==="fire"?"⚠ "+r.reasons.map(esc).join(" ; "):"keep"}</td>
    <td><button class="btn danger" onclick="fireStaff('${r.role}','${esc(r.name).replace(/'/g,"")}')">Fire</button></td></tr>`).join("");
  return `<div class="card bd-accent"><div class="row"><h2 class="m0">Firings — who leaves, who stays?</h2>
    <span class="ml-auto"><button class="btn primary" onclick="endFiring()">Finish firings → open the market</button></span></div>
    <p class="muted">Before the market, decide the fate of each member of your staff. A fired coach releases their position (indemnity: half of remaining contract years); a retained coach stays until the end of their contract. The staff council takes into account the season's record and the coach's level compared to the league.</p>
    ${poachBlock(m)}<table class="scores"><tr><th>Position</th><th>Coach</th><th>Grade</th><th>Rank</th><th>Contract</th><th>Indemnity</th><th>Advice</th><th></th></tr>${rows}</table></div>`;
}
async function marketPanel(){
  const m=await api("/api/coach_market");
  if(m.firing)return firingCard(m);
  const logs=m.log.slice(-3).reverse().map(l=>`<div style="margin-bottom:6px"><b>${l.round==="auto"?"Automatically filled positions":"Round "+l.round}</b>
    ${l.mine.map(x=>`<div class="${x.status==="Hired"?"good":"bad"}">${x.status==="Hired"?"✓":"✗"} ${esc(ROLE_NAMES[x.role]||x.role)} — ${esc(x.coach)}: ${x.status==="Hired"?(x.reason?esc(x.reason):"Hired"):esc(x.reason)}</div>`).join("")||`<div class="muted">No offers from you.</div>`}
    ${l.league.length?`<div class="muted fs12">In the league: ${l.league.map(h=>`${esc(h.team)} ${esc(h.role)} ← ${esc(h.coach)} (${money(h.salary)})`).join(" · ")}</div>`:""}</div>`).join("");
  const bids=Object.entries(m.bids).flatMap(([role,d])=>Object.entries(d).map(([cid,b])=>`<span class="chip">${esc(ROLE_NAMES[role]||role)} · ${money(b.salary)} · ${b.years} an${b.years>1?"s":""} <a onclick="cancelCoachBid('${role}','${cid}')">✕</a></span>`)).join(" ");
  return `<div class="card bd-accent"><div class="row"><h2 class="m0">Coach Market — round ${Math.min(m.round,m.rounds)}/${m.rounds}</h2>
     <span class="muted">Round Positions: ${m.round_roles.map(r=>ROLE_NAMES[r]||r).join(", ")} · staff budget ${money(m.payroll)} / ${money(m.budget)}</span>
     <span class="row ml-auto"><button class="btn primary" onclick="coachRound()">Play round →</button><button class="btn" onclick="coachFinish()">Finish (vacant positions filled automatically)</button></span></div>
     <p class="muted">Round 1: Head coaches, Round 2: Coordinators, Round 3: Position coaches, Round 4: Any open position. Make up to 3 offers per position (salary and length): each coach keeps the offer they like best based on their motivation (money, winning team, philosophy close to your head coach, contract security). Your open staff positions are: ${m.vacant.length?m.vacant.map(r=>ROLE_NAMES[r]).join(", "):"none"}.</p>
     ${bids?`<p>Your current offers: ${bids}</p>`:""}${logs}</div>`;
}
async function coachRound(){try{const r=await api("/api/coach_round",{});cache={};if(r.offseason_started)return watchJob();await refreshOverview();if(S.phase==="coach_hiring")vStaff()}catch(e){toast(e.message,true)}}
async function coachFinish(){if(!await uiConfirm("Finish the market? Remaining rounds are played and your vacant spots are filled automatically."))return;
  try{const r=await api("/api/coach_finish",{});toast(modeOf()==="coach"?"Market closed: your AI GM runs the rest of the offseason":"Market closed: moving to re-signings");cache={};if(r.offseason_started)return watchJob();await refreshOverview()}catch(e){toast(e.message,true)}}
async function cancelCoachBid(role,cid){try{await api("/api/coach_bid_cancel",{role,coach_id:cid});vStaff()}catch(e){toast(e.message,true)}}
async function placeCoachBid(cid){
  try{const r=await api("/api/coach_bid",{role:ST.role,coach_id:cid,salary:Math.round(parseFloat($("#sal_"+cid).value)*1e6),years:parseInt($("#yrs_"+cid).value)});
    if(r.accepted){toast("Offer recorded");vStaff()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function vStaff(){
  const d=await api("/api/staff");
  const mk=d.market?await marketPanel():"";
  const rows=d.roles.map(r=>{const c=r.coach;return c?
    `<tr><td><b>${esc(r.label)}</b></td><td><a>${esc(c.name)}</a>${legendChip(c)}${c.former_player?` <span class="chip" title="Former league player">ex-player</span>`:""}${c.other_roles.length?` <span class="chip warn" title="Accumulates multiple positions: penalty on the lower position">+ ${c.other_roles.join(", ")}</span>`:""}
      <div class="muted fs12">${c.age} yrs · ${esc(c.scheme)} · ${esc(c.position)}${c.secondary?" / "+esc(c.secondary):""}</div>${legendLine(c)}</td>
      <td class="num">${cl(c.rating,null,c.letters.rating)}</td><td class="fs12">${attrLine(c)}<div class="muted">${philLine(c)}</div></td><td class="num">${c.contract} yr${c.contract>1?"s":""}<div class="muted fs12">${money(c.salary)}</div></td>
      <td>${d.open?`<button class="btn danger" onclick="fireStaff('${r.role}','${esc(c.name).replace(/'/g,"")}')">Fire</button>`:""}</td></tr>`:
    `<tr><td><b>${esc(r.label)}</b></td><td colspan="4" class="warn">Open position</td><td>${d.open?`<button class="btn primary" onclick="ST.role='${r.role}';SUBS.staff='hire';vStaff()">${d.market?"Search":"Hire"}</button>`:""}</td></tr>`}).join("");
  const team=`<div class="card"><h2>Staff — ${esc(d.team)}</h2><p class="muted">Staff payroll: <b>${money(d.payroll)}</b> / budget ${money(d.budget)}</p>
    <p class="muted">${d.open?"Fire a starter to free up his spot, then hire a free agent coach. The grade takes into account the coach's preferred position and role (head coach: everything except play calling and development; coordinator: play calling and gameplanning; position coach: development and teaching). A coach on your staff can hold a second role with a penalty.":esc(d.reason)}</p>${recruitingBlock(d.recruiting)}
    <table class="scores">${rows}</table>${ATTR_LEGEND}</div>${await rivalsCard()}${await skillsCard()}${await assistantCard()}`;
  const hire=mk||(ST.role&&d.open);
  $("#main").innerHTML=hire?subNav("staff",[["team","👥 Your staff"],["hire","🔍 Hiring"]])+`<div class="sub" data-sub="team">${team}</div><div class="sub" data-sub="hire">${mk}<div id="cands"></div></div>`:team;
  if(hire)setSub("staff",SUBS.staff||(ST.role||mk?"hire":"team"));
  if(ST.role&&d.open)loadCandidates();
}
/* GM adjoint: complète votre fiche de GM (négociation, échanges) ; recruté parmi les GM libres (Game/assistant_gm.py) */
async function assistantCard(){
  let a;try{a=await api("/api/assistant_gm")}catch(e){return ""}
  if(!a.assistant&&!a.can_hire)return "";
  const eff=a.effective?`<span class="muted fs12">Your effective skills: negotiation <b>${Math.round(a.effective.negotiation)}</b> · trading <b>${Math.round(a.effective.trading)}</b></span>`:"";
  const body=a.assistant?`<p><b>${esc(a.assistant.name)}</b> <span class="muted">${a.assistant.age} yrs · negotiation ${a.assistant.negotiation} · trading ${a.assistant.trading} · ${money(a.assistant.salary)}/yr · ${a.assistant.years_left} year(s) left</span>
      ${a.can_hire?`<button class="btn danger" onclick="assistantRelease()">Release</button>`:""}</p>`
    :`<table class="scores">${a.pool.map(g=>`<tr><td><b>${esc(g.name)}</b> <span class="muted">${g.age} yrs</span></td><td class="num">neg ${g.negotiation}</td><td class="num">trade ${g.trading}</td><td class="num">${money(g.salary)}/yr</td>
      <td class="num"><select id="ag_${g.gm_id}">${[1,2,3,4].map(y=>`<option value="${y}" ${y===2?"selected":""}>${y} yr</option>`).join("")}</select> <button class="btn primary" onclick="assistantHire('${g.gm_id}')">Hire</button></td></tr>`).join("")||`<tr><td class="muted">No free GM.</td></tr>`}</table>`;
  return `<div class="card"><h2>🧑‍💼 Assistant GM</h2><p class="muted">He covers your weak spots: where he beats your sheet, your negotiation and trading move 40% of the way toward his.</p>${eff}${body}</div>`;
}
async function assistantHire(id){
  const years=+document.getElementById("ag_"+id).value;
  try{await api("/api/assistant_hire",{gm_id:id,years});toast("Assistant GM hired");cache={};vStaff()}catch(e){toast(e.message,true)}
}
async function assistantRelease(){
  if(!await uiConfirm("Release your assistant GM? (indemnity: half of the remaining contract years)"))return;
  try{await api("/api/assistant_release",{});toast("Assistant GM released");cache={};vStaff()}catch(e){toast(e.message,true)}
}
async function loadCandidates(){
  const market=S.phase==="coach_hiring";
  const d=await api(market?`/api/coach_market_candidates?role=${ST.role}&q=${encodeURIComponent(ST.q)}`:`/api/staff_candidates?role=${ST.role}&q=${encodeURIComponent(ST.q)}`);
  const rows=d.players.map(c=>{
    const action=market?`<input id="sal_${c.coach_id}" type="number" step="0.1" min="0.1" value="${((c.bid?c.bid.salary:c.ask*1.05)/1e6).toFixed(2)}" title="Annual Salary (M$)" style="width:70px"> M$ <input id="yrs_${c.coach_id}" class="small" type="number" min="1" max="5" value="${c.bid?c.bid.years:3}"> yrs
        <button class="btn ${c.bid?"":"primary"}" onclick="placeCoachBid('${c.coach_id}')">${c.bid?"Modify":"Offer"}</button>`:
      (c.willing?`<input id="yrs_${c.coach_id}" class="small" type="number" min="1" max="5" value="3"> yrs <button class="btn primary" onclick="hireStaff('${c.coach_id}')" title="Salary ${money(c.price)}">Hire (${money(c.price)})</button>`:`<span class="bad" title="${esc(c.reason)}">Refuse : ${esc(c.reason)}</span>`);
    const hint=market?`<div class="muted fs12">Demand ${money(c.ask)} · motivation <b>${esc(c.motivation)}</b> · ${c.margin>=0?`<span class="good">standard acceptable offer</span>`:`<span class="warn">standard offer insufficient</span>`}</div>`:
      `<div class="muted fs12">Demand ${money(c.ask)} · motivation <b>${esc(c.motivation||"")}</b></div>`;
    return `<tr><td><b>${esc(c.name)}</b>${legendChip(c)}${c.former_player?` <span class="chip" title="Played in pro">ex-player</span>`:""}${c.in_staff?` <span class="chip warn">in your staff</span>`:""}${c.former_staff?` <span class="chip good" title="His contract with your team just expired: offer him an extension">your former coach</span>`:""}${c.university?` <span class="chip" title="Coach at a university: you can poach him (+10 % on his asking salary)">${esc(c.university)}</span>`:""}
      <div class="muted fs12">${c.age} yrs · ${esc(c.scheme)} · ${esc(c.position)}${c.secondary?" / "+esc(c.secondary):""}</div>${legendLine(c)}${hint}</td>
      <td class="num">${cl(c.rating,null,c.letters.rating)}</td><td class="fs12">${attrLine(c)}<div class="muted">${philLine(c)}</div></td><td>${action}</td></tr>`}).join("");
  $("#cands").innerHTML=`<div class="card"><div class="row"><h2 class="m0">Candidates — ${esc(ROLE_NAMES[ST.role]||ST.role)}</h2>
    <input placeholder="Search name" value="${esc(ST.q)}" onkeydown="if(event.key==='Enter'){ST.q=this.value;loadCandidates()}">
    <span class="muted">Your team's appeal: ${Math.round(d.appeal*100)}%</span>
    <button class="btn ml-auto" onclick="ST.role=null;vStaff()">Close</button></div>
    ${ATTR_LEGEND}
    <table class="scores">${rows}</table></div>`;
}
async function fireStaff(role,name){
  if(!await uiConfirm(`Fire ${name}?`))return;
  try{await api("/api/staff_fire",{role});toast("Coach fired");cache={};ST.role=role;SUBS.staff='hire';vStaff()}catch(e){toast(e.message,true)}
}
async function hireStaff(id){
  try{const r=await api("/api/staff_hire",{role:ST.role,coach_id:id,years:parseInt($("#yrs_"+id).value)});
    if(r.accepted){toast("Coach hired");ST.role=null;vStaff()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function vTrade(){
  const win=S.overview.trade_window;
  if(!win||!win.open){$("#main").innerHTML=`<div class="card"><b>${esc(win?win.label:"Trades closed")}</b><p class="muted">${esc(win?win.detail:"")}</p></div>`;return}
  if(!TR.teamsList){const info=await api("/api/teams");TR.teamsList=info}
  if(!TR.team){TR.team=TR.teamsList.find(t=>t!==S.team)}
  TR.data=await api("/api/trade_data?team="+encodeURIComponent(TR.team));
  TR.offers=await api("/api/offers");
  TR.avail=await api("/api/league_block");
  TR.give.clear();TR.get.clear();TR.givePicks.clear();TR.getPicks.clear();TR.result=null;
  if(TR.wantPlayer){if((TR.data.theirs||[]).some(x=>x.player_id===TR.wantPlayer))TR.get.add(TR.wantPlayer);TR.wantPlayer=null}
  if(TR.wantClock){const p=(TR.data.their_picks||[]).find(x=>x.on_clock);if(p)TR.getPicks.add(p.key);TR.wantClock=false}
  drawTrade();
}
const sel=(set,id)=>set.has(id)?"checked":"";
function tradeRows(list,setName,valueLabel,valueKey,otherKey){
  const onBlock=new Set((TR.offers&&TR.offers.block_ids)||[]);
  const marketCol=false?[{h:"Market",f:r=>r.locked?"":`<button class="btn" title="Offer this player to the entire league and see offers" onclick="shopPlayer('${r.player_id}')">Shop</button> <input type="checkbox" title="Receive offers for this player" ${onBlock.has(r.player_id)?"checked":""} onchange="toggleBlock('${r.player_id}',this.checked)">`}]:[];
  return table([...marketCol,{h:"",f:r=>r.locked?`<span class="muted" title="Contract expiring: not tradeable during re-signings">🔒</span>`:`<input type="checkbox" ${sel(TR[setName],r.player_id)} onchange="toggleTrade('${setName}','${r.player_id}',this.checked)">`},
    {h:"Player",k:"name",f:r=>`<a class="pl" onclick="showPlayer('${r.player_id}')">${esc(r.name)}</a>`},{h:"Pos",k:"position",f:r=>posTag(r.position)},
    {h:"Age",k:"age",num:1},{h:"Grade",k:"grade",num:1,f:r=>grL(r,"grade")},{h:"Salary",k:"salary",num:1,f:r=>money(r.salary)},
    {h:"Yrs",k:"years",num:1,f:r=>r.years+(r.refuses?` <span title="Last year, refuses to re-sign: his team is more likely to trade him" style="cursor:help">🚪</span>`:"")},
    {h:"Status",f:r=>flagTags(r)||`<span class="muted">–</span>`},
    {h:valueLabel,k:valueKey,num:1},{h:"For them",k:otherKey,num:1}],list,"tr_"+setName);
}
function availableCard(){
  const a=TR.avail; if(!a||!a.players||!a.players.length)return "";
  const rows=a.players.slice(0,25).map(p=>`<tr><td><a class="pl" onclick="showPlayer('${p.player_id}')">${esc(p.name)}</a> ${posTag(p.position)} <span class="muted">${p.age} yrs · ${num(p.my_grade)}</span> ${flagTags(p.flags)}</td>
    <td>${esc(p.team)} <span class="muted">(${esc(p.mode)})</span></td><td>${p.reasons.map(r=>`<span class="chip">${esc(r)}</span>`).join(" ")}</td>
    <td class="num">${money(p.salary)} · ${p.years} yr${p.years>1?"s":""}</td><td class="num" title="What it would bring you">${p.my_value}</td>
    <td><button class="btn" onclick="askFor('${esc(p.team)}','${p.player_id}')">Negotiate</button></td></tr>`).join("");
  return `<div class="card"><h2>Players available in the league</h2><p class="muted">Teams are putting these players on the market (refusing to re-sign, surplus, rebuilding, cap, injury). Sorted by what they would bring you (${a.total} all).</p>
    <table class="scores">${rows}</table></div>`;
}
async function askFor(team,pid){TR.team=team;TR.wantPlayer=pid;await vTrade()}
/* offres: même ligne pour une offre spontanée ou une offre sur un joueur du trading block */
const offerRow=(x,pid,name,pos,age,mv)=>`<tr><td><a class="pl" onclick="showPlayer('${pid}')">${esc(name)}</a> ${posTag(pos)} <span class="muted">${age} yrs</span>${x.grade!=null?` ${gr(x.grade)}`:""}</td><td>${esc(x.team)} <span class="muted">(${esc(x.mode)})</span></td><td class="muted">${x.labels.map(esc).join(", ")}</td><td class="num" title="Trade value points: what the offer is worth to you vs what the player is worth to you (same scale as the trade screen)"><b>${x.value}</b> <span class="muted">pts vs ${mv}</span></td><td><button class="btn primary" onclick="acceptOffer('${x.team}','${pid}','${x.picks.join("|")}')">Accept</button></td></tr>`;
const swapRow=x=>`<tr><td>You cede <a class="pl" onclick="showPlayer('${x.give}')"><b>${esc(x.give_name)}</b></a> ${posTag(x.give_position)} <span class="muted">${x.give_age||""} yrs · ${money(x.give_salary||0)}</span> ${x.give_grade!=null?gr(x.give_grade):""}</td><td>${esc(x.team)} <span class="muted">(${esc(x.mode)})</span> gives <a class="pl" onclick="showPlayer('${x.get}')"><b>${esc(x.get_name)}</b></a> ${posTag(x.get_position)} <span class="muted">${x.get_age} yrs · ${money(x.get_salary)}</span> ${x.get_grade!=null?gr(x.get_grade):""} ${flagTags(x.get_flags)}</td><td class="num" title="What the trade brings you">+${x.my_gain}</td><td><button class="btn primary" onclick="acceptSwap('${esc(x.team)}','${x.give}','${x.get}')">Accept</button></td></tr>`;
const offersCount=o=>o?((o.unsolicited||[]).length+(o.swaps||[]).length):0;      // offres reçues (hors trading block, qui sont sollicitées)
/* section "Offers" : ce que les équipes vous proposent */
function offersPanel(){
  const o=TR.offers; if(!o)return "";
  const un=(o.unsolicited||[]).map(u=>offerRow(u,u.player_id,u.name,u.position,u.age,u.my_value)).join("");
  const sw=(o.swaps||[]).map(swapRow).join("");
  const lg=(o.league||[]).map(t=>`<tr><td class="muted">${esc(t.phase==="season"?"Wk "+t.week:t.phase)}</td><td>${esc(t.from)} → ${esc(t.to)}</td><td>${esc(t.player)} ${posTag(t.position)}</td><td class="muted">${t.picks.map(esc).join(", ")}</td></tr>`).join("");
  return `<div class="card"><h2>Pick offers for your players</h2>${un?`<p class="muted">Teams are calling you: these offers exceed the player's value for you (offer value vs your value for the player, in trade points).</p><table class="scores">${un}</table>`:`<p class="muted">No offers for now. They refresh every trade week.</p>`}</div>
    <div class="card"><h2>Player-for-player trades offered</h2>${sw?`<table class="scores">${sw}</table>`:`<p class="muted">No trades offered for now.</p>`}</div>
    ${lg?`<div class="card"><h2>In the league</h2><table class="scores">${lg}</table></div>`:""}`;
}
/* section "Trading block" : vos joueurs proposés au marché + les offres reçues sur eux */
function blockPanel(){
  const o=TR.offers||{}, d=TR.data, onBlock=new Set(o.block_ids||[]);
  const bl=(o.block||[]).map(b=>b.offers.length?b.offers.map(x=>offerRow(x,b.player_id,b.name,b.position,b.age,b.my_value)).join(""):`<tr><td>${esc(b.name)}</td><td colspan="4" class="muted">No offers yet</td></tr>`).join("");
  const mine=(d?d.mine:[]).filter(r=>!r.locked);
  const list=table([{h:"Shop",f:r=>`<button class="btn" title="Offer this player to the entire league and see offers" onclick="shopPlayer('${r.player_id}')">Shop</button>`},
    {h:"On the block",f:r=>`<input type="checkbox" title="Receive offers for this player" ${onBlock.has(r.player_id)?"checked":""} onchange="toggleBlock('${r.player_id}',this.checked)">`},
    {h:"Player",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Age",k:"age",num:1},{h:"Grade",k:"grade",num:1,f:r=>gr(r.grade)},
    {h:"Salary",k:"salary",num:1,f:r=>money(r.salary)},{h:"Yrs",k:"years",num:1,f:r=>r.years+(r.injured_weeks>0?` <span class="bad" title="Injured: ${r.injured_weeks} sem.">🩹</span>`:"")},
    {h:"Value to me",k:"my_value",num:1}],mine,"tr_block");
  return `<div class="card"><h2>Offers on your trading block</h2>${bl?`<table class="scores">${bl}</table>`:`<p class="muted">Check "On the block" next to a player to receive offers in picks, or use "Shop" to offer him to the league right away.</p>`}</div>
    <div class="card"><h2>Put a player on the market</h2>${list}</div>`;
}
async function acceptSwap(team,give,get){
  try{const r=await api("/api/swap_accept",{team,give,get});
    if(r.accepted){toast("Trade complete!");cache={};await refreshOverview();TR.data=null;vTrade()}else toast(r.reason||"Trade rejected",true)}catch(e){toast(e.message,true)}
}
async function acceptOffer(team,pid,picks){
  try{const r=await api("/api/offer_accept",{team,player_id:pid,picks:picks.split("|")});
    if(r.accepted){toast("Trade complete!");cache={};await refreshOverview();TR.data=null;vTrade()}else toast(r.reason||"Offer Declined",true)}catch(e){toast(e.message,true)}
}
async function shopPlayer(pid){
  try{
    const r=await api("/api/shop_player",{player_id:pid});
    if(r.error){toast(r.error,true);return}
    const p=r.player;
    const offers=r.offers.map(x=>`<tr><td>${esc(x.team)} <span class="muted">(${esc(x.mode)}) · margin ${money(x.cap_room)}</span></td><td class="muted">${x.labels.map(esc).join(", ")}</td><td class="num" title="Trade value points: what the offer is worth to you vs what the player is worth to you"><b>${x.value}</b> <span class="muted">pts vs ${p.my_value}</span></td>
      <td><button class="btn primary" onclick="closeModal();acceptOffer('${x.team}','${pid}','${x.picks.join("|")}')">Accept</button></td></tr>`).join("");
    const swaps=r.swaps.map(x=>`<tr><td>${esc(x.team)} <span class="muted">(${esc(x.mode)})</span> gives <b>${esc(x.get_name)}</b> ${posTag(x.get_position)} <span class="muted">${x.get_age} yrs · ${money(x.get_salary)}</span> ${flagTags(x.get_flags)}</td><td class="num">+${x.my_gain}</td>
      <td><button class="btn primary" onclick="closeModal();acceptSwap('${esc(x.team)}','${x.give}','${x.get}')">Accept</button></td></tr>`).join("");
    $("#modalBox").innerHTML=`<div class="row jsb"><h2 class="m0">Shop: ${esc(p.name)} ${posTag(p.position)}</h2><button class="btn" onclick="closeModal()">Close</button></div>
      <p class="muted">${p.age} yrs · ${money(p.salary)} · value for you ${p.my_value}. ${r.teams_without_room} team(s) on ${r.teams_checked} ruled out(s): not enough cap space for their salary.</p>
      <h3>Pick offers</h3>${offers?`<table class="scores">${offers}</table>`:`<p class="muted">No offers on picks.</p>`}
      <h3>Player-for-player trade</h3>${swaps?`<table class="scores">${swaps}</table>`:`<p class="muted">No trades proposed.</p>`}`;
    $("#modal").style.display="flex";
  }catch(e){toast(e.message,true)}
}
async function toggleBlock(pid,on){try{await api("/api/block",{player_id:pid,on});TR.offers=await api("/api/offers");drawTrade()}catch(e){toast(e.message,true)}}
function drawTrade(){
  const d=TR.data, r=TR.result;
  const picks=(list,setName)=>list.length?list.map(p=>`<label style="display:inline-block;margin:2px 10px 2px 0;${p.current?"font-weight:600":""}"><input type="checkbox" ${sel(TR[setName],p.key)} onchange="toggleTrade('${setName}','${p.key}',this.checked)"> ${p.on_clock?"⏱ ":""}${esc(p.label)}${p.on_clock?" — on the clock":""} <span class="muted">(${p.value})</span></label>`).join(""):`<span class="muted">No tradeable picks</span>`;
  const propose=`<div class="card"><div class="row"><h2 class="m0">Propose a trade</h2>
    <select onchange="TR.team=this.value;vTrade()">${TR.teamsList.filter(t=>t!==S.team).map(t=>`<option ${t===TR.team?"selected":""}>${esc(t)}</option>`).join("")}</select>
    <span class="muted">Payroll : you ${money(d.my_payroll)} · ${esc(d.team)} ${money(d.their_payroll)} / cap ${money(d.cap)}</span></div>
    <p><span class="chip ${d.their_mode.mode==="win_now"?"good":d.their_mode.mode==="rebuild"?"warn":""}">${esc(d.team)} : ${esc(d.their_mode.label)}</span> <span class="muted">${esc(d.their_mode.detail)}</span><br>
    <span class="muted">You (${esc(d.my_mode.label)}) : ${esc(d.my_mode.detail)}</span></p>
    ${d.their_gm?`<p class="muted">GM of ${esc(d.team)}: <b>${esc(d.their_gm.name)}</b> · negotiation ${d.their_gm.negotiation} · trades ${d.their_gm.trading} · Profile <span class="chip" title="Penalty it applies to problematic prospects (injuries, incidents) at the draft">${esc(STANCE_TXT[d.their_gm.character_stance]||d.their_gm.character_stance)}</span> <span title="A good GM in trades demands more value; a good negotiator signs his players below market price">(?)</span></p>`:""}
    <p class="muted">The current draft picks (with their position) and those from future years are tradable, either alone or with players. A player's value depends on the position and the backup: a starter with an excellent backup is cheap to trade, a player is almost worthless to a team that is already filled at his position. "For me" = what it costs you (your players) or what it brings you (theirs); "For them" = the inverse, according to their scouts' evaluation.</p></div>
   ${availableCard()}
   <div class="grid2"><div class="card"><h2>You cede</h2>${tradeRows(d.mine,"give","For Me","my_value","their_value")}<p>${picks(d.my_picks,"givePicks")}</p></div>
   <div class="card"><h2>You receive ${esc(d.team)}</h2>${tradeRows(d.theirs,"get","For Me","my_value","their_value")}<p>${picks(d.their_picks,"getPicks")}</p></div></div>
   <div class="card"><div class="row"><button class="btn" onclick="evalTrade()">Evaluate</button><button class="btn primary" onclick="executeTrade()">Propose Trade</button></div>
   ${r?`<p class="${r.accepted?"good":"bad"}"><b>${r.accepted?"The "+esc(d.team)+" accepteraient.":esc(r.reason)}</b></p>
     <p class="muted">For them: gain ${Math.round(r.ai.delta)} (receive ${Math.round(r.ai.received)}, concede ${Math.round(r.ai.given)}). For you: gain ${Math.round(r.me.delta)}.</p>${r.issues.map(x=>`<p class="warn">${esc(x)}</p>`).join("")}`:""}</div>`;
  const nOff=offersCount(TR.offers);
  $("#main").innerHTML=`<div class="row" style="margin-bottom:10px"><span class="chip good">${esc(d.window.label)}</span><span class="muted">${esc(d.window.detail)}</span></div>
    ${subNav("trade",[["block","🏷️ Trading block"],["offers","📩 Offers",nOff],["propose","🤝 Propose a trade"]])}
    <div class="sub" data-sub="block">${blockPanel()}</div><div class="sub" data-sub="offers">${offersPanel()}</div><div class="sub" data-sub="propose">${propose}</div>`;
  setSub("trade",SUBS.trade||(nOff?"offers":"block"));
  if(SUBS.trade==="offers")markOffersSeen();
}
function toggleTrade(set,id,on){on?TR[set].add(id):TR[set].delete(id);TR.result=null}
const tradePayload=()=>({team:TR.team,give:[...TR.give],get:[...TR.get],give_picks:[...TR.givePicks],get_picks:[...TR.getPicks]});
async function evalTrade(){try{TR.result=await api("/api/trade_eval",tradePayload());drawTrade()}catch(e){toast(e.message,true)}}
async function executeTrade(){
  try{const r=await api("/api/trade_execute",tradePayload());
    if(r.accepted){toast("Trade complete!");cache={};await refreshOverview();TR.data=null;vTrade()}else{TR.result=r;drawTrade()}}
  catch(e){toast(e.message,true)}
}

