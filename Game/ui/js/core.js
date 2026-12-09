const PHASES=[["coach_hiring","Coachs"],["resign","Re-signatures"],["free_agency","Free agency"],["draft","Draft"],["preseason","Pré-saison"],["season","Saison"],["season_done","Résultats"]];
const POS=["QB","RB","WR","TE","OL","DL","LB","CB","S","K","P"];
let S=null, tab=null, lastPhase=null, cache={}, sortKey={}, jobTimer=null;

const $=s=>document.querySelector(s);
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const money=v=>v==null?"–":(v/1e6).toFixed(2)+" M$";
const num=(v,d=1)=>v==null?"–":Number(v).toFixed(d);
/* notes en couleur : vert foncé au-dessus de 90, de moins en moins vert jusqu'au rouge vers 65 */
function gradeColor(v){if(v>=90)return "hsl(142 80% 21%)";const t=Math.max(0,Math.min(1,(v-65)/25));return `hsl(${Math.round(t*118)} 68% ${38-Math.round(t*6)}%)`}
const gr=(v,d=1)=>v==null||v===""?"–":`<span class="gr" style="background:${gradeColor(Number(v))}">${num(v,d)}</span>`;
/* tag « troublemaker » (3 niveaux, Game/conduct.py) */
const CHAR_TXT={1:["Minor","Indiscipliné : retards, bagarres de vestiaire, excès de vitesse. Amendes, suspension rare (1 match)."],
  2:["Moderate","Récidiviste : conduite en état d'ivresse, substances, bagarres hors terrain. Suspensions de 2 à 4 matchs."],
  3:["Major","Risque criminel : violences, arme, arrestations. Suspensions de 4 à 17 matchs, voire indéfinies."]};
/* ce que tout le monde sait d'un joueur : blessure, suspension, incidents publics, caractère déjà appris */
const flagTags=f=>!f?"":[f.injured_weeks>0?`<span class="bad" title="Absent encore ${f.injured_weeks} semaine(s)">🩹 ${f.injured_weeks} sem.</span>`:"",
  f.suspended_weeks>0?`<span class="bad" title="Suspendu encore ${f.suspended_weeks} match(s)">⛔ ${f.suspended_weeks} m.</span>`:"",
  f.incidents>0?`<span class="warn" title="${f.incidents} incident(s) dans son dossier public depuis son arrivée dans la ligue">⚠ ${f.incidents} incident${f.incidents>1?"s":""}</span>`:"",
  f.character>0?charTag(f.character):""].filter(Boolean).join(" ");
/* note d'un joueur : lettre si c'est un rookie encore peu connu (Game/rookie_reveal.py), sinon la note */
const grL=(r,k)=>r[k]==null&&r.letter?letterTag(/pot/i.test(k)?r.pot_letter:r.letter):gr(r[k]);
const charTag=l=>l>0?`<span class="ctag l${l}" title="${esc(CHAR_TXT[l][1])}">⚠ ${CHAR_TXT[l][0]}</span>`:"";
/* tags de gravité d'un événement du dossier d'un prospect (blessure ou incident) : 1 Minor, 2 Moderate, 3 Major */
const SEV_TXT=["","Minor","Moderate","Major"];
const sevTag=(kind,sev,title)=>sev>0?`<span class="ctag l${sev}" title="${esc(title||"")}">${kind==="inj"?"🩹":"⚠"} ${SEV_TXT[sev]}</span>`:"";
const STANCE_TXT={Trouble_Averse:"Trouble Averse",Neutral:"Neutral",Troublemaker_Risk_Taker:"Troublemaker Risk-Taker"};
/* palier de connaissance d'un prospect (1 à 5) */
const TIER_TXT=["","Note globale","Potentiel global","Première estimation","Estimation affinée","Attributs cachés"];
const tierDots=t=>`<span class="tier" title="Palier ${t}/5 : ${TIER_TXT[t]}">${[1,2,3,4,5].map(i=>`<i class="${i<=t?"on":""}"></i>`).join("")}</span>`;
/* lettre d'un prospect jamais scouté (A+ à D), même palette */
const LETTER_VAL={"A+":93,"A":89,"A-":85,"B+":81,"B":77,"B-":73,"C+":70,"C":67,"C-":65,"D":61};
const letterTag=l=>l?`<span class="gr letter" style="background:${gradeColor(LETTER_VAL[l]||60)}" title="Évaluation globale, potentiellement imprécise (palier 1 ou 2 de scouting)">${esc(l)}</span>`:"–";
/* note de coach / scout / physio : lettre (A+ à D) ; la valeur exacte reste dans l'infobulle */
const COACH_LETTERS=[[90,"A+"],[85,"A"],[80,"A-"],[75,"B+"],[70,"B"],[65,"B-"],[60,"C+"],[55,"C"],[50,"C-"],[0,"D"]];
const coachLetter=v=>(COACH_LETTERS.find(([m])=>v>=m)||[0,"D"])[1];
const cl=(v,tip)=>`<span class="gr letter" style="background:${gradeColor(LETTER_VAL[coachLetter(v)]||60)}" title="${tip!=null?esc(String(tip)):Math.round(v)}">${coachLetter(v)}</span>`;
function toast(m,bad){const t=$("#toast");t.textContent=m;t.style.background=bad?"var(--bad)":"var(--ink)";t.style.color=bad?"#fff":"var(--bg)";t.style.display="block";clearTimeout(t._t);t._t=setTimeout(()=>t.style.display="none",3800)}

