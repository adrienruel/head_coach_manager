/* ---------- Effectif ---------- */
async function gmRequestsCard(){
  const d=await api("/api/gm_requests");
  if(!d.enabled)return "";
  const r=d.requests;
  const rows=d.expiring.map(p=>`<tr><td><a class="pl" onclick="showPlayer('${p.player_id}')">${esc(p.name)}</a> ${posTag(p.position)} <span class="muted">${p.age} ans · note ${num(p.grade)}</span></td><td class="num">${money(p.ask)}</td>
    <td><button class="btn keep ${p.keep?"primary":""}" onclick="gmRequest('keep','${p.player_id}',${!p.keep})">${p.keep?"✓ À garder":"Garder"}</button>
    <button class="btn keep ${p.let_go?"danger":""}" onclick="gmRequest('let_go','${p.player_id}',${!p.let_go})">${p.let_go?"✓ Laisser partir":"Laisser partir"}</button></td></tr>`).join("");
  return `<div class="card"><h2>Demandes à votre GM</h2><p class="muted">Votre GM IA gère contrats, free agency, draft et échanges. Dites-lui ce que vous voulez : il respectera vos demandes à l'intersaison (dans la limite du plafond).</p>
    <p>Postes à privilégier à la draft : ${d.positions.map(p=>`<button class="btn keep ${r.draft_positions.includes(p)?"primary":""}" onclick="gmRequest('draft_positions','${p}',${!r.draft_positions.includes(p)})">${p}</button>`).join(" ")}</p>
    ${rows?`<table class="scores"><tr><th>Joueurs en fin de contrat</th><th>Prix</th><th></th></tr>${rows}</table>`:`<p class="muted">Aucun joueur en fin de contrat pour l'instant.</p>`}</div>`;
}
async function gmRequest(kind,value,on){try{await api("/api/gm_request",{kind,value,on});vRoster()}catch(e){toast(e.message,true)}}
async function vRoster(){
  $("#main").innerHTML=`<div class="card muted">Chargement...</div>`;
  const rows=cache.roster??=await api("/api/roster");
  const check=await api("/api/roster_check");
  const fpos=cache.fpos||"";
  const shown=rows.filter(r=>!fpos||r.position===fpos);
  const canCut=S.phase!=="season_done";
  const gmr=(modeOf()==="coach"||modeOf()==="career")?await gmRequestsCard():await cutAdviceCard(canCut);
  $("#main").innerHTML=`${gmr}
   <div class="card"><div class="row"><h2 style="margin:0">Effectif — ${check.size}/53 <span class="muted" style="font-weight:400;font-size:12px">IR ${check.ir||0} · entraînement ${check.ps||0}/16</span></h2>
     <select onchange="cache.fpos=this.value;vRoster()"><option value="">Tous les postes</option>${POS.map(p=>`<option ${p===fpos?"selected":""}>${p}</option>`).join("")}</select>
     <span class="muted">${POS.map(p=>`<span class="${check.by_position[p]<check.minimum[p]?"bad":""}">${p} ${check.by_position[p]}</span>`).join(" · ")}</span></div>
     ${S.phase==="preseason"?`<p class="muted" style="margin:6px 0"><b>Roster fill</b> : signez des agents libres, coupez, échangez, réglez votre composition, puis lancez la saison.</p><button class="btn" onclick="go('fa')">Agents libres</button> <button class="btn primary" onclick="go('season')">Passer à la simulation →</button>`:""}
     ${check.issues.length?`<p class="bad">${check.issues.map(esc).join("<br>")}</p><button class="btn" onclick="autoFix()">Corriger automatiquement (agents libres + coupes)</button>`:`<p class="good">Effectif valide pour la saison.</p>`}
   </div>
   <div class="card">${table([
     {h:"Joueur",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)+(r.role&&r.role!==r.position?` <span class="muted" style="font-size:11px">${r.role}</span>`:"")},{h:"Âge",k:"age",num:1},{h:"Caractère",k:"character",f:r=>charTag(r.character)},
     {h:"Note",k:"grade",num:1,f:r=>grL(r,"grade")},{h:"Pot.",k:"potential",num:1,f:r=>grL(r,"potential")},
     {h:"Forme",k:"production",num:1,f:r=>r.production==null?"–":`<span class="${r.production>=58?"good":r.production<=42?"bad":""}">${num(r.production,0)}</span>`},
     {h:"Santé",k:"injured_weeks",num:1,f:r=>r.suspended_weeks>0?`<span class="bad" title="Suspendu encore ${r.suspended_weeks} match(s)">⛔ ${r.suspended_weeks} m.</span>`:r.injured_weeks>0?`<span class="bad" title="Absent encore ${r.injured_weeks} semaine(s)">🩹 ${r.injured_weeks} sem.</span>`:`<span class="muted">apte</span>`},
     {h:"Moral",k:"morale",num:1,f:r=>moraleTag(r.morale)},
     {h:"Focus",k:"focus",f:r=>`<select onchange="setFocusRow('${r.player_id}',this.value)" title="Focus d'intersaison de ce joueur" style="font-size:11px;padding:1px">${[["auto","Auto"],["physical","Physique"],["technical","Technique"],["mental","Mental"],["balanced","Équilibré"]].map(([k,n])=>`<option value="${k}"${(r.focus||"auto")===k?" selected":""}>${n}</option>`).join("")}</select>`},
     {h:"Usure",k:"wear",num:1,f:r=>r.wear==null?"":`<span class="${r.wear>=65?"bad":r.wear>=40?"warn":"muted"}" title="Usure de la saison : elle augmente le risque de blessure et retire quelques points en match. Elle baisse avec le repos (bye) et un bon staff médical.">${r.wear}</span>`},
     {h:"Statut",k:"flag",f:r=>r.flag?`<span class="chip">${r.flag==="IR"?"IR":"Entraînement"}</span> <button class="btn" onclick="setFlag('${r.player_id}',null)">Activer</button>`:
        (r.injured_weeks>=4?`<button class="btn" title="Liste des blessés : ne compte plus dans les 53" onclick="setFlag('${r.player_id}','IR')">IR</button>`:"")+
        (r.exp<=2?` <button class="btn" title="Équipe d'entraînement (16 places) : ne compte pas dans les 53" onclick="setFlag('${r.player_id}','PS')">PS</button>`:"")},
     {h:"Salaire",k:"salary",num:1,f:r=>money(r.salary)},{h:"Contrat",k:"contract",num:1,f:r=>r.contract+" an"+(r.contract>1?"s":"")+(r.refuses&&r.contract<=1?` <span title="Refuse de prolonger : il partira libre" style="cursor:help">🚪</span>`:"")},
     {h:"Si coupé",k:"dead_if_cut",num:1,f:r=>r.dead_if_cut?`<span class="warn" title="Masse salariale morte laissée à votre charge">${money(r.dead_if_cut)}</span>`:`<span class="muted">0</span>`},
     {h:"",f:r=>canCut?(r.contract>=2&&r.contract<=4?`<button class="btn" title="Étirer le contrat d'un an : salaire annuel plus bas" onclick="restructure('${r.player_id}','${esc(r.name).replace(/'/g,"")}')">Rééch.</button> `:"")+`<button class="btn danger" onclick="cut('${r.player_id}','${esc(r.name).replace(/'/g,"")}',${r.dead_if_cut||0})">Couper</button>`:""}
   ],shown,"roster")}</div>`;
}
/* conseil de coupes du staff (mode GM) : Game/cut_advice.py ; vous décidez, rien n'est coupé sans votre clic */
async function cutAdviceCard(canCut){
  let a;try{a=await api("/api/cut_advice")}catch(e){return""}
  if(!a.suggestions.length)return"";
  return`<div class="card"><div class="row"><h2 style="margin:0">Conseil de coupes du staff</h2><span class="muted">${a.over>0?`<b class="bad">${a.over} joueur${a.over>1?"s":""} de trop</b> (${a.size}/${a.limit})`:`effectif ${a.size}/${a.limit}`} · jamais un titulaire, jamais un poste sous son minimum</span></div>
    ${table([{h:"Joueur",k:"name",f:r=>`<a class="pl" onclick="showPlayer('${r.player_id}')">${esc(r.name)}</a>`},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Âge",k:"age",num:1},{h:"Note",k:"grade",num:1,f:r=>gr(r.grade)},
      {h:"Pourquoi",f:r=>`<span class="muted" style="font-size:12px">${r.reasons.map(esc).join(" · ")}</span>`},
      {h:"",f:r=>canCut?`<button class="btn" onclick="cut('${r.player_id}','${esc(r.name).replace(/'/g,"")}',${r.dead_if_cut||0})">Couper</button>`:""}],a.suggestions,"cutadvice")}</div>`;
}
async function cut(id,name,dead){if(!confirm(dead?`Couper ${name} ? Il vous restera ${money(dead)} de masse salariale morte (25 % du salaire par année de contrat restante, 3 ans max).`:`Couper ${name} ? Aucune masse salariale morte (petit contrat).`))return;const r=await act("/api/release",{player_id:id},null);toast(name+" coupé"+(r.claimed_by?` — réclamé aux waivers par les ${r.claimed_by}`:""));cache={};await refreshOverview();render2()}
async function setFlag(id,flag){
  const rows=cache.roster||[], me=rows.find(r=>r.player_id===id);
  if(me&&flag){                                           // un titulaire à l'équipe d'entraînement ou sur l'IR ne joue plus : on demande confirmation
    const same=rows.filter(r=>r.position===me.position&&!r.flag).sort((x,y)=>y.grade-x.grade);
    const starters={QB:1,RB:2,WR:3,TE:2,OL:5,DL:4,LB:3,CB:3,S:2,K:1,P:1}[me.position]||1;
    if(same.findIndex(r=>r.player_id===id)>=0&&same.findIndex(r=>r.player_id===id)<starters&&
       !confirm(`${me.name} est titulaire à son poste (${me.position}). ${flag==="PS"?"À l'équipe d'entraînement":"Sur la liste des blessés"} il ne jouera pas. Continuer ?`))return;
  }
  try{await api("/api/roster_flag",{player_id:id,flag});cache={};await refreshOverview();vRoster()}catch(e){toast(e.message,true)}}
