// Console de l'écoutante : reçoit en direct les transferts envoyés par Tantie (flux /console/stream).
// Rien n'est enregistré : la liste vit seulement dans cette page. Le jeton est gardé le temps de
// l'onglet (sessionStorage), pour ne pas le retaper à chaque rechargement.
"use strict";

(() => {
  const $ = (id) => document.getElementById(id);
  const MEMO = "allo-tantie-jeton-console";
  const LANGUES = { fr: "français", dioula: "dioula", baoule: "baoulé" };
  let flux = null;
  let audio = null;

  function etat(texte, classe = "") {
    $("etat").textContent = texte;
    $("etat").className = `etat ${classe}`;
  }

  function memoriser(jeton) {
    try { jeton ? sessionStorage.setItem(MEMO, jeton) : sessionStorage.removeItem(MEMO); } catch (e) { /* navigation privée */ }
  }

  // Le jeton peut aussi venir de l'adresse : /console/#jeton=... (jamais envoyé au serveur dans l'adresse).
  function jetonDeDepart() {
    const m = location.hash.match(/jeton=([^&]+)/);
    if (m) {
      history.replaceState(null, "", location.pathname);
      return decodeURIComponent(m[1]);
    }
    try { return sessionStorage.getItem(MEMO) || ""; } catch (e) { return ""; }
  }

  function bip() {   // transfert urgent : deux bips courts
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      for (const decalage of [0, 0.25]) {
        const o = audio.createOscillator();
        const g = audio.createGain();
        o.frequency.value = 880;
        g.gain.value = 0.08;
        o.connect(g);
        g.connect(audio.destination);
        o.start(audio.currentTime + decalage);
        o.stop(audio.currentTime + decalage + 0.15);
      }
    } catch (e) { /* pas de son : la carte rouge suffit */ }
  }

  function ajouter(dl, nom, valeur) {
    const dt = document.createElement("dt");
    dt.textContent = nom;
    const dd = document.createElement("dd");
    dd.textContent = valeur;
    dl.append(dt, dd);
  }

  function afficher(t) {
    const urgente = t.priorite_suggeree === "urgente";
    const carte = document.createElement("li");
    carte.className = urgente ? "transfert urgente" : "transfert";

    const tete = document.createElement("div");
    tete.className = "tete";
    const priorite = document.createElement("strong");
    priorite.className = "priorite";
    priorite.textContent = `Priorité ${t.priorite_suggeree}`;
    const heure = document.createElement("time");
    const date = new Date(t.horodatage);
    heure.textContent = isNaN(date) ? "" : date.toLocaleTimeString("fr-FR");
    tete.append(priorite, heure);

    const details = document.createElement("dl");
    ajouter(details, "Langue", LANGUES[t.langue] || t.langue);
    ajouter(details, "Motif", t.motif_priorite);
    ajouter(details, "Thème", t.theme);
    ajouter(details, "Fiches déjà écoutées", (t.fiches_donnees || []).join(", ") || "aucune");
    if (t.region_dite) ajouter(details, "Région dite", t.region_dite);

    const resume = document.createElement("pre");
    resume.className = "resume";
    resume.textContent = t.resume || "Pas de résumé : la femme n'a pas donné son accord.";

    const prise = document.createElement("button");
    prise.type = "button";
    prise.textContent = "Je prends l'appel";
    prise.addEventListener("click", () => {
      carte.classList.add("prise");
      prise.disabled = true;
      prise.textContent = "Pris en charge";
    });

    carte.append(tete, details, resume, prise);
    $("transferts").prepend(carte);
    $("vide").hidden = true;
    if (urgente) bip();
  }

  function connecter(jeton) {
    if (flux) flux.close();
    memoriser(jeton);
    etat("Connexion…");
    flux = new EventSource(`/console/stream?token=${encodeURIComponent(jeton)}`);
    flux.onopen = () => {
      etat("Connectée : en attente des transferts", "ok");
      $("connexion").hidden = true;
    };
    flux.addEventListener("transfert", (e) => afficher(JSON.parse(e.data)));
    flux.onerror = () => {
      if (flux.readyState === EventSource.CLOSED) {   // refus du serveur (jeton faux) : on redemande le jeton
        flux.close();
        memoriser("");
        $("connexion").hidden = false;
        etat("Jeton refusé, ou serveur injoignable", "erreur");
      } else {
        etat("Connexion perdue : nouvelle tentative…", "erreur");
      }
    };
  }

  $("connexion").addEventListener("submit", (e) => {
    e.preventDefault();
    try { audio = audio || new (window.AudioContext || window.webkitAudioContext)(); } catch (err) { /* sans son */ }
    connecter($("jeton").value.trim());
    $("jeton").value = "";
  });

  const jeton = jetonDeDepart();
  if (jeton) connecter(jeton);
})();
