/* ---------- replay 3D (style bobblehead) : relit la trace du moteur 2D ----------
   La trace reste la vérité : positions des 22 joueurs, ballon (hauteur comprise) et moments clés. Ici on n'ajoute que l'orientation, la pose et
   l'habillage. Aucun effet sur le match. Three.js (Game/ui/js/vendor, local : le jeu marche hors ligne) n'est chargé qu'à la première action en 3D.
   Repère : x monde = -(y - largeur/2), z monde = -x du terrain ; 1 unité = 1 yard. L'attaque joue vers -z. */
const R3D=(()=>{
const FW=160/3,PRE=1.0,POST=1.7,PI=Math.PI;
const api={ok:null,cam:"back",PRE,POST,yaw:0,pitch:0,zoom:1};          // ok : null (pas chargé), true, false (WebGL ou bibliothèque indisponible -> 2D)
let T,R,scene,camera,canvas,note,cur=null,Q=null,rigs=[],ball,field,ends=[],losL,fdL,sun,trail,pop,look=false,shake=0,loading=null,W=0,H=0;
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),mix=(a,b,k)=>a+(b-a)*k,sm=(a,b,x)=>{x=clamp((x-a)/(b-a),0,1);return x*x*(3-2*x)};
const angMix=(a,b,k)=>{let d=(b-a)%(2*PI);if(d>PI)d-=2*PI;if(d<-PI)d+=2*PI;return a+d*k};
const V=(x=0,y=0,z=0)=>new T.Vector3(x,y,z);

/* ---------- trace -> action animée ---------- */
const NUM={Q:[1,19],R:[20,39],W:[10,19,80,89],T:[80,89,40,49],O:[60,79],D:[90,99,70,79],L:[50,59,40,49],C:[20,39],S:[20,49]};
function numbers(players){                                                 // le jeu n'a pas de numéros de maillot : numéro stable tiré de l'identifiant, dans la plage du poste
  const used={O:new Set(),D:new Set()};
  return players.map(p=>{const r=NUM[p.g]||[1,99],pool=[];for(let i=0;i<r.length;i+=2)for(let n=r[i];n<=r[i+1];n++)pool.push(n);
    let h=7;for(const c of String(p.i||p.n||p.l))h=(h*31+c.charCodeAt(0))>>>0;let k=h%pool.length,g=0;while(used[p.t].has(pool[k])&&g++<pool.length)k=(k+1)%pool.length;used[p.t].add(pool[k]);return pool[k]})}
function prep(p){
  const tr=p.trace,sc=tr.scale,dt=tr.dt,frames=tr.frames.length>1?tr.frames:[tr.frames[0],tr.frames[0]],bl=tr.ball.length>1?tr.ball:[tr.ball[0],tr.ball[0]],n=frames.length,N=tr.players.length;
  const q={p,dt,n,N,T:(n-1)*dt,los:tr.los,pl:tr.players,num:numbers(tr.players),still:p.id==="presnap",ret:p.down===0&&!tr.players.some(x=>x.g==="Q")};
  q.pos=[...Array(N)].map((_,i)=>frames.map(f=>[-(f[2*i+1]/sc-FW/2),-f[2*i]/sc]));
  q.b=bl.map(b=>[-(b[1]/sc-FW/2),-b[0]/sc,b[2]/sc]);
  const mk=(...k)=>(tr.marks||[]).find(m=>k.includes(m.type)),who=m=>m&&m.player!=null?tr.players.findIndex(x=>x.i===m.player):-1;
  q.th=mk("throw");q.ho=mk("handoff");q.sk=mk("sack");q.scr=mk("scramble");q.got=mk("catch","interception","fair_catch","recovery");q.dead=mk("incomplete","breakup","drop");
  const e=mk("tackle")||(tr.marks||[]).filter(m=>m.type==="end").pop();q.end=q.sk?q.sk.t:e?Math.min(e.t,q.T):q.T;q.how=q.sk||mk("tackle")?"tackled":e&&e.how||"";
  if(p.hl==="td")q.how="touchdown";
  /* porteur du ballon à chaque image : celui qui est sur le ballon, sauf pendant une passe ou un coup de pied */
  const t0=q.th?q.th.t:q.ret?-1:1e9,t1=q.got?q.got.t:1e9;
  q.h=q.b.map((b,k)=>{const t=k*dt;if(t>=t0-1e-6&&t<t1-1e-6)return -1;let w=-1,d=.45;for(let i=0;i<N;i++){const c=q.pos[i][k],x=Math.hypot(c[0]-b[0],c[1]-b[1]);if(x<d){d=x;w=i}}return b[2]<.6?-1:w});
  for(let k=1;k<n;k++)if(q.h[k]<0&&q.h[k-1]>=0&&!(q.th&&k*dt>=q.th.t-1e-6)&&q.b[k][2]>.6)q.h[k]=q.h[k-1];
  q.holder=t=>q.h[clamp(Math.floor(t/dt+1e-6),0,n-1)];
  q.qb=tr.players.findIndex(x=>x.g==="Q");q.ce=tr.players.findIndex(x=>x.g==="O"&&x.l==="C");
  q.passer=q.th?q.h[Math.max(0,Math.round(q.th.t/dt)-1)]:-1;if(q.th&&q.passer<0)q.passer=q.qb;
  q.last=q.holder(q.T);
  q.final=q.how==="tackled"||q.how==="slide"?(q.last>=0?q.last:q.sk?q.qb:-1):-1;
  q.tk=q.how==="tackled"?(q.sk?who(q.sk):p.tk?tr.players.findIndex(x=>x.i===p.tk):-1):-1;
  if(q.final>=0&&q.how==="tackled"&&q.tk<0){let d=3.2;for(let i=0;i<N;i++)if(q.pl[i].t!==q.pl[q.final].t){const a=q.pos[i][n-1],b=q.pos[q.final][n-1],x=Math.hypot(a[0]-b[0],a[1]-b[1]);if(x<d){d=x;q.tk=i}}}
  q.miss=(tr.marks||[]).filter(m=>m.type==="missed_tackle").map(m=>({t:m.t,p:who(m)}));
  /* mains levées : celui qui attrape, ou les deux qui se disputent un ballon perdu */
  q.reach=[];const land=q.got||q.dead;
  if(land){const k=clamp(Math.round(land.t/dt),0,n-1),w=q.got?who(q.got):-1;if(w>=0)q.reach.push(w);else if(q.dead)for(const t of["O","D"]){let b=-1,d=2.3;for(let i=0;i<N;i++)if(q.pl[i].t===t){const x=Math.hypot(q.pos[i][k][0]-q.b[k][0],q.pos[i][k][1]-q.b[k][1]);if(x<d){d=x;b=i}}if(b>=0)q.reach.push(b)}}
  q.landT=land?land.t:0;
  q.cheer=p.hl==="td"||p.hl==="big"?"O":p.hl==="sack"||p.hl==="turnover"?"D":"";
  q.vel=q.pos.map(a=>a.map((_,k)=>{const u=Math.max(0,k-1),v=Math.min(n-1,k+1),d=(v-u)*dt||1;return[(a[v][0]-a[u][0])/d,(a[v][1]-a[u][1])/d]}));
  q.dist=q.pos.map(a=>{let s=0;return a.map((c,k)=>{if(k)s+=Math.hypot(c[0]-a[k-1][0],c[1]-a[k-1][1]);return s})});
  q.head=[];q.back=[];q.eng=[];
  for(let i=0;i<N;i++){const O=q.pl[i].t==="O",g=q.pl[i].g,HH=[],B=[],E=[];let h=O?PI:0;
    for(let k=0;k<n;k++){const t=k*dt,v=q.vel[i][k],s=Math.hypot(v[0],v[1]),me=q.pos[i][k],hold=q.h[k],vd=Math.atan2(v[0],v[1]);
      let near=-1,nd=1.45;if(i!==hold&&t>.15)for(let j=0;j<N;j++)if(q.pl[j].t!==q.pl[i].t&&j!==hold){const c=q.pos[j][k],d=Math.hypot(c[0]-me[0],c[1]-me[1]);if(d<nd){nd=d;near=j}}
      const run=q.ret||q.scr&&t>=q.scr.t||q.ho&&t>q.ho.t||q.got&&t>=q.got.t;
      const block=near>=0&&(g==="O"||q.pl[near].g==="O"||run);
      const foc=hold>=0?q.pos[hold][k]:q.b[k],toBall=Math.atan2(foc[0]-me[0],foc[1]-me[1]);let want=s>.7?vd:h,back=0;
      if(block){const o=q.pos[near][k];want=Math.atan2(o[0]-me[0],o[1]-me[1]);back=Math.cos(want-vd)<0?1:0}
      else if(g==="O"&&!run){want=PI;back=v[1]>0?1:0}
      else if(i===q.qb&&hold===i&&!run){want=PI;back=v[1]>.3?1:0}
      else if(!O&&i!==hold){const away=Math.cos(vd-toBall)<-.2,live=!q.th||t<q.th.t;if(s<1||away&&live&&!q.ret&&s<5.6){want=toBall;back=s>=.7&&away?1:0}}
      else if(O&&s<.7)want=t<.2?PI:toBall;
      h=k?angMix(h,want,.42):want;HH.push(h);B.push(back);E.push(block?1:0)}
    q.head.push(HH);q.back.push(B);q.eng.push(E)}
  return q}
const at=(len,t,dt)=>{const f=clamp(t/dt,0,len-1),k=Math.max(0,Math.min(len-2,Math.floor(f)));return[k,f-k]};
function posAt(a,t,dt){const[k,u]=at(a.length,t,dt),g=i=>a[clamp(i,0,a.length-1)],p0=g(k-1),p1=g(k),p2=g(k+1),p3=g(k+2);
  const c=j=>.5*(2*p1[j]+(p2[j]-p0[j])*u+(2*p0[j]-5*p1[j]+4*p2[j]-p3[j])*u*u+(3*p1[j]-p0[j]-3*p2[j]+p3[j])*u*u*u);return[c(0),c(1)]}

/* ---------- décor ---------- */
function canvasTex(w,h,f){const c=document.createElement("canvas");c.width=w;c.height=h;f(c.getContext("2d"),w,h);const t=new T.CanvasTexture(c);t.encoding=T.sRGBEncoding;t.anisotropy=8;return t}
const fieldTex=()=>canvasTex(3600,1600,(g,w,h)=>{const k=30;for(let i=0;i<24;i++){g.fillStyle=i%2?"#35993d":"#3fae45";g.fillRect(i*5*k,0,5*k,h)}
  g.fillStyle="#fff";for(let y=10;y<=110;y+=5)g.fillRect(y*k-2,0,y%10?4:5,h);
  for(let y=11;y<110;y++)for(const v of[.6,FW/2-3.1,FW/2+2.5,FW-1.2])g.fillRect(y*k-1.5,v*k,3,.6*k);g.fillRect(0,0,w,6);g.fillRect(0,h-6,w,6);
  g.font=`800 ${2.4*k}px "Arial Narrow",Arial`;g.textAlign="center";g.textBaseline="middle";
  for(let y=20;y<=100;y+=10){const s=String(50-Math.abs(60-y));for(const[v,r]of[[8,PI],[FW-8,0]]){g.save();g.translate(y*k,v*k);g.rotate(r);g.fillText(s[0],-1.25*k,0);g.fillText(s[1],1.25*k,0);g.restore()}}});
const crowdTex=()=>{const cols=["#ff5a5f","#ffd23f","#ffffff","#4d8bff","#ff9f1c","#f4b393"],t=canvasTex(1024,256,g=>{g.fillStyle="#5a6a8c";g.fillRect(0,0,1024,256);
  for(let r=0;r<20;r++){g.fillStyle="#46557a";g.fillRect(0,r*12.8,1024,2);for(let i=0;i<150;i++){if(Math.random()<.12)continue;const x=i*6.8+Math.random()*2,y=r*12.8+4;g.fillStyle=cols[Math.random()*6|0];g.fillRect(x,y+3,5,6);g.fillStyle=["#e0b090","#8a5a3c","#c78f6a"][Math.random()*3|0];g.fillRect(x+1,y,3,3)}}});t.wrapS=T.RepeatWrapping;t.repeat.set(3,1);return t};
const flat=(w,h,m,y)=>{const o=new T.Mesh(new T.PlaneGeometry(w,h),m);o.rotation.x=-PI/2;o.position.y=y;scene.add(o);return o};
function build(){
  if(T.ColorManagement){T.ColorManagement.enabled=true;T.ColorManagement.legacyMode=false}
  canvas=document.createElement("canvas");canvas.style.cssText="width:100%;height:100%;display:block;touch-action:pan-y;cursor:grab";
  R=new T.WebGLRenderer({canvas,antialias:true});R.setPixelRatio(Math.min(devicePixelRatio||1,1.75));R.shadowMap.enabled=true;R.shadowMap.type=T.PCFSoftShadowMap;R.outputEncoding=T.sRGBEncoding;
  scene=new T.Scene();scene.background=new T.Color(0x59b8f2);scene.fog=new T.Fog(0x59b8f2,120,320);camera=new T.PerspectiveCamera(42,2,.1,400);
  field=flat(FW,120,new T.MeshLambertMaterial({map:fieldTex()}),0);{const uv=field.geometry.attributes.uv;for(let i=0;i<uv.count;i++)uv.setXY(i,uv.getY(i),uv.getX(i))}field.position.z=-50;field.receiveShadow=true;
  const ap=flat(110,190,new T.MeshLambertMaterial({color:0xd06a3b}),-.03);ap.position.z=-50;ap.receiveShadow=true;
  for(const z of[5,-105]){const m=flat(FW-.4,9.7,new T.MeshLambertMaterial({polygonOffset:true,polygonOffsetFactor:-1}),.01);m.position.z=z;m.receiveShadow=true;ends.push(m)}
  const crowd=new T.MeshBasicMaterial({map:crowdTex(),side:T.DoubleSide}),wallM=new T.MeshLambertMaterial({color:0x5b6b78});
  for(const[x,z,ry,w]of[[-49,-50,PI/2,170],[49,-50,-PI/2,170],[0,-133,0,98],[0,33,PI,98]]){const g=new T.Group(),m=new T.Mesh(new T.PlaneGeometry(w,34),crowd);m.rotation.x=-.95;m.position.set(0,11,-6);const wl=new T.Mesh(new T.BoxGeometry(w,1.5,.5),wallM);wl.position.set(0,.75,8);g.add(m,wl);g.position.set(x,0,z);g.rotation.y=ry;scene.add(g)}
  const pm=new T.MeshLambertMaterial({color:0xffd23f});for(const z of[10,-110])for(const[w,h,x,y]of[[.2,3.4,0,1.7],[6.2,.17,0,3.4],[.14,10,-3.05,8.3],[.14,10,3.05,8.3]]){const m=new T.Mesh(new T.BoxGeometry(w,h,.17),pm);m.position.set(x,y,z);scene.add(m)}
  const strip=c=>flat(FW,.17,new T.MeshBasicMaterial({color:c,transparent:true,opacity:.9,polygonOffset:true,polygonOffsetFactor:-2}),.015);losL=strip(0x2f7bff);fdL=strip(0xffd21f);
  sun=new T.DirectionalLight(0xffffff,.82);sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);Object.assign(sun.shadow.camera,{left:-26,right:26,top:26,bottom:-26,near:1,far:120});sun.shadow.bias=-.0006;sun.shadow.normalBias=.03;scene.add(new T.HemisphereLight(0xffffff,0x9fd68c,.42),sun,sun.target);
  const pr=[];for(let i=0;i<=14;i++){const a=i/14*PI;pr.push(new T.Vector2(Math.sin(a)**1.35*.16,-Math.cos(a)*.27))}
  ball=new T.Group();const bm=new T.Mesh(new T.LatheGeometry(pr,14),new T.MeshToonMaterial({color:0xb5532a,gradientMap:grad()}));bm.castShadow=true;ball.add(bm);for(const y of[-.145,.145]){const r=new T.Mesh(new T.TorusGeometry(.133,.013,6,18),new T.MeshBasicMaterial({color:0xffffff}));r.rotation.x=PI/2;r.position.y=y;ball.add(r)}scene.add(ball);
  trail=new T.Mesh(new T.BufferGeometry(),new T.MeshBasicMaterial({color:0xffe14d,transparent:true,opacity:.55,side:T.DoubleSide,depthWrite:false}));trail.geometry.setAttribute("position",new T.BufferAttribute(new Float32Array(26*6),3));{const ix=[];for(let i=0;i<25;i++)ix.push(2*i,2*i+1,2*i+2,2*i+1,2*i+3,2*i+2);trail.geometry.setIndex(ix)}trail.frustumCulled=false;scene.add(trail);
  const sh=new T.Shape();for(let k=0;k<10;k++){const a=k*PI/5,r=k%2?.12:.28;sh[k?"lineTo":"moveTo"](Math.sin(a)*r,Math.cos(a)*r)}const sg=new T.ShapeGeometry(sh);pop=new T.Group();for(let i=0;i<12;i++)pop.add(new T.Mesh(sg,new T.MeshBasicMaterial({color:i%2?0xffe14d:0xffffff,side:T.DoubleSide,transparent:true})));scene.add(pop);
  canvas.addEventListener("webglcontextlost",e=>{e.preventDefault();api.ok=false});
  const pts=new Map();let pinch=0;
  canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);pts.set(e.pointerId,[e.clientX,e.clientY])};
  canvas.onpointermove=e=>{const p=pts.get(e.pointerId);if(!p)return;if(pts.size===1){api.yaw-=(e.clientX-p[0])*.006;api.pitch=clamp(api.pitch-(e.clientY-p[1])*.004,-1.2,1.2)}pts.set(e.pointerId,[e.clientX,e.clientY]);if(pts.size===2){const[a,b]=[...pts.values()],d=Math.hypot(a[0]-b[0],a[1]-b[1]);if(pinch)api.zoom=clamp(api.zoom*pinch/d,.35,2.2);pinch=d}};
  canvas.onpointerup=canvas.onpointercancel=e=>{pts.delete(e.pointerId);pinch=0};
  canvas.addEventListener("wheel",e=>{if(!e.ctrlKey&&!e.shiftKey)return;e.preventDefault();api.zoom=clamp(api.zoom*Math.exp((e.deltaY||e.deltaX)*.002),.35,2.2)},{passive:false});      // molette seule : la page défile
}
let gradT=null;const grad=()=>{if(gradT)return gradT;gradT=new T.DataTexture(new Uint8Array([120,120,120,255,200,200,200,255,255,255,255,255]),3,1,T.RGBAFormat);gradT.minFilter=gradT.magFilter=T.NearestFilter;gradT.needsUpdate=true;return gradT};