async function api(path,body){
  const opt=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)};
  const r=await fetch(path,opt); const j=await r.json();
  if(!r.ok) throw new Error(j.error||"Erreur");
  return j;
}
async function act(path,body,okMsg){
  try{const r=await api(path,body); if(okMsg)toast(okMsg); return r}catch(e){toast(e.message,true);throw e}
}

/* ---------- tâches longues ---------- */
function watchJob(){
  clearInterval(jobTimer);
  jobTimer=setInterval(async()=>{
    const j=await api("/api/job");
    if(j.running){$("#overlay").style.display="flex";$("#ovTitle").textContent=j.name;$("#ovMsg").textContent=j.message;}
    else{clearInterval(jobTimer);$("#overlay").style.display="none";
      if(j.error)toast(j.error,true); cache={}; await refresh();}
  },1200);
}
async function startJob(path,body){try{await api(path,body);watchJob()}catch(e){toast(e.message,true)}}

/* ---------- état global ---------- */
async function refresh(){
  S=await api("/api/state");
  if(S.job.running){watchJob();}
  const ph=S.phase;
  CAREER=null;
  if(ph!=="setup"&&modeOf()==="career"){try{CAREER=await api("/api/career")}catch(e){CAREER=null}}
  if(!tab||!tabsFor(ph).includes(tab)||lastPhase!==ph) tab=defaultTab(ph);
  const wanted=new URLSearchParams(location.search).get("tab");           // ex. http://localhost:8765/?tab=depth
  if(wanted&&!window._tabInit&&tabsFor(ph).includes(wanted)){tab=wanted;window._tabInit=true}
  lastPhase=ph;
  render();
}
const modeOf=()=>(S.overview&&S.overview.mode)||"gm_coach";
const MODE_LABEL={gm:"GM",coach:"Coach",gm_coach:"GM + Coach",career:"Carrière"};
let CAREER=null;                       // mode Carrière : niveau, pouvoirs, réputation (/api/career)
function tabsFor(ph){
  if(ph==="setup")return["setup"];
  const all=["roster","depth","locker","staff","resign","fa","prospects","draft","trade","playbook","season","scouting","news","stats","teams"];
  if(ph==="preseason")all.unshift("preseason");
  return modeOf()==="career"?["career",...all]:all;
}
/* écrans en lecture seule : les parties que l'IA gère pour vous restent consultables mais sans actions */
const READONLY={gm:{depth:"Le coach IA de votre équipe fait la composition (mode GM)."},
  coach:{roster:"Le GM IA gère l'effectif (mode Coach) : vous pouvez lui faire des demandes ci-dessous.",staff:"Le GM IA gère le staff (mode Coach).",
         resign:"Le GM IA gère les re-signatures (mode Coach).",fa:"Le GM IA gère la free agency (mode Coach).",draft:"Le GM IA gère la draft (mode Coach).",
         trade:"Le GM IA gère les échanges (mode Coach)."}};
