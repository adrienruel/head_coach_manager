/* Filet de sécurité : si l'interface ne démarre pas (erreur de script), on l'affiche au lieu d'une page vide. */
(function(){
  function banner(msg){
    var b=document.getElementById("fatal"); if(!b){b=document.createElement("div");b.id="fatal";
      b.style.cssText="position:fixed;inset:0;z-index:99;background:#7a1f1f;color:#fff;padding:24px;font:14px/1.5 system-ui,sans-serif;overflow:auto";
      document.body.appendChild(b);}
    b.innerHTML="<h2 style='margin:0 0 8px'>L'interface n'a pas pu démarrer</h2><p>"+msg+"</p><p>Ouvrez la console du navigateur (F12) pour le détail. "+
      "Si vous venez de mettre le jeu à jour, rechargez avec Ctrl+F5 ; vérifiez aussi qu'un ancien serveur n'est pas resté ouvert (pied de page : heure et dossier du serveur).</p>";
  }
  window.showFatal=banner;
  window.addEventListener("error",function(e){banner("Erreur de script : "+(e.message||"inconnue")+(e.lineno?" (ligne "+e.lineno+")":""));});
  window.addEventListener("unhandledrejection",function(e){console.error(e.reason);});
  setTimeout(function(){var m=document.getElementById("main");if(m&&!m.innerHTML.trim()&&!document.getElementById("fatal"))
    banner("Le contenu ne s'est pas affiché après 5 secondes : le serveur ne répond pas ou renvoie une erreur.");},5000);
})();
