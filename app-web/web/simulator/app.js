// Simulateur d'appel Allô Tantie : imite un téléphone à touches et dialogue avec le serveur.
// Aucune donnée personnelle : pas de numéro réel, pas de stockage dans le navigateur.
const $ = (id) => document.getElementById(id);
const player = $("player");
let callId = null, queue = [], startedAt = null, timerHandle = null;
let callState = null, callLang = "fr", recorder = null, chunks = [], stream = null;
let attend = null, delai = null, silence = null;   // ce que Tantie attend, et le délai avant de reposer la question
const SANS_QUESTION = ["VERIF", "LANG", "ENDED"];   // avant le choix de la langue : touches seulement

function updateMic() {
  const on = Boolean(callId) && !SANS_QUESTION.includes(callState);
  $("mic").disabled = !on;
  $("mic").title = on ? "Maintenir pour parler, relâcher pour envoyer" : "Disponible quand Tantie attend la question";
  $("question").disabled = !on;
  $("send").disabled = !on;
}

// Délai sans réponse (8 s) : seulement quand Tantie attend une TOUCHE et a fini de parler.
function stopSilence() { clearTimeout(silence); silence = null; }
function startSilence() {
  stopSilence();
  if (!callId || attend !== "touche" || !delai) return;
  silence = setTimeout(async () => {
    if (!callId) return;
    addLog("ev", `Pas de réponse pendant ${delai} s`);
    try { handle(await api(`/call/${callId}/timeout`)); }
    catch (e) { addLog("ev alert", esc(e.message)); }
  }, delai * 1000);
}

function now() { return new Date().toLocaleTimeString("fr-FR"); }

function addLog(cls, html) {
  const li = document.createElement("li");
  li.className = cls;
  li.innerHTML = `<time>${now()}</time>${html}`;
  $("log").appendChild(li);
  li.scrollIntoView({ block: "end" });
}

