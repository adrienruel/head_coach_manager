/* ---------- replay 3D : le décor et les personnages (style de la planche de référence : figurines, stade au crépuscule) ----------
   Aucune règle de jeu ici. replay3d.js appelle r3dStage(THREE) une fois, puis world(scene) pour le stade et rig(...) pour chaque personnage.
   Repère : z = -yards vers l'en-but adverse, x = largeur (0 au milieu), y = hauteur. Une figurine regarde vers +z. */
function r3dStage(T){
const FW=160/3,PI=Math.PI,CZ=-50;
const V=(x=0,y=0,z=0)=>new T.Vector3(x,y,z);
const rgb=h=>{h=String(h).replace("#","");return h.length===6?[0,2,4].map(i=>parseInt(h.slice(i,i+2),16)/255):[.5,.5,.5]};
const lum=h=>{const[r,g,b]=rgb(h);return .299*r+.587*g+.114*b},sat=h=>{const c=rgb(h),a=Math.max(...c);return a?(a-Math.min(...c))/a:0};
const FONT='"Arial Narrow",Impact,Arial';
function canvasTex(w,h,f,repeat){const c=document.createElement("canvas");c.width=w;c.height=h;f(c.getContext("2d"),w,h);const t=new T.CanvasTexture(c);t.encoding=T.sRGBEncoding;t.anisotropy=8;if(repeat)t.wrapS=t.wrapT=T.RepeatWrapping;return t}

/* ---------- stade ---------- */
const fieldTex=()=>canvasTex(3600,1600,(g,w,h)=>{const k=30;
  for(let i=0;i<24;i++){g.fillStyle=i%2?"#3f6030":"#4a6c38";g.fillRect(i*5*k,0,5*k,h)}
  for(let i=0;i<90000;i++){g.fillStyle=i%2?"rgba(22,44,10,.15)":"rgba(196,208,120,.10)";g.fillRect(Math.random()*w,Math.random()*h,1.5+Math.random()*3,1.4)}
  g.fillStyle="#f6f7f2";for(let y=10;y<=110;y+=5)g.fillRect(y*k-2.5,0,y%10?4:6,h);
  for(let y=11;y<110;y++)for(const v of[.6,FW/2-3.1,FW/2+2.5,FW-1.2])g.fillRect(y*k-1.5,v*k,3.5,.6*k);
  g.font=`800 ${2.5*k}px ${FONT}`;g.textAlign="center";g.textBaseline="middle";
  for(let y=20;y<=100;y+=10){const s=String(50-Math.abs(60-y));for(const[v,r]of[[8.4,PI],[FW-8.4,0]]){g.save();g.translate(y*k,v*k);g.rotate(r);g.fillText(s[0],-1.3*k,0);g.fillText(s[1],1.3*k,0);
    if(y!==60){const d=(y<60?-1:1)*(r?-1:1);g.beginPath();g.moveTo(d*2.9*k,-.35*k);g.lineTo(d*2.9*k,.35*k);g.lineTo(d*3.7*k,0);g.fill()}g.restore()}}});
/* écusson du milieu de terrain : maison (aucun logo réel), aux couleurs et à l'initiale de l'équipe à domicile */
function crest(g,w,h,name,kit){const X=w/2,Y=h/2,s=h/2*.94;const shield=k=>{g.beginPath();g.moveTo(X-s*.86*k,Y-s*.62*k);g.quadraticCurveTo(X-s*.4*k,Y-s*.62*k,X,Y-s*k);g.quadraticCurveTo(X+s*.4*k,Y-s*.62*k,X+s*.86*k,Y-s*.62*k);g.quadraticCurveTo(X+s*.95*k,Y+s*.45*k,X,Y+s*k);g.quadraticCurveTo(X-s*.95*k,Y+s*.45*k,X-s*.86*k,Y-s*.62*k);g.fill()};
  g.globalAlpha=.93;g.fillStyle="#fff";shield(1);g.fillStyle=kit.fill;shield(.92);g.fillStyle=lum(kit.trim)<.12&&lum(kit.fill)<.25?"#fff":kit.trim;shield(.80);g.fillStyle=kit.fill;shield(.75);
  g.fillStyle=kit.text;g.textAlign="center";g.textBaseline="middle";g.font=`800 ${s*1.02}px ${FONT}`;g.fillText((name||"?")[0].toUpperCase(),X,Y-s*.02);g.font=`800 ${s*.2}px ${FONT}`;g.fillText("★ ★ ★",X,Y+s*.6)}
function crowdTex(kit){const cols=[kit.fill,kit.fill,kit.fill,kit.trim,kit.trim,"#f4f4f4","#2b2f3c","#c9ced8","#7d3b36","#38507e"],skins=["#e0b090","#8a5a3c","#c78f6a","#5f3b27"];
  return canvasTex(1024,704,g=>{g.fillStyle="#232a44";g.fillRect(0,0,1024,704);for(let r=0;r<22;r++){const y=r*32;g.fillStyle="#30395a";g.fillRect(0,y+26,1024,6);for(let i=0;i<32;i++){if(Math.random()<.07)continue;const x=i*32+16+Math.random()*6-3,up=Math.random()<.13;g.fillStyle=cols[Math.random()*cols.length|0];g.beginPath();g.roundRect(x-11,y+13,22,17,6);g.fill();if(up)g.fillRect(x-12,y-2,5,18),g.fillRect(x+7,y-2,5,18);g.fillStyle=skins[Math.random()*4|0];g.beginPath();g.arc(x,y+9,7.5,0,7);g.fill();g.fillStyle=Math.random()<.35?cols[0]:["#2a1c14","#4b3524","#8d6a3c","#1b1b1f"][Math.random()*4|0];g.beginPath();g.arc(x,y+7.5,7.8,PI,0);g.fill()}}},true)}
/* tribune en anneau : rectangle arrondi autour du terrain, entre deux écarts (d0, d1) et deux hauteurs */
const Rr=20,bowl=(()=>{const A=39,B=74,pts=[];for(const[sx,sz,a0]of[[1,1,0],[-1,1,PI/2],[-1,-1,PI],[1,-1,PI*1.5]])for(let k=0;k<=8;k++){const a=a0+k/8*PI/2;pts.push([sx*(A-Rr),sz*(B-Rr),Math.cos(a),Math.sin(a)])}pts.push(pts[0]);return pts})();
function ring(d0,y0,d1,y1,mat,uw){const P=[],U=[],I=[];let s=0,last=null;
  bowl.forEach(([cx,cz,c,n],i)=>{const m=[cx+c*(Rr+d0),cz+n*(Rr+d0)];if(last)s+=Math.hypot(m[0]-last[0],m[1]-last[1]);last=m;P.push(m[0],y0,m[1]+CZ,cx+c*(Rr+d1),y1,cz+n*(Rr+d1)+CZ);U.push(s/uw,0,s/uw,1);if(i)I.push(2*i-2,2*i-1,2*i,2*i-1,2*i+1,2*i)});
  const g=new T.BufferGeometry();g.setAttribute("position",new T.Float32BufferAttribute(P,3));g.setAttribute("uv",new T.Float32BufferAttribute(U,2));g.setIndex(I);g.computeVertexNormals();return new T.Mesh(g,mat)}
function world(scene){
  const o={ends:[]},flat=(w,h,m,y,z=CZ)=>{const q=new T.Mesh(new T.PlaneGeometry(w,h),m);q.rotation.x=-PI/2;q.position.set(0,y,z);scene.add(q);return q};
  /* ciel : l'après-midi (match de 13 h), le soir (fin d'après-midi, et par défaut), la nuit (prime time, playoffs) */
  const SKY={day:{c:[[0,"#2f6fc4"],[.5,"#6aa6e4"],[.85,"#b9dcf6"],[1,"#e6f3fb"]],p:"255,255,255",fog:0xb4cfe8,hemi:[0xe8f2ff,.72],sun:[0xfff6e2,.98],rim:.25,crowd:0xd2d2e2,halo:0},
    dusk:{c:[[0,"#26306e"],[.45,"#4b57a8"],[.72,"#8f7fc0"],[.88,"#e0a08f"],[1,"#ffc987"]],p:"255,205,190",fog:0x8a80b8,hemi:[0xd8dcff,.56],sun:[0xfff4e0,.86],rim:.42,crowd:0xb9b4d6,halo:1},
    night:{c:[[0,"#04060f"],[.5,"#0a1130"],[.85,"#1a2350"],[1,"#33396e"]],p:"90,110,170",fog:0x141a38,hemi:[0xc4d0ff,.50],sun:[0xf4f7ff,.92],rim:.55,crowd:0x8f8cba,halo:1.35}};
  const skyTex=k=>canvasTex(1024,512,(g,w,h)=>{const q=g.createLinearGradient(0,0,0,h*.56);SKY[k].c.forEach(([a,c])=>q.addColorStop(a,c));g.fillStyle=q;g.fillRect(0,0,w,h);
    for(let i=0;i<70;i++){const x=Math.random()*w,y=h*(.18+Math.random()*.3),l=40+Math.random()*130;const c=g.createRadialGradient(0,0,0,0,0,1);c.addColorStop(0,`rgba(${SKY[k].p},.20)`);c.addColorStop(1,`rgba(${SKY[k].p},0)`);for(const s of[-w,0,w]){g.save();g.translate(x+s,y);g.scale(l,7+l*.09);g.fillStyle=c;g.fillRect(-1,-1,2,2);g.restore()}}if(k==="night")for(let i=0;i<170;i++){g.fillStyle=`rgba(255,255,255,${.25+Math.random()*.6})`;const r=Math.random()*1.1+.4;g.fillRect(Math.random()*w,Math.random()*h*.40,r,r)}});
  const sky=new T.Mesh(new T.SphereGeometry(420,32,16),new T.MeshBasicMaterial({side:T.BackSide,fog:false,toneMapped:false,map:skyTex("dusk")}));sky.position.z=CZ;scene.add(sky);
  scene.fog=new T.Fog(0x8a80b8,130,420);
  flat(130,190,new T.MeshLambertMaterial({color:0x2c3550}),-.06);const apron=flat(FW+12,132,new T.MeshLambertMaterial({color:0x38552b}),-.04);apron.receiveShadow=true;
  const side=flat(FW+4,124,new T.MeshLambertMaterial({color:0xf2f3ee}),-.02);side.receiveShadow=true;
  const f=flat(FW,120,new T.MeshLambertMaterial({map:fieldTex()}),0);{const uv=f.geometry.attributes.uv;for(let i=0;i<uv.count;i++)uv.setXY(i,uv.getY(i),uv.getX(i))}f.receiveShadow=true;
  const over=k=>({polygonOffset:true,polygonOffsetFactor:-k,polygonOffsetUnits:-k});
  for(const z of[5,-105]){const m=flat(FW-.3,9.8,new T.MeshLambertMaterial({...over(1)}),.008,z);m.receiveShadow=true;o.ends.push(m)}
  o.crest=flat(13,13,new T.MeshLambertMaterial({transparent:true,...over(1)}),.01);o.crest.rotation.z=PI/2;o.crest.receiveShadow=true;
  const strip=c=>flat(FW,.18,new T.MeshBasicMaterial({color:c,transparent:true,opacity:.9,...over(2)}),.015);o.losL=strip(0x2f7bff);o.fdL=strip(0xffd21f);
  /* gradins, bandeau lumineux, projecteurs */
  const crowd=new T.MeshBasicMaterial({color:0xb9b4d6}),dark=new T.MeshLambertMaterial({color:0x26304f,side:T.DoubleSide});crowd.side=T.DoubleSide;
  const low=ring(1,1.7,25,14,crowd,24),up=ring(27,19,50,36,crowd,24);scene.add(ring(0,-.06,0,1.7,dark,10),ring(0,1.7,1,1.7,dark,10),low,ring(25,14,25,19,dark,10),ring(25,19,27,19,dark,10),up,ring(50,36,50,38.5,dark,10));
  const led=new T.MeshBasicMaterial({side:T.DoubleSide,toneMapped:false}),wall=new T.MeshBasicMaterial({side:T.DoubleSide,toneMapped:false,color:0xcfd4e6});scene.add(ring(24.9,14.9,24.9,17.6,led,60),ring(-.05,.25,-.05,1.45,wall,42));
  const bulbs=canvasTex(256,128,g=>{g.fillStyle="#3a4468";g.fillRect(0,0,256,128);for(let i=0;i<8;i++)for(let j=0;j<4;j++){g.fillStyle="#fffdf0";g.beginPath();g.arc(16+i*32,16+j*32,12,0,7);g.fill()}});
  const halo=canvasTex(128,128,g=>{const q=g.createRadialGradient(64,64,0,64,64,64);q.addColorStop(0,"rgba(255,250,225,.85)");q.addColorStop(.25,"rgba(255,240,210,.32)");q.addColorStop(1,"rgba(255,235,205,0)");g.fillStyle=q;g.fillRect(0,0,128,128)});
  const lampM=new T.MeshBasicMaterial({map:bulbs,side:T.DoubleSide,fog:false,toneMapped:false}),haloM=new T.SpriteMaterial({map:halo,blending:T.AdditiveBlending,depthWrite:false,fog:false,toneMapped:false});
  for(const[x,z]of[[-86,-125],[86,-125],[-92,-75],[92,-75],[-92,-25],[92,-25],[-86,30],[86,30]]){const p=new T.Mesh(new T.BoxGeometry(1.1,22,1.1),dark);p.position.set(x,46,z);const l=new T.Mesh(new T.PlaneGeometry(13,6.5),lampM);l.position.set(x,58,z);l.lookAt(0,6,CZ);const s=new T.Sprite(haloM);s.position.copy(l.position);s.scale.set(34,34,1);scene.add(p,l,s)}
  /* poteaux, pylônes */
  const pm=new T.MeshPhongMaterial({color:0xffcf1f,shininess:70}),tube=(l,r,x,y,z,rx=0,rz=0)=>{const m=new T.Mesh(new T.CylinderGeometry(r,r,l,10),pm);m.position.set(x,y,z);m.rotation.set(rx,0,rz);m.castShadow=true;pg.add(m)};let pg;o.posts=[];
  for(const[z,s]of[[10,1],[-110,-1]]){pg=new T.Group();scene.add(pg);o.posts.push(pg);tube(2.6,.13,0,1.3,z+s*2);tube(2.13,.12,0,2.97,z+s,s*-1.22);tube(6.16,.1,0,3.33,z,0,PI/2);for(const x of[-3.08,3.08])tube(9,.07,x,7.83,z)}
  for(const x of[-FW/2,FW/2])for(const z of[0,10,-100,-110]){const m=new T.Mesh(new T.BoxGeometry(.16,.5,.16),new T.MeshLambertMaterial({color:0xff7a1a}));m.position.set(x,.25,z);scene.add(m)}
  /* lumières : projecteurs blancs, ciel bleu-violet, contre-jour chaud */
  const sun=o.sun=new T.DirectionalLight(0xfff4e0,.86);sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);Object.assign(sun.shadow.camera,{left:-26,right:26,top:26,bottom:-26,near:1,far:120});sun.shadow.bias=-.0006;sun.shadow.normalBias=.03;sun.shadow.radius=3;
  const rim=new T.DirectionalLight(0xa9b8ff,.42);rim.position.set(30,24,-140);const hemi=new T.HemisphereLight(0xd8dcff,0x6d8a55,.56);scene.add(hemi,sun,sun.target,rim);
  /* écrans géants, un derrière chaque en-but : redessinés seulement quand leur contenu change */
  const bc=document.createElement("canvas");bc.width=1024;bc.height=480;const bt=new T.CanvasTexture(bc);bt.encoding=T.sRGBEncoding;bt.anisotropy=4;const bm=new T.MeshBasicMaterial({map:bt,toneMapped:false,fog:false});
  for(const s of[1,-1]){const m=new T.Mesh(new T.PlaneGeometry(32,15),bm),b=new T.Mesh(new T.BoxGeometry(33.4,16.4,.8),dark);m.position.set(0,26.4,CZ-s*96);b.position.set(0,26.4,CZ-s*96.6);if(s<0)m.rotation.y=PI;scene.add(b,m)}
  let bkey="";o.board=(d,img)=>{const key=JSON.stringify(d)+!!img;if(key===bkey)return;bkey=key;const g=bc.getContext("2d"),W=1024,H=480,fit=(t,x,y,px,w)=>{g.font=`800 ${px}px ${FONT}`;g.fillText(t,x,y,w)};g.fillStyle="#0a1024";g.fillRect(0,0,W,H);g.textAlign="center";g.textBaseline="middle";
    [[d.away,0],[d.home,W-300]].forEach(([t,x])=>{g.fillStyle=t.fill;g.fillRect(x,0,300,300);g.fillStyle=t.trim;g.fillRect(x,292,300,8);g.fillStyle=t.text;fit(t.name.toUpperCase(),x+150,52,56,270);fit(t.score,x+150,180,190,270)});
    g.fillStyle="#fff";
    if(d.face&&img){g.drawImage(img,W/2-140,8,280,280)}else{fit(d.q,W/2,110,110,380);g.fillStyle="#ffd21f";fit(d.line,W/2,226,74,390)}
    if(d.msg){g.fillStyle=d.msg[1].fill;g.fillRect(0,300,W,180);g.fillStyle=d.msg[1].text;fit(d.msg[0],W/2,394,130,W-60)}else{g.fillStyle="#141c38";g.fillRect(0,300,W,180);g.fillStyle="#fff";fit(d.face?d.face.name.toUpperCase():`${d.away.name} at ${d.home.name}`.toUpperCase(),W/2,394,84,W-60)}
    bt.needsUpdate=true};
  /* habillage aux couleurs de l'équipe à domicile */
  o.dress=(home,kit,away,akit,fame=[])=>{for(const m of[o.crest.material,crowd,led,wall])if(m.map)m.map.dispose();
    o.crest.material.map=canvasTex(1024,1024,(g,w,h)=>crest(g,w,h,home,kit));o.crest.material.needsUpdate=true;kits=[kit,akit||kit];stands();
    const band=(names)=>canvasTex(2048,96,(g,w,h)=>{const n=names.length;names.forEach(([s,k],i)=>{g.fillStyle=k.fill;g.fillRect(i*w/n,0,w/n+1,h);g.fillStyle=lum(k.trim)-lum(k.fill)>.2||lum(k.fill)-lum(k.trim)>.2?k.trim:k.text;g.fillRect(i*w/n,0,w/n+1,7);g.fillRect(i*w/n,h-7,w/n+1,7);g.fillStyle=k.text;g.font=`800 60px ${FONT}`;g.textAlign="center";g.textBaseline="middle";g.fillText(s,(i+.5)*w/n,h/2+4,w/n*.9)})},true);
    const H=(home||"").toUpperCase(),A=(away||"").toUpperCase();led.map=band([[`GO ${H}`,kit],["MAKE SOME NOISE",kit],[`${H} vs ${A}`,kit],["DEFENSE!",kit]]);led.needsUpdate=true;wall.map=band(fame.length?[[H,kit],["★ HALL OF FAME ★",kit],...fame.slice(0,4).map(n=>[n.toUpperCase(),kit])]:[[H,kit],["★ ★ ★",kit],[H,kit],["FOOTBALL",kit],[A,akit]]);wall.needsUpdate=true};
  /* le public : silhouettes animées (replay_crowd.js) devant des sièges vides, ou la tribune peinte d'avant */
  let kits=null,live=null,alive=false;const stands=()=>{if(!kits)return;if(crowd.map)crowd.map.dispose();crowd.map=alive?canvasTex(1024,704,(g,w,h)=>RCROWD.seats(g,w,h,kits[0]),true):crowdTex(kits[0]);crowd.needsUpdate=true;
    if(alive){if(live.mat.map)live.mat.map.dispose();live.mat.map=canvasTex(1024,256,g=>RCROWD.sheet(g,kits[0],kits[1]));live.mat.needsUpdate=true}};
  o.people=on=>{on=on&&typeof RCROWD!=="undefined";if(on===alive)return;alive=on;if(on&&!live){live=RCROWD.make(T,scene,bowl,CZ,Rr);live.mat.color.copy(crowd.color)}if(live)live.mesh.visible=on;stands()};o.crowd=()=>alive?live:null;
  /* le ciel et la lumière viennent de l'heure (mood), puis la météo (replay_weather.js) les voile ; la pluie et la neige tombent autour de la caméra, le terrain fonce ou blanchit */
  const GREY={day:[[0,"#8793a3"],[.5,"#a3adba"],[.85,"#c2c9d1"],[1,"#d8dde2"]],dusk:[[0,"#3f4559"],[.45,"#5c6277"],[.72,"#7f8495"],[.88,"#999aa4"],[1,"#aaa8ab"]],night:[[0,"#05070c"],[.5,"#0f131d"],[.85,"#1c222e"],[1,"#2b313e"]]};
  /* par temps : [début et fin de la brume, part de soleil, part de lumière d'ambiance, voile sur le terrain [couleur, opacité]] */
  const WX={clear:[130,420,1,1,null],cloudy:[120,400,.55,1.05,null],rain:[70,330,.42,.92,[0x06120c,.22]],snow:[60,290,.55,1.08,[0xf4f8ff,.46]],fog:[25,160,.4,1.05,null]};
  const turf=flat(FW+12,132,new T.MeshLambertMaterial({transparent:true,opacity:0,depthWrite:false,...over(1.5)}),.013);turf.visible=false;turf.receiveShadow=true;
  const sky2=typeof RWEATHER!=="undefined"?RWEATHER.make(T,scene):null;
  const greySky=k=>canvasTex(8,512,(g,w,h)=>{const q=g.createLinearGradient(0,0,0,h*.56);GREY[k].forEach(([a,c])=>q.addColorStop(a,c));g.fillStyle=q;g.fillRect(0,0,w,h)});
  let mood="dusk",wx="clear";const paint=()=>{const m=SKY[mood],[near,far,ks,kh,cover]=WX[wx],grey=wx!=="clear";sky.material.map.dispose();sky.material.map=grey?greySky(mood):skyTex(mood);sky.material.needsUpdate=true;
    scene.fog.color.setHex(grey?new T.Color(GREY[mood][2][1]).getHex():m.fog);scene.fog.near=near;scene.fog.far=far;hemi.color.setHex(m.hemi[0]);hemi.intensity=m.hemi[1]*kh;sun.color.setHex(m.sun[0]);sun.intensity=m.sun[1]*ks;rim.intensity=m.rim*ks;crowd.color.setHex(m.crowd);if(live)live.mat.color.setHex(m.crowd);haloM.opacity=Math.min(1,m.halo);haloM.visible=m.halo>0;
    turf.visible=!!cover;if(cover){turf.material.color.setHex(cover[0]);turf.material.opacity=cover[1]}if(sky2)sky2.set(wx)};
  o.mood=k=>{k=SKY[k]?k:"dusk";if(k===mood)return;mood=k;paint()};o.weather=k=>{k=WX[k]?k:"clear";if(k===wx)return;wx=k;paint()};
  o.tick=(now,cheer,m)=>{if(sky2)sky2.tick(now);if(led.map)led.map.offset.x=(now*.012)%1;if(alive&&m)live.tick(now,m);if(crowd.map)crowd.map.offset.y=cheer&&!alive?Math.abs(Math.sin(now*7.5))*.012*cheer:0};
  o.flip=on=>{o.crest.rotation.z=PI/2+(on?PI:0);if(live){live.mesh.rotation.y=on?PI:0;live.mesh.position.z=on?2*CZ:0}};
  return o}