/* mode Carrière : les écrans du GM restent en lecture seule tant que l'échelon ne donne pas ses pouvoirs */
function careerReadonly(t){
  if(!CAREER||!CAREER.enabled)return "";
  const has=id=>CAREER.powers.some(p=>p.id===id);
  if(has("gm_all"))return "";
  const gm={roster:"Le GM de votre équipe gère l'effectif (mode Carrière).",resign:"Le GM gère les re-signatures (mode Carrière).",fa:"Le GM gère la free agency (mode Carrière).",
            draft:"Le GM gère la draft (mode Carrière).",trade:"Le GM gère les échanges (mode Carrière)."};
  if(gm[t])return gm[t];
  if(t==="staff"&&!has("staff_offense")&&!has("staff_defense")&&!has("staff_all"))return "Le staff est géré par le head coach et le GM (mode Carrière) : vous gagnerez la main sur le staff de votre côté du ballon en montant d'échelon.";
  if(["locker"].includes(t)&&!has("coach_all"))return "Le head coach gère le vestiaire (mode Carrière).";
  return "";
}
const roMessage=t=>modeOf()==="career"?careerReadonly(t):(((READONLY[modeOf()]||{})[t])||"");
function defaultTab(ph){return {setup:"setup",coach_hiring:"staff",resign:"resign",free_agency:"fa",draft:"draft",preseason:"preseason",season:"season",season_done:"season"}[ph]||"roster"}
/* menu latéral : les 10 écrans regroupés en 4 rubriques ; la rubrique de la phase en cours est signalée */
const NAV_GROUPS=[["Équipe","🏈",["career","roster","depth","locker","staff"]],["Marché","💼",["resign","fa","trade"]],["Draft","🎓",["prospects","draft"]],["Playbook","📖",["playbook"]],["Semaine","📅",["preseason","season","scouting"]],["Ligue","🏆",["news","stats","teams"]]];
const NAV_ICON={news:"📰",preseason:"🏕️",career:"🧭",roster:"👥",depth:"📋",locker:"🤝",staff:"🧢",resign:"✍️",fa:"🔎",draft:"🎓",trade:"🔁",season:"🗓️",scouting:"🔭",stats:"📊",teams:"🏟️",playbook:"📖",prospects:"🔍"};
const NAV_BADGE={};
function renderNav(){
  const tabs=tabsFor(S.phase), nav=$("#nav");
  document.body.classList.toggle("nonav",tabs.length<2);
  if(tabs.length<2){nav.innerHTML="";return}
  const cur=defaultTab(S.phase);
  nav.innerHTML=NAV_GROUPS.map(([g,ic,ts])=>`<div class="ng"><div class="ngt">${ic} ${g}</div>`+ts.filter(t=>tabs.includes(t)).map(t=>
    `<button data-tab="${t}" class="${t===tab?"on":""}" onclick="go('${t}')"><span class="ni">${NAV_ICON[t]}</span>${TABNAME[t]}${NAV_BADGE[t]?`<span class="badge">${NAV_BADGE[t]}</span>`:""}${t===cur?'<i class="now" title="Étape en cours"></i>':""}</button>`).join("")+`</div>`).join("")+`<div class="ng foot"><button onclick="goHome()" title="Retour à l'accueil pour recommencer une partie"><span class="ni">⌂</span>Accueil</button><button onclick="showPresets()"><span class="ni">💾</span>Sauvegardes</button></div>`;
}
const TABNAME={news:"Actualités",preseason:"Pré-saison",career:"Carrière",setup:"Choisir une équipe",roster:"Effectif",depth:"Composition",locker:"Team Chemistry",resign:"Re-signatures",fa:"Agents libres",draft:"Draft",trade:"Échanges",staff:"Staff",season:"Saison",scouting:"Scouting",stats:"Stats",teams:"Équipes",playbook:"Mon playbook",prospects:"Prospects"};

