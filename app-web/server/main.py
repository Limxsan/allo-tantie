"""Point d'entrée FastAPI. Lancement : uvicorn server.main:app --host 127.0.0.1 --port 8000"""
import asyncio
import logging
import os
import secrets
import tempfile
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from moteur.journal import installer_filtre
from pydantic import BaseModel, field_validator

from . import calls, config, console, engine
from .tantie import MOTEUR

# Journaux : uniquement des erreurs techniques, jamais de numéro ni de contenu (filtre du moteur).
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
installer_filtre()


@asynccontextmanager
async def lifespan(app: FastAPI):
    installer_filtre()   # encore une fois, une fois les journaux d'uvicorn configurés
    yield


app = FastAPI(title="Allô Tantie — prototype", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

MAX_AUDIO_BYTES = 5 * 1024 * 1024  # une question dure quelques secondes
MAX_TEXTE = 500                    # une question écrite tient en quelques phrases
# Battement de la console : un antivirus qui inspecte le web (Kaspersky sur le portable de l'équipe)
# retient chaque morceau d'un flux jusqu'au suivant, sur le port 8000. Avec un battement d'une seconde,
# un transfert arrive à la console en moins d'une seconde.
BATTEMENT_S = 1

if os.environ.get("ALLO_PRELOAD", "1") != "0":
    # Charge Whisper en arrière-plan dès le lancement du serveur (le moteur charge e5 lui-même).
    threading.Thread(target=engine.preload, daemon=True).start()


class Key(BaseModel):
    key: str

    @field_validator("key")
    @classmethod
    def one_key(cls, v: str) -> str:
        if v not in list("0123456789*#"):
            raise ValueError("touche invalide")
        return v


class Question(BaseModel):
    text: str

    @field_validator("text")
    @classmethod
    def court(cls, v: str) -> str:
        if len(v) > MAX_TEXTE:
            raise ValueError("question trop longue")
        return v.strip()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "mode": MOTEUR.mode, "fiches": len(MOTEUR.base.fiches),
            "messages": len(MOTEUR.base.phrases), "selection": MOTEUR.selecteur.mode, "voix": engine.etat()}


@app.post("/call/start")
def call_start() -> dict:
    return calls.start_call()


@app.post("/call/{call_id}/key")
def call_key(call_id: str, body: Key) -> dict:
    reply = calls.press_key(call_id, body.key)
    if reply is None:
        raise HTTPException(status_code=404, detail="appel inconnu ou terminé")
    return reply


@app.post("/call/{call_id}/text")
def call_text(call_id: str, body: Question) -> dict:
    """Question tapée dans le champ texte (canal écrit, ou démo sans micro)."""
    reply = calls.handle_text(call_id, body.text, source="texte")
    if reply is None:
        raise HTTPException(status_code=404, detail="appel inconnu ou terminé")
    return reply


@app.post("/call/{call_id}/timeout")
def call_timeout(call_id: str) -> dict:
    """Le simulateur prévient : pas de réponse pendant le délai (8 s par défaut)."""
    reply = calls.handle_timeout(call_id)
    if reply is None:
        raise HTTPException(status_code=404, detail="appel inconnu ou terminé")
    return reply


@app.post("/call/{call_id}/audio")
def call_audio(call_id: str, audio: UploadFile = File(...)) -> dict:
    """Question posée à la voix. L'audio est écrit dans un fichier temporaire, transcrit, puis supprimé."""
    call = calls.CALLS.get(call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="appel inconnu ou terminé")
    data = audio.file.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="message trop long")
    if call.state in calls.AVANT_LE_CHOIX:
        del data   # avant le choix de la langue : touches seulement
        return calls.handle_text(call_id, "", source="voix")
    if call.lang != "fr":
        del data  # rien n'est traité ni gardé
        return calls.handle_menu(call_id, "Voix en dioula : reconnaissance pas encore branchée, menu à touches proposé")
    if not data:   # micro relâché tout de suite, ou rien enregistré : on lui demande de redire (P-INC-1)
        reply = calls.handle_text(call_id, "", source="voix")
        if reply is not None:
            reply["events"].insert(0, "Message vocal vide reçu")
        return reply
    # Fichier temporaire du système (hors du projet), nom aléatoire, supprimé quoi qu'il arrive.
    fd, tmp_name = tempfile.mkstemp(prefix="allo-", suffix=".webm")
    t0 = time.perf_counter()
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        text = engine.transcribe(tmp_name, "fr")
    except Exception as e:
        logging.getLogger("allo.engine").warning("transcription impossible (%s)", type(e).__name__)
        if not engine.disponible():   # Whisper absent ou bloqué : la démo continue au clavier
            return calls.handle_menu(call_id, "Reconnaissance vocale indisponible : menu à touches proposé")
        text = ""   # Whisper marche, mais cet audio est illisible (trop court, coupé) : « redis » (P-INC-1)
    finally:
        os.unlink(tmp_name)  # l'audio n'est jamais conservé
        del data
    t1 = time.perf_counter()
    reply = calls.handle_text(call_id, text, source="voix")
    t2 = time.perf_counter()
    if reply is None:
        raise HTTPException(status_code=404, detail="appel inconnu ou terminé")
    reply["events"].append(f"Temps : reconnaissance {t1 - t0:.1f} s + moteur {t2 - t1:.2f} s ; audio supprimé")
    return reply


@app.post("/call/{call_id}/hangup")
def call_hangup(call_id: str) -> dict:
    return {"ended": calls.hang_up(call_id)}


@app.get("/console/stream")
async def console_stream(token: str = Query("")):
    if not config.CONSOLE_TOKEN or not secrets.compare_digest(token, config.CONSOLE_TOKEN):
        raise HTTPException(status_code=403, detail="jeton de console invalide")
    queue = console.subscribe()

    async def events():
        try:
            yield ": connecté\n\n"
            while True:
                try:
                    data = await asyncio.wait_for(queue.get(), timeout=BATTEMENT_S)
                    yield f"event: transfert\ndata: {data}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            console.unsubscribe(queue)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store"})


@app.get("/")
def root() -> RedirectResponse:
    return RedirectResponse("/simulator/")


app.mount("/audio", StaticFiles(directory=config.AUDIO_DIR), name="audio")
app.mount("/simulator", StaticFiles(directory=config.WEB_DIR / "simulator", html=True), name="simulator")
# La page de la console de l'écoutante. Montée APRÈS la route /console/stream, qui reste prioritaire.
app.mount("/console", StaticFiles(directory=config.WEB_DIR / "console", html=True), name="console")