async function autoFix(){try{await act("/api/auto_fix_roster",{},"Effectif corrigé");cache={};await refreshOverview();render2()}catch(e){}}
async function refreshOverview(){S=await api("/api/state");for(const k in tipCache)delete tipCache[k];render()}

/* ---------- Composition (depth chart) ---------- */
let DEPTH=null;
const ROLE_OF_SLOT={LT:"OT",RT:"OT",LG:"G",RG:"G",C:"C",LE:"DE",RE:"DE","DT-G":"DT","DT-D":"DT",RB:"RB",FB:"FB"};
const SLOT_TIP={OL:"L'ordre compte : les courses à gauche sont bloquées par LT et LG, au centre par LG, C et RG, à droite par RG et RT. En protection, chaque bloqueur affronte le rusher du même rang.",
  DL:"L'ordre compte : LE et DT-G font face aux courses à gauche, DT-D et RE à celles de droite."};
async function vDepth(){
  DEPTH=await api("/api/depth");drawDepth();
}
function drawDepth(){
  $("#main").innerHTML=`<div class="card"><h2 style="margin:0 0 6px">Composition</h2>
    <p class="muted">Choisissez vos titulaires à chaque poste (les premiers de la liste jouent ; un blessé est remplacé par le suivant). Un poste sans réglage est géré automatiquement : meilleurs joueurs d'abord.</p>
    <p class="muted">Placement : <b>OL</b> = LT, LG, C, RG, RT (OT = tackle, G = guard, C = centre ; vos meilleurs bloqueurs à gauche aident les courses à gauche) ; <b>DL</b> = LE, DT-G, DT-D, RE (DE / DT) ; <b>RB</b> : un running back puis un fullback (FB) pour les formations à deux backs. Un joueur hors de son rôle (en rouge) perd quelques points d'attributs.</p></div>
    <div class="grid2">${Object.entries(DEPTH).map(([pos,d])=>`<div class="card"><div class="row"><h2 style="margin:0">${pos}</h2><span class="muted">${d.starters} titulaire${d.starters>1?"s":""} · ${d.custom?"réglé à la main":"automatique"}</span>${d.custom?`<button class="btn" style="margin-left:auto" onclick="resetDepth('${pos}')">Réinitialiser</button>`:""}</div>
      <table class="scores">${d.players.map((p,i)=>`<tr ${i<d.starters?'style="font-weight:700"':""}><td title="${SLOT_TIP[pos]||""}">${(d.slots||[])[i]&&i<d.starters?`<b>${d.slots[i]}</b>`:i+1}</td><td><a class="pl" onclick="showPlayer('${p.player_id}')">${esc(p.name)}</a>${p.role?` <span class="chip" style="font-size:11px;${d.slots&&d.slots[i]&&i<d.starters&&ROLE_OF_SLOT[d.slots[i]]!==p.role?"color:var(--bad,#c33)":""}" title="${d.slots&&d.slots[i]&&i<d.starters&&ROLE_OF_SLOT[d.slots[i]]!==p.role?"Hors rôle : malus aux attributs":"Rôle"}">${p.role}</span>`:""}${p.injured_weeks>0?` <span class="bad" title="Blessé">🩹${p.injured_weeks}</span>`:""}</td><td class="num">${num(p.grade)}</td><td class="num">${p.age} ans</td>
        <td><button class="btn" ${i===0?"disabled":""} onclick="moveDepth('${pos}',${i},-1)">↑</button> <button class="btn" ${i===d.players.length-1?"disabled":""} onclick="moveDepth('${pos}',${i},1)">↓</button></td></tr>`).join("")}</table></div>`).join("")}</div>`;
}
async function moveDepth(pos,i,dir){
  const ids=DEPTH[pos].players.map(p=>p.player_id);[ids[i],ids[i+dir]]=[ids[i+dir],ids[i]];
  try{await api("/api/depth_set",{position:pos,order:ids});DEPTH=await api("/api/depth");drawDepth()}catch(e){toast(e.message,true)}
}
async function resetDepth(pos){try{await api("/api/depth_reset",{position:pos});DEPTH=await api("/api/depth");drawDepth()}catch(e){toast(e.message,true)}}


async function setFocusRow(id,v){try{await api("/api/dev_focus_set",{player_id:id,focus:v});toast("Focus : "+v)}catch(e){toast(e.message,true)}}