/* couleurs de l'équipe : l'accent de l'interface prend la couleur de l'équipe (éclaircie si elle est trop sombre pour le thème) */
function teamAccent(colors){
  const root=document.documentElement.style;
  if(!colors){["--accent","--glow","--accent-ink"].forEach(v=>root.removeProperty(v));return}
  const rgb=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)), lum=c=>(0.2126*c[0]+0.7152*c[1]+0.0722*c[2])/255;
  let c=[colors.secondary,colors.primary].filter(x=>/^#[0-9a-f]{6}$/i.test(x||"")).map(rgb).sort((a,b)=>lum(b)-lum(a))[0];
  if(!c){root.removeProperty("--accent");return}
  while(lum(c)<0.38)c=c.map(v=>Math.round(v+(255-v)*0.18));                  // trop sombre sur le fond : on l'éclaircit
  const hex=`rgb(${c.join(",")})`;
  root.setProperty("--accent",hex);root.setProperty("--accent-ink",lum(c)>0.6?"#0a0e14":"#fff");root.setProperty("--glow",`0 0 0 1px rgba(${c.join(",")},.35),0 6px 24px rgba(${c.join(",")},.12)`);
}
function render(){
  const o=S.overview, ph=S.phase;
  teamAccent(ph==="setup"?null:o.colors);
  if(S.server)$("#srv").textContent=`Serveur démarré à ${S.server.started} · port ${S.server.port} · processus ${S.server.pid} · ${S.server.folder}`;
  $("#hdr").innerHTML= ph==="setup" ? `<h1>Draft GM</h1><span class="muted">Choisissez une équipe pour commencer</span><button class="btn" style="margin-left:auto" onclick="showPresets()">Presets</button>` :
   `<h1>Draft GM</h1><div class="hl"><span class="team">${esc(S.team)}</span><span class="muted">Saison ${S.year}</span></div>
    <span class="chip" title="${modeOf()!=="coach"&&o.user_gm?esc("Mode de jeu. Votre GM : la négociation baisse les salaires que vous payez ("+o.user_gm.negotiation+"), les échanges réduisent les exigences des équipes adverses ("+o.user_gm.trading+"). Il progresse chaque saison."):"Mode de jeu"}">${esc(MODE_LABEL[modeOf()])}</span><span class="chip ${o.trade_window&&o.trade_window.open?"good":"muted"}" title="${esc(o.trade_window?o.trade_window.detail:"")}">${esc(o.trade_window?o.trade_window.label:"")}</span>
    <div class="stepper">${PHASES.map(([k,n])=>{const i=PHASES.findIndex(p=>p[0]===ph),j=PHASES.findIndex(p=>p[0]===k);return `<span class="step ${k===ph?"on":j<i?"done":""}">${n}</span>`}).join("")}</div>
    <div class="cap" title="${money(o.committed)} engagés / plafond ${money(o.cap)}${o.cap_carry>0?` (dont ${money(o.cap_carry)} reportés)`:""}${ph==="resign"?" (hors contrats expirants)":""}"><div class="row" style="justify-content:space-between"><span>Marge <b class="${o.cap_space<0?"bad":""}">${money(o.cap_space)}</b></span><span class="muted">${o.roster_size} joueurs</span></div>
    <div class="capbar"><i style="width:${Math.min(100,Math.max(0,o.committed/o.cap*100))}%"></i></div></div>
    <button class="btn primary nextbtn" onclick="nextStep()" title="Passe à l'étape suivante du jeu"><span class="nb1">SUIVANT ▶</span><small id="nextsub">${esc(nextSubLabel(ph))}</small></button>`;
  updateNextSub();
  renderNeeds();
  renderNav();
  go(tab,true);
  checkOffers();
}
function go(t,keep){tab=t;if(!keep)render2();else render2()}
function render2(){
  if(S.job&&S.job.running)return;
  if(S.phase!=="setup")renderNeeds();
  if(tab!=="draft")stopDraftTimer();
  $("#nav").querySelectorAll("button").forEach(b=>b.classList.toggle("on",b.dataset.tab===tab));
  const msg=S.phase==="setup"?"":roMessage(tab), main=$("#main");
  main.classList.toggle("ro",!!msg);main.dataset.ro=msg?"Lecture seule — "+msg:"";
  ({setup:vSetup,roster:vRoster,depth:vDepth,locker:vLocker,resign:vResign,fa:vFA,draft:vDraft,trade:vTrade,staff:vStaff,season:vSeason,scouting:vScouting,stats:vStats,teams:vTeams,playbook:vPlaybook,prospects:vProspects,career:vCareer,preseason:vPreseason,news:vNews}[tab])();
}