function esc(s) { return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

function setScreen(status, hint) {
  $("status").textContent = status;
  if (hint !== undefined) $("hint").textContent = hint;
}

function startTimer() {
  startedAt = Date.now();
  clearInterval(timerHandle);
  timerHandle = setInterval(() => {
    const s = Math.floor((Date.now() - startedAt) / 1000);
    $("timer").textContent = `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  }, 500);
}

function playNext() {
  const item = queue.shift();
  if (!item) {
    setScreen(callId ? "En ligne" : "Appel terminé", callId ? "Tapez une touche" : "");
    startSilence();
    document.dispatchEvent(new CustomEvent("simulateur:fin-lecture"));   // pour le téléphone (index.html)
    return;
  }
  setScreen("Tantie parle…", item.code);
  if (!item.url) { playNext(); return; }
  player.src = item.url;
  player.play().catch(() => playNext());
}
player.addEventListener("ended", playNext);

function handle(reply) {
  player.pause(); queue = []; stopSilence();  // une nouvelle action coupe ce qui était en cours
  for (const ev of reply.events) {
    let cls = "ev";
    if (/DÉMONSTRATION|pas encore enregistré|introuvable|à venir|PRÉVU/.test(ev)) cls = "ev demo";
    if (/DANGER/.test(ev)) cls = "ev alert";
    addLog(cls, esc(ev));
  }
  for (const p of reply.play) {
    const bandeaux = (p.bandeaux || []).map((b) => `<span class="bandeau">${esc(b)}</span>`).join("");
    // Sans texte : la suite audio du même message (partie dioula de P-LANG), déjà sous-titrée.
    if (p.text) addLog("say", `<b>Tantie (${esc(p.code)})</b> : ${esc(p.text)}${bandeaux}`);
    queue.push(p);
  }
  if (reply.transfer) {
    const t = reply.transfer;
    addLog("tr", `<b>Transfert ${esc(t.priorite_suggeree)} vers la console</b> (1308 simulé) · motif : ${esc(t.motif_priorite)}` +
      (t.resume ? `<pre>${esc(t.resume)}</pre>` : "<pre>Pas de résumé : la femme n'a pas donné son accord.</pre>"));
  }
  callState = reply.state; callLang = reply.lang; attend = reply.attend; delai = reply.delai_s;
  if (reply.ended) { callId = null; clearInterval(timerHandle); }
  updateMic();
  document.dispatchEvent(new CustomEvent("simulateur:reponse", { detail: reply }));   // pour le téléphone (index.html)
  playNext();
}

async function api(path, body) {
  const res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
  if (!res.ok) throw new Error(`Erreur ${res.status}`);
  return res.json();
}

$("answer").addEventListener("click", async () => {
  if (callId) return;
  $("log").innerHTML = "";
  addLog("ev", "La femme a bipé. Tantie la rappelle depuis un numéro neutre. Elle décroche.");
  setScreen("Appel entrant…", "");
  startTimer();
  try { const r = await api("/call/start"); callId = r.call_id; handle(r); }
  catch (e) { addLog("ev alert", esc("Serveur injoignable : " + e.message)); }
});

$("hangup").addEventListener("click", async () => {
  player.pause(); queue = []; stopSilence();
  if (callId) { await api(`/call/${callId}/hangup`).catch(() => {}); addLog("ev", "La femme a raccroché. Données de l'appel effacées."); }
  callId = null; clearInterval(timerHandle); setScreen("Appel terminé", "Bouton vert pour un nouvel appel");
  updateMic();
});

// --- Micro : maintenir pour parler, relâcher pour envoyer -------------------------------
let micAppuye = false;   // le bouton « Parler » est tenu enfoncé
async function startRecording() {
  if ($("mic").disabled || recorder) return;
  micAppuye = true;
  player.pause(); queue = []; stopSilence();
  if (!navigator.mediaDevices) {   // adresse IP en http : le navigateur interdit le micro
    addLog("ev alert", `Micro impossible sur ${location.host} : ouvrir le simulateur à l'adresse localhost:${location.port || 80}/simulator/ sur cet ordinateur (le navigateur refuse le micro sur une adresse IP sans https)`);
    return;
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    addLog("ev alert", "Micro refusé par le navigateur : autoriser le micro pour cette page (icône à gauche de l'adresse)"); return;
  }
  if (!micAppuye) {   // relâché avant que le micro soit prêt (ex. fenêtre d'autorisation) : on n'enregistre pas
    stream.getTracks().forEach((t) => t.stop());
    addLog("ev", "Micro prêt : maintenez « Parler » enfoncé pendant que vous parlez, puis relâchez");
    return;
  }
  chunks = [];
  recorder = new MediaRecorder(stream);
  recorder.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
  recorder.onstop = sendRecording;
  recorder.start();
  $("mic").classList.add("recording");
  setScreen("Je vous écoute…", "Relâchez pour envoyer");
}

function stopRecording() {
  micAppuye = false;
  if (!recorder) return;
  recorder.stop();
  stream.getTracks().forEach((t) => t.stop());
  $("mic").classList.remove("recording");
}

async function sendRecording() {
  const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
  recorder = null; chunks = [];
  if (!callId) return;
  addLog("ev", "Message vocal envoyé (traité puis supprimé)");
  // Tantie fait patienter pendant la recherche
  player.src = `/audio/${callLang}/P-ATTENTE.wav`;
  player.onerror = () => { player.onerror = null; player.src = "/audio/fr/P-ATTENTE.wav"; player.play().catch(() => {}); };
  player.play().catch(() => {});
  setScreen("Tantie cherche…", "");
  const form = new FormData();
  form.append("audio", blob, "question.webm");
  try {
    const res = await fetch(`/call/${callId}/audio`, { method: "POST", body: form });
    if (!res.ok) throw new Error(`Erreur ${res.status}`);
    handle(await res.json());
  } catch (e) { addLog("ev alert", esc(e.message)); }
}

const mic = $("mic");
mic.addEventListener("pointerdown", (e) => { e.preventDefault(); startRecording(); });
mic.addEventListener("pointerup", stopRecording);
mic.addEventListener("pointerleave", stopRecording);
mic.addEventListener("pointercancel", stopRecording);   // au doigt : le navigateur a repris le geste
mic.addEventListener("contextmenu", (e) => e.preventDefault());   // appui long sur téléphone : pas de menu

async function press(key) {
  const btn = document.querySelector(`.key[data-key="${CSS.escape(key)}"]`);
  if (btn) { btn.classList.add("pressed"); setTimeout(() => btn.classList.remove("pressed"), 150); }
  if (!callId) return;
  stopSilence();
  try { handle(await api(`/call/${callId}/key`, { key })); }
  catch (e) { addLog("ev alert", esc(e.message)); }
}
document.querySelectorAll(".key").forEach((b) => b.addEventListener("click", () => press(b.dataset.key)));

// --- Champ texte : canal écrit (femmes sourdes ou muettes), ou démo sans micro ----------
$("question").addEventListener("input", stopSilence);   // elle écrit : on ne la presse pas
$("ask").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("question").value.trim();
  if (!callId || !text) return;
  $("question").value = "";
  player.pause(); queue = []; stopSilence();
  try { handle(await api(`/call/${callId}/text`, { text })); }
  catch (err) { addLog("ev alert", esc(err.message)); }
});
