"""Liste les audios présents et manquants, par langue, pour chaque code du script v2.

Rangement attendu : app-web/audio/<langue>/<CODE>.mp3 (ou .wav), langue = fr ou dyu,
CODE = le code du script v2 (P-LANG, P-ACC-1, ..., J-01, ..., X-00).
Un audio manquant ne bloque jamais l'appel : le serveur joue la version française si elle
existe, sinon il affiche le sous-titre avec « audio à venir ».

Usage (depuis IA/) :
    .venv\\Scripts\\python scripts/liste_audios.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # IA/ : moteur et scripts

from moteur.audio import DOSSIER_AUDIO_PAR_DEFAUT, EXTENSIONS  # noqa: E402
from scripts.import_fiches import PHRASES_SERVEUR, lire_script  # noqa: E402

LANGUES = {"fr": "français", "dyu": "dioula"}


def trouver(dossier: Path, langue: str, code: str) -> str | None:
    for extension in EXTENSIONS:
        if (dossier / langue / f"{code}{extension}").is_file():
            return f"{code}{extension}"
    return None


def main(dossier: Path = DOSSIER_AUDIO_PAR_DEFAUT) -> None:
    codes = list(lire_script())                         # ordre du script v2 : phrases P-*, puis fiches
    serveur = [p["code"] for p in PHRASES_SERVEUR]      # P-VERIF (option), P-ATTENTE : hors script de maman
    print(f"Audios dans {dossier}\n")
    print(f"{'code':14}" + "".join(f"{nom:18}" for nom in LANGUES.values()))
    for code in codes + serveur:
        cases = [trouver(dossier, langue, code) or "-- à enregistrer" for langue in LANGUES]
        marque = "  (serveur)" if code in serveur else ""
        print(f"{code:14}" + "".join(f"{c:18}" for c in cases) + marque)

    print()
    for langue, nom in LANGUES.items():
        presents = [c for c in codes if trouver(dossier, langue, c)]
        manquants = [c for c in codes if c not in presents]
        print(f"{nom} : {len(presents)}/{len(codes)} audios du script v2 présents")
        if manquants:
            print(f"  manquants : {', '.join(manquants)}")
        connus = {f"{c}{e}" for c in codes + serveur for e in EXTENSIONS}
        inconnus = sorted(f.name for f in (dossier / langue).glob("*") if f.is_file() and f.name not in connus)
        if inconnus:   # nom mal écrit ? le serveur ne les trouvera pas
            print(f"  fichiers au nom inconnu (à renommer avec le code du script v2) : {', '.join(inconnus)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
