"""Fabrique les audios français PROVISOIRES (voix Piper) des messages et des fiches.

Ils seront remplacés par la voix de Sakina avec les mêmes noms de fichiers : audio/fr/<CODE>.wav.
Un audio déjà enregistré par une personne (fichier .mp3) n'est jamais écrasé.
Usage : python scripts/make_prompts.py   (environnement virtuel activé)
"""
import os
import sys
import wave
from pathlib import Path

import yaml
from piper import PiperVoice, SynthesisConfig

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from server import config  # noqa: E402  (lit .env)

VOICE = config.MODELS_DIR / "piper-fr" / "fr" / "fr_FR" / "siwis" / "medium" / "fr_FR-siwis-medium.onnx"
OUT = ROOT / "audio" / "fr"
SLOW = SynthesisConfig(length_scale=1.12)  # un peu plus lent : écoute au téléphone


def main() -> None:
    if not VOICE.exists():
        sys.exit(f"Voix introuvable : {VOICE}\nVérifiez ALLO_MODELS_DIR dans .env")
    texts = yaml.safe_load(open(ROOT / "data" / "prompts_fr.yaml", encoding="utf-8"))
    for f in sorted((ROOT / "data" / "fiches").glob("*.yaml")):
        fiche = yaml.safe_load(open(f, encoding="utf-8"))
        texts[fiche["id"]] = fiche["texte_fr"]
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