/* ---------- joueurs : une géométrie fusionnée par os (couleur par sommet) + un contour ---------- */
const SKIN=[0x8a5a3c,0x5f3b27,0xc98f68,0xa8714c,0x4a2d1e],BULK={O:[1.03,1.34],D:[1.02,1.27],L:[.99,1.12],T:[1.02,1.12],Q:[.99,1],R:[.93,1.08],W:[.98,.94],C:[.95,.93],S:[.96,.98]};
const D={hip:.50,th:.23,sh:.21,to:.40,hr:.50,ua:.2,fa:.17,rl:.105,ra:.075,w:.24,sw:.31};
const geoC={},boneC={};let toonM,inkM;const geo=(k,f)=>geoC[k]||(geoC[k]=f());
const sph=()=>geo("s",()=>new T.SphereGeometry(1,16,12)),big=()=>geo("S",()=>new T.SphereGeometry(1,24,18)),cyl=(a,b,l)=>geo(`c${a}|${b}|${l}`,()=>{const g=new T.CylinderGeometry(a,b,l,10);g.translate(0,-l/2,0);return g});
function merge(parts){const P=[],N=[],C=[],I=[],v=V(),n=V(),nm=new T.Matrix3();let o=0;
  for(const[g,c,m]of parts){const p=g.attributes.position,q=g.attributes.normal,ix=g.index;nm.getNormalMatrix(m);const col=new T.Color(c);for(let i=0;i<p.count;i++){v.fromBufferAttribute(p,i).applyMatrix4(m);n.fromBufferAttribute(q,i).applyMatrix3(nm).normalize();P.push(v.x,v.y,v.z);N.push(n.x,n.y,n.z);C.push(col.r,col.g,col.b)}
    if(ix)for(let i=0;i<ix.count;i++)I.push(o+ix.getX(i));else for(let i=0;i<p.count;i++)I.push(o+i);o+=p.count}
  const r=new T.BufferGeometry();r.setAttribute("position",new T.Float32BufferAttribute(P,3));r.setAttribute("normal",new T.Float32BufferAttribute(N,3));r.setAttribute("color",new T.Float32BufferAttribute(C,3));r.setIndex(I);return r}
