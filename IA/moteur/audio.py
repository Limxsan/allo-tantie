"""Résolveur d'audio, au rangement du serveur : audio/<langue>/<CODE>.mp3 (ou .wav).

- La langue est un code ISO : fr, dyu (dioula), bci (baoulé).
- Si l'audio manque dans la langue de l'appel, on joue le français (s'il existe) et l'écran
  affiche « audio dioula à venir ». S'il manque aussi en français : le sous-titre seul.
- Le fichier est cherché à CHAQUE appel : déposer un fichier suffit, sans redémarrer.
- Les fichiers de la locutrice (J-01_dioula.mp3) se rangent avec scripts/ranger_audios.py.
"""

from __future__ import annotations

from pathlib import Path

from .donnees import LANGUES, MOTIF_CODE_PHRASE, MOTIF_ID_FICHE, NOMS_LANGUES, RACINE_DEPOT

DOSSIER_AUDIO_PAR_DEFAUT = RACINE_DEPOT / "app-web" / "audio"
EXTENSIONS = (".mp3", ".wav")


def trouver_audio(code: str, langue: str, dossier: Path = DOSSIER_AUDIO_PAR_DEFAUT) -> tuple[str | None, str | None]:
    """(chemin relatif au dossier audio, langue réellement jouée) : ("dyu/J-01.mp3", "dyu"), ou (None, None).

    Le code et la langue sont vérifiés avant de construire le chemin : impossible de sortir
    du dossier audio avec un code bizarre.
    """
    if langue not in LANGUES or not (MOTIF_ID_FICHE.match(code) or MOTIF_CODE_PHRASE.match(code)):
        return None, None
    for essai in dict.fromkeys([langue, "fr"]):   # la langue de l'appel, puis le français
        for extension in EXTENSIONS:
            if (dossier / essai / f"{code}{extension}").is_file():
                return f"{essai}/{code}{extension}", essai
    return None, None


def bandeau_audio_manquant(langue: str) -> str:
    """« audio dioula à venir » : affiché quand l'audio de la langue de l'appel n'existe pas encore."""
    return f"audio {NOMS_LANGUES.get(langue, langue)} à venir"
