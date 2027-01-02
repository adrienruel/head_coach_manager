/* ---------- Play designer : votre formation, un jeu, les tracés libres (Game/play_designer.py) ---------- */
let DSG=null;                                   // survit au rafraîchissement qui suit un test (cache est alors vidé)
async function vDesigner(){
  try{
    if(!DSG||DSG.team!==S.team){
      const m=await api("/api/designer");
      DSG={team:S.team,meta:m,design:{...m.start,play:"smash",side:"left",choice:0,changes:{},shift:{},anchor:"snap"},name:"",fname:"",pname:"",step:"start"};
    }else{const m=await api("/api/designer?personnel="+DSG.design.personnel);DSG.meta.saved=m.saved;DSG.meta.my_formations=m.my_formations;DSG.meta.my_procedures=m.my_procedures;DSG.meta.my_concepts=m.my_concepts}
    DSG.result=await api("/api/designer_result");
  }catch(e){toast(e.message,true);return}
  await dsgPreview();
}
async function dsgPreview(){
  dsgStop();const {shift,shift_call,motion,...bare}=DSG.design,play=dsgTool()==="play";                                       // une formation ou un concept se travaille sans shift ni motion
  try{DSG.prev=await api("/api/designer_preview",{design:play?DSG.design:bare,front:DSG.front});DSG.design=play?DSG.prev.design:{...DSG.prev.design,shift,...(shift_call?{shift_call}:{}),...(motion?{motion}:{})}}catch(e){toast(e.message,true)}
  if(DSG.prev)dsgDraw();
}
function dsgSet(k,v){DSG.design[k]=v;if(k==="side")DSG.design.choice=0;dsgPreview()}
const dsgTool=()=>["formation","concept","play"].includes(CUS.tool)?CUS.tool:"play";

/* ---- la procédure, étape par étape : départ, shift, motion, puis le concept sur l'alignement au snap ---- */
const DSG_STEPS=[["start","Formation"],["shift","Shift"],["motion","Motion"],["concept","Try a concept"]];
const dsgStep=()=>dsgTool()==="play"?DSG.step||"start":"start";
function dsgGo(s){DSG.step=s;DSG.drawing=null;dsgStop();dsgDraw()}
/* places à l'étape affichée */
function dsgAt(){const s=dsgStep(),d=DSG.design,p=DSG.prev,base=Object.fromEntries(d.spots.map(x=>[x[0],[x[2],x[3]]]));
  return dsgTool()!=="play"?base:s==="shift"?{...base,...d.shift}:s==="motion"?p.aligned||base:s==="concept"?p.at||base:base}
/* motion dessinée : « path:joueur:départ;point;point! » */
function dsgMo(){const m=DSG.design.motion||"";if(!m.startsWith("path:"))return null;const [,label,b]=m.split(":"),stops=b.endsWith("!");return{label,stops,pts:b.replace("!","").split(";").map(q=>q.split(",").map(Number))}}
function dsgMoSet(label,pts,stops){const at=(DSG.prev.aligned||{})[label]||[0,0];DSG.mover=label;DSG.stops=stops;if(pts.length)DSG.design.motion=`path:${label}:${[at,...pts].map(q=>q.join(",")).join(";")}${stops?"!":""}`;else delete DSG.design.motion;dsgPreview()}
function dsgMover(label){const m=dsgMo();if(m&&m.label===label||DSG.mover===label&&!m)return;DSG.mover=label;delete DSG.design.motion;dsgPreview()}
function dsgMoPoint(dx,dy){const m=dsgMo(),lab=m?m.label:DSG.mover,half=v=>Math.round(v*2)/2;if(!lab){toast("Tap the player who goes in motion first",true);return}
  const pts=m?m.pts.slice(1):[];if(pts.length>=DSG.meta.max_motion){toast(`${DSG.meta.max_motion} points at most`,true);return}
  pts.push([Math.max(-12,Math.min(-1.5,half(dx))),Math.max(-22,Math.min(22,half(dy)))]);dsgMoSet(lab,pts,m?m.stops:!!DSG.stops)}
function dsgMoUndo(){const m=dsgMo();if(m)dsgMoSet(m.label,m.pts.slice(1,-1),m.stops)}
function dsgMoStops(v){const m=dsgMo();DSG.stops=v;if(m)dsgMoSet(m.label,m.pts.slice(1),v);else dsgDraw()}
function dsgMoBook(v){DSG.mover=null;if(v)DSG.design.motion=v;else delete DSG.design.motion;dsgPreview()}
/* « Bounce to ... » : le départ est calculé depuis la formation d'arrivée ; en le quittant, on revient à cette formation */
const dsgFrom=()=>(DSG.design.shift_call||"").startsWith("from:");
function dsgGoal(lab){const d=DSG.design;for(const s of d.spots)if((!lab||s[0]===lab)&&(d.shift||{})[s[0]])[s[2],s[3]]=d.shift[s[0]]}
function dsgShiftCall(v){const d=DSG.design;if(dsgFrom())dsgGoal();d.shift={};if(v)d.shift_call=v;else delete d.shift_call;dsgPreview()}
function dsgNoShift(lab){if(dsgFrom())dsgGoal(lab);delete DSG.design.shift_call;if(lab)delete DSG.design.shift[lab];else DSG.design.shift={};dsgPreview()}
async function dsgSaveProcedure(){try{DSG.meta.my_procedures=(await api("/api/designer_procedure_save",{name:DSG.pname,design:DSG.design})).my_procedures;toast("Procedure saved");dsgDraw()}catch(e){toast(e.message,true)}}
async function dsgDeleteProcedure(i){try{DSG.meta.my_procedures=(await api("/api/designer_procedure_delete",{name:DSG.meta.my_procedures[i].name})).my_procedures;dsgDraw()}catch(e){toast(e.message,true)}}
/* une procédure reprise garde le concept en cours : on enchaîne les jeux qui se ressemblent */
async function dsgOpenProcedure(i){const {name,plays,seen,expected,shift_name,...f}=dsgCopy(DSG.meta.my_procedures[i]);
  try{DSG.meta=await api("/api/designer?personnel="+f.personnel);const d=DSG.design;delete d.motion;delete d.shift_call;Object.assign(d,{shift:{}},f,{changes:{},choice:0,anchor:"snap"});DSG.pname=name;DSG.name="";DSG.mover=null;DSG.step="concept";dsgPreview()}catch(e){toast(e.message,true)}}
/* l'action entière : shift, une pause, motion, puis les tracés */
function dsgStop(){if(DSG&&DSG.anim){cancelAnimationFrame(DSG.anim);DSG.anim=0}}
function dsgWatch(){
  dsgStop();DSG.step="concept";DSG.drawing=null;dsgDraw();const svg=$("#dsgfield"),p=DSG.prev,d=DSG.design,v=DSG.view;if(!svg)return;
  const along=(pts,u)=>{const L=pts.slice(1).map((q,i)=>Math.hypot(q[0]-pts[i][0],q[1]-pts[i][1])),T=L.reduce((a,b)=>a+b,0)||1;let s=Math.max(0,Math.min(1,u))*T,i=0;while(i<L.length-1&&s>L[i])s-=L[i++];const k=L[i]?s/L[i]:1;return[pts[i][0]+(pts[i+1][0]-pts[i][0])*k,pts[i][1]+(pts[i+1][1]-pts[i][1])*k]};
  const S=Object.keys(d.shift||{}).length?1.3:0,H=S?.7:0,M=p.paths.length?1.5:0,A=.7,R=2.4,t0=performance.now(),el={};
  svg.querySelectorAll("g[data-lab]").forEach(g=>el[g.dataset.lab]=g);
  const tick=now=>{const t=(now-t0)/1000;if(!svg.isConnected){DSG.anim=0;return}
    for(const [lab,,x,y] of d.spots){const a=p.aligned[lab]||[x,y],mo=p.paths.find(q=>q.label===lab),r=p.routes.find(q=>q.label===lab),at=p.at[lab]||a;let q;
      if(t<A+S)q=S?along([[x,y],...((p.shifts||[]).find(z=>z.label===lab)||{pts:[a]}).pts],(t-A)/S):[x,y];else if(t<A+S+H+M)q=mo?along([a,...mo.pts],(t-A-S-H)/(M||1)):a;else q=r&&r.pts.length?along([at,...r.pts],(t-A-S-H-M-(M?0:.3))/R):at;
      if(el[lab])el[lab].setAttribute("transform",`translate(${v.W-v.mid-q[1]} ${v.top-q[0]})`)}
    if(t<A+S+H+M+R+.9)DSG.anim=requestAnimationFrame(tick);else{DSG.anim=0;dsgDraw()}};
  DSG.anim=requestAnimationFrame(tick);
}
const dsgCopy=x=>JSON.parse(JSON.stringify(x));
function dsgPlay(v){
  const d=DSG.design;d.changes={};d.choice=0;DSG.drawing=null;
  if(v.startsWith("c:")){const {mastery,...c}=DSG.meta.my_concepts.find(x=>x.name===v.slice(2));d.concept=dsgCopy(c)}else{delete d.concept;d.play=v}
  dsgPreview();
}

