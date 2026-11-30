"""À lancer avant chaque répétition de la démo : qu'est-ce qui est prêt, qu'est-ce qui manque ?

Affiche :
- le MODE (demo ou production), en grand ;
- pour chaque fiche et chaque phrase : l'audio dioula (audio/dyu/<CODE>.mp3|wav) et le repli
  français (audio/fr/<CODE>.mp3|wav), avec leur durée ;
- les fichiers au mauvais format (.ogg, .m4a...) à convertir en mp3, et les noms inconnus ;
- si le modèle d'embeddings et le seuil réglé sont là.

Un audio dioula manquant n'empêche pas la démo : le français est joué, et le simulateur affiche
« audio dioula à venir ». Pour ranger les fichiers de la locutrice (J-01_dioula.mp3) :
scripts/ranger_audios.py.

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

from moteur import config  # noqa: E402
from moteur.audio import DOSSIER_AUDIO_PAR_DEFAUT, EXTENSIONS  # noqa: E402
from moteur.donnees import Base, charger_base  # noqa: E402

AUTRES_FORMATS = (".ogg", ".opus", ".m4a", ".aac", ".amr", ".3gp", ".webm", ".MP3", ".WAV")


@dataclass
class Fichier:
    chemin: str | None        # relatif au dossier audio : « dyu/J-01.mp3 »
    duree_s: float | None
    a_convertir: str | None   # un fichier du même nom dans un autre format


@dataclass
class LigneAudio:
    code: str
    dioula: Fichier
    francais: Fichier


def duree(fichier: Path) -> float | None:
    """Durée en secondes, ou None si le fichier est illisible."""
    try:
        from tinytag import TinyTag
        return TinyTag.get(str(fichier)).duration
    except Exception:
        return None


def chercher(dossier_audio: Path, langue: str, code: str) -> Fichier:
    for extension in EXTENSIONS:
        fichier = dossier_audio / langue / f"{code}{extension}"
        if fichier.is_file():
            return Fichier(f"{langue}/{code}{extension}", duree(fichier), None)
    autre = next((f"{langue}/{code}{ext}" for ext in AUTRES_FORMATS
                  if (dossier_audio / langue / f"{code}{ext}").is_file()), None)
    return Fichier(None, None, autre)


def inventaire(base: Base, dossier_audio: Path = DOSSIER_AUDIO_PAR_DEFAUT) -> list[LigneAudio]:
    codes = [*base.fiches, *base.phrases]
    return [LigneAudio(code, chercher(dossier_audio, "dyu", code), chercher(dossier_audio, "fr", code)) for code in codes]


def noms_inconnus(lignes: list[LigneAudio], dossier_audio: Path = DOSSIER_AUDIO_PAR_DEFAUT) -> list[str]:
    if not dossier_audio.is_dir():
        return []
    connus = set()
    for l in lignes:
        for f in (l.dioula, l.francais):
            connus.update(x for x in (f.chemin, f.a_convertir) if x)
    return sorted(
        f.relative_to(dossier_audio).as_posix() for f in dossier_audio.rglob("*")
        if f.is_file() and f.relative_to(dossier_audio).as_posix() not in connus
    )


def decrire(f: Fichier) -> str:
    if f.chemin:
        return f"{f.chemin} ({f.duree_s:.1f} s)" if f.duree_s is not None else f"{f.chemin} (durée illisible : fichier abîmé ?)"
    if f.a_convertir:
        return f"{f.a_convertir} à convertir en .mp3"
    return "manquant"


def rapport(base: Base, dossier_audio: Path = DOSSIER_AUDIO_PAR_DEFAUT, environ=None) -> str:
    lignes = inventaire(base, dossier_audio)
    sortie = [config.banniere_mode(environ), "", f"Dossier audio : {dossier_audio}", ""]

    def section(titre: str, choisies: list[LigneAudio]) -> None:
        en_dioula = sum(l.dioula.chemin is not None for l in choisies)
        sortie.append(f"{titre} : {en_dioula} en dioula sur {len(choisies)}")
        for l in choisies:
            if l.dioula.chemin:
                etat = f"dioula : {decrire(l.dioula)}"
            elif l.francais.chemin:
                etat = f"AUDIO DIOULA À VENIR -> français joué : {decrire(l.francais)}"
            else:
                etat = "AUDIO À VENIR -> sous-titre seul"
            if l.dioula.a_convertir:
                etat += f" ({l.dioula.a_convertir} trouvé : à convertir en .mp3)"
            sortie.append(f"  {l.code:13} {etat}")
        sortie.append("")

    section("Fiches", [l for l in lignes if not l.code.startswith("P-")])
    section("Phrases du parcours", [l for l in lignes if l.code.startswith("P-")])

    inconnus = noms_inconnus(lignes, dossier_audio)
    if inconnus:
        sortie.append("Fichiers au nom inconnu dans le dossier audio (vérifier le code, ou ranger avec ranger_audios.py) :")
        sortie += [f"  {nom}" for nom in inconnus]
        sortie.append("")

    modele = config.lire_dossier_modele(environ)
    sortie.append(f"Modèle d'embeddings : {'présent' if (modele / 'config.json').is_file() else 'ABSENT (sélection par mots-clés seulement)'}")
    p = config.lire_parametres_selection()
    sortie.append(f"Seuil : {'réglé le ' + str(p.regle_le) + ' (' + p.version + ')' if p.regle else 'NON RÉGLÉ (lancer scripts/tune_threshold.py)'}")
    return "\n".join(sortie)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    config.charger_env()
    print(rapport(charger_base()))


if __name__ == "__main__":
    main()
