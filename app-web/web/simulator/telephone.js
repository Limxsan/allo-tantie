// Téléphone à touches du simulateur : l'écran, les touches, les bips et les sonneries.
//
// Les actions de l'appel restent celles d'app.js (les mêmes fonctions que l'ancienne interface) :
// - touches 0-9, *, # : les boutons .key (app.js envoie la touche au serveur pendant l'appel) ;
// - décrocher : le bouton #answer d'app.js (démarre l'appel du serveur) ;
// - raccrocher : le bouton #hangup d'app.js (efface l'appel côté serveur).
// L'écran ne montre que ce qu'un vrai téléphone afficherait : un numéro neutre, « Service client ».
"use strict";

(() => {
  const URL_CONSOLE = "/console/";                 // console de l'écoutante (rôle 3) : à changer ici si besoin
  const NUMERO_RAPPEL = "+225 00 00 00 00 00";     // numéro neutre et FICTIF du rappel
  const NOM_RAPPEL = "Service client";

  const $ = (id) => document.getElementById(id);
  const ecran = $("ecran-contenu");
  let etat = "repos";        // repos, composition, appel_sortant, appel_coupe, entrant, en_appel, fin
  let numero = "";
  let debutAppel = null;
  let chrono = null;
  let finAttendue = false;   // le serveur a terminé l'appel : on affiche la fin quand la voix s'arrête
  let minuteurs = [];
  let sonnerie = null;

  // ---------------------------------------------------------------- écran

  function afficher(lignes, gauche = "", droite = "") {
    ecran.replaceChildren(...lignes.map(([classe, texte]) => {
      const ligne = document.createElement("div");
      ligne.className = classe;
      ligne.textContent = texte;
      return ligne;
    }));
    $("ecran-gauche").textContent = gauche;
    $("ecran-droite").textContent = droite;
  }

  const heure = () => new Date().toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  const date = () => new Date().toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" });
  function duree() {
    const s = Math.max(0, Math.floor((Date.now() - debutAppel) / 1000));
    return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  }

  function plusTard(fonction, ms) { minuteurs.push(setTimeout(fonction, ms)); }
  function annulerMinuteurs() { minuteurs.forEach(clearTimeout); minuteurs = []; }

  // ---------------------------------------------------------------- sons (WebAudio, aucun fichier)

  let audio = null;
  const DTMF = {
    1: [697, 1209], 2: [697, 1336], 3: [697, 1477], 4: [770, 1209], 5: [770, 1336], 6: [770, 1477],
    7: [852, 1209], 8: [852, 1336], 9: [852, 1477], "*": [941, 1209], 0: [941, 1336], "#": [941, 1477],
  };

  function tonalite(frequences, duree_s, volume = 0.06) {
    if (!$("sons").checked) return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      const t = audio.currentTime;
      const gain = audio.createGain();
      gain.gain.setValueAtTime(0, t);
      gain.gain.linearRampToValueAtTime(volume, t + 0.01);
      gain.gain.setValueAtTime(volume, t + Math.max(0.02, duree_s - 0.02));
      gain.gain.linearRampToValueAtTime(0, t + duree_s);
      gain.connect(audio.destination);
      for (const f of frequences) {
        const o = audio.createOscillator();
        o.frequency.value = f;
        o.connect(gain);
        o.start(t);
        o.stop(t + duree_s);
      }
    } catch (e) { /* pas de son : le téléphone marche quand même */ }
  }

  function arreterSonnerie() { clearInterval(sonnerie); sonnerie = null; }
  function sonner() {
    arreterSonnerie();
    const motif = () => [0, 180, 360].forEach((d) => setTimeout(() => etat === "entrant" && tonalite([1320, 1650], 0.12), d));
    motif();
    sonnerie = setInterval(motif, 1800);
  }

  // ---------------------------------------------------------------- états du téléphone

  function repos() {
    etat = "repos";
    numero = "";
    finAttendue = false;
    arreterSonnerie();
    clearInterval(chrono);
    afficher([["grand", heure()], ["petit", date()]], "Menu", "Noms");
  }

  function composer(touche) {
    if (numero.length >= 15) return;
    numero += touche;
    etat = "composition";
    afficher([["numero", numero]], "Effacer", "");
  }

  function appeler() {
    etat = "appel_sortant";
    afficher([["petit clignote", "Appel..."], ["numero", numero]]);
    addLog("ev", "La femme appelle le numéro court du simulateur : un appel manqué suffit, il ne lui coûte rien.");
    tonalite([440, 480], 1.0);
    plusTard(() => tonalite([440, 480], 1.0), 2000);
    plusTard(() => {           // l'appel coupe tout seul : c'est le « bip »
      etat = "appel_coupe";
      tonalite([950], 0.35, 0.07);
      afficher([["moyen", "Appel terminé"], ["petit", numero], ["petit", "00:00"]]);
      addLog("ev", "Appel manqué reçu par le serveur. Le numéro n'est pas gardé. Rappel depuis un numéro neutre.");
    }, 4200);
    plusTard(() => { if (etat === "appel_coupe") repos(); }, 6700);
    plusTard(() => { if (etat === "repos") entrant(); }, 8200);
  }

  function entrant() {
    etat = "entrant";
    afficher([["petit clignote", "Appel entrant"], ["moyen", NOM_RAPPEL], ["petit", NUMERO_RAPPEL]], "Répondre", "Refuser");
    sonner();
  }

  function decrocher() {
    arreterSonnerie();
    etat = "en_appel";
    debutAppel = Date.now();
    finAttendue = false;
    const montrer = () => afficher([["petit", NOM_RAPPEL], ["moyen inverse", "En appel"], ["moyen", duree()]], "", "");
    montrer();
    clearInterval(chrono);
    chrono = setInterval(() => { if (etat === "en_appel") montrer(); }, 500);
    $("answer").click();     // app.js : démarre l'appel du serveur (mêmes fonctions qu'avant)
  }

  function finAppel() {
    clearInterval(chrono);
    finAttendue = false;
    etat = "fin";
    afficher([["moyen", "Appel terminé"], ["petit", NOM_RAPPEL], ["petit", duree()]]);
    plusTard(() => { if (etat === "fin") repos(); }, 3500);
  }

  // ---------------------------------------------------------------- touches

  document.querySelectorAll(".key").forEach((bouton) => bouton.addEventListener("click", () => {
    const touche = bouton.dataset.key;
    tonalite(DTMF[touche], 0.13);
    if (etat === "repos" || etat === "composition") composer(touche);
    // Pendant l'appel, app.js envoie la touche au serveur (9 = danger, 0 = conseillère, # = sortie...).
  }));

  $("verte").addEventListener("click", () => {
    if (etat === "composition" && numero) appeler();
    else if (etat === "entrant") decrocher();
  });

  // app.js a son propre écouteur sur #hangup (pause de la voix, effacement de l'appel côté serveur).
  $("hangup").addEventListener("click", () => {
    annulerMinuteurs();
    if (etat === "en_appel") finAppel();
    else if (etat !== "fin") repos();
  });

  // Réponses du serveur (signaux envoyés par app.js) : fin d'appel après la dernière phrase.
  document.addEventListener("simulateur:reponse", (e) => {
    if (e.detail && e.detail.ended && etat === "en_appel") finAttendue = true;
  });
  document.addEventListener("simulateur:fin-lecture", () => {
    if (finAttendue && etat === "en_appel") finAppel();
  });

  // Après l'envoi de la question tapée, le clavier de l'ordinateur revient au téléphone.
  $("ask").addEventListener("submit", () => setTimeout(() => $("question").blur(), 0));

  // Clavier de l'ordinateur : chiffres, * et #, Entrée = touche verte, Échap = touche rouge.
  function appuyer(bouton) {
    bouton.classList.add("appuyee", "pressed");
    setTimeout(() => bouton.classList.remove("appuyee", "pressed"), 150);
    bouton.click();
  }
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
    if (e.target.closest && e.target.closest("input, textarea, select")) return;   // elle écrit sa question
    if (/^[0-9*#]$/.test(e.key)) {
      e.preventDefault();
      appuyer(document.querySelector(`.key[data-key="${CSS.escape(e.key)}"]`));
    } else if (e.key === "Enter") {
      e.preventDefault();
      appuyer($("verte"));
    } else if (e.key === "Escape") {
      e.preventDefault();
      appuyer($("hangup"));
    }
  });

  // ---------------------------------------------------------------- panneau du jury : détails techniques

  // Lignes qui répètent un bandeau ou décrivent la mécanique du moteur : masquées par défaut.
  // (la décision du moteur s'écrit « <nom> (<type>) : <motif> », voir server/calls.py)
  const TECHNIQUE = /^(Audio \S+ pas encore enregistré|\S+ \([\w-]+\) : |Fiche \S+ lue|Temps :)/;
  new MutationObserver((changements) => {
    for (const c of changements) {
      for (const ligne of c.addedNodes) {
        if (!(ligne instanceof HTMLElement) || !ligne.classList.contains("ev") || ligne.classList.contains("alert")) continue;
        const heureLigne = ligne.querySelector("time");
        const texte = ligne.textContent.slice(heureLigne ? heureLigne.textContent.length : 0);
        if (TECHNIQUE.test(texte)) ligne.classList.add("technique");
      }
    }
  }).observe($("log"), { childList: true });
  $("details").addEventListener("change", () => $("log").classList.toggle("details", $("details").checked));

  // ---------------------------------------------------------------- barre d'état, console

  function mettreAJourHeure() {
    $("ecran-heure").textContent = heure();
    if (etat === "repos") afficher([["grand", heure()], ["petit", date()]], "Menu", "Noms");
  }
  setInterval(mettreAJourHeure, 10000);

  // Le lien vers la console ne s'affiche que si une console répond vraiment à cette adresse.
  fetch(URL_CONSOLE, { method: "HEAD" })
    .then((r) => {
      if (!r.ok) throw new Error(String(r.status));
      $("lien-console").href = URL_CONSOLE;
    })
    .catch(() => {
      $("console-lien").textContent = "Console de l'écoutante : pas encore branchée sur ce serveur";
    });

  mettreAJourHeure();
  repos();
})();
