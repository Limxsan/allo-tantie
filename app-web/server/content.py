"""Contenus fixes : messages du parcours et fiches relues. Rien n'est généré pendant l'appel."""
from pathlib import Path

import yaml

from . import config

LANGS = {"fr": "français", "dyu": "dioula", "bci": "baoulé"}


def load_prompts() -> dict:
    with open(config.DATA_DIR / "prompts_fr.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_fiches() -> dict:
    fiches = {}
    for path in sorted((config.DATA_DIR / "fiches").glob("*.yaml")):
        with open(path, encoding="utf-8") as f:
            fiche = yaml.safe_load(f)
        fiches[fiche["id"]] = fiche
    return fiches


PROMPTS = load_prompts()
FICHES = load_fiches()


def audio_for(code: str, lang: str) -> tuple[str | None, str | None]:
    """Renvoie (url, langue réellement jouée). Repli sur le français si l'audio de la langue manque."""
    for try_lang in [lang, "fr"] if lang != "fr" else ["fr"]:
        for ext in ("mp3", "wav"):
            if (config.AUDIO_DIR / try_lang / f"{code}.{ext}").exists():
                return f"/audio/{try_lang}/{code}.{ext}", try_lang
    return None, None


def text_for(code: str) -> str:
    """Texte français affiché au jury (sous-titre). Le texte d'une fiche vient de la fiche relue."""
    if code in FICHES:
        return FICHES[code]["texte_fr"]
    return PROMPTS.get(code, "")
