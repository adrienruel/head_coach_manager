/* Filet de sécurité : si l'interface ne démarre pas (erreur de script), on l'affiche au lieu d'une page vide. */
(function(){
  function banner(msg){
    var b=document.getElementById("fatal"); if(!b){b=document.createElement("div");b.id="fatal";
      b.style.cssText="position:fixed;inset:0;z-index:99;background:#7a1f1f;color:#fff;padding:24px;font:14px/1.5 system-ui,sans-serif;overflow:auto";
      document.body.appendChild(b);}
    b.innerHTML="<h2 style='margin:0 0 8px'>The interface failed to start</h2><p>"+msg+"</p><p>Open the browser console (F12) for details. "+
      "If you just updated the game, reload with Ctrl+F5; also check that an old server hasn't remained open (footer: server time and folder).</p>";
  }
  window.showFatal=banner;
  window.addEventListener("error",function(e){banner("Script error: "+(e.message||"inconnue")+(e.lineno?" (line "+e.lineno+")":""));});
  window.addEventListener("unhandledrejection",function(e){console.error(e.reason);});
  setTimeout(function(){var m=document.getElementById("main");if(m&&!m.innerHTML.trim()&&!document.getElementById("fatal")){
    banner("The content did not display after 5 seconds: the server is not responding or returns an error.");
    var t=setInterval(function(){if(m.innerHTML.trim()){clearInterval(t);var b=document.getElementById("fatal");if(b)b.remove();}},500);}},5000);          /* serveur lent : la page finit par arriver */
})();
