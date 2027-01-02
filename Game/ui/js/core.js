const PHASES=[["coach_hiring","Coach(es)"],["resign","Re-signings"],["free_agency","Free agency"],["draft","Draft"],["camps","Camps"],["preseason","Preseason"],["season","Season"],["season_done","Results"]];
const POS=["QB","RB","FB","WR","TE","OL","DL","LB","CB","S","K","P"];
let S=null, tab=null, lastPhase=null, cache={}, sortKey={}, jobTimer=null;

const $=s=>document.querySelector(s);
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const money=v=>v==null?"–":(v/1e6).toFixed(2)+" M$";
const num=(v,d=1)=>v==null?"–":Number(v).toFixed(d);
/* notes en couleur : vert foncé au-dessus de 90, de moins en moins vert jusqu'au rouge vers 65 */
function gradeColor(v){if(v>=90)return "hsl(142 80% 21%)";const t=Math.max(0,Math.min(1,(v-65)/25));return `hsl(${Math.round(t*118)} 68% ${38-Math.round(t*6)}%)`}
const gr=(v,d=1)=>v==null||v===""?"–":Number(v)>=99.95?`<span class="gr" title="${num(v,d)} (off the 0-99 scale)" style="background:${gradeColor(Number(v))}">99+</span>`:`<span class="gr" style="background:${gradeColor(Number(v))}">${num(v,d)}</span>`;   // une note au-delà de 99 s'affiche « 99+ » (valeur exacte au survol)
/* tag « troublemaker » (3 niveaux, Game/conduct.py) */
const CHAR_TXT={1:["Minor","Indisciplined: tardiness, locker room fights, speeding. Fines, rare suspension (1 game)."],
  2:["Moderate","Repeat offender: DUI, substances, off-field fights. Suspensions of 2 to 4 games."],
  3:["Major","Criminal risk: violence, weapons, arrests. Suspensions of 4 to 17 games, or even indefinite."]};
/* ce que tout le monde sait d'un joueur : blessure, suspension, incidents publics, caractère déjà appris */
const flagTags=f=>!f?"":[f.injured_weeks>0?`<span class="bad" title="Still Out ${f.injured_weeks} Week(s)">🩹 ${f.injured_weeks} wk</span>`:"",
  f.suspended_weeks>0?`<span class="bad" title="Still suspended ${f.suspended_weeks} game(s)">⛔ ${f.suspended_weeks} m.</span>`:"",
  f.incidents>0?`<span class="warn" title="${f.incidents} incident(s) in his public record since joining the league">⚠ ${f.incidents} incident${f.incidents>1?"s":""}</span>`:"",
  f.character>0?charTag(f.character):""].filter(Boolean).join(" ");
