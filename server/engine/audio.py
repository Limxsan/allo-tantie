"""Résolveur d'audio : trouve audio/<code>_<langue>.mp3, ou dit qu'il manque.

Le fichier est cherché à CHAQUE appel : pour ajouter un audio, il suffit de déposer le fichier
avec le bon nom (ex. audio/J-01_dioula.mp3), sans changer de code ni redémarrer.
Un audio manquant n'est jamais une erreur : le simulateur affiche le sous-titre et « audio à venir ».
"""

from __future__ import annotations

from pathlib import Path

from .donnees import LANGUES, MOTIF_CODE_PHRASE, MOTIF_ID_FICHE, RACINE

DOSSIER_AUDIO = "audio"


def chemin_audio(code: str, langue: str) -> str:
    """Le nom attendu, relatif à la racine du dépôt : « audio/J-01_dioula.mp3 »."""
    return f"{DOSSIER_AUDIO}/{code}_{langue}.mp3"


def trouver_audio(code: str, langue: str, racine: Path = RACINE) -> str | None:
    """Le chemin relatif si le fichier existe, sinon None.

    Le code et la langue sont vérifiés avant de construire le chemin : impossible de sortir
    du dossier audio/ avec un code bizarre.
    """
    if langue not in LANGUES or not (MOTIF_ID_FICHE.match(code) or MOTIF_CODE_PHRASE.match(code)):
        return None
    relatif = chemin_audio(code, langue)
    return relatif if (racine / relatif).is_file() else None