/* ---- concepts créés : la liste des rôles est l'ordre de lecture du QB ---- */
function dsgNewConcept(){
  let n=1;const used=(DSG.meta.my_concepts||[]).map(x=>x.name);while(used.includes(n>1?"New concept "+n:"New concept"))n++;
  DSG.design.concept={name:n>1?"New concept "+n:"New concept",depth:"auto",play_action:false,rollout:false,protection:"auto",others:"default",roles:[{who:"n1",route:"slant",need:"any"},{who:"n2",route:"flat",need:"any"}]};
  DSG.design.changes={};DSG.drawing=null;dsgPreview();
}
/* une course du livre, ouverte avec les réglages de l'éditeur dans une formation où elle marche : le joueur part de là */
async function dsgBookRun(id){
  const b=DSG.meta.run_options.book.find(x=>x.id===id);if(!b)return;
  await dsgPreset(b.personnel,b.formation);
  DSG.design.concept=dsgCopy(b.concept);DSG.design.changes={};DSG.design.choice=0;DSG.drawing=null;await dsgPreview();
  if((DSG.prev.errors||[]).length){DSG.design.side=DSG.design.side==="left"?"right":"left";await dsgPreview()}          // elle ne se monte parfois que d'un côté (tight end, receveur en motion)
}
/* option : le trou suit la façon de jouer (le back court dedans ou au large) */
function dsgOpt(v){const c=DSG.design.concept,r=DSG.meta.run_options;if(v)c.opt=v;else delete c.opt;delete c.rpo;delete c.give;c.carrier="back";c.read="none";
  const wide=r.wide_opts.includes(v);if(v&&wide!==r.wide_holes.includes(c.hole))c.hole=wide?"edge":"guard";DSG.drawing=null;dsgPreview()}
function dsgRpo(v){const c=DSG.design.concept,r=DSG.meta.run_options;if(v){c.rpo=v;delete c.opt;delete c.give;c.carrier="back";c.read="none";c.action="straight";if(r.wide_holes.includes(c.hole))c.hole="guard"}else delete c.rpo;DSG.drawing=null;dsgPreview()}
function dsgNewRunConcept(){
  let n=1;const used=(DSG.meta.my_concepts||[]).map(x=>x.name);while(used.includes(n>1?"New run "+n:"New run"))n++;
  DSG.design.concept={kind:"run",name:n>1?"New run "+n:"New run",hole:"b",scheme:"inside_zone",pullers:"none",action:"straight",carrier:"back",read:"none",roles:[]};
  DSG.design.changes={};DSG.drawing=null;dsgPreview();
}
/* porteur : le jet est proposé d'abord à un receveur, la remise à un back, et on peut changer ; sa tâche et sa règle s'effacent */
function dsgCarrier(v){const c=DSG.design.concept,back=DSG.meta.run_options.backs.includes(v);c.carrier=v;c.roles=c.roles.filter(x=>x.who!==v);if(c.line){delete c.line[v];if(!Object.keys(c.line).length)delete c.line}
  if(v!=="back")c.read="none";if(v==="qb"||back&&["jet","reverse"].includes(c.give))delete c.give;else if(!back&&!["jet","reverse"].includes(c.give))return dsgGive("jet");DSG.drawing=null;dsgPreview()}
function dsgGive(v){const c=DSG.design.concept;if(v==="handoff")delete c.give;else{c.give=v;c.hole="edge";c.action="straight"}DSG.drawing=null;dsgPreview()}
function dsgConcept(k,v){DSG.design.concept[k]=v;DSG.drawing=null;dsgPreview()}
/* une protection de bootleg a besoin du rollout (et la naked, de la fausse remise) : on les coche avec elle */
/* protection personnalisée : « custom:ligne:back:te » */
function dsgCustomPro(c){const p=(c.protection||"").split(":");return p[0]==="custom"?{line:p[1],back:p[2],te:p[3]}:null}
function dsgCustomSet(k,v){const c=DSG.design.concept,p=dsgCustomPro(c);if(!p)return;p[k]=v;c.protection=`custom:${p.line}:${p.back}:${p.te}`;DSG.drawing=null;dsgPreview()}
function dsgProtection(v){const c=DSG.design.concept,o=DSG.meta.concept_options.protections[v]||{};c.protection=v==="custom"?DSG.meta.concept_options.custom_protection.default:v;if(o.rollout)c.rollout=true;if(o.fake)c.play_action=true;DSG.drawing=null;dsgPreview()}
/* tâche d'un receveur ou d'un back ; vide : ce que le moteur lui fait faire d'office */
function dsgTask(who,job){
  const c=DSG.design.concept,x=c.roles.find(z=>z.who===who);
  if(!job)c.roles=c.roles.filter(z=>z.who!==who);else if(x)x.job=job;
  else if(c.roles.length>=DSG.meta.concept_options.max_roles){toast(`${DSG.meta.concept_options.max_roles} tasks at most`,true);dsgDraw();return}
  else c.roles.push({who,job,need:"any"});
  dsgFirstNeed();DSG.drawing=null;dsgPreview();
}
/* front adverse montré sur le dessin */
function dsgFront(v){DSG.front=v;dsgPreview()}
/* qui est couvert, qui tire, qui reste libre : la même course contre plusieurs fronts */
function dsgFronts(){
  const p=DSG.prev;if(!p.fronts)return"";const list=a=>a.length?a.map(esc).join(", "):"nobody",changed=k=>new Set(p.compare.map(x=>x[k].join())).size>1;
  return `<div class="card"><h2>Against the front</h2>
    <p class="muted fs12">The blocks come from the engine: this is what your players will do. Pick a front to see it on the drawing.</p>
    <label class="muted">Front on the drawing <select onchange="dsgFront(this.value)">${p.fronts.map(f=>`<option value="${esc(f.id)}" ${f.id===p.front.id?"selected":""}>${esc(f.label)}</option>`).join("")}</select></label>
    <table class="infotab" style="margin-top:8px"><thead><tr><th>Front</th><th>Covered</th><th>Linemen who pull</th><th>No blocker at the snap</th></tr></thead><tbody>${p.compare.map(x=>`<tr><td><a href="#" onclick="dsgFront('${esc(x.front)}');return false">${x.front===p.front.id?`<b>${esc(x.label)}</b>`:esc(x.label)}</a></td><td>${list(x.covered)}</td><td>${list(x.pulls)}</td><td>${list(x.free)}</td></tr>`).join("")}</tbody></table>
    <p class="muted fs12">${changed("pulls")?"The front changes who pulls: your blockers read it. ":""}Covered: a defender lines up on him. Defenders without a blocker are left for the pullers, the lead blocker and the double teams that climb, or for the ball carrier to beat.</p></div>`;
}
/* règle de bloc d'un joueur ; « auto » n'est pas gardé : le concept reste celui d'avant */
function dsgRule(who,rule){
  const c=DSG.design.concept,line={...(c.line||{})};
  if(rule==="auto")delete line[who];else line[who]=rule;
  if(Object.keys(line).length)c.line=line;else delete c.line;
  if(rule!=="auto")c.roles=c.roles.filter(x=>x.who!==who);                     // une règle ou une tâche, pas les deux
  dsgFirstNeed();DSG.drawing=null;dsgPreview();
}
function dsgRole(i,k,v){
  if(k==="route"&&v==="draw"){DSG.drawing={role:i,pts:[],settle:false};dsgDraw();return}
  const role=DSG.design.concept.roles[i],ro=DSG.meta.run_options;role[k]=v;
  if(k==="who"&&DSG.design.concept.kind==="run"&&ro.line.includes(v)&&!ro.line_jobs.includes(role.job))role.job="hinge";       // un lineman ne fait que fermer ou bloquer
  DSG.drawing=null;dsgPreview();
}
function dsgAddRole(){
  const r=DSG.design.concept.roles,at=DSG.prev.who||{},taken=r.map(x=>at[x.who]);
  const unused=Object.keys(DSG.meta.concept_options.who).filter(w=>!r.some(x=>x.who===w)&&!(DSG.design.concept.line||{})[w]);
  const who=unused.find(w=>at[w]&&!taken.includes(at[w]))||unused[0];             // d'abord un joueur que cette formation a vraiment
  r.push(DSG.design.concept.kind==="run"?{who,job:"block",need:"any"}:{who,route:"hitch",need:"any"});DSG.drawing=null;dsgPreview();
}
function dsgDelRole(i){DSG.design.concept.roles.splice(i,1);dsgFirstNeed();DSG.drawing=null;dsgPreview()}
/* le premier rôle n'a personne à côté de qui se placer : « next to the first role » lui est retiré */
const dsgFirstNeed=()=>{const r=DSG.design.concept.roles;if(r.length&&r[0].need==="near")r[0].need="any"};
function dsgMoveRole(i){const r=DSG.design.concept.roles;[r[i-1],r[i]]=[r[i],r[i-1]];dsgFirstNeed();DSG.drawing=null;dsgPreview()}
async function dsgSaveConcept(){
  try{const r=await api("/api/designer_concept_save",{concept:DSG.design.concept});DSG.meta.my_concepts=r.my_concepts;DSG.meta.saved=r.saved;delete cache.playbook;delete cache.cdiag;toast("Concept saved");dsgPreview()}catch(e){toast(e.message,true)}
}
async function dsgDeleteConcept(i){
  try{DSG.meta.my_concepts=(await api("/api/designer_concept_delete",{name:DSG.meta.my_concepts[i].name})).my_concepts;delete cache.playbook;dsgDraw()}catch(e){toast(e.message,true)}
}
function dsgOpenConcept(i){dsgPlay("c:"+DSG.meta.my_concepts[i].name)}

