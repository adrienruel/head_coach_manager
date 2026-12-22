/* Play calling sheet : une feuille plastifiée, la même le lundi (on la remplit) et en match (on appelle dessus).
   Recto « Game plan » : une case par situation. Verso « All plays » : tout le playbook, rangé par concept.
   Repères de lecture : surligné = la situation du moment ; encre bleue = noté par le coordinateur ; pastille grise = course ; bâtons = déjà appelé dans ce match. */
const CS=(()=>{
let sheet=null,wk={side:"plan",sit:null,s:null};                       // lundi : la feuille du serveur, et la case qu'on remplit
const TONE={"1st":"d1","2nd_short":"d2","2nd_medium":"d2","2nd_long":"d2","3rd_short":"d3","3rd_medium":"d3","3rd_long":"d3","4th":"d4",red_zone:"rz",goal_line:"gl"};
const q=x=>esc(JSON.stringify(x)),live=c=>c==="m",S=c=>live(c)?LS:wk.s,opts=c=>live(c)?LIVE.options:sheet.options,redraw=c=>live(c)?renderLive():week();
const book=c=>{if(!cache.playbook)playPreview("",()=>redraw(c));return cache.playbook};
const nameOf=(o,e)=>e.custom||((o[e.kind]||[]).find(x=>x.id===e.play)||{}).label||e.play;
const mineOf=(b,e)=>e.custom&&b?(b.custom_plays||[]).find(x=>x.name===e.custom):null;
const kindOf=(o,b,e)=>{if(!e.custom)return e.kind;const m=mineOf(b,e);return m&&!m.concept&&o.run.some(x=>x.id===m.play)?"run":"pass"}, persOf=(b,e)=>e.custom?(mineOf(b,e)||{}).personnel||"–":e.personnel;
function detail(o,e){if(e.custom)return "your play";const f=o.formations.find(x=>x.id===e.formation),m=(o.motions||[]).find(x=>x.id===e.motion);
  return [f?f.label:"",m?m.label:"",e.tag?e.tag.replace(/_/g," "):""].filter(Boolean).join(", ")}
const tally=n=>n?`<u title="Called ${n} time${n>1?"s":""} in this game">${"<s>||||</s> ".repeat(Math.floor(n/5))}${"|".repeat(n%5)}</u>`:"";
const same=(a,b)=>["custom","personnel","kind","play","formation","motion","tag"].every(k=>(a[k]||"")===(b[k]||""));
/* une ligne de la feuille */
function row(o,b,e,x={}){const d=detail(o,e),n=x.called&&e.play&&x.called[e.play];
  return `<div class="csr"><button class="csl${x.on?" on":""}" onclick="${x.click}" title="${esc(nameOf(o,e)+(d?" ("+d+")":""))}"><i class="${kindOf(o,b,e)==="run"?"run":""}">${esc(persOf(b,e))}</i><b>${esc(nameOf(o,e))}</b>${d?`<span>${esc(d)}</span>`:""}${tally(n&&n[0])}</button>${x.after||""}</div>`}
const draw=(b,e)=>{const d=e.custom?mineOf(b,e):b&&b.plays.find(y=>y.id===e.play);return d&&d.diagram?playSvg(d.diagram,false):`<div class="csblank"></div>`};
const head=(c,title,sub,extra="")=>{const s=live(c)?LS:wk;return `<div class="cshd"><h2>${title}</h2>${sub?`<span>${sub}</span>`:""}${extra}</div>`};
const sides=(c,cur)=>`<div class="cssides" role="group" aria-label="Side of the sheet">${[["plan","Game plan"],["all","All plays"]].map(([k,t])=>`<button aria-pressed="${cur===k}" onclick="CS.side('${c}','${k}')">${t}</button>`).join("")}</div>`;

/* ---------- match : attaque ---------- */
function nowPlays(l,p){const sh=l.call_sheet||{now:[],mine:{},staff:{}},key=sh.now.find(k=>(sh.mine[k]||[]).length);
  if(key)return{key,from:"mine",list:sh.mine[key].filter(e=>!e.custom||!cache.playbook||mineOf(cache.playbook,e)),also:p.suggest||[]};
  return p.suggest&&p.suggest.length?{key:sh.now[0],from:"suggest",list:p.suggest,also:[]}:{key:sh.now[0],from:"staff",list:sh.staff[sh.now[0]]||[],also:[]}}
function entry(from,key,i){const sh=LIVE.call_sheet;return from==="suggest"?LIVE.pending.suggest[i]:from==="now"?nowPlays(LIVE,LIVE.pending).list[i]:sh[from][key][i]}
function call(from,key,i){const p=LIVE&&LIVE.pending;if(!p||p.kind!=="offense")return;const e=entry(from,key,i);if(!e)return;
  const {label,detail:_,...c}=e;liveSend({action:"call",call:{...c,no_huddle:nhOn(p)}})}
function offense(l){
  const p=l.pending,o=l.options,b=book("m"),sh=l.call_sheet,side=LS.side||"plan",label=k=>(sh.situations.find(s=>s.id===k)||{}).label||"",kit=(l.kits||{})[l.user]||{};
  const foot=`<div class="row csfoot">
    <label title="${p.clock_mode==="milk"?"5-minute offense: you are running the clock, no huddle is not allowed.":"Skip the huddle: faster snaps, your personnel stays on the field, the defense cannot change its call. Only plays from your no-huddle package are executed well."}"><input type="checkbox" ${nhOn(p)?"checked":""} ${p.clock_mode==="milk"?"disabled":""} onchange="LS.nh=this.checked;renderLive()"> No huddle${p.clock_mode==="hurry"?" (2-minute offense)":p.clock_mode==="milk"?" (5-minute offense)":""}${nhOn(p)&&LS.play&&!(p.nh_package||[]).includes(LS.play)?` <b class="bad">not in your package</b>`:""}</label>
    <span class="row ml-auto">${side==="all"?`<button class="btn primary" onclick="liveCall()" ${LS.play||LS.custom?"":"disabled"}>Call play</button>`:""}${(l.quarter===2||l.quarter===4)&&l.clock<=120&&p.down<=3?`<button class="btn" onclick="liveSend({action:'call',spike:true})" title="Throw the ball away to stop the clock (uses a down)">Spike the ball</button>`:""}<button class="btn" onclick="liveAuto()" title="The coordinator calls this play">Let the coordinator decide</button></span></div>`;
  let body;
  if(side==="all")body=allPlays("m","");
  else{
    const n=nowPlays(l,p),empty=!Object.keys(sh.mine).length;
    const cards=n.list.map((e,i)=>`<button class="cscard${n.from==="mine"?"":" pen"}" onclick="CS.call('now','${n.key}',${i})">${draw(b,e)}<b><kbd>${i+1}</kbd>${esc(nameOf(o,e))}</b><span>${esc([persOf(b,e),detail(o,e)].filter(Boolean).join(", "))}${tally(((sh.called||{})[e.play]||[])[0])}</span></button>`).join("");
    body=`<section class="csnow ${TONE[n.key]}"><h3>${esc(label(n.key))}<small>${n.from==="mine"?"from your sheet":"your coordinator's picks"}</small></h3><div class="cscards">${cards||`<p class="muted">Nothing planned here. Turn the sheet over to see all your plays.</p>`}</div>
      ${n.also.length?`<div class="csalso"><em>Your coordinator would call</em>${n.also.map((e,i)=>row(o,b,e,{click:`CS.call('suggest','${n.key}',${i})`,called:sh.called})).join("")}</div>`:""}</section>
      ${lookList(p.burned,"Their defense has read:","warn")}
      <div class="csgrid">${sh.situations.map(s=>{const mine=(sh.mine[s.id]||[]).length,from=mine?"mine":"staff",list=sh[from][s.id]||[];
        return `<section class="csbox ${TONE[s.id]}${mine?"":" pen"}${sh.now.includes(s.id)?" now":""}"><h3>${esc(s.label)}</h3>${list.map((e,i)=>e.custom&&b&&!mineOf(b,e)?"":row(o,b,e,{click:`CS.call('${from}','${s.id}',${i})`,called:sh.called})).join("")}</section>`}).join("")}</div>
      <p class="cskey">${empty?"You wrote no sheet for this game, so your coordinator filled it in (blue ink). Write yours at the Monday coaches meeting.":"Black ink: your plays. Blue ink: added by your coordinator."} Gray number: run. Tally marks: calls in this game.</p>`}
  return `<div class="csheet" style="--team:${esc(kit.fill||"#1b2430")};--team-ink:${esc(kit.text||"#fff")}">${head("m",`Your offense`,`${ordinal(p.down)} & ${p.distance}`,sides("m",side))}<div class="csbody">${body}</div>${foot}</div>`}

/* ---------- verso : tout le playbook (match et lundi) ---------- */
function allPlays(c,action){
  const s=S(c),o=opts(c),b=book(c),own=(b&&b.custom_plays)||[];
  const fsel=s.only?o.formations.find(f=>f.id===s.only):null;
  const inForm=id=>{if(!fsel||!b)return true;const d=b.plays.find(x=>x.id===id);return !d||(d.formations||[]).includes(fsel.set)&&((d.formation_snaps||{})[fsel.set]||[]).includes(fsel.snap)};
  const all=[...o.run.map(x=>({...x,kind:"run"})),...o.pass.map(x=>({...x,kind:"pass"}))].filter(x=>x.id===s.play||inForm(x.id));
  const cats=[...(own.length?[{id:"_mine",label:"My plays",n:own.length}]:[]),...(o.categories||[]).map(k=>({...k,n:all.filter(x=>x.category===k.id).length})).filter(k=>k.n)];
  if(!cats.some(k=>k.id===s.cat))s.cat=(cats.find(k=>k.id==="run")||cats[0]||{}).id;
  const t=(s.q||"").trim().toLowerCase(),hit=x=>(x.label||x.name||"").toLowerCase().includes(t)||(x.concept_label||"").toLowerCase().includes(t);
  const shown=t?all.filter(hit):all.filter(x=>x.category===s.cat),groups=[];
  shown.forEach(x=>{const k=x.concept_label||"Other";let g=groups.find(y=>y.k===k);if(!g)groups.push(g={k,list:[]});g.list.push(x)});
  const called=live(c)?LIVE.call_sheet.called:null;
  const line=x=>row(o,b,{kind:x.kind,play:x.id,personnel:x.kind==="run"?"R":"P"},{on:s.play===x.id,click:`CS.pick('${c}','${x.id}')`,called});
  const mine=(t?own.filter(hit):s.cat==="_mine"?own:[]).map(x=>row(o,b,{custom:x.name},{on:s.custom===x.name,click:`CS.pickMine('${c}',${own.indexOf(x)})`})).join("");
  const cols=(mine?`<section class="csbox"><h3>My plays</h3>${mine}</section>`:"")+groups.map(g=>`<section class="csbox"><h3>${esc(g.k)}</h3>${g.list.map(line).join("")}</section>`).join("");
  return `<div class="cstabs">${cats.map(k=>`<button aria-pressed="${!t&&k.id===s.cat}" onclick="CS.cat('${c}','${k.id}')">${esc(k.label)} <small>${k.n}</small></button>`).join("")}<input type="search" id="csq" placeholder="Find a play" aria-label="Find a play" value="${esc(s.q||"")}" oninput="CS.find('${c}',this.value)"><select aria-label="Only plays from this formation" onchange="CS.set('${c}','only',this.value)"><option value="">Any formation</option>${o.formations.map(f=>`<option value="${esc(f.id)}" ${f.id===s.only?"selected":""}>${esc(f.label)}</option>`).join("")}</select></div>
    <div class="csback"><div class="cscols">${cols||`<p class="muted">No play matches this search.</p>`}</div><aside class="csplay">${chosen(c,all,action)}</aside></div>`}
/* le jeu choisi : schéma et réglages */
function chosen(c,all,action){
  const s=S(c),o=opts(c),b=book(c);
  if(s.custom){const m=mineOf(b,{custom:s.custom})||{};return `<h4>${esc(s.custom)}</h4>${m.diagram?playSvg(m.diagram,true):""}<p class="muted">Your own play, run as you drew it (personnel ${esc(m.personnel||"")}).</p>${action}`}
  const x=s.play&&all.find(y=>y.id===s.play);if(!x)return `<p class="muted">Pick a play to see it drawn and to set its formation.</p>`;
  const rules=o.formation_rules||{},forms=o.formations.filter(f=>{const r=(rules[f.id]||{})[s.personnel];return r===undefined||r.includes(x.kind)}),d=b&&b.plays.find(y=>y.id===x.id);
  const fits=forms.filter(f=>!d||(d.formations||[]).includes(f.set)&&((d.formation_snaps||{})[f.set]||[]).includes(f.snap));
  if(s.formation&&!fits.some(f=>f.id===s.formation))s.formation="";
  const mo=(o.motions||[]).filter(m=>m.kinds.includes(x.kind)&&(!m.formations||!s.formation||m.formations.includes(s.formation)));if(s.motion&&!mo.some(m=>m.id===s.motion))s.motion="";
  let g=d&&d.diagram;
  if(s.formation){const k=s.formation+"|"+s.personnel,fd=(cache.fdiag||{})[k];g=fd?fd[x.id]||g:g;
    if(!fd&&!(cache.fdiagLoading||{})[k]){(cache.fdiagLoading=cache.fdiagLoading||{})[k]=true;api("/api/play_diagrams?formation="+encodeURIComponent(s.formation)+"&personnel="+encodeURIComponent(s.personnel)).then(r=>{(cache.fdiag=cache.fdiag||{})[k]=r;redraw(c)}).catch(()=>{}).finally(()=>{cache.fdiagLoading[k]=false})}}
  const sel=(k,t,list,none)=>`<label>${t}<select onchange="CS.set('${c}','${k}',this.value)">${none?`<option value="">${none}</option>`:""}${list.map(y=>`<option value="${esc(y.id)}" ${y.id===s[k]?"selected":""} ${y.text?`title="${esc(y.text)}"`:""}>${esc(y.label)}</option>`).join("")}</select></label>`;
  return `<h4>${esc(x.label)}</h4>${g?playSvg(g,true):""}<div class="csset">${sel("personnel","Personnel",o.personnel)}${sel("formation","Formation",fits,"Best for the play")}${mo.length?sel("motion","Motion",mo,"None"):""}${x.kind==="pass"?sel("tag","Built to beat",o.tags,"No tag"):""}</div>${action}${d&&d.note?`<p class="muted">${esc(d.note)}</p>`:""}`}

/* ---------- match : défense ---------- */
function defense(l){
  const p=l.pending,o=l.options,b=null,kit=(l.kits||{})[l.user]||{},dp=LS.d_personnel,fit=x=>!x.personnel||(Array.isArray(x.personnel)?x.personnel.includes(dp):x.personnel===dp);
  const box=(t,rows)=>`<section class="csbox"><h3>${t}</h3>${rows}</section>`,opt=(on,js,t,sub)=>`<div class="csr"><button class="csl${on?" on":""}" aria-pressed="${!!on}" onclick="${js}"><b>${esc(t)}</b>${sub?`<span>${esc(sub)}</span>`:""}</button></div>`;
  const list=(k,cur,items)=>items.map(x=>opt(cur===x.id,`pickLS('${k}',${q(x.id)})`,x.label)).join("");
  const pick=(p.suggest||[]).map((x,i)=>`<button class="cscard pen" onclick="CS.callD(${i})"><b><kbd>${i+1}</kbd>${esc(x.label)}</b><span>${esc(x.detail)}</span></button>`).join("");
  return `<div class="csheet" style="--team:${esc(kit.fill||"#1b2430")};--team-ink:${esc(kit.text||"#fff")}">${head("m","Your defense",`${ordinal(p.down)} & ${p.distance}, they send personnel ${esc(p.off_personnel)}`)}<div class="csbody">
    ${pick?`<section class="csnow def"><h3>Your coordinator's picks</h3><div class="cscards">${pick}</div></section>`:""}${lookList(p.burned,"Your notebook on them:","good")}
    <div class="csgrid def">${box("Personnel",list("d_personnel",dp,o.def_personnel))}${box("Coverage",list("d_coverage",coverFor(dp),o.coverage.filter(fit)))}
      ${box("Front",list("d_front",frontFor(dp)||"",[{id:"",label:"Base"},...(o.front||[]).filter(fit)]))}${box("Pressure",list("d_blitz",blitzFor(dp),o.blitz.filter(fit)))}
      ${box("Adjustments",opt(LS.press,"pickLS('press',!LS.press)","Press coverage","man: jams the short, exposes the deep")+opt(LS.show,"pickLS('show',!LS.show)","Show blitz",blitzFor(dp)==="none"?"bluff, they drop late":"they come from the line")
        +o.def_tags.first.map(t=>opt(LS.d_tag1===t,`CS.tag1('${t}')`,t==="run"?"Stop the run":"Stop the pass")).join("")+(LS.d_tag1?o.def_tags.second[LS.d_tag1].map(t=>opt(LS.d_tag2===t,`pickLS('d_tag2',LS.d_tag2==='${t}'?'':'${t}')`,"Sell out "+t,"riskier")).join(""):""))}</div></div>
    <div class="row csfoot"><span class="row ml-auto"><button class="btn primary" onclick="liveCall()">Call Defense</button><button class="btn" onclick="liveAuto()" title="The coordinator calls this play">Let the coordinator decide</button></span></div></div>`}
function callD(i){const x=LIVE&&LIVE.pending&&LIVE.pending.suggest&&LIVE.pending.suggest[i];if(!x)return;const {label,detail:_,...c}=x;liveSend({action:"call",call:c})}
/* changement de jeu à la ligne */
function audibles(o,list,kind){const groups=[];list.forEach(x=>{const k=x.concept_label||"Other";let g=groups.find(y=>y.k===k);if(!g)groups.push(g={k,list:[]});g.list.push(x)});
  return `<div class="csheet"><div class="cscols">${groups.map(g=>`<section class="csbox"><h3>${esc(g.k)}</h3>${g.list.map(x=>`<div class="csr"><button class="csl" onclick="liveSend({action:'call',call:${q({kind,play:x.id})}})"><b>${esc(x.label)}</b></button></div>`).join("")}</section>`).join("")}</div></div>`}

/* ---------- lundi : on écrit la feuille ---------- */
function week(){
  const el=document.getElementById("sheetCard");if(!el||!sheet)return;const o=sheet.options,b=book("w"),lab=k=>sheet.situations.find(s=>s.id===k).label;
  wk.s=wk.s||{kind:"pass",personnel:"11",play:null,custom:null,formation:"",motion:"",tag:"",q:"",cat:"run"};
  const box=(s,edit)=>{const list=sheet.sheet[s.id]||[];return `<section class="csbox ${TONE[s.id]}${wk.sit===s.id?" now":""}"><h3>${esc(s.label)}</h3>${list.map((e,i)=>row(o,b,e,{click:`CS.show('${s.id}',${i})`,after:`<button class="csx" aria-label="Remove ${esc(nameOf(o,e))}" title="Remove" onclick="CS.del('${s.id}',${i})">✕</button>`})).join("")}
    ${edit&&list.length<sheet.max?`<div class="csr"><button class="csl add" onclick="CS.open('${s.id}')"><b>Add a play</b></button></div>`:""}</section>`};
  const empty=sheet.situations.filter(s=>!(sheet.sheet[s.id]||[]).length).length,sit=wk.sit&&sheet.situations.find(s=>s.id===wk.sit),full=sit&&(sheet.sheet[sit.id]||[]).length>=sheet.max;
  el.className="csheet csweek";
  el.innerHTML=sit?head("w","Play calling sheet",`adding to ${esc(sit.label)}`,`<div class="cssides"><button onclick="CS.open(null)">Back to the sheet</button></div>`)+`<div class="csbody"><div class="cstarget">${box(sit,false)}</div>${allPlays("w",full?`<p class="muted">This box is full (${sheet.max} plays). Remove one to add another.</p>`:`<button class="btn primary" onclick="CS.add()">Add to ${esc(sit.label)}</button>`)}</div>`
    :head("w","Play calling sheet","",empty?`<div class="cssides"><button onclick="CS.fill()">Let the coordinator fill the ${empty===sheet.situations.length?"sheet":`${empty} empty box${empty>1?"es":""}`}</button></div>`:"")+`<div class="csbody"><p class="cskey">Up to ${sheet.max} plays for each situation. Your team rehearses them all week. On Sunday this is the sheet you call from; in a simulated game your offense draws its plays from it, and your coordinator decides wherever a box is empty.</p>
      <div class="csgrid">${sheet.situations.map(s=>box(s,true)).join("")}</div></div>`}
async function save(next){try{sheet=await api("/api/call_sheet_set",{sheet:next});week()}catch(e){toast(e.message,true)}}
const focusFind=()=>{const e=document.getElementById("csq");if(e){e.focus();e.setSelectionRange(e.value.length,e.value.length)}};
return{offense,defense,audibles,call,callD,lab:nameOf,
  key(n){const p=LIVE&&LIVE.pending;if(!p)return false;if(p.kind==="defense"){callD(n-1);return true}if(p.kind!=="offense"||(LS.side||"plan")!=="plan")return false;const w=nowPlays(LIVE,p);if(w.list[n-1])call('now',w.key,n-1);return true},
  side(c,k){LS.side=k;redraw(c)},cat(c,k){const s=S(c);s.cat=k;s.q="";redraw(c)},find(c,v){S(c).q=v;redraw(c);focusFind()},set(c,k,v){S(c)[k]=v;redraw(c)},
  pick(c,id){const s=S(c),o=opts(c),again=s.play===id;s.play=id;s.custom=null;if(s.only)s.formation=s.only;s.kind=o.run.some(x=>x.id===id)?"run":"pass";if(s.kind==="run")s.tag="";if(again&&live(c))liveCall();else{redraw(c);const a=document.querySelector(".csplay");if(a&&matchMedia("(max-width:640px)").matches)a.scrollIntoView({block:live(c)?"start":"center"})}},
  pickMine(c,i){const s=S(c);s.custom=cache.playbook.custom_plays[i].name;s.play=null;redraw(c)},
  tag1(t){LS.d_tag1=LS.d_tag1===t?"":t;LS.d_tag2="";renderLive()},
  async load(){sheet=await api("/api/call_sheet");wk.sit=null;week()},
  open(k){wk.sit=k;if(wk.s){wk.s.play=wk.s.custom=null;wk.s.q=""}week();const e=document.getElementById("sheetCard");if(e)e.scrollIntoView({block:"start"})},
  add(){const s=wk.s;if(!s.play&&!s.custom){toast("Pick a play first",true);return}
    const e=s.custom?{custom:s.custom}:{personnel:s.personnel,kind:s.kind,play:s.play,tag:s.kind==="pass"?s.tag:"",formation:s.formation,motion:s.motion},list=sheet.sheet[wk.sit]||[];
    if(list.some(x=>same(x,e))){toast("This play is already in the box",true);return}save({...sheet.sheet,[wk.sit]:[...list,e]})},
  del(k,i){save({...sheet.sheet,[k]:sheet.sheet[k].filter((_,j)=>j!==i)})},
  show(k,i){const e=sheet.sheet[k][i];if(!e.custom&&typeof showPlay==="function")showPlay(e.play)},
  async fill(){try{toast("Your coordinator is writing…");sheet=await api("/api/call_sheet_fill",{});week()}catch(e){toast(e.message,true)}}}})();