/* ---------- figurines : une géométrie fusionnée par os (couleur par sommet), mate ou brillante ---------- */
const SKIN=["#8a5a3c","#5f3b27","#d9a27c","#a8714c","#4a2d1e","#e6b692"],HAIR=["#1d1512","#2b1c14","#4a3020","#8a5f34","#c79a57","#15131a"];
const BULK={O:[1.05,1.30],D:[1.04,1.24],L:[1.01,1.12],T:[1.04,1.12],Q:[1.02,1],R:[.95,1.08],W:[1,.94],C:[.97,.93],S:[.98,.98],K:[.96,.92]};
const D={hip:.60,th:.28,sh:.25,to:.47,hr:.39,ua:.23,fa:.20,rl:.115,ra:.082,w:.25,sw:.30};
const geoC={},boneC={};const geo=(k,f)=>geoC[k]||(geoC[k]=f());
const sph=()=>geo("s",()=>new T.SphereGeometry(1,13,9)),dot=()=>geo("dot",()=>new T.SphereGeometry(1,8,6)),big=()=>geo("S",()=>new T.SphereGeometry(1,20,14)),cyl=(a,b,l)=>geo(`c${a}|${b}|${l}`,()=>{const g=new T.CylinderGeometry(a,b,l,10,1,true);g.translate(0,-l/2,0);return g});
const TORSO=[[0,-.02],[.17,-.02],[.2,.05],[.215,.14],[.245,.25],[.275,.33],[.27,.385],[.2,.44],[.1,.475],[0,.48]];
const lathe=(a,b,s,l,k=1)=>new T.LatheGeometry(TORSO.slice(a,b).map(p=>new T.Vector2(p[0]*k,p[1])),l===undefined?26:12,s||0,l===undefined?PI*2:l);
let cloth,gloss;const mats=()=>{cloth=cloth||new T.MeshPhongMaterial({vertexColors:true,side:T.DoubleSide,shadowSide:T.FrontSide,shininess:14,specular:0x20222a});gloss=gloss||new T.MeshPhongMaterial({vertexColors:true,side:T.DoubleSide,shadowSide:T.FrontSide,shininess:95,specular:0x8a8d99})};
function merge(parts){const P=[],N=[],C=[],I=[],v=V(),n=V(),nm=new T.Matrix3(),col=new T.Color();let o=0;
  for(const[g,c,m]of parts){const p=g.attributes.position,q=g.attributes.normal,k=g.attributes.color,ix=g.index;nm.getNormalMatrix(m);if(typeof c==="string")col.set(c);
    for(let i=0;i<p.count;i++){v.fromBufferAttribute(p,i);if(typeof c==="function")col.set(c(v));else if(c===null)col.fromBufferAttribute(k,i);v.applyMatrix4(m);n.fromBufferAttribute(q,i).applyMatrix3(nm).normalize();P.push(v.x,v.y,v.z);N.push(n.x,n.y,n.z);C.push(col.r,col.g,col.b)}
    if(ix)for(let i=0;i<ix.count;i++)I.push(o+ix.getX(i));else for(let i=0;i<p.count;i++)I.push(o+i);o+=p.count}
  const r=new T.BufferGeometry();r.setAttribute("position",new T.Float32BufferAttribute(P,3));r.setAttribute("normal",new T.Float32BufferAttribute(N,3));r.setAttribute("color",new T.Float32BufferAttribute(C,3));r.setIndex(I);return r}
