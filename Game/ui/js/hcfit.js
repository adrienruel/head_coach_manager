/* ---------- Étiquette « type du coach » : joueurs dont le profil colle à ce que demande le head coach à leur poste (Game/hc_demands.fit_tags) ---------- */
const HCFIT={map:{},key:"",busy:false,timer:null};
const HCFIT_TXT={ideal:["good","★ Coach's type","Exactly the profile your head coach wants at this position"],good:["good","Coach's type","Fits the profile your head coach wants at this position"]};
function hcFitIds(root){
  const ids=new Set();
  root.querySelectorAll("a.pl[onclick*='showPlayer']").forEach(a=>{
    const m=/showPlayer\('([^']+)'\)/.exec(a.getAttribute("onclick")||"");
    if(m&&!a.nextElementSibling?.classList.contains("hcfit")&&!a.dataset.hcfit)ids.add(m[1]);
  });
  return [...ids];
}
function hcFitPaint(root){
  root.querySelectorAll("a.pl[onclick*='showPlayer']").forEach(a=>{
    if(a.dataset.hcfit)return;
    const m=/showPlayer\('([^']+)'\)/.exec(a.getAttribute("onclick")||"");
    if(!m)return;
    const t=HCFIT.map[m[1]];
    a.dataset.hcfit="1";
    if(!t)return;
    const c=HCFIT_TXT[t.level];
    a.insertAdjacentHTML("afterend",` <span class="chip hcfit ${c[0]}" style="font-size:10px" title="${esc(c[2])} (${esc(t.position)}: ${esc(t.text)} — ${esc(t.scheme)})">${c[1]}</span>`);
  });
}
async function hcFitRun(){
  if(HCFIT.busy||typeof S==="undefined"||!S||S.phase==="setup"||!S.team)return;
  const root=document.getElementById("main");if(!root)return;
  const key=[S.team,S.year,S.phase].join("|");
  if(key!==HCFIT.key){HCFIT.key=key;HCFIT.map={};HCFIT.asked=new Set()}
  HCFIT.asked=HCFIT.asked||new Set();
  const todo=hcFitIds(root).filter(id=>!HCFIT.asked.has(id)&&!(id in HCFIT.map));
  if(!todo.length){hcFitPaint(root);return}
  HCFIT.busy=true;
  try{
    for(let i=0;i<todo.length;i+=150){
      const chunk=todo.slice(i,i+150);chunk.forEach(id=>HCFIT.asked.add(id));
      const r=await api("/api/hc_fit?ids="+encodeURIComponent(chunk.join(",")));
      Object.assign(HCFIT.map,r||{});
    }
  }catch(e){}
  HCFIT.busy=false;
  hcFitPaint(root);
}
function hcFitSchedule(){clearTimeout(HCFIT.timer);HCFIT.timer=setTimeout(hcFitRun,250)}
window.addEventListener("load",()=>{
  const root=document.getElementById("main");if(!root)return;
  new MutationObserver(m=>{if(m.some(x=>[...x.addedNodes].some(n=>n.nodeType===1&&!(n.classList&&n.classList.contains("hcfit")))))hcFitSchedule()}).observe(root,{childList:true,subtree:true});
});
