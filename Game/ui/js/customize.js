/* ---------- Customize playbook : un seul onglet, Offense (formation, concept, jeu) ou Defense (front, pressure, coverage) ---------- */
const CUS={side:"offense",tool:"play"};
const CUS_TOOLS={offense:[["formation","Create a formation"],["concept","Create a concept"],["play","Create a procedure"]],
                 defense:[["front","Create a front"],["pressure","Create a pressure"],["coverage","Create a coverage"]]};
const custMain=()=>$("#cusBody")||$("#main");              // les écrans de création s'affichent dans le corps de l'onglet
function cusPick(side,tool){
  CUS.side=side;CUS.tool=tool||CUS_TOOLS[side][0][0];
  vCustomize();
}
async function vCustomize(){
  if(!CUS_TOOLS[CUS.side].some(t=>t[0]===CUS.tool))CUS.tool=CUS_TOOLS[CUS.side][0][0];
  const sides=Object.keys(CUS_TOOLS).map(s=>`<button class="pbtab ${s===CUS.side?"on":""}" onclick="cusPick('${s}')">${s==="offense"?"Offense":"Defense"}</button>`).join("");
  const tools=CUS_TOOLS[CUS.side].map(([id,label])=>`<button class="pbtab ${id===CUS.tool?"on":""}" onclick="cusPick('${CUS.side}','${id}')">${label}</button>`).join("");
  $("#main").innerHTML=`<div class="card"><div class="row jsb"><h2>Customize playbook</h2>${CUS.side==="offense"?`<button class="btn" onclick="routeGlossary()">Route glossary</button>`:""}</div>
    <div class="pbtabs cussides">${sides}</div><div class="pbtabs custools">${tools}</div></div><div id="cusBody"></div>`;
  const view={formation:vDesigner,concept:vDesigner,play:vDesigner,front:vFronts,pressure:vPressure,coverage:vCoverage}[CUS.tool];
  await view();
}
