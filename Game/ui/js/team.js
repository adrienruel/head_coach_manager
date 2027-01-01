/* ---------- Effectif ---------- */
async function gmRequestsCard(){
  const d=await api("/api/gm_requests");
  if(!d.enabled)return "";
  const r=d.requests;
  const rows=d.expiring.map(p=>`<tr><td><a class="pl" onclick="showPlayer('${p.player_id}')">${esc(p.name)}</a> ${posTag(p.position)} <span class="muted">${p.age} years · grade ${num(p.grade)}</span></td><td class="num">${money(p.ask)}</td>
    <td><button class="btn keep ${p.keep?"primary":""}" onclick="gmRequest('keep','${p.player_id}',${!p.keep})">${p.keep?"✓ Keep":"Keep"}</button>
    <button class="btn keep ${p.let_go?"danger":""}" onclick="gmRequest('let_go','${p.player_id}',${!p.let_go})">${p.let_go?"✓ Release":"Let go"}</button></td></tr>`).join("");
  return `<div class="card"><h2>Requests to your GM</h2><p class="muted">Your AI GM manages contracts, free agency, draft, and trades. Tell him what you want: he will respect your requests during the offseason (within the cap limit).</p>
    <p>Priority positions in the draft: ${d.positions.map(p=>`<button class="btn keep ${r.draft_positions.includes(p)?"primary":""}" onclick="gmRequest('draft_positions','${p}',${!r.draft_positions.includes(p)})">${p}</button>`).join(" ")}</p>
    ${rows?`<table class="scores"><tr><th>Players with expiring contracts</th><th>Price</th><th></th></tr>${rows}</table>`:`<p class="muted">No players with expiring contracts for now.</p>`}</div>`;
}
const HC_LEVEL={urgent:["bad","Urgent"],weak:["warn","Wanted"],ok:["muted","Fine"],good:["good","Strong"]};
async function hcDemandsCard(){
  let d;try{d=await api("/api/hc_demands")}catch(e){return ""}
  if(!d.available||(!d.demands.length&&!d.satisfied.length))return "";
  const nm=s=>esc(String(s||"").replace(/\s+/g," ").trim());
  const rows=d.demands.map(x=>{const l=HC_LEVEL[x.level];return `<tr><td><span class="chip ${l[0]}">${l[1]}</span></td>
    <td><b>${nm(x.label[0].toUpperCase()+x.label.slice(1))}</b> <span class="muted fs12">${x.positions.map(posTag).join(" ")}</span></td>
    <td class="muted fs12">${nm(x.scheme)} (${x.side==="offense"?"OC":"DC"})</td>
    <td class="num" title="League average = 0; the coach wants +0.6">${x.z>0?"+":""}${x.z.toFixed(1)}</td>
    <td class="num good" title="Execution points per play you would gain if this unit reached what the coach wants">+${x.points.toFixed(1)}</td>
    <td>${x.weakest?`weakest starter: <a class="pl" onclick="showPlayer('${x.weakest.player_id}')">${nm(x.weakest.name)}</a> ${posTag(x.weakest.position)}`:""}</td></tr>`}).join("");
  const wrows=(d.wants||[]).map(w=>{const l=HC_LEVEL[w.level];return `<tr><td>${posTag(w.position)}</td><td><b>${esc(w.profile)}</b><div class="muted fs12">key: ${w.attrs.map(esc).join(" · ")}</div></td>
    <td class="muted fs12">${nm(w.scheme)}</td><td>${w.starters.map(s=>`<a class="pl" onclick="showPlayer('${s.player_id}')">${nm(s.name)}</a> <span class="muted">${s.value.toFixed(0)}</span>`).join("<br>")}</td>
    <td><span class="chip ${l[0]}" title="Your starters on the key attributes, against the other teams (${w.z>0?"+":""}${w.z.toFixed(1)})">${w.level==="urgent"?"Far below":w.level==="weak"?"Below":w.level==="ok"?"Fits":"Excellent"}</span></td></tr>`}).join("");
  const wants=wrows?`<h3 class="mb4">The profile your coach wants, position by position</h3><p class="muted fs12 my4">Look for these players in free agency, the draft and trades: the numbers are your starters on the attributes that matter for the scheme.</p>
    <table class="scores"><tr><th></th><th>Profile wanted</th><th>Scheme</th><th>Your starters (key attributes)</th><th>Fit</th></tr>${wrows}</table>`:"";
  const ok=d.satisfied.length?`<p class="muted fs12 my4">Happy with: ${d.satisfied.map(x=>nm(x.label)).join(" · ")}.</p>`:"";
  return `<div class="card"><div class="row"><h2 class="m0">Head coach demands</h2><span class="muted fs12">${nm(d.head_coach)} · offense ${nm(d.schemes.offense)} · defense ${nm(d.schemes.defense)}</span>
    <span class="ml-auto muted fs12" title="What each scheme is worth today with this roster (execution points per play, league average 0)">Scheme fit: offense <b class="${d.fit.offense<0?"bad":"good"}">${d.fit.offense>0?"+":""}${d.fit.offense.toFixed(1)}</b> · defense <b class="${d.fit.defense<0?"bad":"good"}">${d.fit.defense>0?"+":""}${d.fit.defense.toFixed(1)}</b></span></div>
    <p class="muted">A scheme is only worth what your roster can play. Your coaches ask you for the units their schemes rely on${d.demands.length?`: fixing all of them is worth up to <b class="good">+${d.potential.toFixed(1)}</b> execution points per play`:""}.</p>
    ${rows?`<table class="scores"><tr><th></th><th>Request</th><th>Scheme</th><th class="num">Level</th><th class="num">Worth</th><th></th></tr>${rows}</table>`:`<p class="good">Nothing to ask: the roster fits both schemes.</p>`}${ok}${wants}</div>`;
}
async function gmRequest(kind,value,on){try{await api("/api/gm_request",{kind,value,on});vRoster()}catch(e){toast(e.message,true)}}
async function vRoster(){
  $("#main").innerHTML=`<div class="card muted">Loading...</div>`;
  const rows=cache.roster??=await api("/api/roster");
  const check=await api("/api/roster_check");
  const fpos=cache.fpos||"";
  const shown=rows.filter(r=>!fpos||r.position===fpos);
  const canCut=S.phase!=="season_done";
  const gmr=(modeOf()==="coach"||modeOf()==="career")?await gmRequestsCard():await hcDemandsCard()+await cutAdviceCard(canCut);
  $("#main").innerHTML=`${gmr}
   <div class="card"><div class="row"><h2 class="m0">Roster — ${check.size}/53 <span class="muted fs12 fw4">IR ${check.ir||0} · Practice ${check.ps||0}/16</span></h2>
     <select onchange="cache.fpos=this.value;vRoster()"><option value="">All positions</option>${POS.map(p=>`<option ${p===fpos?"selected":""}>${p}</option>`).join("")}</select>
     <span class="muted">${POS.map(p=>`<span class="${check.by_position[p]<check.minimum[p]?"bad":""}">${p} ${check.by_position[p]}</span>`).join(" · ")}</span></div>
     ${S.phase==="preseason"?`<p class="muted my6"><b>Roster fill</b> : sign free agents, cut, trade, set your depth chart, then launch the season.</p><button class="btn" onclick="go('fa')">Free Agents</button> <button class="btn primary" onclick="go('season')">Proceed to simulation →</button>`:""}
     ${check.issues.length?`<p class="bad">${check.issues.map(esc).join("<br>")}</p><button class="btn" onclick="autoFix()">Auto-correct (free agents + cuts)</button>`:`<p class="good">Roster valid for the season.</p>`}
   </div>
   <div class="card">${table([
     {h:"Player",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)+(r.role&&r.role!==r.position?` <span class="muted fs11">${r.role}</span>`:"")},{h:"Age",k:"age",num:1},{h:"Conduct",k:"character",f:r=>charTag(r.character)},
     {h:"Grade",k:"grade",num:1,f:r=>grL(r,"grade")},{h:"Pot.",k:"potential",num:1,f:r=>grL(r,"potential")},
     {h:"Form",k:"production",num:1,f:r=>r.production==null?"–":`<span class="${r.production>=58?"good":r.production<=42?"bad":""}">${num(r.production,0)}</span>`},
     {h:"Health",k:"injured_weeks",num:1,f:r=>r.suspended_weeks>0?`<span class="bad" title="Still suspended ${r.suspended_weeks} game(s)">⛔ ${r.suspended_weeks} m.</span>`:r.injured_weeks>0?`<span class="bad" title="Still Out ${r.injured_weeks} Week(s)">🩹 ${r.injured_weeks} wk</span>`:`<span class="muted">fit</span>`},
     ...(modOff("team_chemistry")?[]:[{h:"Morale",k:"morale",num:1,f:r=>moraleTag(r.morale)}]),
     ...(modeOf()==="gm"?[]:[{h:"Focus",k:"focus",f:r=>`<select onchange="setFocusRow('${r.player_id}',this.value)" title="Player's offseason focus" style="font-size:11px;padding:1px">${[["auto","Auto"],["physical","Physical"],["technical","Technique"],["mental","Mental"],["balanced","Balanced"]].map(([k,n])=>`<option value="${k}"${(r.focus||"auto")===k?" selected":""}>${n}</option>`).join("")}</select>`}]),
     {h:"Wear",k:"wear",num:1,f:r=>r.wear==null?"":`<span class="${r.wear>=65?"bad":r.wear>=40?"warn":"muted"}" title="Season wear: it increases the risk of injury and deducts a few points in a game. It decreases with rest (bye) and a good medical staff.">${lvT(r.wear,"wear")}</span>`},
     {h:"Status",k:"flag",f:r=>r.flag?`<span class="chip">${r.flag==="IR"?"IR":"Practice"}</span> <button class="btn" onclick="setFlag('${r.player_id}',null)">Activate</button>`:
        (r.injured_weeks>=4?`<button class="btn" title="Injured list: no longer counts in the 53" onclick="setFlag('${r.player_id}','IR')">IR</button>`:"")+
        (r.exp<=2?` <button class="btn" title="Practice squad (16 spots): does not count toward the 53" onclick="setFlag('${r.player_id}','PS')">PS</button>`:"")},
     {h:"Salary",k:"salary",num:1,f:r=>money(r.salary)},{h:"Contract",k:"contract",num:1,f:r=>r.contract+" yr"+(r.contract>1?"s":"")+(r.refuses&&r.contract<=1?` <span title="Refuses to extend: he will be a free agent" style="cursor:help">🚪</span>`:"")},
     {h:"Guar.",k:"guarantee",num:1,f:r=>r.guarantee?`<span class="${r.guarantee>=0.4?"warn":"muted"}" title="Guaranteed share of the contract: due if he is cut">${Math.round(r.guarantee*100)}%</span>`:`<span class="muted">0%</span>`},
     {h:"If cut",k:"dead_if_cut",num:1,f:r=>r.dead_if_cut?`<span class="warn" title="Dead payroll left to your charge">${money(r.dead_if_cut)}</span>`:`<span class="muted">0</span>`},
     {h:"",f:r=>canCut?(r.contract>=2&&r.contract<=4?`<button class="btn" title="Extend the contract for one year: lower annual salary" onclick="restructure('${r.player_id}','${esc(r.name).replace(/'/g,"")}')">Re-sign</button> `:"")+`<button class="btn danger" onclick="cut('${r.player_id}','${esc(r.name).replace(/'/g,"")}',${r.dead_if_cut||0})">Cut</button>`:""}
   ],shown,"roster")}</div>`;
}
/* conseil de coupes du staff (mode GM) : Game/cut_advice.py ; vous décidez, rien n'est coupé sans votre clic */
async function cutAdviceCard(canCut){
  let a;try{a=await api("/api/cut_advice")}catch(e){return""}
  if(!a.suggestions.length)return"";
  return`<div class="card"><div class="row"><h2 class="m0">Staff cut advice</h2><span class="muted">${a.over>0?`<b class="bad">${a.over} player${a.over>1?"s":""} too many</b> (${a.size}/${a.limit})`:`effectif ${a.size}/${a.limit}`} · never a starter, never a position below its minimum</span></div>
    ${table([{h:"Player",k:"name",f:r=>`<a class="pl" onclick="showPlayer('${r.player_id}')">${esc(r.name)}</a>`},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Age",k:"age",num:1},{h:"Grade",k:"grade",num:1,f:r=>gr(r.grade)},
      {h:"Why",f:r=>`<span class="muted fs12">${r.reasons.map(esc).join(" · ")}</span>`},
      {h:"",f:r=>canCut?`<button class="btn" onclick="cut('${r.player_id}','${esc(r.name).replace(/'/g,"")}',${r.dead_if_cut||0})">Cut</button>`:""}],a.suggestions,"cutadvice")}</div>`;
}
async function cut(id,name,dead){if(!await uiConfirm(dead?`Cut ${name}? You will have ${money(dead)} of dead payroll (25% of salary per remaining contract year, 3 years max).`:`Cut ${name} ? No dead payroll (small contract).`))return;const r=await act("/api/release",{player_id:id},null);toast(name+" cut"+(r.claimed_by?` — claimed off waivers by the ${r.claimed_by}`:""));cache={};await refreshOverview();render2()}
async function setFlag(id,flag){
  const rows=cache.roster||[], me=rows.find(r=>r.player_id===id);
  if(me&&flag){                                           // un titulaire à l'équipe d'entraînement ou sur l'IR ne joue plus: on demande confirmation
    const same=rows.filter(r=>r.position===me.position&&!r.flag).sort((x,y)=>y.grade-x.grade);
    const starters={QB:1,RB:2,FB:1,WR:3,TE:2,OL:5,DL:4,LB:3,CB:3,S:2,K:1,P:1}[me.position]||1;
    if(same.findIndex(r=>r.player_id===id)>=0&&same.findIndex(r=>r.player_id===id)<starters&&
       !await uiConfirm(`${me.name} is starter at (${me.position}). ${flag==="PS"?"To the practice squad":"On the injury list"} will not play. Continue?`))return;
  }
  try{await api("/api/roster_flag",{player_id:id,flag});cache={};await refreshOverview();vRoster()}catch(e){toast(e.message,true)}}
