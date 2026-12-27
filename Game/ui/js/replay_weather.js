"use strict";
/* Météo du match, uniquement visuelle : le moteur n'en tient pas compte. Elle est tirée du lieu et de la date (même match = même temps), jamais de hasard au chargement. */
const RWEATHER=(()=>{
  const KINDS=[["clear","Clear"],["cloudy","Cloudy"],["rain","Rain"],["snow","Snow"],["fog","Fog"]];
  const DOME=["Falcons","Lions","Saints","Vikings","Raiders","Rams","Chargers","Cowboys","Texans","Cardinals","Colts"],
    COLD=["Packers","Bears","Bills","Patriots","Browns","Steelers","Bengals","Jets","Giants","Eagles","Ravens","Commanders","Broncos","Chiefs"],
    WET=["Seahawks"];                                          // les autres stades sont tempérés ou chauds
  /* chances sur 100 de [couvert, pluie, neige, brouillard] ; le reste : ciel dégagé. Saisons : 0 août-septembre, 1 octobre-novembre, 2 décembre-janvier */
  const ODDS={cold:[[20,10,0,2],[25,18,3,6],[25,10,28,7]],wet:[[30,25,0,4],[35,35,0,8],[30,40,8,8]],mild:[[20,14,0,1],[22,14,0,4],[26,18,2,6]]};
  const hash=s=>{let h=2166136261;for(let i=0;i<s.length;i++){h^=s.charCodeAt(i);h=Math.imul(h,16777619)}h^=h>>>13;h=Math.imul(h,0x5bd1e995);return(h^(h>>>15))>>>0};
  const season=g=>g.playoff?2:g.preseason?0:(+g.week||1)<=4?0:(+g.week||1)<=12?1:2;
  function pick(g){
    if(g.neutral||DOME.includes(g.home))return"clear";
    const odds=ODDS[COLD.includes(g.home)?"cold":WET.includes(g.home)?"wet":"mild"][season(g)];let r=hash([g.home,g.year,g.week,g.game_id].join("|"))%100;
    for(let i=0;i<4;i++){if(r<odds[i])return["cloudy","rain","snow","fog"][i];r-=odds[i]}
    return"clear"}
  /* pluie et neige : un volume de particules qui suit la caméra, entièrement animé par la carte graphique */
  function make(T,scene){
    const BOX=[44,26,44],t={value:0},wrap=`uniform float t;const vec3 B=vec3(${BOX.map(v=>v.toFixed(1)).join(",")});vec3 wrap(vec3 p){return mod(p-cameraPosition+B*.5,B)+cameraPosition-B*.5;}`;
    const seeds=(n,per)=>{const a=new Float32Array(n*per*3),tail=new Float32Array(n*per);for(let i=0;i<n;i++){const p=[Math.random()*BOX[0],Math.random()*BOX[1],Math.random()*BOX[2]];for(let k=0;k<per;k++){a.set(p,(i*per+k)*3);tail[i*per+k]=k}}
      const g=new T.BufferGeometry();g.setAttribute("position",new T.BufferAttribute(a,3));g.setAttribute("tail",new T.BufferAttribute(tail,1));return g};
    const mat=(vertexShader,fragmentShader)=>new T.ShaderMaterial({uniforms:{t},vertexShader,fragmentShader,transparent:true,depthWrite:false});
    const rain=new T.LineSegments(seeds(5000,2),mat(`attribute float tail;${wrap}void main(){vec3 p=wrap(position+vec3(2.0,-19.0,0.0)*t);p+=vec3(-0.07,0.65,0.0)*tail;gl_Position=projectionMatrix*viewMatrix*vec4(p,1.0);}`,
      `void main(){gl_FragColor=vec4(0.80,0.86,0.95,0.42);}`));
    const snow=new T.Points(seeds(4200,1),mat(`${wrap}void main(){vec3 p=position+vec3(0.0,-1.7,0.0)*t;p.x+=sin(t*0.8+position.z)*0.6;p.z+=cos(t*0.6+position.x)*0.5;vec4 mv=viewMatrix*vec4(wrap(p),1.0);gl_PointSize=clamp(90.0/-mv.z,1.6,9.0);gl_Position=projectionMatrix*mv;}`,
      `void main(){float d=length(gl_PointCoord-0.5);if(d>0.5)discard;gl_FragColor=vec4(1.0,1.0,1.0,0.9*smoothstep(0.5,0.2,d));}`));
    for(const m of[rain,snow]){m.frustumCulled=false;m.visible=false;m.renderOrder=5;scene.add(m)}
    return{set(k){rain.visible=k==="rain";snow.visible=k==="snow"},tick(now){t.value=now%600}}}
  return{KINDS,pick,make}})();
if(typeof module!=="undefined")module.exports=RWEATHER;
