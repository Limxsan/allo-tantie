"""Contenus fixes : messages du parcours et fiches relues. Rien n'est généré pendant l'appel.

Les textes viennent d'une seule source, les données du moteur (IA/data, version 2 du script).
"""
from moteur.audio import EXTENSIONS
from moteur.donnees import MOTIF_CODE_PHRASE

from . import config
from .tantie import MOTEUR

LANGS = {"fr": "français", "dyu": "dioula", "bci": "baoulé"}

PROMPTS = {code: p.texte_fr for code, p in MOTEUR.base.phrases.items()}
FICHES = MOTEUR.base.fiches


def audio_commun(code: str) -> str | None:
    """URL d'un audio qui ne dépend pas de la langue (P-LANG, bilingue) : audio/commun/<CODE>.mp3."""
    if not MOTIF_CODE_PHRASE.match(code):   # impossible de sortir du dossier audio
        return None
    for extension in EXTENSIONS:
        if (config.AUDIO_DIR / "commun" / f"{code}{extension}").is_file():
            return f"/audio/commun/{code}{extension}"
    return None


def text_for(code: str) -> str:
    """Texte français affiché au jury (sous-titre). Le texte d'une fiche vient de la fiche relue."""
    if code in FICHES:
        return FICHES[code].texte_fr
    return PROMPTS.get(code, "")