/* ---------- besoins de l'équipe ---------- */
const NEED_CLASS={"Heavy Need":"heavy","Need":"need","No Need":"","Filled":"filled","No Room":"noroom"};
const NEED_FR={"Heavy Need":"Urgent","Need":"Besoin","No Need":"OK","Filled":"Comblé","No Room":"Complet"};
const NEEDS_TABS=["roster","depth","resign","fa","draft","trade","prospects"];   // les besoins par poste ne s'affichent que là où ils servent
function renderNeeds(){
  const box=$("#needs");
  if(!S.needs||S.phase==="setup"||!NEEDS_TABS.includes(tab)){box.hidden=true;return}
  box.hidden=false;
  box.innerHTML=`<span class="muted">Besoins :</span>`+POS.map(p=>{const n=S.needs[p];
    return `<span class="nd ${NEED_CLASS[n.need]}" title="${p} : ${NEED_FR[n.need]} — ${n.count} joueur(s) (min ${n.minimum}, max ${n.maximum})${n.best.length?" · titulaires : "+n.best.join(", "):""}"><b>${p}</b> ${NEED_FR[n.need]} <span class="muted">${n.count}</span></span>`}).join("");
}
const needDot=p=>{const n=S.needs&&S.needs[p];return n&&(n.need==="Heavy Need"||n.need==="Need")?` <span class="${n.need==="Heavy Need"?"bad":"warn"}" title="${NEED_FR[n.need]} à ce poste" style="font-size:10px">●</span>`:""};

