/* ---------- Re-signatures ---------- */
async function vResign(){
  if(S.phase==="coach_hiring"){$("#main").innerHTML=`<div class="card muted">Terminez d'abord le marché des coachs (onglet Staff).</div>`;return}
  if(S.phase==="season"){$("#main").innerHTML=`<div id="ext"></div>`;await loadExtensions(true);return}      // en saison : prolongations
  if(S.phase!=="resign"){$("#main").innerHTML=`<div class="card muted">La phase de re-signature est terminée.</div>`;return}
  const rd=await api("/api/resign"), rows=rd.players;
  const pg=await api("/api/progression");
  const arrow=v=>v==null?"":(v>=1?`<span class="good">▲ ${num(v)}</span>`:v<=-1?`<span class="bad">▼ ${num(-v)}</span>`:`<span class="muted">≈</span>`);
  const progCard=pg.available?`<div class="card"><h2>Évolution de votre effectif</h2><p class="muted">Réévaluation de vos scouts après la saison (ce n'est pas la vraie progression, qui reste cachée) : note actuelle et potentiel, avant → après.</p>
    ${table([{h:"Joueur",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Âge",k:"age",num:1},
      {h:"Note",k:"delta_grade",num:1,f:r=>`${gr(r.grade_before)} → <b>${gr(r.grade_after)}</b> ${arrow(r.delta_grade)}`},
      {h:"Potentiel",k:"delta_potential",num:1,f:r=>`${gr(r.potential_before)} → <b>${gr(r.potential_after)}</b> ${arrow(r.delta_potential)}`}],pg.players.slice(0,25),"prog")}</div>`:"";
  await calLoad();
  $("#main").innerHTML=calStrip()+progCard+`<div class="card"><div class="row"><h2 style="margin:0">Joueurs en fin de contrat (${rows.length})</h2>
    <button class="btn primary" style="margin-left:auto" onclick="finishResign()">Terminer les re-signatures →</button></div>
    <p class="muted">Les joueurs non re-signés partent sur le marché. Proposez au moins leur demande. Les autres équipes décident de leurs re-signatures à la fin de cette phase.</p></div>
    <div class="card">${table([
     {h:"Joueur",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Âge",k:"age",num:1},
     {h:"Note",k:"grade",num:1,f:r=>grL(r,"grade")},{h:"Pot.",k:"potential",num:1,f:r=>grL(r,"potential")},
     {h:"Salaire actuel",k:"salary",num:1,f:r=>money(r.salary)},{h:"Demande",k:"ask",num:1,f:r=>money(r.ask)},
     {h:"Offre (M$ / an)",f:r=>r.resigned?`<span class="good">Re-signé ✓</span>`:`<input id="s_${r.player_id}" type="number" step="0.1" min="1" value="${(r.ask/1e6).toFixed(2)}"> <input id="y_${r.player_id}" class="small" type="number" min="1" max="5" value="3"> ans <button class="btn primary" onclick="offerResign('${r.player_id}')">Proposer</button>${r.option_price?` <button class="btn" title="Option de 5e année (1er tour) : 1 an à 90 % de son prix" onclick="useOption('${r.player_id}',${r.option_price})">Option ${money(r.option_price)}</button>`:""}${rd.tag_used?"":` <button class="btn" title="Franchise tag : 1 an à ${money(r.tag_price)} (moyenne des 5 plus hauts salaires du poste, au moins 120 % de son prix). Un seul par intersaison." onclick="tagPlayer('${r.player_id}','${esc(r.name).replace(/'/g,"")}',${r.tag_price})">Tag ${money(r.tag_price)}</button>`}`}
    ],rows,"resign")}</div>`;
}
async function useOption(id,price){
  if(!confirm(`Lever l'option de 5e année : 1 an à ${money(price)} ?`))return;
  try{const r=await api("/api/resign_option",{player_id:id});if(r.accepted){toast("Option levée");cache={};await refreshOverview()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function restructure(id,name){
  if(!confirm(`Restructurer le contrat de ${name} ? Même montant total, étalé sur un an de plus : salaire annuel plus bas maintenant. Une fois par saison.`))return;
  try{const r=await api("/api/restructure",{player_id:id});toast(`Contrat restructuré : ${money(r.salary)} sur ${r.years} ans (économie ${money(r.saved)})`);cache={};await refreshOverview()}catch(e){toast(e.message,true)}
}
async function tagPlayer(id,name,price){
  if(!confirm(`Poser le franchise tag sur ${name} ? 1 an à ${money(price)}. Un seul tag par intersaison.`))return;
  try{const r=await api("/api/resign_tag",{player_id:id});if(r.accepted){toast("Franchise tag posé");cache={};await refreshOverview()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function offerResign(id){
  const salary=Math.round(parseFloat($("#s_"+id).value)*1e6), years=parseInt($("#y_"+id).value);
  try{const r=await api("/api/resign_offer",{player_id:id,salary,years});
    if(r.accepted){toast("Contrat signé !");cache={};await refreshOverview()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function finishResign(){
  if(!confirm("Terminer les re-signatures ? Les joueurs non re-signés partent sur le marché."))return;
  startJob("/api/resign_finish",{});
}

/* ---------- Agents libres (enchères hebdomadaires) ---------- */
async function vFA(){
  if(["coach_hiring","resign"].includes(S.phase)){$("#main").innerHTML=`<div class="card muted">Terminez d'abord ${S.phase==="resign"?"les re-signatures":"le marché des coachs et les re-signatures"}.</div>`;return}
  if(!["free_agency","preseason","season"].includes(S.phase)){$("#main").innerHTML=`<div class="card muted">${["resign","setup"].includes(S.phase)?"La free agency viendra après les re-signatures.":"La free agency est terminée."}</div>`;return}
  const fill=S.phase==="preseason"||S.phase==="season", inSeason=S.phase==="season";
  const pos=cache.fapos||"", q=cache.faq||"";
  const d=await api(`/api/fa?pos=${pos}&q=${encodeURIComponent(q)}`), rows=d.players;
  const last=d.last;
  await calLoad();
  const calCur=!fill?calCurrent():null;
  $("#main").innerHTML=(!fill?calStrip():"")+(S.phase==="preseason"?udfaCard():"")+`<div class="card"><div class="row"><h2 style="margin:0">${inSeason?"Agents libres (en saison, effectif limité à 53)":fill?"Roster fill — agents libres restants":`Free agency — ${d.over?"période terminée":`semaine ${d.week}/${d.weeks}`}`}</h2>
    <select onchange="cache.fapos=this.value;vFA()"><option value="">Tous les postes</option>${POS.map(p=>`<option ${p===pos?"selected":""}>${p}</option>`).join("")}</select>
    <input placeholder="Rechercher un nom" value="${esc(q)}" onkeydown="if(event.key==='Enter'){cache.faq=this.value;vFA()}">
    <span style="margin-left:auto" class="row">
      ${d.over||fill?"":`<button class="btn primary" onclick="calNext()">${calCur?"Suivant : "+esc(calCur.label)+" ▶":"Semaine suivante →"}</button><button class="btn" onclick="faToEnd()" title="Joue le calendrier restant jusqu'à la draft">Tout simuler jusqu'à la draft</button>`}
      ${fill&&!inSeason?`<button class="btn" onclick="fillRound()" title="Chaque équipe IA signe au plus un joueur">Tour des équipes IA</button><button class="btn" onclick="go('roster')">Effectif</button><button class="btn primary" onclick="go('season')">Passer à la saison →</button>`:`<button class="btn ${d.over?"primary":""}" onclick="finishFA()">Terminer → draft</button>`}</span></div>
    ${fill?`<p class="muted"><b>Roster fill.</b> La draft est finie : complétez votre effectif comme vous voulez. Les agents libres restants se signent directement à leur prix (aucune enchère) : à chacune de vos signatures, chaque équipe IA peut aussi en signer un. Il faut 53 joueurs maximum au coup d'envoi, au moins le minimum à chaque poste et une masse salariale sous le plafond ; les équipes IA complètent le leur au début de la saison.</p>`:""}
    <p class="muted">Chaque joueur réclame un prix minimum, souvent au-dessus de sa valeur. Placez une <b>offre maximale</b> : à la fin de la semaine il signe avec la plus haute offre qui atteint son minimum, et le gagnant paie le minimum ou la 2e offre + 2 % (jamais plus que son maximum). Aucune signature n'est immédiate : vous saurez en fin de semaine si le joueur a signé chez vous ou ailleurs. Si personne n'atteint son prix, il baisse ses prétentions pour la semaine suivante. « Signer » conclut tout de suite au prix demandé.</p>
    <p class="muted">Offres en cours : <b>${d.pending}</b> · montant maximal réservé : <b>${money(d.reserved)}</b></p></div>
    ${last?`<div class="card"><h2>Semaine ${last.week} : résultats</h2>
      <p class="muted">${last.signings.length} signature(s) · ${last.lowered} joueur(s) sans offre ont baissé leur prix · ${last.remaining} encore aux enchères</p>
      ${last.user.length?last.user.map(u=>`<p class="${u.won?"good":"bad"}">${u.won?"✓":"✗"} ${esc(u.name)} — ${u.won?"signé pour "+money(u.price):esc(u.reason)}</p>`).join(""):""}
      <table class="scores">${last.signings.slice(0,14).map(x=>`<tr ${x.mine?'style="font-weight:700"':""}><td>${esc(x.name)}</td><td>${posTag(x.position)}</td><td>${esc(x.team)}</td><td class="num">${money(x.salary)}</td><td class="num">${x.years} an${x.years>1?"s":""}</td><td class="muted num">${x.bids} offre${x.bids>1?"s":""}</td></tr>`).join("")}</table></div>`:""}
    <div class="card">${table([
     {h:"Joueur",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Âge",k:"age",num:1},
     {h:"Note",k:"my_grade",num:1,f:r=>grL(r,"my_grade")},{h:"Pot.",k:"my_potential",num:1,f:r=>grL(r,"my_potential")},
     {h:"Marché",k:"market",num:1,f:r=>money(r.market)},
     {h:"Demande",k:"asking",num:1,f:r=>money(r.asking)+(r.initial>r.asking+1000?` <span class="good" title="Il a baissé ses prétentions (initial ${money(r.initial)})">↓${Math.round((1-r.asking/r.initial)*100)}%</span>`:"")},
     {h:"Votre offre",f:r=>faActions(r,d.over)}],rows,"fa")}</div>`;
}
function faActions(r,over){
  const sal=r.bid?r.bid/1e6:(r.asking/1e6);
  const inputs=`<input id="s_${r.player_id}" type="number" step="0.1" min="1" value="${sal.toFixed(2)}" title="Offre maximale (M$/an)"> <input id="y_${r.player_id}" class="small" type="number" min="1" max="5" value="${r.bid_years||3}"> ans`;
  if(over)return `${inputs} <button class="btn primary" onclick="signFA('${r.player_id}')">Signer</button>`;
  return `${inputs} <button class="btn ${r.bid?"":"primary"}" onclick="bidFA('${r.player_id}')">${r.bid?"Modifier":"Enchérir"}</button>`
    +(r.bid?` <button class="btn danger" onclick="cancelBid('${r.player_id}')">Retirer</button>`:"");
}
const faInputs=id=>({salary:Math.round(parseFloat($("#s_"+id).value)*1e6),years:parseInt($("#y_"+id).value)});
async function bidFA(id){
  try{const r=await api("/api/fa_bid",{player_id:id,...faInputs(id)});
    if(r.accepted){toast("Offre enregistrée");await refreshOverview()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function cancelBid(id){try{await api("/api/fa_cancel",{player_id:id});toast("Offre retirée");vFA()}catch(e){toast(e.message,true)}}
async function signFA(id){
  try{const r=await api("/api/fa_sign",{player_id:id,...faInputs(id)});
    if(r.accepted){toast("Joueur signé !"+(r.ai_signed?` ${r.ai_signed} équipe(s) ont aussi complété leur effectif.`:""));cache={};await refreshOverview()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function fillRound(){try{const r=await api("/api/fa_fill",{});toast(r.ai_signed+" signature(s) des équipes IA");cache={};vFA()}catch(e){toast(e.message,true)}}
async function faNextWeek(){try{await api("/api/fa_week",{});cache={};await refreshOverview()}catch(e){toast(e.message,true)}}
async function faToEnd(){finishFA()}
async function finishFA(){
  if(!confirm("Jouer tout le calendrier restant (scouting et semaines de free agency) puis préparer la draft (1 à 2 minutes) ? Vos offres en cours ne comptent que pour la semaine actuelle."))return;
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
const draftSignature=d=>JSON.stringify([d.made,d.my_next_picks&&d.my_next_picks[0],d.current_pick&&d.current_pick.team,!!d.offer,d.proposal&&d.proposal.selection,(d.trades||[]).length,d.finished,draftRunning,(d.commentary||[]).length&&d.commentary[0].id]);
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
  if(["coach_hiring","resign","free_agency"].includes(S.phase)){$("#main").innerHTML=`<div class="card muted">La draft viendra après la free agency.</div>`;return}
  const d=await api("/api/draft");
  draftSig="";applyDraft(d);
  if(draftRunning&&S.phase==="draft")startDraftTimer();
}
function renderDraft(d){
  const fp=cache.dpos||"";
  const live=S.phase==="draft"&&!d.finished;
  let html=`<div class="card"><div class="row"><h2 style="margin:0">${d.initial?"Draft initiale":"Draft"} ${S.year}</h2>${d.no_trades?` <span class="chip">sans échanges</span>`:""}
     <span class="muted">${d.made}/${d.total_picks} sélections · vos prochains picks : ${d.my_next_picks.join(", ")||"aucun"}</span>
     <span style="margin-left:auto" class="row">
       ${S.phase!=="draft"?`<span class="good">Draft terminée</span>`:d.finished?`<button class="btn primary" onclick="finishDraft()">Terminer la draft →</button>`:`<button class="btn" onclick="go('trade')">Échanges</button><button class="btn" onclick="draftSim('one')">+1 pick</button><button class="btn" onclick="draftSim('next_round')">Fin du tour</button><span class="row" style="gap:4px"><input id="simPick" class="small" type="number" min="1" placeholder="#"><button class="btn" onclick="simToPick()">Aller au pick</button></span><button class="btn" onclick="draftSim('mine')">Mon prochain pick</button><button class="btn" onclick="simRest()">Tout simuler</button>`}
     </span></div>`;
  if(live&&d.current_pick){
    const cp=d.current_pick;
    html+=`<div class="row" style="margin-top:10px"><div style="min-width:260px"><b>Pick #${cp.pick}</b> · tour ${cp.round} · à l'horloge : <b class="${cp.mine?"good":""}">${esc(cp.team)}</b></div>
      <div style="flex:1;min-width:200px"><div class="row" style="gap:8px"><b id="clockTxt" style="font-variant-numeric:tabular-nums;font-size:20px">--:--</b>
       <div class="capbar" style="flex:1"><i id="clockBar" style="width:0%"></i></div></div></div>
      <button class="btn ${draftRunning?"":"primary"}" onclick="toggleClock()">${draftRunning?"⏸ Pause":"▶ Lancer le chrono"}</button>
      <label class="muted">Vitesse <select onchange="setSpeed(this.value)">${[[60,"Réaliste (1 min = 1 min)"],[6,"Lente (1 min = 6 s)"],[3,"Normale (1 min = 3 s)"],[1,"Rapide (1 min = 1 s)"],[0.4,"Très rapide"]].map(([v,l])=>`<option value="${v}" ${Number(d.speed)===v?"selected":""}>${l}</option>`).join("")}</select></label></div>
      <p class="muted" style="margin:6px 0 0">Les durées sont celles de la NFL (10 min au tour 1). Entre 2 et 5 min, les équipes peuvent accepter un échange. Si votre temps expire, le staff choisit à votre place.</p>`;
  }
  if(d.current_pick&&!d.current_pick.mine&&live&&!d.no_trades) html+=`<p><button class="btn primary" onclick="tradeForClock('${esc(d.current_pick.team)}')">Proposer un échange aux ${esc(d.current_pick.team)} pour le pick #${d.current_pick.pick} (à l'horloge)</button></p>`;
  if(d.current_pick&&d.current_pick.mine&&live) html+=`<p><b class="good">À vous de choisir.</b> <button class="btn" onclick="draftAuto()">Laisser le staff choisir</button></p>`;
  html+=`</div>`;
  if(d.offer){
    html+=`<div class="card" style="border-color:var(--accent)"><h2>Offre pour votre pick</h2>
      <p>Les <b>${esc(d.offer.buyer)}</b> proposent, pour votre pick #${d.offer.selection} (valeur ${Math.round(d.offer.pick_value)}) :</p>
      <ul>${d.offer.received.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>
      <p class="muted">Valeur du lot : ${Math.round(d.offer.bundle_value)} (+${Math.round(d.offer.bundle_value-d.offer.pick_value)})</p>
      <button class="btn primary" onclick="answerOffer(true)">Accepter</button> <button class="btn" onclick="answerOffer(false)">Refuser</button></div>`;
  }
  if(d.proposal){
    const p=d.proposal;
    html+=`<div class="card" style="border-color:var(--warn)"><h2>Proposition des ${esc(d.current_pick?d.current_pick.team:"")}</h2>
      <p>Ils vous cèdent leur pick <b>#${p.selection}</b> (valeur ${Math.round(p.pick_value)}) contre votre lot :</p>
      <ul>${p.received.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>
      <p class="muted">Valeur du lot : ${Math.round(p.bundle_value)} · l'offre expire dans <b id="propExp">--:--</b> (une autre équipe pourrait la prendre avant vous)</p>
      <button class="btn primary" onclick="answerProposal(true)">Accepter</button> <button class="btn" onclick="answerProposal(false)">Refuser</button></div>`;
  }
  const myTurn=!!(d.current_pick&&d.current_pick.mine&&live);
  let mockH="",boardH="",actH="";
  if(d.mock&&d.mock.length){
    const hits=d.mock.filter(m=>m.actual&&m.actual.hit).length, made=d.mock.filter(m=>m.actual).length;
    mockH=`<div class="card"><h2>Mock draft ESPN <span class="muted" style="font-weight:400;font-size:12px">(généré avant la draft d'après le classement ESPN et les besoins des équipes ; ${made?`${hits}/${made} picks déjà joués conformes`:"aucun pick joué"})</span></h2>
      <div style="max-height:360px;overflow:auto"><table class="scores"><tr><th>Pick</th><th>Équipe</th><th>Mock ESPN</th><th>Pos</th><th>Rang ESPN</th><th>Réel</th></tr>${d.mock.map(m=>`<tr ${m.mine?'style="font-weight:700"':""}><td class="num">#${m.pick}</td><td>${esc(m.team)}</td><td><a class="pl" onclick="showPlayer('${m.player_id}')">${esc(m.name)}</a></td><td>${posTag(m.position)}</td><td class="num muted">${m.espn_rank}</td>
        <td>${m.actual?(m.actual.hit?`<span class="good">✓ identique</span>`:`<span class="muted">${esc(m.actual.name)}${m.actual.team!==m.team?` (${esc(m.actual.team)})`:""}</span>`):""}</td></tr>`).join("")}</table></div></div>`;
  }
  if(d.board&&!d.offer){
    const shown=d.board.filter(r=>!fp||r.Position===fp);
    boardH=`<div class="card"><div class="row"><h2 style="margin:0">Votre tableau de draft${myTurn?"":` <span class="muted" style="font-weight:400;font-size:12px">(consultation : vous n'êtes pas à l'horloge)</span>`}</h2>
      <select onchange="cache.dpos=this.value;renderDraft(draftData)"><option value="">Tous les postes</option>${POS.map(p=>`<option ${p===fp?"selected":""}>${p}</option>`).join("")}</select></div>
      <p class="muted">Rang ESPN : consensus des médias (immersion). La production tient compte du contexte universitaire selon la qualité de vos scouts.</p>
      ${table([{h:"#",k:"rank",num:1},{h:"Joueur",k:"Player",f:r=>`<a class="pl" onclick="showPlayer('${r.player_id}')">${esc(r.Player)}</a>`},
        {h:"Pos",k:"Position",f:r=>posTag(r.Position)},{h:"Âge",k:"age",num:1},{h:"Université",k:"college"},
        {h:"Prod.",k:"production",num:1,f:r=>num(r.production,0)},{h:"ESPN",k:"espn_rank",num:1,f:r=>num(r.espn_rank,0)},
        {h:"Palier",k:"tier",f:r=>tierDots(r.tier||5)},
        {h:"Note",k:"Grade",num:1,f:r=>r.known===false?letterTag(r.letter):gr(r.Grade)},{h:"Pot.",k:"Potential Grade",num:1,f:r=>r.known===false?(r.pot_letter?letterTag(r.pot_letter):""):gr(r["Potential Grade"])},
        {h:"Total",k:"Final Grade",num:1,f:r=>r.known===false?"":gr(r["Final Grade"])},
        {h:"",f:r=>myTurn?`<button class="btn primary" onclick="draftPick('${r.player_id}','${esc(r.Player).replace(/'/g,"")}')">Choisir</button>`:""}],shown,"draft")}</div>`;
  }
  actH=`<div class="grid2"><div class="card"><h2>Dernières sélections</h2>
    <table class="scores">${d.recent.map(p=>`<tr><td>#${p.pick}</td><td>${esc(p.team)}</td><td>${esc(p.name)}</td><td>${posTag(p.position)}</td></tr>`).join("")||`<tr><td class="muted">Aucune</td></tr>`}</table></div>
    <div class="card"><h2>Échanges</h2><table class="scores">${(d.trades||[]).map(t=>`<tr><td>#${t.pick}</td><td>${esc(t.seller)} → ${esc(t.buyer)}</td><td class="muted">${t.received.map(esc).join(", ")}</td></tr>`).join("")||`<tr><td class="muted">Aucun pour l'instant</td></tr>`}</table></div>
    <div class="card"><h2>Vos sélections</h2><table class="scores">${d.my_picks.map(p=>`<tr><td>#${p.pick}</td><td>${esc(p.name)}</td><td>${posTag(p.position)}</td></tr>`).join("")||`<tr><td class="muted">Aucune pour l'instant</td></tr>`}</table></div></div>`;
  const com=d.commentary||[];
  const comLine=c=>`<div style="margin:7px 0">${c.tag?`<span class="chip">${esc(c.tag)}</span> `:""}${esc(c.body)}${c.source==="llm"?' <span class="muted" style="font-size:11px">· IA</span>':""}</div>`;
  const comH=com.length?`<div class="card"><h2 style="margin:0 0 6px">🎙️ Commentaires en direct</h2>${com.map(comLine).join("")}</div>`:"";
  if(com.length&&live)html+=`<div class="card" style="border-left:3px solid var(--accent)"><b>🎙️ En direct</b> ${com.slice(0,2).map(comLine).join("")}<div class="muted" style="font-size:12px"><a onclick="setSub('draft','talk')" style="cursor:pointer">Tous les commentaires</a> · réglage dans l'onglet Actualités</div></div>`;
  const subs=[...(boardH?[["board","📋 Tableau"]]:[]),...(mockH?[["mock","📰 Mock ESPN"]]:[]),["log","🧾 Sélections & échanges"],...(comH?[["talk","🎙️ Commentaires"]]:[])];
  html+=subNav("draft",subs)+(comH?`<div class="sub" data-sub="talk">${comH}</div>`:"")+(boardH?`<div class="sub" data-sub="board">${boardH}</div>`:"")+(mockH?`<div class="sub" data-sub="mock">${mockH}</div>`:"")+`<div class="sub" data-sub="log">${actH}</div>`;
  $("#main").innerHTML=html;
  setSub("draft",SUBS.draft||subs[0][0]);
}
function toggleClock(){draftRunning=!draftRunning;draftSig="";if(draftRunning)startDraftTimer();else stopDraftTimer();renderDraft(draftData);updateClock(draftData)}
async function setSpeed(v){try{await api("/api/draft_speed",{seconds:parseFloat(v)});draftData.speed=parseFloat(v)}catch(e){toast(e.message,true)}}
async function draftSim(mode,pick){
  if(mode==="one"&&draftData.current_pick&&draftData.current_pick.mine&&!confirm("C'est votre pick : le staff choisira à votre place. Continuer ?"))return;
  try{draftRunning=false;stopDraftTimer();const r=await api("/api/draft_sim",{mode,pick});
    if(r.stopped_at_mine)toast("Arrêt : c'est à vous de choisir");
    draftSig="";await vDraft()}catch(e){toast(e.message,true)}
}
function simToPick(){const v=parseInt($("#simPick").value);if(!v){toast("Indiquez un numéro de pick",true);return}draftSim("to_pick",v)}
async function skipToMine(){try{draftRunning=false;stopDraftTimer();await api("/api/draft_skip",{});await vDraft()}catch(e){toast(e.message,true)}}
async function answerOffer(ok){try{await api("/api/draft_offer",{accept:ok});toast(ok?"Échange accepté":"Offre refusée");await vDraft()}catch(e){toast(e.message,true);await vDraft()}}
async function answerProposal(ok){try{await api("/api/draft_proposal",{accept:ok});toast(ok?"Échange accepté : le pick est à vous":"Proposition refusée");await vDraft()}catch(e){toast(e.message,true);await vDraft()}}
async function draftPick(id,name){if(!confirm(`Sélectionner ${name} ?`))return;try{await api("/api/draft_pick",{player_id:id});toast(name+" sélectionné");await refreshOverview();}catch(e){toast(e.message,true)}}
async function draftAuto(){try{await api("/api/draft_auto",{});await refreshOverview()}catch(e){toast(e.message,true)}}
async function simRest(){if(!confirm("Simuler le reste de la draft (le staff choisira à votre place, les offres sont refusées) ?"))return;try{draftRunning=false;stopDraftTimer();await api("/api/draft_sim_rest",{});await refreshOverview()}catch(e){toast(e.message,true)}}
async function finishDraft(){startJob("/api/draft_finish",{})}

/* ---------- Échanges de joueurs ---------- */
let TR={team:null,data:null,give:new Set(),get:new Set(),givePicks:new Set(),getPicks:new Set(),result:null};
function tradeForClock(team){TR.team=team;TR.wantClock=true;go("trade")}