function bone(key,fill){                                                   // fill(add) décrit les pièces ; add(géométrie, couleur, position, échelle, contour, rotation)
  let b=boneC[key];if(!b){const parts=[],ink=[];fill((g,c,[x,y,z]=[0,0,0],[sx,sy,sz]=[1,1,1],out=0,[rx,ry,rz]=[0,0,0])=>{const q=new T.Quaternion().setFromEuler(new T.Euler(rx,ry,rz)),m=k=>new T.Matrix4().compose(V(x,y,z),q,V(sx*k,sy*k,sz*k));parts.push([g,c,m(1)]);if(out)ink.push([g,0,m(out)])});b=boneC[key]=[merge(parts),ink.length?merge(ink):null]}
  toonM=toonM||new T.MeshToonMaterial({vertexColors:true,gradientMap:grad(),side:T.DoubleSide,shadowSide:T.FrontSide});inkM=inkM||new T.MeshBasicMaterial({color:0x141821,side:T.BackSide});
  const o=new T.Group(),m=new T.Mesh(b[0],toonM);m.castShadow=true;o.add(m);if(b[1])o.add(new T.Mesh(b[1],inkM));return o}
const numC={};function numMat(n,col){const k=n+col;return numC[k]||(numC[k]=new T.MeshBasicMaterial({map:canvasTex(128,128,g=>{g.font='800 96px "Arial Narrow",Arial';g.textAlign="center";g.textBaseline="middle";g.fillStyle=col;g.fillText(n,64,70)}),transparent:true,alphaTest:.35}))}
function rig(pl,num,kit,i){
  const[hs,bs]=BULK[pl.g]||[1,1],sk=SKIN[(num*7+i)%5],J=kit.fill,P=kit.trim,wh="#f4f4f0",dk="#1a1c20",stripe=kit.trim,K=`${J}|${P}|${bs}|${sk}`,r=D.hr,hy=r*.9;
  const root=new T.Group(),body=new T.Group();root.add(body);
  const hips=bone("h"+K,a=>a(sph(),P,[0,0,0],[D.w*.86*bs,.158,D.w*.72*bs],1.08));body.add(hips);
  const torso=bone("t"+K,a=>a(sph(),J,[0,D.to*.52,0],[D.w*1.12*bs,D.to*.62,D.w*.92*bs],1.07));hips.add(torso);
  for(const s of[1,-1]){const m=new T.Mesh(geo("num",()=>new T.PlaneGeometry(.34,.34)),numMat(num,kit.text));m.position.set(0,D.to*.5,s*(D.w*.93*bs+.005));if(s<0)m.rotation.y=PI;torso.add(m)}
  const shell=geo("shell",()=>new T.SphereGeometry(1,24,18,PI*.5+.88,PI*2-1.76,0,PI*.74)),top=geo("top",()=>new T.SphereGeometry(1,24,8,0,PI*2,0,PI*.40)),bar=geo("bar",()=>new T.TorusGeometry(1,.055,6,16,PI*.95));
  const head=bone("d"+K,a=>{a(big(),sk,[0,hy-r*.12,r*.22],[r*.8,r*.86,r*.8]);a(shell,J,[0,hy,0],[r*1.06,r*1.08,r*1.14],1.055);a(top,J,[0,hy,0],[r*1.065,r*1.085,r*1.145]);
    for(const x of[-1,1]){a(sph(),"#ffffff",[x*r*.3,hy+r*.02,r*.93],[r*.17,r*.21,r*.1]);a(sph(),dk,[x*r*.27,hy,r*1.02],[r*.085,r*.11,r*.05])}
    a(geo("stripe",()=>new T.TorusGeometry(1,.07,6,22,PI*1.02)),stripe,[0,hy,-r*.02],[r*1.1,r*1.1,r*1.16],0,[0,PI/2,0]);
    for(const y of[-.32,-.58])a(bar,wh,[0,hy+r*y,r*.32],[r*.86,r*.95,r],0,[PI/2,0,.08]);a(geo("vb",()=>new T.CylinderGeometry(.05,.05,.5,6)),wh,[0,hy-r*.42,r*1.26],[r,r,r])});head.position.y=D.to*.98;torso.add(head);
  const arm=s=>{const u=bone("u"+K,a=>{a(sph(),J,[0,0,0],[.12,.11,.12],1.1);a(cyl(D.ra*1.15*bs,D.ra*bs,D.ua),J)});u.position.set(s*D.sw*(.78+.22*bs),D.to*.78,0);torso.add(u);
    const f=bone("f"+K,a=>{a(sph(),sk,[0,0,0],[D.ra*bs,D.ra*bs,D.ra*bs]);a(cyl(D.ra*bs,D.ra*.72*bs,D.fa),sk);a(sph(),wh,[0,-D.fa-.03,0],[.1,.1,.1],1.12)});f.position.y=-D.ua;u.add(f);const hd=new T.Object3D();hd.position.y=-D.fa-.03;f.add(hd);return{u,f,hd}};
  const leg=s=>{const t=bone("l"+K,a=>a(cyl(D.rl*1.12*bs,D.rl*.8*bs,D.th),P));t.position.set(s*D.w*.5*bs,-.03,0);hips.add(t);
    const k=bone("k"+K,a=>{a(sph(),P,[0,0,0],[D.rl*.84*bs,D.rl*.84*bs,D.rl*.84*bs]);a(cyl(D.rl*.78*bs,D.rl*.5*bs,D.sh),wh);a(sph(),wh,[0,-D.sh-.02,.06],[.1,.075,.17],1.1)});k.position.y=-D.th;t.add(k);return{t,k}};
  root.scale.setScalar(hs);scene.add(root);return{root,body,hips,torso,head,aL:arm(1),aR:arm(-1),lL:leg(1),lR:leg(-1),wob:[0,0,0,0]}}