/* note d'un joueur : lettre si c'est un rookie encore peu connu (Game/rookie_reveal.py), sinon la note */
const grL=(r,k)=>r[k]==null&&r.letter?letterTag(/pot/i.test(k)?r.pot_letter:r.letter):gr(r[k]);
const charTag=l=>l>0?`<span class="ctag l${l}" title="${esc(CHAR_TXT[l][1])}">⚠ ${CHAR_TXT[l][0]}</span>`:"";
/* tags de gravité d'un événement du dossier d'un prospect (blessure ou incident) : 1 Minor, 2 Moderate, 3 Major */
const SEV_TXT=["","Minor","Moderate","Major"];
const sevTag=(kind,sev,title)=>sev>0?`<span class="ctag l${sev}" title="${esc(title||"")}">${kind==="inj"?"🩹":"⚠"} ${SEV_TXT[sev]}</span>`:"";
const STANCE_TXT={Trouble_Averse:"Trouble Averse",Neutral:"Neutral",Troublemaker_Risk_Taker:"Troublemaker Risk-Taker"};
/* palier de connaissance d'un prospect (1 à 5) */
const TIER_TXT=["","Overall Grade","Overall Potential","Initial estimate","Refined estimate","Hidden Attributes"];
const tierDots=t=>`<span class="tier" title="Tier ${t}/5: ${TIER_TXT[t]}">${[1,2,3,4,5].map(i=>`<i class="${i<=t?"on":""}"></i>`).join("")}</span>`;
/* lettre d'un prospect jamais scouté (A+ à D), même palette */
const LETTER_VAL={"A+":93,"A":89,"A-":85,"B+":81,"B":77,"B-":73,"C+":70,"C":67,"C-":65,"D":61};
const letterTag=l=>l?`<span class="gr letter" style="background:${gradeColor(LETTER_VAL[l]||60)}" title="Overall evaluation, potentially inaccurate (scouting tier 1 or 2)">${esc(l)}</span>`:"–";
/* note de coach / scout / physio : lettre (A+ à D) par rapport à ceux qui font le même métier dans la ligue (Game/coach_grades.py) ; la valeur exacte reste dans l'infobulle */
const COACH_LETTERS=[[90,"A+"],[85,"A"],[80,"A-"],[75,"B+"],[70,"B"],[65,"B-"],[60,"C+"],[55,"C"],[50,"C-"],[0,"D"]];
const coachLetter=v=>(COACH_LETTERS.find(([m])=>v>=m)||[0,"D"])[1];
const cl=(v,tip,l)=>{l=l||coachLetter(v);return `<span class="gr letter" style="background:${gradeColor(LETTER_VAL[l]||60)}" title="${tip!=null?esc(String(tip)):Math.round(v)}">${l}</span>`};
/* confirmation dans l'interface (remplace confirm() du navigateur) : Entrée valide, Échap annule */
function uiConfirm(msg,{ok="Confirm",cancel="Cancel"}={}){
  return new Promise(resolve=>{
    let box=document.getElementById("confirmBox");
    if(!box){box=document.createElement("div");box.id="confirmBox";box.setAttribute("role","alertdialog");box.setAttribute("aria-modal","true");document.body.appendChild(box)}
    const parts=String(msg).split("\n\n");
    box.innerHTML=`<div class="box"><p class="cq">${esc(parts[0])}</p>${parts.slice(1).map(p=>`<p class="muted">${esc(p)}</p>`).join("")}
      <div class="row" style="justify-content:flex-end;gap:8px;margin-top:14px"><button class="btn" data-a="0">${esc(cancel)}</button><button class="btn primary" data-a="1">${esc(ok)}</button></div></div>`;
    box.style.display="flex";
    const done=v=>{box.style.display="none";document.removeEventListener("keydown",key,true);resolve(v)};
    const key=e=>{if(e.key==="Escape"){e.preventDefault();done(false)}else if(e.key==="Enter"){e.preventDefault();done(true)}};
    document.addEventListener("keydown",key,true);
    box.onclick=e=>{const a=e.target.closest("[data-a]");if(a)done(a.dataset.a==="1");else if(e.target===box)done(false)};
    box.querySelector('[data-a="1"]').focus();
  });
}
function toast(m,bad){const t=$("#toast");t.textContent=m;t.style.background=bad?"var(--bad)":"var(--ink)";t.style.color=bad?"#fff":"var(--bg)";t.style.display="block";clearTimeout(t._t);t._t=setTimeout(()=>t.style.display="none",3800)}