async function autoFix(){try{await act("/api/auto_fix_roster",{},"Adjusted Roster");cache={};await refreshOverview();render2()}catch(e){}}
async function refreshOverview(){S=await api("/api/state");for(const k in tipCache)delete tipCache[k];render()}

/* ---------- Composition (depth chart) ---------- */
let DEPTH=null;
const SLOT_LABEL={"DT-G":"DT-L","DT-D":"DT-R"};     // noms internes (gauche / droite) affichés en anglais
const ROLE_OF_SLOT={LT:"OT",RT:"OT",LG:"G",RG:"G",C:"C",LE:"DE",RE:"DE","DT-G":"DT","DT-D":"DT",RB:"RB",FB:"FB",SLB:"OLB",MLB:"ILB",WLB:"OLB",FS:"FS",SS:"SS"};
const SLOT_TIP={OL:"Order matters: runs to the left are blocked by LT and LG, in the center by LG, C and RG, to the right by RG and RT. On protection, each blocker faces the rusher of the same rank.",
  DL:"Order matters: LE and DT-L face the runs to the left, DT-R and RE the runs to the right.",
  LB:"MLB is an inside linebacker (reads, tackles), SLB and WLB are outside linebackers (speed, rush). A player out of his role loses attribute points.",
  S:"FS is the free safety (range, zone coverage), SS the strong safety (tackling, close to the line). A player out of his role loses attribute points."};