/* ---------- utilitaires de tableau ---------- */
function table(cols,rows,id){
  const k=sortKey[id];
  if(k){rows=[...rows].sort((a,b)=>{const x=a[k.c],y=b[k.c];const r=(x==null)-(y==null)||(typeof x==="string"?x.localeCompare(y):x-y);return k.d*r})}
  return `<div class="tablewrap"><table><thead><tr>${cols.map(c=>`<th class="${c.num?"num":""}" onclick="sortBy('${id}','${c.k||""}')">${c.h}${k&&k.c===c.k?(k.d>0?" ▲":" ▼"):""}</th>`).join("")}</tr></thead>
  <tbody>${rows.map(r=>`<tr>${cols.map(c=>`<td class="${c.num?"num":""}">${c.f?c.f(r):esc(r[c.k])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
function sortBy(id,c){if(!c)return;const k=sortKey[id];sortKey[id]={c,d:k&&k.c===c?-k.d:-1};render2()}
const nameLink=r=>`<a class="pl" onclick="showPlayer('${r.player_id}')">${esc(r.name||r.Player)}</a>`;
const posTag=p=>`<span class="pos">${esc(p)}</span>${needDot(p)}`;


/* ---------- bouton « Suivant » : fait avancer l'étape en cours (mêmes actions que les boutons de chaque écran) ---------- */
function nextSubLabel(ph){
  return {coach_hiring:"Re-signatures",resign:"Free agency",free_agency:"Draft",draft:"Pré-saison",preseason:"Étape suivante de la pré-saison",
          season:"…",season_done:"Intersaison "+(S.year+1)}[ph]||"";
}
/* en saison, la prochaine étape dépend du jour de la semaine */
async function updateNextSub(){
  if(S.phase!=="season")return;
  try{
    const wd=await api("/api/week_days"), el=$("#nextsub"); if(!el||S.phase!=="season")return;
    if(wd.bye||!wd.game){el.textContent="Semaine de repos / playoffs";return}
    const i=wd.days.findIndex(d=>d.state==="current"), nx=wd.days[i+1];
    el.textContent=nx?(nx.id==="sun"?(wd.can_coach?"Dimanche : match en direct":"Dimanche : match"):nx.label+" : "+nx.role):(wd.can_coach?"Match en direct":"Simuler le match");
  }catch(e){}
}
async function nextStep(){
  const ph=S.phase;
  try{
    if(ph==="coach_hiring")return coachRound();
    if(ph==="resign")return finishResign();
    if(ph==="free_agency")return calNext();
    if(ph==="draft"){const d=await api("/api/draft");if(d.finished)return finishDraft();go("draft");return toast("La draft est en cours : choisissez, ou simulez la suite depuis l'écran Draft.")}
    if(ph==="preseason"){const p=await api("/api/preseason");if(p.finished)return startSeason();return preseasonAdvance()}
    if(ph==="season"){const wd=await api("/api/week_days");
      if(!wd.bye&&wd.game){
        if(wd.day!=="sun"){await api("/api/week_advance",{});tab="season";renderNav();await vSeason();return updateNextSub()}
        if(wd.can_coach){tab="season";renderNav();return startLive()}      // dimanche : le match se joue en direct (il n'est pas simulé)
        return simWeeks(1)}                                               // mode GM : le coach IA joue le match
      const s=await api("/api/season");return s.regular_done?simPlayoffs():simWeeks(1)}
    if(ph==="season_done")return nextYear();
  }catch(e){toast(e.message,true)}
}

/* sous-onglets d'un écran trop long : les panneaux (.sub) restent dans la page, un seul est affiché ; l'onglet choisi est mémorisé par écran */
const SUBS={};
function subNav(scope,items){return `<div class="subnav">${items.map(([k,n,count])=>`<button data-sub="${k}" onclick="setSub('${scope}','${k}')">${n}${count?` <span class="badge">${count}</span>`:""}</button>`).join("")}</div>`}
function setSub(scope,k){
  if(!document.querySelector('.sub[data-sub="'+k+'"]')){const f=document.querySelector(".sub");k=f?f.dataset.sub:k}
  SUBS[scope]=k;
  document.querySelectorAll(".sub").forEach(e=>e.classList.toggle("on",e.dataset.sub===k));
  document.querySelectorAll(".subnav button[data-sub]").forEach(b=>b.classList.toggle("on",b.dataset.sub===k));
}

/* ---------- alerte « offre reçue » : à chaque nouvelle fenêtre d'échanges, on regarde si des équipes vous proposent quelque chose ---------- */
let offersCheckedKey=null, offersSeenKey=null;
const offersWindowKey=()=>{const w=S.overview&&S.overview.trade_window;return w&&w.open?`${S.year}|${S.phase}|${w.label}|${S.team}`:null};
async function checkOffers(){
  const key=offersWindowKey();
  if(!key||S.phase==="setup"||modeOf()==="coach"||(modeOf()==="career"&&!(CAREER&&CAREER.powers.some(p=>p.id==="gm_all")))||(S.job&&S.job.running)){if(!key){NAV_BADGE.trade=0;hideOfferAlert()}return}
  if(key===offersCheckedKey)return;
  offersCheckedKey=key;
  try{
    const o=await api("/api/offers"); if(offersWindowKey()!==key)return;
    if(typeof TR!=="undefined")TR.offers=o;
    const n=offersCount(o);
    if(n>0&&offersSeenKey!==key){NAV_BADGE.trade=n;renderNav();showOfferAlert(n)}else{NAV_BADGE.trade=0;renderNav()}
  }catch(e){}
}
function showOfferAlert(n){
  let b=document.getElementById("offerAlert");
  if(!b){b=document.createElement("div");b.id="offerAlert";document.body.appendChild(b)}
  b.innerHTML=`<span class="oa-ico">📩</span><div><b>${n} offre${n>1?"s":""} d'échange reçue${n>1?"s":""}</b><br><small>Des équipes vous proposent un échange</small></div>
    <button class="btn primary" onclick="openOffers()">Voir</button><button class="btn" onclick="markOffersSeen()" title="Ignorer">✕</button>`;
  b.style.display="flex";
}
function hideOfferAlert(){const b=document.getElementById("offerAlert");if(b)b.style.display="none"}
function markOffersSeen(){offersSeenKey=offersWindowKey();NAV_BADGE.trade=0;hideOfferAlert();if(S&&S.phase!=="setup")renderNav()}
function openOffers(){SUBS.trade="offers";markOffersSeen();go("trade")}

const moraleTag=m=>m==null?"":`<span title="Moral ${m}" style="color:${m>=65?"var(--good)":m>=45?"var(--warn)":"var(--bad)"}">${m>=65?"😀":m>=45?"😐":"😟"} ${m}</span>`;
