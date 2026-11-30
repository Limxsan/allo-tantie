"""Contenus fixes : messages du parcours et fiches relues. Rien n'est généré pendant l'appel.

Les textes viennent d'une seule source, les données du moteur (IA/data, version 2 du script).
"""
from moteur.audio import trouver_audio

from . import config
from .tantie import MOTEUR

LANGS = {"fr": "français", "dyu": "dioula", "bci": "baoulé"}

PROMPTS = {code: p.texte_fr for code, p in MOTEUR.base.phrases.items()}
FICHES = MOTEUR.base.fiches


def audio_for(code: str, lang: str) -> tuple[str | None, str | None]:
    """Renvoie (url, langue réellement jouée). Repli sur le français si l'audio de la langue manque."""
    chemin, langue_jouee = trouver_audio(code, lang, config.AUDIO_DIR)
    return (f"/audio/{chemin}" if chemin else None), langue_jouee


def text_for(code: str) -> str:
    """Texte français affiché au jury (sous-titre). Le texte d'une fiche vient de la fiche relue."""
    if code in FICHES:
        return FICHES[code].texte_fr
    return PROMPTS.get(code, "")
