"""Télécharge le modèle d'embeddings dans models/, une seule fois, avec internet.

Le jour de la démo, le réseau n'est pas garanti : le moteur charge le modèle
uniquement depuis ce dossier local, sans jamais aller sur internet.

Usage :
    .venv\\Scripts\\python scripts/telecharger_modele.py
"""

from pathlib import Path

from huggingface_hub import HfApi, snapshot_download

RACINE = Path(__file__).resolve().parent.parent
NOM_MODELE = "intfloat/multilingual-e5-small"
DOSSIER = RACINE.parent / "models" / "multilingual-e5-small"


def main() -> None:
    # On prend la révision exacte, pour que toute l'équipe ait le même modèle.
    revision = HfApi().model_info(NOM_MODELE).sha
    print(f"Téléchargement de {NOM_MODELE} (révision {revision}) vers {DOSSIER}")

    snapshot_download(
        repo_id=NOM_MODELE,
        revision=revision,
        local_dir=DOSSIER,
        # Seuls les fichiers utiles à sentence-transformers sur CPU.
        ignore_patterns=["onnx/*", "openvino/*", "*.onnx", "*.bin", "*.h5", "*.ot", "*.msgpack"],
    )
    (DOSSIER / "REVISION.txt").write_text(f"{NOM_MODELE}\n{revision}\n", encoding="utf-8")

    taille = sum(f.stat().st_size for f in DOSSIER.rglob("*") if f.is_file())
    print(f"Terminé : {taille / 1e6:.0f} Mo dans {DOSSIER}")


if __name__ == "__main__":
    main()
