/* ---------- Re-signatures ---------- */
async function vResign(){
  if(S.phase==="coach_hiring"){$("#main").innerHTML=`<div class="card muted">Finish the coach market first (Staff tab).</div>`;return}
  if(S.phase==="season"){$("#main").innerHTML=`<div id="ext"></div>`;await loadExtensions(true);return}      // en saison : prolongations
  if(S.phase!=="resign"){$("#main").innerHTML=`<div class="card muted">The re-signing period is over.</div>`;return}
  const rd=await api("/api/resign"), rows=rd.players;
  const pg=await api("/api/progression");
  const arrow=v=>v==null?"":(v>=1?`<span class="good">▲ ${num(v)}</span>`:v<=-1?`<span class="bad">▼ ${num(-v)}</span>`:`<span class="muted">≈</span>`);
  PROG.pg=pg;
  const progCard=pg.available?`<div id="progCard">${progHtml()}</div>`:"";
  await calLoad();
  $("#main").innerHTML=calStrip()+progCard+`<div class="card"><div class="row"><h2 class="m0">Players with expiring contracts (${rows.length})</h2>
    <button class="btn primary ml-auto" onclick="finishResign()">Finish re-signings →</button></div>
    <p class="muted">Players who are not re-signing hit the market. Propose at least their asking price. Other teams decide on their re-signings at the end of this phase.</p></div>
    <div class="card">${table([
     {h:"Player",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Age",k:"age",num:1},
     {h:"Grade",k:"grade",num:1,f:r=>grL(r,"grade")},{h:"Pot.",k:"potential",num:1,f:r=>grL(r,"potential")},
     {h:"Current salary",k:"salary",num:1,f:r=>money(r.salary)},{h:"Demand",k:"ask",num:1,f:r=>`<span title="Market price ${money(r.market)}">${money(r.ask)}</span>`},
     {h:"Loyalty",k:"loyalty",num:1,f:r=>`<span class="${r.loyalty_pct<-0.5?"good":r.loyalty_pct>0.5?"warn":"muted"}" title="A loyal player asks less of his own team to re-sign (market price ${money(r.market)})">${lvT(r.loyalty)} <small>(${r.loyalty_pct>0?"+":""}${r.loyalty_pct} %)</small></span>`},
     {h:"Patience",k:"irritation",num:1,f:r=>r.resigned?`<span class="muted">—</span>`:`<span title="Negotiation patience: every refused offer irritates him, lowballs a lot; loyal players tolerate more. At 100% he refuses to re-sign." class="${r.walked?"bad":r.irritation>=50?"warn":"muted"}"><span style="display:inline-block;width:54px;height:7px;background:#1f2937;border-radius:4px;vertical-align:middle"><span style="display:block;height:7px;width:${Math.round((lvI(r.irritation,"wear")+1)/7*100)}%;background:${r.irritation>=75?"#ef4444":r.irritation>=50?"#f59e0b":"#22c55e"};border-radius:4px"></span></span> ${r.walked?"Walked":esc(r.mood)}</span>`},
     {h:"Offer: M$/yr · years · guaranteed %",f:r=>r.resigned?`<span class="good">Re-signed ✓</span>`:`<input id="s_${r.player_id}" type="number" step="0.1" min="1" value="${(r.ask/1e6).toFixed(2)}"> <input id="y_${r.player_id}" class="small" type="number" min="1" max="5" value="3"> yrs ${gInput('g_'+r.player_id,r.guarantee)} <button class="btn primary" onclick="offerResign('${r.player_id}')">Offer</button>${r.option_price?` <button class="btn" title="Fifth-year option (Round 1): 1 year at 90% of its price" onclick="useOption('${r.player_id}',${r.option_price})">Option ${money(r.option_price)}</button>`:""}${rd.tag_used?"":` <button class="btn" title="Franchise tag: 1 year to ${money(r.tag_price)} (average of the top 5 salaries for the position, at least 120% of its price). One per offseason." onclick="tagPlayer('${r.player_id}','${esc(r.name).replace(/'/g,"")}',${r.tag_price})">Tag ${money(r.tag_price)}</button>`}`}
    ],rows,"resign")}</div>`;
}
/* évolution de l'effectif: tous les joueurs, filtrables poste par poste, avec la moyenne du poste */
const PROG={pg:null,pos:"ALL"};
const PROG_POS=["QB","RB","FB","WR","TE","OL","DL","LB","CB","S","K","P"];
function progHtml(){
  const pg=PROG.pg, all=pg.players, arrow=v=>v==null?"":(v>=1?`<span class="good">▲ ${num(v)}</span>`:v<=-1?`<span class="bad">▼ ${num(-v)}</span>`:`<span class="muted">≈</span>`);
  const rows=PROG.pos==="ALL"?all:all.filter(r=>r.position===PROG.pos);
  const avg=l=>l.length?l.reduce((a,r)=>a+(r.delta_grade||0),0)/l.length:null;
  const btns=["ALL",...PROG_POS].map(p=>{const n=p==="ALL"?all.length:all.filter(r=>r.position===p).length,a=avg(p==="ALL"?all:all.filter(r=>r.position===p));
    return n||p==="ALL"?`<button class="btn ${PROG.pos===p?"primary":""}" onclick="PROG.pos='${p}';document.getElementById('progCard').innerHTML=progHtml()" title="${n} player(s)${a!=null?" · average grade change "+(a>0?"+":"")+num(a,1):""}">${p==="ALL"?"All":p} <span class="muted">${n}</span></button>`:""}).join(" ");
  const a=avg(rows);
  return `<div class="card"><h2>Roster evolution</h2><p class="muted">Re-evaluation of your scouts after the season (this is not the real progression, which remains hidden): current grade and potential, before → after.</p>
    <div class="row" style="gap:6px;flex-wrap:wrap;margin:6px 0">${btns}</div>
    ${a!=null?`<p class="muted my4">${rows.length} player(s) · average grade change <b class="${a>=0.5?"good":a<=-0.5?"bad":""}">${a>0?"+":""}${num(a,1)}</b> · ${rows.filter(r=>r.delta_grade>=1).length} up · ${rows.filter(r=>r.delta_grade<=-1).length} down</p>`:""}
    ${table([{h:"Player",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Age",k:"age",num:1},
      {h:"Grade",k:"delta_grade",num:1,f:r=>`${gr(r.grade_before)} → <b>${gr(r.grade_after)}</b> ${arrow(r.delta_grade)}`},
      {h:"Potential",k:"delta_potential",num:1,f:r=>`${gr(r.potential_before)} → <b>${gr(r.potential_after)}</b> ${arrow(r.delta_potential)}`}],rows,"prog")}</div>`;
}
async function useOption(id,price){
  if(!await uiConfirm(`Raise the 5th year option: 1 year to ${money(price)}?`))return;
  try{const r=await api("/api/resign_option",{player_id:id});if(r.accepted){toast("Option lifted");cache={};await refreshOverview()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function restructure(id,name){
  if(!await uiConfirm(`Restructure the contract of ${name}? Same total amount, spread over an extra year: lower annual salary now. Once per season.`))return;
  try{const r=await api("/api/restructure",{player_id:id});toast(`Contract restructured: ${money(r.salary)} sur ${r.years} years (economy ${money(r.saved)})`);cache={};await refreshOverview()}catch(e){toast(e.message,true)}
}
async function tagPlayer(id,name,price){
  if(!await uiConfirm(`Place the franchise tag on ${name}? 1 year to ${money(price)}. One tag per offseason.`))return;
  try{const r=await api("/api/resign_tag",{player_id:id});if(r.accepted){toast("Franchise tag placed");cache={};await refreshOverview()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function offerResign(id){
  const salary=Math.round(parseFloat($("#s_"+id).value)*1e6), years=parseInt($("#y_"+id).value);
  try{const r=await api("/api/resign_offer",{player_id:id,salary,years,...guarInput("g_"+id)});
    if(r.accepted){toast("Contract signed!");cache={};await refreshOverview()}else{toast(r.reason,true);cache={};await refreshOverview()}}catch(e){toast(e.message,true)}
}
async function finishResign(){
  if(!await uiConfirm("Finalize re-signings? Unre-signed players hit the market."))return;
  startJob("/api/resign_finish",{});
}

/* ---------- Agents libres (enchères hebdomadaires) ---------- */
async function vFA(){
  if(["coach_hiring","resign"].includes(S.phase)){$("#main").innerHTML=phaseWaitCard("Free agency",`Free agency opens once ${S.phase==="resign"?"re-signings are":"the coach market and re-signings are"} done. Players whose contracts you do not renew will join the pool.`);return}
  if(!["free_agency","preseason","season"].includes(S.phase)){$("#main").innerHTML=phaseWaitCard("Free agency",["resign","setup"].includes(S.phase)?"Free agency will come after re-signings.":"Free agency is over for this year: it reopens next offseason.");return}
  const fill=S.phase==="preseason"||S.phase==="season", inSeason=S.phase==="season";
  const pos=cache.fapos||"", q=cache.faq||"";
  const d=await api(`/api/fa?pos=${pos}&q=${encodeURIComponent(q)}`), rows=d.players;
  const last=d.last;
  await calLoad();
  const calCur=!fill?calCurrent():null, calls=d.calls;
  $("#main").innerHTML=(!fill?(calls?faCallsCard(calls):"")+calStrip():"")+(S.phase==="preseason"?udfaCard():"")+`<div class="card"><div class="row"><h2 class="m0">${inSeason?"Free agents (in season, roster limited to 53)":fill?"Roster fill — remaining free agents":`Free agency — ${d.over?"period ended":`week ${d.week}/${d.weeks}`}`}</h2>
    <select onchange="cache.fapos=this.value;vFA()"><option value="">All positions</option>${POS.map(p=>`<option ${p===pos?"selected":""}>${p}</option>`).join("")}</select>
    <input placeholder="Search name" value="${esc(q)}" onkeydown="if(event.key==='Enter'){cache.faq=this.value;vFA()}">
    <span class="row ml-auto">
      ${d.over||fill?"":`<button class="btn primary" onclick="calNext()">${calCur?"Complete: "+esc(calCur.label)+" ▶":"Next week →"}</button><button class="btn" onclick="faToEnd()" title="Play through the remaining schedule until the draft">Simulate through the draft</button>`}
      ${fill&&!inSeason?`<button class="btn" onclick="fillRound()" title="Each AI team signs at most one player">AI team round</button><button class="btn" onclick="go('roster')">Roster</button><button class="btn primary" onclick="go('season')">Advance to Season →</button>`:`<button class="btn ${d.over?"primary":""}" onclick="finishFA()">Finish → draft</button>`}</span></div>
    ${fill?`<p class="muted"><b>Roster fill.</b> The draft is over: build your roster however you want. Remaining free agents sign directly at their price (no bidding): with each of your signings, each AI team can also sign one. You need a maximum of 53 players at kickoff, at least the minimum at each position, and a payroll under the salary cap; the AI teams will complete theirs at the start of the season.</p>`:""}
    ${fill?"":`<p class="muted">Every player demands a minimum price, often above his value. Place a <b>max offer</b>: at the end of the week he signs with the best offer that meets his price, and the winner pays that price or the 2nd offer + 2%, never more than his max. <b>If another team is ahead of you, his agent calls you before the week ends</b>: you see the offer to beat and you can raise up to 3 times. You can also try an offer under his price: if nobody meets it, he may take it or name a new price.</p>`}
    <p class="muted">Pending offers: <b>${d.pending}</b> · maximum amount reserved: <b>${money(d.reserved)}</b></p></div>
    ${last&&!calls?`<div class="card"><h2>Week ${last.week}: results</h2>
      <p class="muted">${last.signings.length} signing(s) · ${last.lowered} Player(s) without offers have lowered their price · ${last.remaining} still up for grabs</p>
      ${last.user.length?last.user.map(u=>`<p class="${u.won?"good":u.walked?"muted":"bad"}">${u.won?"✓":"✗"} ${esc(u.name)} — ${u.won?"signed for "+money(u.price):esc(u.reason)}</p>`).join(""):""}
      <table class="scores">${last.signings.slice(0,14).map(x=>`<tr ${x.mine?'style="font-weight:700"':""}><td>${esc(x.name)}</td><td>${posTag(x.position)}</td><td>${esc(x.team)}</td><td class="num">${money(x.salary)}</td><td class="num">${x.years} yr${x.years>1?"s":""}</td><td class="muted num">${x.bids} offer${x.bids>1?"s":""}</td></tr>`).join("")}</table></div>`:""}
    <div class="card">${table([
     {h:"Player",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Age",k:"age",num:1},
     {h:"Grade",k:"my_grade",num:1,f:r=>grL(r,"my_grade")},{h:"Pot.",k:"my_potential",num:1,f:r=>grL(r,"my_potential")},
     {h:"Market",k:"market",num:1,f:r=>money(r.market)},
     {h:"Demand",k:"asking",num:1,f:r=>money(r.asking)+(r.initial>r.asking+1000?` <span class="good" title="He lowered his asking price (initial ${money(r.initial)})">↓${Math.round((1-r.asking/r.initial)*100)}%</span>`:"")},
     {h:"Your offer",f:r=>calls?(r.bid?`<span class="muted">${money(r.bid)} · agents on the phone</span>`:""):faActions(r,d.over)}],rows,"fa")}</div>`;
}
function faActions(r,over){
  const sal=r.bid?r.bid/1e6:(r.asking/1e6);
  const inputs=`<input id="s_${r.player_id}" type="number" step="0.1" min="1" value="${sal.toFixed(2)}" title="Max offer (M$/year)"> <input id="y_${r.player_id}" class="small" type="number" min="1" max="5" value="${r.bid_years||3}"> yrs ${gInput("g_"+r.player_id,r.bid_guarantee)}`;
  if(over)return `${inputs} <button class="btn primary" onclick="signFA('${r.player_id}')">Sign</button>`;
  return `${inputs} <button class="btn ${r.bid?"":"primary"}" onclick="bidFA('${r.player_id}')">${r.bid?"Modify":"Bid"}</button>`
    +(r.bid?` <button class="btn danger" onclick="cancelBid('${r.player_id}')">Remove</button>`:"");
}
const faInputs=id=>({salary:Math.round(parseFloat($("#s_"+id).value)*1e6),years:parseInt($("#y_"+id).value),...guarInput("g_"+id)});
/* Salaire garanti (Game/guarantees.py): % du contrat dû si le joueur est coupé ; vide = taux proposé par une équipe neutre */
const gInput=(id,v)=>`<input id="${id}" class="small" type="number" min="0" max="90" step="5" placeholder="auto" value="${v==null?"":Math.round(v*100)}" title="Guaranteed % of the contract (due if you cut him). More guarantee or a longer deal lowers the annual salary he asks; fragile players want more guarantee, and GMs offer them less."><span class="muted" title="Guaranteed share of the contract">% guar.</span>`;
const guarInput=id=>{const el=$("#"+id);return el&&el.value!==""?{guarantee:parseFloat(el.value)/100}:{}};
async function bidFA(id){
  try{const r=await api("/api/fa_bid",{player_id:id,...faInputs(id)});
    if(r.accepted){toast(r.low?"Offer recorded, under his price: his agent calls you if nobody meets it":"Offer recorded");await refreshOverview()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function cancelBid(id){try{await api("/api/fa_cancel",{player_id:id});toast("Offer Withdrawn");vFA()}catch(e){toast(e.message,true)}}
async function signFA(id){
  try{const r=await api("/api/fa_sign",{player_id:id,...faInputs(id)});
    if(r.accepted){toast("Player signed!"+(r.ai_signed?` ${r.ai_signed} Team(s) have also completed their roster.`:""));cache={};await refreshOverview()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function fillRound(){try{const r=await api("/api/fa_fill",{});toast(r.ai_signed+" AI team signature(s)");cache={};vFA()}catch(e){toast(e.message,true)}}
async function faNextWeek(){try{await api("/api/fa_week",{});cache={};await refreshOverview()}catch(e){toast(e.message,true)}}
async function faToEnd(){finishFA()}
async function finishFA(){
  if(!await uiConfirm("Play out the rest of the schedule (scouting and free agency weeks) then prepare for the draft (1 to 2 minutes)? Your current offers only count for the current week."))return;
  startJob("/api/fa_finish",{});
}

/* ---------- Draft ---------- */
let draftRunning=false, draftTimer=null, draftSig="", draftData=null;
const mmss=m=>{const t=Math.max(0,Math.round(m*60));return String(Math.floor(t/60)).padStart(2,"0")+":"+String(t%60).padStart(2,"0")};
function stopDraftTimer(){clearInterval(draftTimer);draftTimer=null}
function startDraftTimer(){
  stopDraftTimer();
  draftTimer=setInterval(async()=>{
    if(tab!=="draft"||S.phase!=="draft"||!draftRunning){stopDraftTimer();return}
    try{const d=await api("/api/draft?tick=1");applyDraft(d)}catch(e){stopDraftTimer();toast(e.message,true)}
  },1000);
}
const draftSignature=d=>JSON.stringify([d.made,d.my_next_picks&&d.my_next_picks[0],d.current_pick&&d.current_pick.team,!!d.offer,d.proposal&&d.proposal.selection,d.shop?d.shop.offers.length:-1,(d.trades||[]).length,d.finished,draftRunning,(d.commentary||[]).length&&d.commentary[0].id]);
function applyDraft(d){
  draftData=d;
  if(draftSignature(d)!==draftSig){draftSig=draftSignature(d);renderDraft(d)}
  updateClock(d);
}
function updateClock(d){
  const el=$("#clockTxt"); if(!el||!d.clock)return;
  el.textContent=mmss(d.clock.remaining);
  const bar=$("#clockBar"); if(bar)bar.style.width=Math.min(100,100*d.clock.elapsed/d.clock.limit)+"%";
  const pe=$("#propExp"); if(pe&&d.proposal)pe.textContent=mmss(Math.max(0,d.proposal.expires-d.clock.elapsed));
}
async function vDraft(){
  if(["coach_hiring","resign","free_agency"].includes(S.phase)){$("#main").innerHTML=`<div class="card muted">The draft will come after free agency.</div>`;return}
  const d=await api("/api/draft");
  draftSig="";applyDraft(d);
  if(draftRunning&&S.phase==="draft")startDraftTimer();
}
function renderDraft(d){
  const fp=cache.dpos||"";
  const live=S.phase==="draft"&&!d.finished;
  let html=`<div class="card"><div class="row"><h2 class="m0">${d.initial?"Initial draft":"Draft"} ${S.year}</h2>${d.no_trades?` <span class="chip">without trades</span>`:""}
     <span class="muted">${d.made}/${d.total_picks} Selections · your next picks: ${d.my_next_picks.join(", ")||"none"}</span>
     <span class="row ml-auto">
       ${S.phase!=="draft"?`<span class="good">Draft complete</span>`:d.finished?`<button class="btn primary" onclick="finishDraft()">Finish draft →</button>`:`<button class="btn" onclick="go('trade')">Trades</button><button class="btn" onclick="draftSim('one')">+1 pick</button><button class="btn" onclick="draftSim('next_round')">End of round</button><span class="row" style="gap:4px"><input id="simPick" class="small" type="number" min="1" placeholder="#"><button class="btn" onclick="simToPick()">Go to pick</button></span><button class="btn" onclick="draftSim('mine')">My next pick</button><button class="btn" onclick="simRest()">Simulate all</button>`}
     </span></div>`;
  if(live&&d.current_pick){
    const cp=d.current_pick;
    html+=`<div class="row mt10"><div style="min-width:260px"><b>Pick #${cp.pick}</b> · round ${cp.round} · on the clock: <b class="${cp.mine?"good":""}">${esc(cp.team)}</b></div>
      <div style="flex:1;min-width:200px"><div class="row g8"><b id="clockTxt" style="font-variant-numeric:tabular-nums;font-size:20px">--:--</b>
       <div class="capbar" style="flex:1"><i id="clockBar" style="width:0%"></i></div></div></div>
      <button class="btn ${draftRunning?"":"primary"}" onclick="toggleClock()">${draftRunning?"⏸ Pause":"▶ Start clock"}</button>
      <label class="muted">Speed <select onchange="setSpeed(this.value)">${[[60,"Realistic (1 min = 1 min)"],[6,"Slow (1 min = 6 s)"],[3,"Normal (1 min = 3 s)"],[1,"Quick (1 min = 1 s)"],[0.4,"Very fast"]].map(([v,l])=>`<option value="${v}" ${Number(d.speed)===v?"selected":""}>${l}</option>`).join("")}</select></label></div>
      <p class="muted mt6 mb0">Durations are NFL standard (10 min for Round 1). Between 2 and 5 min, teams can accept a trade. If your time expires, the staff will choose for you.</p>`;
  }
  if(d.current_pick&&!d.current_pick.mine&&live&&!d.no_trades) html+=`<p><button class="btn primary" onclick="tradeForClock('${esc(d.current_pick.team)}')">Offer a trade to ${esc(d.current_pick.team)} for pick #${d.current_pick.pick} (on the clock)</button></p>`;
  if(d.current_pick&&d.current_pick.mine&&live) html+=`<p><b class="good">Your turn to choose.</b> <button class="btn" onclick="draftAuto()">Let staff choose</button>
    ${!d.no_trades&&!d.offer?`<button class="btn" onclick="shopPick()" title="Tell the league you are open to offers for this pick: up to 3 teams answer right away">📣 Look for buyers</button>`:""}</p>`;
  html+=`</div>`;
  if(d.offer){
    html+=`<div class="card bd-accent"><h2>Offer for your pick</h2>
      <p>The <b>${esc(d.offer.buyer)}</b> offer, for your pick #${d.offer.selection} (value ${Math.round(d.offer.pick_value)}) :</p>
      <ul>${d.offer.received.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>
      <p class="muted">Lot value: ${Math.round(d.offer.bundle_value)} (+${Math.round(d.offer.bundle_value-d.offer.pick_value)})</p>
      <button class="btn primary" onclick="answerOffer(true)">Accept</button> <button class="btn" onclick="answerOffer(false)">Decline</button></div>`;
  }
  if(d.shop){
    html+=`<div class="card bd-accent"><h2>Buyers for your pick #${d.shop.selection}</h2>`+(d.shop.offers.length?
      d.shop.offers.map((o,i)=>`<div style="padding:6px 0;border-bottom:1px solid var(--line)"><p class="m0">The <b>${esc(o.buyer)}</b> would give:</p>
        <ul class="my4">${o.received.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>
        <p class="muted" style="margin:2px 0">Lot value ${Math.round(o.bundle_value)} vs pick ${Math.round(o.pick_value)} (${o.bundle_value>=o.pick_value?"+":""}${Math.round(o.bundle_value-o.pick_value)})</p>
        <button class="btn primary" onclick="acceptShop(${i})">Accept the ${esc(o.buyer)} offer</button></div>`).join("")
      :`<p class="muted">No team is willing to pay the price for this pick right now.</p>`)+`<p class="muted mt6 mb0">Offers stay valid while your pick is on the clock. Ignoring them keeps the pick.</p></div>`;
  }
  if(d.proposal){
    const p=d.proposal;
    html+=`<div class="card" style="border-color:var(--warn)"><h2>Offers from ${esc(d.current_pick?d.current_pick.team:"")}</h2>
      <p>They give you their pick <b>#${p.selection}</b> (value ${Math.round(p.pick_value)}) against your group:</p>
      <ul>${p.received.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>
      <p class="muted">Lot value: ${Math.round(p.bundle_value)} · offer expires in <b id="propExp">--:--</b> (another team might take it before you)</p>
      <button class="btn primary" onclick="answerProposal(true)">Accept</button> <button class="btn" onclick="answerProposal(false)">Decline</button></div>`;
  }
  const myTurn=!!(d.current_pick&&d.current_pick.mine&&live);
  let mockH="",boardH="",actH="";
  if(d.mock&&d.mock.length){
    const hits=d.mock.filter(m=>m.actual&&m.actual.hit).length, made=d.mock.filter(m=>m.actual).length;
    mockH=`<div class="card"><h2>ESPN Mock Draft <span class="muted fs12 fw4">(generated before the draft based on ESPN rankings and team needs; ${made?`${hits}/${made} already played picks valid`:"no picks played"})</span></h2>
      <div style="max-height:360px;overflow:auto"><table class="scores"><tr><th>Pick</th><th>Team</th><th>Mock ESPN</th><th>Pos</th><th>ESPN Rank</th><th>Real</th></tr>${d.mock.map(m=>`<tr ${m.mine?'style="font-weight:700"':""}><td class="num">#${m.pick}</td><td>${esc(m.team)}</td><td><a class="pl" onclick="showPlayer('${m.player_id}')">${esc(m.name)}</a>${storyChip((d.stories||{})[m.player_id])}</td><td>${posTag(m.position)}</td><td class="num muted">${m.espn_rank}</td>
        <td>${m.actual?(m.actual.hit?`<span class="good">✓ identical</span>`:`<span class="muted">${esc(m.actual.name)}${m.actual.team!==m.team?` (${esc(m.actual.team)})`:""}</span>`):""}</td></tr>`).join("")}</table></div></div>`;
  }
  if(d.board&&!d.offer){
    const shown=d.board.filter(r=>!fp||r.Position===fp);
    boardH=`<div class="card"><div class="row"><h2 class="m0">Your draft board${myTurn?"":` <span class="muted fs12 fw4">(consultation: you are not on the clock)</span>`}</h2>
      <select onchange="cache.dpos=this.value;renderDraft(draftData)"><option value="">All positions</option>${POS.map(p=>`<option ${p===fp?"selected":""}>${p}</option>`).join("")}</select></div>
      <p class="muted">ESPN Rank: media consensus (immersion). Production takes into account the college context according to the quality of your scouts.</p>
      ${table([{h:"#",k:"rank",num:1},{h:"Player",k:"Player",f:r=>`<a class="pl" onclick="showPlayer('${r.player_id}')">${esc(r.Player)}</a>${storyChip((d.stories||{})[r.player_id])}`},
        {h:"Pos",k:"Position",f:r=>posTag(r.Position)},{h:"Age",k:"age",num:1},{h:"College",k:"college"},
        {h:"Prod.",k:"production",num:1,f:r=>num(r.production,0)},{h:"ESPN",k:"espn_rank",num:1,f:r=>num(r.espn_rank,0)},
        {h:"Tier",k:"tier",f:r=>tierDots(r.tier||5)},
        {h:"Grade",k:"Grade",num:1,f:r=>r.known===false?letterTag(r.letter):gr(r.Grade)},{h:"Pot.",k:"Potential Grade",num:1,f:r=>r.known===false?(r.pot_letter?letterTag(r.pot_letter):""):gr(r["Potential Grade"])},
        {h:"Total",k:"Final Grade",num:1,f:r=>r.known===false?"":gr(r["Final Grade"])},
        {h:"",f:r=>myTurn?`<button class="btn primary" onclick="draftPick('${r.player_id}','${esc(r.Player).replace(/'/g,"")}')">Select</button>`:""}],shown,"draft")}</div>`;
  }
  actH=`<div class="grid2"><div class="card"><h2>Latest picks</h2>
    <table class="scores">${d.recent.map(p=>`<tr><td>#${p.pick}</td><td>${esc(p.team)}</td><td>${esc(p.name)}</td><td>${posTag(p.position)}</td></tr>`).join("")||`<tr><td class="muted">None</td></tr>`}</table></div>
    <div class="card"><h2>Trades</h2><table class="scores">${(d.trades||[]).map(t=>`<tr><td>#${t.pick}</td><td>${esc(t.seller)} → ${esc(t.buyer)}</td><td class="muted">${t.received.map(esc).join(", ")}</td></tr>`).join("")||`<tr><td class="muted">None yet</td></tr>`}</table></div>
    <div class="card"><h2>Your selections</h2><table class="scores">${d.my_picks.map(p=>`<tr><td>#${p.pick}</td><td>${esc(p.name)}</td><td>${posTag(p.position)}</td></tr>`).join("")||`<tr><td class="muted">None for now</td></tr>`}</table></div></div>`;
  const com=d.commentary||[];
  const comLine=c=>`<div style="margin:7px 0">${c.tag?`<span class="chip">${esc(c.tag)}</span> `:""}${esc(c.body)}${c.source==="llm"?' <span class="muted fs11">· AI</span>':""}</div>`;
  const comH=com.length?`<div class="card"><h2 class="mb6 mt0">🎙️ Live Commentary</h2>${com.map(comLine).join("")}</div>`:"";
  if(com.length&&live)html+=`<div class="card" style="border-left:3px solid var(--accent)"><b>🎙️ Live</b> ${com.slice(0,2).map(comLine).join("")}<div class="muted fs12"><a onclick="setSub('draft','talk')" style="cursor:pointer">All comments</a> · setting in the News tab</div></div>`;
  const subs=[...(boardH?[["board","📋 Board"]]:[]),...(mockH?[["mock","📰 Mock ESPN"]]:[]),["log","🧾 Selections & Trades"],...(comH?[["talk","🎙️ Commentary"]]:[])];
  html+=subNav("draft",subs)+(comH?`<div class="sub" data-sub="talk">${comH}</div>`:"")+(boardH?`<div class="sub" data-sub="board">${boardH}</div>`:"")+(mockH?`<div class="sub" data-sub="mock">${mockH}</div>`:"")+`<div class="sub" data-sub="log">${actH}</div>`;
  $("#main").innerHTML=html;
  setSub("draft",SUBS.draft||subs[0][0]);
  if(d.finished||S.phase!=="draft"){const first=$("#main").firstElementChild;if(first){first.insertAdjacentHTML("afterend",`<div id="draftReview"></div>`);loadDraftReview()}}      // bilan de la draft (js/reviews.js)
}
function toggleClock(){draftRunning=!draftRunning;draftSig="";if(draftRunning)startDraftTimer();else stopDraftTimer();renderDraft(draftData);updateClock(draftData)}
async function setSpeed(v){try{await api("/api/draft_speed",{seconds:parseFloat(v)});draftData.speed=parseFloat(v)}catch(e){toast(e.message,true)}}
async function draftSim(mode,pick){
  if(mode==="one"&&draftData.current_pick&&draftData.current_pick.mine&&!await uiConfirm("It's your pick: the staff will choose in your place. Continue?"))return;
  try{draftRunning=false;stopDraftTimer();const r=await api("/api/draft_sim",{mode,pick});
    if(r.stopped_at_mine)toast("Pause: It's your turn to choose");
    draftSig="";await vDraft()}catch(e){toast(e.message,true)}
}
function simToPick(){const v=parseInt($("#simPick").value);if(!v){toast("Enter a pick number",true);return}draftSim("to_pick",v)}
async function skipToMine(){try{draftRunning=false;stopDraftTimer();await api("/api/draft_skip",{});await vDraft()}catch(e){toast(e.message,true)}}
async function shopPick(){try{const r=await api("/api/draft_shop",{});toast(r.offers.length?`${r.offers.length} team(s) answered`:"No buyer found");await vDraft()}catch(e){toast(e.message,true)}}
async function acceptShop(i){if(!await uiConfirm("Trade your pick for this package?"))return;try{await api("/api/draft_shop_accept",{index:i});toast("Trade done");await vDraft()}catch(e){toast(e.message,true);await vDraft()}}
async function answerOffer(ok){try{await api("/api/draft_offer",{accept:ok});toast(ok?"Trade accepted":"Offer Declined");await vDraft()}catch(e){toast(e.message,true);await vDraft()}}
async function answerProposal(ok){try{await api("/api/draft_proposal",{accept:ok});toast(ok?"Trade accepted: the pick is yours":"Offer rejected");await vDraft()}catch(e){toast(e.message,true);await vDraft()}}
async function draftPick(id,name){if(!await uiConfirm(`Select ${name}?`))return;try{await api("/api/draft_pick",{player_id:id});toast(name+" selected");await refreshOverview();}catch(e){toast(e.message,true)}}
async function draftAuto(){try{await api("/api/draft_auto",{});await refreshOverview()}catch(e){toast(e.message,true)}}
async function simRest(){if(!await uiConfirm("Simulate the rest of the draft (staff will choose for you, offers are declined)?"))return;try{draftRunning=false;stopDraftTimer();await api("/api/draft_sim_rest",{});await refreshOverview()}catch(e){toast(e.message,true)}}
async function finishDraft(){startJob("/api/draft_finish",{})}

/* ---------- Échanges de joueurs ---------- */
let TR={team:null,data:null,give:new Set(),get:new Set(),givePicks:new Set(),getPicks:new Set(),result:null};
function tradeForClock(team){TR.team=team;TR.wantClock=true;go("trade")}