/* départ par la draft initiale : avant le premier choix, il n'y a personne à placer */
const noRoster=title=>{if(S.overview.roster_size)return false;$("#main").innerHTML=phaseWaitCard(title,"Your roster is empty: pick your players in the initial draft first.");return true};
async function vDepth(){
  if(noRoster("Depth chart"))return;
  DEPTH=await api("/api/depth");DEPTH_YOUTH=(await api("/api/depth_pref")).youth;ST_DEPTH=await api("/api/st_depth");drawDepth();
}
let ST_DEPTH=null;
const ST_ROLE={kicker:"Kicker",punter:"Punter",snapper:"Long snapper",holder:"Holder",cover:"Coverage",gunner:"Gunner",block:"Blocker",protect:"Protection",rush:"Rush",returner:"Returner"};
function drawStDepth(){
  if(!ST_DEPTH)return"";
  return `<div class="card" style="margin-top:12px"><h2 class="mb6 mt0">Special teams</h2>
    <p class="muted">Eleven players per phase. Any position can play special teams: a receiver who tackles well is worth a linebacker. <b>Knowledge</b> of the phase weighs a lot (a star who does not know the principle is poor here). Stars and starters are exposed: special teams tire and injure (kickoff &gt; punt &gt; field goal). A slot left on <i>Auto</i> is filled by the staff.</p></div>
    <div class="grid2">${Object.entries(ST_DEPTH).map(([ph,d])=>`<div class="card"><div class="row"><h2 class="m0">${d.label}</h2><span class="muted">${d.custom?"partly set by hand":"automatic"}</span>${d.custom?`<button class="btn" style="margin-left:auto" onclick="resetStDepth('${ph}')">Reset</button>`:""}</div>
      <table class="scores">${d.slots.map(sl=>`<tr><td title="${ST_ROLE[sl.role]||sl.role}"><b>${sl.slot}</b></td>
        <td>${sl.specialist?`${sl.player?`<a class="pl" onclick="showPlayer('${sl.player.player_id}')">${esc(sl.player.name)}</a>`:'<span class="bad">missing</span>'}`:
          `<select onchange="setStSlot('${ph}','${sl.slot}',this.value)"><option value="">Auto${sl.fixed?"":sl.player?" — "+esc(sl.player.name):""}</option>${sl.candidates.map(c=>`<option value="${c.player_id}" ${sl.fixed&&sl.player&&sl.player.player_id===c.player_id?"selected":""}>${esc(c.name)} · ${c.position} · fit ${c.fit} · know ${c.knowledge}</option>`).join("")}</select>`}</td>
        <td class="num">${sl.player?sl.player.position:""}</td><td class="num" title="Knowledge of the phase">${sl.player&&!sl.specialist?sl.player.knowledge:""}</td>
        <td class="num" title="Exposure cost (star)">${sl.player&&sl.player.exposure>0?`<span class="bad">⚠${sl.player.exposure}</span>`:""}</td></tr>`).join("")}</table></div>`).join("")}</div>`;
}
async function setStSlot(ph,slot,pid){try{await api("/api/st_depth_set",{phase:ph,slot:slot,player_id:pid||null});ST_DEPTH=await api("/api/st_depth");drawDepth()}catch(e){toast(e.message,true)}}
async function resetStDepth(ph){try{await api("/api/st_depth_reset",{phase:ph});ST_DEPTH=await api("/api/st_depth");drawDepth()}catch(e){toast(e.message,true)}}
let DEPTH_YOUTH=null;
async function setDepthYouth(v,auto){try{await api("/api/depth_youth",{youth:auto?null:+v});DEPTH_YOUTH=auto?null:+v;DEPTH=await api("/api/depth");drawDepth()}catch(e){toast(e.message,true)}}
function drawDepth(){
  $("#main").innerHTML=`<div class="card"><h2 class="mb6 mt0">Depth chart</h2>
    <p class="muted">Set your starters for each position (the first on the list plays; an injured player is replaced by the next). A position without a setting is managed automatically: best players first.</p>
    <div class="row" style="gap:10px;align-items:center;margin:6px 0"><span class="muted">Automatic lineup preference (positions you have not set by hand; players of close grade):</span>
      <span>Veterans</span><input type="range" min="0" max="100" step="5" value="${DEPTH_YOUTH==null?50:DEPTH_YOUTH}" onchange="setDepthYouth(this.value,false)" ${DEPTH_YOUTH==null?'style="opacity:.55"':""}><span>Youth</span>
      <button class="btn" ${DEPTH_YOUTH==null?"disabled":""} onclick="setDepthYouth(50,true)">Head coach's choice</button></div>
    <p class="muted">Placement: <b>OL</b> = LT, LG, C, RG, RT (OT = tackle, G = guard, C = center; your best blockers on the left help runs to the left); <b>DL</b> = LE, DT-L, DT-R, RE (DE / DT); <b>RB</b>: a running back then a fullback (FB) for two-back formations. A player out of position (in red) loses some attribute points.</p></div>
    <div class="grid2">${Object.entries(DEPTH).map(([pos,d])=>`<div class="card"><div class="row"><h2 class="m0">${pos}</h2><span class="muted">${d.starters} starter${d.starters>1?"s":""} · ${d.custom?"set by hand":"automatic"}</span>${d.custom?`<button class="btn" style="margin-left:auto" onclick="resetDepth('${pos}')">Reset</button>`:""}</div>
      <table class="scores">${d.players.map((p,i)=>`<tr ${i<d.starters?'style="font-weight:700"':""}><td title="${SLOT_TIP[pos]||""}">${(d.slots||[])[i]&&i<d.starters?`<b>${SLOT_LABEL[d.slots[i]]||d.slots[i]}</b>`:i+1}</td><td><a class="pl" onclick="showPlayer('${p.player_id}')">${esc(p.name)}</a>${p.position&&p.position!==pos?` <span class="chip" style="font-size:11px" title="Plays ${pos} without leaving his own position group: no out-of-position penalty">${p.position}</span> <button class="btn" onclick="dropDepth('${pos}','${p.player_id}')" title="Take him off this list">✕</button>`:""}${p.role?` <span class="chip" style="font-size:11px;${d.slots&&d.slots[i]&&i<d.starters&&ROLE_OF_SLOT[d.slots[i]]!==p.role?"color:var(--bad,#c33)":""}" title="${d.slots&&d.slots[i]&&i<d.starters&&ROLE_OF_SLOT[d.slots[i]]!==p.role?"Out of role: attribute penalty":"Role"}">${p.role}</span>`:""}${p.injured_weeks>0?` <span class="bad" title="Injured">🩹${p.injured_weeks}</span>`:""}</td><td class="num">${num(p.grade)}</td><td class="num">${p.age} yrs</td>
        <td class="arrows"><button class="btn" ${i===0?"disabled":""} onclick="moveDepth('${pos}',${i},-1)">↑</button> <button class="btn" ${i===d.players.length-1?"disabled":""} onclick="moveDepth('${pos}',${i},1)">↓</button></td></tr>`).join("")}</table>${(d.eligible||[]).length?`<p class="muted my6">A running back or a tight end can also play ${pos}, without any position penalty:</p><select onchange="addDepth('${pos}',this.value)"><option value="">Add a player…</option>${d.eligible.map(c=>`<option value="${c.player_id}">${esc(c.name)} · ${c.position}</option>`).join("")}</select>`:""}</div>`).join("")}</div>
    <div class="card" style="margin-top:12px"><h2 class="mb6 mt0">Substitutions by formation</h2><p class="muted">Pick a formation (yours included) or a personnel, then say who plays each spot in it. The rest of the time your depth chart applies.</p><div id="luPack"></div></div>${drawStDepth()}`;
  LU.load(false,()=>document.getElementById("luPack"));
}
async function moveDepth(pos,i,dir){
  const ids=DEPTH[pos].players.map(p=>p.player_id);[ids[i],ids[i+dir]]=[ids[i+dir],ids[i]];
  try{await api("/api/depth_set",{position:pos,order:ids});DEPTH=await api("/api/depth");drawDepth()}catch(e){toast(e.message,true)}
}
async function addDepth(pos,id){if(!id)return;const ids=DEPTH[pos].players.map(p=>p.player_id).concat([id]);
  try{await api("/api/depth_set",{position:pos,order:ids});DEPTH=await api("/api/depth");drawDepth()}catch(e){toast(e.message,true)}}
async function dropDepth(pos,id){const ids=DEPTH[pos].players.map(p=>p.player_id).filter(x=>x!==id);
  try{await api("/api/depth_set",{position:pos,order:ids});DEPTH=await api("/api/depth");drawDepth()}catch(e){toast(e.message,true)}}
async function resetDepth(pos){try{await api("/api/depth_reset",{position:pos});DEPTH=await api("/api/depth");drawDepth()}catch(e){toast(e.message,true)}}


async function setFocusRow(id,v){try{await api("/api/dev_focus_set",{player_id:id,focus:v});toast("Focus: "+v)}catch(e){toast(e.message,true)}}
