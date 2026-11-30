"""À lancer avant chaque répétition de la démo : qu'est-ce qui est prêt, qu'est-ce qui manque ?

Affiche :
- le MODE (demo ou production), en grand ;
- pour chaque fiche et chaque phrase P-* : l'audio présent ou manquant, et sa durée ;
- les fichiers au mauvais format (.ogg, .wav...) à convertir en mp3, et les noms inconnus ;
- si le modèle d'embeddings et le seuil réglé sont là.

Un audio manquant n'empêche pas la démo : le simulateur affiche le sous-titre et « audio à venir ».
Pour ajouter un audio : déposer audio/<code>_dioula.mp3 (ex. audio/J-01_dioula.mp3). Rien d'autre.

Usage :
    .venv\\Scripts\\python scripts/check_audios.py
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from server.engine import config  # noqa: E402
from server.engine.audio import DOSSIER_AUDIO, chemin_audio  # noqa: E402
from server.engine.donnees import Base, charger_base  # noqa: E402

AUTRES_FORMATS = (".ogg", ".opus", ".wav", ".m4a", ".aac", ".amr", ".3gp", ".MP3")


@dataclass
class LigneAudio:
    code: str
    langue: str
    chemin: str
    present: bool
    duree_s: float | None
    a_convertir: str | None   # un fichier du même nom dans un autre format


def duree(fichier: Path) -> float | None:
    """Durée en secondes, ou None si le fichier est illisible."""
    try:
        from tinytag import TinyTag
        return TinyTag.get(str(fichier)).duration
    except Exception:
        return None


def inventaire(base: Base, racine: Path = RACINE) -> list[LigneAudio]:
    attendus = [(f.id, "dioula") for f in base.fiches.values()]
    attendus += [(f.id, "fr") for f in base.fiches.values()]
    attendus += [(p.code, "dioula") for p in base.phrases.values()]
    lignes = []
    for code, langue in attendus:
        relatif = chemin_audio(code, langue)
        fichier = racine / relatif
        present = fichier.is_file()
        autre = next((fichier.with_suffix(ext).name for ext in AUTRES_FORMATS
                      if not present and fichier.with_suffix(ext).is_file()), None)
        lignes.append(LigneAudio(code, langue, relatif, present, duree(fichier) if present else None, autre))
    return lignes


def noms_inconnus(lignes: list[LigneAudio], racine: Path = RACINE) -> list[str]:
    dossier = racine / DOSSIER_AUDIO
    if not dossier.is_dir():
        return []
    connus = {Path(l.chemin).name for l in lignes} | {l.a_convertir for l in lignes if l.a_convertir}
    return sorted(f.name for f in dossier.iterdir() if f.is_file() and f.name not in connus)


def rapport(base: Base, racine: Path = RACINE, environ=None) -> str:
    lignes = inventaire(base, racine)
    sortie = [config.banniere_mode(environ), ""]

    def section(titre: str, choix):
        choisies = [l for l in lignes if choix(l)]
        presents = sum(l.present for l in choisies)
        sortie.append(f"{titre} : {presents} présents sur {len(choisies)}")
        for l in choisies:
            if l.present:
                etat = f"présent   {l.duree_s:5.1f} s" if l.duree_s is not None else "présent   durée illisible (fichier abîmé ?)"
            elif l.a_convertir:
                etat = f"MANQUANT  ({l.a_convertir} trouvé : à convertir en .mp3)"
            else:
                etat = "MANQUANT  -> sous-titre + « audio à venir »"
            sortie.append(f"  {l.chemin:34} {etat}")
        sortie.append("")

    section("Fiches en dioula", lambda l: l.langue == "dioula" and not l.code.startswith("P-"))
    section("Phrases du parcours en dioula", lambda l: l.code.startswith("P-"))
    section("Fiches en français (facultatif pour la démo en dioula)", lambda l: l.langue == "fr")

    inconnus = noms_inconnus(lignes, racine)
    if inconnus:
        sortie.append("Fichiers au nom inconnu dans audio/ (vérifier l'orthographe du code) :")
        sortie += [f"  {nom}" for nom in inconnus]
        sortie.append("")

    modele = config.lire_dossier_modele(environ)
    sortie.append(f"Modèle d'embeddings : {'présent' if (modele / 'config.json').is_file() else 'ABSENT (sélection par mots-clés seulement)'}")
    p = config.lire_parametres_selection()
    sortie.append(f"Seuil : {'réglé le ' + str(p.regle_le) + ' (' + p.version + ')' if p.regle else 'NON RÉGLÉ (lancer scripts/tune_threshold.py)'}")
    return "\n".join(sortie)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    config.charger_env(RACINE)
    print(rapport(charger_base()))


if __name__ == "__main__":
    main()