function load(p,kitO,kitD){
  rigs.forEach(r=>scene.remove(r.root));rigs=[];look=false;cur=p;Q=p.trace&&p.trace.frames.length?prep(p):null;
  [kitO,kitD].forEach((k,i)=>{const m=ends[i].material;if(m.map)m.map.dispose();const name=(i?p.defense:p.offense)||"";m.map=canvasTex(1024,188,(g,w,h)=>{g.fillStyle=k.fill;g.fillRect(0,0,w,h);g.fillStyle=k.text;g.font='800 130px "Arial Narrow",Arial';g.textAlign="center";g.textBaseline="middle";g.fillText(name.toUpperCase(),w/2,h/2+8,w*.86)});m.needsUpdate=true});
  const los=Q?Q.los:p.yard;losL.visible=!(Q&&Q.ret);losL.position.z=-los;fdL.visible=!!(p.dist&&p.down);fdL.position.z=-Math.min(100,los+(p.dist||0));
  ball.visible=!!Q;if(Q)rigs=Q.pl.map((x,i)=>rig(x,Q.num[i],x.t==="O"?kitO:kitD,i));else{pop.visible=trail.visible=false}}

/* ---------- pose ---------- */
const STANCE={O:[1.05,.62,1],D:[1.15,.66,1],L:[.5,.80,0],T:[.95,.66,1],W:[.25,.93,0],R:[.45,.84,0],Q:[.2,.93,2],C:[.4,.86,0],S:[.3,.92,0]};
function pose(r,q,i,t,dt){
  const pl=q.pl[i],a=q.pos[i],tt=clamp(t,0,q.T),[k,u]=at(q.n,tt,q.dt),[x,z]=posAt(a,tt,q.dt),v=q.vel[i],vx=mix(v[k][0],v[k+1][0],u),vz=mix(v[k][1],v[k+1][1],u);
  let sp=t<0?0:Math.hypot(vx,vz);const over=t-q.T;if(over>0)sp*=Math.max(0,1-over*1.6);
  const hd=angMix(q.head[i][k],q.head[i][k+1],u),bk=mix(q.back[i][k],q.back[i][k+1],u)>.5,eng=t<0?0:mix(q.eng[i][k],q.eng[i][k+1],u)*(over>.5?0:1);
  let px=x,pz=z;if(over>0){const e=Math.min(.5,over);px+=vx*e*.45;pz+=vz*e*.45}
  r.root.position.set(px,0,pz);r.root.rotation.y=hd;
  const ph=(mix(q.dist[i][k],q.dist[i][k+1],u)+(over>0?over*sp*.5:0))/(.95+sp*.12)*PI*(bk?-1:1)+i*1.3,run=sm(.3,2,sp),f=clamp(sp/8.5,0,1),A=run*(.35+.6*f)*1.15,sL=Math.sin(ph),kn=s=>run*(.25+(.55+1.05*f)*Math.max(0,s));
  let lean=(bk?.12:.08+.30*f)*run,L=[-sL*A,kn(Math.cos(ph))],G=[sL*A,kn(-Math.cos(ph))],aL=[sL*A,-1.35*run-.25],aR=[-sL*A,-1.35*run-.25],oL=.16,oR=.16,bodyX=0,bodyY=0,bodyZ=0,hx=-lean*.7,yaw=run*sL*.12;
  const to=(p,b,c)=>{p[0]=mix(p[0],b[0],c);p[1]=mix(p[1],b[1],c)};
  const st0=q.still?1:1-sm(-.02,.22,t);
  if(st0>0){const c=q.ret?[.3,.9,0]:STANCE[pl.g]||[.3,.9,0],kb=(1-c[1])*2.6,stag=pl.g==="W"?.45:.18;lean=mix(lean,c[0]+Math.sin(performance.now()/700+i)*.012,st0);hx=mix(hx,-c[0]*.8,st0);to(L,[-kb-stag*.5,kb*1.75],st0);to(G,[-kb+stag,kb*1.75+.2],st0);
    if(c[2]===1){to(aR,[-c[0]-.12,-.02],st0);to(aL,[-c[0]+.25,-1.1],st0)}else if(c[2]===2){to(aL,[-.75,-.85],st0);to(aR,[-.75,-.85],st0)}else{to(aL,[-c[0]*.9,-.7],st0);to(aR,[-c[0]*.9,-.7],st0)}}
  if(eng>.02){const w=Math.sin(t*9+i)*.08;lean=mix(lean,.52,eng);to(L,[L[0]*.5-.62,1.12],eng);to(G,[G[0]*.5-.27,1.12],eng);to(aL,[-1.65+w,-.35-w],eng);to(aR,[-1.65-w,-.35+w],eng);hx=mix(hx,-.4,eng)}
  const hold=q.holder(t),qbRun=q.scr&&t>=q.scr.t;
  if(i===q.passer||i===q.qb&&!q.th&&!qbRun&&(!q.ho||t<q.ho.t)){let c=sm(.25,.5,t);if(q.th)c*=1-sm(q.th.t+.3,q.th.t+.6,t);to(aL,[-.85,-1.75],c);to(aR,[-.7,-1.95],c);lean*=1-c*.6;
    if(q.th){const w=sm(q.th.t-.38,q.th.t-.12,t)*(1-sm(q.th.t-.06,q.th.t+.08,t)),fo=sm(q.th.t-.06,q.th.t+.1,t)*(1-sm(q.th.t+.25,q.th.t+.6,t));to(aR,[-2.3,-1.9],w);to(aR,[-1.5,-.1],fo);oR=.16+w*.5;to(aL,[-1.35,-.3],w);yaw=mix(mix(yaw,-.75,w),.45,fo);lean=mix(mix(lean,-.14,w),.32,fo)}}
  if(q.reach.includes(i)){const c=sm(q.landT-.42,q.landT-.1,t)*(1-sm(q.landT+.05,q.landT+.3,t));to(aL,[-2.15,-.35],c);to(aR,[-2.15,-.35],c);hx=mix(hx,-.35,c);yaw*=1-c}
  if(i===hold&&t>0&&(i!==q.qb||qbRun)&&i!==q.passer){const from=q.got?q.got.t:q.ho?q.ho.t:q.scr?q.scr.t:0,c=sm(from+.05,from+.3,t);to(aR,[-.35-sL*.08,-1.95],c);oR=mix(oR,.02,c)}
  const fall=(c,dir,low)=>{bodyX=mix(bodyX,dir*1.42,c);bodyY=mix(bodyY,.17+low,c);lean*=1-c*.8},e=q.end;
  for(const m of q.miss)if(m.p===i&&i!==q.tk){const c=sm(m.t-.16,m.t+.1,t)*(1-sm(m.t+.75,m.t+1.25,t));if(c>0){fall(c,1,0);to(aL,[-2.7,-.2],c);to(aR,[-2.7,-.2],c)}}
  if(i===q.tk&&q.final>=0){const c=sm(e-.2,e+.28,t);if(c>0){const h=q.pos[q.final],o=posAt(h,tt,q.dt),m=q.vel[q.final][q.n-1],dr=over>0?Math.min(.5,over)*.45:0,cx=o[0]+m[0]*dr,cz=o[1]+m[1]*dr,dx=px-cx,dz=pz-cz,L0=Math.hypot(dx,dz)||1,s=sm(e-.25,e+.25,t),w=Math.min(L0,.95)/L0;
    r.root.rotation.y=angMix(hd,Math.atan2(-dx,-dz),Math.min(1,c*2));r.root.position.x=mix(px,cx+dx*w,s);r.root.position.z=mix(pz,cz+dz*w,s);fall(c*.93,1,.12);to(aL,[-1.75,-.6],c);to(aR,[-1.75,-.6],c);oL=oR=.35*c+.16}}
  if(i===q.final){const c=sm(e+.02,e+.5,t);if(c>0){fall(c,q.sk?-1:1,0);bodyZ=.35*c;to(L,[-.7,1],c);to(G,[.1,.5],c)}}
  let hop=0;if(q.cheer===pl.t&&i!==q.final&&i!==q.tk){const w=sm(e+.6,e+.9,t);if(w>0){hop=Math.abs(Math.sin((t+i)*8))*.16*w;to(aL,[-2.9,-.3],w);to(aR,[-2.9,-.3],w)}}
  /* appui : le pied le plus bas touche la pelouse */
  const foot=l=>D.th*Math.cos(l[0])+D.sh*Math.cos(l[0]+l[1]),down=Math.min(1,Math.abs(bodyX)),hipY=mix(Math.max(foot(L),foot(G))+.11+Math.abs(Math.cos(ph))*run*.03,D.hip,down)+hop;
  r.body.rotation.set(bodyX,0,bodyZ);r.body.position.set(0,bodyY,bodyX>0?-.5*Math.sin(bodyX)*D.hip:bodyX<0?.3:0);r.hips.position.y=hipY;r.torso.rotation.set(lean,yaw,0);r.hips.rotation.y=-yaw*.6;
  r.lL.t.rotation.set(L[0],0,.05);r.lL.k.rotation.x=L[1];r.lR.t.rotation.set(G[0],0,-.05);r.lR.k.rotation.x=G[1];r.aL.u.rotation.set(aL[0],0,oL);r.aL.f.rotation.x=aL[1];r.aR.u.rotation.set(aR[0],0,-oR);r.aR.f.rotation.x=aR[1];
  /* la tête est sur un ressort */
  const w=r.wob,d=Math.min(dt,.033),hit=t>e&&t<e+.12&&(i===q.final||i===q.tk)?9:0,key=Math.sin(ph)*f*.5+eng*Math.sin(t*14+i)*.35;w[1]+=(-160*(w[0]-key*.35)-7*w[1])*d+hit*d*30;w[0]+=w[1]*d;w[3]+=(-130*(w[2]-Math.sin(ph*.5)*f*.5)-6*w[3])*d;w[2]+=w[3]*d;r.head.rotation.set(clamp(hx+w[0],-.9,.9),0,clamp(w[2],-.5,.5))}
