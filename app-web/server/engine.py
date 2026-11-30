"""Moteur vocal et moteur de réponse.

- transcribe() : audio -> texte (Whisper « small », en local, sur le processeur).
- choose()     : texte -> fiche la plus proche, avec un score et un indicateur de danger.

VERSION PROVISOIRE du moteur de réponse (rôle 1), derrière une interface stable : Sakina (rôle 2)
peut l'améliorer, régler les seuils (.env) et compléter les mots de danger sans toucher au reste.
Les bibliothèques lourdes sont importées au premier usage (les tests n'en ont pas besoin).
"""
import logging
import os
import re
import threading
import time
import unicodedata

from . import config
from .content import FICHES

log = logging.getLogger("allo.engine")

MIN_SCORE = float(os.environ.get("ALLO_MIN_SCORE", "0.86"))    # score minimal pour lire une fiche
MIN_MARGIN = float(os.environ.get("ALLO_MIN_MARGIN", "0.015"))  # écart minimal avec la 2e fiche
WHISPER_SIZE = os.environ.get("ALLO_WHISPER", "small")         # "small" (défaut) ou "base"

_lock = threading.Lock()
_whisper = None
_embedder = None
_index = None  # liste de (fiche_id, vecteur)


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def _keywords() -> list[str]:
    path = config.DATA_DIR / "danger_keywords_fr.txt"
    words = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            words.append(_norm(line))
    return words


KEYWORDS = _keywords()


def _load_whisper():
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel
        _whisper = WhisperModel(str(config.MODELS_DIR / f"whisper-{WHISPER_SIZE}"), device="cpu", compute_type="int8")
    return _whisper


def _load_embedder():
    global _embedder, _index
    if _embedder is None:
        from sentence_transformers import SentenceTransformer
        _embedder = SentenceTransformer(str(config.MODELS_DIR / "e5-small"), device="cpu")
        items = []
        for fid, fiche in FICHES.items():
            for q in [fiche.get("titre", "")] + list(fiche.get("questions_types") or []):
                if q:
                    items.append((fid, q))
        vecs = _embedder.encode([f"query: {q}" for _, q in items], normalize_embeddings=True)
        _index = [(fid, v) for (fid, _), v in zip(items, vecs)]
    return _embedder


def preload() -> None:
    """Charge les modèles au démarrage du serveur, pour que le premier appel ne soit pas plus lent."""
    t0 = time.perf_counter()
    with _lock:
        _load_whisper()
        _load_embedder()
    log.info("modèles chargés en %.1f s", time.perf_counter() - t0)


def transcribe(path: str, lang: str = "fr") -> str:
    with _lock:
        model = _load_whisper()
        segments, _ = model.transcribe(path, language=lang, beam_size=1, vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()


def detect_danger(text: str) -> list[str]:
    """Mots de danger présents, comparés mot à mot (« arme » ne déclenche pas sur « larmes »)."""
    t = _norm(text).replace("'", " ").replace("’", " ")
    found = []
    for k in KEYWORDS:
        if re.search(r"(?<![a-z])" + re.escape(k.replace("'", " ")) + r"(?![a-z])", t) and k not in found:
            found.append(k)
    return found


def choose(text: str) -> dict:
    """Renvoie {"fiche", "score", "second", "second_score", "sure", "danger_words"}."""
    danger_words = detect_danger(text)
    if not text.strip():
        return {"fiche": None, "score": 0.0, "second": None, "second_score": 0.0, "sure": False,
                "danger_words": danger_words}
    with _lock:
        model = _load_embedder()
        q = model.encode([f"query: {text}"], normalize_embeddings=True)[0]
    best: dict[str, float] = {}
    for fid, vec in _index:
        s = float(vec @ q)
        best[fid] = max(best.get(fid, -1.0), s)
    ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
    (top, s1), (second, s2) = ranked[0], ranked[1] if len(ranked) > 1 else (None, 0.0)
    sure = s1 >= MIN_SCORE and (s1 - s2) >= MIN_MARGIN
    return {"fiche": top, "score": round(s1, 3), "second": second, "second_score": round(s2, 3),
            "sure": sure, "danger_words": danger_words}
