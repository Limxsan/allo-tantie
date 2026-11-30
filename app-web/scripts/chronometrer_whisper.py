"""Chronomètre Whisper « base » et « small » sur CPU, en français, pour garder le plus petit qui reste correct.

Pour chaque taille de modèle :
- le temps de chargement ;
- le temps de transcription d'une question (médiane et maximum) ;
- le taux d'erreur sur les mots (WER), comparé au texte exact ;
- le critère qui compte : la part des questions pour lesquelles le moteur prend la MÊME décision
  avec la transcription qu'avec le texte exact (même type de réponse, même fiche).

Entrée : un dossier de fichiers .wav et son references.json ([{"id": "S-101", "texte": "..."}],
un fichier <id>.wav par entrée). Les audios de test sont FICTIFS (voix de synthèse) : la vraie voix
au téléphone sera plus difficile, ces chiffres sont donc optimistes.

Usage :
    .venv\\Scripts\\python scripts/chronometrer_whisper.py <dossier> [--tailles base small] [--sans-decision]
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

RACINE_DEPOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE_DEPOT / "IA"))

from moteur import Moteur  # noqa: E402
from moteur.texte import normaliser  # noqa: E402

MODELES = RACINE_DEPOT / "models"


def erreurs_de_mots(reference: str, transcription: str) -> tuple[int, int]:
    """(nombre d'erreurs, nombre de mots de la référence), par distance d'édition sur les mots."""
    ref, hyp = normaliser(reference).split(), normaliser(transcription).split()
    precedente = list(range(len(hyp) + 1))
    for i, mot_ref in enumerate(ref, start=1):
        courante = [i]
        for j, mot_hyp in enumerate(hyp, start=1):
            courante.append(min(precedente[j] + 1, courante[j - 1] + 1, precedente[j - 1] + (mot_ref != mot_hyp)))
        precedente = courante
    return precedente[-1], len(ref)


def decision(moteur: Moteur, texte: str) -> tuple[str, str | None]:
    etat = moteur.nouvel_appel("fr")
    d = moteur.decide(texte, "fr", etat)
    return d.type, d.fiche_id


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dossier", type=Path)
    parser.add_argument("--tailles", nargs="+", default=["base", "small"])
    parser.add_argument("--sans-decision", action="store_true", help="ne pas comparer les décisions du moteur")
    args = parser.parse_args()

    from faster_whisper import WhisperModel

    references = json.loads((args.dossier / "references.json").read_text(encoding="utf-8"))
    moteur = None
    if not args.sans_decision:
        moteur = Moteur(environ={"ALLO_TANTIE_MODE": "demo"}, afficher=False)
        moteur.selecteur.attendre_modele(300)
        attendues = {r["id"]: decision(moteur, r["texte"]) for r in references}

    print(f"{len(references)} audios dans {args.dossier}\n")
    lignes = ["| Whisper | Chargement | Transcription médiane / max | WER | Même décision du moteur |",
              "|---|---|---|---|---|"]
    for taille in args.tailles:
        debut = time.perf_counter()
        modele = WhisperModel(str(MODELES / f"whisper-{taille}"), device="cpu", compute_type="int8")
        chargement = time.perf_counter() - debut
        modele.transcribe(str(args.dossier / f"{references[0]['id']}.wav"), language="fr", beam_size=1)  # chauffe
        durees, erreurs, mots, memes, differentes = [], 0, 0, 0, []
        for r in references:
            debut = time.perf_counter()
            segments, _ = modele.transcribe(str(args.dossier / f"{r['id']}.wav"), language="fr",
                                            beam_size=1, vad_filter=True)
            texte = " ".join(s.text.strip() for s in segments).strip()
            durees.append(time.perf_counter() - debut)
            e, n = erreurs_de_mots(r["texte"], texte)
            erreurs, mots = erreurs + e, mots + n
            if moteur is not None:
                obtenue = decision(moteur, texte)
                if obtenue == attendues[r["id"]]:
                    memes += 1
                else:
                    differentes.append((r["id"], r["texte"], texte, attendues[r["id"]], obtenue))
        meme = f"{100 * memes / len(references):.0f} % ({memes}/{len(references)})" if moteur else "—"
        lignes.append(f"| {taille} | {chargement:.1f} s | {statistics.median(durees):.2f} s / {max(durees):.2f} s "
                      f"| {100 * erreurs / max(mots, 1):.1f} % | {meme} |")
        for identifiant, ref, texte, attendue, obtenue in differentes:
            print(f"  [{taille}] {identifiant} : « {ref} » entendu « {texte} » -> {obtenue} au lieu de {attendue}")
    print("\n" + "\n".join(lignes))


if __name__ == "__main__":
    main()