function flight(q,t,out){const[k,u]=at(q.n,t,q.dt),a=q.b[k],b=q.b[k+1];return out.set(mix(a[0],b[0],u),Math.max(.14,mix(a[2],b[2],u)),mix(a[1],b[1],u))}
function placeBall(q,t){const o=ball.position,hand=i=>{const r=rigs[i];r.root.updateMatrixWorld(true);return r.aR.hd.getWorldPosition(o)},snap=q.ce>=0&&!q.ret,h=q.holder(t);
  ball.rotation.set(.9,0,.4);
  if(snap&&(t<0||q.still)){const c=rigs[q.ce].root.position;o.set(c.x,.14,c.z-.35);ball.rotation.set(PI/2,0,0);return}
  if(snap&&t<.42&&h===q.qb){hand(h);const c=rigs[q.ce].root.position,k=sm(0,.42,t);o.set(mix(c.x,o.x,k),mix(.3,o.y,k)+Math.sin(k*PI)*.35,mix(c.z-.2,o.z,k));return}
  if(h>=0){hand(h);if(h!==q.qb||q.scr&&t>=q.scr.t){const p=V();rigs[h].torso.getWorldPosition(p);o.lerp(p,.25)}ball.rotation.y=rigs[h].root.rotation.y;return}
  flight(q,t,o);const n=flight(q,Math.min(q.T,t+.04),V()).sub(o);if(n.lengthSq()>1e-5){ball.quaternion.setFromUnitVectors(V(0,1,0),n.normalize());if(q.th)ball.rotateY(t*28);else ball.rotateX(t*14)}}
