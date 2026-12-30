/* ---------- Import de playbook par IA : contexte à télécharger, fichier JSON à déposer (Game/playbook_import.py) ---------- */
let PBI=null;
function vPbImport(){if(!PBI||PBI.team!==S.team)PBI={team:S.team,text:"",file:"",report:null};pbiDraw()}
async function pbiContext(){
  try{
    const f=await api("/api/playbook_context");
    const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([f.text],{type:"text/markdown"}));a.download=f.name;
    document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  }catch(e){toast(e.message,true)}
}
async function pbiFile(input){
  const f=input.files&&input.files[0];if(!f)return;
  if(f.size>1000000){toast("This file is too big: choose the JSON file returned by the AI, not your playbook.",true);return}
  PBI.file=f.name;PBI.text=await f.text();PBI.report=null;
  try{PBI.report=await api("/api/playbook_check",{text:PBI.text})}catch(e){toast(e.message,true)}
  pbiDraw();
}
async function pbiImport(){
  try{PBI.report=await api("/api/playbook_import",{text:PBI.text});toast(`${PBI.report.imported} items imported`);pbiDraw();if((await api("/api/designer_label",{})).started)watchJob()}catch(e){toast(e.message,true)}
}
/* ce qui n'est pas passé, à renvoyer à l'IA */
async function pbiCopy(){
  const t="Fix these items and return the whole JSON file again:\n"+PBI.report.items.filter(x=>x.status==="error").map(x=>`- ${x.kind} "${x.name}": ${x.message}`).join("\n");
  try{await navigator.clipboard.writeText(t);toast("Copied")}catch(e){toast("Copy failed",true)}
}
function pbiReport(){
  const r=PBI.report;if(!r)return "";
  const mark={ok:`<b class="good">✓</b>`,warn:`<b class="warn">≈</b>`,error:`<b class="bad">✗</b>`};
  const done=r.imported!=null;
  return `<div class="card"><h2>${done?`${r.imported} items imported`:`${r.ready} items ready, ${r.errors} refused`}</h2>
    <table><thead><tr><th></th><th>Type</th><th>Name</th><th>Note</th></tr></thead><tbody>${r.items.map(x=>`<tr><td>${mark[x.status]}</td><td>${esc(x.kind)}</td><td>${esc(x.name)}</td><td class="muted">${esc(x.message)}</td></tr>`).join("")}</tbody></table>
    ${r.not_imported.length?`<h3 style="font-size:13px">Left out or approximated by the AI</h3><ul>${r.not_imported.map(x=>`<li><b>${esc(x.name)}</b> <span class="muted">${esc(x.reason)}</span></li>`).join("")}</ul>`:""}
    <div class="row">${!done&&r.ready?`<button class="btn primary" onclick="pbiImport()">Import ${r.ready} items</button>`:""}${r.errors?` <button class="btn" onclick="pbiCopy()">Copy errors for the AI</button>`:""}</div></div>`;
}
function pbiDraw(){
  $("#main").innerHTML=`<div class="card"><h2>Import my playbook</h2>
    <p>1. <button class="btn" onclick="pbiContext()">Download the context file</button></p>
    <p>2. Give it to an AI assistant together with your playbook (PDF or PowerPoint) and ask it to convert it.</p>
    <p>3. Load the file it returns: <input type="file" accept=".json,.txt,.md" onchange="pbiFile(this)"> ${PBI.file?`<span class="muted">${esc(PBI.file)}</span>`:""}</p>
    <p class="muted fs12">Nothing is saved before you click Import. Imported plays and calls start unlearned, like the ones you design, and you can open and test them in the designers.</p></div>${pbiReport()}`;
}