/* fill(add) décrit les pièces ; add(géométrie, couleur ou fonction du sommet, position, échelle, rotation, brillant) */
function bone(key,fill){let b=boneC[key];if(!b){const A=[],B=[];fill((g,c,[x,y,z]=[0,0,0],[sx,sy,sz]=[1,1,1],[rx,ry,rz]=[0,0,0],shiny=false)=>(shiny?B:A).push([g,c,new T.Matrix4().compose(V(x,y,z),new T.Quaternion().setFromEuler(new T.Euler(rx,ry,rz)),V(sx,sy,sz))]));b=boneC[key]=[A.length?merge(A):null,B.length?merge(B):null]}
  mats();const o=new T.Group();b.forEach((g,i)=>{if(g){const m=new T.Mesh(g,i?gloss:cloth);m.castShadow=true;o.add(m)}});return o}
const numC={};function numMat(n,col){const k=n+col;return numC[k]||(numC[k]=new T.MeshPhongMaterial({map:canvasTex(256,192,g=>{g.font=`800 176px ${FONT}`;g.textAlign="center";g.textBaseline="middle";g.fillStyle=col;g.fillText(n,128,104,236)}),transparent:true,alphaTest:.4,shininess:10,specular:0x111111,polygonOffset:true,polygonOffsetFactor:-1}))}
const numGeo=()=>geo("num",()=>{const a=[0,PI].map(s=>[lathe(2,7,s-.78,1.56,1.02),"#ffffff",new T.Matrix4()]),g=merge(a),uv=[];for(const[x]of a){const u=x.attributes.uv,p=x.attributes.position;for(let i=0;i<u.count;i++)uv.push(u.getX(i),(p.getY(i)-.05)/.335)}g.setAttribute("uv",new T.Float32BufferAttribute(uv,2));g.deleteAttribute("color");return g});
function face(a,sk,hy,r,i,look,hc){                                              // yeux, sourcils, nez, bouche : le regard décidé de la planche
  const dk="#17130f",hair=hc||HAIR[(i*5+2)%6];
  for(const x of[-1,1]){a(dot(),"#fbfbf7",[x*r*.30,hy+r*.03,r*.80],[r*.165,r*.19,r*.10]);a(dot(),["#5a3a20","#3a5f7a","#40633a","#3a2616"][i%4],[x*r*.28,hy+r*.01,r*.885],[r*.09,r*.115,r*.04]);a(dot(),dk,[x*r*.275,hy+r*.01,r*.915],[r*.05,r*.07,r*.025]);a(dot(),"#ffffff",[x*r*.25,hy+r*.06,r*.935],[r*.022,r*.026,r*.012]);
    const kind=look==="host"||look==="hosttalk";a(dot(),look==="ref"?dk:hair,[x*r*.31,hy+r*(kind?.31:.27),r*(kind?.785:.80)],[r*(kind?.17:.21),r*(kind?.032:.048),r*.075],[0,x*.28,x*(kind?-.16:.24)])}
  a(dot(),sk,[0,hy-r*.14,r*.87],[r*.085,r*.10,r*.09]);if(look==="host")a(geo("smile",()=>new T.TorusGeometry(1,.17,6,18,PI*.62)),"#a8323a",[0,hy-r*.24,r*.81],[r*.21,r*.17,r*.12],[.10,0,PI*1.19]);else{const talk=look==="hosttalk";a(dot(),talk?"#5a1a18":"#7c3f35",[0,hy-r*.40,r*.765],[r*(talk?.14:.19),r*(talk?.085:.028),r*.05])}}
