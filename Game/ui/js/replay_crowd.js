/* ---------- replay 3D : le public ----------
   Des milliers de petites silhouettes (un seul appel de dessin, animées dans la carte graphique) : assises, debout, qui sautent, qui font la ola, qui rentrent chez elles.
   Aucune règle de jeu : l'humeur se lit dans le score, l'horloge et l'action rejouée. Coupé dans la pause (Controls) ou en qualité basse : la tribune peinte revient. */
const RCROWD=(()=>{
  const PI=Math.PI,clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),N=16;
  /* planche : 16 supporters, assis (en bas) et debout les bras levés (en haut). 0 à 9 : maison, 10 à 12 : sans maillot, 13 à 15 : visiteurs */
  function sheet(g,kit,akit){const skins=["#e0b090","#8a5a3c","#c78f6a","#5f3b27"],hair=["#2a1c14","#4b3524","#8d6a3c","#1b1b1f"],plain=["#f4f4f4","#38507e","#c9ced8"];
    for(let i=0;i<N;i++){const k=i<10?kit:akit||kit,shirt=i<10||i>12?(i%3===1?k.trim:k.fill):plain[i-10],trim=i%3===1?k.fill:k.trim,sk=skins[i%4],cap=i%3===0;
      for(const up of[0,1]){const x=i*64+32,y=up?0:128,by=y+126,hy=y+(up?46:62);g.save();g.beginPath();g.rect(i*64,y,64,128);g.clip();
        g.fillStyle="#26304c";g.fillRect(x-15,by-(up?34:20),30,34);                                          // jambes
        g.fillStyle=shirt;g.beginPath();g.roundRect(x-17,hy+14,34,by-hy-(up?42:30),9);g.fill();
        g.strokeStyle=shirt;g.lineWidth=9;g.lineCap="round";g.beginPath();if(up){g.moveTo(x-14,hy+24);g.lineTo(x-24,hy-8);g.moveTo(x+14,hy+24);g.lineTo(x+24,hy-8)}else{g.moveTo(x-15,hy+24);g.lineTo(x-14,hy+42);g.moveTo(x+15,hy+24);g.lineTo(x+14,hy+42)}g.stroke();
        g.fillStyle=sk;for(const s of[-1,1]){g.beginPath();g.arc(x+s*(up?25:12),up?hy-14:hy+45,5.5,0,7);g.fill()}
        g.beginPath();g.arc(x,hy,18,0,7);g.fill();g.fillStyle=cap?(i>12||i<10?k.fill:"#2b2f3c"):hair[i%4];g.beginPath();g.arc(x,hy-3,18.5,PI,0);g.fill();if(cap){g.fillStyle=trim;g.fillRect(x-19,hy-5,38,4)}
        g.fillStyle="#1a1a22";g.fillRect(x-8,hy+1,4,5);g.fillRect(x+4,hy+1,4,5);
        if(up){g.fillStyle="#5a1f22";g.beginPath();g.ellipse(x,hy+11,5,4,0,0,7);g.fill();
          if(i===2||i===14){g.fillStyle=k.trim;g.beginPath();g.roundRect(x+15,hy-44,16,34,5);g.fill();g.fillRect(x+19,hy-46,7,10)}                        // doigt en mousse
          if(i===5||i===8){g.fillStyle="#fff";g.fillRect(x-27,hy-46,54,24);g.fillStyle=k.fill;g.font="800 17px sans-serif";g.textAlign="center";g.textBaseline="middle";g.fillText(i===5?"GO!":"★★★",x,hy-33)}}
        g.restore()}}}
  /* sièges vides, aux couleurs de la maison : visibles quand le public s'en va */
  function seats(g,w,h,kit){g.fillStyle="#56618c";g.fillRect(0,0,w,h);for(let y=0;y<h;y+=32){g.fillStyle="#7681a8";g.fillRect(0,y+25,w,7);for(let x=0;x<w;x+=32){g.fillStyle=kit.fill;g.globalAlpha=.42;g.beginPath();g.roundRect(x+5,y+7,22,17,5);g.fill();g.globalAlpha=1}}}

  function make(T,scene,pts,CZ,Rr){
    const U={uTime:{value:0},uUp:{value:.1},uUpA:{value:.1},uJump:{value:0},uJumpA:{value:0},uGone:{value:.04},uWave:{value:9}},mat=new T.MeshBasicMaterial({alphaTest:.5,side:T.DoubleSide});
    mat.onBeforeCompile=s=>{Object.assign(s.uniforms,U);
      s.vertexShader="attribute vec4 fan;attribute float ang;uniform float uTime,uUp,uUpA,uJump,uJumpA,uGone,uWave;\n"+s.vertexShader.replace("#include <uv_vertex>",`#include <uv_vertex>
        float away=step(12.5,fan.w),wave=1.-step(.30,abs(mod(ang-uWave+3.14159,6.28318)-3.14159)),up=max(step(fan.x,mix(uUp,uUpA,away)),wave*step(uWave,8.));
        vUv=vec2((vUv.x+fan.w)/16.,(vUv.y+up)/2.);
        float hop=up*mix(uJump,uJumpA,away)*abs(sin(uTime*(5.6+fan.z*1.8)+fan.y*6.28318))*.42+(1.-up)*.03*sin(uTime*1.3+fan.y*6.28318),here=step(uGone,fan.z);`)
        .replace("#include <begin_vertex>","#include <begin_vertex>\ntransformed.y+=hop;transformed.x+=up*.05*sin(uTime*3.+fan.y*6.28318);transformed*=here;")};
    /* une place tous les mètres environ ; un coin de la tribune pour les visiteurs */
    const spots=[],rows=(d0,y0,d1,y1,n,gap,size)=>{for(let r=0;r<n;r++){const f=(r+.5)/n,d=d0+(d1-d0)*f,y=y0+(y1-y0)*f;let rest=Math.random()*gap;
      for(let i=1;i<pts.length;i++){const[ax,az,ac,an]=pts[i-1],[bx,bz,bc,bn]=pts[i],x0=ax+ac*(Rr+d),z0=az+an*(Rr+d),x1=bx+bc*(Rr+d),z1=bz+bn*(Rr+d),L=Math.hypot(x1-x0,z1-z0);
        for(;rest<L;rest+=gap*(.9+Math.random()*.2)){const u=rest/L,c=ac+(bc-ac)*u,s=an+(bn-an)*u;spots.push([x0+(x1-x0)*u,y,z0+(z1-z0)*u+CZ,Math.atan2(-c,-s),size*(.92+Math.random()*.16)])}rest-=L}}};
    rows(1.2,1.8,24.6,13.8,15,1.12,1.5);rows(27.5,19.2,49.5,35.7,12,1.45,1.75);
    const geo=new T.PlaneGeometry(.62,1.24);geo.translate(0,.62,0);const n=spots.length,im=new T.InstancedMesh(geo,mat,n),fan=new Float32Array(n*4),ang=new Float32Array(n),m=new T.Matrix4(),q=new T.Quaternion(),Y=new T.Vector3(0,1,0);
    spots.forEach(([x,y,z,r,s],i)=>{m.compose(new T.Vector3(x,y-.12,z),q.setFromAxisAngle(Y,r),new T.Vector3(s,s,s));im.setMatrixAt(i,m);const a=Math.atan2(z-CZ,x),guest=Math.abs(a-.95)<.24;                    // le coin des visiteurs
      ang[i]=a;fan.set([Math.random(),Math.random(),Math.random(),Math.random()<(guest?.86:.03)?13+Math.floor(Math.random()*3):Math.random()<.2?10+Math.floor(Math.random()*3):Math.floor(Math.random()*10)],i*4)});
    geo.setAttribute("fan",new T.InstancedBufferAttribute(fan,4));geo.setAttribute("ang",new T.InstancedBufferAttribute(ang,1));im.frustumCulled=false;im.matrixAutoUpdate=false;scene.add(im);
    let last=0,from=-1;
    return{mesh:im,mat,n,U,
      /* humeur demandée `m` (voir mood) : on y va progressivement, on se lève plus vite qu'on ne se rassoit */
      tick(now,m){const dt=clamp(now-last,0,.1);last=now;U.uTime.value=now%600;const go=(u,v,a,b)=>{const k=1-Math.exp(-dt*(v>u.value?a:b));u.value+=(v-u.value)*k};
        go(U.uUp,m.up,5,1.1);go(U.uUpA,m.upA,5,1.1);go(U.uJump,m.jump,7,1.5);go(U.uJumpA,m.jumpA,7,1.5);go(U.uGone,m.gone,.15,2);
        if(m.wave){if(from<0)from=now;const a=(now-from)/WAVE;U.uWave.value=a<1.5?((a*2*PI+PI)%(2*PI))-PI:9}else{from=-1;U.uWave.value=9}},
      state:()=>Object.fromEntries(Object.entries(U).map(([k,v])=>[k.slice(1).toLowerCase(),v.value]))}}
  const WAVE=11;                                                                     // secondes pour un tour de stade

  /* l'humeur : `p` action affichée, `home` équipe à domicile, `won` équipe qui vient de réussir quelque chose (ou ""), `big` son importance de 0 à 1 */
  function mood(p,home,won="",big=1){
    const o={up:.10,upA:.10,jump:0,jumpA:0,gone:.04,wave:false,noise:0};if(!p||!home)return o;
    const away=p.offense===home?p.defense:p.offense,s=p.before||p.score||{},d=(s[home]||0)-(s[away]||0),q=p.q||1,left=p.clock==null?900:p.clock,scrim=p.down>0&&!["kickoff","extra_point","two_point"].includes(p.type);
    if(scrim&&p.defense===home&&p.down>=3){o.up=.62;o.jump=.18;o.noise=.5}else if(scrim&&p.offense===home&&p.down>=3)o.up=.06;                        // on pousse sa défense, on se tait pour son attaque
    if(scrim&&p.yard>=80){if(p.defense===home)o.up=Math.max(o.up,.4);else o.upA=.5}
    if(p.type==="kickoff")o.up=.45;
    if(q>=4&&Math.abs(d)<=8&&left<=300){o.up=Math.max(o.up,.55)+.2*(1-left/300);o.upA=.6;o.jump=Math.max(o.jump,.12);o.noise=Math.max(o.noise,.6)}        // fin de match serrée : tout le monde est debout
    if(q===4&&Math.abs(d)>=17)o.gone=.04+(d<0?.6:.32)*clamp((840-left)/720,0,1);else if(q===3&&d<=-24)o.gone=.14;                                       // plié : on rentre avant les bouchons
    if(won){const h=won===home;o.up=h?.35+.62*big:.03;o.upA=h?.03:.35+.62*big;o.jump=h?big:0;o.jumpA=h?0:big;o.noise=h?big:0}
    return o}
  return{make,mood,sheet,seats,WAVE}})();