function fx(q,t){const k=(t-q.end)/.75;pop.visible=q.final>=0&&q.how==="tackled"&&k>0&&k<1;
  if(pop.visible){const c=rigs[q.final].root.position;pop.children.forEach((m,i)=>{const a=i/12*2*PI,r=.5+2.2*(1-(1-k)**2);m.position.set(c.x+Math.cos(a)*r,1.1+Math.sin(a*2+1)*.5+k*.7,c.z+Math.sin(a)*r);m.quaternion.copy(camera.quaternion);m.rotateZ(k*5+i);m.scale.setScalar(1.3*(1-k*k));m.material.opacity=1-k*k})}
  const from=q.th?q.th.t:q.ret?0:1e9,stop=q.landT||q.T;trail.visible=t>from&&t<stop;
  if(trail.visible){const p=trail.geometry.attributes.position,o=V();for(let i=0;i<26;i++){flight(q,clamp(t-i*.016,from+q.dt,stop),o);const w=.13*(1-i/26);p.setXYZ(2*i,o.x,o.y+w,o.z);p.setXYZ(2*i+1,o.x,o.y-w,o.z)}p.needsUpdate=true}}

/* ---------- caméra ---------- */
let cp,ct;function cam(q,t,dt){cp=cp||V();ct=ct||V();const b=q?ball.position:V(0,1,-cur.yard),z0=-(q?q.los:cur.yard),bx=b.x*.55,asp=W/H;let p,l,fov=42;
  if(api.cam==="tv"){p=V(31,14,b.z+1.5);l=V(b.x*.75,.4,b.z-3);fov=27}
  else if(api.cam==="ground"&&q){const h=q.holder(Math.max(t,0)),i=t<0&&q.qb>=0?q.qb:h>=0?h:q.reach.length?q.reach[0]:q.last>=0?q.last:0,o=rigs[i].root.position;p=V(o.x+2.6,1.55,o.z+5.3);l=V(o.x-.3,1.15,o.z-4);fov=50}
  else if(q&&q.ret){p=V(b.x*.75,7,b.z+15);l=V(b.x*.85,Math.max(.8,b.y*.7),b.z-5)}
  else{p=V(bx*.7,5.6,z0+13.5+Math.min(0,(b.z-z0)*.72));l=V(bx,.9,Math.min(z0-5.5,b.z-5))}
  if(asp<1.05)fov*=1.25;const o=p.sub(l).multiplyScalar(api.zoom),s=new T.Spherical().setFromVector3(o);s.theta+=api.yaw;s.phi=clamp(s.phi+api.pitch,.12,1.53);o.setFromSpherical(s).add(l);o.y=Math.max(.35,o.y);
  if(!look){look=true;cp.copy(o);ct.copy(l)}else{const k=1-Math.exp(-dt*(api.cam==="ground"?7:5));cp.lerp(o,k);ct.lerp(l,k)}
  camera.position.copy(cp);camera.position.x+=(Math.random()-.5)*shake;camera.position.y+=(Math.random()-.5)*shake;shake*=Math.exp(-dt*7);camera.fov=fov;camera.aspect=asp;camera.updateProjectionMatrix();camera.lookAt(ct)}