async function api(path,body){
  const opt=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)};
  const r=await fetch(path,opt); const j=await r.json();
  if(!r.ok) throw new Error(j.error||"Error");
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
  if(!tab||(!tabsFor(ph).includes(tab)&&!(tab==="pbcreate"&&ph!=="setup"&&lastPhase===ph))||lastPhase!==ph) tab=defaultTab(ph);
  if(CAREER&&CAREER.start_choice&&!window._startChoice&&tabsFor(ph).includes("career")){tab="career";window._startChoice=true}      // départ sur offres : on arrive sur le choix du club
  if(window._landing&&ph!=="setup"&&!S.job.running){if(tabsFor(ph).includes(window._landing))tab=window._landing;window._landing=null}
  const wanted=new URLSearchParams(location.search).get("tab");           // ex. http://localhost:8765/?tab=depth
  if(wanted&&!window._tabInit&&tabsFor(ph).includes(wanted)){tab=wanted;window._tabInit=true}
  lastPhase=ph;
  render();
}
const modeOf=()=>(S.overview&&S.overview.mode)||"gm_coach";
const MODE_LABEL={gm:"GM",coach:"Coach",gm_coach:"God Mode",career:"Career"};
let CAREER=null;                       // mode Carrière : niveau, pouvoirs, réputation (/api/career)
function tabsFor(ph){const hide=(S.overview&&S.overview.hidden_tabs)||[];return tabsAll(ph).filter(t=>!hide.includes(t))}
function tabsAll(ph){
  if(ph==="setup")return["setup","schemes"];
  const all=["profile","roster","depth","locker","staff","resign","fa","prospects","draft","trade","playbook","customize","pbimport","season","scouting","news","rankings","stories","honors","stats","teams"];
  if(ph==="preseason")all.unshift("preseason");
  if(ph==="preseason"||ph==="season")all.splice(all.indexOf("season")+1,0,"daycal");          // calendrier jour par jour : du camp à la fin de la saison régulière
  if(modeOf()==="coach")return all.filter(t=>!["resign","fa","prospects","draft","trade"].includes(t));      // mode Coach : vous recrutez votre staff ; le GM IA tient re-signatures, free agency, draft et échanges (l'effectif reste consultable)
  if(modeOf()==="gm")return all.filter(t=>!["depth","locker","scouting","customize","pbimport"].includes(t));      // mode GM : le coach IA tient composition, vestiaire et préparation des matchs ; le playbook reste consultable (mentalité et schémas de votre staff)
  return modeOf()==="career"?["career",...all]:all;
}
/* écrans en lecture seule : les parties que l'IA gère pour vous restent consultables mais sans actions */
const READONLY={gm:{depth:"Your team's AI coach will set the depth chart (GM mode).",playbook:"Your AI coach runs the playbook (GM mode): this is his identity and what he asks of your roster."},
  coach:{roster:"The AI GM manages the roster (Coach mode): you can make requests below.",resign:"AI GM manages re-signings (Coach mode).",fa:"AI GM handles free agency (Coach mode).",draft:"AI GM manages draft (Coach mode).",
         trade:"AI GM handles trades (Coach mode)."}};
