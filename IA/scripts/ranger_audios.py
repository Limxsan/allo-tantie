"""Range les audios de la locutrice au bon endroit : J-01_dioula.mp3 -> app-web/audio/dyu/J-01.mp3.

Le script de maman nomme chaque fichier avec son code et sa langue (J-01_dioula.mp3, P-ACC-1_dioula.mp3).
Le serveur les cherche dans audio/<langue>/<CODE>.mp3. Ce script fait le lien, sans rien changer au code :
- il COPIE les fichiers (les originaux restent où ils sont), ou les déplace avec --deplacer ;
- il ne remplace pas un audio déjà rangé, sauf avec --force ;
- il refuse un code inconnu (faute de frappe) et signale les formats à convertir (.ogg, .m4a...).

Usage :
    .venv\\Scripts\\python scripts/ranger_audios.py "C:\\chemin\\vers\\les fichiers reçus"
    .venv\\Scripts\\python scripts/ranger_audios.py dossier_recu --deplacer --force
Ensuite : scripts/check_audios.py pour vérifier.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import unicodedata
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from moteur.audio import DOSSIER_AUDIO_PAR_DEFAUT, EXTENSIONS  # noqa: E402
from moteur.donnees import charger_base  # noqa: E402

LANGUE_DU_NOM = {"dioula": "dyu", "dyu": "dyu", "fr": "fr", "francais": "fr", "baoule": "bci", "bci": "bci"}
A_CONVERTIR = (".ogg", ".opus", ".m4a", ".aac", ".amr", ".3gp", ".webm")
NOM = re.compile(r"^(?P<code>[A-Za-z]-\d{2}|[Pp]-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)[_ ](?P<langue>[A-Za-zÀ-ÿ]+)$")


def sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texte) if not unicodedata.combining(c))


def ranger(source: Path, dossier_audio: Path, codes: set[str], deplacer: bool = False,
           force: bool = False) -> list[tuple[str, str]]:
    """Range les fichiers de `source`. Renvoie [(nom du fichier, ce qui a été fait)]."""
    resultats = []
    for fichier in sorted(p for p in source.iterdir() if p.is_file()):
        m = NOM.match(fichier.stem)
        extension = fichier.suffix.lower()
        if not m:
            resultats.append((fichier.name, "nom non reconnu (attendu : CODE_dioula.mp3)"))
            continue
        code = m.group("code").upper()
        langue = LANGUE_DU_NOM.get(sans_accents(m.group("langue")).lower())
        if code not in codes:
            resultats.append((fichier.name, f"code inconnu : {code} (faute de frappe ?)"))
        elif langue is None:
            resultats.append((fichier.name, f"langue inconnue : {m.group('langue')}"))
        elif extension in A_CONVERTIR:
            resultats.append((fichier.name, f"format {extension} : à convertir en .mp3 d'abord"))
        elif extension not in EXTENSIONS:
            resultats.append((fichier.name, f"format {extension} non pris en charge"))
        else:
            cible = dossier_audio / langue / f"{code}{extension}"
            deja = [dossier_audio / langue / f"{code}{e}" for e in EXTENSIONS if (dossier_audio / langue / f"{code}{e}").exists()]
            if deja and not force:
                resultats.append((fichier.name, f"déjà rangé ({deja[0].relative_to(dossier_audio).as_posix()}) : --force pour remplacer"))
                continue
            cible.parent.mkdir(parents=True, exist_ok=True)
            for ancien in deja:
                ancien.unlink()   # un seul fichier par code et par langue
            (shutil.move if deplacer else shutil.copy2)(fichier, cible)
            resultats.append((fichier.name, f"rangé -> {cible.relative_to(dossier_audio).as_posix()}"))
    return resultats


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path, help="dossier des fichiers reçus (J-01_dioula.mp3...)")
    parser.add_argument("--audio", type=Path, default=DOSSIER_AUDIO_PAR_DEFAUT, help="dossier audio du serveur")
    parser.add_argument("--deplacer", action="store_true", help="déplacer au lieu de copier")
    parser.add_argument("--force", action="store_true", help="remplacer un audio déjà rangé")
    args = parser.parse_args()
    if not args.source.is_dir():
        print(f"Dossier introuvable : {args.source}")
        return 1
    base = charger_base()
    resultats = ranger(args.source, args.audio, {*base.fiches, *base.phrases}, args.deplacer, args.force)
    for nom, resultat in resultats:
        print(f"  {nom:32} {resultat}")
    ranges = sum(r.startswith("rangé") for _, r in resultats)
    print(f"\n{ranges} fichier(s) rangé(s) sur {len(resultats)} dans {args.audio}. Vérifier avec scripts/check_audios.py.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