/* ---- tracé dessiné : on clique les points sur le terrain, mesurés depuis le joueur du rôle ---- */
function dsgDrawLabel(){
  const w=DSG.drawing;if(!w)return null;
  if(w.label)return w.label;
  const labs=Object.keys(DSG.prev.core);return labs[w.role]||null;
}
function dsgApplyDrawing(){
  const w=DSG.drawing;if(!w.pts.length)return;
  const route="path:"+w.pts.map(p=>p.join(",")).join(";")+(w.settle?"!":"");
  if(w.label)DSG.design.changes[w.label]=route;else DSG.design.concept.roles[w.role].route=route;
  dsgPreview();
}
function dsgPoint(dx,dy){
  const w=DSG.drawing,lab=dsgDrawLabel();
  if(!lab){toast("This role has no player on this formation: change the role first",true);return}
  if(w.pts.length>=DSG.meta.concept_options.max_waypoints){toast("4 points at most",true);return}
  const s=[lab,"",...DSG.prev.at[lab]], half=v=>Math.round(v*2)/2, cl=(v,a,b)=>Math.max(a,Math.min(b,v));
  w.pts.push([cl(half(dx-s[2]),0,40),cl(half((dy-s[3])*DSG.prev.inward[lab]),-30,30)]);
  dsgApplyDrawing();
}
function dsgDrawStart(label){DSG.drawing={label,pts:[],settle:false};dsgDraw()}
function dsgRoute(label,route){if(route==="draw"){dsgDrawStart(label);return}DSG.drawing=null;if(route)DSG.design.changes[label]=route;else delete DSG.design.changes[label];dsgPreview()}
async function dsgPreset(personnel,formation){
  try{const m=await api(`/api/designer?personnel=${personnel}&formation=${formation}`);DSG.meta=m;delete DSG.design.motion;if(DSG.design.shift_call&&personnel!==DSG.design.personnel)delete DSG.design.shift_call;Object.assign(DSG.design,m.start,{changes:{},shift:{}});DSG.mover=null;await dsgPreview()}catch(e){toast(e.message,true)}
}
async function dsgTest(){try{await api("/api/designer_test",{design:DSG.design});watchJob()}catch(e){toast(e.message,true)}}
async function dsgSave(){
  try{DSG.meta.saved=(await api("/api/designer_save",{name:DSG.name,design:DSG.design})).saved;delete cache.playbook;delete cache.cdiag;dsgDraw();toast("Play saved");if((await api("/api/designer_label",{})).started)watchJob()}catch(e){toast(e.message,true)}
}
async function dsgDelete(i){
  try{DSG.meta.saved=(await api("/api/designer_delete",{name:DSG.meta.saved[i].name})).saved;delete cache.playbook;delete cache.cdiag;dsgDraw()}catch(e){toast(e.message,true)}
}
async function dsgSaveFormation(){
  try{DSG.meta.my_formations=(await api("/api/designer_formation_save",{name:DSG.fname,design:DSG.design})).my_formations;toast("Formation saved");dsgDraw()}catch(e){toast(e.message,true)}
}
async function dsgDeleteFormation(i){
  try{DSG.meta.my_formations=(await api("/api/designer_formation_delete",{name:DSG.meta.my_formations[i].name})).my_formations;dsgDraw()}catch(e){toast(e.message,true)}
}
async function dsgOpenFormation(i){
  const {name,...f}=JSON.parse(JSON.stringify(DSG.meta.my_formations[i]));
  try{const m=await api("/api/designer?personnel="+f.personnel);DSG.meta=m;delete DSG.design.motion;delete DSG.design.shift_call;Object.assign(DSG.design,f,{changes:{},shift:{}});DSG.fname=name;dsgPreview()}catch(e){toast(e.message,true)}
}
function dsgLoad(i){DSG.drawing=null;const {name,...d}=DSG.meta.saved[i];DSG.old=!d.anchor&&!!d.motion;DSG.design={shift:{},...dsgCopy(d),anchor:"snap"};DSG.name=name;DSG.mover=null;DSG.step="concept";dsgPreview()}