/* mode Carrière : les écrans du GM restent en lecture seule tant que l'échelon ne donne pas ses pouvoirs */
function careerReadonly(t){
  if(!CAREER||!CAREER.enabled)return "";
  const has=id=>CAREER.powers.some(p=>p.id===id);
  if(has("gm_all"))return "";
  const gm={roster:"Your team's GM manages the roster (Career Mode).",resign:"GM manages re-signings (Career mode).",fa:"GM handles free agency (Career mode).",
            draft:"GM manages draft (Career mode).",trade:"GM handles trades (Career mode)."};
  if(gm[t])return gm[t];
  if(t==="staff"&&!has("staff_offense")&&!has("staff_defense")&&!has("staff_all"))return "The staff is managed by the head coach and the GM (Career mode): you will gain control of the staff on your side of the ball by leveling up.";
  if(["locker"].includes(t)&&!has("coach_all"))return "The head coach manages the locker room (Career mode).";
  return "";
}
/* tâches confiées au staff (Game/versions.py) : l'écran reste consultable */
const HANDED={depth:["depth","Your assistants set the depth chart."],resign:["contracts","Your AI GM handles the re-signings."],fa:["free_agency","Your AI GM handles free agency."],draft:["draft","Your AI GM drafts for you."]};
function handedMessage(t){const h=HANDED[t];if(!h||!isOut(h[0])||t==="fa"&&S.phase!=="free_agency")return"";return h[1]+" Take it back in My Profile, under Game version."}
const roMessage=t=>(modeOf()==="career"?careerReadonly(t):(((READONLY[modeOf()]||{})[t])||""))||handedMessage(t);
function defaultTab(ph){const d=defaultTab0(ph);return tabsFor(ph).includes(d)?d:"roster"}
function defaultTab0(ph){return {setup:"setup",coach_hiring:"staff",resign:"resign",free_agency:"fa",draft:"draft",preseason:"preseason",season:"season",season_done:"season"}[ph]||"roster"}
/* menu latéral : les 10 écrans regroupés en 4 rubriques ; la rubrique de la phase en cours est signalée */
const NAV_GROUPS=[["Start","🆕",["setup"]],["Team","🏈",["career","profile","roster","depth","locker","staff"]],["Market","💼",["resign","fa","trade"]],["Draft","🎓",["prospects","draft"]],["Playbook","📖",["playbook","customize","pbimport","schemes"]],["Week","📅",["preseason","season","daycal","scouting"]],["League","🏆",["news","rankings","stories","honors","stats","teams"]]];
const NAV_ICON={news:"📰",rankings:"📈",stories:"🕯️",honors:"🏛️",preseason:"🏕️",career:"🧭",profile:"🪪",roster:"👥",depth:"📋",locker:"🤝",staff:"🧢",resign:"✍️",fa:"🔎",draft:"🎓",trade:"🔁",season:"🗓️",daycal:"📆",scouting:"🔭",stats:"📊",teams:"🏟️",playbook:"📖",customize:"✏️",pbimport:"📥",schemes:"🧠",setup:"🆕",prospects:"🔍"};
const NAV_BADGE={};
function renderNav(){
  const tabs=tabsFor(S.phase), nav=$("#nav");
  document.body.classList.toggle("nonav",tabs.length<2);document.body.classList.toggle("no-mastery",modOff("playbook_learning"));
  if(tabs.length<2){nav.innerHTML="";return}
  const cur=defaultTab(S.phase);
  nav.innerHTML=NAV_GROUPS.map(([g,ic,ts])=>`<div class="ng"><div class="ngt">${ic} ${g}</div>`+ts.filter(t=>tabs.includes(t)).map(t=>
    `<button data-tab="${t}" class="${t===tab?"on":""}" ${t===tab?'aria-current="page"':""} onclick="go('${t}')"><span class="ni">${NAV_ICON[t]}</span>${TABNAME[t]}${NAV_BADGE[t]?`<span class="badge">${NAV_BADGE[t]}</span>`:""}${t===cur?'<i class="now" title="Step in progress"></i>':""}</button>`).join("")+`</div>`).join("")+(S.phase==="setup"?"":`<div class="ng foot"><button onclick="goHome()" title="Return to main menu to start a new game"><span class="ni">⌂</span>Home</button><button onclick="showPresets()"><span class="ni">💾</span>Saves</button></div>`);
}
/* module coupé dans cette partie (versions Light et Custom, Game/versions.py) : ses chiffres et ses écrans disparaissent */
const modOff=k=>((S&&S.overview||{}).off||[]).includes(k);
const TABNAME={news:"News",rankings:"Power Rankings",stories:"Stories",honors:"Halls of Fame",preseason:"Preseason",career:"Career",profile:"My Profile",setup:"Select team",roster:"Roster",depth:"Depth chart",locker:"Team Chemistry",resign:"Re-signings",fa:"Free Agents",draft:"Draft",trade:"Trades",staff:"Staff",season:"Season",daycal:"Training calendar",scouting:"Scouting",stats:"Stats",teams:"Teams",playbook:"My playbook",customize:"Customize playbook",pbimport:"Import playbook",schemes:"System previews",prospects:"Prospects"};

