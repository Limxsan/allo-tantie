"""Fabrique les audios français PROVISOIRES (voix Piper) des messages et des fiches.

Ils seront remplacés par la voix de Sakina avec les mêmes noms de fichiers : audio/fr/<CODE>.mp3.
Un audio déjà enregistré par une personne (fichier .mp3) n'est jamais écrasé.
Outil de préparation seulement : Piper (GPL-3.0) n'est pas dans l'image Docker.
Les textes viennent des données du moteur (IA/data, version 2 du script).
Usage : python scripts/make_prompts.py   (environnement virtuel activé)
"""
import sys
import wave
from pathlib import Path

from piper import PiperVoice, SynthesisConfig

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from server import config  # noqa: E402  (lit .env et rend « moteur » importable)
from moteur.donnees import charger_base  # noqa: E402

VOICE = config.MODELS_DIR / "piper-fr" / "fr" / "fr_FR" / "siwis" / "medium" / "fr_FR-siwis-medium.onnx"
OUT = ROOT / "audio" / "fr"
SLOW = SynthesisConfig(length_scale=1.12)  # un peu plus lent : écoute au téléphone


def main() -> None:
    if not VOICE.exists():
        sys.exit(f"Voix introuvable : {VOICE}\nLa voix Piper doit être dans models/piper-fr/")
    base = charger_base()
    texts = {code: p.texte_fr for code, p in base.phrases.items()}
    texts.update({fiche_id: f.texte_fr for fiche_id, f in base.fiches.items()})
    voice = PiperVoice.load(VOICE)
    OUT.mkdir(parents=True, exist_ok=True)
    made = 0
    for code, text in texts.items():
        if (OUT / f"{code}.mp3").exists():
            continue  # voix humaine déjà enregistrée
        with wave.open(str(OUT / f"{code}.wav"), "wb") as w:
            voice.synthesize_wav(text, w, syn_config=SLOW)
        made += 1
    print(f"{made} audios provisoires écrits dans {OUT}")


if __name__ == "__main__":
    main()