/* type : player (casque), bare (joueur du banc, tête nue), ref, coach, chain (chaîneur : tenue de coach sans micro-casque) */
function rig(pl,num,kit,i,type="player"){
  const ref=type==="ref",host=type==="host"||type==="hosttalk",coach=host||type==="coach"||type==="chain",me=ref||coach?null:kit.me,[hs,bs]=ref||coach?[1.02,1.02]:me?[me[0],(BULK[pl.g]||[1,1])[1]*me[1]]:BULK[pl.g]||[1,1],sk=SKIN[me?me[2]:(num*7+i)%6],wh="#f2f2ee",dk="#1a1c20";
  const J=ref?"#f4f4f4":kit.fill,tr=kit.trim,P=ref?dk:host?"#23262e":coach?"#b99b6b":sat(tr)>.45||lum(tr)>.8?wh:tr,band=Math.abs(lum(tr)-lum(J))<.12?(lum(J)>.5?dk:wh):tr;
  const sock=ref?dk:coach?P:J,shoe=coach||i%3===0?"#e9e9ea":i%3===1?dk:wh,glove=ref||coach?sk:i%4===0?band:i%4===1?dk:wh,sleeve=ref?(v=>dk):null,under=!ref&&!coach&&i%5===2?dk:!ref&&!coach&&i%5===4?wh:sk;
  const hat=kit.hat,HJ=hat?hat[0]:J,HB=hat?(Math.abs(lum(hat[1])-lum(HJ))<.12?(lum(HJ)>.5?dk:wh):hat[1]):band;      // Pro Bowl : chacun garde le casque de son club
  const K=[type,J,tr,bs,sk,i%60,HJ,HB,me?me.slice(3).join("."):""].join("|"),r=D.hr,hy=r*.92,root=new T.Group(),body=new T.Group();root.add(body);
  const hips=bone("h"+[type,P,J,bs].join("|"),a=>{a(sph(),P,[0,.02,0],[D.w*.82*bs,.15,D.w*.68*bs]);a(cyl(.2,.2,.05),ref||coach?dk:band,[0,.13,0],[bs*.99,1,bs*.80])});body.add(hips);
  const torso=bone("t"+[type,J,band,sk,bs].join("|"),a=>{const st=v=>Math.sin(Math.atan2(v.x,v.z)*13)>0?"#f7f7f7":"#15161a";a(ref?geo("lat2",()=>new T.LatheGeometry(TORSO.map(p=>new T.Vector2(...p)),104)):geo("lat",()=>lathe(0,99)),ref?st:J,[0,0,0],[bs,1,bs*.80]);
    a(cyl(.105,.12,.09),sk,[0,.54,0],[bs,1,bs]);if(!ref&&!coach){for(const s of[1,-1])a(sph(),J,[s*.235*bs,.375,0],[.135*bs,.10,.155*bs],[0,0,s*-.35]);a(geo("collar",()=>new T.TorusGeometry(.115,.022,6,20)),band,[0,.468,.01],[bs,bs,1],[PI/2,0,0])}
    if(host){a(sph(),tr,[0,.40,.135],[.075,.115,.085]);for(const s of[1,-1])a(sph(),J,[s*.075,.36,.185],[.05,.15,.035],[0,0,s*.38]);a(sph(),"#1a1c20",[.115,.31,.215],[.016,.026,.014])}
    else if(coach){a(geo("collar",()=>new T.TorusGeometry(.115,.022,6,20)),band,[0,.468,.01],[1.05,1.05,1.4],[PI/2,0,0]);a(sph(),band,[.1,.33,.195],[.04,.04,.012])}});hips.add(torso);torso.position.y=.13;
  if(type!=="ref"&&!coach){const m=new T.Mesh(numGeo(),numMat(num,kit.text));m.scale.set(bs,1,bs*.80);torso.add(m)}
  const head=bone("d"+K,a=>{
    a(big(),sk,[0,hy-r*.06,0],[r*.84,r*.92,r*.86]);face(a,sk,hy,r,i,type,me&&HAIR[me[3]]);if(me&&me[6]){const c=HAIR[me[3]];for(const x of[-1,1]){a(dot(),c,[x*r*.12,hy-r*.30,r*.84],[r*.15,r*.062,r*.06],[0,x*.2,-x*.22]);if(me[6]===2){a(dot(),c,[x*r*.27,hy-r*.34,r*.80],[r*.09,r*.042,r*.045],[0,x*.35,x*.15]);a(dot(),c,[x*r*.35,hy-r*.28,r*.76],[r*.038,r*.075,r*.038],[0,0,-x*.45])}}}if(me&&me[5]>1)a(geo("beard"+me[5],()=>new T.SphereGeometry(1,22,10,0,PI*2,PI*(me[5]===3?.67:.74),PI*(me[5]===3?.33:.26))),HAIR[me[3]],[0,hy-r*.05,r*.02],[r*(me[5]===3?.89:.855),r*(me[5]===3?.99:.935),r*(me[5]===3?.90:.872)]);
    if(type==="player"){const mask=lum(HB)>.75?"#e6e8ec":lum(HB)<.2?"#2a2d34":HB;
      a(geo("shell",()=>new T.SphereGeometry(1,26,16,PI*.5+.80,PI*2-1.60,0,PI*.72)),HJ,[0,hy,0],[r*1.05,r*1.07,r*1.13],[0,0,0],true);a(geo("top",()=>new T.SphereGeometry(1,26,6,0,PI*2,0,PI*.37)),HJ,[0,hy,0],[r*1.055,r*1.075,r*1.135],[0,0,0],true);
      a(geo("stripe",()=>new T.TorusGeometry(1,.055,6,26,PI*1.0)),HB,[0,hy,-r*.02],[r*1.075,r*1.075,r*1.145],[0,PI/2,0],true);
      for(const x of[-1,1]){a(sph(),HB,[x*r*.985,hy+r*.12,-r*.22],[r*.088,r*.22,r*.22],[0,0,0],true);a(sph(),dk,[x*r*.995,hy-r*.16,r*.18],[r*.07,r*.09,r*.09]);a(sph(),dk,[x*r*.30,hy-r*.17,r*.83],[r*.15,r*.035,r*.05])}
      const bar=geo("bar",()=>new T.TorusGeometry(1,.042,5,14,PI*.96));for(const y of[-.20,-.44,-.66])a(bar,mask,[0,hy+r*y,r*.30],[r*.86,r*(y===-.20?.98:.94),r],[PI/2,0,.06],true);
      for(const x of[-.2,.2])a(geo("vb",()=>new T.CylinderGeometry(.04,.04,.5,6)),mask,[x*r,hy-r*.43,r*1.215],[r,r,r],[0,0,0],true)}
    else{const hair=HAIR[me?me[3]:(i*5+2)%6],cut=me?me[4]:-1;for(const x of[-1,1])a(sph(),sk,[x*r*.85,hy-r*.06,0],[r*.12,r*.19,r*.13]);
      if(host){a(geo("hair",()=>new T.SphereGeometry(1,26,14,0,PI*2,0,PI*.5)),hair,[0,hy+r*.10,-r*.06],[r*.95,r*.92,r*.96],[-.20,0,0]);a(sph(),hair,[0,hy-r*.16,-r*.30],[r*.92,r*.92,r*.66]);for(const x of[-1,1]){a(sph(),hair,[x*r*.80,hy-r*.22,r*.06],[r*.22,r*.72,r*.40],[0,0,x*.06]);a(sph(),"#f0cd6a",[x*r*.86,hy-r*.40,r*.38],[r*.05,r*.08,r*.05],[0,0,0],true)}a(sph(),hair,[r*.30,hy+r*.60,r*.56],[r*.52,r*.20,r*.30],[.35,0,-.30]);a(sph(),hair,[-r*.42,hy+r*.62,r*.48],[r*.34,r*.18,r*.30],[.35,0,.45])}
      else if(ref||coach){const c=ref?"#17181c":kit.fill;a(geo("cap",()=>new T.SphereGeometry(1,26,10,0,PI*2,0,PI*.5)),c,[0,hy+r*.18,0],[r*.92,r*.84,r*.94]);a(cyl(1,1,.09),c,[0,hy+r*.27,r*.80],[r*.62,r,r*.62],[.14,0,0]);a(sph(),coach?band:"#ffffff",[0,hy+r*.56,r*.80],[r*.22,r*.17,r*.05],[-.5,0,0]);
        a(sph(),hair,[0,hy-r*.05,-r*.22],[r*.84,r*.72,r*.72]);
        if(type==="coach"){a(geo("hs",()=>new T.TorusGeometry(1,.05,6,22,PI)),"#17181c",[0,hy,0],[r*1.02,r*1.12,r]);for(const x of[-1,1])a(sph(),"#17181c",[x*r*.95,hy-r*.06,r*.02],[r*.15,r*.27,r*.25]);a(cyl(.035,.035,.8),"#17181c",[-r*.90,hy-r*.18,r*.12],[r,r,r],[-1.15,.35,0]);a(sph(),"#17181c",[-r*.36,hy-r*.44,r*.90],[r*.13,r*.08,r*.08])}}
      else{if(cut!==2)a(geo("hair",()=>new T.SphereGeometry(1,26,14,0,PI*2,0,PI*.5)),hair,[0,hy+r*.10,-r*.06],[r*.90,r*(.86+(i%3)*.06),r*.90],[-.22,0,0]);if(me?cut===1||cut===3:i%3!==1)for(let k=0;k<5;k++)a(sph(),hair,[(k-2)*r*.27,hy+r*(.62+.08*(k%2)),r*.52],[r*.22,r*.16,r*.24]);
        if(!me&&i%4===2)a(geo("beard",()=>new T.SphereGeometry(1,22,10,0,PI*2,PI*.60,PI*.4)),hair,[0,hy-r*.05,r*.02],[r*.88,r*.95,r*.89]);if(me?cut===3:i%5===3)a(geo("hb",()=>new T.CylinderGeometry(1,1,.2,24,1,true)),band,[0,hy+r*.42,0],[r*.82,r,r*.86])}}});
  head.position.y=.50;torso.add(head);
  const arm=s=>{const u=bone("u"+[type,J,band,bs,under].join("|"),a=>{a(sph(),J,[0,0,0],[.105*bs,.10,.105*bs]);a(cyl(D.ra*1.28*bs,D.ra*1.12*bs,D.ua*.72),ref?(v=>Math.sin(v.y*75)>0?"#f7f7f7":"#15161a"):J);if(!ref)a(cyl(D.ra*1.15*bs,D.ra*1.13*bs,.03),band,[0,-D.ua*.68,0]);a(cyl(D.ra*.98*bs,D.ra*.9*bs,D.ua*.32),under,[0,-D.ua*.70,0])});u.position.set(s*D.sw*(.62+.36*bs),.375,0);torso.add(u);
    const f=bone("f"+[sk,under,glove,bs,i%6===1].join("|"),a=>{a(sph(),under,[0,0,0],[D.ra*.92*bs,D.ra*.92*bs,D.ra*.92*bs]);a(cyl(D.ra*.95*bs,D.ra*.68*bs,D.fa),under);if(i%6===1)a(cyl(D.ra*.8*bs,D.ra*.78*bs,.045),"#f4f4f4",[0,-D.fa*.72,0]);a(sph(),glove,[0,-D.fa-.035,.008],[.07,.082,.062]);a(sph(),glove,[-s*.045,-D.fa-.02,.04],[.028,.045,.028])});f.position.y=-D.ua;u.add(f);const hd=new T.Object3D();hd.position.y=-D.fa-.05;f.add(hd);return{u,f,hd}};
  const leg=s=>{const t=bone("l"+[type,P,band,J,bs,s].join("|"),a=>{a(cyl(D.rl*1.16*bs,D.rl*.86*bs,D.th),P);if(!ref&&!coach)a(cyl(1,.8,D.th*.98),Math.abs(lum(P)-lum(J))<.12?band:J,[s*D.rl*.98*bs,0,0],[.022,1,.045],[0,0,s*-.09])});t.position.set(s*D.w*.46*bs,-.03,0);hips.add(t);
    const k=bone("k"+[type,P,sock,shoe,sk,bs].join("|"),a=>{a(sph(),P,[0,0,0],[D.rl*.87*bs,D.rl*.87*bs,D.rl*.87*bs]);a(cyl(D.rl*.84*bs,D.rl*.74*bs,D.sh*.34),P);a(cyl(D.rl*.74*bs,D.rl*.55*bs,D.sh*.70),sock,[0,-D.sh*.30,0]);a(sph(),shoe,[0,-D.sh-.015,.055],[.078,.066,.155]);a(sph(),dk,[0,-D.sh-.05,.055],[.082,.032,.16])});k.position.y=-D.th;t.add(k);return{t,k}};
  root.scale.setScalar(hs);return{root,body,hips,torso,head,type,aL:arm(1),aR:arm(-1),lL:leg(1),lR:leg(-1),wob:[0,0,0,0]}}