/* couleurs de l'équipe : l'accent de l'interface prend la couleur de l'équipe (éclaircie si elle est trop sombre pour le thème) */
function teamAccent(colors){
  const root=document.documentElement.style;
  if(!colors){["--accent","--glow","--accent-ink"].forEach(v=>root.removeProperty(v));return}
  const rgb=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)), lum=c=>(0.2126*c[0]+0.7152*c[1]+0.0722*c[2])/255;
  let c=[colors.secondary,colors.primary].filter(x=>/^#[0-9a-f]{6}$/i.test(x||"")).map(rgb).sort((a,b)=>lum(b)-lum(a))[0];
  if(!c){root.removeProperty("--accent");return}
  while(lum(c)<0.38)c=c.map(v=>Math.round(v+(255-v)*0.18));                  // trop sombre sur le fond : on l'éclaircit
  const hex=`rgb(${c.join(",")})`;
  const t=/^#[0-9a-f]{6}$/i.test(colors.primary||"")?colors.primary:"#1b2430";root.setProperty("--team",t);root.setProperty("--team-ink",lum(rgb(t))>0.6?"#0a0e14":"#fff");      // en-tête de la play calling sheet
  root.setProperty("--accent",hex);root.setProperty("--accent-ink",lum(c)>0.6?"#0a0e14":"#fff");root.setProperty("--glow",`0 0 0 1px rgba(${c.join(",")},.35),0 6px 24px rgba(${c.join(",")},.12)`);
}
function render(){
  const o=S.overview, ph=S.phase;
  teamAccent(ph==="setup"?null:o.colors);
  document.title=ph==="setup"?"Draft GM":`${S.team} · Draft GM`;
  if(S.server&&/[?&]debug\b/.test(location.search))$("#srv").textContent=`Server started at ${S.server.started} · port ${S.server.port} · process ${S.server.pid} · ${S.server.folder}`;
  $("#hdr").innerHTML= ph==="setup" ? `<h1>Draft GM</h1><span class="muted">Choose a team to start</span><button class="btn ml-auto" onclick="showPresets()">Presets</button>` :
   `<h1>Draft GM</h1><div class="hl"><span class="team">${esc(S.team)}</span><span class="muted">Season ${S.year}</span>${o.unemployed?`<span class="chip bad" title="You have no job: the AI runs this club. Take an offer to manage a team again.">Unemployed</span>`:""}</div>
    <span class="chip" title="${modeOf()!=="coach"&&o.user_gm?esc("Play mode. Your GM: negotiation lowers the salaries you pay ("+o.user_gm.negotiation+"), trades reduce the requirements of opposing teams ("+o.user_gm.trading+"). He improves every season."):"Game Mode"}">${esc(MODE_LABEL[modeOf()])}</span><span class="chip ${o.trade_window&&o.trade_window.open?"good":"muted"}" title="${esc(o.trade_window?o.trade_window.detail:"")}">${esc(o.trade_window?o.trade_window.label:"")}</span>
    <div class="stepper">${PHASES.map(([k,n])=>{const cur=ph==="preseason"&&o.camps_stage?"camps":ph;const i=PHASES.findIndex(p=>p[0]===cur),j=PHASES.findIndex(p=>p[0]===k);return `<span class="step ${k===cur?"on":j<i?"done":""}">${n}</span>`}).join("")}</div>
    <div class="cap" title="${money(o.committed)} committed / cap ${money(o.cap)}${o.cap_carry>0?` (incl. ${money(o.cap_carry)} postponed)`:""}${ph==="resign"?" (excluding expiring contracts)":""}"><div class="row jsb"><span>Cap space <b class="${o.cap_space<0?"bad":""}">${money(o.cap_space)}</b></span><span class="muted">${o.roster_size} players</span></div>
    <div class="capbar"><i style="width:${Math.min(100,Math.max(0,o.committed/o.cap*100))}%"></i></div></div>
    <button class="btn" onclick="simToOpen()" title="Simulate up to a chosen moment (any phase); your AI GM decides in between">⏩ Sim to…</button>
    <button class="btn primary nextbtn" onclick="nextStep()" title="Proceed to the next game stage"><span class="nb1">NEXT ▶</span><small id="nextsub">${esc(nextSubLabel(ph))}</small></button>`;
  updateNextSub();
  renderNeeds();
  renderNav();
  go(tab,true);
  checkOffers();
  honorsCheck().then(momentsCheck);
  profileBadge();
}
function go(t,keep){tab=t;if(!keep)render2();else render2()}
function render2(){
  if(S.job&&S.job.running)return;
  if(S.phase!=="setup")renderNeeds();
  if(tab!=="draft")stopDraftTimer();
  $("#nav").querySelectorAll("button").forEach(b=>{b.classList.toggle("on",b.dataset.tab===tab);if(b.dataset.tab){if(b.dataset.tab===tab)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current")}});
  const msg=S.phase==="setup"?"":roMessage(tab), main=$("#main");
  main.classList.toggle("ro",!!msg);main.dataset.ro=msg?"Read-only — "+msg:"";
  ({setup:vSetup,stories:vStories,roster:vRoster,depth:vDepth,locker:vLocker,resign:vResign,fa:vFA,draft:vDraft,trade:vTrade,staff:vStaff,season:vSeason,daycal:vDayCal,scouting:vScouting,stats:vStats,teams:vTeams,playbook:vPlaybook,pbcreate:vPbCreate,customize:vCustomize,pbimport:vPbImport,schemes:vSchemes,prospects:vProspects,career:vCareer,profile:vProfile,preseason:vPreseason,news:vNews,rankings:vRankings,honors:vHonors}[tab])();
  pbcBanner();
  if(typeof tutArrive==="function")tutArrive(tab);            // tutoriel de l'écran, proposé à la première visite
}

/* ---------- besoins de l'équipe ---------- */
const NEED_CLASS={"Heavy Need":"heavy","Need":"need","No Need":"","Filled":"filled","No Room":"noroom"};
const NEED_FR={"Heavy Need":"Urgent","Need":"Need","No Need":"OK","Filled":"Met","No Room":"Complete"};
const NEEDS_TABS=["roster","depth","resign","fa","draft","trade","prospects"];   // les besoins par poste ne s'affichent que là où ils servent
function renderNeeds(){
  const box=$("#needs");
  if(!S.needs||S.phase==="setup"||!NEEDS_TABS.includes(tab)){box.hidden=true;return}
  box.hidden=false;
  box.innerHTML=`<span class="muted">Needs:</span>`+POS.map(p=>{const n=S.needs[p];
    return `<span class="nd ${NEED_CLASS[n.need]}" title="${p}: ${NEED_FR[n.need]} — ${n.count} player(s) (min ${n.minimum}, max ${n.maximum})${n.best.length?" · starters: "+n.best.join(", "):""}"><b>${p}</b> ${NEED_FR[n.need]} <span class="muted">${n.count}</span></span>`}).join("");
}
const needDot=p=>{const n=S.needs&&S.needs[p];return n&&(n.need==="Heavy Need"||n.need==="Need")?` <span class="${n.need==="Heavy Need"?"bad":"warn"}" title="${NEED_FR[n.need]} at this position" style="font-size:10px">●</span>`:""};

/* ---------- utilitaires de tableau ---------- */
function table(cols,rows,id){
  const k=sortKey[id];
  if(k){rows=[...rows].sort((a,b)=>{const x=a[k.c],y=b[k.c];const r=(x==null)-(y==null)||(typeof x==="string"?x.localeCompare(y):x-y);return k.d*r})}
  return `<div class="tablewrap"><table><thead><tr>${cols.map(c=>`<th class="${c.num?"num":""}" onclick="sortBy('${id}','${c.k||""}')">${c.h}${k&&k.c===c.k?(k.d>0?" ▲":" ▼"):""}</th>`).join("")}</tr></thead>
  <tbody>${rows.map(r=>`<tr${r&&r._mine?' class="mine"':""}>${cols.map(c=>`<td class="${c.num?"num":""}">${c.f?c.f(r):esc(r[c.k])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
function sortBy(id,c){if(!c)return;const k=sortKey[id];sortKey[id]={c,d:k&&k.c===c?-k.d:-1};render2()}
const nameLink=r=>`<a class="pl" ${r.nick?`title="“${esc(r.nick)}”" `:""}onclick="showPlayer('${r.player_id}')">${esc(r.name||r.Player)}</a>${r.rep?" "+repChip(r.rep):""}`;
/* réputation d'un joueur (Game/personas.py) : ce qu'on a observé de lui, jamais un trait caché */
const repChip=t=>`<span class="rep ${t.tone}" title="${esc(t.why+(t.year?` (${t.year})`:""))}">${esc(t.label)}</span>`;
const posTag=p=>`<span class="pos">${esc(p)}</span>${needDot(p)}`;


/* ---------- bouton « Suivant » : fait avancer l'étape en cours (mêmes actions que les boutons de chaque écran) ---------- */
/* écran pas encore ouvert dans la phase en cours : on dit quand il ouvre et on renvoie vers l'étape à jouer */
function phaseWaitCard(title,text){
  const d=defaultTab(S.phase);
  return `<div class="card"><h2 class="mt0">${esc(title)}</h2><p class="muted">${esc(text)}</p>
    ${d&&d!==tab?`<p><button class="btn primary" onclick="go('${d}')">Go to the current step: ${esc(TABNAME[d]||d)} →</button></p>`:""}</div>`;
}
function nextSubLabel(ph){
  return {coach_hiring:"Re-signings",resign:"Free agency",free_agency:"Draft",draft:"Rookie minicamp",preseason:"Next preseason stage",
          season:"…",season_done:"Offseason "+(S.year+1)}[ph]||"";
}
/* la prochaine étape dépend du tour du marché des coachs, du calendrier de l'intersaison, ou du jour de la semaine en saison */
async function updateNextSub(){
  if(S.overview.unemployed&&["coach_hiring","resign","free_agency","draft"].includes(S.phase)){const el=$("#nextsub");if(el)el.textContent="Simulate the offseason";return}
  if(S.phase==="coach_hiring"||S.phase==="free_agency"){
    try{const ph=S.phase,sub=t=>{const el=$("#nextsub");if(el&&t&&S.phase===ph)el.textContent=t};
      if(ph==="free_agency"){const c=((await api("/api/calendar")).steps||[]).find(x=>x.status==="current");return sub(c&&c.label)}
      const m=await api("/api/coach_market");sub(m.firing?"Open the coach market":m.open?`Coach market: round ${m.round} of ${m.rounds}`:"")}catch(e){}
    return}
  if(S.phase!=="season")return;
  try{
    const wd=await api("/api/week_days"), el=$("#nextsub"); if(!el||S.phase!=="season")return;
    if(wd.bye||!wd.game){el.textContent=wd.playoff_bye?"Wild card round (your bye)":wd.playoffs?"Playoffs":"Bye week";return}
    if(S.overview.quick_week){el.textContent=`${wd.game.at_home?"vs":"at"} ${wd.game.opponent}`;return}
    const i=wd.days.findIndex(d=>d.state==="current"), nx=wd.days[i+1];
    el.textContent=nx?(nx.id==="sun"?(wd.can_coach?"Sunday: live game":"Sunday: game"):nx.label+": "+nx.role):(wd.can_coach?"Live game":"Simulate game");
  }catch(e){}
}
async function nextStep(){
  const ph=S.phase;
  try{
    if(S.overview.unemployed&&["coach_hiring","resign","free_agency","draft"].includes(ph))return startJob("/api/sim_to",{target:"preseason"});     // sans poste : l'IA tient le club, vous regardez passer l'intersaison
    if((ph==="coach_hiring"&&isOut("staff_recruiting"))||(ph==="draft"&&isOut("draft")))return startJob("/api/delegated_run",{});     // étape confiée alors qu'elle était déjà ouverte
    if(ph==="coach_hiring"){const m=await api("/api/coach_market");
      if(m.firing){tab="staff";renderNav();return endFiring()}                                               // renvois d'abord : « Next » ouvre le marché
      return coachRound()}
    if(modeOf()==="coach"&&["resign","free_agency","draft"].includes(ph))return startJob("/api/sim_to",{target:"preseason"});     // mode Coach : cette partie de l'intersaison est au GM IA
    if(ph==="resign")return finishResign();
    if(ph==="free_agency")return calNext();
    if(ph==="draft"){const d=await api("/api/draft");if(d.finished)return finishDraft();go("draft");return toast("The draft is underway: choose, or simulate the rest from the Draft screen.")}
    if(ph==="preseason"){const p=await api("/api/preseason");if(p.finished)return startSeason();
      if(isOut("camps"))return startJob("/api/preseason_staff",{});                                            // camps confiés : tout se joue d'un coup
      if(p.live&&p.live.can&&!p.live.played){tab="preseason";renderNav();return startLive()}      // votre match de présaison se joue en direct
      return preseasonAdvance()}
    if(ph==="season"){const wd=await api("/api/week_days");
      if(wd.playoffs){const pb=await api("/api/pro_bowl");if(pb.open&&(pb.can_coach||pb.can_watch)){tab="season";renderNav();return startLive(true,"pro_bowl")}}      // semaine du Pro Bowl
      if(!wd.bye&&wd.game){
        if(S.overview.quick_week){tab="season";renderNav();return playOrSim()}                               // version légère : directement au match
        if(wd.day!=="sun"){await api("/api/week_advance",{});tab="season";renderNav();await vSeason();return updateNextSub()}
        if(wd.can_coach){tab="season";renderNav();return playOrSim()}      // dimanche : en direct, ou simulé par votre staff
        return wd.playoffs?simRound():simWeeks(1)}                        // mode GM : le coach IA joue le match
      if(wd.playoff_bye)return simRound();                                // tête de série exemptée du premier tour : seulement ce tour, votre match vient après
      return wd.playoffs?simToProBowl():simWeeks(1)}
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
  if(!key||S.phase==="setup"||isOut("trades")||modeOf()==="coach"||(modeOf()==="career"&&!(CAREER&&CAREER.powers.some(p=>p.id==="gm_all")))||(S.job&&S.job.running)){if(!key){NAV_BADGE.trade=0;hideOfferAlert()}return}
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
  if(!b){b=document.createElement("div");b.id="offerAlert";b.setAttribute("role","alert");document.body.appendChild(b)}
  b.innerHTML=`<span class="oa-ico">📩</span><div><b>${n} trade offer${n>1?"s":""} received</b><br><small>Teams are offering you a trade</small></div>
    <button class="btn primary" onclick="openOffers()">View</button><button class="btn" onclick="markOffersSeen()" title="Ignore" aria-label="Ignore the trade offers">✕</button>`;
  b.style.display="flex";
  clearTimeout(b._t);b._t=setTimeout(hideOfferAlert,12000);      // l'alerte se replie sur le badge du menu « Trades »
}
function hideOfferAlert(){const b=document.getElementById("offerAlert");if(b)b.style.display="none"}
function markOffersSeen(){offersSeenKey=offersWindowKey();NAV_BADGE.trade=0;hideOfferAlert();if(S&&S.phase!=="setup")renderNav()}
function openOffers(){SUBS.trade="offers";markOffersSeen();go("trade")}

/* une seule échelle de mots pour tout ce qui n'est pas un attribut visible (la même que Game/levels.py) : le joueur lit un niveau, jamais le chiffre */
const LEVELS=["Problematic","Very low","Low","Mid","High","Very high","Exceptional"];
const LV_EDGES={std:[20,35,50,65,80,92],know:[15,30,45,62,78,90],wear:[10,22,35,50,65,82],body:[35,50,62,74,85,95]};
const lvI=(v,k)=>(LV_EDGES[k||"std"]||LV_EDGES.std).filter(e=>v>=e).length;
/* l'usure a ses propres mots : peu d'usure est une bonne nouvelle, « Problematic » disait l'inverse */
const WEAR_LEVELS=["Fresh","Rested","Light","Moderate","Tired","Worn down","Exhausted"];
const lvT=(v,k)=>v==null||v===""?"?":(k==="wear"?WEAR_LEVELS:LEVELS)[lvI(+v,k)];
/* couleur : haut = bien, sauf pour l'usure et l'irritation */
const lvC=(v,k)=>{const i=lvI(+v,k),j=k==="wear"?6-i:i;return j>=4?"good":j===3?"":j===2?"warn":"bad"};
const lv=(v,k,tip)=>v==null?"–":`<span class="lv ${lvC(v,k)}"${tip?` title="${esc(tip)}"`:""}>${lvT(v,k)}</span>`;
/* barre à sept crans : elle ne dit rien de plus que le mot */
const lvBar=(v,k)=>`<div class="t"><i class="cur" style="width:${Math.round((lvI(+v||0,k)+1)/7*100)}%"></i></div><b class="lvw ${lvC(+v||0,k)}">${lvT(v,k)}</b>`;
const moraleTag=m=>m==null?"":`<span class="${lvC(m)}">${m>=65?"😀":m>=45?"😐":"😟"} ${lvT(m)}</span>`;