/* ---------- interface avec match.js ---------- */
api.load=()=>loading||(loading=new Promise(done=>{const s=document.createElement("script");s.src="/static/js/vendor/three.min.js";s.onerror=()=>{api.ok=false;done(false)};
  s.onload=()=>{try{T=window.THREE;build();note=document.createElement("div");note.style.cssText="position:absolute;left:0;right:0;bottom:0;padding:12px 16px;background:rgba(0,0,0,.6);color:#fff;font-size:15px;text-align:center;display:none";api.ok=true}catch(e){console.warn("3D replay unavailable",e);api.ok=false}done(api.ok)};document.head.appendChild(s)}));
/* un seul canvas (et un seul contexte WebGL) pour toute la partie : on le remet dans la carte à chaque nouvel affichage */
api.mount=box=>{if(canvas.parentNode!==box){box.append(canvas,note);W=0}};
api.view=k=>{api.cam=k;api.yaw=api.pitch=0;api.zoom=1;look=false};
api.restart=()=>{look=false};
api.draw=(box,p,kitO,kitD,t,dt,bump)=>{api.mount(box);const w=box.clientWidth,h=box.clientHeight;if(!w||!h)return;if(w!==W||h!==H){W=w;H=h;R.setSize(w,h,false)}
  if(cur!==p)load(p,kitO,kitD);note.style.display=Q?"none":"block";if(!Q&&note.textContent!==p.text)note.textContent=p.text;
  if(Q){if(bump(Q.end)&&Q.final>=0)shake=.22;if(Q.still)t=-.5;rigs.forEach((r,i)=>pose(r,Q,i,t,dt));placeBall(Q,t)}
  cam(Q,t,dt);if(Q){fx(Q,t);rigs.forEach(r=>r.root.visible=r.root.position.distanceTo(camera.position)>3.4)}                 // une tête collée à l'objectif cacherait l'action
  const f=Q?ball.position:ct;sun.target.position.set(f.x,0,f.z);sun.position.set(f.x-12,34,f.z+14);R.render(scene,camera)};
api.stats=()=>({calls:R.info.render.calls,tris:R.info.render.triangles,geos:R.info.memory.geometries,tex:R.info.memory.textures,Q});
return api})();