/* fige des figurines déjà posées en un seul objet (banc de touche) */
function bake(rigs){const parts=[];for(const r of rigs){r.root.updateMatrixWorld(true);r.root.traverse(m=>{if(m.isMesh&&m.geometry.attributes.color)parts.push([m.geometry,null,m.matrixWorld])})}mats();return new T.Mesh(merge(parts),cloth)}
/* ---------- chaînes : deux perches reliées par la chaîne, et la perche du down ---------- */
function chains(scene){const pole=(h,cap)=>bone("pole"+h+cap,a=>{for(let i=0;i<6;i++)a(cyl(.035,.035,h/6),i%2?"#f4f4f4":"#ff6a1a",[0,h-i*h/6,0]);if(cap){a(new T.CylinderGeometry(.24,.24,.06,20),"#ff6a1a",[0,h+.2,0],[1,1,1],[0,0,PI/2]);a(new T.CylinderGeometry(.13,.13,.07,16),"#15161a",[0,h+.2,0],[1,1,1],[0,0,PI/2])}});
  const rear=pole(2.1,true),front=pole(2.1,true),box=pole(2.0,false),num=[1,2,3,4].map(n=>canvasTex(128,128,(g,w,h)=>{g.fillStyle="#15161a";g.fillRect(0,0,w,h);g.fillStyle="#ff8a2a";g.font=`800 118px ${FONT}`;g.textAlign="center";g.textBaseline="middle";g.fillText(n,w/2,h/2+8)}));
  const face=new T.MeshBasicMaterial({map:num[0],toneMapped:false}),dk=new T.MeshLambertMaterial({color:0x15161a}),plate=new T.Mesh(new T.BoxGeometry(.12,.62,.62),[face,face,dk,dk,dk,dk]);plate.position.y=2.25;plate.castShadow=true;box.add(plate);
  const N=14,g=new T.BufferGeometry();g.setAttribute("position",new T.BufferAttribute(new Float32Array((N+1)*3),3));const line=new T.Line(g,new T.LineBasicMaterial({color:0xe8e2d0}));line.frustumCulled=false;for(const o of[rear,front,box,line])scene.add(o);
  return{rear,front,box,line,down(n){const m=num[Math.max(0,Math.min(3,n-1))];if(face.map!==m){face.map=m;face.needsUpdate=true}},
    link(){const a=rear.position,b=front.position,q=g.attributes.position,L=Math.abs(a.z-b.z),sag=Math.max(.15,1.5-L*.12);for(let i=0;i<=N;i++){const u=i/N;q.setXYZ(i,a.x+(b.x-a.x)*u,Math.max(.05,1.0-sag*4*u*(1-u)*.62),a.z+(b.z-a.z)*u)}q.needsUpdate=true}}}
