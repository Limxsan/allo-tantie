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


def audio_dans(dossier: str, code: str) -> str | None:
    """URL de audio/<dossier>/<CODE>.mp3 (ou .wav) s'il existe, sans repli sur un autre dossier.

    Sert au menu de langue P-LANG : la partie française (audio/fr/P-LANG), puis la partie dioula
    dite par maman (audio/dyu/P-LANG.mp3), chacune dans son dossier.
    """
    if dossier not in ("fr", "dyu") or not MOTIF_CODE_PHRASE.match(code):
        return None   # impossible de sortir du dossier audio
    for extension in EXTENSIONS:
        if (config.AUDIO_DIR / dossier / f"{code}{extension}").is_file():
            return f"/audio/{dossier}/{code}{extension}"
    return None


def text_for(code: str) -> str:
    """Texte français affiché au jury (sous-titre). Le texte d'une fiche vient de la fiche relue."""
    if code in FICHES:
        return FICHES[code].texte_fr
    return PROMPTS.get(code, "")