/* terrain : la gauche de l'attaque (dy > 0) est à gauche de l'écran, l'en-but adverse en haut */
function dsgSvg(){
  const f=DSG.meta.field,d=DSG.design,p=DSG.prev,W=f.width,bot=14,step=dsgStep(),play=dsgTool()==="play",here=dsgAt(),drawn=play&&step!=="concept"?[]:p.routes;
  const top=Math.max(14,...drawn.flatMap(r=>r.pts.map(q=>q[0])))+3;
  DSG.view={top,W,mid:f.mid};
  const X=dy=>W-(f.mid+dy), Y=dx=>top-dx;
  let o=`<svg id="dsgfield" viewBox="0 0 ${W} ${top+bot}" style="width:100%;max-width:640px;touch-action:none;user-select:none;border-radius:8px"><rect width="${W}" height="${top+bot}" fill="#0f2a1c"/>`;
  for(let k=-10;k<=top;k+=5)o+=`<line x1="0" x2="${W}" y1="${Y(k)}" y2="${Y(k)}" stroke="${k?"#fff":"#2f81ff"}" stroke-opacity="${k?.08:.8}" stroke-width="${k?.2:.35}"/>`;
  const spot=Object.fromEntries([...d.spots.map(([lab,g])=>[lab,g,...here[lab]]),...f.ol.map(([lab,dx,dy])=>[lab,"OL",dx,dy]),["QB","QB",f.qb[d.snap],0]].map(s=>[s[0],s]));
  /* d'où viennent les joueurs : fantômes du shift, trajet de la motion */
  const ghost=(lab,at,g)=>`<circle cx="${X(at[1])}" cy="${Y(at[0])}" r="1.35" fill="none" stroke="${GRP_COLOR[g]}" stroke-opacity=".55" stroke-width=".25" stroke-dasharray=".7 .5"/>`;
  const trail=(pts,col)=>`<path d="${pts.map((q,i)=>(i?"L":"M")+X(q[1])+" "+Y(q[0])).join("")}" fill="none" stroke="${col}" stroke-width=".35" stroke-dasharray=".9 .7" stroke-opacity=".9"/>`;
  if(play&&step!=="start")for(const [lab,g,x,y] of d.spots){const to=(d.shift||{})[lab];if(to)o+=ghost(lab,[x,y],g)+trail([[x,y],...((p.shifts||[]).find(q=>q.label===lab)||{pts:[to]}).pts],ROUTE_COLOR.shift)}
  const paths=p.paths&&p.paths.length?p.paths:(()=>{const m=dsgMo();return m?[{label:m.label,pts:m.pts.slice(1)}]:[]})();
  if(play&&(step==="motion"||step==="concept"))for(const m of paths){const a=(p.aligned||{})[m.label];if(!a)continue;const g=(d.spots.find(s=>s[0]===m.label)||[])[1];o+=trail([a,...m.pts],ROUTE_COLOR.motion);if(step==="concept")o+=ghost(m.label,a,g);else m.pts.forEach((q,i)=>o+=`<circle cx="${X(q[1])}" cy="${Y(q[0])}" r="${i===m.pts.length-1?.75:.5}" fill="${ROUTE_COLOR.motion}"/>`)}
  for(const r of drawn){
    const s=spot[r.label], pts=[[s[2],s[3]],...r.pts], core=r.label in p.core;
    const col=r.kind==="run"?"#3ddc97":r.kind==="keep"?"#ffb84d":r.kind==="pull"?"#c58bff":r.kind==="kick"?"#ffb84d":r.kind==="block"?"#8793a6":READ_COLOR[r.read]||(core?"#f2b84b":"#fff");
    o+=`<path d="${pts.map((q,i)=>(i?"L":"M")+X(q[1])+" "+Y(q[0])).join("")}" fill="none" stroke="${col}" stroke-width=".4" ${r.kind==="run"||r.kind==="keep"?'stroke-dasharray="1.4 .8"':""}/>`;
    const e=pts[pts.length-1];
    for(const b of r.options||[]){const q=b.pts[b.pts.length-1];o+=`<path d="M${X(e[1])} ${Y(e[0])}${b.pts.map(k=>"L"+X(k[1])+" "+Y(k[0])).join("")}" fill="none" stroke="${col}" stroke-width=".35" stroke-opacity=".8" stroke-dasharray=".8 .6"/>`+(b.settle?`<line x1="${X(q[1])-.8}" x2="${X(q[1])+.8}" y1="${Y(q[0])}" y2="${Y(q[0])}" stroke="${col}" stroke-width=".5"/>`:`<circle cx="${X(q[1])}" cy="${Y(q[0])}" r=".4" fill="${col}"/>`)}
    if(r.chip)o+=`<line x1="${X(s[3])-1.5}" x2="${X(s[3])+1.5}" y1="${Y(s[2])-1.9}" y2="${Y(s[2])-1.9}" stroke="#8793a6" stroke-width=".6"/>`;          /* il bloque d'abord */
    o+=r.kind==="block"||r.kind==="kick"||r.kind==="pull"||r.settle?`<line x1="${X(e[1])-1}" x2="${X(e[1])+1}" y1="${Y(e[0])}" y2="${Y(e[0])}" stroke="${col}" stroke-width=".6"/>`:`<circle cx="${X(e[1])}" cy="${Y(e[0])}" r=".5" fill="${col}"/>`;
  }
  for(const r of drawn)if(r.read){const e=r.pts[r.pts.length-1]||[spot[r.label][2],spot[r.label][3]];o+=readBadge(r.read,Math.max(1.3,Math.min(W-1.3,X(e[1]))),Math.max(1.3,Y(e[0])-2))}
  if((!play||step==="concept")&&p.defense)for(const q of p.defense){if(q.x>14||Math.abs(q.y)>W/2)continue;
    o+=`<g><title>${esc(q.label)}: ${q.read?"read by the quarterback":q.by.length?"blocked by "+q.by.map(esc).join(" and "):"no blocker at the snap"}</title><circle cx="${X(q.y)}" cy="${Y(q.x)}" r="1.15" fill="${q.free?"#5a1e24":"#d9454f"}" stroke="${q.free||q.read?"#ffd166":"#0a0e14"}" stroke-width="${q.free||q.read?.35:.2}"/><text x="${X(q.y)}" y="${Y(q.x)+.45}" font-size="1.05" font-weight="700" text-anchor="middle" fill="#fff">${esc(q.label)}</text></g>`}
  for(const [lab,dx,dy] of f.ol)o+=`<circle cx="${X(dy)}" cy="${Y(dx)}" r="1.05" fill="${GRP_COLOR.OL}"/>`;
  o+=`<circle cx="${X(0)}" cy="${Y(f.qb[d.snap])}" r="1.05" fill="${GRP_COLOR.QB}"/>`;
  const mover=(dsgMo()||{}).label||DSG.mover;
  for(const [lab,g] of d.spots){
    const [dx,dy]=here[lab],covered=(!play||step==="concept")&&p.covered.includes(lab),on=play&&step==="motion"&&lab===mover,num=play&&step==="concept"&&p.numbers?p.numbers[lab]:0;
    o+=`<g data-lab="${lab}" transform="translate(${X(dy)} ${Y(dx)})" style="cursor:${play&&step==="concept"?"default":step==="motion"?"pointer":"grab"}"><circle r="2.2" fill="transparent"/><circle r="1.35" fill="${GRP_COLOR[g]}" stroke="${covered?"#ff5c5c":on?ROUTE_COLOR.motion:"#0a0e14"}" stroke-width="${covered?.45:on?.6:.3}"/><text y=".55" font-size="1.4" font-weight="700" text-anchor="middle" fill="#0a0e14">${lab.replace(/\d/g,"")}</text>${num?`<text y="3.1" font-size="1.35" text-anchor="middle" fill="#fff" fill-opacity=".75">#${num}</text>`:""}</g>`;
  }
  return o+"</svg>";
}
function dsgDrag(){
  const svg=$("#dsgfield");if(!svg)return;
  let g=null;
  const at=e=>new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse());
  svg.onpointerdown=e=>{
    if(DSG.drawing){const q=at(e),v=DSG.view;e.preventDefault();dsgPoint(v.top-q.y,v.W-q.x-v.mid);return}
    const step=dsgStep();dsgStop();if(dsgTool()==="play"&&step==="concept")return;                      // l'alignement est réglé aux étapes d'avant
    g=e.target.closest("g[data-lab]");
    if(step==="motion"){const lab=g&&g.dataset.lab;g=null;e.preventDefault();if(lab&&!(dsgMo()&&dsgMo().label===lab)){dsgMover(lab);return}const q=at(e),v=DSG.view;if(!lab)dsgMoPoint(v.top-q.y,v.W-q.x-v.mid);return}
    if(g){svg.setPointerCapture(e.pointerId);e.preventDefault()}};
  svg.onpointermove=e=>{if(g){const q=at(e);g.setAttribute("transform",`translate(${q.x} ${q.y})`)}};
  svg.onpointerup=e=>{
    if(!g)return;
    const q=at(e),v=DSG.view,s=DSG.design.spots.find(x=>x[0]===g.dataset.lab),shifting=dsgStep()==="shift";g=null;
    let dx=v.top-q.y; const dy=v.W-q.x-v.mid;
    dx=dx>-0.8?-0.4:dx>-2?-1.2:Math.round(dx*2)/2;             // aimanté : sur la ligne, juste en retrait, sinon au demi-yard
    const y=Math.round(dy*2)/2;if(shifting){delete DSG.design.shift_call;(DSG.design.shift=DSG.design.shift||{})[s[0]]=[dx,y]}else{if(dsgFrom()&&(DSG.design.shift||{})[s[0]])delete DSG.design.shift_call;s[2]=dx;s[3]=y}dsgPreview();
  };
}
function dsgResult(){
  const r=DSG.result;if(!r||!r.custom)return "";
  const {beats:_,...tested}=r.design,same=dsgStable(tested)===dsgStable(dsgKey());
  const row=(n,x)=>`<tr><td>${n}</td><td>${x.unprepared.toFixed(1)}</td><td>${x.value.toFixed(1)}</td></tr>`;
  const word={too_strong:`<b class="bad">Too strong: it still gains against a defense that expects it.</b>`,bad:`<b class="warn">Weak: it gains little even against an unprepared defense.</b>`,ok:`<b class="good">Balanced.</b>`}[r.custom.verdict];
  const pf=r.profile&&r.profile.tags?dsgProfile(r.profile):"";
  return `<div class="card"><h2>Play test</h2>${same?"":`<p class="warn">You changed the play since this test.</p>`}<p>${word}</p>${pf}
    <table><thead><tr><th>Yards per snap</th><th>Unprepared defense</th><th>Prepared defense</th></tr></thead><tbody>${row("Your play",r.custom)}${row(r.design.concept?(r.design.concept.kind==="run"?"Book run of the same family":"Book pass of the same depth"):"Original play",r.base)}</tbody></table>
    <p class="muted fs12">An interception or lost fumble counts as -45 yards. The warning never blocks you.</p></div>`;
}
/* contre quoi le jeu est bon : « cover 2 beater » si il rapporte nettement plus contre cette couverture que sa moyenne, « weak vs » si nettement moins */
function dsgProfile(p){
  const name=t=>t.replace(/_beater$/,"").replace(/_/g," "), who=r=>r.tag==="blitz_beater"?"the blitz":name(r.tag);
  const chips=p.tags.map(r=>r.kind==="beater"?`<span class="chip good" title="+${r.gain.toFixed(1)} yards per snap above its average">${esc(name(r.tag)==="blitz"?"blitz beater":name(r.tag)+" beater")} <span class="muted">+${r.gain.toFixed(1)}</span></span>`
    :`<span class="chip bad" title="${r.gain.toFixed(1)} yards per snap below its average">weak vs ${esc(who(r))} <span class="muted">${r.gain.toFixed(1)}</span></span>`).join(" ");
  return `<p><b>What it beats</b> ${chips||`<span class="muted">nothing stands out: it works about the same against every coverage.</span>`}</p>`;
}
/* la conception dans la forme que le serveur renvoie avec le résultat (mêmes clés, même ordre) */
const dsgStable=x=>JSON.stringify(x,(k,v)=>v&&typeof v==="object"&&!Array.isArray(v)?Object.fromEntries(Object.entries(v).sort()):v);
function dsgKey(){const d=DSG.design;return {...(d.concept?{concept:d.concept}:{}),...(d.motion?{motion:d.motion}:{}),...(Object.keys(d.shift||{}).length?{shift:d.shift,...(d.shift_call?{shift_call:d.shift_call}:{})}:{}),...(d.anchor==="snap"?{anchor:"snap"}:{}),play:d.play,personnel:d.personnel,snap:d.snap,side:d.side,choice:d.choice,changes:d.changes,spots:d.spots}}
/* la liste des tracés, par ordre alphabétique ; ce que fait chacun s'affiche au survol */
function dsgRouteOpts(cur){const g=Object.fromEntries((DSG.meta.glossary||[]).map(x=>[x.id,x.text]));return DSG.meta.routes.map(r=>`<option value="${esc(r)}" title="${esc(g[r]||"")}" ${r===cur?"selected":""}>${esc(dsgRouteName(r))}</option>`).join("")}
function dsgRouteName(r){return r.startsWith("path:")||r.startsWith("abs:")?"drawn":r.replace(/_/g," ")}
/* concept de course : trou, schéma de bloc, linemen qui tirent, porteur, tâches */
function dsgRunEditor(c){
  const m=DSG.meta,o=m.concept_options,r=m.run_options,p=DSG.prev;
  const opt=(v,l,cur)=>`<option value="${esc(v)}" ${String(v)===String(cur)?"selected":""}>${esc(l)}</option>`;
  const pick=(k,title)=>`<label class="muted">${title} <select onchange="dsgConcept('${k}',this.value)">${Object.entries(r[k]).map(([v,l])=>opt(v,l,c[k])).join("")}</select></label>`;
  // receveurs et backs présents dans cette formation : une ligne chacun, comme les linemen ; les tâches données à un rôle absent restent dans le second tableau
  const seen=new Set(Object.keys(r.ruled).map(k=>(p.who||{})[k]).filter(Boolean)),skill=[];
  for(const k of Object.keys(o.who)){const lab=(p.who||{})[k],x=c.roles.find(z=>z.who===k);if(!lab||r.ruled[k]||(seen.has(lab)&&!x))continue;if(!x&&c.roles.some(z=>(p.who||{})[z.who]===lab))continue;seen.add(lab);skill.push([k,lab])}
  const runs=k=>c.carrier===k,shown=new Set(skill.map(x=>x[0]));
  const others=skill.map(([k,lab])=>{const i=c.roles.findIndex(x=>x.who===k),x=c.roles[i];
    return `<tr><td>${esc(o.who[k])} <span class="muted">${esc(lab)}</span></td><td>${runs(k)&&!x?"Carries the ball":`<select aria-label="${esc(o.who[k])}" onchange="dsgTask('${k}',this.value)">${opt("",k.startsWith("back")?"Follow the blocking scheme":"Second level: the nearest defensive back",x?x.job:"")}${Object.entries(r.jobs).map(([j,l])=>opt(j,l,x?x.job:"")).join("")}</select>`}</td>
      <td class="fs12 muted">${x?esc(r.job_why[x.job]):""}${(p.blocks||{})[lab]?` <b>Against ${esc(p.front?p.front.label:"")}: ${esc(p.blocks[lab])}.</b>`:""}${x?` <label>Alignment <select onchange="dsgRole(${i},'need',this.value)">${Object.entries(o.needs).filter(([q])=>i||q!=="near").map(([q,l])=>opt(q,l,x.need)).join("")}</select></label>`:""}</td></tr>`}).join("");
  const rows=c.roles.map((x,i)=>shown.has(x.who)?"":`<tr><td><select onchange="dsgRole(${i},'who',this.value)">${Object.entries(r.who).map(([k,v])=>opt(k,v+(p.who&&p.who[k]?" · "+p.who[k]:" · none here"),x.who)).join("")}</select></td>
    <td><select onchange="dsgRole(${i},'job',this.value)">${Object.entries(r.jobs).filter(([k])=>!r.line.includes(x.who)||r.line_jobs.includes(k)).map(([k,v])=>opt(k,v,x.job)).join("")}</select></td>
    <td><select onchange="dsgRole(${i},'need',this.value)">${Object.entries(o.needs).filter(([k])=>i||k!=="near").map(([k,v])=>opt(k,v,x.need)).join("")}</select></td>
    <td><button class="btn" onclick="dsgDelRole(${i})">✕</button></td></tr>`).join("");
  const line=c.line||{},ruled=Object.entries(r.ruled).filter(([k])=>k.slice(0,2)!=="te"||line[k]||(p.who&&p.who[k])).map(([k,v])=>{
    const cur=line[k]||"auto",did=(p.blocks||{})[(p.who||{})[k]];
    if((p.who||{})[k]&&p.who[c.carrier]===p.who[k])return `<tr><td>${esc(v)} <span class="muted">${esc(p.who[k])}</span></td><td>Carries the ball</td><td></td></tr>`;
    return `<tr><td>${esc(v)} <span class="muted">${esc((p.who&&p.who[k])||"none here")}</span></td><td><select aria-label="${esc(v)}" onchange="dsgRule('${k}',this.value)">${Object.entries(r.rules).map(([x,l])=>opt(x,l,cur)).join("")}</select></td>
      <td class="fs12 muted">${cur==="auto"?"":esc(r.why[cur])}${did?` <b>Against ${esc(p.front?p.front.label:"")}: ${esc(did)}.</b>`:""}</td></tr>`}).join("");
  return `<div class="card"><h2>Run concept editor</h2>
    <p class="muted fs12">A new or redesigned concept starts unlearned: it gets practised with your offense every week. Players without a task block as usual.</p>
    <div class="row mb8"><label class="muted">Name <input maxlength="30" value="${esc(c.name)}" onchange="dsgConcept('name',this.value)" style="width:170px"></label>
      ${pick("hole","Hole")}${pick("scheme","Blocking")}${pick("pullers","Pull")}${pick("action","Backfield")}
      <label class="muted">Ball carrier <select onchange="dsgCarrier(this.value)">${Object.entries(r.carrier).filter(([k])=>["back","qb",c.carrier].includes(k)||(p.who||{})[k]).map(([k,l])=>opt(k,l+((p.who||{})[k]?" · "+p.who[k]:""),c.carrier)).join("")}</select></label>
      ${c.carrier==="qb"?"":`<label class="muted">He gets the ball by <select onchange="dsgGive(this.value)">${Object.entries(r.give).map(([k,l])=>opt(k,l,c.give||"handoff")).join("")}</select></label>`}${c.opt||c.rpo?"":pick("read","Read")}</div>
    <div class="row mb8"><label class="muted">Option <select onchange="dsgOpt(this.value)">${Object.entries(r.opt).map(([k,l])=>opt(k,k?l:"No option",c.opt||"")).join("")}</select></label>
      <label class="muted">Pass off the run (RPO) <select onchange="dsgRpo(this.value)">${Object.entries(r.rpo).map(([k,l])=>opt(k,l,c.rpo||"")).join("")}</select></label></div>
    ${c.opt?`<p class="fs12"><b>${esc(r.opt[c.opt])}</b> <span class="muted">${esc(r.opt_why[c.opt])} The hole is where the back goes.</span></p>`:""}
    ${c.rpo?`<p class="muted fs12">The quarterback reads the box linebacker: he comes down on the run, the ball is thrown; he drops, the ball is handed off.</p>`:""}
    ${c.carrier==="qb"?"":`<p class="muted fs12">${esc(r.give_why[c.give||"handoff"])}</p>`}
    <p class="fs12"><b>${esc(r.scheme[c.scheme])}</b> <span class="muted">${esc((r.notes||{})[c.scheme]||"")}</span></p>
    ${(p.advice||[]).map(x=>`<p class="warn fs12">${esc(x)}</p>`).join("")}
    ${c.read&&c.read!=="none"?`<p class="muted fs12">The quarterback reads this defender, who gets no blocker: he gives the ball to the back or keeps it. Needs shotgun or pistol.</p>`:""}
    <h3>Blocking, man by man</h3>
    <p class="muted fs12">Each blocker follows the scheme unless you give him his own rule. A rule never names a defender: he reads the front, and the front decides whom he blocks.</p>
    <table class="infotab"><thead><tr><th>Blocker</th><th>Rule</th><th>What it means</th></tr></thead><tbody>${ruled}${others}</tbody></table>
    ${rows?`<h3>Other tasks</h3><table><thead><tr><th>Player</th><th>Task</th><th>Alignment</th><th></th></tr></thead><tbody>${rows}</tbody></table>`:""}
    <div class="row" style="margin-top:10px"><button class="btn" ${c.roles.length<o.max_roles?"":"disabled"} onclick="dsgAddRole()">Add a task</button> <button class="btn primary" onclick="dsgSaveConcept()">Save concept</button></div></div>`;
}
function dsgEditor(){
  const c=DSG.design.concept;if(!c)return "";
  if(c.kind==="run")return dsgRunEditor(c);
  const m=DSG.meta,o=m.concept_options,p=DSG.prev;
  const opt=(v,l,cur)=>`<option value="${esc(v)}" ${String(v)===String(cur)?"selected":""}>${esc(l)}</option>`;
  const routes=cur=>(cur.startsWith("path:")?opt(cur,"drawn route",cur):"")+opt("draw","✏️ draw it…","")+dsgRouteOpts(cur);
  const rows=c.roles.map((r,i)=>`<tr><td>${i+1}</td><td><select onchange="dsgRole(${i},'who',this.value)">${Object.entries(o.who).map(([k,v])=>opt(k,v+(p.who&&p.who[k]?" · "+p.who[k]:" · none here"),r.who)).join("")}</select></td>
    <td><select onchange="dsgRole(${i},'route',this.value)">${routes(r.route)}</select></td>
    <td><select onchange="dsgRole(${i},'need',this.value)">${Object.entries(o.needs).filter(([k])=>i||k!=="near").map(([k,v])=>opt(k,v,r.need)).join("")}</select></td>
    <td><button class="btn" ${i?"":"disabled"} onclick="dsgMoveRole(${i})">↑</button> <button class="btn" ${c.roles.length>1?"":"disabled"} onclick="dsgDelRole(${i})">✕</button></td></tr>`).join("");
  return `<div class="card"><h2>Concept editor</h2>
    <p class="muted fs12">Roles are listed in the quarterback's read order. A new or redesigned concept starts unlearned: it gets practised with your offense every week.</p>
    <div class="row mb8"><label class="muted">Name <input maxlength="30" value="${esc(c.name)}" onchange="dsgConcept('name',this.value)" style="width:170px"></label>
      <label class="muted">Depth <select onchange="dsgConcept('depth',this.value)">${["auto","short","intermediate","deep"].map(x=>opt(x,x,c.depth)).join("")}</select></label>
      <label class="muted"><input type="checkbox" ${c.play_action?"checked":""} onchange="dsgConcept('play_action',this.checked)"> Play action</label>
      <label class="muted"><input type="checkbox" ${c.rollout?"checked":""} onchange="dsgConcept('rollout',this.checked)"> QB rolls out</label>
      ${c.rollout?`<label class="muted">Rollout side <select onchange="dsgConcept('boot',this.value)">${opt("both","either (follows the concept)",c.boot||"both")}${opt("left","left only",c.boot)}${opt("right","right only",c.boot)}</select></label>`:""}
      <label class="muted" title="${esc((o.protections[c.protection||"auto"]||{}).note||"")}">Protection <select onchange="dsgProtection(this.value)">${Object.entries(o.protections).map(([k,v])=>opt(k,v.label,dsgCustomPro(c)?"custom":c.protection||"auto")).join("")}</select></label>
      ${(()=>{const p=dsgCustomPro(c),cp=o.custom_protection;if(!p)return"";const sel=(k,t)=>`<label class="muted">${t} <select onchange="dsgCustomSet('${k}',this.value)">${Object.entries(cp[k]).map(([v,l])=>opt(v,l,p[k])).join("")}</select></label>`;return sel("line","Line")+sel("back","Back")+sel("te","Tight end")})()}
      <label class="muted">Other players <select onchange="dsgConcept('others',this.value)">${opt("default","default routes",c.others)}${dsgRouteOpts(c.others)}</select></label></div>
    <table><thead><tr><th>Read</th><th>Player</th><th>Route</th><th>Alignment</th><th></th></tr></thead><tbody>${rows}</tbody></table>
    <div class="row" style="margin-top:10px"><button class="btn" ${c.roles.length<o.max_roles?"":"disabled"} onclick="dsgAddRole()">Add a role</button> <button class="btn" onclick="routeGlossary()">Route glossary</button> <button class="btn primary" onclick="dsgSaveConcept()">Save concept</button></div></div>`;
}
const mover_=mo=>mo?mo.label:DSG.mover;
function dsgDraw(){
  const m=DSG.meta,d=DSG.design,p=DSG.prev;
  const opt=(v,l,cur)=>`<option value="${esc(v)}" ${String(v)===String(cur)?"selected":""}>${esc(l)}</option>`;
  const concepts=[...new Set(p.plays.map(x=>x.concept))];
  const plays=(p.plays.some(x=>x.id===d.play)?"":opt(d.play,"— pick a play —",d.play))+concepts.map(c=>`<optgroup label="${esc(c)}">${p.plays.filter(x=>x.concept===c).map(x=>opt(x.id,x.label+(x.kind==="run"?" (run)":""),d.play)).join("")}</optgroup>`).join("");
  const cur=d.concept?{kind:d.concept.kind||"pass"}:p.plays.find(x=>x.id===d.play), sides=p.sides||[];
  const mine=m.my_concepts||[];
  const own=(d.concept&&!mine.some(x=>x.name===d.concept.name)?opt("c:"+d.concept.name,d.concept.name+" (not saved)","c:"+d.concept.name):"")
    +mine.map(x=>opt("c:"+x.name,x.name+(p.mine&&p.mine[x.name]&&!p.mine[x.name].ok?" (not from this formation)":""),d.concept?"c:"+d.concept.name:"")).join("");
  const rows=p.routes.length?d.spots.map(([lab])=>{
    if(cur&&cur.kind==="run")return "";
    const route=(p.assigned||{})[lab]||"block";
    const ch=d.changes[lab]||"";
    const ctl=p.free.includes(lab)?`<select onchange="dsgRoute('${lab}',this.value)"><option value="">default</option>${ch.startsWith("path:")?opt(ch,"drawn route",ch):""}${opt("draw","✏️ draw it…","")}${dsgRouteOpts(ch)}</select>`
      :`<span class="muted">${p.covered.includes(lab)?"covered: must block":"required by the concept"}</span>`;
    return `<tr><td><b>${lab}</b></td><td>${esc(dsgRouteName(route))}</td><td>${ctl}</td></tr>`}).join(""):"";
  const tool=dsgTool(),step=dsgStep();
  const TITLE={formation:"Create a formation",concept:"Create a concept",play:"Create a procedure"}[tool];
  const INTRO={formation:"Drag your five skill players to a new alignment (7 must stay on the line), name it and save it. The list shows which concepts it allows.",
    concept:"Design a pass or a run concept: who runs which route, in the quarterback's read order. A new concept starts unlearned and is practised with your offense every week.",
    play:"A procedure is how you line up: formation, shift if you want, motion if you want. Save it, then call it on your play calling sheet with any concept, and tag a receiver there to change his route. The last step only lets you try it with a concept."}[tool];
  const conceptHint=tool==="concept"&&!d.concept?`<p class="muted">Start a new pass or run concept below, or open one of yours.</p>`:"";
  const adjust=tool==="formation"?"":`${DSG.drawing?`<div class="row mb8"><b class="warn">Drawing ${esc(dsgDrawLabel()||"?")}: click up to 4 points on the field.</b>
          <label class="muted"><input type="checkbox" ${DSG.drawing.settle?"checked":""} onchange="DSG.drawing.settle=this.checked;DSG.drawing.pts.length?dsgApplyDrawing():dsgDraw()"> stops at the end</label>
          <button class="btn primary" onclick="DSG.drawing=null;dsgDraw()">Done</button></div>`:""}`;
  const playBlock=tool==="play"&&step==="concept"?`<div class="row mb8"><label class="muted">Play <select onchange="dsgPlay(this.value)">${own?`<optgroup label="My concepts">${own}</optgroup>`:""}${d.concept?plays.replace(/ selected/g,""):plays}</select></label>
          ${sides.length>1?`<label class="muted">Side <select onchange="dsgSet('side',this.value)">${sides.map(x=>opt(x,x,d.side)).join("")}</select></label>`:""}
          ${p.choices>1?`<label class="muted">Variant <select onchange="dsgSet('choice',+this.value)">${Array.from({length:p.choices},(_,i)=>opt(i,i+1,d.choice)).join("")}</select></label>`:""}</div>
        ${DSG.old?`<p class="warn fs12">Older play: its concept is now placed where your players stand at the snap. Check the routes before you save it.</p>`:""}
        ${rows?`<table><thead><tr><th>Player</th><th>Route</th><th></th></tr></thead><tbody>${rows}</tbody></table>`:""}
        <div class="row" style="margin-top:10px"><button class="btn" onclick="dsgTest()" ${p.routes.length?"":"disabled"}>Test this play</button> <button class="btn" onclick="routeGlossary()">Route glossary</button>
          <span class="muted fs12">To call it, save the procedure and pick a concept on your play calling sheet.</span></div>`:(tool==="concept"?`${p.errors.map(e=>`<p class="bad">${esc(e)}</p>`).join("")}`:"");
  /* étapes 1 à 3 */
  const who=Object.keys(d.shift||{}),mo=dsgMo(),book=d.motion&&!mo?(m.motions||[]).find(x=>x.id===d.motion):null,sec=p.seconds||{};
  const nm=p.names||{},done={start:`${d.personnel}${nm.start?" · "+nm.start:""}`,shift:who.length?nm.shift||(nm.end?(nm.start?nm.start+" ":"")+"to "+nm.end:who.join(", ")):"none",motion:mo?mo.label:book?book.label:"none",concept:d.concept?d.concept.name:(cur&&cur.label)||"pick one"};
  const stepBar=tool==="play"?`<div class="dsgsteps" role="tablist">${DSG_STEPS.map(([k,l],i)=>`<button role="tab" aria-selected="${k===step}" class="${k===step?"on":""}" onclick="dsgGo('${k}')"><b>${i+1}. ${l}</b><span>${esc(done[k])}</span></button>`).join("")}</div>`:"";
  const NEXT={start:"shift",shift:"motion",motion:"concept"},nextBtn=NEXT[step]?`<p class="row"><button class="btn primary" onclick="dsgGo('${NEXT[step]}')">Next: ${NEXT[step]}</button>${step!=="motion"?`<button class="btn" onclick="dsgGo('concept')">Skip to the concept</button>`:""}</p>`:"";
  const stepBlock=tool!=="play"?"":step==="start"?`<p>Drag your five skill players. ${who.length?"This first alignment does not have to be legal: only the one after the shift does.":"Seven men must be on the line."}</p>${nextBtn}`
    :step==="shift"?`<div class="row mb8"><label class="muted">${esc(nm.start||"This formation")} <b>to</b> <select onchange="dsgShiftCall(this.value)">${opt("","—",(d.shift_call||"").startsWith("to:")?d.shift_call:"")}${(m.shift_targets||[]).map(x=>opt(x.id,x.label+(x.mine?" (yours)":""),d.shift_call||"")).join("")}</select></label></div>
        <p class="row">${(m.shift_rules||[]).map(x=>`<button class="btn mini ${d.shift_call===x.id?"primary":""}" aria-pressed="${d.shift_call===x.id}" title="${esc(x.text)}" onclick="dsgShiftCall('${d.shift_call===x.id?"":x.id}')">${esc(x.label)}</button>`).join("")}</p>
        <p class="row"><span class="muted">Start hidden, then shift into this formation:</span> ${(m.shift_starts||[]).map(x=>`<button class="btn mini ${d.shift_call===x.id?"primary":""}" aria-pressed="${d.shift_call===x.id}" title="${esc(x.text)}" onclick="dsgShiftCall('${d.shift_call===x.id?"":x.id}')">${esc(x.label)} to</button>`).join("")}</p>
        ${dsgFrom()?`<p class="muted fs12">${esc(((m.shift_starts||[]).find(x=>x.id===d.shift_call)||{}).text||"")} The formation you picked is the one after the shift.</p>`:""}
        ${(d.shift_call||"").startsWith("rule:")?`<p class="muted fs12">${esc(((m.shift_rules||[]).find(x=>x.id===d.shift_call)||{}).text||"")} It works from any formation: change step 1 and it follows.</p>`:""}
        <p>Or drag the players yourself. Everyone then stands still for one second.</p>
        ${who.length?`<p>${who.map(x=>`<button class="btn mini" title="Put him back" onclick="dsgNoShift('${x}')">${x} ✕</button>`).join(" ")} <button class="btn mini" onclick="dsgNoShift()">No shift</button></p><p class="muted fs12">Takes about ${sec.shift} s with the pause. The defense has to line up again: a slow or unsure one can be late.</p>`:""}${nextBtn}`
    :step==="motion"?`<p>${mover_(mo)?`<b>${esc(mover_(mo))}</b> goes in motion: tap up to ${m.max_motion} points behind the line.`:"Tap the player who goes in motion, then the points of his path."} <span class="muted">Leave it empty for no motion.</span></p>
        <div class="row mb8"><label class="muted">Shortcut <select onchange="dsgMoBook(this.value)">${opt("",mo?"drawn":"none",mo?"":d.motion||"")}${(m.motions||[]).map(x=>opt(x.id,x.label,d.motion||"")).join("")}</select></label>
          <label class="muted"><input type="checkbox" ${(mo?mo.stops:DSG.stops)?"checked":""} ${book?"disabled":""} onchange="dsgMoStops(this.checked)"> stops one second before the snap</label></div>
        ${book?`<p class="muted fs12">${esc(book.text)}</p>`:""}
        ${d.motion?`<p class="row">${mo?`<button class="btn mini" onclick="dsgMoUndo()">Undo point</button>`:""}<button class="btn mini" onclick="dsgMoBook('')">No motion</button>${sec.motion?`<span class="muted fs12">about ${sec.motion} s</span>`:""}</p>`:""}${nextBtn}`:"";
  const errs=tool==="play"?p.errors.map(e=>`<p class="bad">${esc(e)}</p>`).join(""):"";
  const procBlock=tool==="play"?`<h3 style="font-size:13px">My procedures</h3><p class="muted fs12">Formation + shift + motion, ready for another concept. Several concepts out of one procedure is how you fool the defense.</p>
        <div class="row mb8"><input placeholder="Name this procedure" maxlength="40" value="${esc(DSG.pname||"")}" oninput="DSG.pname=this.value" style="width:170px"><button class="btn" onclick="dsgSaveProcedure()">Save procedure</button></div>
        ${(m.my_procedures||[]).map((x,i)=>`<div class="mb8"><div class="row"><b>${esc(x.name)}</b><span class="muted">${esc(x.personnel)}${x.shift?" · "+esc(x.shift_name||"shift"):""}${x.motion?" · motion":""}</span><span class="ml-auto"><button class="btn" onclick="dsgOpenProcedure(${i})">Use</button> <button class="btn" onclick="dsgDeleteProcedure(${i})">Delete</button></span></div>
          <div class="fs12 ${x.expected?"warn":"muted"}">${x.expected?`The league has seen it ${x.seen} times and expects ${esc(x.expected)}.`:""}</div></div>`).join("")||`<p class="muted">No saved procedure yet.</p>`}`:"";
  const conceptBlock=tool==="concept"?`<h3 style="font-size:13px">My concepts</h3>
        <div class="row mb8"><button class="btn primary" onclick="dsgNewConcept()">New pass concept</button> <button class="btn primary" onclick="dsgNewRunConcept()">New run concept</button></div>
        <div class="row mb8"><label class="muted">Start from a book run <select onchange="dsgBookRun(this.value)"><option value="">Pick a run…</option>${m.run_options.book.map(b=>`<option value="${esc(b.id)}">${esc(b.label)}</option>`).join("")}</select></label></div>
        ${mine.map((x,i)=>`<div class="row mb8"><b>${esc(x.name)}</b><span class="muted">mastery: ${lvT(x.mastery,"know")}</span><span class="ml-auto"><button class="btn" onclick="dsgOpenConcept(${i})">Open</button> <button class="btn" onclick="dsgDeleteConcept(${i})">Delete</button></span></div>`).join("")||`<p class="muted">No concept of your own yet.</p>`}`:"";
  const formationBlock=tool==="formation"?`<h3 style="font-size:13px">My formations</h3>
        <div class="row mb8"><input placeholder="Name your formation" maxlength="40" value="${esc(DSG.fname)}" oninput="DSG.fname=this.value" style="width:170px">
          <button class="btn primary" onclick="dsgSaveFormation()" ${p.concepts.length?"":"disabled"}>Save formation</button></div>
        ${(m.my_formations||[]).map((x,i)=>`<div class="row mb8"><b>${esc(x.name)}</b><span class="muted">${esc(x.personnel)} · ${esc(x.snap.replace("_"," "))}</span><span class="ml-auto"><button class="btn" onclick="dsgOpenFormation(${i})">Open</button> <button class="btn" onclick="dsgDeleteFormation(${i})">Delete</button></span></div>`).join("")||`<p class="muted">No saved formation yet.</p>`}
        ${p.concepts.length?`<details class="mb8"><summary>Concepts this formation allows: ${p.concepts.filter(c=>c.ok).length} / ${p.concepts.length}</summary>${p.concepts.map(c=>`<div class="fs12 ${c.ok?"good":"muted"}">${c.ok?"✓":"✗"} ${esc(c.label)}${c.ok?"":" — "+esc(c.reason)}</div>`).join("")}</details>`:""}`:"";
  const playsBlock="";
  custMain().innerHTML=`<div class="card"><h2>${TITLE}</h2>
    <p class="muted fs12">${INTRO}</p>
    ${stepBar}<div class="row mb8" ${tool==="play"&&step!=="start"?"hidden":""}>
      <label class="muted">Personnel <select onchange="dsgPreset(this.value,DSG.meta.formation)">${m.personnel.map(x=>opt(x.id,x.label,d.personnel)).join("")}</select></label>
      <label class="muted">Start from <select onchange="dsgPreset(DSG.design.personnel,this.value)"><option value="">custom</option>${m.formations.map(x=>opt(x.id,x.label+" · "+x.snap.replace("_"," "),"")).join("")}</select></label>
      <label class="muted">Snap <select onchange="dsgSet('snap',this.value)">${m.snaps.map(x=>opt(x.id,x.label,d.snap)).join("")}</select></label></div>
    <div class="grid2"><div>${dsgSvg()}<p class="muted fs12">${tool==="play"&&p.routes.length?`<button class="btn mini" onclick="dsgWatch()">▶ Watch it</button> `:""}${tool==="play"&&step!=="concept"?"":d.concept&&d.concept.kind==="run"?"Green: ball carrier. Purple: pulling linemen. Orange: kick-out block, or dashed, the quarterback when he keeps. Grey: blocks. Red: defense, with a yellow ring when nobody blocks him at the snap.":`${p.routes.some(r=>r.read)?readLegend()+". ":""}Gold: other routes the concept requires. White: free routes. Red ring: covered player, cannot catch.`}</p></div>
      <div>${errs}${stepBlock}${adjust}${conceptHint}${playBlock}
        ${conceptBlock}
        ${formationBlock}
        ${playsBlock}${procBlock}
      </div></div></div>${tool==="concept"||tool==="play"&&step==="concept"?dsgFronts():""}${tool==="concept"?dsgEditor():""}${tool==="play"?dsgResult():""}`;
  dsgDrag();
}