/* ---------- fanfare de la mi-temps : trois pupitres figés en deux poses (pas gauche, pas droit), dessinés par instances ---------- */
const COLS=6,ROWS=6;
function band(scene,kit){const n=COLS*ROWS,parts=[0,1,2].map(v=>[0,1].map(f=>{const r=rig({g:"C"},0,kit,[0,2,5][v],"chain"),k=f?1:-1,L=r.lL,G=r.lR;
    L.t.rotation.x=f?-1.05:.08;L.k.rotation.x=f?1.15:.05;G.t.rotation.x=f?.08:-1.05;G.k.rotation.x=f?.05:1.15;r.hips.position.y=.64;
    const hold=(x,y,z,add)=>{const b=bone("inst"+v+kit.fill+kit.trim,add);b.position.set(x,y,z);r.torso.add(b)};
    if(v===0){r.aL.u.rotation.set(-.75+k*.12,0,.15);r.aL.f.rotation.x=-1.0;r.aR.u.rotation.set(-.75-k*.12,0,-.15);r.aR.f.rotation.x=-1.0;hold(0,.10,.36,a=>{a(new T.CylinderGeometry(.2,.2,.24,18),kit.fill,[0,0,0]);for(const y of[-.12,.12])a(new T.CylinderGeometry(.21,.21,.03,18),"#f2f2ee",[0,y,0])})}
    else if(v===1){r.aL.u.rotation.set(-1.45,0,-.25);r.aL.f.rotation.x=-1.25;r.aR.u.rotation.set(-1.45,0,.25);r.aR.f.rotation.x=-1.25;hold(0,.62,.44,a=>{a(new T.CylinderGeometry(.03,.03,.42,8),"#f2b632",[0,0,0],[1,1,1],[PI/2,0,0]);a(new T.CylinderGeometry(.15,.035,.22,16,1,true),"#ffcf4d",[0,0,.31],[1,1,1],[PI/2,0,0])})}
    else{r.aL.u.rotation.set(-2.7,0,.1+k*.22);r.aL.f.rotation.x=-.2;r.aR.u.rotation.set(-.4,0,-.5);r.aR.f.rotation.x=-1.6;hold(D.sw,.95,.30,a=>{a(new T.CylinderGeometry(.018,.018,1.3,6),"#f4f4f4",[0,.35,0]);a(new T.BoxGeometry(.75,.46,.02),kit.trim===kit.fill?"#ffffff":kit.trim,[.38,.76,0]);a(new T.BoxGeometry(.75,.14,.03),kit.fill,[.38,.76,0])})}
    r.root.updateMatrixWorld(true);const m=bake([r]),i=new T.InstancedMesh(m.geometry,m.material,n/3);i.castShadow=true;i.frustumCulled=false;i.visible=false;scene.add(i);return i}));
  /* figures : bloc, cercle, initiale de l'équipe (points tirés de la lettre dessinée) */
  const letter=t=>{const c=document.createElement("canvas");c.width=c.height=60;const g=c.getContext("2d");g.font="900 62px Arial";g.textAlign="center";g.textBaseline="middle";g.fillText(t,30,33);const d=g.getImageData(0,0,60,60).data,P=[];for(let y=0;y<60;y+=1)for(let x=0;x<60;x+=1)if(d[(y*60+x)*4+3]>128)P.push([x,y]);
    const out=[P[Math.floor(P.length/2)]];while(out.length<n){let b=null,bd=-1;for(const p of P){let m=1e9;for(const q of out)m=Math.min(m,(p[0]-q[0])**2+(p[1]-q[1])**2);if(m>bd){bd=m;b=p}}out.push(b)}return out.map(([x,y])=>[(x-30)*.42,(y-30)*.42])};      // points les plus éloignés les uns des autres
  const figs=[[...Array(n)].map((_,i)=>[(i%COLS-2.5)*2.3,(Math.floor(i/COLS)-2.5)*2.0]),[...Array(n)].map((_,i)=>{const inn=i<12,a=(inn?i/12:(i-12)/24)*PI*2;return[Math.cos(a)*(inn?3.6:8),Math.sin(a)*(inn?3.6:8)]}),letter((kit.name||"H")[0].toUpperCase())];
  /* chaque musicien va à la place libre la plus proche de la figure suivante */
  const seq=[figs[0]],more=()=>{const to=[...figs[seq.length%3]];seq.push(seq[seq.length-1].map(p=>{let b=0,bd=1e9;to.forEach((q,j)=>{const d=(p[0]-q[0])**2+(p[1]-q[1])**2;if(d<bd){bd=d;b=j}});return to.splice(b,1)[0]}))};
  const m4=new T.Matrix4(),q=new T.Quaternion(),up=V(0,1,0),sc=V(1,1,1),HOLD=6.5,MOVE=3.5,CYC=HOLD+MOVE;
  return{show(t,on){for(const v of parts)for(const i of v)i.visible=false;if(!on)return;while(seq.length<Math.floor(t/CYC)+2)more();const beat=t*1.97,f=Math.floor(beat)%2,k=Math.floor(t/CYC),u=Math.max(0,(t%CYC-HOLD)/MOVE),e=u*u*(3-2*u),march=u>0&&u<1,y=Math.abs(Math.sin(beat*PI))*.07;
      const A=seq[k],B=seq[k+1];parts.forEach((v,j)=>{const im=v[f];im.visible=true;for(let i=0;i<n/3;i++){const w=i*3+j,a=A[w],b=B[w],dx=b[0]-a[0],dz=b[1]-a[1],h=march&&Math.hypot(dx,dz)>.4?Math.atan2(dx,dz):0;m4.compose(V(a[0]+dx*e,y,CZ+a[1]+dz*e),q.setFromAxisAngle(up,h),sc);im.setMatrixAt(i,m4)}im.instanceMatrix.needsUpdate=true})},
    dispose(){for(const v of parts)for(const i of v){scene.remove(i);i.geometry.dispose();i.dispose()}}}}
return{world,rig,bake,chains,band,canvasTex,D,V,lum,FONT}}
