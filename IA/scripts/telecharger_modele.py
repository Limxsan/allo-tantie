"""Télécharge les modèles dans models/ (racine du dépôt), une seule fois, avec internet.

- intfloat/multilingual-e5-small : choisir la fiche (moteur) -> models/multilingual-e5-small
- Systran/faster-whisper-<taille> : la voix en français (serveur) -> models/whisper-<taille>

Le jour de la démo, le réseau n'est pas garanti : le moteur et le serveur chargent les modèles
uniquement depuis ce dossier, sans jamais aller sur internet. L'image Docker les copie.

Usage :
    .venv\\Scripts\\python scripts/telecharger_modele.py                  # e5 + whisper small (retenu)
    .venv\\Scripts\\python scripts/telecharger_modele.py --whisper base   # e5 + whisper base
"""

import argparse
from pathlib import Path

from huggingface_hub import HfApi, snapshot_download

RACINE = Path(__file__).resolve().parent.parent
MODELES = RACINE.parent / "models"


def telecharger(depot: str, dossier: Path, ignorer: list[str] | None = None) -> None:
    # On prend la révision exacte, pour que toute l'équipe ait le même modèle.
    revision = HfApi().model_info(depot).sha
    print(f"Téléchargement de {depot} (révision {revision}) vers {dossier}")
    snapshot_download(repo_id=depot, revision=revision, local_dir=dossier, ignore_patterns=ignorer)
    (dossier / "REVISION.txt").write_text(f"{depot}\n{revision}\n", encoding="utf-8")
    taille = sum(f.stat().st_size for f in dossier.rglob("*") if f.is_file())
    print(f"Terminé : {taille / 1e6:.0f} Mo dans {dossier}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--whisper", choices=["base", "small", "aucun"], default="small")
    args = parser.parse_args()
    # Seuls les fichiers utiles à sentence-transformers sur CPU.
    telecharger("intfloat/multilingual-e5-small", MODELES / "multilingual-e5-small",
                ["onnx/*", "openvino/*", "*.onnx", "*.bin", "*.h5", "*.ot", "*.msgpack"])
    if args.whisper != "aucun":
        telecharger(f"Systran/faster-whisper-{args.whisper}", MODELES / f"whisper-{args.whisper}")


if __name__ == "__main__":
    main()
