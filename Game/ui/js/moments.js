/* ---------- moments à vivre : conférences de presse rares et rituels de l'équipe (Game/moments.py, pressroom.py, rituals.py) ---------- */
const MOM={list:[],cur:null,seen:new Set(),busy:false,back:null};
/* le visage d'un journaliste : ses initiales, toujours de la même couleur */
const pressFace=n=>{const w=String(n||"?").split(" "),h=[...String(n||"")].reduce((a,c)=>(a*31+c.charCodeAt(0))%360,7);return`<span class="pface" style="background:hsl(${h} 42% 38%)" aria-hidden="true">${esc(w.map(x=>x[0]).join("").slice(0,2))}</span>`};
const pressWho=q=>q.speaker?`<div class="pwho">${pressFace(q.speaker)}<div><b>${esc(q.speaker)}</b> <span class="muted">${esc(q.outlet)}</span><div class="muted fs12">${esc(q.mood||"")}</div></div></div>`:"";
/* appelé après chaque rafraîchissement : un moment nouveau s'ouvre tout seul une fois, puis reste sur la page Saison */
async function momentsCheck(){
  if(!S||S.phase==="setup"||(S.job&&S.job.running)||(typeof LIVE!=="undefined"&&LIVE)||document.getElementById("honors")||document.getElementById("moment"))return;
  let d;try{d=await api("/api/moments")}catch(e){return}
  MOM.list=d.waiting;if(!!NAV_BADGE.season!==d.waiting.length>0){if(d.waiting.length)NAV_BADGE.season=d.waiting.length;else delete NAV_BADGE.season;renderNav()}
  const m=d.waiting.find(x=>!MOM.seen.has(x.id));if(m&&!document.getElementById("honors"))momentOpen(m)}
const momentsCard=()=>MOM.list.length?`<div class="card">${MOM.list.map(m=>`<p class="row my4"><b>${m.kind==="press"?"The press is waiting":esc(m.title)}</b> <span class="muted">${m.kind==="press"?esc(m.title):"Your team is waiting for an answer"}</span> <button class="btn primary ml-auto" onclick="momentOpen(MOM.list.find(x=>x.id==='${m.id}'))">${m.kind==="press"?"Take the questions":"Go"}</button></p>`).join("")}</div>`:"";
function momentOpen(m){if(!m)return;MOM.cur=m;MOM.seen.add(m.id);if(!document.getElementById("moment"))MOM.back=document.activeElement;momentDraw()}
function momentDraw(after){
  let el=$("#moment");if(!el){el=document.createElement("div");el.id="moment";el.setAttribute("role","dialog");el.setAttribute("aria-modal","true");document.body.append(el)}
  const m=MOM.cur;
  el.className=m.kind;
  el.innerHTML=`<div class="mom"><p class="where">${esc([m.place,m.steps>1?`question ${m.step} of ${m.steps}`:""].filter(Boolean).join(", "))}</p><h1>${esc(m.title)}</h1>
    ${after?`<p class="said">“${esc(after.said)}”</p><p class="line">${esc(after.line)}</p>${after.effects.length?`<p>${after.effects.map(e=>`<span class="chip ${e.good?"good":"bad"}">${esc(e.text)}</span>`).join(" ")}</p>`:""}<p><button class="btn primary" id="momNext" onclick="momentNext()">${after.next?"Next question":"Leave"}</button></p>`
     :`${pressWho(m)}<p class="ask">${m.kind==="press"?`“${esc(m.text)}”`:esc(m.text)}</p><div class="opts">${m.options.map(o=>`<button class="btn" onclick="momentAnswer(${o.id})">${esc(o.text)}${o.hints.length?`<span class="hints">${hintList(o.hints)}</span>`:""}</button>`).join("")}</div>
      <p class="foot">${m.delegate?`<button class="btn" onclick="momentDelegate()">Send ${esc(m.delegate)} instead</button>`:""}<button class="btn" onclick="momentClose()">Later</button></p>`}</div>`;
  el.style.display="block";el.scrollTop=0;const b=el.querySelector(after?"#momNext":".opts .btn");if(b)b.focus({preventScroll:true})}
async function momentAnswer(i){if(MOM.busy)return;MOM.busy=true;const said=MOM.cur.options[i].text;
  try{const r=await api("/api/moment_answer",{id:MOM.cur.id,choice:i});MOM.after=r;momentDraw({...r,said})}catch(e){toast(e.message,true);momentClose()}finally{MOM.busy=false}}
function momentNext(){const n=MOM.after&&MOM.after.next;MOM.after=null;if(n){MOM.cur=n;momentDraw()}else momentClose(true)}
async function momentDelegate(){if(MOM.busy)return;MOM.busy=true;try{const r=await api("/api/moment_delegate",{id:MOM.cur.id});toast(r.line);momentClose(true)}catch(e){toast(e.message,true)}finally{MOM.busy=false}}
function momentClose(done){const el=$("#moment");if(el)el.remove();MOM.cur=null;if(done)cache={};if(tab==="season"||tab==="locker")render2();if(MOM.back&&MOM.back.isConnected&&MOM.back.focus)MOM.back.focus();momentsCheck()}
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&document.getElementById("moment")&&!document.getElementById("tut")){e.preventDefault();momentClose(!!MOM.after)}});
