/* ---------- Staff d'entraîneurs ---------- */
const ST={role:null,q:""};
const ATTR_SHORT={team_chemistry:"CHE",play_calling:"PLC",gameplanning:"GPL",discipline:"DIS",teaching:"TEA",player_developpement:"DEV"};
const ATTR_LONG={team_chemistry:"Team chemistry (moral)",play_calling:"Play calling",gameplanning:"Gameplanning",discipline:"Discipline (pénalités)",teaching:"Teaching (playbook)",player_developpement:"Player development"};
const PHIL_SHORT={run_pass:"Passe",aggressiveness:"Agress.",trick_plays:"Trick",blitz:"Blitz",man_zone:"Man",tempo:"Tempo",pass_depth:"Profond"};
const scoutLine=(c)=>(c.specialty?`<span class="chip good" title="Poste favori : son meilleur poste">${esc(c.specialty)}</span> `:"")+Object.entries(c.evals).map(([p,v])=>`<span ${p===c.specialty?'style="font-weight:700"':""} title="${c.ceilings?"Potentiel : "+coachLetter(c.ceilings[p]):""}">${p} ${cl(v)}</span>`).join(" · ")+` · <span title="Évaluation du potentiel des joueurs">POT ${cl(c.eval_potential)}</span>`;
const physioLine=(c)=>`Guérison ${cl(c.physio.recovery)} · Prévention ${cl(c.physio.injury_prevention)} · Endurance ${cl(c.physio.cardio)} · Moral ${cl(c.physio.team_chemistry)}`;
const attrLine=(c)=>c.kind==="scout"?scoutLine(c):c.kind==="physio"?physioLine(c):Object.keys(ATTR_SHORT).map(a=>`<span title="${ATTR_LONG[a]} : ${c.attrs[a]} (potentiel ${c.potentials[a]})">${ATTR_SHORT[a]} ${cl(c.attrs[a],c.attrs[a]+" / pot. "+c.potentials[a])}<span class="muted">/${coachLetter(c.potentials[a])}</span></span>`).join(" · ");
const philLine=(c)=>c.kind==="scout"||c.kind==="physio"?"":Object.keys(PHIL_SHORT).map(p=>`${PHIL_SHORT[p]} ${c.philosophy[p]}`).join(" · ");
const ROLE_NAMES={SCOUT:"Scout",PHYSIO:"Physio",HC:"Head coach",OC:"Coordinateur offensif",DC:"Coordinateur défensif",ST:"Coordinateur ST",QB:"Coach QB",RB:"Coach RB",WR:"Coach WR",TE:"Coach TE",OL:"Coach OL",DL:"Coach DL",LB:"Coach LB",DB:"Coach DB"};
async function endFiring(){try{await api("/api/coach_firing_done",{});toast("Licenciements terminés : le marché des coachs est ouvert");vStaff()}catch(e){toast(e.message,true)}}
async function answerPoach(cid,keep){try{const r=await api("/api/coach_poach_answer",{coach_id:cid,keep});if(r.accepted===false)toast(r.reason,true);else{toast(keep?"Coach retenu":"Coach parti");cache={};vStaff()}}catch(e){toast(e.message,true)}}
function poachBlock(m){
  const rows=(m.poach||[]).map(o=>`<tr><td><b>${esc(o.name)}</b> <span class="muted">${esc(ROLE_NAMES[o.from_role]||o.from_role)} · ${cl(o.old_rating)}</span></td>
    <td>${esc(o.team)} lui propose : <b>${esc(ROLE_NAMES[o.to_role]||o.to_role)}</b> <span class="muted">(${cl(o.rating)} à ce poste · ${money(o.salary)} · ${o.years} ans)</span></td>
    <td>${o.answer==="kept"?`<span class="good">Retenu</span>`:o.answer==="left"?`<span class="muted">Parti</span>`:`<button class="btn primary" title="Salaire +25 % (${money(o.current_salary*1.25)}), contrat d'au moins 2 ans" onclick="answerPoach('${o.coach_id}',true)">Retenir (+25 %)</button> <button class="btn" onclick="answerPoach('${o.coach_id}',false)">Laisser partir</button>`}</td></tr>`).join("");
  return rows?`<h3>Offres reçues par vos coachs</h3><p class="muted">Des équipes avec un poste vacant veulent promouvoir vos coachs (coach de poste → coordinateur, coordinateur → head coach). Retenez-les en augmentant leur salaire, ou laissez-les partir : leur poste devient vacant.</p><table class="scores">${rows}</table>`:"";
}
function firingCard(m){
  const rows=(m.review||[]).map(r=>`<tr><td><b>${esc(r.label)}</b></td><td>${esc(r.name)}</td><td class="num">${cl(r.rating)}</td><td class="num muted" title="Rang parmi les coachs de la ligue à ce poste">${r.percentile} %</td>
    <td class="num">${r.contract} an${r.contract>1?"s":""} · ${money(r.salary||0)}</td><td class="num" title="Moitié des années restantes du contrat">${r.severance?money(r.severance):"–"}</td>
    <td class="${r.advice==="fire"?"warn":"muted"}">${r.advice==="fire"?"⚠ "+r.reasons.map(esc).join(" ; "):"garder"}</td>
    <td><button class="btn danger" onclick="fireStaff('${r.role}','${esc(r.name).replace(/'/g,"")}')">Licencier</button></td></tr>`).join("");
  return `<div class="card" style="border-color:var(--accent)"><div class="row"><h2 style="margin:0">Licenciements — qui part, qui reste ?</h2>
    <span style="margin-left:auto"><button class="btn primary" onclick="endFiring()">Terminer les licenciements → ouvrir le marché</button></span></div>
    <p class="muted">Avant le marché, décidez du sort de chaque membre de votre staff. Un coach licencié libère son poste (indemnité : la moitié des années de contrat restantes) ; un coach gardé reste jusqu'à la fin de son contrat. Le conseil du staff tient compte du bilan de la saison et du niveau du coach par rapport à la ligue.</p>
    <table class="scores"><tr><th>Poste</th><th>Coach</th><th>Note</th><th>Rang</th><th>Contrat</th><th>Indemnité</th><th>Conseil</th><th></th></tr>${rows}</table>${poachBlock(m)}</div>`;
}
async function marketPanel(){
  const m=await api("/api/coach_market");
  if(m.firing)return firingCard(m);
  const logs=m.log.slice(-3).reverse().map(l=>`<div style="margin-bottom:6px"><b>${l.round==="auto"?"Postes pourvus automatiquement":"Tour "+l.round}</b>
    ${l.mine.map(x=>`<div class="${x.status==="embauché"?"good":"bad"}">${x.status==="embauché"?"✓":"✗"} ${esc(ROLE_NAMES[x.role]||x.role)} — ${esc(x.coach)} : ${x.status==="embauché"?(x.reason?esc(x.reason):"embauché"):esc(x.reason)}</div>`).join("")||`<div class="muted">Aucune offre de votre part.</div>`}
    ${l.league.length?`<div class="muted" style="font-size:12px">Dans la ligue : ${l.league.map(h=>`${esc(h.team)} ${esc(h.role)} ← ${esc(h.coach)} (${money(h.salary)})`).join(" · ")}</div>`:""}</div>`).join("");
  const bids=Object.entries(m.bids).flatMap(([role,d])=>Object.entries(d).map(([cid,b])=>`<span class="chip">${esc(ROLE_NAMES[role]||role)} · ${money(b.salary)} · ${b.years} an${b.years>1?"s":""} <a onclick="cancelCoachBid('${role}','${cid}')">✕</a></span>`)).join(" ");
  return `<div class="card" style="border-color:var(--accent)"><div class="row"><h2 style="margin:0">Marché des coachs — tour ${Math.min(m.round,m.rounds)}/${m.rounds}</h2>
     <span class="muted">Postes du tour : ${m.round_roles.map(r=>ROLE_NAMES[r]||r).join(", ")} · budget du staff ${money(m.payroll)} / ${money(m.budget)}</span>
     <span style="margin-left:auto" class="row"><button class="btn primary" onclick="coachRound()">Jouer le tour →</button><button class="btn" onclick="coachFinish()">Terminer (postes vacants pourvus automatiquement)</button></span></div>
     <p class="muted">Tour 1 : head coachs, tour 2 : coordinateurs, tour 3 : coachs de poste, tour 4 : tout poste vacant. Faites jusqu'à 3 offres par poste (salaire et durée) : chaque coach retient l'offre qui lui plaît le plus selon sa motivation (argent, équipe gagnante, philosophie proche de votre head coach, sécurité du contrat). Les postes vacants de votre staff sont : ${m.vacant.length?m.vacant.map(r=>ROLE_NAMES[r]).join(", "):"aucun"}.</p>
     ${bids?`<p>Vos offres en cours : ${bids}</p>`:""}${logs}</div>`;
}
async function coachRound(){try{await api("/api/coach_round",{});cache={};await refreshOverview();if(S.phase==="coach_hiring")vStaff()}catch(e){toast(e.message,true)}}
async function coachFinish(){if(!confirm("Terminer le marché ? Les tours restants sont joués et vos postes encore vacants sont pourvus automatiquement."))return;
  try{await api("/api/coach_finish",{});toast("Marché terminé : passage aux re-signatures");cache={};await refreshOverview()}catch(e){toast(e.message,true)}}
