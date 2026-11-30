"""Moteur vocal : audio -> texte (Whisper, en local, sur le processeur).

Le choix de la fiche (danger, sélection, seuils) est fait par le moteur du rôle 2 (IA/moteur,
voir tantie.py) : ce fichier ne garde que la reconnaissance vocale.
Les bibliothèques lourdes sont importées au premier usage (les tests n'en ont pas besoin).
"""
import logging
import os
import threading
import time

from . import config

log = logging.getLogger("allo.engine")

WHISPER_SIZE = os.environ.get("ALLO_WHISPER", "small")  # "small" (défaut, choisi après chronométrage) ou "base"

_lock = threading.Lock()
_whisper = None
_erreur: str | None = None   # nom de l'erreur si Whisper ne peut pas se charger


def _load_whisper():
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel
        _whisper = WhisperModel(str(config.MODELS_DIR / f"whisper-{WHISPER_SIZE}"), device="cpu", compute_type="int8")
    return _whisper


def preload() -> None:
    """Charge Whisper au démarrage du serveur, pour que le premier appel ne soit pas plus lent."""
    global _erreur
    t0 = time.perf_counter()
    try:
        with _lock:
            model = _load_whisper()
            # Un premier passage sur 1 s de silence charge aussi le filtre de silence (VAD) :
            # sans lui, la toute première question attendait environ 8 s de plus (mesuré : 14,5 s au lieu de 6 s).
            import numpy as np
            segments, _ = model.transcribe(np.zeros(16000, dtype=np.float32), language="fr", beam_size=1, vad_filter=True)
            list(segments)
    except Exception as e:   # la démo continue au clavier et au champ texte
        _erreur = type(e).__name__
        log.warning("reconnaissance vocale indisponible (%s) : touches et champ texte seulement", type(e).__name__)
        return
    print(f"Reconnaissance vocale prête : whisper-{WHISPER_SIZE} chargé en {time.perf_counter() - t0:.1f} s.", flush=True)


def disponible() -> bool:
    """Whisper est chargé : une erreur de transcription vient alors de l'audio, pas du modèle."""
    return _whisper is not None


def etat() -> str:
    """Pour /health : « prête », « en chargement » ou « indisponible (Erreur) »."""
    if _whisper is not None:
        return f"prête (whisper-{WHISPER_SIZE})"
    return f"indisponible ({_erreur})" if _erreur else "en chargement"


def transcribe(path: str, lang: str = "fr") -> str:
    with _lock:
        model = _load_whisper()
        segments, _ = model.transcribe(path, language=lang, beam_size=1, vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()
