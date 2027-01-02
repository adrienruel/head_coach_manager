/* Play calling sheet : une feuille plastifiée, la même le lundi (on la remplit) et en match (on appelle dessus).
   Recto « Game plan » : une case par situation. Verso « All plays » : tout le playbook, rangé par concept.
   Repères de lecture : surligné = la situation du moment ; encre bleue = noté par le coordinateur ; pastille grise = course (en défense : blitz) ; bâtons = déjà appelé dans ce match. */
const CS=(()=>{
let sheet=null,wk={side:"plan",sit:null,s:null};                       // lundi : la feuille du serveur, et la case qu'on remplit
const TONE={"1st":"d1","2nd_short":"d2","2nd_medium":"d2","2nd_long":"d2","3rd_short":"d3","3rd_medium":"d3","3rd_long":"d3","4th":"d4",red_zone:"rz",goal_line:"gl"};
const q=x=>esc(JSON.stringify(x)),live=c=>c==="m",S=c=>live(c)?LS:wk.s,opts=c=>live(c)?LIVE.options:sheet.options,redraw=c=>live(c)?renderLive():week();
const book=c=>{if(!cache.playbook)playPreview("",()=>redraw(c));return cache.playbook};
/* un concept à vous, posé sur la feuille sans jeu enregistré : « @nom|personnel|formation|motion|côté fort » */
const conc=e=>e&&e.custom&&e.custom[0]==="@"?(([name,personnel,formation,motion,strength,tags,,,shift,action,protection])=>({name,personnel,formation,motion,strength,tags,shift,action,protection}))(e.custom.slice(1).split("|")):null;
const bookId=name=>name.startsWith("book:")?name.slice(5):null;                       // concept du livre habillé d'une procédure ou de tags
const makeRef=(...p)=>"@"+p.map(x=>x||"").join("|").replace(/\|+$/,"");
const words=r=>r.startsWith("path:")||r.startsWith("abs:")?"drawn route":r.replace(/_/g," ");
const tagText=t=>(t||"").split("&").filter(Boolean).map(x=>{const[l,r]=x.split("=");return l+" "+words(r||"")}).join(", ");
const ACT={pa:"play action",sprint:"sprint out",boot:"boot"};
const proText=p=>!p?"":p.startsWith("custom:")?words(p.split(":")[1]):p==="max"?"max protect":p==="boot"?"boot protection":p;
const shiftText=v=>{if(!v)return"";const i=v.indexOf(":"),t=v.slice(0,i),n=v.slice(i+1).replace(/^my:/,"").replace(/_/g," ");return t==="to"?"shift to "+n:n+" shift"};
/* « Max protect » du focus sur un appel composé qui n'a pas encore de protection */
const maxed=ref=>{const p=ref.slice(1).split("|");while(p.length<11)p.push("");if(!p[10])p[10]="max";return makeRef(...p)};
const conceptOf=(b,name)=>((b||{}).my_concepts||[]).find(x=>x.name===name);
const nameOf=(o,e)=>conc(e)?(bookId(conc(e).name)?([...(o.run||[]),...(o.pass||[])].find(x=>x.id===bookId(conc(e).name))||{}).label||bookId(conc(e).name):conc(e).name):e.custom||((o[e.kind]||[]).find(x=>x.id===e.play)||{}).label||e.play;
const mineOf=(b,e)=>{if(!e.custom||!b)return null;const k=conc(e);if(!k)return(b.custom_plays||[]).find(x=>x.name===e.custom);const id=bookId(k.name),m=id?{name:id,kind:(b.plays.find(x=>x.id===id)||{}).kind}:conceptOf(b,k.name);return m?{name:m.name,concept:true,kind:m.kind,personnel:k.personnel}:null};
/* son schéma : demandé une fois par combinaison ; null : pas encore reçu, false : impossible avec ces réglages */
function cinfo(c,name){const m=cache.cdiag=cache.cdiag||{};if(!(name in m)){m[name]=null;api("/api/concept_play?name="+encodeURIComponent(name)).then(r=>{m[name]=r;redraw(c)}).catch(()=>{delete m[name]})}return m[name]}
const cdiag=(c,name)=>{const r=cinfo(c,name);return r?r.diagram||false:null};
const kindOf=(o,b,e)=>{if(conc(e))return(mineOf(b,e)||{}).kind||"pass";if(!e.custom)return e.kind;const m=mineOf(b,e);return m&&!m.concept&&o.run.some(x=>x.id===m.play)?"run":"pass"}, persOf=(b,e)=>e.custom?(mineOf(b,e)||{}).personnel||"–":e.personnel;
function detail(o,e){const k=conc(e);if(!k&&e.custom)return "your play";if(k)e=k;const f=o.formations.find(x=>x.id===e.formation),m=(o.motions||[]).find(x=>x.id===e.motion),proc=(e.formation||"").startsWith("proc:")?e.formation.slice(5):"";
  return [k&&!bookId(k.name)?"your concept":"",k?shiftText(k.shift):"",proc||(f?f.label:""),m?m.label:"",k?ACT[k.action]||"":"",k?proText(k.protection):"",k?tagText(k.tags):"",e.strength?"strong "+e.strength:"",e.tag==="blitz_beater"?"max protect":""].filter(Boolean).join(", ")}
const tally=n=>n?`<u title="Called ${n} time${n>1?"s":""} in this game">${"<s>||||</s> ".repeat(Math.floor(n/5))}${"|".repeat(n%5)}</u>`:"";
const COVL={cover_1:"Cover 1",cover_2:"Cover 2",cover_3:"Cover 3",cover_4:"Cover 4",cover_6:"Cover 6",zone:"Zone",man:"Man",two_man:"2-Man",blitz:"Blitz"};
/* ce que la passe bat (rouge) : ce que le moteur a mesuré en jouant le jeu contre toutes les défenses ; l'étiquette range les jeux, elle ne change rien sur le terrain */
const beatsOf=(o,e)=>e.custom?((mineOf(cache.playbook,e)||{}).beats||[]):e.kind!=="pass"?[]:((o.pass||[]).find(x=>x.id===e.play)||{}).beats||[];
const beatTag=(o,e)=>{const l=beatsOf(o,e);return l.length?`<em class="beat" title="Built to beat ${esc(l.map(k=>COVL[k]||k).join(" or "))}.">${esc(l.map(k=>COVL[k]||k).join(" · "))}</em>`:""};
const same=(a,b)=>["custom","personnel","kind","play","formation","motion","tag","strength"].every(k=>(a[k]||"")===(b[k]||""));
/* une ligne de la feuille */
function row(o,b,e,x={}){const d=detail(o,e),n=x.called&&e.play&&x.called[e.play];
  return `<div class="csr"><button class="csl${x.on?" on":""}" onclick="${x.click}" title="${esc(nameOf(o,e)+(d?" ("+d+")":""))}"><i class="${kindOf(o,b,e)==="run"?"run":""}">${esc(persOf(b,e))}</i><b>${esc(nameOf(o,e))}</b>${beatTag(o,e)}${d?`<span>${esc(d)}</span>`:""}${tally(n&&n[0])}</button>${x.after||""}</div>`}
/* les schémas tels qu'ils sont appelés (formation, personnel, motion) : demandés au serveur une fois par combinaison */
const askDiag=e=>api("/api/play_diagrams?formation="+encodeURIComponent(e.formation||"")+"&personnel="+encodeURIComponent(e.personnel||"")+"&motion="+encodeURIComponent(e.motion||""));
function calledDiag(c,e,base){if(!e.formation&&!e.motion)return base;const k=[e.formation,e.personnel,e.motion].join("|"),fd=(cache.fdiag||{})[k];
  if(!fd&&!(cache.fdiagLoading||{})[k]){(cache.fdiagLoading=cache.fdiagLoading||{})[k]=true;askDiag(e).then(r=>{(cache.fdiag=cache.fdiag||{})[k]=r;redraw(c)}).catch(()=>{}).finally(()=>{cache.fdiagLoading[k]=false})}
  return fd&&fd[e.play]||base}
const draw=(b,e)=>{if(conc(e)){const g=cdiag("m",e.custom);return g?playSvg(g,false):`<div class="csblank"></div>`}const d=e.custom?mineOf(b,e):b&&b.plays.find(y=>y.id===e.play);return d&&d.diagram?playSvg(e.custom?d.diagram:calledDiag("m",e,d.diagram),false):`<div class="csblank"></div>`};
const head=(c,title,sub,extra="")=>{const s=live(c)?LS:wk;return `<div class="cshd"><h2>${title}</h2>${sub?`<span>${sub}</span>`:""}${extra}</div>`};
const sides=(c,cur)=>`<div class="cssides" role="group" aria-label="Side of the sheet">${[["plan","Game plan"],["all","All plays"]].map(([k,t])=>`<button aria-pressed="${cur===k}" onclick="CS.side('${c}','${k}')">${t}</button>`).join("")}</div>`;

const ballOn=(l,p)=>RHUD.spot({offense:l.offense,defense:l.offense===l.home?l.away:l.home,yard:p.yard_line});
/* ---------- match : focus du prochain jeu ----------
   Choisi avant l'appel, ajouté au jeu quel que soit le clic : ce que la défense attend, press, ou ce que la passe vise à battre. Il repart à zéro après le jeu ;
   les joueurs doublés, eux, le restent jusqu'à ce qu'on change. */
const fx=()=>LS.fx=LS.fx||{t1:"",t2:"",press:false,tag:"",strength:""},dbl=p=>{if(LS.dblId!==p.id){LS.dblId=p.id;LS.dbl=[...((p.focus||{}).double||[])]}return LS.dbl};
function setFx(k,v){const f=fx();f[k]=f[k]===v?(typeof v==="boolean"?false:""):v;if(k==="t1")f.t2="";renderLive()}
const mu=p=>{if(LS.muId!==p.id){LS.muId=p.id;LS.mu={};((p.focus||{}).matchups||[]).forEach(m=>LS.mu[m.defender]=m.receiver)}return LS.mu};
function setMu(d,r){const m=mu(LIVE.pending);if(r){for(const k in m)if(m[k]===r)delete m[k];m[d]=r}else delete m[d];renderLive()}
function setDbl(id){const p=LIVE.pending,d=dbl(p),i=d.indexOf(id);if(i>=0)d.splice(i,1);else{if(d.length>=p.focus.max)d.shift();d.push(id)}renderLive()}
const took=()=>{const p=LIVE.pending,d=p&&p.focus?dbl(p):null,m=p&&p.focus&&p.focus.defenders?mu(p):null;LS.fx=null;return {...(d?{doubles:d}:{}),...(m?{matchups:Object.entries(m).map(([defender,receiver])=>({defender,receiver}))}:{})}};
function focusBar(p,def){const f=fx(),o=LIVE.options,d=p.focus?dbl(p):[],b=(on,js,t,tip="")=>`<button aria-pressed="${!!on}" onclick="${js}" title="${esc(tip)}">${esc(t)}</button>`;
  const names=!p.focus||!p.focus.targets.length?"":`<span><em>${def?"Double cover":"Double-team"}</em>${p.focus.targets.map(x=>b(d.includes(x.id),`CS.dbl('${x.id}')`,COMM.surname(x.name)+" "+x.position,def?"Bracket him. The others get a little more room. Stays on until you change it.":"Two blockers on him when you pass. Stays on until you change it.")).join("")}</span>`;
  const m=def&&p.focus&&p.focus.defenders&&p.focus.defenders.length?mu(p):null,
    pairs=!m?"":`<span><em>Man match-ups</em>${p.focus.defenders.slice(0,p.focus.max_matchups||3).map(c=>`<label title="In man coverage this corner follows his man wherever he lines up (slot, outside, tight end). Stays on until you change it.">${esc(COMM.surname(c.name))} on <select onchange="CS.mu('${c.id}',this.value)"><option value="">staff decides</option>${p.focus.targets.map(x=>`<option value="${x.id}" ${m[c.id]===x.id?"selected":""}>${esc(COMM.surname(x.name))} ${esc(x.position)}</option>`).join("")}</select></label>`).join(" ")}</span>`;
  return `<div class="csfocus" role="group" aria-label="Focus of this play"><b>Focus</b>${def?`<span>${b(f.t1==="run",`CS.fx('t1','run')`,"Stop the run","Bigger win if they run, burned if they pass")}${b(f.t1==="pass",`CS.fx('t1','pass')`,"Stop the pass","Bigger win if they pass, burned if they run")}${f.t1?o.def_tags.second[f.t1].map(t=>b(f.t2===t,`CS.fx('t2','${t}')`,"Sell out "+t,"Riskier: only pays if they go there")).join(""):""}${b(f.press,"CS.fx('press',true)","Press","Jams the short routes, exposes the deep ones")}</span>`
    :`<span>${b(f.tag==="blitz_beater",`CS.fx('tag','blitz_beater')`,"Max protect","For your next pass: the back and the tight end stay in to block. Safer against the blitz, but fewer receivers.")}</span><span><em>Strong side</em>${[["left","Left"],["right","Right"]].map(([k,t])=>b(f.strength===k,`CS.fx('strength','${k}')`,t,"Where your tight ends and receivers line up on this play. Nothing selected: the staff decides.")).join("")}</span>`}${names}${pairs}</div>`}
/* ---------- match : attaque ---------- */
/* la case du moment arrive du serveur dans l'ordre où le coordinateur la jouerait ; `also` : ses idées hors de votre feuille quand elle est courte */
function nowBox(p,same){const n=p.sheet||{entries:[],from:"staff",situation:LIVE.call_sheet.now[0]},list=n.entries;
  return{key:n.situation,from:n.from,list,fits:n.fits!==false,also:n.from==="mine"&&list.length<6?(p.suggest||[]).filter(x=>!list.some(e=>same(e,x))).slice(0,3):[]}}
const nowPlays=p=>nowBox(p,(a,b)=>a.play===b.play),nowDef=p=>nowBox(p,(a,b)=>a.coverage===b.coverage&&(a.blitz||"none")===(b.blitz||"none"));
const TOP=6;                                                    // les premiers en cartes avec schéma, le reste en lignes
const nowNote=n=>(n.from==="mine"?"your sheet":"your coordinator's sheet")+(n.fits?", best call right now first":", nothing here fits this situation");
const nowHtml=(n,label,card,line,also)=>`<section class="csnow ${TONE[n.key]}"><h3>${esc(label)}<small>${nowNote(n)}</small></h3><div class="cscards">${n.list.slice(0,TOP).map(card).join("")||`<p class="muted">Nothing planned here. Turn the sheet over to call something else.</p>`}</div>
  ${n.list.length>TOP?`<div class="csrest">${n.list.slice(TOP).map((e,i)=>line(e,i+TOP)).join("")}</div>`:""}${n.also.length?`<div class="csalso"><em>Not on your sheet, your coordinator likes</em>${n.also.map(also).join("")}</div>`:""}</section>`;
/* lignes d'une case : courses puis passes quand elle est longue (l'indice reste celui de la feuille) */
const split=(list,run,line,names)=>{const r=list.map((e,i)=>({e,i}));if(list.length<7)return r.map(x=>line(x.e,x.i)).join("");const A=r.filter(x=>run(x.e)),B=r.filter(x=>!run(x.e));
  return [[names[0],A],[names[1],B]].filter(g=>g[1].length).map(([t,g])=>`<h4>${t}</h4>${g.map(x=>line(x.e,x.i)).join("")}`).join("")};
function entry(from,key,i){const sh=LIVE.call_sheet;return from==="suggest"?LIVE.pending.suggest[i]:from==="now"?nowPlays(LIVE.pending).list[i]:from==="nh"?LIVE.pending.nh_calls[i]:sh[from][key][i]}
function call(from,key,i){const p=LIVE&&LIVE.pending;if(!p||p.kind!=="offense")return;const e=entry(from,key,i);if(!e)return;
  const {label,detail:_,...c}=e,f=fx(),run=kindOf(LIVE.options,cache.playbook,e)==="run";if(f.tag&&!run){if(!c.custom)c.tag=f.tag;else if(c.custom[0]==="@")c.custom=maxed(c.custom)}if(f.strength&&!c.custom)c.strength=f.strength;liveSend({action:"call",call:{...c,no_huddle:nhOn(p)},...took()})}
/* sans huddle, on ne crie que quelques jeux répétés (suggest.no_huddle) : le reste de la feuille est rangé */
const nhNote="same players on the field, only what you have rehearsed. Change it in the Playbook tab";
const nhOnly=p=>nhOn(p)&&p.nh_calls&&p.nh_calls.length?p.nh_calls:null;
/* field goal ou punt sans attendre la 4e tentative ; mis en avant quand la mi-temps ou le match se joue là-dessus */
function kicks(l,p){const f=p.fg,pc=f?Math.min(99,Math.round(f.probability*100)):0,late=(l.quarter===2||l.quarter>=4)&&l.clock<=40;
  return(f&&f.probability>=.05?`<button class="btn${late?" primary":""}" onclick="CS.kick('fg')" title="Kick it now, without waiting for 4th down">Field goal (${f.distance} yds, ${pc}%)</button>`:"")+`<button class="btn" onclick="CS.kick('punt')" title="Punt now, without waiting for 4th down">Punt</button>`}
async function kick(k){const p=LIVE&&LIVE.pending;if(!p||p.kind!=="offense")return;const late=(LIVE.quarter===2||LIVE.quarter>=4)&&LIVE.clock<=120;
  if(k==="punt"&&p.down<4&&!await uiConfirm(`Punt on ${ordinal(p.down)} down? You give the ball back.`))return;if(k==="fg"&&p.down<4&&!late&&!await uiConfirm(`Kick on ${ordinal(p.down)} down? You give up the remaining downs.`))return;
  if(LIVE.pending&&LIVE.pending.id===p.id)liveSend({action:"call",special:k})}
function offense(l){
  const p=l.pending,o=l.options,b=book("m"),sh=l.call_sheet,side=LS.side||"plan",label=k=>(sh.situations.find(s=>s.id===k)||{}).label||"",kit=(l.kits||{})[l.user]||{};
  const foot=`<div class="row csfoot">
    <label title="${p.clock_mode==="milk"?"5-minute offense: you are running the clock, no huddle is not allowed.":"Skip the huddle: faster snaps, your personnel stays on the field, the defense cannot change its call. Only plays from your no-huddle package are executed well."}"><input type="checkbox" ${nhOn(p)?"checked":""} ${p.clock_mode==="milk"?"disabled":""} onchange="LS.nh=this.checked;renderLive()"> No huddle${p.clock_mode==="hurry"?" (2-minute offense)":p.clock_mode==="milk"?" (5-minute offense)":""}${nhOn(p)&&LS.play&&!(p.nh_package||[]).includes(LS.play)?` <b class="bad">not in your package</b>`:""}</label>
    <span class="row ml-auto">${kicks(l,p)}${side==="all"&&!nhOnly(p)?`<button class="btn primary" onclick="liveCall()" ${LS.play||LS.custom?"":"disabled"}>Call play</button>`:""}${(l.quarter===2||l.quarter===4)&&l.clock<=120&&p.down<=3?`<button class="btn" onclick="liveSend({action:'call',spike:true})" title="Throw the ball away to stop the clock (uses a down)">Spike the ball</button>`:""}<button class="btn" onclick="liveAuto()" title="The coordinator calls this play">Let the coordinator decide</button></span></div>`;
  let body;const nh=nhOnly(p);
  if(nh)body=`<section class="csnow d1"><h3>No huddle<small>${esc(nhNote)}</small></h3><div class="cscards">${nh.map((e,i)=>`<button class="cscard" onclick="CS.call('nh','',${i})">${draw(b,e)}<b><kbd>${i+1}</kbd>${esc(nameOf(o,e))}</b><span>${esc(e.kind==="run"?"run":"pass")}${tally(((sh.called||{})[e.play]||[])[0])}</span></button>`).join("")}</div></section>`;
  else if(side==="all")body=allPlays("m","");
  else{
    const n=nowPlays(p),empty=!Object.keys(sh.mine).length,find=e=>row(o,b,e.x,{click:e.c,called:sh.called});
    body=nowHtml(n,label(n.key),(e,i)=>`<button class="cscard${n.from==="mine"?"":" pen"}" onclick="CS.call('now','',${i})">${draw(b,e)}<b><kbd>${i+1}</kbd>${esc(nameOf(o,e))}</b><span>${esc([persOf(b,e),detail(o,e)].filter(Boolean).join(", "))}${tally(((sh.called||{})[e.play]||[])[0])}</span></button>`,
      (e,i)=>find({x:e,c:`CS.call('now','',${i})`}),e=>find({x:e,c:`CS.call('suggest','',${p.suggest.indexOf(e)})`}))+`
      ${lookList(p.burned,"Their defense has read:","warn")}
      <div class="csgrid">${sh.situations.map(s=>{const mine=(sh.mine[s.id]||[]).length,from=mine?"mine":"staff",list=sh[from][s.id]||[];
        return `<section class="csbox ${TONE[s.id]}${mine?"":" pen"}${sh.now.includes(s.id)?" now":""}"><h3>${esc(s.label)}</h3>${split(list,e=>kindOf(o,b,e)==="run",(e,i)=>e.custom&&b&&!mineOf(b,e)?"":row(o,b,e,{click:`CS.call('${from}','${s.id}',${i})`,called:sh.called}),["Runs","Passes"])}</section>`}).join("")}</div>
      <p class="cskey">${empty?"You wrote no sheet for this game, so your coordinator filled it in (blue ink). Write yours at the Monday coaches meeting.":"Black ink: your plays. Blue ink: added by your coordinator."} Gray number: run. Tally marks: calls in this game.</p>`}
  return `<div class="csheet" style="--team:${esc(kit.fill||"#1b2430")};--team-ink:${esc(kit.text||"#fff")}">${head("m",`Your offense`,`${ordinal(p.down)} & ${p.distance>=100-p.yard_line?"goal":p.distance} at ${ballOn(l,p)}`,nh?"":sides("m",side))}${focusBar(p,false)}<div class="csbody">${body}</div>${foot}</div>`}

/* ---------- verso : tout le playbook (match et lundi) ---------- */
function allPlays(c,action){
  const s=S(c),o=opts(c),b=book(c),own=((b&&b.custom_plays)||[]).filter(x=>!x.converted);
  const fsel=s.only?o.formations.find(f=>f.id===s.only):null;
  const inForm=id=>{if(!fsel||!b)return true;const d=b.plays.find(x=>x.id===id);return !d||(d.formations||[]).includes(fsel.set)&&((d.formation_snaps||{})[fsel.set]||[]).includes(fsel.snap)};
  const all=[...o.run.map(x=>({...x,kind:"run"})),...o.pass.map(x=>({...x,kind:"pass"}))].filter(x=>x.id===s.play||inForm(x.id));
  const cons=(b&&b.my_concepts)||[];
  const cats=[...(own.length?[{id:"_mine",label:"My plays",n:own.length}]:[]),...(cons.length?[{id:"_con",label:"My concepts",n:cons.length}]:[]),...(o.categories||[]).map(k=>({...k,n:all.filter(x=>x.category===k.id).length})).filter(k=>k.n)];
  if(!cats.some(k=>k.id===s.cat))s.cat=(cats.find(k=>k.id==="run")||cats[0]||{}).id;
  const t=(s.q||"").trim().toLowerCase(),hit=x=>(x.label||x.name||"").toLowerCase().includes(t)||(x.concept_label||"").toLowerCase().includes(t);
  const byB=s.by==="beater"&&!t,shown=t?all.filter(hit):byB?[...own.filter(x=>(x.beats||[]).length),...all.filter(x=>(x.beats||[]).length)]:all.filter(x=>x.category===s.cat),groups=[];
  shown.forEach(x=>{const k=byB?"Beats "+(COVL[x.beats[0]]||x.beats[0]):x.concept_label||"Other";let g=groups.find(y=>y.k===k);if(!g)groups.push(g={k,list:[]});g.list.push(x)});
  const called=live(c)?LIVE.call_sheet.called:null;
  const line=x=>own.includes(x)?row(o,b,{custom:x.name},{on:s.custom===x.name,click:`CS.pickMine('${c}',${q(x.name)})`}):row(o,b,{kind:x.kind,play:x.id,personnel:x.kind==="run"?"R":"P"},{on:s.play===x.id,click:`CS.pick('${c}','${x.id}')`,called});
  const mine=(t?own.filter(hit):s.cat==="_mine"&&!byB?own:[]).map(x=>row(o,b,{custom:x.name},{on:s.custom===x.name,click:`CS.pickMine('${c}',${q(x.name)})`})).join("");
  const theirs=(t?cons.filter(hit):s.cat==="_con"&&!byB?cons:[]).map(x=>{const pers=x.formations[s.personnel]?s.personnel:Object.keys(x.formations)[0]||s.personnel;
    return row(o,b,{custom:`@${x.name}|${pers}|||`},{on:s.cname===x.name&&!!s.custom,click:`CS.pickCon('${c}',${cons.indexOf(x)})`})}).join("");
  const cols=(mine?`<section class="csbox"><h3>My plays</h3>${mine}</section>`:"")+(theirs?`<section class="csbox"><h3>My concepts</h3>${theirs}</section>`:"")+groups.map(g=>`<section class="csbox"><h3>${esc(g.k)}</h3>${g.list.map(line).join("")}</section>`).join("");
  const order=Object.keys(COVL).map(k=>"Beats "+COVL[k]);if(byB)groups.sort((a,b)=>order.indexOf(a.k)-order.indexOf(b.k));
  const view=`<span class="csby" role="group" aria-label="Group the plays"><button aria-pressed="${!byB}" onclick="CS.set('${c}','by','type')">By type</button><button aria-pressed="${byB}" onclick="CS.set('${c}','by','beater')" title="Passes grouped by the defense they beat best">By beater</button></span>`;
  return `<div class="cstabs">${view}${byB?"":cats.map(k=>`<button aria-pressed="${!t&&k.id===s.cat}" onclick="CS.cat('${c}','${k.id}')">${esc(k.label)} <small>${k.n}</small></button>`).join("")}<input type="search" id="csq" placeholder="Find a play" aria-label="Find a play" value="${esc(s.q||"")}" oninput="CS.find('${c}',this.value)"><select aria-label="Only plays from this formation" onchange="CS.set('${c}','only',this.value)"><option value="">Any formation</option>${o.formations.map(f=>`<option value="${esc(f.id)}" ${f.id===s.only?"selected":""}>${esc(f.label)}</option>`).join("")}</select></div>
    <div class="csback"><div class="cscols">${cols||`<p class="muted">No play matches this search.</p>`}</div><aside class="csplay">${chosen(c,all,action)}</aside></div>`}
/* le jeu choisi : schéma et réglages */
function chosen(c,all,action){
  const s=S(c),o=opts(c),b=book(c);
  const x=s.play&&all.find(y=>y.id===s.play);
  if(!x){
    if(s.cname&&s.custom&&s.custom[0]==="@")return chosenConcept(c,action);
    if(s.custom){const m=mineOf(b,{custom:s.custom})||{};return `<h4>${esc(s.custom)}</h4>${m.diagram?playSvg(m.diagram,true)+runLegend(m.diagram):""}<p class="muted">Your own play, run as you drew it (personnel ${esc(m.personnel||"")}).</p>${action}`}
    return `<p class="muted">Pick a play to see it drawn and to set its formation.</p>`}
  const rules=o.formation_rules||{},forms=o.formations.filter(f=>{const r=(rules[f.id]||{})[s.personnel];return r===undefined||r.includes(x.kind)}),d=b&&b.plays.find(y=>y.id===x.id);
  const fits=forms.filter(f=>!d||(d.formations||[]).includes(f.set)&&((d.formation_snaps||{})[f.set]||[]).includes(f.snap));
  const procs=((b||{}).my_procedures||[]),proc=procs.find(p=>"proc:"+p.name===s.formation);
  if(proc)s.personnel=proc.personnel;else if(s.formation&&!fits.some(f=>f.id===s.formation))s.formation="";
  const mo=(o.motions||[]).filter(m=>m.kinds.includes(x.kind)&&(proc||!m.formations||!s.formation||m.formations.includes(s.formation)));if(s.motion&&(proc&&proc.motion||!mo.some(m=>m.id===s.motion)))s.motion="";
  /* les tags et le tracé par défaut viennent du serveur ; sans procédure ni tag, c'est le jeu du livre tel quel */
  const probe=makeRef("book:"+x.id,s.personnel,s.formation,s.motion),info=cinfo(c,probe);
  const tags=keptTags(s,info),over=keptOver(s,info,proc),custom=proc||tags||over.some(Boolean)?makeRef("book:"+x.id,s.personnel,s.formation,s.motion,s.strength,tags,"","",...over):null;s.custom=custom;
  const g=custom?cdiag(c,custom):d&&d.diagram&&calledDiag(c,{play:x.id,formation:s.formation,personnel:s.personnel,motion:s.motion},d.diagram);
  const sel=(k,t,list,none)=>`<label>${t}<select onchange="CS.set('${c}','${k}',this.value)">${none?`<option value="">${none}</option>`:""}${list.map(y=>`<option value="${esc(y.id)}" ${y.id===s[k]?"selected":""} ${y.text?`title="${esc(y.text)}"`:""}>${esc(y.label)}</option>`).join("")}</select></label>`;
  const where=[...fits,...procs.map(p=>({id:"proc:"+p.name,label:`${p.name} (your procedure, ${p.personnel})`}))];
  return `<h4>${esc(x.label)}</h4>${g?playSvg(g,true)+runLegend(g):""}${custom&&g===false?cannot(c,custom,"This concept cannot be run like that."):""}${g&&g.motion_why?`<p class="muted">Motion not drawn from this formation: ${esc(g.motion_why)}.</p>`:""}<div class="csset">${proc?`<label>Personnel<span>${esc(proc.personnel)}, set by your procedure</span></label>`:sel("personnel","Personnel",o.personnel)}${sel("formation","Formation",where,"Best for the play")}${mo.length&&!(proc&&proc.motion)?sel("motion","Motion",mo,"None"):""}${sel("strength","Strength",[{id:"left",label:"Strong left"},{id:"right",label:"Strong right"}],"Staff decides")}${overRows(c,s,info,proc,sel)}${tagRows(c,s,info)}</div>${custom&&g===false?"":action}${d&&d.note?`<p class="muted">${esc(d.note)}</p>`:""}`}
/* shift, action du QB et protection : les listes viennent du serveur ; un choix qui n'existe plus pour ce jeu tombe. Une procédure qui a son shift le garde. */
const keptOver=(s,info,proc)=>[["shift","shifts"],["action","actions"],["protection","protections"]].map(([k,l])=>{if(k==="shift"&&proc&&proc.shift)return"";if(info&&s[k]&&!info[l].some(y=>y.id===s[k]))s[k]="";return s[k]||""});
const overRows=(c,s,info,proc,sel)=>!info?"":[["shift","Shift",info.shifts,"None",proc&&proc.shift],["action","Action",info.actions,"As the play is drawn"],["protection","Protection",info.protections,"Automatic"]].map(([k,t,list,none,off])=>list.length&&!off?sel(k,t,list,none):"").join("");
const cannot=(c,ref,text)=>{const r=cinfo(c,ref);return`<p class="muted">${esc(text)}${r&&r.why?" "+esc(r.why)+".":" Pick another formation or motion."}</p>`};
/* les tags : un choix par receveur libre, son tracé par défaut en tête ; ceux d'un joueur qui n'est plus libre tombent */
const keptTags=(s,info)=>Object.entries(s.tags||{}).filter(([l,r])=>r&&info&&l in info.tags).map(([l,r])=>l+"="+r).join("&");
const tagRows=(c,s,info)=>info&&Object.keys(info.tags).length?`<h4>Tags <button class="btn mini" onclick="routeGlossary()">Route glossary</button></h4>${Object.entries(info.tags).map(([l,def])=>{const cur=(s.tags||{})[l]||"",list=info.routes.includes(cur)||!cur?info.routes:[cur,...info.routes];
  return `<label>${esc(l)}<select onchange="CS.tag('${c}',${q(l)},this.value)"><option value="">Default (${esc(words(def))})</option>${list.map(r=>`<option value="${esc(r)}" ${r===cur?"selected":""}>${esc(words(r))}</option>`).join("")}</select></label>`}).join("")}`:"";
/* un concept à vous : mêmes réglages qu'un jeu du livre ; s.custom porte l'appel complet */
function chosenConcept(c,action){
  const s=S(c),o=opts(c),b=book(c),info0=conceptOf(b,s.cname);if(!info0)return `<p class="muted">Pick a play to see it drawn and to set its formation.</p>`;
  const procs=((b||{}).my_procedures||[]).filter(p=>(info0.procedures||[]).includes(p.name)),proc=procs.find(p=>"proc:"+p.name===s.formation);
  const pers=o.personnel.filter(p=>info0.formations[p.id]);
  if(!pers.length&&!procs.length){s.custom=null;return `<h4>${esc(info0.name)}</h4><p class="muted">No formation lets you run this concept. Create a procedure with your own alignment.</p>`}
  if(proc)s.personnel=proc.personnel;else if(!info0.formations[s.personnel]&&pers.length)s.personnel=pers[0].id;
  const fits=o.formations.filter(f=>(info0.formations[s.personnel]||[]).includes(f.id));if(!proc&&s.formation&&!fits.some(f=>f.id===s.formation))s.formation="";
  if(!pers.length&&!proc){s.formation="proc:"+procs[0].name;return chosenConcept(c,action)}
  const mo=(o.motions||[]).filter(m=>m.kinds.includes(info0.kind)&&(proc||!m.formations||!s.formation||m.formations.includes(s.formation)));if(s.motion&&(proc&&proc.motion||!mo.some(m=>m.id===s.motion)))s.motion="";
  const info=cinfo(c,makeRef(info0.name,s.personnel,s.formation,s.motion));
  s.custom=makeRef(info0.name,s.personnel,s.formation,s.motion,s.strength,keptTags(s,info),"","",...keptOver(s,info,proc));
  const g=cdiag(c,s.custom);
  const sel=(k,t,list,none)=>`<label>${t}<select onchange="CS.set('${c}','${k}',this.value)">${none?`<option value="">${none}</option>`:""}${list.map(y=>`<option value="${esc(y.id)}" ${y.id===s[k]?"selected":""}>${esc(y.label)}</option>`).join("")}</select></label>`;
  const where=[...fits,...procs.map(p=>({id:"proc:"+p.name,label:`${p.name} (your procedure, ${p.personnel})`}))];
  return `<h4>${esc(info0.name)}</h4>${g?playSvg(g,true)+runLegend(g):""}${g===false?cannot(c,s.custom,"Your concept cannot be run like that."):""}<div class="csset">${proc?`<label>Personnel<span>${esc(proc.personnel)}, set by your procedure</span></label>`:sel("personnel","Personnel",pers)}${sel("formation","Formation",where,pers.length?"Best for the concept":"")}${mo.length&&!(proc&&proc.motion)?sel("motion","Motion",mo,"None"):""}${sel("strength","Strength",[{id:"left",label:"Strong left"},{id:"right",label:"Strong right"}],"Staff decides")}${overRows(c,s,info,proc,sel)}${tagRows(c,s,info)}</div>${g===false?"":action}<p class="muted">Your own concept.</p>`}

/* ---------- défense (match et lundi) ---------- */
const PK={"4-3":"4-3","3-4":"3-4",nickel:"Nic",dime:"Dim","3-3-5":"335"},D0={d_personnel:"nickel",d_coverage:"cover_3",d_blitz:"none",d_front:"",d_tag1:"",d_tag2:"",press:false,show:false};
const DS=c=>live(c)?LS:wk.d,plain=t=>String(t||"").replace(/ \(yours.*$/,""),dlab=(list,id)=>plain((list.find(x=>x.id===id)||{}).label||String(id).replace(/^custom:/,"").replace(/:[^:]*$/,""));
const dkey=e=>JSON.stringify([e.personnel,e.front||"base",e.coverage,e.blitz||"none"]);
function ddetail(o,e){const t=(e.tags||[]).filter(Boolean);return [e.adjusted?PK[e.adjusted]+" on your sheet":"",e.front&&e.front!=="base"?dlab(o.front,e.front):"",e.blitz&&e.blitz!=="none"?dlab(o.blitz,e.blitz):"",e.press?"press":"",e.show?"show blitz":"",t.length?(t[1]?"sell out "+t[1]:"stop the "+t[0]):""].filter(Boolean).join(", ")}
function drow(o,e,x={}){const d=ddetail(o,e),n=x.called&&x.called[e.coverage+"|"+(e.blitz||"none")];
  return `<div class="csr"><button class="csl" onclick="${x.click}" title="${esc(e.personnel+" "+dlab(o.coverage,e.coverage)+(d?" ("+d+")":""))}"><i class="${e.blitz&&e.blitz!=="none"?"run":""}">${esc(PK[e.personnel]||e.personnel)}</i><b>${esc(dlab(o.coverage,e.coverage))}</b>${d?`<span>${esc(d)}</span>`:""}${tally(n&&n[0])}</button>${x.after||""}</div>`}
/* schémas demandés au serveur par lots, puis gardés */
function ddraw(c,list){const g=cache.ddiag=cache.ddiag||{},miss=[...new Set(list.map(dkey))].filter(k=>!(k in g));if(!miss.length)return;
  miss.forEach(k=>g[k]=null);api("/api/defense_calls?calls="+encodeURIComponent("["+miss.join(",")+"]")).then(r=>{miss.forEach((k,i)=>g[k]=r.diagrams[i]);redraw(c)}).catch(()=>{})}
const dsvg=(e,big)=>{const g=(cache.ddiag||{})[dkey(e)];return g?playSvg(g,big):`<div class="csblank"></div>`};
function callD(from,key,i){const p=LIVE&&LIVE.pending;if(!p||p.kind!=="defense")return;const e=from==="suggest"?p.suggest[i]:from==="now"?nowDef(p).list[i]:LIVE.call_sheet.defense[from][key][i];if(!e)return;
  const {label,detail:_,adjusted,...c}=e,f=fx();if(f.t1)c.tags=[f.t1,f.t2||null];if(f.press)c.press=true;liveSend({action:"call",call:c,...took()})}
/* composer un appel : personnel, front, couverture, pression, réglages */
function dfix(s,o){const has=(list,id)=>list.some(x=>x.id===id&&dfit(s,x));if(s.d_front&&!has(o.front||[],s.d_front))s.d_front="";if(!has(o.coverage,s.d_coverage))s.d_coverage="cover_3";if(!has(o.blitz,s.d_blitz))s.d_blitz="none"}
const dfit=(s,x)=>!x.personnel||(Array.isArray(x.personnel)?x.personnel.includes(s.d_personnel):x.personnel===s.d_personnel);
const dcall=s=>({personnel:s.d_personnel,coverage:s.d_coverage,blitz:s.d_blitz,tags:[s.d_tag1||null,s.d_tag1&&s.d_tag2||null],press:!!s.press,show:!!s.show,front:s.d_front||null});
function build(c,action){
  const s=DS(c),o=opts(c);dfix(s,o);const e=dcall(s);ddraw(c,[e]);
  const box=(t,rows)=>`<section class="csbox"><h3>${t}</h3>${rows}</section>`,opt=(on,k,v,t,sub)=>`<div class="csr"><button class="csl${on?" on":""}" aria-pressed="${!!on}" onclick="CS.dset('${c}','${k}',${q(v)})"><b>${esc(t)}</b>${sub?`<span>${esc(sub)}</span>`:""}</button></div>`;
  const list=(k,items)=>items.map(x=>opt(s[k]===x.id,k,x.id,x.label)).join("");
  return `<div class="csback"><div class="csgrid def">${box("Personnel",list("d_personnel",o.def_personnel))}${box("Coverage",list("d_coverage",o.coverage.filter(x=>dfit(s,x))))}
      ${box("Front",list("d_front",[{id:"",label:"Base"},...(o.front||[]).filter(x=>dfit(s,x))]))}${box("Pressure",list("d_blitz",o.blitz.filter(x=>dfit(s,x))))}
      ${box("Adjustments",opt(s.press,"press",!s.press,"Press coverage","man: jams the short, exposes the deep")+opt(s.show,"show",!s.show,"Show blitz",s.d_blitz==="none"?"bluff, they drop late":"they come from the line")
        +o.def_tags.first.map(t=>opt(s.d_tag1===t,"d_tag1",s.d_tag1===t?"":t,t==="run"?"Stop the run":"Stop the pass")).join("")+(s.d_tag1?o.def_tags.second[s.d_tag1].map(t=>opt(s.d_tag2===t,"d_tag2",s.d_tag2===t?"":t,"Sell out "+t,"riskier")).join(""):""))}</div>
    <aside class="csplay"><h4>${esc(dlab(o.coverage,e.coverage))}</h4>${dsvg(e,true)}<p class="muted">${esc([e.personnel,ddetail(o,e)].filter(Boolean).join(", "))}</p>${action}</aside></div>`}
function defense(l){
  const p=l.pending,o=l.options,kit=(l.kits||{})[l.user]||{},sh=l.call_sheet,D=sh.defense,side=LS.dside||"plan",label=k=>(sh.situations.find(s=>s.id===k)||{}).label||"";
  const toggle=`<div class="cssides" role="group" aria-label="Side of the sheet">${[["plan","Game plan"],["build","Build a call"]].map(([k,t])=>`<button aria-pressed="${side===k}" onclick="CS.dside('${k}')">${t}</button>`).join("")}</div>`;
  let body;
  if(side==="build")body=build("m","");
  else{const n=nowDef(p),empty=!Object.keys(D.mine).length;ddraw("m",n.list.slice(0,TOP));
    body=nowHtml(n,label(n.key),(e,i)=>`<button class="cscard${n.from==="mine"?"":" pen"}" onclick="CS.callD('now','',${i})">${dsvg(e)}<b><kbd>${i+1}</kbd>${esc(dlab(o.coverage,e.coverage))}</b><span>${esc([e.personnel,ddetail(o,e)].filter(Boolean).join(", "))}${tally(((D.called||{})[e.coverage+"|"+(e.blitz||"none")]||[])[0])}</span></button>`,
      (e,i)=>drow(o,e,{click:`CS.callD('now','',${i})`,called:D.called}),e=>drow(o,e,{click:`CS.callD('suggest','',${p.suggest.indexOf(e)})`,called:D.called}))+`${lookList(p.burned,"Your notebook on them:","good")}
      <div class="csgrid">${sh.situations.map(s=>{const from=(D.mine[s.id]||[]).length?"mine":"staff";return `<section class="csbox ${TONE[s.id]}${from==="mine"?"":" pen"}${sh.now.includes(s.id)?" now":""}"><h3>${esc(s.label)}</h3>${split(D[from][s.id]||[],e=>(e.blitz||"none")==="none",(e,i)=>drow(o,e,{click:`CS.callD('${from}','${s.id}',${i})`,called:D.called}),["Coverage","Pressure"])}</section>`}).join("")}</div>
      <p class="cskey">${empty?"You wrote no defensive sheet for this game, so your coordinator filled it in (blue ink). Write yours at the Monday coaches meeting.":"Black ink: your calls. Blue ink: added by your coordinator."} Gray box: blitz. Tally marks: calls in this game.</p>`}
  return `<div class="csheet" style="--team:${esc(kit.fill||"#1b2430")};--team-ink:${esc(kit.text||"#fff")}">${head("m","Your defense",`${ordinal(p.down)} & ${p.distance>=100-p.yard_line?"goal":p.distance} at ${ballOn(l,p)}, they send personnel ${esc(p.off_personnel)}`,toggle)}${focusBar(p,true)}<div class="csbody">${body}</div>
    <div class="row csfoot"><span class="row ml-auto">${side==="build"?`<button class="btn primary" onclick="liveCall()">Call Defense</button>`:""}<button class="btn" onclick="liveAuto()" title="The coordinator calls this play">Let the coordinator decide</button></span></div></div>`}
/* ---------- match : les grandes décisions (4e essai, onside kick, temps mort, discours), même papier que la feuille ---------- */
function options4(l,p){const spot=ballOn(l,p),fg=Math.min(99,Math.round(p.fg_probability*100));
  const out=[["go","Go for it",`${p.distance>=100-p.yard_line?"Score or lose the ball":`You need ${p.distance} yard${p.distance>1?"s":""}. Miss and they start at ${spot}`}`]];
  if(p.fg_probability>=.05||p.suggested==="fg")out.push(["fg","Field goal",`${p.fg_distance} yards, ${fg}% to make it`]);
  out.push(["punt","Punt",p.yard_line>=60?"Pin them deep":"Give the ball back, far away"]);return out.map(x=>[...x,x[0]===p.suggested])}
function choices(l,p){
  if(p.kind==="fourth")return{title:`4th & ${p.distance>=100-p.yard_line?"goal":p.distance}`,sub:p.diff===0?"Tied":p.diff>0?`You lead by ${p.diff}`:`You trail by ${-p.diff}`,tone:"d4",list:options4(l,p)};
  if(p.kind==="onside")return{title:"Kickoff",sub:`You trail by ${-p.diff}`,tone:"rz",list:[[true,"Onside kick",p.expected?"They expect it: about 1 in 10":"They don't expect it: almost 1 in 2, but a miss gives them midfield",!!p.suggested],...p.options.map(o=>[o.id,o.label,o.text,!p.suggested&&o.id===p.kick])]};
  if(p.kind==="kickoff")return{title:"Your kickoff",sub:p.diff===0?"Tied":p.diff>0?`You lead by ${p.diff}`:`You trail by ${-p.diff}`,tone:"d4",list:p.options.map(o=>[o.id,o.label,o.text,o.id===p.suggested])};
  if(p.kind==="punt_call")return{title:p.side==="punt"?"Your punt":"They punt",sub:`from ${ballOn(l,p)}`,tone:"d4",list:p.options.map(o=>[o.id,o.label,o.text,o.id===p.suggested])};
  if(p.kind==="penalty"){const at=s=>s.touchdown?"their touchdown counts":s.lost?`your ball at ${ballOn(l,{...p,yard_line:s.yard})}`:`they have ${ordinal(s.down)} & ${s.distance>=100-s.yard?"goal":s.distance} at ${ballOn(l,{...p,yard_line:s.yard})}`,how={incomplete:"The pass fell incomplete",throwaway:"The ball was thrown away",sack:`Sack, ${-p.gain} yards lost`}[p.result]||`${p.play==="run"?"The run":"The play"} went for ${p.gain} yard${Math.abs(p.gain)===1?"":"s"}`;
    return{title:`${p.foul} on ${p.offense}`,sub:how,tone:"d3",list:[[true,"Accept the penalty",`${p.yards} yards back and they replay the down: ${at(p.accept)}`,p.suggested],[false,"Decline it",`The play counts: ${at(p.decline)}`,!p.suggested]]}}
  if(p.kind==="timeout")return{title:"Timeout?",sub:`${fmtClock(p.clock)} left`,tone:"d3",list:[[true,"Call timeout",`Stops the clock. You have ${l.timeouts[l.user]} left`,true],[false,"Let it run","Keep your timeouts",false]]};
  return{title:"Halftime speech",sub:p.diff===0?"Tied":p.diff>0?`You lead by ${p.diff}`:`You trail by ${-p.diff}`,tone:"d1",list:[["calm","Calm","Wipes out the momentum, good or bad",p.diff>0],["motivate","Motivating","Momentum goes up",p.diff<=0],["harsh","Harsh","A big bet: big rise or big fall",false]],note:`Your captains' leadership (${p.lead}) helps the message get across.`}}
function decision(l){const p=l.pending,c=choices(l,p),kit=(l.kits||{})[l.user]||{};
  return `<div class="csheet" style="--team:${esc(kit.fill||"#1b2430")};--team-ink:${esc(kit.text||"#fff")}">${head("m",c.title,c.sub)}<div class="csbody"><section class="csnow ${c.tone}"><h3>Your decision</h3><div class="cscards big">${c.list.map((x,i)=>`<button class="cscard" onclick="CS.decide(${i})"><b><kbd>${i+1}</kbd>${esc(x[1])}</b><span>${esc(x[2])}</span>${x[3]?`<em>${p.kind==="halftime"?"Fits the score":"Your staff's advice"}</em>`:""}</button>`).join("")}</div></section>${c.note?`<p class="cskey">${esc(c.note)}</p>`:""}</div>
    <div class="row csfoot"><span class="row ml-auto"><button class="btn" onclick="liveAuto()">Let the staff decide</button></span></div></div>`}
function decide(i){const p=LIVE&&LIVE.pending;if(!p)return;const x=choices(LIVE,p).list[i];if(x)liveSend({action:"call",choice:x[0]})}
/* ce qu'on vient d'appeler en défense, en quelques mots (rappel à l'écran jusqu'au snap) */
const calledD=c=>dlab(LIVE.options.coverage,c.coverage)+", "+[c.personnel,ddetail(LIVE.options,c)].filter(Boolean).join(", ");
/* changement de jeu à la ligne : les quelques jeux que le QB peut crier (suggest.audibles) */
const audibles=list=>`<div class="csaud">${list.map(x=>`<button class="btn" onclick="liveSend({action:'call',call:${q({kind:x.kind,play:x.play})}})"><span class="muted">${x.kind==="run"?"Run":"Pass"}</span> <b>${esc(x.label)}</b></button>`).join("")}</div>`;

/* ---------- lundi : on écrit la feuille ---------- */
const isD=()=>wk.unit==="defense",data=()=>isD()?sheet.defense:sheet.sheet;
function week(){
  const el=document.getElementById("sheetCard");if(!el||!sheet)return;const o=sheet.options,b=book("w"),can=sheet.can||{offense:true,defense:true};
  wk.s=wk.s||{kind:"pass",personnel:"11",play:null,custom:null,formation:"",motion:"",tag:"",q:"",cat:"run"};wk.d=wk.d||{...D0};
  if(!can[wk.unit||"offense"])wk.unit=can.offense?"offense":"defense";
  const def=isD(),all=data(),word=def?"call":"play",nm=e=>def?dlab(o.coverage,e.coverage):nameOf(o,e);
  const box=(s,edit)=>{const list=all[s.id]||[];return `<section class="csbox ${TONE[s.id]}${wk.sit===s.id?" now":""}"><h3>${esc(s.label)}<small>${list.length} of ${sheet.max[s.id]}</small></h3>${split(list,e=>def?(e.blitz||"none")==="none":kindOf(o,b,e)==="run",(e,i)=>{const x={click:`CS.show('${s.id}',${i})`,after:`<button class="csx" aria-label="Remove ${esc(nm(e))}" title="Remove" onclick="CS.del('${s.id}',${i})">✕</button>`};return def?drow(o,e,x):row(o,b,e,x)},def?["Coverage","Pressure"]:["Runs","Passes"])}
    ${edit&&list.length<sheet.max[s.id]?`<div class="csr"><button class="csl add" onclick="CS.open('${s.id}')"><b>Add a ${word}</b></button></div>`:""}</section>`};
  const want=(sheet.default||{})[def?"defense":"offense"]||{},short=sheet.situations.some(s=>(all[s.id]||[]).length<(want[s.id]||1)),blank=!sheet.situations.some(s=>(all[s.id]||[]).length),sit=wk.sit&&sheet.situations.find(s=>s.id===wk.sit),full=sit&&(all[sit.id]||[]).length>=sheet.max[sit.id];
  const action=sit&&(full?`<p class="muted">This box is full (${sheet.max[sit.id]} ${word}s). Remove one to add another.</p>`:`<button class="btn primary" onclick="CS.add()">Add to ${esc(sit.label)}</button>`);
  const units=can.offense&&can.defense?`<div class="cssides" role="group" aria-label="Side of the ball">${[["offense","Offense"],["defense","Defense"]].map(([k,t])=>`<button aria-pressed="${(wk.unit||"offense")===k}" onclick="CS.unit('${k}')">${t}</button>`).join("")}</div>`:"";
  el.className="csheet csweek";
  el.innerHTML=sit?head("w","Play calling sheet",`${def?"defense":"offense"}, adding to ${esc(sit.label)}`,`<div class="cssides"><button onclick="CS.open(null)">Back to the sheet</button></div>`)+`<div class="csbody"><div class="cstarget">${box(sit,false)}</div>${def?build("w",action):allPlays("w",action)}</div>`
    :head("w","Play calling sheet",units?"":def?"defense":"offense",units+`<div class="cssides fill"><button onclick="CS.generate()" title="Your coordinator writes the whole sheet again for your next opponent, with what your players know best. It replaces your ${word}s.">Generate play calling sheet</button></div><label class="cssides fill" title="Every week, your coordinator writes the sheet for the next opponent. Once you change it yourself, it stays as you left it until the following week."><input type="checkbox" ${(sheet.auto||{})[def?"defense":"offense"]?"checked":""} onchange="CS.auto(this)"> Every week, automatically</label>`+(short?`<div class="cssides fill"><button onclick="CS.fill()" title="He adds ${word}s where a box is short of what a game needs. Yours stay.">Let the coordinator ${blank?"write":"complete"} the sheet</button></div>`:""))+`<div class="csbody"><p class="cskey">The more often a situation comes up, the more room it has: about 25 snaps a game on 1st down, 5 on 3rd & long. On Sunday this is the sheet you call from. In a simulated game your coordinator calls from it, picking by score, clock and what the other side shows. He uses his own ${word}s wherever a box is empty.
      ${def?"If the offense sends heavier or lighter personnel than you planned for, he keeps the call and changes the players. ":""}Part of every ${def?"defensive ":""}practice goes to these ${word}s: a short sheet gives each one more reps.</p>
      <div class="csgrid">${sheet.situations.map(s=>box(s,true)).join("")}</div></div>`}
async function save(next){try{sheet=await api("/api/call_sheet_set",{sheet:next,side:isD()?"defense":"offense"});week()}catch(e){toast(e.message,true)}}
const top0=()=>{const e=document.querySelector(".gdpanel");if(e)e.scrollTop=0};
const focusFind=()=>{const e=document.getElementById("csq");if(e){e.focus();e.setSelectionRange(e.value.length,e.value.length)}};
return{fx:setFx,dbl:setDbl,mu:setMu,took,focused:c=>{const f=fx();if(f.t1)c.tags=[f.t1,f.t2||null];if(f.press)c.press=true;if(f.tag&&c.kind==="pass"&&!c.tag)c.tag=f.tag;if(f.tag&&c.custom&&c.custom[0]==="@")c.custom=maxed(c.custom);if(f.strength&&!c.strength&&!c.custom)c.strength=f.strength;return c},offense,kick,defense,decision,decide,calledD,audibles,call,callD,lab:nameOf,
  key(n){const p=LIVE&&LIVE.pending;if(!p)return false;if(p.kind==="defense"){if((LS.dside||"plan")!=="plan")return false;if(n<=TOP)callD("now","",n-1);return true}if(["fourth","punt_call","onside","kickoff","timeout","penalty","halftime"].includes(p.kind)){decide(n-1);return true}if(p.kind==="offense"&&nhOnly(p)){if(p.nh_calls[n-1])call("nh","",n-1);return true}if(p.kind!=="offense"||(LS.side||"plan")!=="plan")return false;if(n<=TOP&&nowPlays(p).list[n-1])call('now','',n-1);return true},
  side(c,k){LS.side=k;redraw(c);top0()},cat(c,k){const s=S(c);s.cat=k;s.q="";redraw(c)},find(c,v){S(c).q=v;redraw(c);focusFind()},set(c,k,v){S(c)[k]=v;redraw(c)},
  pick(c,id){const s=S(c),o=opts(c),again=s.play===id;if(!again){s.tags={};s.shift=s.action=s.protection=""}s.play=id;s.cname=null;if(!again)s.custom=null;if(s.only)s.formation=s.only;s.kind=o.run.some(x=>x.id===id)?"run":"pass";if(s.kind==="run")s.tag="";if(again&&live(c))liveCall();else{redraw(c);const a=document.querySelector(".csplay");if(a&&matchMedia("(max-width:640px)").matches)a.scrollIntoView({block:live(c)?"start":"center"})}},
  pickMine(c,name){const s=S(c);s.custom=name;s.play=s.cname=null;redraw(c)},
  tag(c,lab,route){const s=S(c);s.tags={...(s.tags||{}),[lab]:route};redraw(c)},
  pickCon(c,i){const s=S(c),name=cache.playbook.my_concepts[i].name;if(live(c)&&s.cname===name&&s.custom){liveCall();return}if(s.cname!==name){s.tags={};s.shift=s.action=s.protection=""}s.cname=name;s.custom="@"+name;s.play=null;redraw(c)},
  dset(c,k,v){const s=DS(c);s[k]=v;if(k==="d_tag1")s.d_tag2="";redraw(c)},dside(k){LS.dside=k;renderLive();top0()},unit(k){wk.unit=k;wk.sit=null;week()},
  async load(){sheet=await api("/api/call_sheet");wk.sit=null;week()},
  open(k){wk.sit=k;if(wk.s){wk.s.play=wk.s.custom=null;wk.s.q=""}week();const e=document.getElementById("sheetCard");if(e)e.scrollIntoView({block:"start"})},
  add(){const s=wk.s,list=data()[wk.sit]||[],put=(e,eq)=>{if(list.some(x=>eq(x,e))){toast(`This ${isD()?"call":"play"} is already in the box`,true);return}save({...data(),[wk.sit]:[...list,e]})};
    if(isD())return put(dcall(wk.d),(a,b)=>dkey(a)===dkey(b)&&!!a.press===!!b.press&&!!a.show===!!b.show&&String((a.tags||[]).filter(Boolean))===String(b.tags.filter(Boolean)));
    if(!s.play&&!s.custom){toast("Pick a play first",true);return}
    put(s.custom?{custom:s.custom}:{personnel:s.personnel,kind:s.kind,play:s.play,tag:s.kind==="pass"?s.tag:"",formation:s.formation,motion:s.motion,strength:s.strength||""},same)},
  del(k,i){save({...data(),[k]:data()[k].filter((_,j)=>j!==i)})},
  show(k,i){const e=data()[k][i];if(isD()){wk.d={d_personnel:e.personnel,d_coverage:e.coverage,d_blitz:e.blitz||"none",d_front:e.front||"",d_tag1:(e.tags||[])[0]||"",d_tag2:(e.tags||[])[1]||"",press:e.press,show:e.show};CS.open(k)}else if(!e.custom&&typeof showPlay==="function"){if(e.formation||e.motion)askDiag(e).then(r=>showPlay(e.play,r[e.play])).catch(()=>showPlay(e.play));else showPlay(e.play)}},
  async generate(){const side=isD()?"defense":"offense";
    if(Object.values(data()).some(l=>l.length)&&!await uiConfirm(`Write the whole ${side} sheet again? The ${side==="defense"?"call":"play"}s in it are replaced.`))return;
    try{toast("Your coordinator is writing…");sheet=await api("/api/call_sheet_fill",{side,replace:true});week()}catch(e){toast(e.message,true)}},
  async auto(box){const side=isD()?"defense":"offense",on=box.checked;
    if(on&&Object.values(data()).some(l=>l.length)&&!await uiConfirm(`Your coordinator writes the ${side} sheet now, and again every week. The ${side==="defense"?"call":"play"}s in it are replaced.`)){box.checked=false;return}
    try{if(on)toast("Your coordinator is writing…");sheet=await api("/api/call_sheet_auto",{side,on});week()}catch(e){box.checked=!on;toast(e.message,true)}},
  async fill(){try{toast("Your coordinator is writing…");sheet=await api("/api/call_sheet_fill",{side:isD()?"defense":"offense"});week()}catch(e){toast(e.message,true)}}}})();