async function cancelCoachBid(role,cid){try{await api("/api/coach_bid_cancel",{role,coach_id:cid});vStaff()}catch(e){toast(e.message,true)}}
async function placeCoachBid(cid){
  try{const r=await api("/api/coach_bid",{role:ST.role,coach_id:cid,salary:Math.round(parseFloat($("#sal_"+cid).value)*1e6),years:parseInt($("#yrs_"+cid).value)});
    if(r.accepted){toast("Offre enregistrée");vStaff()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function vStaff(){
  const d=await api("/api/staff");
  const mk=d.market?await marketPanel():"";
  const rows=d.roles.map(r=>{const c=r.coach;return c?
    `<tr><td><b>${esc(r.label)}</b></td><td><a>${esc(c.name)}</a>${c.former_player?` <span class="chip" title="Ancien joueur de la ligue">ex-joueur</span>`:""}${c.other_roles.length?` <span class="chip warn" title="Cumule plusieurs postes : malus sur le poste inférieur">+ ${c.other_roles.join(", ")}</span>`:""}
      <div class="muted" style="font-size:12px">${c.age} ans · ${esc(c.scheme)} · ${esc(c.position)}${c.secondary?" / "+esc(c.secondary):""}</div></td>
      <td class="num">${cl(c.rating)}</td><td style="font-size:12px">${attrLine(c)}<div class="muted">${philLine(c)}</div></td><td class="num">${c.contract} an${c.contract>1?"s":""}<div class="muted" style="font-size:12px">${money(c.salary)}</div></td>
      <td>${d.open?`<button class="btn danger" onclick="fireStaff('${r.role}','${esc(c.name).replace(/'/g,"")}')">Licencier</button>`:""}</td></tr>`:
    `<tr><td><b>${esc(r.label)}</b></td><td colspan="4" class="warn">Poste vacant</td><td>${d.open?`<button class="btn primary" onclick="ST.role='${r.role}';SUBS.staff='hire';vStaff()">${d.market?"Chercher":"Embaucher"}</button>`:""}</td></tr>`}).join("");
  const team=`<div class="card"><h2>Staff — ${esc(d.team)}</h2><p class="muted">Masse salariale du staff : <b>${money(d.payroll)}</b> / budget ${money(d.budget)}</p>
    <p class="muted">${d.open?"Licenciez un titulaire pour libérer son poste, puis embauchez un coach libre. La note tient compte du poste de prédilection du coach et du rôle (head coach : tout sauf play calling et développement ; coordinateur : play calling et gameplanning ; coach de poste : développement et teaching). Un coach de votre staff peut cumuler un second poste avec un malus.":esc(d.reason)}</p>
    <table class="scores">${rows}</table></div>`;
  const hire=mk||(ST.role&&d.open);
  $("#main").innerHTML=hire?subNav("staff",[["team","👥 Votre staff"],["hire","🔍 Recrutement"]])+`<div class="sub" data-sub="team">${team}</div><div class="sub" data-sub="hire">${mk}<div id="cands"></div></div>`:team;
  if(hire)setSub("staff",SUBS.staff||(ST.role||mk?"hire":"team"));
  if(ST.role&&d.open)loadCandidates();
}
async function loadCandidates(){
  const market=S.phase==="coach_hiring";
  const d=await api(market?`/api/coach_market_candidates?role=${ST.role}&q=${encodeURIComponent(ST.q)}`:`/api/staff_candidates?role=${ST.role}&q=${encodeURIComponent(ST.q)}`);
  const rows=d.players.map(c=>{
    const action=market?`<input id="sal_${c.coach_id}" type="number" step="0.1" min="0.1" value="${((c.bid?c.bid.salary:c.ask*1.05)/1e6).toFixed(2)}" title="Salaire annuel (M$)" style="width:70px"> M$ <input id="yrs_${c.coach_id}" class="small" type="number" min="1" max="5" value="${c.bid?c.bid.years:3}"> ans
        <button class="btn ${c.bid?"":"primary"}" onclick="placeCoachBid('${c.coach_id}')">${c.bid?"Modifier":"Offrir"}</button>`:
      (c.willing?`<input id="yrs_${c.coach_id}" class="small" type="number" min="1" max="5" value="3"> ans <button class="btn primary" onclick="hireStaff('${c.coach_id}')" title="Salaire ${money(c.price)}">Embaucher (${money(c.price)})</button>`:`<span class="bad" title="${esc(c.reason)}">Refuse : ${esc(c.reason)}</span>`);
    const hint=market?`<div class="muted" style="font-size:12px">Demande ${money(c.ask)} · motivation <b>${esc(c.motivation)}</b> · ${c.margin>=0?`<span class="good">offre standard acceptable</span>`:`<span class="warn">offre standard insuffisante</span>`}</div>`:
      `<div class="muted" style="font-size:12px">Demande ${money(c.ask)} · motivation <b>${esc(c.motivation||"")}</b></div>`;
    return `<tr><td><b>${esc(c.name)}</b>${c.former_player?` <span class="chip" title="A joué en pro">ex-joueur</span>`:""}${c.in_staff?` <span class="chip warn">dans votre staff</span>`:""}${c.former_staff?` <span class="chip good" title="Son contrat avec votre équipe vient de se terminer : proposez-lui une prolongation">votre ancien coach</span>`:""}
      <div class="muted" style="font-size:12px">${c.age} ans · ${esc(c.scheme)} · ${esc(c.position)}${c.secondary?" / "+esc(c.secondary):""}</div>${hint}</td>
      <td class="num">${cl(c.rating)}</td><td style="font-size:12px">${attrLine(c)}<div class="muted">${philLine(c)}</div></td><td>${action}</td></tr>`}).join("");
  $("#cands").innerHTML=`<div class="card"><div class="row"><h2 style="margin:0">Candidats — ${esc(ROLE_NAMES[ST.role]||ST.role)}</h2>
    <input placeholder="Rechercher un nom" value="${esc(ST.q)}" onkeydown="if(event.key==='Enter'){ST.q=this.value;loadCandidates()}">
    <span class="muted">Attrait de votre équipe : ${Math.round(d.appeal*100)} %</span>
    <button class="btn" style="margin-left:auto" onclick="ST.role=null;vStaff()">Fermer</button></div>
    <p class="muted">Attributs : valeur actuelle / potentiel (CHE chemistry, PLC play calling, GPL gameplanning, DIS discipline, TEA teaching, DEV player development).</p>
    <table class="scores">${rows}</table></div>`;
}
async function fireStaff(role,name){
  if(!confirm(`Licencier ${name} ?`))return;
  try{await api("/api/staff_fire",{role});toast("Coach licencié");cache={};ST.role=role;SUBS.staff='hire';vStaff()}catch(e){toast(e.message,true)}
}
async function hireStaff(id){
  try{const r=await api("/api/staff_hire",{role:ST.role,coach_id:id,years:parseInt($("#yrs_"+id).value)});
    if(r.accepted){toast("Coach embauché");ST.role=null;vStaff()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function vTrade(){
  const win=S.overview.trade_window;
  if(!win||!win.open){$("#main").innerHTML=`<div class="card"><b>${esc(win?win.label:"Échanges fermés")}</b><p class="muted">${esc(win?win.detail:"")}</p></div>`;return}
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
  const marketCol=false?[{h:"Marché",f:r=>r.locked?"":`<button class="btn" title="Proposer ce joueur à toute la ligue et voir les offres" onclick="shopPlayer('${r.player_id}')">Shop</button> <input type="checkbox" title="Recevoir des offres pour ce joueur" ${onBlock.has(r.player_id)?"checked":""} onchange="toggleBlock('${r.player_id}',this.checked)">`}]:[];
  return table([...marketCol,{h:"",f:r=>r.locked?`<span class="muted" title="Fin de contrat : non échangeable pendant les re-signatures">🔒</span>`:`<input type="checkbox" ${sel(TR[setName],r.player_id)} onchange="toggleTrade('${setName}','${r.player_id}',this.checked)">`},
    {h:"Joueur",k:"name",f:r=>`<a class="pl" onclick="showPlayer('${r.player_id}')">${esc(r.name)}</a>`},{h:"Pos",k:"position",f:r=>posTag(r.position)},
    {h:"Âge",k:"age",num:1},{h:"Note",k:"grade",num:1,f:r=>grL(r,"grade")},{h:"Salaire",k:"salary",num:1,f:r=>money(r.salary)},
    {h:"Ans",k:"years",num:1,f:r=>r.years+(r.refuses?` <span title="Dernière année, refuse de prolonger : son équipe est plus encline à l'échanger" style="cursor:help">🚪</span>`:"")},
    {h:"Statut",f:r=>flagTags(r)||`<span class="muted">–</span>`},
    {h:valueLabel,k:valueKey,num:1},{h:"Pour eux",k:otherKey,num:1}],list,"tr_"+setName);
}
function availableCard(){
  const a=TR.avail; if(!a||!a.players||!a.players.length)return "";
  const rows=a.players.slice(0,25).map(p=>`<tr><td><a class="pl" onclick="showPlayer('${p.player_id}')">${esc(p.name)}</a> ${posTag(p.position)} <span class="muted">${p.age} ans · ${num(p.my_grade)}</span> ${flagTags(p.flags)}</td>
    <td>${esc(p.team)} <span class="muted">(${esc(p.mode)})</span></td><td>${p.reasons.map(r=>`<span class="chip">${esc(r)}</span>`).join(" ")}</td>
    <td class="num">${money(p.salary)} · ${p.years} an${p.years>1?"s":""}</td><td class="num" title="Ce qu'il vous apporterait">${p.my_value}</td>
    <td><button class="btn" onclick="askFor('${esc(p.team)}','${p.player_id}')">Négocier</button></td></tr>`).join("");
  return `<div class="card"><h2>Joueurs disponibles dans la ligue</h2><p class="muted">Des équipes mettent ces joueurs sur le marché (refus de prolonger, surplus, reconstruction, plafond, blessure). Triés par ce qu'ils vous apporteraient (${a.total} en tout).</p>
    <table class="scores">${rows}</table></div>`;
}
async function askFor(team,pid){TR.team=team;TR.wantPlayer=pid;await vTrade()}
/* offres : même ligne pour une offre spontanée ou une offre sur un joueur du trading block */
const offerRow=(x,pid,name,pos,age,mv)=>`<tr><td><a class="pl" onclick="showPlayer('${pid}')">${esc(name)}</a> ${posTag(pos)} <span class="muted">${age} ans</span>${x.grade!=null?` ${gr(x.grade)}`:""}</td><td>${esc(x.team)} <span class="muted">(${esc(x.mode)})</span></td><td class="muted">${x.labels.map(esc).join(", ")}</td><td class="num"><b>${x.value}</b> <span class="muted">vs ${mv}</span></td><td><button class="btn primary" onclick="acceptOffer('${x.team}','${pid}','${x.picks.join("|")}')">Accepter</button></td></tr>`;
const swapRow=x=>`<tr><td>Vous cédez <a class="pl" onclick="showPlayer('${x.give}')"><b>${esc(x.give_name)}</b></a> ${posTag(x.give_position)} <span class="muted">${x.give_age||""} ans · ${money(x.give_salary||0)}</span> ${x.give_grade!=null?gr(x.give_grade):""}</td><td>${esc(x.team)} <span class="muted">(${esc(x.mode)})</span> donne <a class="pl" onclick="showPlayer('${x.get}')"><b>${esc(x.get_name)}</b></a> ${posTag(x.get_position)} <span class="muted">${x.get_age} ans · ${money(x.get_salary)}</span> ${x.get_grade!=null?gr(x.get_grade):""} ${flagTags(x.get_flags)}</td><td class="num" title="Ce que l'échange vous apporte">+${x.my_gain}</td><td><button class="btn primary" onclick="acceptSwap('${esc(x.team)}','${x.give}','${x.get}')">Accepter</button></td></tr>`;
const offersCount=o=>o?((o.unsolicited||[]).length+(o.swaps||[]).length):0;      // offres reçues (hors trading block, qui sont sollicitées)
/* section « Offers » : ce que les équipes vous proposent */
function offersPanel(){
  const o=TR.offers; if(!o)return "";
  const un=(o.unsolicited||[]).map(u=>offerRow(u,u.player_id,u.name,u.position,u.age,u.my_value)).join("");
  const sw=(o.swaps||[]).map(swapRow).join("");
  const lg=(o.league||[]).map(t=>`<tr><td class="muted">${esc(t.phase==="season"?"S"+t.week:t.phase)}</td><td>${esc(t.from)} → ${esc(t.to)}</td><td>${esc(t.player)} ${posTag(t.position)}</td><td class="muted">${t.picks.map(esc).join(", ")}</td></tr>`).join("");
  return `<div class="card"><h2>Offres de picks pour vos joueurs</h2>${un?`<p class="muted">Des équipes vous appellent : ces offres dépassent la valeur du joueur pour vous (offre vs valeur pour moi).</p><table class="scores">${un}</table>`:`<p class="muted">Aucune offre pour l'instant. Elles se renouvellent à chaque semaine d'échanges.</p>`}</div>
    <div class="card"><h2>Échanges joueur contre joueur proposés</h2>${sw?`<table class="scores">${sw}</table>`:`<p class="muted">Aucun échange proposé pour l'instant.</p>`}</div>
    ${lg?`<div class="card"><h2>Dans la ligue</h2><table class="scores">${lg}</table></div>`:""}`;
}
/* section « Trading block » : vos joueurs proposés au marché + les offres reçues sur eux */
function blockPanel(){
  const o=TR.offers||{}, d=TR.data, onBlock=new Set(o.block_ids||[]);
  const bl=(o.block||[]).map(b=>b.offers.length?b.offers.map(x=>offerRow(x,b.player_id,b.name,b.position,b.age,b.my_value)).join(""):`<tr><td>${esc(b.name)}</td><td colspan="4" class="muted">Aucune offre pour l'instant</td></tr>`).join("");
  const mine=(d?d.mine:[]).filter(r=>!r.locked);
  const list=table([{h:"Shop",f:r=>`<button class="btn" title="Proposer ce joueur à toute la ligue et voir les offres" onclick="shopPlayer('${r.player_id}')">Shop</button>`},
    {h:"Sur le block",f:r=>`<input type="checkbox" title="Recevoir des offres pour ce joueur" ${onBlock.has(r.player_id)?"checked":""} onchange="toggleBlock('${r.player_id}',this.checked)">`},
    {h:"Joueur",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Âge",k:"age",num:1},{h:"Note",k:"grade",num:1,f:r=>gr(r.grade)},
    {h:"Salaire",k:"salary",num:1,f:r=>money(r.salary)},{h:"Ans",k:"years",num:1,f:r=>r.years+(r.injured_weeks>0?` <span class="bad" title="Blessé : ${r.injured_weeks} sem.">🩹</span>`:"")},
    {h:"Valeur pour moi",k:"my_value",num:1}],mine,"tr_block");
  return `<div class="card"><h2>Offres sur votre trading block</h2>${bl?`<table class="scores">${bl}</table>`:`<p class="muted">Cochez « Sur le block » à côté d'un joueur pour recevoir des offres en picks, ou utilisez « Shop » pour le proposer tout de suite à la ligue.</p>`}</div>
    <div class="card"><h2>Mettre un joueur sur le marché</h2>${list}</div>`;
}
async function acceptSwap(team,give,get){
  try{const r=await api("/api/swap_accept",{team,give,get});
    if(r.accepted){toast("Échange conclu !");cache={};await refreshOverview();TR.data=null;vTrade()}else toast(r.reason||"Échange refusé",true)}catch(e){toast(e.message,true)}
}
async function acceptOffer(team,pid,picks){
  try{const r=await api("/api/offer_accept",{team,player_id:pid,picks:picks.split("|")});
    if(r.accepted){toast("Échange conclu !");cache={};await refreshOverview();TR.data=null;vTrade()}else toast(r.reason||"Offre refusée",true)}catch(e){toast(e.message,true)}
}
async function shopPlayer(pid){
  try{
    const r=await api("/api/shop_player",{player_id:pid});
    if(r.error){toast(r.error,true);return}
    const p=r.player;
    const offers=r.offers.map(x=>`<tr><td>${esc(x.team)} <span class="muted">(${esc(x.mode)}) · marge ${money(x.cap_room)}</span></td><td class="muted">${x.labels.map(esc).join(", ")}</td><td class="num"><b>${x.value}</b> <span class="muted">vs ${p.my_value}</span></td>
      <td><button class="btn primary" onclick="closeModal();acceptOffer('${x.team}','${pid}','${x.picks.join("|")}')">Accepter</button></td></tr>`).join("");
    const swaps=r.swaps.map(x=>`<tr><td>${esc(x.team)} <span class="muted">(${esc(x.mode)})</span> donne <b>${esc(x.get_name)}</b> ${posTag(x.get_position)} <span class="muted">${x.get_age} ans · ${money(x.get_salary)}</span> ${flagTags(x.get_flags)}</td><td class="num">+${x.my_gain}</td>
      <td><button class="btn primary" onclick="closeModal();acceptSwap('${esc(x.team)}','${x.give}','${x.get}')">Accepter</button></td></tr>`).join("");
    $("#modalBox").innerHTML=`<div class="row" style="justify-content:space-between"><h2 style="margin:0">Shop : ${esc(p.name)} ${posTag(p.position)}</h2><button class="btn" onclick="closeModal()">Fermer</button></div>
      <p class="muted">${p.age} ans · ${money(p.salary)} · valeur pour vous ${p.my_value}. ${r.teams_without_room} équipe(s) sur ${r.teams_checked} écartée(s) : pas assez de marge sous le plafond pour son salaire.</p>
      <h3>Offres en picks</h3>${offers?`<table class="scores">${offers}</table>`:`<p class="muted">Aucune offre en picks.</p>`}
      <h3>Échanges joueur contre joueur</h3>${swaps?`<table class="scores">${swaps}</table>`:`<p class="muted">Aucun échange proposé.</p>`}`;
    $("#modal").style.display="flex";
  }catch(e){toast(e.message,true)}
}
async function toggleBlock(pid,on){try{await api("/api/block",{player_id:pid,on});TR.offers=await api("/api/offers");drawTrade()}catch(e){toast(e.message,true)}}
function drawTrade(){
  const d=TR.data, r=TR.result;
  const picks=(list,setName)=>list.length?list.map(p=>`<label style="display:inline-block;margin:2px 10px 2px 0;${p.current?"font-weight:600":""}"><input type="checkbox" ${sel(TR[setName],p.key)} onchange="toggleTrade('${setName}','${p.key}',this.checked)"> ${p.on_clock?"⏱ ":""}${esc(p.label)}${p.on_clock?" — à l'horloge":""} <span class="muted">(${p.value})</span></label>`).join(""):`<span class="muted">Aucun pick échangeable</span>`;
  const propose=`<div class="card"><div class="row"><h2 style="margin:0">Proposer un échange</h2>
    <select onchange="TR.team=this.value;vTrade()">${TR.teamsList.filter(t=>t!==S.team).map(t=>`<option ${t===TR.team?"selected":""}>${esc(t)}</option>`).join("")}</select>
    <span class="muted">Masse salariale : vous ${money(d.my_payroll)} · ${esc(d.team)} ${money(d.their_payroll)} / plafond ${money(d.cap)}</span></div>
    <p><span class="chip ${d.their_mode.mode==="win_now"?"good":d.their_mode.mode==="rebuild"?"warn":""}">${esc(d.team)} : ${esc(d.their_mode.label)}</span> <span class="muted">${esc(d.their_mode.detail)}</span><br>
    <span class="muted">Vous (${esc(d.my_mode.label)}) : ${esc(d.my_mode.detail)}</span></p>
    ${d.their_gm?`<p class="muted">GM des ${esc(d.team)} : <b>${esc(d.their_gm.name)}</b> · négociation ${d.their_gm.negotiation} · échanges ${d.their_gm.trading} · profil <span class="chip" title="Malus qu'il applique aux prospects à problèmes (blessures, incidents) à la draft">${esc(STANCE_TXT[d.their_gm.character_stance]||d.their_gm.character_stance)}</span> <span title="Un bon GM en échanges exige davantage de valeur ; un bon négociateur signe ses joueurs sous le prix du marché">(?)</span></p>`:""}
    <p class="muted">Les picks de la draft en cours (avec leur position) et ceux des années suivantes sont échangeables, seuls ou avec des joueurs. La valeur d'un joueur dépend du poste et du remplaçant : un titulaire avec un excellent remplaçant coûte peu à céder, un joueur ne sert presque à rien à une équipe qui est déjà comblée à son poste. « Pour moi » = ce que ça vous coûte (vos joueurs) ou vous apporte (les leurs) ; « Pour eux » = l'inverse, selon l'évaluation de leurs scouts.</p></div>
   ${availableCard()}
   <div class="grid2"><div class="card"><h2>Vous cédez</h2>${tradeRows(d.mine,"give","Pour moi","my_value","their_value")}<p>${picks(d.my_picks,"givePicks")}</p></div>
   <div class="card"><h2>Vous recevez des ${esc(d.team)}</h2>${tradeRows(d.theirs,"get","Pour moi","my_value","their_value")}<p>${picks(d.their_picks,"getPicks")}</p></div></div>
   <div class="card"><div class="row"><button class="btn" onclick="evalTrade()">Évaluer</button><button class="btn primary" onclick="executeTrade()">Proposer l'échange</button></div>
   ${r?`<p class="${r.accepted?"good":"bad"}"><b>${r.accepted?"Les "+esc(d.team)+" accepteraient.":esc(r.reason)}</b></p>
     <p class="muted">Pour eux : gain ${Math.round(r.ai.delta)} (reçoivent ${Math.round(r.ai.received)}, cèdent ${Math.round(r.ai.given)}). Pour vous : gain ${Math.round(r.me.delta)}.</p>${r.issues.map(x=>`<p class="warn">${esc(x)}</p>`).join("")}`:""}</div>`;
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
    if(r.accepted){toast("Échange conclu !");cache={};await refreshOverview();TR.data=null;vTrade()}else{TR.result=r;drawTrade()}}
  catch(e){toast(e.message,true)}
}

