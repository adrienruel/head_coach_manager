/* ---------- Saison ---------- */
function leadersCard(s){
  if(!s.leaders||!Object.keys(s.leaders).length)return "";
  return `<div class="card"><h2>Leaders de la saison</h2><div class="grid2">${Object.entries(s.leaders).filter(([k,v])=>v.length).map(([title,list])=>`<table class="scores"><tr><th colspan="3">${esc(title)}</th></tr>${list.map(p=>`<tr><td><a class="pl" onclick="showPlayer('${p.player_id}')">${esc(p.name)}</a> ${posTag(p.position)}</td><td class="muted">${esc(p.team)}</td><td class="num"><b>${p.value}</b></td></tr>`).join("")}</table>`).join("")}</div></div>`;
}
function planCard(s){
  if(!s.plan_options||s.regular_done||modeOf()==="gm")return "";
  S.planNow={...s.week_plan};
  const sel=(k,list,cur)=>`<select onchange="setPlan('${k}',this.value)">${list.map(o=>`<option value="${o.id}" ${o.id===cur?"selected":""}>${esc(o.label)}</option>`).join("")}</select>`;
  return `<div class="card"><h2>Semaine de match</h2><div class="row"><label>Plan de match (lundi) ${sel("plan",s.plan_options.plan,s.week_plan.plan)}</label>
    <label>Entraînements (mardi–vendredi) ${sel("practice",s.plan_options.practice,s.week_plan.practice)}</label></div>
    <p class="muted">Le plan de match met en avant les joueurs bien notés des postes concernés ; l'entraînement renforce la forme de l'attaque ou de la défense, ou raccourcit les blessures (récupération). Valable jusqu'à nouveau choix.</p></div>`;
}
async function setPlan(kind,value){
  const cur=(S.planNow||{practice:"balanced",plan:"balanced"});cur[kind]=value;S.planNow=cur;
  try{await api("/api/week_plan",{practice:cur.practice,plan:cur.plan});toast("Plan de la semaine enregistré")}catch(e){toast(e.message,true)}
}
const COUNT_LABELS={pass_att:"Passes",pass_cmp:"Comp.",pass_yds:"Yds passe",pass_td:"TD passe",int_thrown:"INT",rush_att:"Courses",rush_yds:"Yds course",rush_td:"TD course",targets:"Cibles",rec:"Réc.",rec_yds:"Yds réc.",rec_td:"TD réc.",tackles:"Plaq.",tfl:"TFL",sacks:"Sacks",ints:"Interc.",fga:"FG tentés",fgm:"FG réussis",punts:"Punts",punt_yds:"Yds punt",fumbles_lost:"Fumbles"};
async function showCareer(pid){
  try{const d=await api("/api/player_career?id="+pid);
    $("#modalBox").innerHTML=`<div class="row" style="justify-content:space-between"><h2 style="margin:0">${esc(d.name)} ${d.hall_of_fame?`<span class="chip good">Hall of Fame</span>`:""}</h2><button class="btn" onclick="closeModal()">Fermer</button></div>
      <p class="muted">${esc(d.position)} · ${d.seasons} saison(s) · score de carrière ${d.score}${d.retired?" · retraité":""}</p>
      ${d.awards.length?`<p>${d.awards.map(a=>`<span class="chip">${a.year} · ${esc(a.title)}</span>`).join(" ")}</p>`:""}
      <div style="overflow-x:auto"><table class="scores"><tr><th>Année</th><th>Équipe</th>${d.columns.map(c=>`<th>${esc(COUNT_LABELS[c]||c)}</th>`).join("")}</tr>
      ${d.years.map(y=>`<tr><td>${y.year}</td><td>${esc(y.team)}</td>${d.columns.map(c=>`<td class="num">${y[c]}</td>`).join("")}</tr>`).join("")}
      <tr style="font-weight:700"><td colspan="2">Carrière</td>${d.columns.map(c=>`<td class="num">${d.totals[c]}</td>`).join("")}</tr></table></div>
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
    ${pts.map((p,i)=>`<circle cx="${X(i)}" cy="${Y(p[key])}" r="3.5" fill="#60a5fa"><title>${p.year} : ${p[key]}</title></circle>
      <text x="${X(i)}" y="${H-8}" font-size="10" fill="#9fb3c8" text-anchor="middle">${p.year}</text>`).join("")}
    <text x="${P}" y="12" font-size="10" fill="#9fb3c8">${hi}</text></svg></div>`;
}
function careerCurves(c){
  if(!c||c.points.length<2)return "";
  const L=k=>COUNT_LABELS[k]||k;
  return `<h3 style="margin:14px 0 4px">Saison par saison <span class="muted" style="font-size:12px;font-weight:400">(pointillés : moyenne des titulaires du poste)</span></h3>
    <div class="grid2">${lineChart(c.points,c.main,"peer_"+c.main,L(c.main))}${lineChart(c.points,c.second,null,L(c.second))}${lineChart(c.points,"perf","peer_perf","Note de performance (50 = attendue)")}</div>`;
}
async function loadRecords(){
  const el=$("#recs");if(!el)return;
  try{const r=await api("/api/records");
    const recs=Object.entries(r.records).map(([k,l])=>`<tr><td>${esc(k)}</td><td>${l.map(x=>`<a class="pl" onclick="showPlayer('${x.player_id}')">${esc(x.name)}</a> ${x.value} <span class="muted">(${esc(x.team)} ${x.year})</span>`).join(" · ")}</td></tr>`).join("");
    const hof=r.hall_of_fame.map(x=>`<tr><td><a class="pl" onclick="showCareer('${x.player_id}')">${esc(x.name)}</a></td><td>${posTag(x.position)}</td><td class="num">${x.seasons} saisons</td><td class="num">${x.score}</td></tr>`).join("");
    el.innerHTML=`<div class="card"><h2>Records de la ligue (${r.years[0]}–${r.years[r.years.length-1]})</h2><table class="scores">${recs}</table>
      <h2 style="margin-top:12px">Hall of Fame</h2>${hof?`<table class="scores">${hof}</table>`:`<p class="muted">Aucun membre pour l'instant : il faut une longue carrière puis la retraite.</p>`}</div>`}catch(e){}
}
function noticeCard(s){
  const n=(s.notices||[]).slice(-4).reverse(); if(!n.length)return "";
  return `<div class="card"><h2>Nouvelles de votre équipe</h2>${n.map(x=>`<p class="warn">Semaine ${x.week} : ${esc(x.text)}</p>`).join("")}</div>`;
}
function scenarioCard(s){
  const c=s.scenario; if(!c)return "";
  const st=c.done==="won"?`<b class="good">Objectif atteint !</b>`:c.done==="lost"?`<b class="bad">Objectif manqué.</b>`:`<span class="muted">${c.seasons_left} saison(s) restante(s) · titres ${c.titles} · qualifications ${c.playoffs}</span>`;
  return `<div class="card"><h2>Scénario : ${esc(c.label)}</h2><p>${esc(c.detail)}</p><p>${st}</p>${c.event?`<p class="bad">${esc(c.event)}</p>`:""}</div>`;
}
function ownerCard(s){
  const o=s.owner; if(!o)return "";
  const h=o.history||[]; const last=h[h.length-1];
  return `<div class="card" style="border-color:${o.fired?"var(--bad)":"var(--line)"}"><h2>Propriétaire</h2>
    ${last?`<p>Objectif : <b>${num(last.expected,1)} victoires</b> · résultat : <b>${last.wins}-${last.losses}</b> · ${esc(last.stage)}</p>`:""}
    ${o.objective?`<p class="muted">Ce que juge votre propriétaire (mode ${esc(MODE_LABEL[o.mode]||o.mode)}) : ${esc(o.objective)}</p>`:""}
    ${last&&last.detail?`<p class="muted">Dernière saison : victoires ${last.detail.wins>=0?"+":""}${last.detail.wins} · bénéfice ${last.detail.finance>=0?"+":""}${last.detail.finance} · popularité ${last.detail.popularity>=0?"+":""}${last.detail.popularity}${last.detail.scenario?` · scénario ${last.detail.scenario>0?"+":""}${last.detail.scenario}`:""} point(s) de confiance</p>`:""}
    <div class="row"><span>Confiance du propriétaire : <b>${o.patience}/100</b> — ${esc(o.verdict)}</span></div>
    ${o.finance&&o.finance.profit!=null?`<p class="muted">Popularité : <b>${Math.round(o.finance.popularity)}/100</b> · saison : recettes ${money(o.finance.revenue)} · dépenses ${money(o.finance.expenses)} · <span class="${o.finance.profit>=0?"good":"bad"}">bénéfice ${money(o.finance.profit)}</span> (le propriétaire juge aussi le bénéfice et la popularité ; le budget de votre staff suit les recettes)</p>`:""}
    <div class="capbar" style="margin:6px 0 10px"><i style="width:${o.patience}%;background:${o.patience<35?"var(--bad)":o.patience<50?"var(--warn)":"var(--good)"}"></i></div>
    ${o.fired?`<p class="bad"><b>Vous êtes licencié.</b> Des équipes vous proposent un poste :</p><div class="row">${o.job_offers.map(t=>`<button class="btn primary" onclick="newJob('${t}')">Rejoindre les ${esc(t)}</button>`).join("")}</div>`:""}
    ${o.summary.seasons?`<p class="muted">Carrière : ${o.summary.seasons} saison(s) · ${o.summary.titles} titre(s) · ${o.summary.wins}-${o.summary.losses}${o.summary.best?` · meilleure saison : ${o.summary.best.wins} victoires (${o.summary.best.year}, ${esc(o.summary.best.team)}, ${esc(o.summary.best.stage)})`:""}</p>
      <table class="scores">${h.slice().reverse().map(x=>`<tr><td>${x.year}</td><td>${esc(x.team)}</td><td class="num">${x.wins}-${x.losses}</td><td class="muted">objectif ${num(x.expected,1)}</td><td>${esc(x.stage)}</td><td class="muted">${x.patience_before}→${x.patience}</td></tr>`).join("")}</table>`:""}</div>`;
}
async function newJob(team){if(!confirm(`Rejoindre les ${team} ?`))return;try{await api("/api/new_job",{team});cache={};await refresh()}catch(e){toast(e.message,true)}}
function awardsCard(s){
  if(!s.awards||!Object.keys(s.awards).length)return "";
  return `<div class="card"><h2>Trophées de la saison</h2><table class="scores">${Object.entries(s.awards).filter(([k,v])=>v).map(([title,p])=>`<tr><td><b>${esc(title)}</b></td><td><a class="pl" onclick="showPlayer('${p.player_id}')">${esc(p.name)}</a> ${posTag(p.position)}</td><td class="muted">${esc(p.team)}</td></tr>`).join("")}</table></div>`;
}
function seasonCommon(s,me){
  const divs={};s.standings.forEach(r=>(divs[r.Division]??=[]).push(r));
  return `<div class="card"><h2>Classement</h2><div class="grid2">${Object.keys(divs).sort().map(d=>`<table class="scores"><tr><th colspan="3">${esc(d)}</th></tr>${divs[d].map(r=>`<tr ${r.Team===me?'style="font-weight:700"':""}><td>${esc(r.Team)}</td><td class="num">${r.Wins}-${r.Losses}${r.Ties?"-"+r.Ties:""}</td></tr>`).join("")}</table>`).join("")}</div></div>`;
}
const gameRow=(g,me)=>`<tr><td>S${g.Week}</td><td>${g.Home===me?"vs "+esc(g.Away):"@ "+esc(g.Home)}</td><td class="num">${g.result?g.Home_Score+"–"+g.Away_Score:""}</td><td><b class="${g.result==="W"?"good":g.result==="L"?"bad":"muted"}">${g.result||"à venir"}</b></td></tr>`;
async function engineCard(){
  const m=await api("/api/match_engine"), e=m.engine, le=m.live_engine||"2d";
  return `<div class="card"><div class="row"><b>Moteur de match</b>
    <button class="btn ${e==="old"?"primary":""}" onclick="setEngine('old')">Ancien</button>
    <button class="btn ${e==="new"?"primary":""}" onclick="setEngine('new')">Nouveau (playbook, couvertures, tags, QB reads)</button>
    <span class="muted">Le nouveau moteur alimente le scouting report détaillé. S'applique aux prochains matchs.</span></div>
    <div class="row" style="margin-top:6px"><b>Match en direct</b>
    <button class="btn ${le==="2d"?"primary":""}" onclick="setLiveEngine('2d')">Moteur 2D (chaque action rejouée sur le terrain)</button>
    <button class="btn ${le==="abstract"?"primary":""}" onclick="setLiveEngine('abstract')">Texte seulement</button>
    <span class="muted">La simulation de la ligue reste sur le moteur rapide.</span></div></div>`;
}
async function setLiveEngine(e){try{await api("/api/live_engine",{engine:e});toast("Match en direct : "+(e==="2d"?"moteur 2D":"texte"));vSeason()}catch(err){toast(err.message,true)}}
async function setEngine(e){try{await api("/api/match_engine",{engine:e});toast("Moteur : "+(e==="new"?"nouveau":"ancien"));vSeason()}catch(err){toast(err.message,true)}}
async function vSeason(){
  await vSeasonBody();
  if(["preseason","season"].includes(S.phase)&&!LIVE){const slot=document.getElementById("engSlot"),h=await engineCard();
    if(slot)slot.innerHTML=h;else $("#main").insertAdjacentHTML("beforeend",h)}
}
async function vSeasonBody(){
  if(S.phase==="preseason"){
    const c=await api("/api/roster_check");
    $("#main").innerHTML=`<div class="card"><h2>Avant la saison ${S.year}</h2>
      ${c.issues.length?`<p class="bad">${c.issues.map(esc).join("<br>")}</p><button class="btn" onclick="autoFix().then(vSeason)">Corriger automatiquement</button> <button class="btn" onclick="go('roster')">Gérer l'effectif</button>`:`<p class="good">Votre effectif est valide (${c.size} joueurs).</p>`}
      <p class="row"><button class="btn primary" ${c.issues.length?"disabled":""} onclick="startSeason()">Commencer la saison (semaine par semaine)</button>
      <button class="btn" ${c.issues.length?"disabled":""} onclick="simSeason()">Tout simuler (saison + playoffs)</button></p>
      <p class="muted">Le début de saison prépare les effectifs des autres équipes et le calendrier. Une semaine = 16 matchs ; la saison complète prend environ 2 minutes.</p></div>`
      +await campCard();
    return;
  }
  if(S.phase==="season"){
    const live=await api("/api/live");
    if(live.active){LIVE=live;renderLive();return}
    const s=await api("/api/season"), me=S.team;
    const meet=await api("/api/meeting"), wd=await api("/api/week_days");
    const left=s.weeks-s.week;
    const win=S.overview.trade_window;
    $("#main").innerHTML=`<div class="card"><div class="row"><h2 style="margin:0">Saison ${S.year} — semaine ${s.week}/${s.weeks}</h2>
      <span class="chip ${win.open?"good":"muted"}">${esc(win.label)}</span>${win.open?`<button class="btn" onclick="go('trade')">Ouvrir les échanges</button>`:""}
      ${s.owner_expected?`<span class="muted" style="margin-left:auto">Objectif du propriétaire : ${num(s.owner_expected,1)} victoires</span>`:""}</div>
      <p class="muted">${esc(win.detail)}. Les simulations de plusieurs semaines s'arrêtent avant la dernière semaine d'échanges.</p>
      <p class="row">${s.regular_done?`<button class="btn primary" onclick="simPlayoffs()">Simuler les playoffs</button>`:
        `<button class="btn primary" onclick="simWeeks(1)">+1 semaine</button>${left>=4?`<button class="btn" onclick="simWeeks(4)">+4 semaines</button>`:""}
         <button class="btn" onclick="simWeeks('regular')">Fin de la saison régulière</button>`}
        <button class="btn" onclick="simSeason()">Tout simuler</button></p></div>
      ${subNav("season",[["week","📅 Semaine"],["league","📊 Matchs & ligue"],["settings","⚙️ Réglages"]])}
      <div class="sub" data-sub="week">${meet?weekCard(meet,wd):""}${scenarioCard(s)}${noticeCard(s)}${planCard(s)}</div>
      <div class="sub" data-sub="league"><div class="grid2"><div class="card"><h2>Vos matchs</h2><table class="scores">${s.my_games.map(g=>gameRow(g,me)).join("")}</table></div>${seasonCommon(s,me)}</div>
      ${leadersCard(s)}</div>
      <div class="sub" data-sub="settings" id="engSlot"></div>`;
    setSub("season",SUBS.season||"week");
    if(document.getElementById("sheetCard"))loadSheet();
    if(document.getElementById("collegeCard"))loadCollege();
    return;
  }
  if(S.phase!=="season_done"){$("#main").innerHTML=`<div class="card muted">La saison se jouera après la draft.</div>`;return}
  const s=await api("/api/season");
  if(!s.played){$("#main").innerHTML=`<div class="card muted">Résultats indisponibles.</div>`;return}
  const me=S.team, myStand=s.standings.find(r=>r.Team===me);
  const rnd=(n,l)=>l.length?`<h2>${n}</h2><table class="scores">${l.map(g=>`<tr><td>${esc(g.Away)}</td><td class="num">${g.Away_Score}</td><td>@</td><td>${esc(g.Home)}</td><td class="num">${g.Home_Score}</td></tr>`).join("")}</table>`:"";
  $("#main").innerHTML=`<div class="card"><h2>Saison ${S.year} terminée</h2>
    <p>Bilan des ${esc(me)} : <b>${myStand.Wins}-${myStand.Losses}${myStand.Ties?"-"+myStand.Ties:""}</b> · ${s.made_playoffs?"<b class='good'>qualifiés pour les playoffs</b>":"<span class='muted'>non qualifiés</span>"}</p>
    <p>Champion : <b>${esc(s.champion)}</b>${s.champion===me?" 🏆":""}</p>
    <button class="btn primary" ${s.owner&&s.owner.fired?"disabled title='Vous êtes licencié : choisissez une nouvelle équipe'":""} onclick="nextYear()">Passer à l'intersaison ${S.year+1} →</button></div>
   <div class="grid2"><div class="card"><h2>Vos matchs</h2><table class="scores">${s.my_games.map(g=>gameRow(g,me)).join("")}</table></div>
   <div class="card"><h2>Playoffs</h2>${rnd("Wild card",s.wildcard)}${rnd("Divisional",s.divisional)}${rnd("Finales de conférence",s.conference)}${rnd("Super Bowl",[s.super_bowl])}</div></div>
   ${scenarioCard(s)}<div id="recs"></div>${ownerCard(s)}${awardsCard(s)}${leadersCard(s)}${seasonCommon(s,me)}`;
  loadRecords();
}
async function loadExtensions(standalone){
  const d=await api("/api/extensions"); const box=$("#ext"); if(!box)return;
  if(!d.open){box.innerHTML=standalone?`<div class="card"><h2>Prolongations</h2><p class="muted">Les prolongations se font pendant la saison régulière, semaine par semaine. Aucune n'est possible maintenant.</p></div>`:"";return}
  const trend=r=>r.trend==null?"":(r.trend>2000?`<span class="bad" title="Son prix a monté de ${money(r.trend)} depuis la semaine dernière">↑ ${money(r.trend)}</span>`:r.trend<-2000?`<span class="good" title="Son prix a baissé">↓ ${money(-r.trend)}</span>`:`<span class="muted">=</span>`);
  box.innerHTML=`<div class="card"><h2>Prolongations</h2>
    <p class="muted">À chaque semaine de la saison régulière, vous pouvez prolonger un joueur. Son prix suit sa <b>forme</b> (production) et sa <b>santé</b> : il monte s'il performe, baisse s'il est moins bon ou blessé. Certains joueurs en dernière année <b>refusent de prolonger</b> (🚪) : on peut les échanger, ou les forcer avec une offre à 130 % de leur prix. Le nouveau contrat remplace l'ancien tout de suite.</p>
    ${table([{h:"Joueur",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Âge",k:"age",num:1},
      {h:"Note",k:"grade",num:1,f:r=>gr(r.grade)},
      {h:"Forme",k:"production",num:1,f:r=>`<span class="${r.production>=58?"good":r.production<=42?"bad":""}">${num(r.production,0)}</span>`},
      {h:"Santé",k:"injured_weeks",num:1,f:r=>r.injured_weeks>0?`<span class="bad">🩹 ${r.injured_weeks} sem.</span>`:`<span class="muted">apte</span>`},
      {h:"Contrat",k:"years",num:1,f:r=>`${r.years} an${r.years>1?"s":""} · ${money(r.salary)}${r.refuses&&r.years<=1?" 🚪":""}`},
      {h:"Son prix",k:"ask",num:1,f:r=>`${money(r.ask)} ${trend(r)}`},
      {h:"Offre (M$ / an)",f:r=>`<input id="xs_${r.player_id}" type="number" step="0.1" min="1" value="${(r.ask/1e6).toFixed(2)}"> <input id="xy_${r.player_id}" class="small" type="number" min="1" max="5" value="3"> ans <button class="btn primary" onclick="extend('${r.player_id}')">Prolonger</button>`}],d.players,"ext")}</div>`;
}
async function extend(id){
  const salary=Math.round(parseFloat($("#xs_"+id).value)*1e6), years=parseInt($("#xy_"+id).value);
  try{const r=await api("/api/extend",{player_id:id,salary,years});
    if(r.accepted){toast("Prolongation signée !");cache={};await refreshOverview()}else toast(r.reason,true)}catch(e){toast(e.message,true)}
}
async function startSeason(){if(!confirm("Commencer la saison ?"))return;startJob("/api/season_start",{})}
async function simWeeks(w){startJob("/api/season_sim",{weeks:w})}
async function simRound(){startJob("/api/playoff_round",{})}
async function simPlayoffs(){startJob("/api/season_playoffs",{})}
async function simSeason(){if(!confirm("Simuler tout le reste de la saison, playoffs inclus ?"))return;startJob("/api/sim_season",{})}
async function nextYear(){if(!confirm("Passer à l'intersaison suivante ? (progression, retraites, scouting : 1 à 2 minutes)"))return;startJob("/api/next_year",{})}

refresh().catch(function(e){window.showFatal("Impossible de charger la partie : "+(e&&e.message?e.message:e)+". Le serveur est peut-être arrêté ou en erreur : regardez le terminal où il tourne.")});
