/* ---------- Glossaire des tracés (Game/route_glossary.py) : un dessin et une phrase par tracé, par ordre alphabétique ---------- */
const GLOSS={list:null,q:""};
async function routeGlossary(){
  if(!GLOSS.list)GLOSS.list=await api("/api/route_glossary");
  GLOSS.q="";
  $("#modalBox").innerHTML=`<div class="row jsb"><h2 class="m0 fs16">Route glossary</h2><button class="btn" onclick="closeModal()">Close</button></div>
    <p class="muted fs12">Every route in alphabetical order. The sideline is on the left, the quarterback on the right, and each line is 5 yards. A grey bar means the player blocks first. Dashed lines are the choices he can make on the run.</p>
    <input placeholder="Search a route" aria-label="Search a route" oninput="GLOSS.q=this.value;glossDraw()" style="width:200px;margin-bottom:10px"><div id="glossList"></div>`;
  glossDraw();$("#modal").style.display="flex";
}
function glossDraw(){
  const q=GLOSS.q.trim().toLowerCase(),name=r=>r.id.replace(/_/g," "),hit=GLOSS.list.filter(r=>!q||(name(r)+" "+r.text).toLowerCase().includes(q));
  $("#glossList").innerHTML=hit.length?`<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:10px;max-height:62vh;overflow:auto">${hit.map(r=>`<div class="row" style="gap:10px;align-items:flex-start;flex-wrap:nowrap">${glossSvg(r)}<div><b>${esc(name(r))}</b>${r.screen?` <span class="chip fs10">book screens only</span>`:""}<p class="muted fs12" style="margin:2px 0 0">${esc(r.text)}</p></div></div>`).join("")}</div>`:`<p class="muted">No route matches.</p>`;
}
/* le joueur part au même endroit sur chaque dessin : la touche à gauche, le ballon à droite ; une route plus longue que le cadre sort par le haut ou le côté */
function glossSvg(r){
  const X=y=>16+y,Y=x=>25-x,W=36,H=30,line=(pts,dash)=>`<path d="${pts.map((p,i)=>(i?"L":"M")+X(p[1])+" "+Y(p[0])).join("")}" fill="none" stroke="#f2b84b" stroke-width=".7" stroke-linejoin="round" ${dash?'stroke-dasharray="1.2 .9"':""}/>`;
  const stop=(p,s)=>s?`<line x1="${X(p[1])-1.3}" x2="${X(p[1])+1.3}" y1="${Y(p[0])}" y2="${Y(p[0])}" stroke="#f2b84b" stroke-width=".9"/>`:`<circle cx="${X(p[1])}" cy="${Y(p[0])}" r=".8" fill="#f2b84b"/>`;
  let o=`<svg viewBox="0 0 ${W} ${H}" width="108" height="90" style="flex:none;border-radius:6px" role="img" aria-label="${esc(r.id.replace(/_/g," "))}"><rect width="${W}" height="${H}" fill="#0f2a1c"/>`;
  for(let k=0;k<25;k+=5)o+=`<line x1="0" x2="${W}" y1="${Y(k)}" y2="${Y(k)}" stroke="${k?"#fff":"#2f81ff"}" stroke-opacity="${k?.12:.8}" stroke-width="${k?.2:.35}"/>`;
  if(r.chip||r.id==="block")o+=`<line x1="${X(0)-2}" x2="${X(0)+2}" y1="${Y(1.6)}" y2="${Y(1.6)}" stroke="#aab4c3" stroke-width=".9"/>`;
  const end=r.pts[r.pts.length-1];
  if(end){o+=line([[0,0],...r.pts]);for(const b of r.options)o+=line([end,...b.pts],true)+stop(b.pts[b.pts.length-1],b.settle);if(!r.options.length)o+=stop(end,r.settle)}
  return o+`<circle cx="${X(0)}" cy="${Y(0)}" r="1.5" fill="#e8ecf2"/></svg>`;
}
